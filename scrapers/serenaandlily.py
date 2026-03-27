"""
Serena & Lily scraper.

Serena & Lily is a Shopify-based store.  Shopify exposes a native JSON
endpoint (<collection_url>/products.json) which we consume directly.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

from bs4 import Tag
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class SerenaAndLilyScraper(BaseScraper):
    RETAILER_KEY = "serenaandlily"
    BASE_URL = "https://www.serenaandlily.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.serenaandlily.com/category/rugs-shop-all",
    }

    # Shopify JSON endpoint pattern
    _JSON_ENDPOINT = "{collection_url}/products.json?limit=250&page={page}"

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        """Use Shopify's products.json API."""
        results: list[dict[str, Any]] = []
        pnum = 1

        while True:
            api_url = self._JSON_ENDPOINT.format(
                collection_url=start_url.rstrip("/"),
                page=pnum,
            )
            self.logger.debug("Shopify API page %d: %s", pnum, api_url)
            try:
                await page.goto(api_url, wait_until="domcontentloaded")
                raw = await page.inner_text("body")
                data = json.loads(raw)
                products = data.get("products", [])
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Shopify API failed: %s", exc)
                break

            if not products:
                break

            for item in products:
                results.append(self._parse_shopify_item(item, category))

            if len(products) < 250:
                break
            pnum += 1
            await async_page_delay()

        if not results:
            # HTML fallback
            return await super().scrape_category(page, category, start_url)
        return results

    def _parse_shopify_item(self, item: dict, category: str) -> dict[str, Any]:
        handle = item.get("handle", "")
        product_url = f"{self.BASE_URL}/products/{handle}" if handle else ""

        variants = item.get("variants", [])
        price = str(variants[0].get("price", "")) if variants else ""

        options = {opt["name"]: opt["values"] for opt in item.get("options", [])}
        color = ", ".join(options.get("Color", options.get("Colour", [])))
        material = ""
        body = item.get("body_html", "")
        if body:
            soup_body = __import__("bs4").BeautifulSoup(body, "lxml")
            # Look for a Material or Fabric mention in the description
            for li in soup_body.find_all("li"):
                text = li.get_text()
                if "material" in text.lower() or "fabric" in text.lower():
                    material = text.strip()
                    break

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": item.get("title", ""),
            "product_url":  product_url,
            "category":     category,
            "price":        price,
            "material":     material,
            "color":        color,
            "availability": "In Stock" if any(
                v.get("available") for v in variants
            ) else "Out of Stock",
        }

    # ── HTML fallback ─────────────────────────────────────────────────────────
    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "a.product-item__title"))
        price_el = card.select_one(sel.get("price", "span.product-item__price"))
        color_el = card.select_one(sel.get("color", "div.swatch-label"))
        avail_el = card.select_one(sel.get("availability", "span.availability"))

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
