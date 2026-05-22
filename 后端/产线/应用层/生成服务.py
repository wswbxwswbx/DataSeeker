# -*- coding: utf-8 -*-
"""统一生成阶段应用服务。"""

from __future__ import annotations

from typing import Any

from 后端.产线.应用层.通用 import ensure_parent_dir, load_jsonl_records
from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.工具轮状态 import GENERATION_TERMINAL_STATES, classify_generation_state
from 后端.产线.执行类.工具轮生成 import advance_generation_record, normalize_generation_record
from 后端.产线.执行类.首轮生成 import deduplicate_jsonl, load_raw_data
from 后端.产线.执行类.质检生成 import overwrite_jsonl_file


CONFIG = PipelineConfig()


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


def run_generation_file(
    *,
    input_file: str = CONFIG.first_round_raw_data_file,
    output_file: str = CONFIG.react_output_file,
    max_steps: int = CONFIG.react_max_turns,
) -> list[dict[str, Any]]:
    """统一生成文件流程。"""

    ensure_parent_dir(output_file)
    try:
        records = load_jsonl_records(output_file)
    except FileNotFoundError:
        records = load_raw_data(input_file)
    if not records:
        return []
    results = run_generation_records(records, max_steps=max_steps)
    overwrite_jsonl_file(output_file, results)
    deduplicate_jsonl(output_file)
    return results
