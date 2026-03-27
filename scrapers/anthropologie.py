"""
Anthropologie scraper.

Anthropologie is part of the URBN family and shares its product API.
The API returns JSON with product details when accessed directly.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

from bs4 import Tag
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class AnthropologieScraper(BaseScraper):
    RETAILER_KEY = "anthropologie"
    BASE_URL = "https://www.anthropologie.com"

    # URBN product listing API
    _API_URL = (
        "https://www.anthropologie.com/api/catalog/products"
        "?sale=false&start={start}&end={end}&category={cat}"
    )

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.anthropologie.com/anthrohome/collection-rugs",
    }

    # Internal URBN category IDs
    _CAT_IDS: dict[str, str] = {
        "Rugs": "7000011",
    }

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        cat_id = self._CAT_IDS.get(category)
        if cat_id:
            results = await self._scrape_via_api(page, category, cat_id)
            if results:
                return results
        return await super().scrape_category(page, category, start_url)

    async def _scrape_via_api(
        self,
        page: Page,
        category: str,
        cat_id: str,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        start, batch = 0, 48

        while True:
            url = self._API_URL.format(start=start, end=start + batch - 1, cat=cat_id)
            try:
                await page.goto(url, wait_until="domcontentloaded")
                raw = await page.inner_text("body")
                data = json.loads(raw)
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Anthropologie API failed: %s", exc)
                break

            products = (
                data.get("products")
                or data.get("items")
                or data.get("results")
                or []
            )
            if not products:
                break

            for item in products:
                results.append(self._parse_api_item(item, category))

            if len(products) < batch:
                break
            start += batch
            await async_page_delay()

        return results

    def _parse_api_item(self, item: dict, category: str) -> dict[str, Any]:
        name = item.get("displayName") or item.get("name", "")
        product_id = item.get("id") or item.get("productId", "")
        slug = item.get("slug") or item.get("uri", "")
        product_url = (
            urljoin(self.BASE_URL, slug) if slug else
            (f"{self.BASE_URL}/shop/{product_id}.html" if product_id else "")
        )

        price = (
            item.get("salePrice")
            or item.get("listPrice")
            or item.get("price", "")
        )
        colors = item.get("colors") or item.get("colorSwatches", [])
        color = (
            colors[0].get("name", "") if colors and isinstance(colors[0], dict)
            else (colors[0] if colors else "")
        )
        avail = item.get("availability") or item.get("availabilityStatus", "")

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": str(name),
            "product_url":  str(product_url),
            "category":     category,
            "price":        str(price),
            "material":     "",
            "color":        str(color),
            "availability": str(avail),
        }

    # ── HTML fallback ─────────────────────────────────────────────────────────
    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "p[data-test='product-name']"))
        price_el = card.select_one(sel.get("price", "div[data-test='product-price']"))
        color_el = card.select_one(sel.get("color", "span[data-test='color-name']"))
        avail_el = card.select_one(sel.get("availability", "span[data-test='availability']"))

        anchor = card.find("a", href=True)
        href = anchor["href"].strip() if anchor else ""
        product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": _text(name_el),
            "product_url":  product_url,
            "category":     category,
            "price":        _text(price_el),
            "material":     "",
            "color":        _text(color_el),
            "availability": _text(avail_el),
        }
