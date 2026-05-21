# -*- coding: utf-8 -*-
"""产线统一编排。"""

from __future__ import annotations

from typing import Any

from 后端.产线.首轮生成 import run_first_round_records
from 后端.产线.工具轮生成 import advance_react_turn
from 后端.产线.质检生成 import run_qc_records


def run_first_round_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """首轮阶段。"""

    # 首轮只负责把原始问答补成带 gemini_ann 的记录。
    return run_first_round_records(records)


def run_react_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """工具轮阶段。"""

    # react 阶段会在同一批记录上连续推进，直到不再产生新状态。
    current = records
    for _ in range(3):
        next_current = [advance_react_turn(record) for record in current]
        if next_current == current:
            break
        current = next_current
    return current


def run_qc_stage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """质检阶段。"""

    # 质检阶段只做最终判定，不修改 react 产物的主结构。
    return run_qc_records(records)


def run_pipeline(records: list[dict[str, Any]], *, max_turns: int = 3) -> list[dict[str, Any]]:
    """统一执行首轮、工具轮和质检轮。"""

    current = run_first_round_stage(records)
    for _ in range(max_turns):
        next_current = run_react_stage(current)
        if next_current == current:
            break
        current = next_current
    return run_qc_stage(current)
