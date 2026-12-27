
import asyncio

from app.core.config import settings
from app.integrations.tms import TMSClient
from app.services.ndr_service import NDRService


async def main():

    if not settings.tms_api_key:
        raise RuntimeError("Missing TMS_API_KEY")

    if not settings.tms_ndr_records_field:
        raise RuntimeError(
            "Missing TMS_NDR_RECORDS_FIELD. "
            "Inspect the sandbox response first."
        )

    async with TMSClient(
        base_url=settings.tms_base_url,
        api_key=settings.tms_api_key,
        timeout=settings.tms_timeout_seconds,
        max_retries=settings.tms_max_retries,
        requests_per_second=settings.tms_requests_per_second
    ) as client:

        service = NDRService(client)

        records = await service.get_open_ndrs()

        print("\nNDR ingestion completed.")

        print("Unique records:", len(records))

        print(
            "Unique AWBs:",
            len({x["awb"] for x in records})
        )

        print(
            "Unique NDR IDs:",
            len({x["ndr_id"] for x in records})
        )

        print("\nIngestion verification:")

        print(
            "No duplicate identities:",
            len(records) == len({
                (x["awb"], x["ndr_id"])
                for x in records
            })
        )


if __name__ == "__main__":
    asyncio.run(main())
