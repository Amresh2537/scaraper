"""
Retry decorators built on *tenacity*.

Usage
-----
    from utils.retry import async_retry, sync_retry

    @async_retry()
    async def fetch(...): ...

    @sync_retry(max_attempts=5)
    def scrape(...): ...
"""

import logging
from typing import Callable, Type

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
    RetryError,
)

from config.settings import MAX_RETRIES

_logger = logging.getLogger("retry")

# Re-export so callers can catch it without importing tenacity directly
__all__ = ["async_retry", "sync_retry", "RetryError"]


def async_retry(
    max_attempts: int = MAX_RETRIES,
    min_wait: float = 2.0,
    max_wait: float = 30.0,
    reraise: bool = True,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    """Decorator for async functions with exponential back-off."""
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(exceptions),
        before_sleep=before_sleep_log(_logger, logging.WARNING),
        reraise=reraise,
    )


def sync_retry(
    max_attempts: int = MAX_RETRIES,
    min_wait: float = 2.0,
    max_wait: float = 30.0,
    reraise: bool = True,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    """Decorator for synchronous functions with exponential back-off."""
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(exceptions),
        before_sleep=before_sleep_log(_logger, logging.WARNING),
        reraise=reraise,
    )
