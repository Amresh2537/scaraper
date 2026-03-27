"""
BaseScraper – abstract foundation for every retailer scraper.

Subclasses must populate:
  RETAILER_KEY   (str)  – matches the key in config/selectors.py
  BASE_URL       (str)  – homepage / domain root
  CATEGORIES     (dict) – {category_label: listing_page_url}

And optionally override:
  parse_product()          – extract fields from a single product tile
  parse_product_detail()   – extract extra fields from the detail page
  get_api_data()           – hit a JSON API instead of HTML when available
"""

from __future__ import annotations

import abc
import random
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from playwright.async_api import Page

from config.selectors import SELECTORS
from config.settings import RAW_PRODUCT_FIELDS, REQUEST_TIMEOUT, NETWORK_IDLE_TIMEOUT, PROXY, PROXY_LIST
from utils.browser import browser_context
from utils.delays import async_page_delay, async_short_delay
from utils.logger import get_logger
from utils.retry import async_retry
from utils.user_agents import get_random_user_agent


class BaseScraper(abc.ABC):
    """Abstract base class that all retailer scrapers inherit from."""

    # ── Subclass contract ─────────────────────────────────────────────────────
    RETAILER_KEY: str = ""
    BASE_URL: str = ""
    CATEGORIES: dict[str, str] = {}

    def __init__(self) -> None:
        if not self.RETAILER_KEY:
            raise NotImplementedError("RETAILER_KEY must be set on the subclass.")
        self.selectors: dict[str, str] = SELECTORS.get(self.RETAILER_KEY, {})
        self.logger = get_logger(self.RETAILER_KEY)
        self._products: list[dict[str, Any]] = []
        self._last_category_blocked: bool = False

    # ── Public entry point ────────────────────────────────────────────────────

    async def run(self) -> list[dict[str, Any]]:
        """Scrape all configured categories and return a flat list of product dicts."""
        self.logger.info("Starting scrape for %s (%d categories)",
                         self.RETAILER_KEY, len(self.CATEGORIES))
        self._products.clear()

        proxy_candidates = self._proxy_candidates()
        for attempt_idx, proxy_server in enumerate(proxy_candidates, start=1):
            label = proxy_server or "DIRECT"
            self.logger.info(
                "Connection attempt %d/%d using %s",
                attempt_idx,
                len(proxy_candidates),
                label,
            )
            attempt_products: list[dict[str, Any]] = []
            blocked_categories = 0

            async with browser_context(
                user_agent=get_random_user_agent(),
                proxy_server=proxy_server,
            ) as ctx:
                page = await ctx.new_page()
                await self._stealth_page(page)

                for category, url in self.CATEGORIES.items():
                    self.logger.info("Category: %s  →  %s", category, url)
                    try:
                        products = await self.scrape_category(page, category, url)
                        if self._last_category_blocked:
                            blocked_categories += 1
                        attempt_products.extend(products)
                        self.logger.info("  ↳ collected %d products", len(products))
                    except Exception as exc:  # noqa: BLE001
                        self.logger.error("Failed category %s: %s", category, exc)

            if attempt_products:
                self._products = attempt_products
                break

            if blocked_categories < len(self.CATEGORIES):
                # Not a full-block scenario; avoid burning through all proxies.
                self.logger.info(
                    "No products found but not fully blocked; stopping proxy rotation for %s.",
                    self.RETAILER_KEY,
                )
                break

            self.logger.warning("All categories blocked with %s; trying next proxy.", label)

        self.logger.info("Finished %s: %d total products", self.RETAILER_KEY, len(self._products))
        return self._products

    @staticmethod
    def _proxy_candidates() -> list[str | None]:
        candidates: list[str | None] = []
        seen: set[str] = set()

        # Try direct first so local runs work without proxy config.
        candidates.append(None)

        for p in [PROXY, *PROXY_LIST]:
            if p and p not in seen:
                candidates.append(p)
                seen.add(p)

        return candidates

    # ── Scraping helpers ──────────────────────────────────────────────────────

    @async_retry()
    async def goto(self, page: Page, url: str, wait_for: str | None = None) -> str:
        """
        Navigate to *url* and return the full page HTML.
        Optionally waits for *wait_for* (CSS selector) before returning.
        """
        await page.goto(url, wait_until="domcontentloaded", timeout=REQUEST_TIMEOUT)
        await self._accept_cookies(page)
        await self._humanise_page(page)
        try:
            await page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_TIMEOUT)
        except Exception:
            # Some sites keep long-lived network connections; continue anyway.
            self.logger.debug("networkidle timeout on %s", url)
        title = (await page.title()).lower().strip()
        if any(token in title for token in ["access denied", "request blocked", "are you a human", "captcha"]):
            return await page.content()
        if wait_for:
            try:
                await page.wait_for_selector(wait_for, timeout=min(REQUEST_TIMEOUT, 20_000))
            except Exception:
                self.logger.debug("wait_for selector '%s' not found on %s", wait_for, url)
        await async_short_delay()
        return await page.content()

    async def get_soup(self, html: str) -> BeautifulSoup:
        """Parse raw HTML into a BeautifulSoup tree."""
        return BeautifulSoup(html, "lxml")

    async def scroll_to_bottom(self, page: Page) -> None:
        """Incrementally scroll to trigger lazy-load on infinite-scroll pages."""
        prev_height = 0
        for _ in range(10):
            curr_height = await page.evaluate("document.body.scrollHeight")
            if curr_height == prev_height:
                break
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await async_short_delay()
            prev_height = curr_height

    # ── Category scraping ─────────────────────────────────────────────────────

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        """
        Paginate through a listing page and collect all products.
        Calls `parse_product()` on each product card element.
        """
        results: list[dict[str, Any]] = []
        url: str | None = start_url
        page_num = 1
        self._last_category_blocked = False

        while url:
            self.logger.debug("Page %d: %s", page_num, url)
            try:
                html = await self.goto(
                    page, url, wait_for=self.selectors.get("product_card")
                )
            except Exception as exc:  # noqa: BLE001
                self.logger.error("Could not load page %d (%s): %s", page_num, url, exc)
                break

            if self._is_blocked_html(html):
                self.logger.warning("Blocked/challenge page detected on %s", url)
                try:
                    await page.reload(wait_until="domcontentloaded", timeout=REQUEST_TIMEOUT)
                    await self._accept_cookies(page)
                    await self._humanise_page(page)
                    html = await page.content()
                except Exception:
                    pass
                if self._is_blocked_html(html):
                    self.logger.warning("Still blocked on %s after mitigation", url)
                    self._last_category_blocked = True
                    break

            await self.scroll_to_bottom(page)
            html = await page.content()  # re-fetch after scroll
            soup = await self.get_soup(html)

            cards = soup.select(self.selectors.get("product_card", ""))
            if not cards:
                self.logger.warning("No product cards found on %s", url)
                break

            for card in cards:
                try:
                    product = self.parse_product(card, category, base_url=url)
                    if product:
                        product = self._normalise(product)
                        results.append(product)
                except Exception as exc:  # noqa: BLE001
                    self.logger.debug("parse_product error: %s", exc)

            url = self._next_page_url(soup, current_url=url)
            page_num += 1
            await async_page_delay()

        return results

    # ── Product parsing (override for custom logic) ───────────────────────────

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        """
        Extract product fields from a listing-page card element.
        Subclasses may override this for site-specific parsing.
        """
        sel = self.selectors

        name_el = card.select_one(sel.get("product_name", ""))
        price_el = card.select_one(sel.get("price", ""))
        color_el = card.select_one(sel.get("color", ""))
        avail_el = card.select_one(sel.get("availability", ""))

        # Product URL: look for the first <a> inside the card
        anchor = card.find("a", href=True)
        product_url = ""
        if anchor:
            href = anchor["href"].strip()
            product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": _text(name_el),
            "product_url":  product_url,
            "category":     category,
            "price":        _text(price_el),
            "material":     "",          # Populated later from detail page if needed
            "color":        _text(color_el),
            "availability": _text(avail_el),
        }

    async def parse_product_detail(
        self,
        page: Page,
        product: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Visit the detail page to fill in fields missing from the listing
        (e.g. material).  Called only when `scrape_detail_pages=True`.
        """
        url = product.get("product_url", "")
        if not url:
            return product
        try:
            html = await self.goto(page, url)
            soup = await self.get_soup(html)
            sel = self.selectors

            material_el = soup.select_one(sel.get("detail_material", ""))
            if material_el and not product.get("material"):
                product["material"] = _text(material_el)

            color_el = soup.select_one(sel.get("detail_color", ""))
            if color_el and not product.get("color"):
                product["color"] = _text(color_el)

            avail_el = soup.select_one(sel.get("detail_availability", ""))
            if avail_el and not product.get("availability"):
                product["availability"] = _text(avail_el)
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("detail page error for %s: %s", url, exc)

        return product

    # ── Pagination ────────────────────────────────────────────────────────────

    def _next_page_url(self, soup: BeautifulSoup, current_url: str = "") -> str | None:
        """Return the URL of the next listing page, or None if on the last page."""
        next_sel = self.selectors.get("next_page", "")
        if not next_sel:
            return None
        el = soup.select_one(next_sel)
        if not el:
            return None
        href = el.get("href", "").strip()
        if not href or href in ("#", "javascript:void(0)"):
            return None
        return href if href.startswith("http") else urljoin(self.BASE_URL, href)

    # ── Anti-bot stealth ──────────────────────────────────────────────────────

    @staticmethod
    async def _stealth_page(page: Page) -> None:
        """Inject JS tweaks to reduce automation fingerprint."""
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3] });
            window.chrome = { runtime: {} };
        """)

    async def _accept_cookies(self, page: Page) -> None:
        """Try clicking common cookie-consent accept buttons if present."""
        selectors = [
            "button:has-text('Accept All')",
            "button:has-text('Accept all')",
            "button:has-text('I Agree')",
            "button:has-text('Agree')",
            "button:has-text('Allow all')",
            "#onetrust-accept-btn-handler",
            "button[aria-label='Accept Cookies']",
        ]
        for sel in selectors:
            try:
                locator = page.locator(sel).first
                if await locator.count() > 0 and await locator.is_visible():
                    await locator.click(timeout=2000)
                    await async_short_delay()
                    break
            except Exception:
                continue

    async def _humanise_page(self, page: Page) -> None:
        """Apply small human-like interactions to reduce bot fingerprints."""
        try:
            width = random.randint(1200, 1600)
            height = random.randint(780, 980)
            await page.set_viewport_size({"width": width, "height": height})
            await page.mouse.move(random.randint(30, 200), random.randint(30, 220))
            await page.wait_for_timeout(random.randint(250, 700))
            await page.mouse.wheel(0, random.randint(300, 900))
            await page.wait_for_timeout(random.randint(350, 900))
        except Exception:
            pass

    @staticmethod
    def _is_blocked_html(html: str) -> bool:
        t = html.lower()
        signatures = [
            "access denied",
            "request blocked",
            "are you a human",
            "captcha",
            "cf-challenge",
            "akamai",
            "errors.edgesuite.net",
            "bot detection",
        ]
        return any(s in t for s in signatures)

    # ── Normalisation ─────────────────────────────────────────────────────────

    def _normalise(self, product: dict[str, Any]) -> dict[str, Any]:
        """Ensure every canonical field is present and strip whitespace."""
        out: dict[str, Any] = {}
        for field in RAW_PRODUCT_FIELDS:
            val = product.get(field, "")
            out[field] = str(val).strip() if val else ""
        return out


# ── Helpers ────────────────────────────────────────────────────────────────────

def _text(element: Tag | None) -> str:
    """Safely extract and clean text from a BeautifulSoup element."""
    if element is None:
        return ""
    return element.get_text(separator=" ", strip=True)
