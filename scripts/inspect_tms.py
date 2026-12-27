
import asyncio
import json

from app.core.config import settings

from app.integrations.tms import TMSClient

def show(title, data):

    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

    print(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False
        )
    )

async def main():

    awb = input("Enter synthetic AWB: ").strip()

    pincode = input(
        "Enter test shipment pincode (6 digits): "
    ).strip()

    if not awb:
        raise ValueError("AWB is required")

    if not (
        len(pincode) == 6
        and pincode.isdigit()
        and not pincode.startswith("0")
    ):
        raise ValueError("Invalid pincode format")

    async with TMSClient(
        base_url=settings.tms_base_url,
        api_key=settings.tms_api_key,
        timeout=settings.tms_timeout_seconds,
        max_retries=settings.tms_max_retries,
        requests_per_second=settings.tms_requests_per_second
    ) as tms:

        ndr_response = await tms.request(
            "GET",
            "/v1/ndr",
            params={
                "status": "open",
                "page": 1,
                "per_page": 5
            }
        )

        show(
            "NDR LIST RESPONSE",
            ndr_response
        )

        shipment_response = await tms.request(
            "GET",
            f"/v1/shipments/{awb}"
        )

        show(
            "SHIPMENT RESPONSE",
            shipment_response
        )

        pincode_response = await tms.request(
            "GET",
            f"/v1/pincodes/{pincode}"
        )

        show(
            "PINCODE RESPONSE",
            pincode_response
        )

if __name__ == "__main__":
    asyncio.run(main())