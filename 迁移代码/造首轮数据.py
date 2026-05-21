# -*- coding: utf-8 -*-
"""首轮生成命令行入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.首轮生成 import main


if __name__ == "__main__":
    main()
