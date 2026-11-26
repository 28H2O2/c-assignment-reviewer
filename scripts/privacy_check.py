#!/usr/bin/env python3
"""Refuse to publish likely student data or machine-specific secrets."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PARTS = {"review-output", "late-submissions", "runtime", ".venv", "__pycache__"}
PRIVATE_NAMES = {"submission_records.json", "comment_templates.json", "audit_results.json", "grades.csv", "grades.md", "class_report.html"}
ALLOWED_BINARIES = {Path("docs/workbench-demo.png")}
PATTERNS = {
    "student-like numeric identifier": re.compile(r"(?<!\d)\d{10,}(?!\d)"),
    "student-like mixed identifier": re.compile(r"\b\d{3,}[A-Za-z]{1,3}\d{4,}\b"),
    "email address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "home directory path": re.compile(r"(?:/" + "Users/|/" + r"home/)[^\s\"']+"),
    "possible access token": re.compile(r"\b(?:ghp_|gho_|github_pat_|sk-[A-Za-z0-9]{16})[A-Za-z0-9_]+"),
}


def candidate_files() -> list[Path]:
    result = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, check=False)
    if result.returncode == 0:
        return [ROOT / value.decode("utf-8", "surrogateescape") for value in result.stdout.split(b"\0") if value]
    return [path for path in ROOT.rglob("*") if path.is_file() and ".git" not in path.parts and not (set(path.parts) & PRIVATE_PARTS)]


def check() -> list[str]:
    failures = []
    def inspect(relative: Path, raw: bytes, origin: str) -> None:
        if relative.name in PRIVATE_NAMES or set(relative.parts) & PRIVATE_PARTS:
            failures.append(f"private file path: {origin}{relative}")
            return
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            if relative in ALLOWED_BINARIES:
                return
            failures.append(f"binary file requires manual review: {origin}{relative}")
            return
        for name, pattern in PATTERNS.items():
            if pattern.search(content) or pattern.search(str(relative)):
                failures.append(f"{name}: {origin}{relative}")

    for path in candidate_files():
        if path.is_file():
            inspect(path.relative_to(ROOT), path.read_bytes(), "")
    revisions = subprocess.run(["git", "rev-list", "--all"], cwd=ROOT, capture_output=True, text=True, check=False)
    if revisions.returncode == 0:
        for revision in revisions.stdout.splitlines():
            listing = subprocess.run(["git", "ls-tree", "-r", "--name-only", "-z", revision], cwd=ROOT, capture_output=True, check=True)
            for encoded in listing.stdout.split(b"\0"):
                if not encoded:
                    continue
                name = encoded.decode("utf-8", "surrogateescape")
                blob = subprocess.run(["git", "show", f"{revision}:{name}"], cwd=ROOT, capture_output=True, check=True)
                inspect(Path(name), blob.stdout, revision[:8] + ":")
    return failures


if __name__ == "__main__":
    failures = check()
    for issue in failures:
        print(issue, file=sys.stderr)
    if failures:
        raise SystemExit(f"Privacy check failed with {len(failures)} finding(s).")
    print("Privacy check passed for candidate repository files.")
