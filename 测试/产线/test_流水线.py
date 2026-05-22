# -*- coding: utf-8 -*-
"""产线编排测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.流水线 import run_pipeline


def test_run_pipeline_advances_stages_in_order(monkeypatch):
    calls = []

    monkeypatch.setattr(
        "后端.产线.流水线.run_first_round_stage",
        lambda items: calls.append("first") or items,
    )
    monkeypatch.setattr(
        "后端.产线.流水线.run_react_stage",
        lambda items: calls.append("react") or items,
    )
    monkeypatch.setattr(
        "后端.产线.流水线.run_qc_stage",
        lambda items: calls.append("qc") or items,
    )

    run_pipeline([{"id": 1}])

    assert calls == ["first", "react", "qc"]
