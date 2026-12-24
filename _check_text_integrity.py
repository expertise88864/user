#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Catch replacement characters, common mojibake, and duplicated title separators."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _gen_csp_hashes import LOCAL_AUDIT_DIRS


ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", ".github", "node_modules", "__pycache__", ".lighthouseci"}
EXTENSIONS = {
    ".css",
    ".html",
    ".js",
    ".json",
    ".md",
    ".py",
    # CODE_REVIEW TD-58 — .svg was missing. This repo generates SVGs carrying
    # bilingual <text> (dn-site-graph.svg, and _svg_bilingual/_translate_svg
    # rewrite more), and SVG text is exactly where character damage has bitten
    # before — _check_static_a11y already carries a BROKEN_SVG_CASE_RE for it.
    # Verified clean on the current tree before adding.
    ".svg",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

BAD_CHAR_RE = re.compile("\\ufffd")
MOJIBAKE_RE = re.compile(
    "(?:"
    "\\u00c3.|"
    "\\u00c2.|"
    "\\u00e2[\\u0080-\\uffff]{1,2}|"
    "[\\u00e4-\\u00e9][\\u0080-\\uffff]{1,3}"
    ")"
)
# Official ICD-10-CM name (NHI table): a real "é" followed by a Chinese character.
REAL_NAME = "Guillain-Barr\u00e9\u6c0f"
DOUBLE_TITLE_SEPARATOR_RE = re.compile(
    "<title>[^<]*\\u00b7\\s*\\u00b7[^<]*</title>",
    re.IGNORECASE,
)
QUESTION_MARK_TITLE_SEPARATOR_RE = re.compile(
    "<title>[^<]*\\s\\?\\s+(?:ChenDermatologist|[^<]*ChenDermatologist)[^<]*</title>",
    re.IGNORECASE,
)


def iter_files() -> list[Path]:
    paths: list[Path] = []
    for path in ROOT.rglob("*"):
        if path.relative_to(ROOT).parts[0] in LOCAL_AUDIT_DIRS:
            continue
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() in EXTENSIONS:
            paths.append(path)
    return sorted(paths)


def line_col(src: str, index: int) -> tuple[int, int]:
    line = src.count("\n", 0, index) + 1
    last_break = src.rfind("\n", 0, index)
    col = index + 1 if last_break == -1 else index - last_break
    return line, col


# CODE_REVIEW TD-58 — anti-vacuity floor: the pass line reported no count, so a
# broken EXTENSIONS set or skip list would look exactly like a clean repo.
MIN_FILES_SCANNED = 300


def main() -> int:
    errors: list[str] = []
    scanned = 0

    for path in iter_files():
        scanned += 1
        rel = path.relative_to(ROOT).as_posix()
        try:
            src = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{rel}: not valid UTF-8 ({exc})")
            continue

        for regex, label in (
            (BAD_CHAR_RE, "contains Unicode replacement character"),
            (MOJIBAKE_RE, "contains likely mojibake text"),
            (DOUBLE_TITLE_SEPARATOR_RE, "contains duplicated title separator"),
            (QUESTION_MARK_TITLE_SEPARATOR_RE, "contains likely corrupted title separator"),
        ):
            match = regex.search(src.replace(REAL_NAME, "x" * len(REAL_NAME)))
            if match:
                line, col = line_col(src, match.start())
                snippet = src[match.start() : match.end()].replace("\n", " ")[:80]
                errors.append(f"{rel}:{line}:{col}: {label}: {snippet!r}")

    if scanned < MIN_FILES_SCANNED:
        errors.append(
            f"only {scanned} file(s) scanned (expected >= {MIN_FILES_SCANNED}) — file "
            f"discovery is broken, so a pass here would mean nothing"
        )

    if errors:
        print("[FAIL] Text integrity audit found issues:")
        for error in errors:
            print(" - " + error)
        return 1

    print(f"[OK] Text integrity audit passed ({scanned} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
