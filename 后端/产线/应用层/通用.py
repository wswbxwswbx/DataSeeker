# -*- coding: utf-8 -*-
"""产线应用层通用辅助。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def ensure_parent_dir(file_path: str | None) -> None:
    """确保目标文件父目录存在。"""

    if not file_path:
        return
    Path(file_path).parent.mkdir(parents=True, exist_ok=True)


def load_jsonl_records(file_path: str, *, limit: int | None = None) -> list[dict[str, Any]]:
    """读取 JSONL 记录列表。"""

    records: list[dict[str, Any]] = []
    with open(file_path, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if limit is not None and len(records) >= limit:
                break
    return records


def load_processed_id_set(
    file_path: str,
    *,
    required_field: str,
) -> set[Any]:
    """从历史输出中提取已完成记录 ID。"""

    if not os.path.exists(file_path):
        return set()
    processed_ids: set[Any] = set()
    with open(file_path, "r", encoding="utf-8") as file:
        for line in file:
            try:
                item = json.loads(line.strip())
            except Exception:
                continue
            if item.get(required_field) is not None:
                processed_ids.add(item.get("id"))
    return processed_ids
