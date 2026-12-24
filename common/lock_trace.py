import logging
import threading
import traceback

class TraceLock:
    def __init__(self, name: str, logger: logging.Logger):
        self.name = name
        self._lock = threading.Lock()
        self._logger = logger

    def _log_stack(self, event: str) -> None:
        thread = threading.current_thread().name
        stack = "".join(traceback.format_stack(limit=12)[:-1])
        self._logger.info(
            "[%s] %s by %s\n%s",
            self.name,
            event,
            thread,
            stack,
        )

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        self._log_stack("acquire requested")

        if timeout == -1:
            acquired = self._lock.acquire(blocking)
        else:
            acquired = self._lock.acquire(blocking, timeout)

        self._logger.info(
            "[%s] acquire result: %s",
            self.name,
            acquired,
        )
        return acquired

    def release(self) -> None:
        self._log_stack("release")
        self._lock.release()
        self._logger.info("[%s] released", self.name)

    def locked(self) -> bool:
        return self._lock.locked()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_value, tb):
        self.release()