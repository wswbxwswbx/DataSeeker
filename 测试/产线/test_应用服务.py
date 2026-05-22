# -*- coding: utf-8 -*-
"""应用服务层测试。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.应用层.生成服务 import run_generation_file
from 后端.产线.应用层.工具轮服务 import collect_react_records
from 后端.产线.应用层.质检服务 import build_qc_file_args


def test_run_generation_file_reuses_existing_output_for_resume(tmp_path, monkeypatch):
    raw_file = tmp_path / "raw.jsonl"
    output_file = tmp_path / "generation.jsonl"
    raw_file.write_text(
        "\n".join(
            [
                json.dumps({"id": 1, "query": "a", "image_id": "1.jpg"}, ensure_ascii=False),
                json.dumps({"id": 2, "query": "b", "image_id": "2.jpg"}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    output_file.write_text(
        json.dumps({"id": 1, "question": "history", "messages": []}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.应用层.生成服务.run_generation_records",
        lambda records, max_steps=10: records,
    )

    records = run_generation_file(
        input_file=str(raw_file),
        output_file=str(output_file),
        max_steps=10,
    )

    assert records[0]["question"] == "history"


def test_collect_react_records_prefers_history_when_available(tmp_path):
    input_file = tmp_path / "react-input.jsonl"
    output_file = tmp_path / "react-output.jsonl"
    input_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {"id": 1, "query": "old", "image_id": "/tmp/1.jpg", "messages": []},
                    ensure_ascii=False,
                ),
                json.dumps(
                    {"id": 2, "query": "new", "image_id": "/tmp/2.jpg", "messages": []},
                    ensure_ascii=False,
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    output_file.write_text(
        json.dumps({"id": 1, "question": "history", "messages": []}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    records = collect_react_records(
        batch_size=10,
        input_file=str(input_file),
        output_file=str(output_file),
    )

    assert records[0]["question"] == "history"
    assert records[1]["question"] == "new"


def test_build_qc_file_args_uses_defaults_when_args_missing():
    args = build_qc_file_args(
        input_file=None,
        checked_file=None,
        output_file=None,
    )

    assert args["input_file"] == "数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl"
    assert args["checked_file"] == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"
    assert args["output_file"] is None
