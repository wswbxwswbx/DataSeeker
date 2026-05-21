# -*- coding: utf-8 -*-
"""首轮生成命令行入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置 import PipelineConfig
from 后端.产线.流水线 import run_pipeline
from 后端.产线.首轮生成 import load_raw_data


if __name__ == "__main__":
    config = PipelineConfig()
    records = load_raw_data(config.first_round_raw_data_file)
    run_pipeline(records)
