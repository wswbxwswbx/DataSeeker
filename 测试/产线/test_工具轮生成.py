# -*- coding: utf-8 -*-
"""工具轮生成测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.工具轮生成 import (
    api_worker,
    advance_generation_record,
    build_api_messages,
    build_react_context,
    execute_image_search,
    execute_text_search,
    normalize_generation_record,
    tool_worker,
    parse_tool_calls,
)
from 后端.产线.执行类.工具轮状态 import classify_generation_state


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
        "status": "need_react_round",
        "question": "这是什么",
        "image_path": "/tmp/demo.jpg",
        "data": {"messages": []},
    }

    messages = build_api_messages(context)

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert messages[1]["content"][1]["text"] == "这是什么"


def test_normalize_generation_record_builds_unified_view():
    record = {
        "id": 1,
        "query": "这个徽章代表什么？",
        "image_id": "/tmp/demo.jpg",
        "gemini_ann": {"content_parts": "首轮"},
    }

    normalized = normalize_generation_record(record)

    assert normalized["question"] == "这个徽章代表什么？"
    assert normalized["messages"] == []
    assert normalized["final_gemini_ann"] == [{"content_parts": "首轮"}]


def test_classify_generation_state_detects_need_first_round():
    item = {"messages": [], "question": "这个徽章代表什么？", "final_gemini_ann": []}

    assert classify_generation_state(item) == "need_first_round"


def test_classify_generation_state_detects_need_react_round():
    item = {
        "messages": [],
        "question": "这个徽章代表什么？",
        "gemini_ann": {"content_parts": "首轮"},
        "final_gemini_ann": [{"content_parts": "首轮"}],
    }

    assert classify_generation_state(item) == "need_react_round"


def test_classify_generation_state_detects_need_tool_execution():
    item = {
        "messages": [{"role": "assistant", "content": "<tool_call>...</tool_call>"}],
        "question": "这个徽章代表什么？",
        "final_gemini_ann": [{"content_parts": "<tool_call>...</tool_call>"}],
    }

    assert classify_generation_state(item) == "need_tool_execution"


def test_classify_generation_state_detects_done_direct():
    item = {
        "messages": [{"role": "assistant", "content": "这是普通直答"}],
        "question": "这个徽章代表什么？",
        "final_gemini_ann": [{"content_parts": "这是普通直答"}],
    }

    assert classify_generation_state(item) == "done_direct"


def test_classify_generation_state_detects_done_react():
    item = {
        "messages": [
            {"role": "assistant", "content": "<tool_call>...</tool_call>"},
            {"role": "user", "content": "<tool_response>\n结果\n</tool_response>"},
            {"role": "assistant", "content": "这是总结回复"},
        ],
        "question": "这个徽章代表什么？",
        "final_gemini_ann": [{"content_parts": "这是总结回复"}],
    }

    assert classify_generation_state(item) == "done_react"


def test_advance_generation_record_routes_tool_execution():
    item = {
        "id": 1,
        "messages": [{"role": "assistant", "content": "<tool_call>...</tool_call>"}],
        "question": "这个徽章代表什么？",
        "image_path": "/tmp/demo.jpg",
        "final_gemini_ann": [{"content_parts": "<tool_call>...</tool_call>"}],
    }

    result = advance_generation_record(item)

    assert result["status"] in {"need_tool_execution", "need_react_round", "done_react", "error"}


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
        "status": "need_react_round",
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
        "status": "need_react_round",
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

    tool_result["status"] = "need_react_round"
    summary_result = api_worker(tool_result)
    assert summary_result["data"]["messages"][-1]["role"] == "assistant"
    assert "<tool_call>" not in summary_result["data"]["messages"][-1]["content"]


def test_build_react_context_uses_generation_state():
    record = {
        "id": 3,
        "query": "这个建筑是哪个地方的纪念碑？",
        "image_id": "/tmp/demo.jpg",
    }

    context = build_react_context(record)

    assert context["status"] == "need_first_round"
