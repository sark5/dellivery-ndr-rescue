
import asyncio
import json
import sys
from pathlib import Path

# Step 1: Locate the project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Step 2: Add project root to Python import path
sys.path.insert(0, str(PROJECT_ROOT))

# Step 3: Import project modules AFTER setting the path
from app.core.config import settings
from app.integrations.tms import TMSClient


async def main():

    if not settings.tms_api_key:
        raise RuntimeError(
            "Set TMS_API_KEY in .env first"
        )

    payload = {
        "reason_code": "CUSTOMER_NOT_REACHABLE",
        "language": "en",
        "customer_name": "Local Test Customer"
    }

    async with TMSClient(
        base_url=settings.tms_base_url,
        api_key=settings.tms_api_key,
        timeout=settings.tms_timeout_seconds,
        max_retries=settings.tms_max_retries,
        requests_per_second=settings.tms_requests_per_second
    ) as tms:

        # Avoid duplicate NDR creation through automatic retries.
        result = await tms.request(
            "POST",
            "/v1/sandbox/ndr",
            json=payload
        )

        print("Created test NDR:")

        print(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
