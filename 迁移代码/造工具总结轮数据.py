#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""工具轮旧入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置 import PipelineConfig
from 后端.产线.流水线 import run_pipeline
from 后端.产线.首轮生成 import load_raw_data
from 后端.产线.工具轮生成 import build_task_contexts, load_processed_records


if __name__ == "__main__":
    config = PipelineConfig()
    exist_records = load_processed_records(config.react_output_file)
    tasks = build_task_contexts(
        config.react_batch_size,
        exist_records,
        input_file=config.react_input_file,
    )
    records = [item["data"] for item in tasks]
    run_pipeline(records)
