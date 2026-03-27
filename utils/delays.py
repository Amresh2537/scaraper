"""
Randomised delay helpers to mimic human browsing patterns and reduce the
likelihood of triggering anti-bot measures.
"""

import asyncio
import random
import time

from config.settings import MIN_DELAY, MAX_DELAY


def sync_random_delay(
    min_seconds: float = MIN_DELAY,
    max_seconds: float = MAX_DELAY,
) -> None:
    """Blocking sleep for a random duration between *min_seconds* and *max_seconds*."""
    delay = random.uniform(min_seconds, max_seconds)
    time.sleep(delay)


async def async_random_delay(
    min_seconds: float = MIN_DELAY,
    max_seconds: float = MAX_DELAY,
) -> None:
    """Non-blocking async sleep for a random duration."""
    delay = random.uniform(min_seconds, max_seconds)
    await asyncio.sleep(delay)


async def async_page_delay() -> None:
    """Standard inter-page delay (uses global MIN/MAX settings)."""
    await async_random_delay()


async def async_short_delay() -> None:
    """Brief pause used between small actions (e.g. hover, scroll)."""
    await async_random_delay(0.5, 1.5)
