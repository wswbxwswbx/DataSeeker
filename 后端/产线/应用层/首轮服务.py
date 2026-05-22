# -*- coding: utf-8 -*-
"""首轮阶段应用服务。"""

from __future__ import annotations

import os
from typing import Any

from 后端.产线.应用层.通用 import ensure_parent_dir, load_processed_id_set
from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.首轮生成 import (
    deduplicate_jsonl,
    load_raw_data,
    run_first_round_records,
)


CONFIG = PipelineConfig()


def collect_pending_first_round_records(
    *,
    raw_data_file: str = CONFIG.first_round_raw_data_file,
    output_file: str = CONFIG.first_round_output_file,
    batch_size: int = CONFIG.first_round_batch_size,
) -> list[dict[str, Any]]:
    """收集尚未完成首轮生成的记录。"""

    raw_records = load_raw_data(raw_data_file)
    processed_ids = load_processed_id_set(output_file, required_field="gemini_ann")
    pending: list[dict[str, Any]] = []
    for item in raw_records[:batch_size]:
        if item.get("id") not in processed_ids:
            pending.append(item)
    return pending


def run_first_round_file(
    *,
    raw_data_file: str = CONFIG.first_round_raw_data_file,
    output_file: str = CONFIG.first_round_output_file,
    system_prompt: str = CONFIG.first_round_system_prompt,
    model_name: str = CONFIG.first_round_model_name,
    max_workers: int = CONFIG.first_round_max_workers,
    batch_size: int = CONFIG.first_round_batch_size,
) -> list[dict[str, Any]]:
    """执行首轮文件处理流程。"""

    ensure_parent_dir(output_file)
    records = collect_pending_first_round_records(
        raw_data_file=raw_data_file,
        output_file=output_file,
        batch_size=batch_size,
    )
    if not records:
        return []
    results = run_first_round_records(
        records,
        system_prompt=system_prompt,
        model_name=model_name,
        max_workers=max_workers,
        output_file=output_file,
    )
    deduplicate_jsonl(output_file)
    return results


def run_first_round_main() -> None:
    """沿用旧主入口的首轮服务调用。"""

    os.environ["HTTP_PROXY"] = CONFIG.proxy_first_round
    os.environ["HTTPS_PROXY"] = CONFIG.proxy_first_round
    deduplicate_jsonl(CONFIG.first_round_output_file)
    run_first_round_file()
