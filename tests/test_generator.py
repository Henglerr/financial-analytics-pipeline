from __future__ import annotations

import hashlib
import json
from pathlib import Path

from finance_pipeline.generate import HORIZON_END, HORIZON_START, generate_dataset


def _hashes(path: Path) -> dict:
    return {
        item.name: hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.iterdir())
        if item.is_file()
    }


def test_same_seed_produces_identical_raw_files(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first_manifest = generate_dataset(first, 20260719, "clean")
    second_manifest = generate_dataset(second, 20260719, "clean")
    assert first_manifest == second_manifest
    assert _hashes(first) == _hashes(second)


def test_different_seed_changes_financial_inputs_but_not_horizon(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    generate_dataset(first, 20260719, "clean")
    generate_dataset(second, 20260720, "clean")
    assert (first / "gl_line.csv").read_bytes() != (second / "gl_line.csv").read_bytes()
    metadata = json.loads((second / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["horizon_start"] == HORIZON_START.isoformat()
    assert metadata["horizon_end"] == HORIZON_END.isoformat()
    assert metadata["synthetic_data"] is True


def test_generator_values_use_only_explicit_synthetic_identifiers(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    generate_dataset(raw, 20260719, "clean")
    combined = "\n".join(path.read_text(encoding="utf-8") for path in raw.glob("*.csv"))
    assert "Synthetic Entity" in combined
    assert "SYN_US" in combined
    assert "SYN_EU" in combined
    assert "@" not in combined

