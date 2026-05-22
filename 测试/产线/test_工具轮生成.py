# -*- coding: utf-8 -*-
"""工具轮生成测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.工具轮生成 import (
    api_worker,
    advance_react_turn,
    build_api_messages,
    execute_image_search,
    execute_text_search,
    tool_worker,
    parse_tool_calls,
)
from 后端.产线.执行类.工具轮状态 import classify_react_state, classify_pipeline_state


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
    monkeypatch.setattr("后端.产线.执行类.工具轮生成.process_image", lambda _: "abc123")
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


def test_classify_react_state_detects_first_tool_turn():
    item = {"messages": [], "question": "这个徽章代表什么？"}

    assert classify_react_state(item) == "need_api_first"


def test_classify_pipeline_state_detects_first_api_turn():
    item = {"messages": [], "question": "这个徽章代表什么？"}

    assert classify_pipeline_state(item) == "no_gemini"


def test_advance_react_turn_keeps_summary_or_tool_state():
    item = {
        "messages": [{"role": "assistant", "content": "<tool_call>...</tool_call>"}],
        "question": "这个徽章代表什么？",
    }

    result = advance_react_turn(item)

    assert result["status"] in {"need_tool", "need_api_react", "done", "error"}


def test_api_worker_builds_summary_round_after_tool_response(monkeypatch):
    monkeypatch.setattr("后端.产线.执行类.工具轮生成.process_image", lambda _: "abc123")

    def fake_call_model_api(messages):
        assert messages[-1]["content"].startswith("<tool_response>")
        return {
            "content_parts": "这是结合工具结果得到的总结回复。",
        }

    monkeypatch.setattr("后端.产线.执行类.工具轮生成.call_model_api", fake_call_model_api)
    context = {
        "id": 1,
        "status": "need_api_react",
        "question": "底座中间那个带老虎的徽章代表什么？",
        "image_path": "/tmp/demo.jpg",
        "data": {
            "messages": [
                {
                    "role": "assistant",
                    "content": (
                        "好的呢，我这就去查查这个徽章的来历。"
                        "<think>识别图中纪念碑，并查询底座上马来西亚国徽的各部分含义。</think>"
                        "<tool_call>{'name': 'image_search', 'input_schema': {'bounding_box': [725, 439, 860, 678]}}</tool_call>"
                        "<tool_call>{'name': 'text_search', 'input_schema': {'query_list': ['马来西亚国徽含义', '国家英雄纪念碑 徽章']}}</tool_call>"
                    ),
                },
                {
                    "role": "user",
                    "content": "<tool_response>\nXXXX\n</tool_response>",
                },
            ],
            "final_gemini_ann": [],
        },
    }

    result = api_worker(context)

    assert result["data"]["messages"][-1]["role"] == "assistant"
    assert "总结回复" in result["data"]["messages"][-1]["content"]
    assert "<tool_call>" not in result["data"]["messages"][-1]["content"]


def test_react_flow_runs_tool_round_then_summary_round(monkeypatch):
    monkeypatch.setattr("后端.产线.执行类.工具轮生成.process_image", lambda _: "abc123")
    context = {
        "id": 2,
        "status": "need_api_first",
        "question": "底座中间那个带老虎的徽章代表什么？",
        "image_path": "/tmp/demo.jpg",
        "data": {
            "messages": [],
            "final_gemini_ann": [],
        },
    }

    first_result = api_worker(context)
    assert "<think>" in first_result["data"]["messages"][-1]["content"]
    assert "<tool_call>" in first_result["data"]["messages"][-1]["content"]

    tool_result = tool_worker(first_result)
    assert tool_result["data"]["messages"][-1]["content"].startswith("<tool_response>")

    tool_result["status"] = "need_api_react"
    summary_result = api_worker(tool_result)
    assert summary_result["data"]["messages"][-1]["role"] == "assistant"
    assert "<tool_call>" not in summary_result["data"]["messages"][-1]["content"]
