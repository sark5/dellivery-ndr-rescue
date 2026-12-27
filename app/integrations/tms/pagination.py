
from dataclasses import dataclass
from typing import Any, AsyncIterator


class PaginationError(Exception):
    """Raised when the TMS pagination response is invalid."""


@dataclass(frozen=True)
class NDRPage:
    records: list[dict[str, Any]]
    next_page: int | None


def parse_ndr_page(
    payload: Any,
    records_field: str,
    next_page_field: str = "next_page"
) -> NDRPage:
    """Validate one TMS NDR page."""

    if not isinstance(payload, dict):
        raise PaginationError(
            "NDR response must be a JSON object"
        )

    if not records_field:
        raise PaginationError(
            "NDR records field is not configured"
        )

    if records_field not in payload:
        raise PaginationError(
            f"Expected records field '{records_field}' is missing"
        )

    records = payload[records_field]

    if not isinstance(records, list):
        raise PaginationError(
            "NDR records field must contain a list"
        )

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise PaginationError(
                f"NDR record at index {index} must be an object"
            )

    next_page = payload.get(next_page_field)

    if next_page is not None:
        if (
            isinstance(next_page, bool)
            or not isinstance(next_page, int)
            or next_page < 1
        ):
            raise PaginationError(
                "next_page must be a positive integer or null"
            )

    return NDRPage(
        records=records,
        next_page=next_page
    )


async def iter_ndr_pages(
    client,
    records_field: str,
    status: str | None = None,
    per_page: int = 50
) -> AsyncIterator[tuple[int, list[dict]]]:
    """Retrieve NDR records one page at a time."""

    if status not in (None, "open", "closed"):
        raise ValueError(
            "status must be open, closed or None"
        )

    if per_page < 1 or per_page > 50:
        raise ValueError(
            "per_page must be between 1 and 50"
        )

    current_page = 1
    visited_pages = set()

    while current_page is not None:

        if current_page in visited_pages:
            raise PaginationError(
                f"Pagination loop detected at page {current_page}"
            )

        visited_pages.add(current_page)

        params = {
            "page": current_page,
            "per_page": per_page
        }

        if status is not None:
            params["status"] = status

        payload = await client.request(
            "GET",
            "/v1/ndr",
            params=params
        )

        # Temporary response-structure debugging.
        print("\n========== TMS RESPONSE DEBUG ==========")

        if isinstance(payload, dict):
            print("Top-level keys:", list(payload.keys()))

            for key, value in payload.items():

                if isinstance(value, list):
                    print(f"FOUND ARRAY FIELD: {key}")
                    print(f"Number of records: {len(value)}")

                elif isinstance(value, dict):
                    print(f"Nested object: {key}")
                    print("Nested keys:", list(value.keys()))

        elif isinstance(payload, list):
            print("API returned a list directly")
            print("Number of records:", len(payload))

        else:
            print("Response type:", type(payload).__name__)

        print("========================================\n")

        parsed = parse_ndr_page(
            payload,
            records_field=records_field
        )

        yield current_page, parsed.records

        current_page = parsed.next_page


async def fetch_all_ndrs(
    client,
    records_field: str,
    awb_field: str = "awb",
    ndr_id_field: str = "ndr_id",
    status: str | None = None,
    per_page: int = 50
) -> list[dict]:
    """Fetch all NDR pages and remove duplicates."""

    unique_records = {}

    async for page_number, records in iter_ndr_pages(
        client=client,
        records_field=records_field,
        status=status,
        per_page=per_page
    ):

        for record in records:

            awb = record.get(awb_field)
            ndr_id = record.get(ndr_id_field)

            if not isinstance(awb, str) or not awb.strip():
                raise PaginationError(
                    f"Missing or invalid AWB on page {page_number}"
                )

            if not isinstance(ndr_id, str) or not ndr_id.strip():
                raise PaginationError(
                    f"Missing or invalid NDR ID on page {page_number}"
                )

            identity = (awb.strip(), ndr_id.strip())

            if identity not in unique_records:
                unique_records[identity] = record

    return list(unique_records.values())
