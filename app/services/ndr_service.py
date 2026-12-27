
from app.core.config import settings

from app.integrations.tms.pagination import fetch_all_ndrs


class NDRService:

    def __init__(self, tms_client):
        self.tms = tms_client

    async def get_ndrs(self, status=None):

        records_field = (
            settings.tms_ndr_records_field.strip()
        )

        if not records_field:
            raise RuntimeError(
                "Set TMS_NDR_RECORDS_FIELD "
                "using the observed TMS response"
            )

        records = await fetch_all_ndrs(
            client=self.tms,
            records_field=records_field,
            awb_field=settings.tms_ndr_awb_field,
            ndr_id_field=settings.tms_ndr_id_field,
            status=status,
            per_page=settings.tms_ndr_page_size
        )

        return records

    async def get_open_ndrs(self):
        return await self.get_ndrs(status="open")

    async def get_closed_ndrs(self):
        return await self.get_ndrs(status="closed")
