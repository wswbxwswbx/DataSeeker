# -*- coding: utf-8 -*-
"""JSONL 批量落盘工具。"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from 后端.产线.配置类.路径 import resolve_project_path


class JsonlBatchWriter:
    """按条缓存、按批刷盘的 JSONL 写入器。"""

    def __init__(
        self,
        output_file: str,
        *,
        batch_size: int = 50,
        flush_interval_seconds: float = 3.0,
    ) -> None:
        resolved = resolve_project_path(output_file)
        assert resolved is not None
        self.output_file = str(resolved)
        self.batch_size = max(1, batch_size)
        self.flush_interval_seconds = max(0.0, flush_interval_seconds)
        self._buffer: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._last_flush_time = time.monotonic()
        os.makedirs(os.path.dirname(self.output_file) or ".", exist_ok=True)

    def add(self, item: dict[str, Any]) -> None:
        """添加一条记录，必要时自动刷盘。"""

        with self._lock:
            self._buffer.append(item)
            if len(self._buffer) >= self.batch_size:
                self._flush_locked()
                return
            if self.flush_interval_seconds and (
                time.monotonic() - self._last_flush_time >= self.flush_interval_seconds
            ):
                self._flush_locked()

    def close(self) -> None:
        """写出剩余缓存。"""

        with self._lock:
            self._flush_locked()

    def _flush_locked(self) -> None:
        if not self._buffer:
            return
        with open(self.output_file, "a", encoding="utf-8") as file:
            for item in self._buffer:
                file.write(json.dumps(item, ensure_ascii=False) + "\n")
            file.flush()
        self._buffer.clear()
        self._last_flush_time = time.monotonic()
