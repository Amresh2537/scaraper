"""
Zara scraper.

Zara has a public JSON API for listing pages that returns richer data than
HTML scraping.  We attempt the API route first and fall back to HTML.

API discovery notes
-------------------
Zara exposes endpoints of the form:
  https://www.zara.com/us/en/category/{category_id}/products?ajax=true
We intercept this URL via Playwright's route interception.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

from bs4 import Tag
from playwright.async_api import Page, Route, Request

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class ZaraScraper(BaseScraper):
    RETAILER_KEY = "zara"
    BASE_URL = "https://www.zara.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.zara.com/us/en/home-living-room-rugs-l2119.html",
    }

    # Intercept Zara's internal XHR API calls
    _intercepted: list[dict] = []

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        self._intercepted.clear()

        async def handle_route(route: Route, request: Request) -> None:
            await route.continue_()

        async def capture_response(response) -> None:
            if "products" in response.url and "ajax=true" in response.url:
                try:
                    body = await response.json()
                    self._intercepted.append(body)
                except Exception:
                    pass

        page.on("response", capture_response)
        await page.goto(start_url, wait_until="networkidle")
        await async_page_delay()
        page.remove_listener("response", capture_response)

        if self._intercepted:
            results: list[dict[str, Any]] = []
            for payload in self._intercepted:
                for item in self._extract_items(payload):
                    results.append(self._parse_api_item(item, category))
            if results:
                return results

        # HTML fallback
        return await super().scrape_category(page, category, start_url)

    @staticmethod
    def _extract_items(payload: dict) -> list[dict]:
        """Navigate varying JSON shapes to find the product list."""
        if isinstance(payload, list):
            return payload
        for key in ("productGroups", "products", "items", "result"):
            if key in payload:
                val = payload[key]
                if isinstance(val, list):
                    return val
        return []

    def _parse_api_item(self, item: dict, category: str) -> dict[str, Any]:
        name = (
            item.get("name")
            or item.get("displayName")
            or item.get("description", "")
        )
        price_info = (
            item.get("price")
            or item.get("salePrice")
            or item.get("currentPrice")
            or {}
        )
        if isinstance(price_info, dict):
            price = price_info.get("value") or price_info.get("text", "")
        else:
            price = str(price_info)

        detail = item.get("detail", {}) or {}
        colors = detail.get("colors", []) or item.get("colors", [])
        color_name = ""
        if colors:
            first_color = colors[0]
            color_name = (
                first_color.get("name")
                or first_color.get("label")
                or first_color.get("text", "")
            )

        seo = item.get("seo", {}) or {}
        keyword = seo.get("keyword") or item.get("id", "")
        product_id = item.get("id", "")
        product_url = (
            f"{self.BASE_URL}/us/en/{keyword}-p{product_id}.html"
            if keyword and product_id
            else urljoin(self.BASE_URL, item.get("url", ""))
        )

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": str(name),
            "product_url":  product_url,
            "category":     category,
            "price":        str(price),
            "material":     "",
            "color":        color_name,
            "availability": "In Stock" if item.get("availability") != "out_of_stock" else "Out of Stock",
        }

    # ── HTML fallback ─────────────────────────────────────────────────────────
    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "a.product-grid-product-info__name"))
        price_el = card.select_one(sel.get("price", "span.money-amount__main"))
        color_el = card.select_one(sel.get("color", "p.product-grid-product-info__color"))
        avail_el = card.select_one(sel.get("availability", "span.product-availability"))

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
