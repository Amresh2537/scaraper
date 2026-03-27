"""
John Lewis scraper.

John Lewis uses a mix of SSR and client-side rendering via React.
Playwright handles JS rendering; BeautifulSoup parses the result.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag

from scrapers.base_scraper import BaseScraper, _text


class JohnLewisScraper(BaseScraper):
    RETAILER_KEY = "johnlewis"
    BASE_URL = "https://www.johnlewis.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.johnlewis.com/browse/home-garden/rugs/_/N-6vh2",
    }

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "span[data-testid='product-title']"))
        price_el = card.select_one(sel.get("price", "span[data-testid='price']"))
        color_el = card.select_one(sel.get("color", "span[data-testid='colour']"))
        avail_el = card.select_one(sel.get("availability", "p[data-testid='stock-availability']"))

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
