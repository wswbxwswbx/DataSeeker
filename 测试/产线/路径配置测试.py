# -*- coding: utf-8 -*-
"""产线路径与配置测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.配置类.路径 import PipelinePaths
from 后端.产线.配置类.配置 import PipelineConfig


def test_pipeline_paths_points_to_data_dirs():
    paths = PipelinePaths()

    assert str(paths.first_round) == "数据/03-中间产物"
    assert str(paths.checked_output) == "数据/04-质检样例"


def test_pipeline_config_keeps_pipeline_defaults():
    config = PipelineConfig()

    assert config.first_round_output_file == "数据/03-中间产物/02_gemini_conv.jsonl"
    assert config.react_output_file == "数据/03-中间产物/03_gemini_conv.jsonl"
    assert config.qc_default_checked_file == "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"
