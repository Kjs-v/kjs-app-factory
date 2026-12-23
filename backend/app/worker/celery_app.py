"""Celery for production. `fast` sends codes; `slow` makes reports, so a report never delays a login code.

celery -A app.worker.celery_app worker -Q fast -c 2
celery -A app.worker.celery_app worker -Q slow -c 1
celery -A app.worker.celery_app beat            (exactly one)
"""

import asyncio
from collections.abc import Coroutine
from typing import Any

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging

from app.core import db as database
from app.core import logging as app_logging
from app.core.config import get_settings
from app.worker import jobs

celery = Celery("kjs", broker=get_settings().redis_url or "memory://")
celery.conf.update(
    timezone="Asia/Kolkata",
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=600,
    task_time_limit=660,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    task_default_queue="fast",
    beat_schedule={
        "outbox-fast": {"task": "outbox_fast", "schedule": 3, "options": {"queue": "fast", "expires": 3}},
        "outbox-slow": {"task": "outbox_slow", "schedule": 5, "options": {"queue": "slow", "expires": 5}},
        "close-days": {
            "task": "close_days",
            "schedule": crontab(minute="20"),
            "options": {"queue": "slow", "expires": 3000},
        },
        "clean-up": {
            "task": "clean_up",
            "schedule": crontab(hour="2", minute="40"),
            "options": {"queue": "slow"},
        },
    },
)


@setup_logging.connect
def _logs(**_: Any) -> None:
    app_logging.setup()


def _run(job: Coroutine) -> None:
    async def main() -> None:
        try:
            await job
        finally:
            await (
                database.engine.dispose()
            )  # each run has its own event loop, and connections can't be shared between them

    asyncio.run(main())


@celery.task(name="outbox_fast")
def outbox_fast() -> None:
    _run(jobs.run_outbox(slow=False))


@celery.task(name="outbox_slow")
def outbox_slow() -> None:
    _run(jobs.run_outbox(slow=True, limit=5))


@celery.task(name="close_days")
def close_days() -> None:
    _run(jobs.close_days())


@celery.task(name="clean_up")
def clean_up() -> None:
    _run(jobs.clean_up())
