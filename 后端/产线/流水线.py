# -*- coding: utf-8 -*-
"""产线统一编排。"""

from __future__ import annotations

from typing import Any

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.应用层.工具轮服务 import run_react_file_service
from 后端.产线.应用层.质检服务 import run_qc_file
from 后端.产线.应用层.首轮服务 import run_first_round_file
from 后端.产线.执行类.首轮生成 import run_first_round_records
from 后端.产线.执行类.工具轮生成 import advance_react_turn
from 后端.产线.执行类.质检生成 import run_qc_records


CONFIG = PipelineConfig()


def run_first_round_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """首轮阶段。

    输入：原始样本列表。
    输出：补齐 `gemini_ann` 的首轮结果。
    """

    # 首轮只负责把原始问答补成带 gemini_ann 的记录。
    return run_first_round_records(records)


def run_react_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """工具轮阶段。

    输入：首轮或上一次 react 的结果。
    输出：继续推进后的 react 结果。
    """

    # react 阶段会在同一批记录上连续推进，直到不再产生新状态。
    current = records
    for _ in range(3):
        next_current = [advance_react_turn(record) for record in current]
        if next_current == current:
            break
        current = next_current
    return current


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

    current = run_first_round_stage(records)
    for _ in range(max_turns):
        next_current = run_react_stage(current)
        if next_current == current:
            break
        current = next_current
    return run_qc_stage(current)


def run_pipeline_files() -> None:
    """统一执行首轮、工具轮和质检轮的文件流程。"""

    run_first_round_file()
    run_react_file_service()
    run_qc_file(
        input_file=CONFIG.react_output_file,
        checked_file=CONFIG.qc_default_checked_file,
    )
