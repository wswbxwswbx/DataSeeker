# -*- coding: utf-8 -*-
"""质检旧入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.配置 import PipelineConfig
from 后端.产线.质检生成 import process_jsonl_file


if __name__ == "__main__":
    config = PipelineConfig()
    process_jsonl_file(config.qc_default_input_file, config.qc_default_checked_file)
