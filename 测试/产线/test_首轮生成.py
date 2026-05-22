# -*- coding: utf-8 -*-
"""首轮生成器测试。"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.执行类.首轮生成 import (
    build_first_round_messages,
    convert_image_path,
    load_raw_data,
)
from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.配置类.schema import FirstRoundRecord


def test_first_round_builds_system_and_user_messages():
    record = FirstRoundRecord(id=1, image_id="/tmp/demo.jpg", query="<image>\n问题")

    result = build_first_round_messages(record, "abc")

    assert result[0]["role"] == "system"
    assert result[1]["role"] == "user"
    assert result[1]["content"][1]["text"] == "问题"


def test_convert_image_path_keeps_current_rule():
    image_id = (
        "/home/ma-user/work/dataset/小艺看世界DPO数据生产-FP采集/各类别采集/"
        "出行与交通类/汽车座舱/12.jpg"
    )
    expected = os.path.join(
        r"D:\vqa_dsvl_dataset\mtp\各类别采集",
        "出行与交通类/汽车座舱/12.jpg",
    )
    assert convert_image_path(image_id) == expected

    assert convert_image_path("C:/data/huiliu/sub/12.jpg") == os.path.join(
        r"C:\Users\w00848649\Downloads\huiliu\huiliu0_sample",
        "12.jpg",
    )


def test_default_first_round_input_points_to_sample_file():
    config = PipelineConfig()

    assert config.first_round_raw_data_file == "数据/01-输入样例/样例_输入.jsonl"


def test_default_intermediate_output_paths_use_data_directory():
    config = PipelineConfig()

    assert config.first_round_output_file == "数据/03-中间产物/02_gemini_conv.jsonl"
    assert config.react_input_file == "数据/03-中间产物/02_gemini_conv.jsonl"
    assert config.react_output_file == "数据/03-中间产物/03_gemini_conv.jsonl"


def test_load_raw_data_supports_jsonl_sample_file():
    records = load_raw_data("数据/01-输入样例/样例_输入.jsonl")

    assert len(records) == 3
    assert {item["id"] for item in records} == {1, 2, 3}
    assert all("image_id" in item for item in records)
