"""Command-line orchestration for deterministic synthetic pipeline runs."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional, Sequence

from .dashboard import build_summary, render_dashboard, write_summary
from .generate import SCENARIOS, generate_dataset
from .load import build_core_and_marts, build_staging, open_warehouse
from .quality import (
    failed_checks,
    finish_report,
    new_report,
    validate_journals,
    validate_marts,
    validate_raw_files,
    validate_references_and_fx,
    write_report,
)

RELEASE_FILES = ("dashboard.html", "quality_report.json", "summary.json")


def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ensure_not_broad(path: Path) -> None:
    resolved = path.resolve()
    forbidden = {Path("/").resolve(), Path.home().resolve(), repository_root().resolve()}
    if resolved in forbidden or len(resolved.parts) < 4:
        raise ValueError(f"refusing broad path: {resolved}")


def _atomic_replace_directory(source: Path, destination: Path) -> None:
    _ensure_not_broad(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    backup = destination.with_name(destination.name + ".previous")
    if backup.exists():
        shutil.rmtree(backup)
    if destination.exists():
        destination.rename(backup)
    try:
        source.rename(destination)
    except Exception:
        if backup.exists() and not destination.exists():
            backup.rename(destination)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def _new_temporary_run(destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f".{destination.name}.tmp-", dir=str(destination.parent)))


def _finalize_failed_run(
    temporary_run: Path,
    destination: Path,
    report: Dict[str, object],
    connection: Optional[object] = None,
) -> int:
    finish_report(report)
    write_report(report, temporary_run / "quality_report.json")
    if connection is not None:
        connection.close()
    _atomic_replace_directory(temporary_run, destination)
    print(f"FAILED: {', '.join(failed_checks(report))}")
    print(f"quality report: {destination / 'quality_report.json'}")
    return 2


def run_demo(seed: int, scenario: str, destination: Path) -> int:
    destination = destination.resolve()
    _ensure_not_broad(destination)
    temporary_run = _new_temporary_run(destination)
    raw_dir = temporary_run / "raw"
    database_path = temporary_run / "warehouse.duckdb"
    release_dir = temporary_run / "artifacts"
    contract_path = repository_root() / "contracts" / "tables.json"
    sql_dir = repository_root() / "sql"
    report = new_report(seed, scenario)
    connection = None
    try:
        manifest = generate_dataset(raw_dir, seed, scenario)
        if not validate_raw_files(raw_dir, contract_path, report):
            return _finalize_failed_run(temporary_run, destination, report)
        connection = open_warehouse(database_path)
        build_staging(connection, raw_dir, contract_path, sql_dir)
        if not validate_references_and_fx(connection, report):
            return _finalize_failed_run(temporary_run, destination, report, connection)
        if not validate_journals(connection, report):
            return _finalize_failed_run(temporary_run, destination, report, connection)
        build_core_and_marts(connection, sql_dir)
        if not validate_marts(connection, report):
            return _finalize_failed_run(temporary_run, destination, report, connection)
        finish_report(report)
        release_dir.mkdir()
        write_report(report, release_dir / "quality_report.json")
        summary = build_summary(connection, manifest, report)
        write_summary(summary, release_dir / "summary.json")
        render_dashboard(connection, summary, report, release_dir / "dashboard.html")
        connection.close()
        connection = None
        _assert_exact_release_set(release_dir)
        _atomic_replace_directory(temporary_run, destination)
    except Exception:
        if connection is not None:
            connection.close()
        if temporary_run.exists():
            shutil.rmtree(temporary_run)
        raise
    print("PASS: clean synthetic pipeline")
    for filename in RELEASE_FILES:
        print(f"artifact: {destination / 'artifacts' / filename}")
    return 0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _assert_exact_release_set(path: Path) -> None:
    actual = sorted(item.name for item in path.iterdir() if item.is_file())
    expected = sorted(RELEASE_FILES)
    if actual != expected:
        raise ValueError(f"release file set mismatch: expected {expected}, found {actual}")
    unexpected_directories = sorted(item.name for item in path.iterdir() if item.is_dir())
    if unexpected_directories:
        raise ValueError(f"release contains directories: {unexpected_directories}")


def artifact_hashes(path: Path) -> Dict[str, str]:
    _assert_exact_release_set(path)
    return {filename: _sha256(path / filename) for filename in RELEASE_FILES}


def verify_artifacts(run_path: Path, release_path: Path) -> int:
    generated = run_path.resolve() / "artifacts"
    release = release_path.resolve()
    generated_hashes = artifact_hashes(generated)
    release_hashes = artifact_hashes(release)
    if generated_hashes != release_hashes:
        print(json.dumps({"generated": generated_hashes, "release": release_hashes}, indent=2))
        return 1
    print(json.dumps(generated_hashes, indent=2, sort_keys=True))
    print("PASS: generated artifacts match release artifacts byte-for-byte")
    return 0


def promote_artifacts(run_path: Path, release_path: Path) -> int:
    generated = run_path.resolve() / "artifacts"
    _assert_exact_release_set(generated)
    temporary_release = _new_temporary_run(release_path.resolve())
    for filename in RELEASE_FILES:
        shutil.copyfile(generated / filename, temporary_release / filename)
    _assert_exact_release_set(temporary_release)
    _atomic_replace_directory(temporary_release, release_path.resolve())
    print(f"PASS: promoted exact artifact set to {release_path.resolve()}")
    return 0


def clean_build(path: Path) -> int:
    resolved = path.resolve()
    expected = (repository_root() / "build").resolve()
    if resolved != expected:
        raise ValueError(f"clean only accepts the repository build directory: {expected}")
    if resolved.exists():
        shutil.rmtree(resolved)
    print(f"PASS: removed {resolved}")
    return 0


def parser() -> argparse.ArgumentParser:
    command_parser = argparse.ArgumentParser(prog="finance-pipeline")
    subparsers = command_parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser("demo", help="build a deterministic synthetic run")
    demo_parser.add_argument("--seed", type=int, required=True)
    demo_parser.add_argument("--scenario", choices=SCENARIOS, required=True)
    demo_parser.add_argument("--out", type=Path, required=True)

    verify_parser = subparsers.add_parser("verify", help="compare run artifacts with release")
    verify_parser.add_argument("--run", type=Path, required=True)
    verify_parser.add_argument("--release", type=Path, required=True)

    promote_parser = subparsers.add_parser("promote", help="atomically replace release artifacts")
    promote_parser.add_argument("--run", type=Path, required=True)
    promote_parser.add_argument("--release", type=Path, required=True)

    clean_parser = subparsers.add_parser("clean", help="remove the repository build directory")
    clean_parser.add_argument("--path", type=Path, required=True)
    return command_parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "demo":
        return run_demo(args.seed, args.scenario, args.out)
    if args.command == "verify":
        return verify_artifacts(args.run, args.release)
    if args.command == "promote":
        return promote_artifacts(args.run, args.release)
    if args.command == "clean":
        return clean_build(args.path)
    raise AssertionError(f"unhandled command: {args.command}")


if __name__ == "__main__":
    sys.exit(main())

