"""
Article scraper.

Article is a Canadian DTC furniture brand whose product listing pages are
server-side-rendered, but the data attributes are consistent.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag

from scrapers.base_scraper import BaseScraper, _text


class ArticleScraper(BaseScraper):
    RETAILER_KEY = "article"
    BASE_URL = "https://www.article.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.article.com/browse/50/decor-rugs?page=%7B%221rdkFeGWoS1UYEFhte99Rh%22%3A1%7D",
    }

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "p[data-testid='product-name']"))
        price_el = card.select_one(sel.get("price", "span[data-testid='price']"))
        color_el = card.select_one(sel.get("color", "span[data-testid='color-name']"))
        avail_el = card.select_one(sel.get("availability", "span[data-testid='availability']"))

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
