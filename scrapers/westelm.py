"""
West Elm scraper.

West Elm renders its listing pages with React; Playwright fetches the fully
hydrated DOM and BeautifulSoup parses it.

Categories are taken from the main navigation.  Add or remove entries in
CATEGORIES to control scope.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag

from scrapers.base_scraper import BaseScraper, _text


class WestElmScraper(BaseScraper):
    RETAILER_KEY = "westelm"
    BASE_URL = "https://westelm.in"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://westelm.in/collection/rugs",
    }

    # West Elm embeds product data in a JSON blob on the listing page.
    # We parse it here, with HTML fallback via the base-class method.
    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el    = card.select_one(sel.get("product_name", "span.product-name"))
        price_el   = card.select_one(sel.get("price", "span.price-formatted"))
        color_el   = card.select_one(sel.get("color", "span.color-name"))
        avail_el   = card.select_one(sel.get("availability", "span.inventory-message"))

        # Product URL
        anchor = card.find("a", href=True)
        href = anchor["href"].strip() if anchor else ""
        product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        # Price: prefer sale price span first
        price = ""
        sale_el = card.select_one("span.was-price ~ span.price")
        if sale_el:
            price = _text(sale_el)
        elif price_el:
            price = _text(price_el)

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
