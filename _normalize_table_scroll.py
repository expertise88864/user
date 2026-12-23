#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Put every article comparison table in its own sideways-scrolling frame.

A table wider than the phone used to widen the whole page: Safari then shrinks the page or lets
it slide sideways (2026-12-23: 46 article pages at 393px). Runs on blog/*.html before the EN and
other language mirrors are made from it. Idempotent; --check reports tables without a frame
in every language.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OPEN = '<div class="dn-table-scroll" tabindex="0" role="group" aria-label="比較表格，可左右捲動">'
TREES = ("blog", "en/blog", "zh-hans/blog", "ko/blog", "ja/blog")
TABLE_RE = re.compile(r'(<div class="dn-table-scroll"[^>]*>\s*)?<table class="dn"[^>]*>.*?</table>', re.S)


def frame(html: str) -> str:
    return TABLE_RE.sub(lambda m: m.group(0) if m.group(1) else f"{OPEN}{m.group(0)}</div>", html)


def main() -> int:
    check = "--check" in sys.argv[1:]
    changed = []
    for tree in TREES if check else TREES[:1]:
        for path in sorted((ROOT / tree).glob("*.html")):
            source = path.read_bytes().decode("utf-8")
            result = frame(source)
            if result != source:
                changed.append(f"{tree}/{path.name}")
                if not check:
                    path.write_bytes(result.encode("utf-8"))
    if check and changed:
        print(f"[FAIL] tables without a scrolling frame on {len(changed)} pages: {', '.join(changed[:5])}")
        return 1
    print(f"[OK] table frames: {len(changed)} pages {'missing' if check else 'updated'}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
