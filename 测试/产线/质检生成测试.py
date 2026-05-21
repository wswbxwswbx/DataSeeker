# -*- coding: utf-8 -*-
"""质检生成测试。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.质检生成 import (
    build_qc_prompt,
    deduplicate_final_results,
    extract_user_query,
    load_checked_data,
    process_jsonl_file,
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


def test_default_qc_paths_use_data_directory():
    from 后端.产线.配置类.配置 import PipelineConfig

    config = PipelineConfig()

    assert config.qc_default_input_file == "数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl"
    assert config.qc_default_checked_file == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"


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

    assert result == [{"id": 1, "label": "合格", "reason": ""}]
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
