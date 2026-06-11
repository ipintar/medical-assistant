from datetime import datetime, timezone
from threading import Lock

from dtos.report_dto import TestCallbackRecordDto


# In-memory storage used only for local callback testing during development.
class TestCallbackStorageService:
    def __init__(self) -> None:
        self._lock = Lock()
        self._callbacks: list[TestCallbackRecordDto] = []

    def save_callback(self, payload: dict) -> TestCallbackRecordDto:
        record = TestCallbackRecordDto(
            received_at=datetime.now(timezone.utc),
            payload=payload,
        )
        with self._lock:
            self._callbacks.append(record)
        return record

    def get_latest_callback(self) -> TestCallbackRecordDto | None:
        with self._lock:
            if not self._callbacks:
                return None
            return self._callbacks[-1]

    def get_all_callbacks(self) -> list[TestCallbackRecordDto]:
        with self._lock:
            return list(self._callbacks)

    def get_total_callbacks(self) -> int:
        with self._lock:
            return len(self._callbacks)
