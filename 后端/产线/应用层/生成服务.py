# -*- coding: utf-8 -*-
"""统一生成阶段应用服务。"""

from __future__ import annotations

import json
from typing import Any

from 后端.产线.应用层.通用 import ensure_parent_dir, load_jsonl_records
from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.工具轮状态 import GENERATION_TERMINAL_STATES, classify_generation_state
from 后端.产线.执行类.工具轮生成 import advance_generation_record, normalize_generation_record
from 后端.产线.执行类.首轮生成 import deduplicate_jsonl, load_raw_data
from 后端.产线.执行类.质检生成 import overwrite_jsonl_file
from 后端.产线.配置类.路径 import resolve_project_path


CONFIG = PipelineConfig()
CONVERSATION_SYSTEM_PREFIX = "You are a helpful assistant. "


def run_generation_records(
    records: list[dict[str, Any]],
    *,
    max_steps: int = CONFIG.react_max_turns,
) -> list[dict[str, Any]]:
    """统一推进首轮和工具轮。"""

    current = [normalize_generation_record(record) for record in records]
    for _ in range(max_steps):
        next_current = [advance_generation_record(record)["data"] for record in current]
        if next_current == current:
            break
        current = next_current
        if all(classify_generation_state(record) in GENERATION_TERMINAL_STATES for record in current):
            break
    return current


def build_conversation_messages(record: dict[str, Any]) -> list[dict[str, Any]]:
    """把统一生成记录映射成 conversations。"""

    system_message = {
        "role": "system",
        "content": f"{CONVERSATION_SYSTEM_PREFIX}{CONFIG.react_system_prompt_first}",
    }
    user_message = {
        "role": "user",
        "content": str(record.get("query") or record.get("question") or ""),
    }
    messages = list(record.get("messages") or [])
    if not messages:
        final_answer = ""
        final_gemini_ann = record.get("final_gemini_ann") or []
        if final_gemini_ann:
            final_answer = str(final_gemini_ann[-1].get("content_parts", ""))
        elif record.get("gemini_ann"):
            final_answer = str(record["gemini_ann"].get("content_parts", ""))
        if final_answer:
            messages = [{"role": "assistant", "content": final_answer}]
    return [system_message, user_message, *messages]


def convert_generation_record(record: dict[str, Any]) -> dict[str, Any] | None:
    """把完成态记录转换为质检输入格式。"""

    normalized = normalize_generation_record(record)
    state = classify_generation_state(normalized)
    if state not in {"done_direct", "done_react"}:
        return None
    image_id = normalized.get("image_id") or normalized.get("image")
    image_list = image_id if isinstance(image_id, list) else [image_id]
    return {
        "id": normalized.get("id"),
        "image": image_list,
        "conversations": build_conversation_messages(normalized),
        "extraInfo": list(normalized.get("extraInfo") or normalized.get("extra_info") or []),
    }


def write_converted_generation_file(
    records: list[dict[str, Any]],
    *,
    output_file: str = CONFIG.qc_default_input_file,
) -> list[dict[str, Any]]:
    """把完成态记录写成质检输入 JSON 文件。"""

    ensure_parent_dir(output_file)
    resolved_output_file = resolve_project_path(output_file)
    assert resolved_output_file is not None
    converted = [
        item
        for item in (convert_generation_record(record) for record in records)
        if item is not None
    ]
    with open(resolved_output_file, "w", encoding="utf-8") as file:
        json.dump(converted, file, ensure_ascii=False, indent=2)
    return converted


def run_generation_file(
    *,
    input_file: str = CONFIG.first_round_raw_data_file,
    output_file: str = CONFIG.react_output_file,
    converted_output_file: str = CONFIG.qc_default_input_file,
    max_steps: int = CONFIG.react_max_turns,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """统一生成文件流程。"""

    ensure_parent_dir(output_file)
    try:
        records = load_jsonl_records(output_file, limit=limit)
    except FileNotFoundError:
        records = load_raw_data(input_file)
        if limit is not None:
            records = records[:limit]
    if not records:
        return []
    results = run_generation_records(records, max_steps=max_steps)
    overwrite_jsonl_file(output_file, results)
    deduplicate_jsonl(output_file)
    write_converted_generation_file(results, output_file=converted_output_file)
    return results
