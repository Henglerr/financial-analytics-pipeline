from __future__ import annotations

import re
import struct
from pathlib import Path

TEXT_SUFFIXES = {".html", ".json", ".md", ".py", ".sql", ".toml", ".txt", ".yml"}
SKIP_PARTS = {".git", ".pytest_cache", ".ruff_cache", ".venv", "build", "__pycache__"}
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret)\s*[:=]\s*['\"][^'\"]+"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)


def _public_text_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file() or any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.suffix in TEXT_SUFFIXES or path.name in {"Makefile", "LICENSE", ".gitignore"}:
            yield path


def test_tree_contains_no_secrets_pii_or_absolute_user_paths(repo_root: Path) -> None:
    failures = []
    email_pattern = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
    for path in _public_text_files(repo_root):
        text = path.read_text(encoding="utf-8")
        if "/" + "Users/" in text or "/" + "home/" in text:
            failures.append(f"absolute path: {path.relative_to(repo_root)}")
        if email_pattern.search(text):
            failures.append(f"email: {path.relative_to(repo_root)}")
        if any(pattern.search(text) for pattern in SECRET_PATTERNS):
            failures.append(f"secret pattern: {path.relative_to(repo_root)}")
    assert failures == []


def test_runtime_has_no_network_or_external_input_surface(repo_root: Path) -> None:
    runtime_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((repo_root / "src").rglob("*.py"))
    )
    assert "http://" not in runtime_text
    assert "https://" not in runtime_text
    assert "requests" not in runtime_text
    assert "urllib" not in runtime_text
    assert "--input" not in runtime_text
    assert "--url" not in runtime_text
    assert "--credential" not in runtime_text


def test_public_preview_is_metadata_free_png(repo_root: Path) -> None:
    preview = repo_root / "docs" / "preview.png"
    payload = preview.read_bytes()
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", payload[16:24])
    assert (width, height) == (1440, 1400)
    assert len(payload) < 500_000

    chunk_types = []
    offset = 8
    while offset < len(payload):
        length = int.from_bytes(payload[offset : offset + 4], "big")
        chunk_type = payload[offset + 4 : offset + 8]
        chunk_types.append(chunk_type)
        offset += 12 + length
    assert chunk_types[0] == b"IHDR"
    assert chunk_types[-1] == b"IEND"
    assert b"IDAT" in chunk_types
    assert all(not (chunk_type[0] & 32) for chunk_type in chunk_types)
    assert b"/" + b"Users/" not in payload
    assert b"http://" not in payload
    assert b"https://" not in payload
