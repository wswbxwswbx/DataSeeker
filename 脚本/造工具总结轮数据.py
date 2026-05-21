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
from 后端.产线.执行类.工具轮生成 import (
    build_task_contexts,
    load_processed_records,
    run_react_records,
)


if __name__ == "__main__":
    # 1. 加载统一配置
    config = PipelineConfig()
    # 2. 读取已经处理过的历史结果，避免重复造数
    exist_records = load_processed_records(config.react_output_file)
    # 3. 基于当前配置构造待执行任务
    tasks = build_task_contexts(
        config.react_batch_size,
        exist_records,
        input_file=config.react_input_file,
    )
    # 4. 提取真正要送入 react 阶段的记录
    records = [item["data"] for item in tasks]
    # 5. 推进工具轮状态
    run_react_records(records, max_turns=config.react_max_turns)
