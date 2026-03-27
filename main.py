"""
main.py – Product Data Extraction Controller
============================================

Entry point for the scraping pipeline.

Usage
-----
# Scrape all configured retailers
python main.py

# Scrape only specific retailers
python main.py --retailers westelm zara hm

# Export to Google Sheets as well as CSV
python main.py --gsheets

# Scrape detail pages to enrich material / colour fields
python main.py --details

# Run on a schedule (blocks)
python main.py --schedule
"""

from __future__ import annotations

import utils.clients
import utils.http_session
import utils.transport
import utils.session
import argparse
import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from tqdm import tqdm

from config.settings import ENABLED_RETAILERS, OUTPUT_DIR, PRODUCT_FIELDS, CONCURRENT_RETAILERS, DETAIL_CONCURRENCY
from scrapers import SCRAPER_REGISTRY
from storage.csv_handler import save_to_csv
from storage.gsheets_handler import save_to_google_sheets
from utils.browser import close_browser
from utils.logger import app_logger as logger


RETAILER_DISPLAY_MAP: dict[str, str] = {
    "westelm": "West Elm",
    "crateandbarrel": "Crate & Barrel",
    "article": "Article",
    "hm": "H&M",
    "johnlewis": "John Lewis",
    "zara": "Zara",
    "serenaandlily": "Serena & Lily",
    "roomandboard": "Room & Board",
    "luluandgeorgia": "Lulu and Georgia",
    "allmodern": "AllModern",
    "birchlane": "Birch Lane",
    "worldmarket": "World Market",
    "anthropologie": "Anthropologie",
    "next": "Next",
}


# ── Async scraping orchestration ──────────────────────────────────────────────

async def run_scraper(key: str, scrape_details: bool = False) -> list[dict[str, Any]]:
    """Instantiate and run a single scraper by its registry key."""
    cls = SCRAPER_REGISTRY.get(key)
    if cls is None:
        logger.error("Unknown retailer key: '%s'  – skipping.", key)
        return []
    scraper = cls()
    try:
        products = await scraper.run()
    except Exception as exc:  # noqa: BLE001
        logger.error("Scraper '%s' raised an unhandled exception: %s", key, exc, exc_info=True)
        return []

    # Optional: enrich with detail-page data
    if scrape_details and products:
        from utils.browser import browser_context  # noqa: PLC0415
        from utils.user_agents import get_random_user_agent  # noqa: PLC0415

        pending_indexes = [
            idx for idx, product in enumerate(products)
            if _needs_detail_fetch(product)
        ]
        if not pending_indexes:
            return products

        logger.info(
            "Fetching detail pages for %s (%d/%d products)…",
            key,
            len(pending_indexes),
            len(products),
        )
        async with browser_context(user_agent=get_random_user_agent()) as ctx:
            semaphore = asyncio.Semaphore(DETAIL_CONCURRENCY)
            processed = 0

            async def enrich(index: int, product: dict[str, Any]) -> tuple[int, dict[str, Any]]:
                nonlocal processed
                async with semaphore:
                    detail_page = await ctx.new_page()
                    try:
                        await scraper._stealth_page(detail_page)
                        enriched = await scraper.parse_product_detail(detail_page, product)
                        processed += 1
                        if processed % 50 == 0:
                            logger.info("  → %d/%d detail pages enriched", processed, len(pending_indexes))
                        return index, enriched
                    finally:
                        try:
                            await detail_page.close()
                        except Exception:
                            pass

            enriched_results = await asyncio.gather(
                *(enrich(i, products[i]) for i in pending_indexes),
                return_exceptions=True,
            )
            logger.info("  → All %d detail pages enriched ✓", len(pending_indexes))
            for item in enriched_results:
                if isinstance(item, Exception):
                    continue
                index, enriched_product = item
                products[index] = enriched_product

    return products


async def run(
    retailer_keys: list[str] | None = None,
    scrape_details: bool = False,
    export_gsheets: bool = False,
) -> pd.DataFrame:
    """
    Main async pipeline.

    1. Determine which retailers to scrape.
    2. Run each scraper sequentially (isolated browser contexts per retailer).
    3. Combine all product dicts into one DataFrame.
    4. Clean and deduplicate.
    5. Export to CSV (always) and Google Sheets (opt-in).

    Returns the combined DataFrame.
    """
    start_time = datetime.utcnow()
    logger.info("=" * 60)
    logger.info("Scraping run started at %s UTC", start_time.strftime("%Y-%m-%d %H:%M:%S"))

    # Determine scope
    keys: list[str] = (
        retailer_keys
        or ENABLED_RETAILERS
        or list(SCRAPER_REGISTRY.keys())
    )
    logger.info("Retailers in scope: %s", keys)

    all_products: list[dict[str, Any]] = []

    semaphore = asyncio.Semaphore(CONCURRENT_RETAILERS)

    async def run_one(key: str) -> tuple[str, list[dict[str, Any]]]:
        async with semaphore:
            logger.info("─" * 40)
            logger.info("Running scraper: %s", key)
            products = await run_scraper(key, scrape_details=scrape_details)
            logger.info("  → %d products collected from %s", len(products), key)
            return key, products

    results = await asyncio.gather(*(run_one(key) for key in keys), return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            logger.error("Retailer task failed: %s", result, exc_info=True)
            continue
        _, products = result
        all_products.extend(products)

    await close_browser()

    # ── Combine & clean ───────────────────────────────────────────────────────
    logger.info("─" * 40)
    logger.info("Total raw products: %d", len(all_products))

    if not all_products:
        logger.warning("No products collected. Writing header-only CSV output.")
        timestamp = start_time.strftime("%Y%m%d_%H%M%S")
        csv_filename = f"products_{timestamp}.csv"
        csv_path = save_to_csv([], filename=csv_filename)
        save_to_csv([], filename="products_latest.csv")
        logger.info("CSV saved: %s", csv_path)
        return pd.DataFrame(columns=PRODUCT_FIELDS)

    target_products = [_to_target_record(p) for p in all_products]
    combined_df = _build_dataframe(target_products)
    logger.info("After deduplication: %d products", len(combined_df))

    # ── Export ────────────────────────────────────────────────────────────────
    timestamp = start_time.strftime("%Y%m%d_%H%M%S")
    csv_filename = f"products_{timestamp}.csv"
    csv_path = save_to_csv(target_products, filename=csv_filename)
    logger.info("CSV saved: %s", csv_path)

    # Also write/update the canonical 'latest' file
    save_to_csv(target_products, filename="products_latest.csv")

    if export_gsheets:
        logger.info("Uploading to Google Sheets…")
        records = combined_df.to_dict("records")
        save_to_google_sheets(records)

    end_time = datetime.utcnow()
    elapsed = (end_time - start_time).total_seconds()
    logger.info("=" * 60)
    logger.info(
        "Run complete at %s UTC  |  %.1f seconds  |  %d products",
        end_time.strftime("%Y-%m-%d %H:%M:%S"),
        elapsed,
        len(combined_df),
    )

    return combined_df


# ── DataFrame helpers ─────────────────────────────────────────────────────────

def _build_dataframe(products: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert product list to a cleaned, deduplicated DataFrame."""
    df = pd.DataFrame(products)

    for col in PRODUCT_FIELDS:
        if col not in df.columns:
            df[col] = ""

    df = df[PRODUCT_FIELDS]
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())

    df = df[df["product_name"].notna() & (df["product_name"] != "")]
    df = df.drop_duplicates(subset=["retailer", "product_url"], keep="first")
    df = df.reset_index(drop=True)
    return df


def _needs_detail_fetch(product: dict[str, Any]) -> bool:
    return any(not str(product.get(field, "")).strip() for field in ("material", "color", "availability"))


def _to_target_record(product: dict[str, Any]) -> dict[str, Any]:
    """Map scraper output into the required rug schema columns."""
    raw_retailer = str(product.get("retailer", "")).strip().lower()
    retailer = RETAILER_DISPLAY_MAP.get(raw_retailer, str(product.get("retailer", "")).strip())
    product_name = str(product.get("product_name", "")).strip()
    product_url = str(product.get("product_url", "")).strip()
    category = str(product.get("category", "")).strip()
    material = str(product.get("material", "")).strip()
    color = str(product.get("color", "")).strip()
    availability = str(product.get("availability", "")).strip()
    price_text = str(product.get("price", "")).strip()
    tags: list[str] = product.get("_tags", [])

    collection_name = _extract_collection_name(product_name)

    # Use scraper-computed construction if available, else heuristic
    construction = (
        str(product.get("_construction", "")).strip()
        or _extract_construction(" ".join([product_name, material]))
    )

    # Use style hint from detail page if available, else infer
    style = (
        str(product.get("_style_hint", "")).strip()
        or _infer_style(" ".join([product_name, category, material]), tags=tags)
    )
    colors_available = _clean_colors(color)

    # Use scraper-computed price range if available (avoids size-number contamination)
    scraper_low  = str(product.get("_price_range_low",  "")).strip()
    scraper_high = str(product.get("_price_range_high", "")).strip()
    if scraper_low or scraper_high:
        price_range_low  = scraper_low
        price_range_high = scraper_high
        price_8x10 = scraper_low  # lowest size price as proxy for 8x10
    else:
        # Filter out values that look like rug sizes (< 25) to avoid contamination
        price_values = [v for v in _extract_price_values(price_text) if v >= 25]
        price_8x10       = _num_to_str(price_values[0])   if price_values else ""
        price_range_low  = _num_to_str(min(price_values)) if price_values else ""
        price_range_high = _num_to_str(max(price_values)) if price_values else ""

    on_sale = "Yes" if _is_on_sale(price_text, []) else "No"
    country_of_origin = (
        str(product.get("_country_of_origin", "")).strip()
        or _extract_country_of_origin(" ".join([material, product_name]))
    )
    in_stock = _to_in_stock_flag(availability)

    return {
        "retailer": retailer,
        "product_name": product_name,
        "product_url": product_url,
        "collection_name": collection_name,
        "construction": construction,
        "material": material,
        "style": style,
        "colors_available": colors_available,
        "price_8x10": price_8x10,
        "price_range_low": price_range_low,
        "price_range_high": price_range_high,
        "on_sale": on_sale,
        "country_of_origin": country_of_origin,
        "in_stock": in_stock,
    }


def _extract_collection_name(product_name: str) -> str:
    if not product_name:
        return ""
    m = re.search(
        r"^\s*([A-Za-z0-9&'\- ]+?)\s+(?:Rug|Runner|Hand[- ]Knotted|Hand[- ]Tufted|Hand[- ]Woven|Flatweave|Shag)\b",
        product_name,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    words = product_name.split()
    return " ".join(words[:2]).strip()


def _extract_construction(text: str) -> str:
    t = text.lower()
    mapping = [
        ("hand-knotted", ["hand-knotted", "hand knotted"]),
        ("hand-tufted", ["hand-tufted", "hand tufted"]),
        ("handwoven", ["handwoven", "hand-woven", "hand woven"]),
        ("flatweave", ["flatweave", "flat weave"]),
        ("power-loomed", ["power-loomed", "power loomed", "powerloomed"]),
        ("machine-made", ["machine-made", "machine made"]),
        ("hand-loomed", ["hand-loomed", "hand loomed"]),
        ("micro-hooked", ["micro-hooked", "micro hooked"]),
    ]
    for label, keywords in mapping:
        if any(k in t for k in keywords):
            return label
    return "Other" if text.strip() else ""


def _infer_style(text: str, tags: list[str] | None = None) -> str:
    t = text.lower() + " " + " ".join(tags or [])
    rules = [
        ("Contemporary", ["modern", "contemporary"]),
        ("Traditional", ["traditional", "persian", "vintage"]),
        ("Transitional", ["transitional"]),
        ("Solid/Textured", ["solid", "textured", "texture"]),
        ("Botanical/Floral", ["floral", "botanical"]),
        ("Geometric", ["geometric", "diamond", "chevron"]),
        ("Abstract", ["abstract"]),
        ("Natural", ["jute", "sisal", "natural"]),
        ("Performance/Outdoor", ["outdoor", "performance", "indoor/outdoor"]),
        ("Moroccan/Tribal", ["moroccan", "tribal", "berber"]),
        ("Striped", ["striped", "stripe"]),
    ]
    for style, keywords in rules:
        if any(k in t for k in keywords):
            return style
    return "Other" if text.strip() else ""


def _clean_colors(color: str) -> str:
    if not color:
        return ""
    normalized = re.sub(r"\s*[|/]\s*", ", ", color.strip())
    normalized = re.sub(r"\s*,\s*", ", ", normalized)
    return normalized.strip(", ")


def _extract_price_values(price_text: str) -> list[float]:
    if not price_text:
        return []
    nums = re.findall(r"\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?", price_text)
    values: list[float] = []
    for n in nums:
        try:
            values.append(float(n.replace(",", "")))
        except ValueError:
            continue
    return values


def _num_to_str(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _is_on_sale(price_text: str, price_values: list[float]) -> bool:
    t = price_text.lower()
    if any(k in t for k in ["sale", "was", "now", "off", "discount"]):
        return True
    return len(set(price_values)) > 1


def _extract_country_of_origin(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"made\s+in\s+([A-Za-z ]{3,30})", text, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def _to_in_stock_flag(availability: str) -> str:
    t = availability.lower().strip()
    if not t:
        return ""
    if any(k in t for k in ["out of stock", "sold out", "unavailable"]):
        return "No"
    if any(k in t for k in ["in stock", "available", "ships"]):
        return "Yes"
    return ""


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Product Data Extraction – multi-retailer scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--retailers",
        nargs="+",
        metavar="KEY",
        help=(
            "One or more retailer keys to scrape "
            f"(choices: {', '.join(sorted(SCRAPER_REGISTRY))})"
        ),
    )
    parser.add_argument(
        "--details",
        action="store_true",
        default=False,
        help="Visit each product detail page to enrich material/colour fields.",
    )
    parser.add_argument(
        "--gsheets",
        action="store_true",
        default=False,
        help="Upload results to Google Sheets after CSV export.",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        default=False,
        help="Run on a recurring schedule instead of a single pass.",
    )
    parser.add_argument(
        "--list-retailers",
        action="store_true",
        default=False,
        help="Print all available retailer keys and exit.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.list_retailers:
        print("Available retailer keys:")
        for key in sorted(SCRAPER_REGISTRY):
            print(f"  {key}")
        sys.exit(0)

    if args.schedule:
        from scheduler.cron_scheduler import start_scheduler  # noqa: PLC0415

        def _job():
            asyncio.run(
                run(
                    retailer_keys=args.retailers,
                    scrape_details=args.details,
                    export_gsheets=args.gsheets,
                )
            )

        start_scheduler(job_fn=_job, run_immediately=True)
    else:
        asyncio.run(
            run(
                retailer_keys=args.retailers,
                scrape_details=args.details,
                export_gsheets=args.gsheets,
            )
        )


if __name__ == "__main__":
    main()
