# -*- coding: utf-8 -*-
"""
质检启动脚本。

作用：
- 读取待质检数据
- 调用质检执行模块进行自动打标
- 输出合格 / 丢弃结果

适用场景：
- 单独复跑质检
- 检查质检规则或默认输入是否正常
"""

import argparse
import sys
from pathlib import Path

# 让脚本可以直接通过 `python 脚本/质检数据.py` 启动
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.应用层.质检服务 import (
    run_qc_file,
    run_qc_filter_stage,
    run_qc_inplace_stage,
)


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数。"""

    parser = argparse.ArgumentParser(description="质检数据入口")
    parser.add_argument("--input", default=None, help="输入 jsonl 文件")
    parser.add_argument("--checked-file", default=None, help="历史质检结果文件")
    parser.add_argument("--limit", type=int, default=None, help="只处理前 N 条输入数据")
    parser.add_argument(
        "--stage",
        default="query_quality",
        help="质检阶段名，如 query_quality / overall_quality / continuation_quality / query_vqa_precheck",
    )
    parser.add_argument(
        "--inplace",
        action="store_true",
        help="是否直接原地写回输入文件的 qc_results",
    )
    parser.add_argument(
        "--filter-min-score",
        type=int,
        default=None,
        help="若传入则按指定 stage 的最小分数原地过滤",
    )
    parser.add_argument(
        "--require-pass",
        action="store_true",
        help="过滤时要求 stage.pass 为 true",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="原地质检时强制重跑已存在的 stage 结果",
    )
    return parser


if __name__ == "__main__":
    config = PipelineConfig()
    parser = build_parser()
    args = parser.parse_args()
    input_file = args.input or config.qc_default_input_file
    checked_file = args.checked_file

    if args.filter_min_score is not None or args.require_pass:
        run_qc_filter_stage(
            input_file=input_file,
            stage_name=args.stage,
            min_score=args.filter_min_score,
            require_pass=args.require_pass,
        )
    elif args.inplace:
        run_qc_inplace_stage(
            input_file=input_file,
            stage_name=args.stage,
            checked_file=checked_file,
            force=args.force,
        )
    else:
        run_qc_file(
            input_file=input_file,
            checked_file=checked_file or config.qc_default_checked_file,
            max_sample_count=args.limit or config.qc_max_sample_count,
        )
