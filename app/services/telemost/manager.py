import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from .config import LOG_DIR
from .main import start_conference

logger = logging.getLogger(__name__)

FinishCallback = Callable[[Path, str | None, bool], Awaitable[None]]


class TelemostManager:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._current_link: str | None = None
        self._log_path: Path | None = None
        self._on_finish: FinishCallback | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def current_link(self) -> str | None:
        return self._current_link if self.is_running else None

    async def start(
        self,
        link: str,
        on_finish: FinishCallback | None = None,
    ) -> Path:
        async with self._lock:
            if self.is_running:
                raise RuntimeError("Бот уже подключен к другой встрече.")

            log_path = Path(LOG_DIR) / f"meeting-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
            self._current_link = link
            self._log_path = log_path
            self._on_finish = on_finish
            self._task = asyncio.create_task(
                self._run_wrapper(link, log_path),
                name="telemost_conference",
            )
            return log_path

    async def _run_wrapper(self, link: str, log_path: Path) -> None:
        error_text: str | None = None
        try:
            await start_conference(link, log_path=log_path)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Сбой во время встречи %s", link)
            error_text = str(exc)

        async with self._lock:
            if self._task is not asyncio.current_task():
                return
            on_finish = self._on_finish
            self._task = None
            self._current_link = None
            self._log_path = None
            self._on_finish = None

        if on_finish is not None:
            try:
                await on_finish(log_path, error_text, False)
            except Exception:
                logger.exception("Ошибка в обработчике завершения встречи")

    async def stop(self, run_on_finish: bool = False) -> bool:
        async with self._lock:
            if not self.is_running or self._task is None:
                return False

            task = self._task
            log_path = self._log_path
            on_finish = self._on_finish

            self._task = None
            self._current_link = None
            self._log_path = None
            self._on_finish = None

            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        if run_on_finish and on_finish is not None and log_path is not None:
            try:
                await on_finish(log_path, None, True)
            except Exception:
                logger.exception("Ошибка при формировании протокола после /leave")

        return True