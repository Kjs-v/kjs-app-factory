"""The same jobs in one simple loop, for development without Redis:  python -m app.worker.local"""

import asyncio
import logging

from app.core import clock
from app.core.logging import setup
from app.worker import jobs

log = logging.getLogger("app.worker")


async def main() -> None:
    setup()
    last_hour = last_night = None
    while True:
        try:
            await jobs.run_outbox(slow=False)
            await jobs.run_outbox(slow=True, limit=3)
            now = clock.now().astimezone(clock.INDIA)
            if last_hour != now.hour:
                await jobs.close_days()
                last_hour = now.hour
            if last_night != now.date() and now.hour >= 2:
                await jobs.clean_up()
                last_night = now.date()
        except Exception:
            log.exception("worker loop")
            await asyncio.sleep(5)
        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
