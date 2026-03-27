"""
Playwright browser / context factory.

Provides a single async context-manager that yields a configured
BrowserContext.  Each scraper obtains a context from here and creates
its own Page objects so contexts stay isolated between retailers.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from playwright.async_api import (
    async_playwright,
    Browser,
    BrowserContext,
    Playwright,
)

from config.settings import HEADLESS, BROWSER_TIMEOUT
from utils.user_agents import get_random_user_agent
from utils.logger import get_logger


_logger = get_logger("browser")


# Shared browser instances reused across all scrapers within one run.
# Key is proxy URL, or "__direct__" for no proxy.
_browsers: dict[str, Browser] = {}
_playwright: Playwright | None = None
_lock = asyncio.Lock()


def _browser_key(proxy_server: str | None) -> str:
    return proxy_server or "__direct__"


async def _get_browser(proxy_server: str | None = None) -> Browser:
    """Lazily start/reuse a Chromium browser process for a given proxy."""
    global _browsers, _playwright
    async with _lock:
        if _playwright is None:
            _playwright = await async_playwright().start()

        key = _browser_key(proxy_server)
        existing = _browsers.get(key)
        if existing and existing.is_connected():
            return existing

        if existing and not existing.is_connected():
            _browsers.pop(key, None)

        launch_kwargs: dict = {
            "headless": HEADLESS,
            "args": [
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--disable-dev-shm-usage",
            ],
        }
        if proxy_server:
            launch_kwargs["proxy"] = {"server": proxy_server}
        _browsers[key] = await _playwright.chromium.launch(**launch_kwargs)
    return _browsers[_browser_key(proxy_server)]


@asynccontextmanager
async def browser_context(
    user_agent: str | None = None,
    proxy_server: str | None = None,
) -> AsyncGenerator[BrowserContext, None]:
    """
    Async context manager that yields an isolated BrowserContext.

    Example::

        async with browser_context() as ctx:
            page = await ctx.new_page()
            await page.goto("https://example.com")
    """
    browser = await _get_browser(proxy_server=proxy_server)
    ua = user_agent or get_random_user_agent()
    ctx = await browser.new_context(
        user_agent=ua,
        viewport={"width": 1440, "height": 900},
        locale="en-US",
        timezone_id="America/New_York",
        java_script_enabled=True,
        ignore_https_errors=True,
        extra_http_headers={
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;"
                "q=0.9,image/avif,image/webp,*/*;q=0.8"
            ),
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-User": "?1",
            "Sec-Fetch-Dest": "document",
        },
    )
    await ctx.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in {"image", "media", "font"}
        else route.continue_(),
    )
    ctx.set_default_timeout(BROWSER_TIMEOUT)
    try:
        yield ctx
    finally:
        try:
            await ctx.close()
        except Exception as exc:  # noqa: BLE001
            # Newer Chromium/Playwright combos can occasionally auto-dispose
            # the context before explicit close; do not fail the entire run.
            _logger.debug("Ignoring BrowserContext.close error: %s", exc)


async def close_browser() -> None:
    """Gracefully shut down the shared browser and Playwright instance."""
    global _browsers, _playwright
    async with _lock:
        for key, browser in list(_browsers.items()):
            if browser and browser.is_connected():
                try:
                    await browser.close()
                except Exception as exc:  # noqa: BLE001
                    _logger.debug("Error closing browser (%s): %s", key, exc)
            _browsers.pop(key, None)
        if _playwright:
            await _playwright.stop()
            _playwright = None
