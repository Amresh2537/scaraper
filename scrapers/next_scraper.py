"""
Next PLC scraper (next.com / next.co.uk).

Next exposes a pagination API used internally; we intercept it during page
load and fall back to HTML if the interception yields nothing.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class NextScraper(BaseScraper):
    RETAILER_KEY = "next"
    BASE_URL = "https://www.next.co.uk"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.next.co.uk/shop/department-homeware-productaffiliation-rugsrunnersdoormats/category-rugs?p=3#32",
    }

    _captured: list[dict]

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        self._captured = []

        async def on_response(response) -> None:
            if "/api/" in response.url and "products" in response.url:
                try:
                    body = await response.json()
                    self._captured.append(body)
                except Exception:
                    pass

        page.on("response", on_response)
        await page.goto(start_url, wait_until="networkidle")
        await async_page_delay()
        page.remove_listener("response", on_response)

        results = self._parse_captured(category)
        if results:
            return results

        return await super().scrape_category(page, category, start_url)

    def _parse_captured(self, category: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for payload in self._captured:
            items = self._dig_items(payload)
            for item in items:
                parsed = self._parse_item(item, category)
                if parsed.get("product_name"):
                    results.append(parsed)
        return results

    @staticmethod
    def _dig_items(payload) -> list[dict]:
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("products", "items", "results", "content"):
                val = payload.get(key)
                if isinstance(val, list):
                    return val
        return []

    def _parse_item(self, item: dict, category: str) -> dict[str, Any]:
        name = item.get("title") or item.get("name", "")
        item_id = item.get("id") or item.get("itemNumber", "")
        slug = item.get("url") or item.get("canonicalUrl", "")
        product_url = slug if slug.startswith("http") else urljoin(self.BASE_URL, slug)

        price = (
            item.get("price", {}).get("current", {}).get("text", "")
            if isinstance(item.get("price"), dict)
            else str(item.get("price", ""))
        )
        color = item.get("colour") or item.get("color", "")
        avail = "In Stock" if item.get("isAvailable") else (
            "Out of Stock" if item.get("isAvailable") is False else ""
        )

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": str(name),
            "product_url":  product_url,
            "category":     category,
            "price":        str(price),
            "material":     "",
            "color":        str(color),
            "availability": avail,
        }

    # ── HTML fallback ─────────────────────────────────────────────────────────
    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "h3[data-testid='product-title']"))
        price_el = card.select_one(sel.get("price", "span[data-testid='product-price']"))
        color_el = card.select_one(sel.get("color", "span[data-testid='colour']"))
        avail_el = card.select_one(sel.get("availability", "span[data-testid='delivery-options']"))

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
