#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
工具总结轮启动脚本。

作用：
- 读取首轮中间产物
- 构造工具轮上下文
- 交给工具轮执行模块完成文搜、图搜和状态推进

适用场景：
- 单独检查工具轮的效果
- 从首轮结果继续跑到工具总结轮
"""

import sys
from pathlib import Path

# 让脚本可以直接通过 `python 脚本/造工具总结轮数据.py` 启动
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.应用层.工具轮服务 import run_react_file_service


if __name__ == "__main__":
    config = PipelineConfig()
    run_react_file_service(
        input_file=config.react_input_file,
        output_file=config.react_output_file,
        batch_size=config.react_batch_size,
        max_turns=config.react_max_turns,
    )
