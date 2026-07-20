from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from finance_pipeline.cli import run_demo


class DashboardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.svg_count = 0
        self.summary_script = False
        self.synthetic_badge = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        attributes = dict(attrs)
        if tag == "svg":
            self.svg_count += 1
        if tag == "script" and attributes.get("id") == "summary-data":
            self.summary_script = True

    def handle_data(self, data: str) -> None:
        if "SYNTHETIC DATA" in data:
            self.synthetic_badge = True


def test_dashboard_is_offline_static_and_matches_summary(tmp_path: Path) -> None:
    output = tmp_path / "demo"
    assert run_demo(20260719, "clean", output) == 0
    artifact_dir = output / "artifacts"
    dashboard = (artifact_dir / "dashboard.html").read_text(encoding="utf-8")
    summary = json.loads((artifact_dir / "summary.json").read_text(encoding="utf-8"))
    parser = DashboardParser()
    parser.feed(dashboard)
    assert parser.svg_count == 4
    assert parser.summary_script
    assert parser.synthetic_badge
    assert "http://" not in dashboard
    assert "https://" not in dashboard
    assert "<script src=" not in dashboard
    assert summary["latest_kpis"]["revenue"] in dashboard
    assert summary["latest_kpis"]["operating_profit_variance"] in dashboard
    legend_positions = re.findall(r'<text class="legend" x="(\d+)"', dashboard)
    assert legend_positions == ["100", "330", "100", "330"]
    assert (artifact_dir / "dashboard.html").stat().st_size < 500_000


def test_release_directory_has_exact_contract(tmp_path: Path) -> None:
    output = tmp_path / "demo"
    assert run_demo(20260719, "clean", output) == 0
    assert {path.name for path in (output / "artifacts").iterdir()} == {
        "dashboard.html",
        "quality_report.json",
        "summary.json",
    }
