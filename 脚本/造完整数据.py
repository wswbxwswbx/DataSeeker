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

from 后端.产线.流水线 import run_pipeline_files


if __name__ == "__main__":
    run_pipeline_files()
