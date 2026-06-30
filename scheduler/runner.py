from __future__ import annotations

import asyncio
import logging

from services.digest import DigestService

logger = logging.getLogger(__name__)


class DigestScheduler:
    def __init__(self, digest_service: DigestService) -> None:
        self.digest_service = digest_service
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        logger.info("Scheduler started")
        while not self._stop.is_set():
            interval = await self.digest_service.get_interval_minutes()
            logger.info("Next check in %s minutes", interval)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval * 60)
                break
            except asyncio.TimeoutError:
                pass

            if self._stop.is_set():
                break

            try:
                result = await self.digest_service.run_cycle(force_digest=False)
                logger.info("Scheduled cycle result: %s", result)
            except Exception:
                logger.exception("Scheduled cycle failed")
