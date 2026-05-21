# -*- coding: utf-8 -*-
"""
完整数据生成启动脚本。

作用：
- 串起首轮、工具轮、质检轮的全流程
- 适合一键跑完整数据产线

说明：
- 这是整条产线的总入口
- 如果只想跑单阶段，优先使用对应的单阶段脚本
"""

import sys
from pathlib import Path

# 让脚本可以直接通过 `python 脚本/造完整数据.py` 启动
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.流水线 import run_pipeline
from 后端.产线.执行类.首轮生成 import load_raw_data


if __name__ == "__main__":
    # 1. 读取统一配置
    config = PipelineConfig()
    # 2. 读取首轮原始样本
    records = load_raw_data(config.first_round_raw_data_file)
    # 3. 将样本交给总流水线，一次性推进到质检
    run_pipeline(records)
