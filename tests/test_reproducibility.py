from __future__ import annotations

from pathlib import Path

from finance_pipeline.cli import artifact_hashes, run_demo


def test_two_fresh_builds_are_byte_identical(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    assert run_demo(20260719, "clean", first) == 0
    assert run_demo(20260719, "clean", second) == 0
    assert artifact_hashes(first / "artifacts") == artifact_hashes(second / "artifacts")

