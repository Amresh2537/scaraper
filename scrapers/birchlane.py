"""
Birch Lane scraper.

Birch Lane is also part of Wayfair LLC and shares the same GraphQL
infrastructure as AllModern.  We reuse the capture-and-parse logic
via inheritance.
"""

from __future__ import annotations

from scrapers.allmodern import AllModernScraper


class BirchLaneScraper(AllModernScraper):
    RETAILER_KEY = "birchlane"
    BASE_URL = "https://www.birchlane.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.birchlane.com/rugs/cat/area-rugs-c1805524.html",
    }
