# -*- coding: utf-8 -*-
"""产线编排测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from 后端.产线.流水线 import run_pipeline


def test_run_pipeline_uses_unified_generation_stage_before_qc(monkeypatch):
    calls = []

    monkeypatch.setattr(
        "后端.产线.流水线.run_generation_stage",
        lambda items, max_steps=3: calls.append("generation") or items,
    )
    monkeypatch.setattr(
        "后端.产线.流水线.run_qc_stage",
        lambda items: calls.append("qc") or items,
    )

    run_pipeline([{"id": 1}])

    assert calls == ["generation", "qc"]
