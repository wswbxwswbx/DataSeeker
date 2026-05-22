# -*- coding: utf-8 -*-
"""质检生成测试。"""

import concurrent.futures
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.质检生成 import (
    apply_qc_stage_to_record,
    build_default_qc_stages,
    build_stage_input_payload,
    build_qc_prompt,
    build_query_quality_prompt,
    create_last_turn_text_payload,
    create_overall_text_payload,
    create_query_text_payload,
    filter_jsonl_file_inplace,
    filter_records_by_qc_threshold,
    extract_result_content_text,
    deduplicate_final_results,
    extract_user_query,
    _load_jsonl_records,
    overwrite_jsonl_file,
    load_checked_data,
    process_jsonl_file,
    process_jsonl_file_inplace,
    run_qc_stage_records,
    smart_parse_json,
)


def test_extract_user_query_reads_conversations():
    item = {
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n帮我描述一下<|im_start|>assistant忽略"},
            {"role": "assistant", "content": "好的"},
        ]
    }

    assert extract_user_query(item) == "帮我描述一下"


def test_smart_parse_json_accepts_trailing_text():
    content = '思考中\n{"label":"合格","reason":""}'

    result = smart_parse_json(content)

    assert result == {"label": "合格", "reason": ""}


def test_load_checked_data_filters_labeled_items(tmp_path):
    checked_file = tmp_path / "checked.jsonl"
    checked_file.write_text(
        json.dumps({"id": 1, "label": "合格"}, ensure_ascii=False) + "\n"
        + json.dumps({"id": 2}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    result = load_checked_data(str(checked_file))

    assert result == {1: {"id": 1, "label": "合格"}}


def test_build_qc_prompt_contains_core_sections():
    prompt = build_qc_prompt("用户问题", "工具记录", "最终答案")

    assert "用户提问内容user_query" in prompt
    assert "工具调用情况message" in prompt
    assert "助手最终输出答案final_answer" in prompt


def test_extract_result_content_text_accepts_content_and_reason_parts():
    result = {
        "content_parts": {
            "content": '{"score":4,"label":"合格","reason":""}',
            "reason": "mock reason part",
        }
    }

    assert extract_result_content_text(result) == '{"score":4,"label":"合格","reason":""}'


def test_default_qc_paths_use_data_directory():
    from 后端.产线.配置类.配置 import PipelineConfig

    config = PipelineConfig()

    assert config.qc_default_input_file == "数据/03-中间产物/gemini_conv_qwen_img_shuffle.json"
    assert config.qc_default_checked_file == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"


def test_load_jsonl_records_returns_empty_list_for_empty_json_file(tmp_path):
    input_file = tmp_path / "empty.json"
    input_file.write_text("", encoding="utf-8")

    assert _load_jsonl_records(str(input_file)) == []


def test_process_jsonl_file_reuses_checked_result(tmp_path):
    input_file = tmp_path / "input.jsonl"
    checked_file = tmp_path / "checked.jsonl"
    output_file = tmp_path / "output.jsonl"
    input_file.write_text(
        json.dumps(
            {
                "id": 1,
                "image": ["/tmp/demo.jpg"],
                "conversations": [
                    {"role": "system", "content": "x"},
                    {"role": "user", "content": "<image>\n问题"},
                    {"role": "assistant", "content": "答案"},
                ],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    checked_file.write_text(
        json.dumps({"id": 1, "label": "合格", "reason": ""}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    result = process_jsonl_file(
        str(input_file),
        str(checked_file),
        output_path=str(output_file),
        max_sample_count=10,
        max_workers=1,
        auto_save_batch=1,
    )

    assert result[0]["id"] == 1
    assert result[0]["label"] == "合格"
    assert result[0]["reason"] == ""
    assert result[0]["qc_results"]["overall_quality"]["pass"] is True
    assert output_file.exists()


def test_deduplicate_final_results_keeps_id_zero(tmp_path):
    output_file = tmp_path / "output.jsonl"
    output_file.write_text(
        json.dumps({"id": 0, "label": "合格"}, ensure_ascii=False) + "\n"
        + json.dumps({"id": 1, "label": "丢弃"}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    deduplicate_final_results(str(output_file))

    content = output_file.read_text(encoding="utf-8").strip().splitlines()
    parsed = [json.loads(line) for line in content]
    assert parsed == [
        {"id": 0, "label": "合格"},
        {"id": 1, "label": "丢弃"},
    ]


def test_build_default_qc_stages_contains_expected_modes():
    stages = build_default_qc_stages()

    assert stages["query_quality"]["mode"] == "text"
    assert stages["query_quality"]["text_creator"] == "query"
    assert stages["overall_quality"]["mode"] == "text_image"
    assert stages["continuation_quality"]["mode"] == "text"
    assert stages["continuation_quality"]["text_creator"] == "last_turn"


def test_create_query_text_payload_uses_query_field():
    record = {
        "image_id": "/tmp/demo.jpg",
        "query": "<image>\n这内饰看着挺高级的，是什么牌子的车？",
    }

    payload = create_query_text_payload(record)

    assert payload["user_query"] == "这内饰看着挺高级的，是什么牌子的车？"
    assert payload["message"] == "[]"
    assert payload["final_answer"] == ""


def test_build_query_quality_prompt_contains_query_only_section():
    prompt = build_query_quality_prompt("这个问题清楚吗", "ignored", "ignored")

    assert "query 质量质检员" in prompt
    assert "用户问题" in prompt


def test_create_overall_text_payload_uses_full_qc_messages():
    record = {
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n问题"},
            {"role": "assistant", "content": "第一轮回复"},
            {"role": "user", "content": "<tool_response>\n工具结果</tool_response>"},
            {"role": "assistant", "content": "第二轮回复"},
        ],
    }
    payload = create_overall_text_payload(record)

    assert "第一轮回复" in payload["message"]
    assert payload["final_answer"] == "第二轮回复"


def test_create_last_turn_text_payload_uses_only_last_turn():
    record = {
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n问题"},
            {"role": "assistant", "content": "第一轮回复"},
            {"role": "user", "content": "<tool_response>\n工具结果</tool_response>"},
            {"role": "assistant", "content": "第二轮回复"},
        ],
    }
    payload = create_last_turn_text_payload(record)

    assert "第二轮回复" in payload["message"]
    assert "第一轮回复" not in payload["message"]
    assert payload["final_answer"] == "第二轮回复"


def test_build_stage_input_payload_uses_named_text_creator():
    record = {
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n问题"},
            {"role": "assistant", "content": "第一轮回复"},
            {"role": "assistant", "content": "最后一轮回复"},
        ],
    }
    stage = {"text_creator": "last_turn"}

    payload = build_stage_input_payload(record, stage)

    assert payload["final_answer"] == "最后一轮回复"
    assert "最后一轮回复" in payload["message"]
    assert "第一轮回复" not in payload["message"]


def test_apply_qc_stage_to_record_uses_custom_prompt_and_text_creator(monkeypatch):
    record = {
        "id": 9,
        "image": ["/tmp/demo.jpg"],
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n问题"},
            {"role": "assistant", "content": "第一轮回复"},
            {"role": "assistant", "content": "最后一轮回复"},
        ],
    }
    captured = {}

    def fake_prompt_builder(payload: dict[str, object]) -> str:
        captured["payload"] = payload
        return f"PROMPT::{payload['message']}::{payload['final_answer']}"

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        lambda prompt, model=None: {
            "content_parts": {
                "content": '{"score":4,"reason":"","label":"合格"}',
                "reason": "mock reason part",
            }
        },
    )

    stage = {
        "name": "custom_stage",
        "mode": "text",
        "pass_threshold": 3,
        "prompt_builder": fake_prompt_builder,
        "text_creator": "last_turn",
    }

    result = apply_qc_stage_to_record(record, stage)

    assert captured["payload"]["final_answer"] == "最后一轮回复"
    assert captured["payload"]["message"] == json.dumps(
        [{"role": "assistant", "content": "最后一轮回复"}],
        ensure_ascii=False,
        indent=2,
    )
    assert result["qc_results"]["custom_stage"]["score"] == 4


def test_apply_qc_stage_to_record_uses_query_text_creator(monkeypatch):
    record = {
        "id": 10,
        "image_id": "/tmp/demo.jpg",
        "query": "<image>\n这个客厅整体是什么风格？",
    }
    captured = {}

    def fake_prompt_builder(payload: dict[str, object]) -> str:
        captured["payload"] = payload
        return f"PROMPT::{payload['user_query']}"

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        lambda prompt, model=None: {
            "content_parts": {
                "content": '{"score":5,"reason":"","label":"合格"}',
                "reason": "mock reason part",
            }
        },
    )

    stage = {
        "name": "query_quality",
        "mode": "text",
        "pass_threshold": 3,
        "prompt_builder": fake_prompt_builder,
        "text_creator": "query",
    }

    result = apply_qc_stage_to_record(record, stage)

    assert captured["payload"]["user_query"] == "这个客厅整体是什么风格？"
    assert captured["payload"]["message"] == "[]"
    assert result["qc_results"]["query_quality"]["score"] == 5


def test_apply_qc_stage_to_record_writes_qc_results(monkeypatch):
    record = {
        "id": 1,
        "image": ["/tmp/demo.jpg"],
        "conversations": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": "<image>\n问题"},
            {"role": "assistant", "content": "答案"},
        ],
    }
    stage = {
        "name": "overall_quality",
        "mode": "text",
        "pass_threshold": 3,
        "prompt_builder": lambda **_: "prompt",
    }

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        lambda prompt, model=None: {
            "content_parts": {
                "content": '{"score":4,"reason":"","label":"合格"}',
                "reason": "mock reason part",
            }
        },
    )

    result = apply_qc_stage_to_record(record, stage)

    assert result["qc_results"]["overall_quality"]["score"] == 4
    assert result["qc_results"]["overall_quality"]["pass"] is True
    assert result["qc_results"]["overall_quality"]["mode"] == "text"


def test_run_qc_stage_records_applies_named_stage(monkeypatch):
    records = [{"id": 1}, {"id": 2}]
    seen = []

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.apply_qc_stage_to_record",
        lambda record, stage, checked_data_map=None, model=None, force=False: seen.append((record["id"], stage["name"])) or {
            **record,
            "qc_results": {stage["name"]: {"score": 5, "pass": True, "reason": ""}},
        },
    )

    result = run_qc_stage_records(records, stage_name="overall_quality", stages={
        "overall_quality": {"name": "overall_quality", "mode": "text", "pass_threshold": 3}
    })

    assert seen == [(1, "overall_quality"), (2, "overall_quality")]
    assert result[0]["qc_results"]["overall_quality"]["score"] == 5


def test_filter_records_by_qc_threshold_drops_low_scores():
    records = [
        {"id": 1, "qc_results": {"overall_quality": {"score": 4, "pass": True}}},
        {"id": 2, "qc_results": {"overall_quality": {"score": 2, "pass": False}}},
        {"id": 3, "qc_results": {}},
    ]

    kept = filter_records_by_qc_threshold(
        records,
        stage_name="overall_quality",
        min_score=3,
    )

    assert [item["id"] for item in kept] == [1]


def test_overwrite_jsonl_file_rewrites_records(tmp_path):
    output_file = tmp_path / "records.jsonl"
    records = [{"id": 1, "qc_results": {"overall_quality": {"score": 4}}}]

    overwrite_jsonl_file(str(output_file), records)

    lines = output_file.read_text(encoding="utf-8").strip().splitlines()
    assert [json.loads(line) for line in lines] == records


def test_overwrite_jsonl_file_supports_concurrent_rewrite(tmp_path):
    output_file = tmp_path / "records.jsonl"

    def write_once(index: int) -> None:
        overwrite_jsonl_file(str(output_file), [{"id": index}])

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(write_once, index) for index in (1, 2)]
        for future in futures:
            future.result()

    lines = [json.loads(line) for line in output_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    assert lines[0]["id"] in {1, 2}


def test_process_jsonl_file_inplace_updates_source_file(monkeypatch, tmp_path):
    input_file = tmp_path / "input.jsonl"
    input_file.write_text(
        json.dumps({"id": 1, "conversations": [], "image": ["/tmp/demo.jpg"]}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_qc_stage_records",
        lambda records, **kwargs: [
            {
                **records[0],
                "qc_results": {"overall_quality": {"score": 4, "pass": True, "reason": ""}},
            }
        ],
    )

    result = process_jsonl_file_inplace(
        str(input_file),
        stage_name="overall_quality",
    )

    assert result[0]["qc_results"]["overall_quality"]["score"] == 4
    saved = [json.loads(line) for line in input_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert saved[0]["qc_results"]["overall_quality"]["pass"] is True


def test_process_jsonl_file_inplace_skips_existing_stage_result(monkeypatch, tmp_path):
    input_file = tmp_path / "input.jsonl"
    input_file.write_text(
        json.dumps(
            {
                "id": 1,
                "query": "<image>\n这个客厅整体是什么风格？",
                "qc_results": {
                    "query_quality": {
                        "score": 5,
                        "pass": True,
                        "label": "合格",
                        "reason": "",
                    }
                },
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    called = {"count": 0}

    def fake_run_single_call(*args, **kwargs):
        called["count"] += 1
        raise AssertionError("existing stage should not be re-queried")

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        fake_run_single_call,
    )

    result = process_jsonl_file_inplace(
        str(input_file),
        stage_name="query_quality",
        checked_file_path=None,
        max_workers=1,
    )

    assert called["count"] == 0
    assert result[0]["qc_results"]["query_quality"]["score"] == 5


def test_process_jsonl_file_inplace_uses_existing_stage_result_without_checked_file(monkeypatch, tmp_path):
    input_file = tmp_path / "input.jsonl"
    input_file.write_text(
        json.dumps(
            {
                "id": 1,
                "query": "<image>\n这个客厅整体是什么风格？",
                "qc_results": {
                    "query_quality": {
                        "score": 5,
                        "pass": True,
                        "label": "合格",
                        "reason": "",
                    }
                },
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not rerun")),
    )

    result = process_jsonl_file_inplace(
        str(input_file),
        stage_name="query_quality",
        checked_file_path=None,
        max_workers=1,
    )

    assert result[0]["qc_results"]["query_quality"]["score"] == 5


def test_process_jsonl_file_inplace_forces_existing_stage_result(monkeypatch, tmp_path):
    input_file = tmp_path / "input.jsonl"
    input_file.write_text(
        json.dumps(
            {
                "id": 1,
                "query": "<image>\n这个客厅整体是什么风格？",
                "qc_results": {
                    "query_quality": {
                        "score": 5,
                        "pass": True,
                        "label": "合格",
                        "reason": "",
                    }
                },
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "后端.产线.执行类.质检生成.run_single_call",
        lambda prompt, model=None: {
            "content_parts": {
                "content": '{"score":2,"reason":"用户query无法做答","label":"丢弃"}',
                "reason": "mock reason part",
            }
        },
    )

    result = process_jsonl_file_inplace(
        str(input_file),
        stage_name="query_quality",
        checked_file_path=None,
        max_workers=1,
        force=True,
    )

    assert result[0]["qc_results"]["query_quality"]["score"] == 2


def test_qc_pipeline_works_end_to_end_with_mock_api(tmp_path, monkeypatch):
    input_file = tmp_path / "qc_input.jsonl"
    input_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "id": 1,
                        "image_id": "/tmp/demo.jpg",
                        "query": "<image>\n这是什么车？",
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "id": 2,
                        "image_id": "/tmp/demo.jpg",
                        "query": "<image>\n这个图帮我P图改字",
                    },
                    ensure_ascii=False,
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    stage_result = process_jsonl_file_inplace(
        str(input_file),
        stage_name="query_quality",
        checked_file_path=None,
        max_workers=1,
    )

    assert stage_result[0]["qc_results"]["query_quality"]["score"] == 4
    assert stage_result[1]["qc_results"]["query_quality"]["label"] == "丢弃"

    kept = filter_jsonl_file_inplace(
        str(input_file),
        stage_name="query_quality",
        min_score=3,
    )

    assert [item["id"] for item in kept] == [1]
    saved = [
        json.loads(line)
        for line in input_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [item["id"] for item in saved] == [1]
