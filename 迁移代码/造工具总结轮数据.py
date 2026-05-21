#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""工具轮旧入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.工具轮生成 import run_tasks_loop


if __name__ == "__main__":
    run_tasks_loop()
