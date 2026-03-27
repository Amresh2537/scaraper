#!/usr/bin/env python3
"""
Fast full extraction for Lulu & Georgia rugs.
Uses pure HTTP (httpx) — no browser. All 756 products in ~60 seconds.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from bs4 import BeautifulSoup
from tqdm import tqdm

BASE_URL  = "https://www.luluandgeorgia.com"
ENDPOINT  = BASE_URL + "/collections/rugs/products.json?limit=250&page={page}"
DETAIL_CONCURRENCY = 20

PRODUCT_FIELDS = [
    "retailer", "product_name", "product_url", "collection_name",
    "construction", "material", "style", "colors_available",
    "price_8x10", "price_range_low", "price_range_high",
    "on_sale", "country_of_origin", "in_stock",
]

MAT_KEYWORDS = {
    "wool","cotton","jute","sisal","polyester","viscose","silk","nylon",
    "polypropylene","acrylic","chenille","linen","bamboo","seagrass",
    "leather","recycled","hemp","rayon","tencel","felt",
}
CONST_MAP = [
    ("hand-knotted", ["hand-knotted","hand knotted"]),
    ("hand-tufted",  ["hand-tufted","hand tufted"]),
    ("handwoven",    ["handwoven","hand-woven","hand woven"]),
    ("flatweave",    ["flatweave","flat weave"]),
    ("power-loomed", ["power-loomed","power loomed"]),
    ("machine-made", ["machine-made","machine made"]),
    ("hand-loomed",  ["hand-loomed","hand loomed"]),
]
STYLE_RULES = [
    ("Traditional",         ["traditional","persian","vintage","distressed","oriental"]),
    ("Contemporary",        ["modern","contemporary","minimalist"]),
    ("Geometric",           ["geometric","diamond","chevron"]),
    ("Botanical/Floral",    ["floral","botanical"]),
    ("Natural",             ["jute","sisal","natural fibers","organic"]),
    ("Moroccan/Tribal",     ["moroccan","tribal","berber","kilim"]),
    ("Solid/Textured",      ["solid","textured","texture","plush"]),
    ("Performance/Outdoor", ["outdoor","performance","indoor/outdoor"]),
    ("Striped",             ["striped","stripe"]),
]

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}


# ── Parsers ────────────────────────────────────────────────────────────────────

def _extract_material_from_detail(text: str) -> str:
    """Try multiple patterns to find material from a product detail page text."""
    # 1. content: 100% Polyester
    m = re.search(
        r"content\s*:\s*([^\n\r]{3,150}?)(?=\s*(?:material\s*:|construction|backing|care|rug\s+thickness|dimensions?|\Z))",
        text, re.IGNORECASE,
    )
    if m:
        return m.group(1).strip().rstrip(",;: ")
    # 2. pile: 100% Wool backing
    m = re.search(r"pile\s*:\s*([\d%\sA-Za-z,/]+?)(?:\s*backing|\.|$)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # 3. percentage composition
    m = re.search(r"(\d{1,3}%\s*[A-Za-z]+(?:\s*[,/]\s*\d{1,3}%\s*[A-Za-z]+)+)", text)
    if m:
        return m.group(1).strip()
    # 4. single percentage: 100% Wool
    m = re.search(r"(100%\s*[A-Za-z]+)", text)
    if m:
        return m.group(1).strip()
    return ""


def _extract_construction_from_detail(text: str) -> str:
    m = re.search(r"construction\s*(?:details)?\s*:\s*([^\n\r]{5,200})", text, re.IGNORECASE)
    if m:
        low = m.group(1).lower()
        for label, kws in CONST_MAP:
            if any(k in low for k in kws):
                return label
    low = text.lower()
    for label, kws in CONST_MAP:
        if any(k in low for k in kws):
            return label
    return ""


def _parse_detail_page(html: str, record: dict) -> dict:
    """Enrich a record with data from the rendered product detail page."""
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ")

    material     = _extract_material_from_detail(text)
    construction = _extract_construction_from_detail(text)

    # country of origin
    coo = re.search(r"(?:made\s+in|country\s+of\s+origin)\s*[:\s]+([A-Za-z ]{3,30}?)(?:[.,\n]|$)", text, re.IGNORECASE)
    country = coo.group(1).strip() if coo else ""

    # color from image alt if missing
    color = record.get("colors_available", "")
    if not color:
        for img in soup.select("img[alt]"):
            alt = img["alt"].lower()
            color_words = ["ivory","cream","beige","grey","gray","blue","navy","green","sage",
                           "red","rust","pink","black","white","brown","tan","natural","multi",
                           "blush","charcoal","slate","sand","dark","light"]
            if any(c in alt for c in color_words):
                m = re.search(
                    r"(?:ivory|cream|beige|grey|gray|blue|navy|green|sage|olive|red|rust|pink|"
                    r"black|white|brown|tan|natural|multi|blush|charcoal|slate|sand|dark|light)"
                    r"(?:\s+[a-z\-]+)?",
                    alt, re.IGNORECASE,
                )
                if m:
                    color = m.group(0).title()
                    break

    if material:
        record["material"] = material
    if construction:
        record["construction"] = construction
    if country:
        record["country_of_origin"] = country
    if color:
        record["colors_available"] = color
    return record


def _parse_api_item(item: dict) -> dict[str, Any]:
    """Parse a Shopify JSON product item into a partial record (no detail page yet)."""
    handle   = item.get("handle", "")
    title    = item.get("title", "")
    tags     = [t.lower().strip() for t in item.get("tags", [])]
    variants = item.get("variants", [])
    options  = {o["name"].lower(): o["values"] for o in item.get("options", [])}

    # Price
    price_first = str(variants[0].get("price", "")) if variants else ""
    rug_prices  = [float(v["price"]) for v in variants if float(v.get("price") or 0) >= 25]
    price_low   = str(int(min(rug_prices))) if rug_prices else price_first
    price_high  = str(int(max(rug_prices))) if rug_prices else price_first
    on_sale     = "Yes" if any(v.get("compare_at_price") for v in variants) else "No"

    # Colors from options
    color = ", ".join(options.get("color", options.get("colour", [])))
    if not color:
        color_tags = [t for t in tags if any(c in t for c in [
            "ivory","beige","cream","grey","gray","blue","green","red","rust","pink",
            "black","white","brown","navy","sage","olive","terracotta","natural","multi",
            "blush","charcoal","slate","tan","sand",
        ])]
        color = ", ".join(t.replace("-", " ").title() for t in color_tags)

    # Construction/style from body_html description
    body  = item.get("body_html", "")
    bdesc = BeautifulSoup(body, "lxml").get_text(" ", strip=True) if body else ""
    bdesc_low = (bdesc + " " + " ".join(tags)).lower()

    construction = ""
    for label, kws in CONST_MAP:
        if any(k in bdesc_low for k in kws):
            construction = label
            break
    if not construction:
        # check tags explicitly
        const_labels = {lbl for lbl, _ in CONST_MAP}
        for tag in tags:
            if tag.replace(" ", "-") in const_labels or tag in const_labels:
                construction = tag.replace(" ", "-")
                break

    style = ""
    combined = (title + " " + bdesc + " " + " ".join(tags)).lower()
    for label, kws in STYLE_RULES:
        if any(k in combined for k in kws):
            style = label
            break
    if not style:
        style = "Other"
    if not construction:
        construction = "Other"

    # Collection name
    m = re.search(
        r"^\s*(.+?)\s+(?:Rug|Runner|Hand[- ]Knotted|Hand[- ]Tufted|Flatweave|Handwoven|Shag)\b",
        title, re.IGNORECASE,
    )
    collection = m.group(1).strip() if m else " ".join(title.split()[:2])

    return {
        "retailer":          "Lulu and Georgia",
        "product_name":      title,
        "product_url":       f"{BASE_URL}/products/{handle}",
        "collection_name":   collection,
        "construction":      construction,
        "material":          "",   # filled by detail page
        "style":             style,
        "colors_available":  color,
        "price_8x10":        price_low,
        "price_range_low":   price_low,
        "price_range_high":  price_high,
        "on_sale":           on_sale,
        "country_of_origin": "",  # filled by detail page
        "in_stock":          "Yes" if any(v.get("available") for v in variants) else "No",
    }


# ── HTTP fetch helpers ─────────────────────────────────────────────────────────

async def fetch_all_api_products(client: httpx.AsyncClient) -> list[dict]:
    all_items: list[dict] = []
    page = 1
    while True:
        r = await client.get(ENDPOINT.format(page=page))
        r.raise_for_status()
        products = r.json().get("products", [])
        if not products:
            break
        all_items.extend(products)
        print(f"  Page {page}: {len(all_items)} products fetched", flush=True)
        if len(products) < 250:
            break
        page += 1
    return all_items


async def enrich_detail(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    record: dict,
    bar: tqdm,
) -> dict:
    async with sem:
        try:
            r = await client.get(record["product_url"])
            enriched = _parse_detail_page(r.text, record)
        except Exception:
            enriched = record
        bar.update(1)
        return enriched


# ── Main ───────────────────────────────────────────────────────────────────────

async def main() -> None:
    output_dir = Path("data/output")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 70)
    print("  LULU & GEORGIA — FULL RUG EXTRACTION")
    print("=" * 70)
    print(f"  Method : Pure HTTP (no browser)")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70 + "\n")

    async with httpx.AsyncClient(headers=BROWSER_HEADERS, timeout=30, follow_redirects=True) as client:

        # ── Step 1: Fetch listing via Shopify JSON API ─────────────────────
        print("STEP 1 — Fetching product list from API...")
        raw_items = await fetch_all_api_products(client)
        print(f"\n  {len(raw_items)} products found\n")

        # ── Step 2: Parse listing data ────────────────────────────────────
        print("STEP 2 — Parsing listing data...")
        records = [_parse_api_item(item) for item in raw_items]
        print(f"  Done\n")

        # ── Step 3: Parallel detail page enrichment (material + country) ──
        print(f"STEP 3 — Fetching detail pages ({DETAIL_CONCURRENCY} parallel)...")
        sem = asyncio.Semaphore(DETAIL_CONCURRENCY)
        tasks = []
        with tqdm(total=len(records), desc="  Extracting", unit="products",
                  bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]",
                  ncols=72) as bar:
            tasks = [enrich_detail(client, sem, rec, bar) for rec in records]
            records = list(await asyncio.gather(*tasks))

    # ── Step 4: Save ──────────────────────────────────────────────────────
    df = pd.DataFrame(records, columns=PRODUCT_FIELDS)
    timestamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path   = output_dir / f"luluandgeorgia_full_{timestamp}.csv"
    latest     = output_dir / "products_latest.csv"
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    try:
        df.to_csv(latest, index=False, encoding="utf-8-sig")
    except PermissionError:
        fallback = output_dir / f"products_latest_{timestamp}.csv"
        df.to_csv(fallback, index=False, encoding="utf-8-sig")
        latest = fallback

    # ── Summary ───────────────────────────────────────────────────────────
    print(f"\n{'=' * 70}")
    print(f"  COMPLETE — {len(df)} products")
    print(f"{'=' * 70}")
    print(f"  {'Column':<24} {'Filled':>8} / {len(df):<6} {'%':>5}")
    print(f"  {'-' * 52}")
    for col in PRODUCT_FIELDS:
        cnt = int(df[col].astype(str).str.strip().ne("").sum())
        pct = 100 * cnt / len(df) if len(df) else 0
        flag = "!" if pct < 50 else " "
        print(f"  {flag} {col:<24} {cnt:>8} / {len(df):<6} {pct:>4.0f}%")
    print(f"\n  Saved: {out_path}")
    print(f"  Saved: {latest}")
    elapsed = (datetime.now() - datetime.strptime(datetime.now().strftime("%Y%m%d"), "%Y%m%d"))
    print(f"{'=' * 70}\n")


if __name__ == "__main__":
    asyncio.run(main())


import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from bs4 import BeautifulSoup
from tqdm import tqdm

BASE_URL = "https://www.luluandgeorgia.com"
COLLECTION = "rugs"
ENDPOINT = f"{BASE_URL}/collections/{COLLECTION}/products.json?limit=250&page={{page}}"

PRODUCT_FIELDS = [
    "retailer", "product_name", "product_url", "collection_name",
    "construction", "material", "style", "colors_available",
    "price_8x10", "price_range_low", "price_range_high",
    "on_sale", "country_of_origin", "in_stock",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}
DETAIL_CONCURRENCY = 20  # parallel detail page fetches


def _parse_detail_html(html: str) -> dict[str, str]:
    """Extract material, construction, country_of_origin from a product detail page."""
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ")
    result: dict[str, str] = {}

    # content: / material: label (structured Details section)
    m = re.search(r"content\s*:\s*([^\n]{3,150}?)(?=\s*(?:material|construction|backing|care|rug thickness|dimension|\n\n))", text, re.IGNORECASE)
    if m:
        result["material"] = m.group(1).strip().rstrip(",;: ")

    if not result.get("material"):
        m = re.search(r"pile\s*:\s*([\d% A-Za-z,/]+?)(?:\s*backing|\.|$)", text, re.IGNORECASE)
        if m:
            result["material"] = m.group(1).strip()

    if not result.get("material"):
        m = re.search(r"(\d{1,3}%\s*[A-Za-z]+(?:[,/ ]+\d{1,3}%\s*[A-Za-z]+)*)", text)
        if m:
            result["material"] = m.group(1).strip()

    # construction details label
    m = re.search(r"construction\s*(?:details)?\s*:\s*([^\n]{5,120})", text, re.IGNORECASE)
    if m:
        cd = m.group(1).lower()
        for label, kws in CONST_MAP:
            if any(k in cd for k in kws):
                result["construction"] = label
                break

    # country of origin
    m = re.search(r"(?:made\s+in|country[:\s]+)([A-Za-z ]{3,30?)(?:[.,\n]|$)", text, re.IGNORECASE)
    if m:
        result["country_of_origin"] = m.group(1).strip()

    return result


def _parse_body_html(body: str) -> dict[str, str]:
    """Extract material, construction, country_of_origin, style from body_html."""
    if not body:
        return {}
    soup = BeautifulSoup(body, "lxml")
    text = soup.get_text(" ", strip=True)
    result: dict[str, str] = {}

    # ── Material ─────────────────────────────────────────────────────────────
    # 1. content: label (Shopify standard)
    m = re.search(
        r"content\s*:\s*([\d% A-Za-z,/;]+?)(?:\s*(?:material|construction|backing|care|\n|$))",
        text, re.IGNORECASE
    )
    if m:
        result["material"] = m.group(1).strip().rstrip(",; ")
    if not result.get("material"):
        # 2. Percentage composition
        m = re.search(r"(\d{1,3}%\s*[A-Za-z]+(?:[,/ ]+\d{1,3}%\s*[A-Za-z]+)*)", text)
        if m:
            result["material"] = m.group(1).strip()
    if not result.get("material"):
        # 3. "pile: 100% Wool"
        m = re.search(r"pile\s*:\s*([\d% A-Za-z,/]+?)(?:backing|foundation|\.|$)", text, re.IGNORECASE)
        if m:
            result["material"] = m.group(1).strip()
    if not result.get("material"):
        # 4. scan elements for any material keyword
        for el in soup.find_all(["li", "p", "td"]):
            t = el.get_text(" ", strip=True)
            if 5 < len(t) < 150 and any(k in t.lower() for k in MAT_KEYWORDS):
                result["material"] = t
                break

    # ── Construction ─────────────────────────────────────────────────────────
    low = text.lower()
    # Check "construction details:" label first
    cd = re.search(r"construction\s*(?:details)?\s*:\s*([^\n.]{5,120})", text, re.IGNORECASE)
    if cd:
        cd_text = cd.group(1).lower()
        for label, kws in CONST_MAP:
            if any(k in cd_text for k in kws):
                result["construction"] = label
                break
    if not result.get("construction"):
        for label, kws in CONST_MAP:
            if any(k in low for k in kws):
                result["construction"] = label
                break

    # ── Country of origin ────────────────────────────────────────────────────
    m = re.search(r"(?:made\s+in|country\s+of\s+origin)[:\s]+([A-Za-z ]{3,30}?)(?:[.,\n]|$)", text, re.IGNORECASE)
    if m:
        result["country_of_origin"] = m.group(1).strip()

    # ── Style ────────────────────────────────────────────────────────────────
    for label, kws in STYLE_RULES:
        if any(k in low for k in kws):
            result["style"] = label
            break

    return result


def _parse_item(item: dict) -> dict[str, Any]:
    """Convert a single Shopify product JSON into the 14-column rug record."""
    handle = item.get("handle", "")
    title = item.get("title", "")
    tags = [t.lower().strip() for t in item.get("tags", [])]
    variants = item.get("variants", [])
    options = {opt["name"].lower(): opt["values"] for opt in item.get("options", [])}

    # ── Price ─────────────────────────────────────────────────────────────────
    price_first = str(variants[0].get("price", "")) if variants else ""
    rug_prices = []
    for v in variants:
        try:
            p = float(v.get("price") or 0)
            if p >= 25:
                rug_prices.append(p)
        except (ValueError, TypeError):
            pass
    price_low  = str(int(min(rug_prices))) if rug_prices else price_first
    price_high = str(int(max(rug_prices))) if rug_prices else price_first
    on_sale    = "Yes" if any(v.get("compare_at_price") for v in variants) else "No"

    # ── Colors ────────────────────────────────────────────────────────────────
    color_vals = options.get("color", options.get("colour", []))
    color = ", ".join(color_vals)
    if not color:
        color_tags = [
            t for t in tags if any(c in t for c in [
                "ivory","beige","cream","grey","gray","blue","green","red","rust",
                "pink","black","white","brown","navy","sage","olive","terracotta",
                "natural","multi","blush","charcoal","slate","tan","sand",
            ])
        ]
        color = ", ".join(t.replace("-", " ").title() for t in color_tags)

    # ── body_html analysis ────────────────────────────────────────────────────
    body_data = _parse_body_html(item.get("body_html", ""))
    material         = body_data.get("material", "")
    construction     = body_data.get("construction", "")
    country_of_origin = body_data.get("country_of_origin", "")
    style            = body_data.get("style", "")

    # ── Fallback to tags for construction/material ─────────────────────────
    if not construction:
        const_labels = {label for label, _ in CONST_MAP}
        for tag in tags:
            norm = tag.replace(" ", "-")
            if norm in const_labels or tag in const_labels:
                construction = norm
                break
    if not material:
        for tag in tags:
            if any(m in tag for m in MAT_KEYWORDS):
                material = re.sub(r"[-_]", " ", tag).title()
                break

    # ── Fallback style from tags / title ─────────────────────────────────────
    if not style:
        combined = (title + " " + " ".join(tags)).lower()
        for label, kws in STYLE_RULES:
            if any(k in combined for k in kws):
                style = label
                break
    if not style:
        style = "Other"
    if not construction:
        construction = "Other"

    # ── Collection name from title ─────────────────────────────────────────
    m = re.search(
        r"^\s*(.+?)\s+(?:Rug|Runner|Hand[- ]Knotted|Hand[- ]Tufted|Flatweave|Handwoven|Shag)\b",
        title, re.IGNORECASE,
    )
    collection_name = m.group(1).strip() if m else " ".join(title.split()[:2])

    return {
        "retailer":         "Lulu and Georgia",
        "product_name":     title,
        "product_url":      f"{BASE_URL}/products/{handle}",
        "collection_name":  collection_name,
        "construction":     construction,
        "material":         material,
        "style":            style,
        "colors_available": color,
        "price_8x10":       price_low,
        "price_range_low":  price_low,
        "price_range_high": price_high,
        "on_sale":          on_sale,
        "country_of_origin": country_of_origin,
        "in_stock":         "Yes" if any(v.get("available") for v in variants) else "No",
    }


async def fetch_all_products() -> list[dict]:
    """Fetch all pages from the Shopify JSON API using async HTTP."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }
    all_items: list[dict] = []
    page = 1

    async with httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=True) as client:
        while True:
            url = ENDPOINT.format(page=page)
            resp = await client.get(url)
            resp.raise_for_status()
            products = resp.json().get("products", [])
            if not products:
                break
            all_items.extend(products)
            print(f"  Fetched page {page} → {len(all_items)} products so far", flush=True)
            if len(products) < 250:
                break
            page += 1

    return all_items


async def main() -> None:
    output_dir = Path("data/output")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 70)
    print("  LULU & GEORGIA — FULL RUG EXTRACTION (FAST MODE)")
    print("=" * 70)
    print("  Method: Shopify JSON API (pure HTTP, no browser)")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70 + "\n")

    # ── Step 1: Fetch all API pages ───────────────────────────────────────────
    print("⬇ Fetching product listing from API...")
    raw_items = await fetch_all_products()
    print(f"\n✓ {len(raw_items)} products fetched from Shopify API\n")

    # ── Step 2: Parse all items with progress bar ─────────────────────────────
    print("⚙ Parsing all products (material, construction, style, colors)...")
    records: list[dict] = []
    with tqdm(total=len(raw_items), desc="Extracting", unit="products",
              bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]",
              ncols=80) as bar:
        for item in raw_items:
            records.append(_parse_item(item))
            bar.update(1)

    # ── Step 3: Save CSV ──────────────────────────────────────────────────────
    df = pd.DataFrame(records, columns=PRODUCT_FIELDS)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = output_dir / f"luluandgeorgia_full_{timestamp}.csv"
    latest_path = output_dir / "products_latest.csv"

    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    df.to_csv(latest_path, index=False, encoding="utf-8-sig")

    # ── Summary ───────────────────────────────────────────────────────────────
    filled = {col: int(df[col].astype(str).str.strip().ne("").sum()) for col in PRODUCT_FIELDS}
    print(f"\n{'=' * 70}")
    print(f"  ✅ EXTRACTION COMPLETE — {len(df)} products")
    print(f"{'=' * 70}")
    print(f"  {'Column':<22} {'Filled':>8} / {len(df):<6}  {'%':>5}")
    print(f"  {'-'*50}")
    for col, cnt in filled.items():
        pct = 100 * cnt / len(df) if len(df) else 0
        flag = "⚠" if pct < 50 else "✓"
        print(f"  {flag} {col:<22} {cnt:>8} / {len(df):<6}  {pct:>4.0f}%")
    print(f"\n  CSV: {out_path.resolve()}")
    print(f"  CSV: {latest_path.resolve()}")
    print(f"{'=' * 70}\n")


if __name__ == "__main__":
    asyncio.run(main())

