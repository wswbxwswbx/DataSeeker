# -*- coding: utf-8 -*-
"""产线统一编排。"""

from __future__ import annotations

from typing import Any

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.应用层.生成服务 import run_generation_file, run_generation_records
from 后端.产线.应用层.质检服务 import run_qc_file
from 后端.产线.执行类.质检生成 import run_qc_records


CONFIG = PipelineConfig()


def run_generation_stage(records: list[dict[str, Any]], *, max_steps: int = 3) -> list[dict[str, Any]]:
    """统一执行首轮和工具轮生成阶段。"""

    return run_generation_records(records, max_steps=max_steps)


def run_qc_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """质检阶段。

    输入：react 完成后的记录。
    输出：带 `label` / `reason` 的质检结果。
    """

    # 质检阶段只做最终判定，不修改 react 产物的主结构。
    return run_qc_records(records)


def run_pipeline(records: list[dict[str, Any]], *, max_turns: int = 3) -> list[dict[str, Any]]:
    """统一执行首轮、工具轮和质检轮。

    输入：原始记录列表。
    输出：完整跑通三段后的最终结果。
    """

    current = run_generation_stage(records, max_steps=max_turns)
    return run_qc_stage(current)


def run_pipeline_files() -> None:
    """统一执行首轮、工具轮和质检轮的文件流程。"""

    run_generation_file(
        input_file=CONFIG.first_round_raw_data_file,
        output_file=CONFIG.react_output_file,
        converted_output_file=CONFIG.qc_default_input_file,
        max_steps=CONFIG.react_max_turns,
    )
    run_qc_file(
        input_file=CONFIG.qc_default_input_file,
        checked_file=CONFIG.qc_default_checked_file,
    )
