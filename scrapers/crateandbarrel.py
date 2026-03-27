"""
Crate & Barrel scraper.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import Tag

from scrapers.base_scraper import BaseScraper, _text


class CrateAndBarrelScraper(BaseScraper):
    RETAILER_KEY = "crateandbarrel"
    BASE_URL = "https://www.crateandbarrel.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.crateandbarrel.com/rugs/",
    }

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "p.product-title"))
        price_els = card.select(sel.get("price", "span.sale-price, span.regular-price"))
        color_el = card.select_one(sel.get("color", "div.color-label"))
        avail_el = card.select_one(sel.get("availability", "span.availability-message"))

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
