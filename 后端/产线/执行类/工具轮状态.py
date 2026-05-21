# -*- coding: utf-8 -*-
"""工具轮状态判断。"""

from __future__ import annotations

from typing import Any


REACT_FINAL_STATES = {"done", "error"}
REACT_NEED_API_STATES = {"need_api_first", "need_api_react"}


def classify_pipeline_state(data_item: dict[str, Any]) -> str:
    """根据完整数据判断该进入哪一段产线。

    输入：一条完整记录，通常包含 question、messages、final_gemini_ann。
    输出：状态字符串，如 `no_gemini`、`need_api_first`、`need_tool`、`done`。
    """

    # 先判断是否已经有首轮结果，再看是否轮到工具轮或总结轮。
    try:
        if len(data_item["question"]) > 100:
            return "too_long"
    except KeyError:
        return "error"

    messages = data_item.get("messages", [])
    final_gemini_ann = data_item.get("final_gemini_ann", [])
    last_content = (
        messages[-1]["content"]
        if messages
        else (
            final_gemini_ann[-1].get("content_parts", "")
            if final_gemini_ann and final_gemini_ann[-1] is not None
            else ""
        )
    )
    if not final_gemini_ann:
        return "no_gemini"
    if not messages:
        return "need_api_first"
    if "<tool_response>" in messages[-1]["content"]:
        return "need_api_react"
    if "<tool_call>" in last_content:
        return "need_tool"
    return "done"


def classify_react_state(data_item: dict[str, Any]) -> str:
    """根据 react 消息判断当前状态。

    输入：react 阶段中的单条记录。
    输出：`need_api_first`、`need_api_react`、`need_tool`、`done` 或 `error`。
    """

    # react 阶段只关心当前消息链，不再回头看原始文件结构。
    messages = data_item.get("messages", [])
    if not messages:
        return "need_api_first"
    if messages[-1].get("role") == "user" and "<tool_response>" in messages[-1].get("content", ""):
        return "need_api_react"
    if messages[-1].get("role") == "assistant" and "<tool_call>" in messages[-1].get("content", ""):
        return "need_tool"
    if messages[-1].get("role") == "assistant":
        return "done"
    return "error"
