#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Give each page the serif heading font (Noto Serif, 700), cut to its own headings.

The approved 2026-12-22 design sets titles in Noto Serif. The full CJK family is dozens of
unicode-range files, which _normalize_css_links.py removed on purpose, and most phones have
no Chinese serif installed. Google Fonts' ``text=`` parameter returns one small file with
exactly the requested characters, so each page asks for the characters of its own h1-h3,
related-article titles and [data-dn-serif-text] elements. font-loader.js applies it after the first paint; CJK glyphs
are full width in both fonts, so the swap does not move the text.

Runs last in the regenerate phase, on every page including the translated mirrors.
Idempotent. --check reports pages whose link does not match their headings.
"""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import os
import re
import sys
from urllib.parse import quote

from _site_html import site_html_files

ROOT = os.path.dirname(os.path.abspath(__file__))
FAMILY = {"zh-Hant": "TC", "zh-Hans": "SC", "ko": "KR", "ja": "JP"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP = {"script", "style", "template", "noscript", "svg"}
MAX_CHARS = 700
BRAND = "ChenDermatologist"  # the site name in the header
LINK_RE = re.compile(
    r'<link\b[^>]*\bdata-dn-serif=""[^>]*>')
ANCHOR_RE = re.compile(r'<script\b[^>]*src="/assets/inline/font-loader\.js(?:\?v=\d+)?"[^>]*></script>')


class Headings(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool, bool]] = []
        self.lang = ""
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "html":
            self.lang = data.get("lang") or ""
        added = data.get("data-dn-serif-text") or ""  # headings a script adds later, in two languages
        if self.lang.startswith("zh-Hant"):
            self.text.append(added)
        elif self.lang.startswith("en"):
            self.text.append("".join(char for char in added if ord(char) < 128))
        if tag in VOID:
            return
        serif, skip = (self.stack[-1][1], self.stack[-1][2]) if self.stack else (False, False)
        # The titles under "You might also like" are serif in these two languages only.
        related = self.lang[:2] in ("en", "zh") and self.lang != "zh-Hans" and re.search(r"\bdn-rel(?:-title|ated-card)\b", data.get("class") or "")
        self.stack.append((tag, serif or tag in ("h1", "h2", "h3") or "data-dn-serif-text" in data or bool(related), skip or tag in SKIP))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.stack and self.stack[-1][1] and not self.stack[-1][2]:
            self.text.append(data)


def font_url(source: str) -> str:
    """The page's stylesheet URL."""
    page = Headings()
    page.feed(source)
    lang = page.lang.split("-")[0]
    family = "SC" if page.lang == "zh-Hans" else FAMILY.get(lang, "TC")
    chars: dict[str, None] = {}
    for char in BRAND + "".join(page.text):
        if char.isprintable() and not char.isspace() and ord(char) < 0x1F000:
            chars.setdefault(char)
    # First come, first served: the title is never the part that is cut.
    text = "".join(sorted(list(chars)[:MAX_CHARS]))
    # CJK stays readable in the source and the browser encodes it. Accented Latin beside
    # punctuation would look like mojibake to _check_text_integrity.py.
    text = "".join(char if ord(char) >= 0x2E80 else quote(char, safe="") for char in text)
    return f"https://fonts.googleapis.com/css2?family=Noto+Serif+{family}:wght@700&amp;display=swap&amp;text={text}"


def inject(source: str) -> str:
    bare = LINK_RE.sub("", source)
    anchor = ANCHOR_RE.search(bare)
    if not anchor:  # A page without web fonts (offline, admin) stays on system fonts.
        return bare
    url = font_url(bare)
    link = f'<link rel="stylesheet" href="{url}" media="print" data-dn-fonts="" data-dn-serif="">'
    return bare[:anchor.end()] + link + bare[anchor.end():]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    changed = []
    for path in site_html_files(ROOT):
        with open(path, encoding="utf-8", newline="") as handle:
            source = handle.read()
        result = inject(source)
        if result != source:
            changed.append(os.path.relpath(path, ROOT))
            if not args.check:
                with open(path, "w", encoding="utf-8", newline="") as handle:
                    handle.write(result)
    if args.check and changed:
        print(f"[FAIL] heading font link is stale on {len(changed)} pages: {', '.join(changed[:5])}")
        return 1
    print(f"[OK] heading font: {len(changed)} pages {'stale' if args.check else 'updated'}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
