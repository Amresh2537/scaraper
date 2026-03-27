from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from main import _to_target_record
from config.settings import DETAIL_CONCURRENCY
from scrapers.luluandgeorgia import LuluAndGeorgiaScraper
from utils.browser import browser_context, close_browser
from utils.user_agents import get_random_user_agent


async def run_preview() -> None:
    scraper = LuluAndGeorgiaScraper()
    products = await scraper.run()
    sample = products[:10]

    if sample:
        # Parallel detail page enrichment for speed
        async with browser_context(user_agent=get_random_user_agent()) as ctx:
            semaphore = asyncio.Semaphore(DETAIL_CONCURRENCY)

            async def enrich(index: int, product: dict) -> tuple[int, dict]:
                async with semaphore:
                    detail_page = await ctx.new_page()
                    try:
                        await scraper._stealth_page(detail_page)
                        enriched = await scraper.parse_product_detail(detail_page, product)
                        return index, enriched
                    finally:
                        try:
                            await detail_page.close()
                        except Exception:
                            pass

            enriched_results = await asyncio.gather(
                *(enrich(i, sample[i]) for i in range(len(sample))),
                return_exceptions=True,
            )
            for item in enriched_results:
                if isinstance(item, Exception):
                    continue
                index, enriched_product = item
                sample[index] = enriched_product

    rows = [_to_target_record(product) for product in sample]
    print(json.dumps(rows, indent=2, ensure_ascii=False))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = Path(f"data/output/luluandgeorgia_preview_{timestamp}.csv")
    pd.DataFrame(rows).to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"\nSaved preview CSV: {output_path.resolve()}")

    await close_browser()


if __name__ == "__main__":
    asyncio.run(run_preview())