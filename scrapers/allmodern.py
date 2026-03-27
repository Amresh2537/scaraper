"""
AllModern scraper.

AllModern is part of the Wayfair LLC group.  Wayfair exposes a GraphQL API;
we intercept responses during page navigation via Playwright.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

from bs4 import Tag
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class AllModernScraper(BaseScraper):
    RETAILER_KEY = "allmodern"
    BASE_URL = "https://www.allmodern.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.allmodern.com/rugs/sb0/rugs-c1875721.html",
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
            url = response.url
            if "graphql" in url or ("browse" in url and "json" in url):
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
                parsed = self._parse_wayfair_item(item, category)
                if parsed.get("product_name"):
                    results.append(parsed)
        return results

    @staticmethod
    def _dig_items(payload) -> list[dict]:
        """Recursively hunt for 'products' or 'items' list in JSON blob."""
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("products", "items", "results", "data"):
                val = payload.get(key)
                if isinstance(val, list):
                    return val
                if isinstance(val, dict):
                    nested = AllModernScraper._dig_items(val)
                    if nested:
                        return nested
        return []

    def _parse_wayfair_item(self, item: dict, category: str) -> dict[str, Any]:
        name = item.get("name") or item.get("productName") or item.get("title", "")
        sku = item.get("sku") or item.get("id", "")
        slug = item.get("url") or item.get("canonicalUrl", "")
        product_url = slug if slug.startswith("http") else urljoin(self.BASE_URL, slug)
        price = (
            item.get("salePrice")
            or item.get("price")
            or item.get("regularPrice")
            or ""
        )
        color = item.get("primaryColor") or item.get("color", "")
        avail = "In Stock" if item.get("inStock") else ("Out of Stock" if item.get("inStock") is False else "")

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": str(name),
            "product_url":  product_url,
            "category":     category,
            "price":        str(price),
            "material":     item.get("material") or item.get("primaryMaterial", ""),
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

        name_el  = card.select_one(sel.get("product_name", "div[data-testid='product-card-name']"))
        price_els = card.select(sel.get("price", "span[data-testid='sale-price'], span[data-testid='regular-price']"))
        color_el = card.select_one(sel.get("color", "span[data-testid='color-option-label']"))
        avail_el = card.select_one(sel.get("availability", "span[data-testid='availability']"))

        anchor = card.find("a", href=True)
        href = anchor["href"].strip() if anchor else ""
        product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        price = " / ".join(_text(p) for p in price_els if _text(p)) if price_els else ""

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": _text(name_el),
            "product_url":  product_url,
            "category":     category,
            "price":        price,
            "material":     "",
            "color":        _text(color_el),
            "availability": _text(avail_el),
        }
