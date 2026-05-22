# -*- coding: utf-8 -*-
"""tools.main 测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.main import run_single_call


def test_run_single_call_returns_qc_json():
    result = run_single_call([{"role": "system", "content": "请你作为数据质检员"}])

    assert result["content_parts"]["content"] == '{"score":4,"label":"合格","reason":""}'
    assert result["content_parts"]["reason"] == "mock qc reason part"


def test_run_single_call_returns_continuation_qc_json():
    result = run_single_call(
        [{"role": "system", "content": "请你作为多轮对话接续质检员，判断这句坏接续是否自然"}]
    )

    assert result["content_parts"]["content"] == '{"score":2,"label":"丢弃","reason":"接续不合理"}'
    assert result["content_parts"]["reason"] == "mock qc reason part"


def test_run_single_call_returns_tool_call_mock():
    result = run_single_call(
        [
            {"role": "system", "content": "react"},
            {"role": "assistant", "content": "<tool_response>ok</tool_response>"},
        ]
    )

    assert "马来西亚国徽" in result["content_parts"]


def test_run_single_call_returns_default_mock():
    result = run_single_call([{"role": "user", "content": "你好"}])

    assert result["content_parts"] == "这是一个 mock 回复。"
