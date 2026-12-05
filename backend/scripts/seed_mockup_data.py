"""CLI wrapper to populate extended multi-city hackathon mockup data and PDFs."""

import asyncio

from app.services.mockup_seed_service import populate_mockup_data


async def _main() -> None:
    summary = await populate_mockup_data()
    print(
        f"Mockup seed complete: {summary['inventory_added']} new inventory SKUs, "
        f"{summary['work_orders_added']} new work orders, "
        f"{summary['documents_added']} new SOP/RCA PDF documents."
    )


if __name__ == "__main__":
    asyncio.run(_main())
