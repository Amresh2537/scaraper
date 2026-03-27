"""
World Market (Cost Plus World Market) scraper.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag

from scrapers.base_scraper import BaseScraper, _text


class WorldMarketScraper(BaseScraper):
    RETAILER_KEY = "worldmarket"
    BASE_URL = "https://www.worldmarket.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.worldmarket.com/c/rugs/",
    }

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "a.product-name"))
        price_el = card.select_one(sel.get("price", "span.price"))
        color_el = card.select_one(sel.get("color", "span.color-swatch-label"))
        avail_el = card.select_one(sel.get("availability", "p.availability"))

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
