# -*- coding: utf-8 -*-
"""落盘缓冲测试。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.落盘 import JsonlBatchWriter


def test_jsonl_batch_writer_flushes_by_batch_size(tmp_path):
    output_file = tmp_path / "output.jsonl"
    writer = JsonlBatchWriter(str(output_file), batch_size=2, flush_interval_seconds=3600)

    writer.add({"id": 1, "value": "a"})
    assert not output_file.exists()

    writer.add({"id": 2, "value": "b"})
    assert output_file.exists()
    assert [json.loads(line) for line in output_file.read_text(encoding="utf-8").splitlines()] == [
        {"id": 1, "value": "a"},
        {"id": 2, "value": "b"},
    ]


def test_jsonl_batch_writer_flushes_remaining_items_on_close(tmp_path):
    output_file = tmp_path / "output.jsonl"
    writer = JsonlBatchWriter(str(output_file), batch_size=10, flush_interval_seconds=3600)

    writer.add({"id": 1, "value": "a"})
    writer.close()

    assert [json.loads(line) for line in output_file.read_text(encoding="utf-8").splitlines()] == [
        {"id": 1, "value": "a"},
    ]
