# -*- coding: utf-8 -*-
"""产线统一路径。"""

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class PipelinePaths:
    """产线统一路径配置。"""

    root: Path = PROJECT_ROOT
    data_root: Path = PROJECT_ROOT / "数据"
    backend_root: Path = PROJECT_ROOT / "后端"
    pipeline_root: Path = PROJECT_ROOT / "后端" / "产线"
    raw_input: Path = PROJECT_ROOT / "数据" / "01-输入样例"
    first_round: Path = PROJECT_ROOT / "数据" / "03-中间产物"
    react_round: Path = PROJECT_ROOT / "数据" / "03-中间产物"
    checked_output: Path = PROJECT_ROOT / "数据" / "04-质检样例"


PIPELINE_PATHS = PipelinePaths()


def resolve_project_path(path: str | Path | None) -> Path | None:
    """把项目内相对路径统一解析到仓库根目录。"""

    if path is None:
        return None
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return PIPELINE_PATHS.root / candidate
