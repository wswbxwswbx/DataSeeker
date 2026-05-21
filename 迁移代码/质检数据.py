# -*- coding: utf-8 -*-
"""质检旧入口。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from 后端.产线.质检生成 import main


if __name__ == "__main__":
    main()
