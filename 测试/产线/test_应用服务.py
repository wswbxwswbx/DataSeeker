# -*- coding: utf-8 -*-
"""应用服务层测试。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.应用层.生成服务 import (
    convert_generation_record,
    run_generation_file,
)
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


def test_run_generation_file_honors_limit_for_raw_input(tmp_path, monkeypatch):
    raw_file = tmp_path / "raw.jsonl"
    output_file = tmp_path / "generation.jsonl"
    raw_file.write_text(
        "\n".join(
            [
                json.dumps({"id": 1, "query": "a", "image_id": "1.jpg"}, ensure_ascii=False),
                json.dumps({"id": 2, "query": "b", "image_id": "2.jpg"}, ensure_ascii=False),
                json.dumps({"id": 3, "query": "c", "image_id": "3.jpg"}, ensure_ascii=False),
            ]
        )
        + "\n",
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
        limit=2,
    )

    assert [record["id"] for record in records] == [1, 2]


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


def test_convert_generation_record_maps_done_react_to_qc_shape():
    record = {
        "id": 1957,
        "image_id": "/home/ma-user/work/dataset/demo.jpg",
        "query": "<image>\n底座中间那个带老虎的徽章代表什么？",
        "messages": [
            {
                "role": "assistant",
                "content": "好的呢，我这就去查查这个徽章的来历。\n<think>识别图中纪念碑，并查询底座上马来西亚国徽的各部分含义。</think><tool_call>{'name': 'image_search', 'input_schema': {'bounding_box': [725, 439, 860, 678]}}</tool_call><tool_call>{'name': 'text_search', 'input_schema': {'query_list': ['马来西亚国徽含义', '国家英雄纪念碑 徽章']}}</tool_call>",
            },
            {"role": "user", "content": "<tool_response>\nXXXX\n</tool_response>"},
            {"role": "assistant", "content": "这个带老虎的徽章是马来西亚国徽。"},
        ],
        "final_gemini_ann": [{"content_parts": "这个带老虎的徽章是马来西亚国徽。"}],
    }

    converted = convert_generation_record(record)

    assert converted["id"] == 1957
    assert converted["image"] == ["/home/ma-user/work/dataset/demo.jpg"]
    assert converted["conversations"][0]["role"] == "system"
    assert converted["conversations"][0]["content"].startswith("You are a helpful assistant. ")
    assert converted["conversations"][1] == {
        "role": "user",
        "content": "<image>\n底座中间那个带老虎的徽章代表什么？",
    }
    assert converted["conversations"][2:] == record["messages"]
    assert converted["extraInfo"] == []


def test_run_generation_file_writes_converted_qc_input(tmp_path, monkeypatch):
    raw_file = tmp_path / "raw.jsonl"
    output_file = tmp_path / "generation.jsonl"
    converted_file = tmp_path / "converted.json"
    raw_file.write_text(
        json.dumps({"id": 1, "query": "<image>\n问题", "image_id": "/tmp/demo.jpg"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.应用层.生成服务.run_generation_records",
        lambda records, max_steps=10: [
            {
                "id": 1,
                "image_id": "/tmp/demo.jpg",
                "query": "<image>\n问题",
                "messages": [{"role": "assistant", "content": "答案"}],
                "final_gemini_ann": [{"content_parts": "答案"}],
            }
        ],
    )

    run_generation_file(
        input_file=str(raw_file),
        output_file=str(output_file),
        converted_output_file=str(converted_file),
        max_steps=10,
    )

    converted_records = json.loads(converted_file.read_text(encoding="utf-8"))
    assert converted_records[0]["image"] == ["/tmp/demo.jpg"]
    assert converted_records[0]["conversations"][1]["content"] == "<image>\n问题"
    assert converted_records[0]["conversations"][-1]["content"] == "答案"
    assert converted_records[0]["extraInfo"] == []


def test_run_generation_file_writes_converted_qc_input_with_default_relative_path(tmp_path, monkeypatch):
    raw_file = tmp_path / "raw.jsonl"
    output_file = tmp_path / "generation.jsonl"
    raw_file.write_text(
        json.dumps({"id": 1, "query": "<image>\n问题", "image_id": "/tmp/demo.jpg"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.应用层.生成服务.run_generation_records",
        lambda records, max_steps=10: [
            {
                "id": 1,
                "image_id": "/tmp/demo.jpg",
                "query": "<image>\n问题",
                "messages": [{"role": "assistant", "content": "答案"}],
                "final_gemini_ann": [{"content_parts": "答案"}],
            }
        ],
    )

    from 后端.产线.应用层.生成服务 import CONFIG as GENERATION_CONFIG

    converted_records = run_generation_file(
        input_file=str(raw_file),
        output_file=str(output_file),
        converted_output_file=GENERATION_CONFIG.qc_default_input_file,
        max_steps=10,
    )

    assert converted_records[0]["id"] == 1
    assert (Path("数据/03-中间产物") / "gemini_conv_qwen_img_shuffle.json").exists()


def test_build_qc_file_args_uses_defaults_when_args_missing():
    args = build_qc_file_args(
        input_file=None,
        checked_file=None,
        output_file=None,
    )

    assert args["input_file"] == "数据/03-中间产物/gemini_conv_qwen_img_shuffle.json"
    assert args["checked_file"] == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"
    assert args["output_file"] is None
