import asyncio
import logging
from collections.abc import Awaitable, Callable

from .main import start_conference

logger = logging.getLogger(__name__)

NotifyCallback = Callable[[str], Awaitable[None]]


class TelemostManager:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._current_link: str | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def current_link(self) -> str | None:
        return self._current_link if self.is_running else None

    async def start(
        self,
        link: str,
        on_finish: NotifyCallback | None = None,
    ) -> None:
        async with self._lock:
            if self.is_running:
                raise RuntimeError("Бот уже подключен к другой встрече.")

            self._current_link = link
            self._task = asyncio.create_task(
                self._run_wrapper(link, on_finish),
                name="telemost_conference",
            )

    async def _run_wrapper(
        self,
        link: str,
        on_finish: NotifyCallback | None,
    ) -> None:
        message = "Встреча завершена, бот отключился."
        try:
            await start_conference(link)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Сбой во время встречи %s", link)
            message = f"Подключение к встрече прервалось с ошибкой: {exc}"
        finally:
            self._current_link = None
            self._task = None

        if on_finish is not None:
            try:
                await on_finish(message)
            except Exception:
                logger.exception("Не удалось отправить уведомление о завершении встречи")

    async def stop(self) -> bool:
        async with self._lock:
            if not self.is_running or self._task is None:
                return False

            task = self._task
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            self._task = None
            self._current_link = None
            return True