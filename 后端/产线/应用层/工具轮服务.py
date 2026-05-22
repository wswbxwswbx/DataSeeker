# -*- coding: utf-8 -*-
"""工具轮阶段应用服务。"""

from __future__ import annotations

from typing import Any

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.工具轮生成 import (
    build_task_contexts,
    deduplicate_output_file,
    load_processed_records,
    run_react_file,
)


CONFIG = PipelineConfig()


def collect_react_records(
    *,
    batch_size: int = CONFIG.react_batch_size,
    input_file: str = CONFIG.react_input_file,
    output_file: str = CONFIG.react_output_file,
) -> list[dict[str, Any]]:
    """收集工具轮待处理记录，优先复用历史上下文。"""

    exist_records = load_processed_records(output_file)
    contexts = build_task_contexts(batch_size, exist_records, input_file=input_file)
    return [item["data"] for item in contexts]


def run_react_file_service(
    *,
    input_file: str = CONFIG.react_input_file,
    output_file: str = CONFIG.react_output_file,
    batch_size: int = CONFIG.react_batch_size,
    max_turns: int = CONFIG.react_max_turns,
) -> list[dict[str, Any]]:
    """执行工具轮文件处理流程。"""

    return run_react_file(
        input_file=input_file,
        output_file=output_file,
        batch_size=batch_size,
        max_turns=max_turns,
    )


def run_react_loop_service(*, max_turns: int = CONFIG.react_max_turns) -> list[dict[str, Any]]:
    """兼容旧多轮入口的工具轮服务。"""

    deduplicate_output_file()
    return run_react_file_service(max_turns=max_turns)
