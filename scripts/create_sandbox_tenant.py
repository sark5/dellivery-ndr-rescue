
import asyncio
import json
import sys
from pathlib import Path
import httpx
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Add project root to Python's import search path
sys.path.insert(0, str(PROJECT_ROOT))
from app.core.config import settings

async def main():

    url = (
        settings.tms_base_url.rstrip("/")
        + "/v1/sandbox/tenants"
    )

    payload = {
        "name": "ndr-rescue-development"
    }

    async with httpx.AsyncClient(timeout=20) as client:

        response = await client.post(
            url,
            json=payload
        )

        print("HTTP status:", response.status_code)

        response.raise_for_status()

        data = response.json()

        print("\nSandbox tenant response:")

        print(
            json.dumps(
                data,
                indent=2,
                ensure_ascii=False
            )
        )

        print(
            "\nIMPORTANT: Store the returned API key "
            "in your local .env file."
        )

if __name__ == "__main__":
    asyncio.run(main())