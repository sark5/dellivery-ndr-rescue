
import asyncio
import re
from urllib.parse import quote

from app.core.config import settings
from app.integrations.tms import TMSClient
from app.integrations.tms.pagination import parse_ndr_page

PINCODE_FIELD_NAMES = {
    "pincode",
    "postalcode",
    "zipcode",
    "zip",
}

def find_pincode(value):
    """Find a pincode in a nested TMS JSON object."""

    if isinstance(value, dict):

        # Check the current object's field names first.
        for key, candidate in value.items():

            normalized_key = re.sub(
                r"[^a-z0-9]",
                "",
                str(key).lower()
            )

            if normalized_key in PINCODE_FIELD_NAMES:
                if (
                    isinstance(candidate, (str, int))
                    and not isinstance(candidate, bool)
                ):
                    result = str(candidate).strip()

                    if result:
                        return result

        # Search nested objects.
        for child in value.values():
            result = find_pincode(child)

            if result:
                return result

    elif isinstance(value, list):

        for child in value:
            result = find_pincode(child)

            if result:
                return result

    return None

async def main():

    if not settings.tms_api_key:
        raise RuntimeError("TMS_API_KEY is missing")

    if not settings.tms_ndr_records_field:
        raise RuntimeError(
            "TMS_NDR_RECORDS_FIELD is missing"
        )

    async with TMSClient(
        base_url=settings.tms_base_url,
        api_key=settings.tms_api_key,
        timeout=settings.tms_timeout_seconds,
        max_retries=settings.tms_max_retries,
        requests_per_second=settings.tms_requests_per_second
    ) as client:

        # 1. Check NDR list
        print("\n1. Checking NDR list...")

        ndr_response = await client.request(
            "GET",
            "/v1/ndr",
            params={
                "status": "open",
                "page": 1,
                "per_page": 5
            }
        )

        parsed = parse_ndr_page(
            ndr_response,
            records_field=settings.tms_ndr_records_field
        )

        print(
            "NDR top-level fields:",
            sorted(ndr_response.keys())
        )

        print(
            "First-page record count:",
            len(parsed.records)
        )

        print("Next page:", parsed.next_page)

        if not parsed.records:
            raise RuntimeError(
                "No NDR records available for smoke testing"
            )

        print(
            "First record field names:",
            sorted(parsed.records[0].keys())
        )

        # 2. Extract an actual AWB
        print("\n2. Checking shipment...")

        test_record = next(
            (
                record
                for record in parsed.records
                if isinstance(record.get("awb"), str)
                and record["awb"].strip()
            ),
            None
        )

        if test_record is None:
            raise RuntimeError(
                "No valid AWB found in NDR records"
            )

        test_awb = test_record["awb"].strip()

        shipment_path = (
            f"/v1/shipments/{quote(test_awb, safe='')}"
        )

        shipment = await client.request(
            "GET",
            shipment_path
        )

        print(
            "Shipment response fields:",
            sorted(shipment.keys())
        )

        print("Shipment lookup successful.")

        # 3. Discover actual pincode from NDR data
        print("\n3. Discovering pincode...")

        test_pincode = next(
            (
                value
                for record in parsed.records
                if (value := find_pincode(record)) is not None
            ),
            None
        )

        if not test_pincode:
            print("No recognized pincode field found.")

            address = test_record.get("address")

            print(
                "Address type:",
                type(address).__name__
            )

            if isinstance(address, dict):
                print(
                    "Address field names:",
                    sorted(address.keys())
                )

            raise RuntimeError(
                "Could not discover a pincode. "
                "Inspect the reported address structure."
            )

        print("Pincode field discovered successfully.")

        pincode_path = (
            f"/v1/pincodes/{quote(test_pincode, safe='')}"
        )

        pincode = await client.request(
            "GET",
            pincode_path
        )

        print(
            "Pincode response fields:",
            sorted(pincode.keys())
        )

        print("\nAll three read operations completed.")

        print(
            "No customer values, AWBs, pincodes "
            "or credentials were printed."
        )

if __name__ == "__main__":
    asyncio.run(main())