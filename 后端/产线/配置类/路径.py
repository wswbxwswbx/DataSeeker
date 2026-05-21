# -*- coding: utf-8 -*-
"""产线统一路径。"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelinePaths:
    """产线统一路径配置。"""

    root: Path = Path.cwd()
    data_root: Path = Path("数据")
    backend_root: Path = Path("后端")
    pipeline_root: Path = Path("后端") / "产线"
    raw_input: Path = Path("数据") / "01-输入样例"
    first_round: Path = Path("数据") / "03-中间产物"
    react_round: Path = Path("数据") / "03-中间产物"
    checked_output: Path = Path("数据") / "04-质检样例"
