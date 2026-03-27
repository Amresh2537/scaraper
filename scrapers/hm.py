"""
H&M scraper.

H&M is JS-heavy and uses lazy loading plus anti-bot controls.
This scraper uses Playwright-first DOM extraction with explicit waits,
progressive scrolling, and selector fallbacks.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay, async_short_delay


class HMScraper(BaseScraper):
    RETAILER_KEY = "hm"
    BASE_URL = "https://www2.hm.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www2.hm.com/en_in/home/shop-by-product/textiles/carpets.html",
    }

    _WAIT_SELECTORS: tuple[str, ...] = (
        "[data-articlecode]",
        "li.product-item",
        "a[href*='/productpage.']",
    )

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        """Playwright-first listing scraper with lazy-load and pagination."""
        results: list[dict[str, Any]] = []
        url: str | None = start_url
        page_num = 1

        while url:
            self.logger.debug("Page %d: %s", page_num, url)
            try:
                html = await self.goto(page, url)
            except Exception as exc:  # noqa: BLE001
                self.logger.error("Could not load page %d (%s): %s", page_num, url, exc)
                break

            # Wait for JS-rendered product nodes.
            if not await self._wait_for_any_selector(page, self._WAIT_SELECTORS):
                self.logger.warning("No product nodes detected after wait on %s", url)
                break

            # Lazy loading: repeated scroll + settle.
            await self._scroll_for_lazy_load(page)

            html = await page.content()
            soup = BeautifulSoup(html, "lxml")

            cards = self._extract_cards(soup)
            if not cards:
                self.logger.warning("No product cards found on %s", url)
                break

            for card in cards:
                try:
                    product = self.parse_product(card, category, base_url=url)
                    if product:
                        results.append(self._normalise(product))
                except Exception as exc:  # noqa: BLE001
                    self.logger.debug("parse_product error: %s", exc)

            url = self._next_page_url(soup, current_url=url)
            page_num += 1
            await async_page_delay()

        return results

    async def _wait_for_any_selector(self, page: Page, selectors: tuple[str, ...]) -> bool:
        for selector in selectors:
            try:
                await page.wait_for_selector(selector, timeout=10_000)
                return True
            except Exception:
                continue
        return False

    async def _scroll_for_lazy_load(self, page: Page) -> None:
        prev_count = -1
        for _ in range(8):
            count = await page.locator("[data-articlecode], li.product-item").count()
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2500)
            await async_short_delay()
            if count == prev_count and count > 0:
                break
            prev_count = count

    def _extract_cards(self, soup: BeautifulSoup) -> list[Tag]:
        cards = soup.select("[data-articlecode]")
        if cards:
            return cards
        return soup.select(self.selectors.get("product_card", "li.product-item"))

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "a.item-heading"))
        price_el = card.select_one(sel.get("price", "span.price.regular"))
        color_el = card.select_one(sel.get("color", "[data-testid='itemColorName']"))
        avail_el = card.select_one(sel.get("availability", "span.availability"))

        anchor = card.select_one("a[href*='/productpage.']") or card.find("a", href=True)
        href = anchor["href"].strip() if anchor else ""
        product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        availability = _text(avail_el)
        if not availability:
            # Fallback: infer availability from disabled/out-of-stock markers.
            cls = " ".join(card.get("class", []))
            availability = "Out of Stock" if "soldout" in cls.lower() else ""

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": _text(name_el),
            "product_url":  product_url,
            "category":     category,
            "price":        _text(price_el),
            "material":     "",
            "color":        _text(color_el),
            "availability": availability,
        }
