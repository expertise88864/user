#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Every corner, type size and light-mode colour must be one DESIGN.md lists (DECISIONS D-61).

Reads the sources only: the zh-Hant pages and the shared style files. The
mirrors are generated from them. Not covered, on purpose: drawings (<svg>),
dark-mode colours (_test_dark_palette.py), /cmuh, the editor, print sizes in
pt and sizes given relative to their parent.
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_PAGES = {"admin.html", "reset-sw.html", "cmuh.html"}
STYLE_SOURCES = (
    "blog/blog-shared.js", "blog/blog-article-reading.js", "blog/blog-search.js",
    "blog/blog-calculators.js", "blog/blog-hub.js", "blog/blog-article-footer.js",
    "blog/blog-lang.js", "blog/pagefind-search.js", "_gen_exam.py",
    "_inject_nav_critical.py", "assets/tw-mini.css", "assets/dn-below-fold.css",
)
KEYS = ("corners", "type", "text", "fill", "line")
DARK = re.compile(r"data-theme=\\?[\"']?dark|prefers-color-scheme")
NOT_DARK = re.compile(r":not\(\[data-theme=\\?[\"']?dark\\?[\"']?\]\)")
# Severity, pregnancy and warning labels keep the colours the physician approved.
MEANING = re.compile(
    r"\.[a-z-]*(?:sev|mild|moderate|severe|risk|warn|danger|preg|urgent|level|lvl|stage|grade)")
DECLARATION = re.compile(r"(?<![\w-])([a-z-]+)\s*:\s*([^;{}\"'`]+)")
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
SVG = r"<svg.*?</svg>"


def load_spec(text: str) -> dict[str, set[str]]:
    """The allowed values, from the block between the first two --- lines."""
    block = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not block:
        raise ValueError("DESIGN.md has no value list at the top")
    spec: dict[str, set[str]] = {}
    for line in block.group(1).splitlines():
        if line.startswith("#") or ":" not in line:
            continue
        key, values = line.split(":", 1)
        spec.setdefault(key.strip().replace("-only-existing", ""), set()).update(
            values.lower().split())
    missing = [key for key in KEYS if not spec.get(key)]
    if missing:
        raise ValueError("DESIGN.md lists no values for: " + ", ".join(missing))
    return spec


def _declarations(body: str, spec: dict[str, set[str]], colours: bool) -> list[str]:
    bad = []
    for name, value in DECLARATION.findall(body):
        value = value.replace("!important", "").strip()
        if name.endswith("radius"):
            if "var(" in value or "$" in value or "+" in value:
                continue
            bad += [f"{name}: {v}" for v in value.replace("/", " ").split()
                    if v not in spec["corners"] and v != "inherit"]
        elif name in ("font-size", "font"):
            size = re.search(r"(?:^|\s)([\d.]+)px", value)
            if size and "(" not in value[:size.start()] and size.group(1) not in spec["type"]:
                bad.append(f"{name}: {size.group(1)}px")
        elif colours:
            role = ("text" if name == "color" else
                    "fill" if name in ("background", "background-color", "background-image") else
                    "line" if name.startswith(("border", "outline")) else None)
            if role:
                bad += [f"{name}: {h}" for h in HEX.findall(value) if h.lower() not in spec[role]]
    return bad


def check_css(css: str, spec: dict[str, set[str]]) -> list[str]:
    bad = []
    for rule in re.findall(r"[^{}]*\{[^{}]*\}", css):
        selector, body = rule[:-1].split("{", 1)
        dark = DARK.search(NOT_DARK.sub("", selector))
        bad += _declarations(body, spec, colours=not dark and not MEANING.search(selector))
    return bad


def _assigned_text(text: str, start: int) -> str:
    """Every string literal from start to the end of that statement, one after the other."""
    parts, i, listed = [], start, False
    while i < len(text) and text[i] != ";":
        if text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif text[i] in "'\"`":
            end = i + 1
            while end < len(text) and text[end] != text[i]:
                end += 2 if text[end] == "\\" else 1
            parts.append(text[i + 1:end])
            i = end + 1
        else:
            listed = listed or text[i] == "["
            if text[i] == ":":  # the other half of a ? b : c does not continue the first
                parts.append(";")
            i += 1
    return (";" if listed else "").join(parts)


def script_styles(text: str) -> list[str]:
    """Styles a script sets: cssText, style attributes in markup, and element.style.name."""
    found = [_assigned_text(text, m.end()) for m in re.finditer(r"cssText\s*\+?=(?!=)", text)]
    joined = re.sub(r"'\s*\+\s*'", "", text)
    found += re.findall(r"style=\\?\"([^\"\\{}]*)", joined)
    for name, value in re.findall(r"\.style\.(?!cssText)(\w+)\s*=\s*['\"]([^'\"]*)['\"]", text):
        found.append(re.sub(r"[A-Z]", lambda m: "-" + m.group(0).lower(), name) + ":" + value)
    return [style.replace('"', "").replace("'", "") for style in found]


def check_source(name: str, text: str, spec: dict[str, set[str]]) -> list[str]:
    if name.endswith(".html"):
        bad = []
        for css in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S):
            bad += check_css(re.sub(SVG, "", css, flags=re.S), spec)
        rest = re.sub(r"<style[^>]*>.*?</style>|" + SVG, "", text, flags=re.S)
        for style in re.findall(r"\sstyle=\"([^\"]*)\"", rest):
            bad += _declarations(style, spec, colours=True)
        return bad
    # A drawing inside a script closes on its own line; matching further would hide real rules.
    text = re.sub(SVG, "", text)
    bad = check_css(text, spec)
    for style in script_styles(text):
        bad += _declarations(style, spec, colours=True)
    return bad


def sources() -> list[str]:
    pages = [p.name for p in sorted(ROOT.glob("*.html")) if p.name not in SKIP_PAGES]
    pages += [f"blog/{p.name}" for p in sorted((ROOT / "blog").glob("*.html"))]
    return pages + list(STYLE_SOURCES)


def main() -> int:
    spec = load_spec((ROOT / "DESIGN.md").read_text(encoding="utf-8"))
    names = sources()
    failures = []
    for name in names:
        found = check_source(name, (ROOT / name).read_text(encoding="utf-8"), spec)
        failures += [f"{name}: {item}" for item in dict.fromkeys(found)]
    if failures:
        print(f"FAIL design spec: {len(failures)} values that DESIGN.md does not list")
        for item in failures[:60]:
            print("  " + item)
        return 1
    print(f"OK design spec: {len(names)} sources use only the values in DESIGN.md")
    return 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.exit(main())
