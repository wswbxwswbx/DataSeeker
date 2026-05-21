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

import sys
from pathlib import Path

# 让脚本可以直接通过 `python 脚本/质检数据.py` 启动
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.质检生成 import process_jsonl_file


if __name__ == "__main__":
    # 1. 读取统一配置
    config = PipelineConfig()
    # 2. 使用默认输入文件和已质检文件执行自动质检
    process_jsonl_file(config.qc_default_input_file, config.qc_default_checked_file)
