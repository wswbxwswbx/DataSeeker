# -*- coding: utf-8 -*-
"""质检阶段应用服务。"""

from __future__ import annotations

from typing import Any

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.质检生成 import (
    filter_jsonl_file_inplace,
    process_jsonl_file,
    process_jsonl_file_inplace,
)


CONFIG = PipelineConfig()


def build_qc_file_args(
    *,
    input_file: str | None,
    checked_file: str | None,
    output_file: str | None,
) -> dict[str, Any]:
    """整理质检文件参数。"""

    return {
        "input_file": input_file or CONFIG.qc_default_input_file,
        "checked_file": checked_file or CONFIG.qc_default_checked_file,
        "output_file": output_file,
    }


def run_qc_file(
    *,
    input_file: str,
    checked_file: str,
    output_file: str | None = None,
    max_sample_count: int = CONFIG.qc_max_sample_count,
    max_workers: int = CONFIG.qc_max_workers,
    auto_save_batch: int = CONFIG.qc_auto_save_batch,
) -> list[dict[str, Any]]:
    """执行标准质检文件流程。"""

    return process_jsonl_file(
        input_file,
        checked_file,
        output_path=output_file,
        max_sample_count=max_sample_count,
        max_workers=max_workers,
        auto_save_batch=auto_save_batch,
    )


def run_qc_inplace_stage(
    *,
    input_file: str,
    stage_name: str,
    checked_file: str | None = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    """执行原地质检阶段。"""

    return process_jsonl_file_inplace(
        input_file,
        stage_name=stage_name,
        checked_file_path=checked_file,
        force=force,
    )


def run_qc_filter_stage(
    *,
    input_file: str,
    stage_name: str,
    min_score: int | None = None,
    require_pass: bool = False,
) -> list[dict[str, Any]]:
    """执行质检过滤阶段。"""

    return filter_jsonl_file_inplace(
        input_file,
        stage_name=stage_name,
        min_score=min_score,
        require_pass=require_pass,
    )
