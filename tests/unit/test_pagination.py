
import httpx
import pytest
import respx

from app.integrations.tms import TMSClient

from app.integrations.tms.pagination import (
    PaginationError,
    parse_ndr_page,
    fetch_all_ndrs
)


BASE = "https://pagination.test"


def make_client():

    return TMSClient(
        base_url=BASE,
        api_key="test-key",
        timeout=2,
        max_retries=0,
        requests_per_second=1000
    )


def record(awb, ndr_id):

    return {
        "awb": awb,
        "ndr_id": ndr_id
    }


def test_parse_valid_page():

    result = parse_ndr_page(
        {
            "items": [record("AWB1", "NDR1")],
            "next_page": 2
        },
        records_field="items"
    )

    assert len(result.records) == 1
    assert result.next_page == 2


def test_parse_final_page():

    result = parse_ndr_page(
        {
            "items": [],
            "next_page": None
        },
        records_field="items"
    )

    assert result.records == []
    assert result.next_page is None


def test_missing_records_field_fails():

    with pytest.raises(PaginationError):

        parse_ndr_page(
            {
                "data": [],
                "next_page": None
            },
            records_field="items"
        )


def test_invalid_next_page_fails():

    with pytest.raises(PaginationError):

        parse_ndr_page(
            {
                "items": [],
                "next_page": "two"
            },
            records_field="items"
        )


@pytest.mark.asyncio
async def test_fetch_multiple_pages():

    with respx.mock:

        route = respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "items": [
                            record("AWB1", "NDR1"),
                            record("AWB2", "NDR2")
                        ],
                        "next_page": 2
                    }
                ),

                httpx.Response(
                    200,
                    json={
                        "items": [
                            record("AWB3", "NDR3")
                        ],
                        "next_page": None
                    }
                )
            ]
        )

        client = make_client()

        try:

            result = await fetch_all_ndrs(
                client,
                records_field="items"
            )

            assert len(result) == 3
            assert len(route.calls) == 2

            assert route.calls[0].request.url.params["page"] == "1"
            assert route.calls[1].request.url.params["page"] == "2"

        finally:
            await client.close()


@pytest.mark.asyncio
async def test_duplicate_records_are_removed():

    with respx.mock:

        respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "items": [
                            record("AWB1", "NDR1")
                        ],
                        "next_page": 2
                    }
                ),

                httpx.Response(
                    200,
                    json={
                        "items": [
                            record("AWB1", "NDR1"),
                            record("AWB2", "NDR2")
                        ],
                        "next_page": None
                    }
                )
            ]
        )

        client = make_client()

        try:

            result = await fetch_all_ndrs(
                client,
                records_field="items"
            )

            assert len(result) == 2

        finally:
            await client.close()


@pytest.mark.asyncio
async def test_infinite_pagination_loop_is_detected():

    with respx.mock:

        respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        record("AWB1", "NDR1")
                    ],
                    "next_page": 1
                }
            )
        )

        client = make_client()

        try:

            with pytest.raises(PaginationError):

                await fetch_all_ndrs(
                    client,
                    records_field="items"
                )

        finally:
            await client.close()


@pytest.mark.asyncio
async def test_empty_final_page():

    with respx.mock:

        respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [],
                    "next_page": None
                }
            )
        )

        client = make_client()

        try:

            result = await fetch_all_ndrs(
                client,
                records_field="items"
            )

            assert result == []

        finally:
            await client.close()


@pytest.mark.asyncio
async def test_status_filter_is_sent():

    with respx.mock:

        route = respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [],
                    "next_page": None
                }
            )
        )

        client = make_client()

        try:

            await fetch_all_ndrs(
                client,
                records_field="items",
                status="open"
            )

            assert (
                route.calls[0].request.url.params["status"]
                == "open"
            )

        finally:
            await client.close()


def test_invalid_record_fails():

    with pytest.raises(PaginationError):

        parse_ndr_page(
            {
                "items": ["not-a-record"],
                "next_page": None
            },
            records_field="items"
        )
