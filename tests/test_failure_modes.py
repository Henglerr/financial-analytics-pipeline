from __future__ import annotations

import json
from pathlib import Path

import pytest

from finance_pipeline.cli import run_demo


@pytest.mark.parametrize(
    ("scenario", "root_control"),
    [
        ("duplicate_line_key", "RAW_GL_LINE_KEY_UNIQUE"),
        ("missing_fx", "FX_COVERAGE"),
        ("journal_imbalance", "JOURNAL_BALANCED"),
    ],
)
def test_isolated_failure_scenario_reports_one_root_control(
    tmp_path: Path,
    scenario: str,
    root_control: str,
) -> None:
    output = tmp_path / scenario
    assert run_demo(20260719, scenario, output) == 2
    report = json.loads((output / "quality_report.json").read_text(encoding="utf-8"))
    failures = [check["check_id"] for check in report["checks"] if check["status"] == "fail"]
    assert failures == [root_control]
    assert not (output / "artifacts").exists()


def test_failed_rerun_cannot_leave_stale_clean_artifacts(tmp_path: Path) -> None:
    output = tmp_path / "replace"
    assert run_demo(20260719, "clean", output) == 0
    assert (output / "artifacts" / "dashboard.html").exists()
    assert run_demo(20260719, "missing_fx", output) == 2
    assert not (output / "artifacts").exists()
    assert (output / "quality_report.json").exists()

