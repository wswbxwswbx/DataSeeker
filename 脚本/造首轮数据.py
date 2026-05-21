# -*- coding: utf-8 -*-
"""
首轮数据生成启动脚本。

作用：
- 从首轮原始输入文件读取样本
- 交给产线里的首轮执行模块处理
- 输出首轮中间结果，供后续工具轮继续使用

适用场景：
- 只想先跑首轮造数
- 想检查原始输入到首轮结果的最小链路
"""

import sys
from pathlib import Path

# 让脚本可以直接通过 `python 脚本/造首轮数据.py` 启动
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.首轮生成 import load_raw_data, run_first_round_records


if __name__ == "__main__":
    # 1. 读取统一配置，避免脚本中散落硬编码路径
    config = PipelineConfig()
    # 2. 按配置读取首轮原始输入数据
    records = load_raw_data(config.first_round_raw_data_file)
    # 3. 交给首轮执行模块处理并落盘
    run_first_round_records(
        records,
        system_prompt=config.first_round_system_prompt,
        model_name=config.first_round_model_name,
        max_workers=config.first_round_max_workers,
        output_file=config.first_round_output_file,
    )
