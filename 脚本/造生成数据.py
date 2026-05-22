# -*- coding: utf-8 -*-
"""
统一生成数据启动脚本。

作用：
- 从原始输入直接跑通首轮和工具轮
- 输出统一生成产物，供后续质检继续使用
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.应用层.生成服务 import run_generation_file


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数。"""

    parser = argparse.ArgumentParser(description="统一生成数据入口")
    parser.add_argument("--limit", type=int, default=None, help="只处理前 N 条输入数据")
    return parser


if __name__ == "__main__":
    config = PipelineConfig()
    parser = build_parser()
    args = parser.parse_args()
    run_generation_file(
        input_file=config.first_round_raw_data_file,
        output_file=config.react_output_file,
        converted_output_file=config.qc_default_input_file,
        max_steps=config.react_max_turns,
        limit=args.limit,
    )
