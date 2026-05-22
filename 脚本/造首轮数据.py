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
from 后端.产线.应用层.首轮服务 import run_first_round_file


if __name__ == "__main__":
    config = PipelineConfig()
    run_first_round_file(
        raw_data_file=config.first_round_raw_data_file,
        output_file=config.first_round_output_file,
        system_prompt=config.first_round_system_prompt,
        model_name=config.first_round_model_name,
        max_workers=config.first_round_max_workers,
    )
