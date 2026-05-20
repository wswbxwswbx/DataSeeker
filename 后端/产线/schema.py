# -*- coding: utf-8 -*-
"""产线数据契约。"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FirstRoundRecord:
    """首轮生成记录。"""

    id: int
    image_id: str
    query: str
    gemini_ann: Any | None = None


@dataclass(frozen=True)
class ConversationRecord:
    """工具轮和质检轮通用对话记录。"""

    id: int
    image: str | list[str]
    conversations: list[dict[str, Any]]
    question: str | None = None
    final_answer: str | None = None
    extra_info: list[Any] = field(default_factory=list)
