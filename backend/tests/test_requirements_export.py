"""
requirements.txt (scripts d'ingestion de la racine) est une sortie de
backend/uv.lock : ces tests passent par le script d'export, comme `make`.
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_requirements.py"


def locked_version(name: str) -> str:
    lock = tomllib.loads((REPO_ROOT / "backend" / "uv.lock").read_text())
    return next(p["version"] for p in lock["package"] if p["name"] == name)


def run_export(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(EXPORT_SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=env,
    )


def test_committed_requirements_match_the_lock():
    result = run_export("--check")

    assert result.returncode == 0, result.stderr


def test_check_rejects_a_hand_edited_file(tmp_path):
    stale = tmp_path / "requirements.txt"
    stale.write_text("supabase==2.10.0\n")

    result = run_export("--check", "--output", str(stale))

    assert result.returncode == 1
    assert "make requirements" in result.stderr


def test_missing_uv_is_reported_apart_from_a_stale_file(tmp_path):
    env = {**os.environ, "UV": str(tmp_path / "absent" / "uv")}

    result = run_export("--check", env=env)

    assert result.returncode == 2
    assert "uv introuvable" in result.stderr
    assert "Traceback" not in result.stderr


def test_generated_file_pins_the_locked_versions_and_passes_check(tmp_path):
    output = tmp_path / "requirements.txt"

    generated = run_export("--output", str(output))
    checked = run_export("--check", "--output", str(output))

    assert generated.returncode == 0, generated.stderr
    assert checked.returncode == 0, checked.stderr
    content = output.read_text(encoding="utf-8")
    lines = content.splitlines()
    header = lines[: next(i for i, line in enumerate(lines) if not line.startswith("#"))]
    assert any("make requirements" in line for line in header)
    for name in ("pypdf", "google-genai", "supabase"):
        assert f"\n{name}=={locked_version(name)}" in content
    assert not any(line.startswith("-e") for line in content.splitlines())
