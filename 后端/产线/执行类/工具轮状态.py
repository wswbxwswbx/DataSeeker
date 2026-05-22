# -*- coding: utf-8 -*-
"""统一生成状态判断。"""

from __future__ import annotations

from typing import Any


GENERATION_TERMINAL_STATES = {"done_direct", "done_react", "error"}
GENERATION_ACTIVE_STATES = {
    "need_first_round",
    "need_react_round",
    "need_tool_execution",
}


def classify_generation_state(data_item: dict[str, Any]) -> str:
    """根据完整记录判断统一生成状态。

    输入：一条完整记录，通常包含 question、messages、gemini_ann、final_gemini_ann。
    输出：统一状态字符串。
    """

    question = str(data_item.get("question", "")).strip()
    if not question:
        return "error"

    messages = data_item.get("messages", [])
    if not isinstance(messages, list):
        return "error"
    gemini_ann = data_item.get("gemini_ann")
    final_gemini_ann = data_item.get("final_gemini_ann", [])
    if not final_gemini_ann:
        return "need_first_round" if gemini_ann is None else "need_react_round"
    if not messages:
        return "need_react_round"

    last_message = messages[-1]
    if not isinstance(last_message, dict):
        return "error"
    last_role = last_message.get("role")
    last_content = str(last_message.get("content", ""))
    if last_role == "assistant" and "<tool_call>" in last_content:
        return "need_tool_execution"
    if last_role == "user" and "<tool_response>" in last_content:
        return "need_react_round"
    if last_role == "assistant":
        has_react_trace = any(
            "<tool_call>" in str(message.get("content", ""))
            or "<tool_response>" in str(message.get("content", ""))
            for message in messages
            if isinstance(message, dict)
        )
        return "done_react" if has_react_trace else "done_direct"
    return "error"
