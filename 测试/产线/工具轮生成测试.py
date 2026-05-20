# -*- coding: utf-8 -*-
"""工具轮生成测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.工具轮生成 import (
    build_api_messages,
    execute_image_search,
    execute_text_search,
    parse_tool_calls,
)


def test_parse_tool_calls_extracts_multiple_calls():
    content = """
<tool_call>{"name":"text_search","arguments":{"query_list":["北京天气"]}}</tool_call>
<tool_call>{"name":"image_search","arguments":{"bounding_box":[100,200,300,400]}}</tool_call>
"""

    result = parse_tool_calls(content)

    assert [item["name"] for item in result] == ["text_search", "image_search"]


def test_execute_text_search_keeps_mock_shape():
    result = execute_text_search(["苹果发布会"])

    assert result == ["苹果发布会 的 mock 检索结果"]


def test_execute_image_search_uses_full_image_when_bbox_missing():
    result = execute_image_search(None, "/tmp/demo.jpg")

    assert result == ["mock-webinfo:mock-bas|h=1000|w=1000|full=True|pos=None"]


def test_build_api_messages_builds_first_round_messages(monkeypatch):
    monkeypatch.setattr("后端.产线.工具轮生成.process_image", lambda _: "abc123")
    context = {
        "status": "need_api_first",
        "question": "这是什么",
        "image_path": "/tmp/demo.jpg",
        "data": {"messages": []},
    }

    messages = build_api_messages(context)

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert messages[1]["content"][1]["text"] == "这是什么"
