"""
Cron-style scheduler.

Uses the *schedule* library for lightweight in-process task scheduling.
For production deployments, consider replacing this with OS-level cron,
Celery Beat, APScheduler, or an Airflow DAG.

Usage (standalone)
------------------
    python -m scheduler.cron_scheduler

Usage (programmatic)
--------------------
    from scheduler.cron_scheduler import start_scheduler
    start_scheduler()          # blocks the calling thread
"""

from __future__ import annotations

import asyncio
import signal
import sys
import threading
import time
from datetime import datetime
from typing import Callable

import schedule

from config.settings import SCHEDULE_INTERVAL_HOURS
from utils.logger import get_logger

logger = get_logger("scheduler")

_stop_event = threading.Event()


def _signal_handler(sig, frame) -> None:  # noqa: ANN001
    logger.info("Received signal %s – stopping scheduler.", sig)
    _stop_event.set()


def _run_job(job_fn: Callable) -> None:
    """Wrap *job_fn* so exceptions are logged but don't kill the scheduler."""
    logger.info("Scheduler: starting job at %s", datetime.utcnow().isoformat())
    try:
        job_fn()
    except Exception as exc:  # noqa: BLE001
        logger.error("Scheduler job failed: %s", exc, exc_info=True)
    logger.info("Scheduler: job finished at %s", datetime.utcnow().isoformat())


def start_scheduler(
    job_fn: Callable | None = None,
    interval_hours: int = SCHEDULE_INTERVAL_HOURS,
    run_immediately: bool = True,
) -> None:
    """
    Start a blocking scheduler that calls *job_fn* every *interval_hours*.

    Parameters
    ----------
    job_fn : callable, optional
        The function to call on each tick.  Defaults to importing and running
        the main controller.
    interval_hours : int
        How often to run the job (hours).
    run_immediately : bool
        If True, execute *job_fn* once before entering the wait loop.
    """
    if job_fn is None:
        # Lazy import avoids circular dependency
        from main import run  # noqa: PLC0415
        job_fn = lambda: asyncio.run(run())  # noqa: E731

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    schedule.every(interval_hours).hours.do(_run_job, job_fn=job_fn)
    logger.info(
        "Scheduler started – job will run every %d hour(s).", interval_hours
    )

    if run_immediately:
        logger.info("Running job immediately on startup.")
        _run_job(job_fn)

    while not _stop_event.is_set():
        schedule.run_pending()
        time.sleep(30)

    logger.info("Scheduler stopped.")


if __name__ == "__main__":
    start_scheduler()
