# -*- coding: utf-8 -*-
"""脚本入口测试。"""

import runpy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_first_round_script_delegates_to_service(monkeypatch):
    called = {}

    monkeypatch.setattr(
        "后端.产线.应用层.首轮服务.run_first_round_file",
        lambda **kwargs: called.update(kwargs),
    )

    runpy.run_path("脚本/造首轮数据.py", run_name="__main__")

    assert called["raw_data_file"] == "数据/01-输入样例/样例_输入.jsonl"
    assert called["output_file"] == "数据/03-中间产物/02_gemini_conv.jsonl"


def test_react_script_delegates_to_service(monkeypatch):
    called = {}

    monkeypatch.setattr(
        "后端.产线.应用层.工具轮服务.run_react_file_service",
        lambda **kwargs: called.update(kwargs) or [],
    )

    runpy.run_path("脚本/造工具总结轮数据.py", run_name="__main__")

    assert called["input_file"] == "数据/03-中间产物/02_gemini_conv.jsonl"
    assert called["output_file"] == "数据/03-中间产物/03_gemini_conv.jsonl"


def test_qc_script_delegates_default_mode_to_service(monkeypatch):
    called = {}

    monkeypatch.setattr(
        "后端.产线.应用层.质检服务.run_qc_file",
        lambda **kwargs: called.update(kwargs) or [],
    )
    monkeypatch.setattr(sys, "argv", ["质检数据.py"])

    runpy.run_path("脚本/质检数据.py", run_name="__main__")

    assert called["input_file"] == "数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl"
    assert called["checked_file"] == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"


def test_full_pipeline_script_delegates_to_pipeline_files(monkeypatch):
    called = {"value": False}

    monkeypatch.setattr(
        "后端.产线.流水线.run_pipeline_files",
        lambda: called.update(value=True),
    )

    runpy.run_path("脚本/造完整数据.py", run_name="__main__")

    assert called["value"] is True


@pytest.mark.parametrize(
    ("relative_path", "expected_suffix"),
    [
        ("数据/01-输入样例/样例_输入.jsonl", "数据/01-输入样例/样例_输入.jsonl"),
        ("数据/03-中间产物/02_gemini_conv.jsonl", "数据/03-中间产物/02_gemini_conv.jsonl"),
        ("数据/03-中间产物/03_gemini_conv.jsonl", "数据/03-中间产物/03_gemini_conv.jsonl"),
    ],
)
def test_pipeline_relative_paths_work_when_cwd_is_script_dir(monkeypatch, relative_path, expected_suffix):
    from 后端.产线.配置类.路径 import resolve_project_path

    monkeypatch.chdir(Path(__file__).resolve().parents[2] / "脚本")

    resolved = resolve_project_path(relative_path)

    assert resolved is not None
    assert resolved.parent.exists()
    assert str(resolved).endswith(expected_suffix)
