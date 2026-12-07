#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""English overlay for the exam section (/en/exam/**, DECISIONS D-25).

The zh-Hant exam data in data/exam/*.json stays the single source of truth for
answers, refs, keys and structure. data/exam/en/<name>.json holds ONLY the
English text of the zh strings, flattened by path, plus `_src`, a hash of the zh
strings it was translated from:

    {"101-01": {"_src": "3f2a9c01b7d4", "stem": "...", "options.B": "...",
                "items.0.label": "...", "items.0.text": "..."}}

A record whose zh text changed since translation (hash mismatch) or that has no
translation yet renders in Chinese on the English page, marked as pending
(user decision 2026-12-07); `python _exam_en.py report` lists those records.

Subcommands (all stdlib):
    extract <unit> [--ids a,b] [--out FILE]  write {key: {"_src": hash, path: zh}} still needing English
    merge <unit> FILE...                      merge translated {key: {"_src": hash, path: en}} into the overlay;
                                              `_src` must come back unchanged from extract and still match
                                              the zh text (an edit since extraction is refused, not stamped)
    report                                    count translated / stale / missing per unit
    check                                     validate overlays (no CJK, paths, numbers, Latin terms)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "exam"
EN = DATA / "en"

CJK = re.compile(r"[㐀-鿿豈-﫿]")
# Keys whose values are never shown as prose or are enum codes the generator maps itself.
SKIP_KEYS = {"zh", "refs", "from", "src", "url", "pmid", "kind", "key", "id", "answer", "answerRaw",
             "level", "check", "ok", "fitz", "mckee", "year", "number"}


def _load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def units() -> dict[str, dict[str, dict]]:
    """Every translatable unit: {unit: {record key: zh record}}."""
    mock = _load("mock")
    cards = _load("slide_cards")
    pats = _load("slide_patterns")
    return {
        "questions": {q["id"]: q for q in _load("questions")},
        "explanations": _load("explanations"),
        "mock": {q["id"]: q for q in mock["questions"]},
        "slide_cards": {c["name"]: c for c in cards["cards"]},
        "slide_patterns": {**{"pattern:" + p["id"]: p for p in pats["patterns"]},
                           **{"table:" + t["id"]: t for t in pats["tables"]}},
        "timemachine": _load("timemachine"),
    }


def leaves(record, prefix: str = "") -> dict[str, str]:
    """Flatten the zh strings that contain CJK (the ones needing English)."""
    out: dict[str, str] = {}
    if isinstance(record, dict):
        for k, v in record.items():
            if k in SKIP_KEYS:
                continue
            out.update(leaves(v, f"{prefix}{k}."))
    elif isinstance(record, list):
        for i, v in enumerate(record):
            out.update(leaves(v, f"{prefix}{i}."))
    elif isinstance(record, str) and CJK.search(record):
        out[prefix[:-1]] = record
    return out


def src_hash(zh_leaves: dict[str, str]) -> str:
    blob = json.dumps(sorted(zh_leaves.items()), ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def load_overlay(unit: str) -> dict[str, dict]:
    path = EN / f"{unit}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _set(record, path: str, value: str):
    parts = path.split(".")
    node = record
    for p in parts[:-1]:
        node = node[int(p)] if isinstance(node, list) else node[p]
    last = parts[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


def apply(record, entry: dict | None):
    """Return (record, status). status: 'en' (translated), 'stale', 'missing' or 'none'
    (nothing to translate). Only a fully current entry is applied; otherwise the zh
    record comes back unchanged (a deep copy either way, the input is never mutated)."""
    rec = json.loads(json.dumps(record, ensure_ascii=False))
    zh = leaves(record)
    if not zh:
        return rec, "none"
    if not entry:
        return rec, "missing"
    if entry.get("_src") != src_hash(zh) or any(p not in entry for p in zh):
        return rec, "stale"
    for p in zh:
        _set(rec, p, entry[p])
    return rec, "en"


class Overlay:
    """Lazy per-unit overlay with status bookkeeping for the generator."""

    def __init__(self):
        self._cache: dict[str, dict] = {}
        self.status: dict[str, dict[str, str]] = {}

    def get(self, unit: str, key: str, record):
        if unit not in self._cache:
            self._cache[unit] = load_overlay(unit)
        rec, st = apply(record, self._cache[unit].get(key))
        self.status.setdefault(unit, {})[key] = st
        return rec, st


# ── validation ──────────────────────────────────────────────────────────────
NUM = re.compile(r"\d+(?:\.\d+)?")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
LATIN = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")
TAG = re.compile(r"</?[A-Za-z][^<>]*>|\[/?i\]")
# Chinese numerals the translation may legitimately turn into digits or words are fine;
# digits in the zh text must survive. ROC years stay ROC years.


def entry_problems(key: str, zh: dict[str, str], en: dict) -> list[str]:
    out = []
    if en.get("_src") != src_hash(zh):
        return []  # stale entries are reported, not validated
    for p, z in zh.items():
        e = en.get(p)
        if not isinstance(e, str) or not e.strip():
            out.append(f"{key} {p}: missing English")
            continue
        if CJK.search(e):
            out.append(f"{key} {p}: CJK left in English: {e[:60]}")
        zt, et = TAG.sub(" ", z), TAG.sub(" ", e)
        # "2001 年 4 月" becomes "April 2001": a month name keeps its number.
        months = {str(MONTHS.index(m) + 1) for m in re.findall("|".join(MONTHS), et)}
        miss = sorted(set(NUM.findall(zt)) - set(NUM.findall(et)) - months)
        if miss:
            out.append(f"{key} {p}: numbers lost {miss}")
        elow = et.lower()
        lost = sorted({w for w in LATIN.findall(zt) if w.lower() not in elow})
        if lost:
            out.append(f"{key} {p}: Latin terms lost {lost[:6]}")
        if sorted(TAG.findall(z)) != sorted(TAG.findall(e)):
            out.append(f"{key} {p}: markup differs")
    extra = sorted(set(en) - set(zh) - {"_src"})
    if extra:
        out.append(f"{key}: unknown paths {extra[:4]}")
    return out


def cmd_extract(args) -> int:
    recs = units()[args.unit]
    ov = load_overlay(args.unit)
    ids = args.ids.split(",") if args.ids else list(recs)
    out = {}
    for k in ids:
        zh = leaves(recs[k])
        if not zh:
            continue
        if not args.all and apply(recs[k], ov.get(k))[1] == "en":
            continue
        out[k] = {"_src": src_hash(zh), **zh}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{len(out)} records -> {args.out}")
    else:
        print(text)
    return 0


def merge_into(recs: dict, ov: dict, got: dict, name: str = "") -> tuple[int, list[str]]:
    """Merge translated records into overlay `ov` in place: (merged count, problems).

    Each record carries the `_src` extract gave it. A record whose zh text changed
    since extraction is refused: stamping the new hash would publish a translation of
    the old text as current."""
    n = 0
    bad = []
    for k, paths in got.items():
        if k not in recs:
            bad.append(f"{name}: unknown record {k}")
            continue
        zh = leaves(recs[k])
        src = src_hash(zh)
        if paths.get("_src") != src:
            bad.append(f"{name}: {k} " + ("has no _src (use extract output)" if "_src" not in paths
                                          else "zh text changed since extraction: re-extract and re-translate"))
            continue
        missing = [p for p in zh if p not in paths]
        if missing:
            bad.append(f"{name}: {k} missing {missing[:4]}")
            continue
        ov[k] = {"_src": src, **{p: paths[p] for p in zh}}
        n += 1
    return n, bad


def cmd_merge(args) -> int:
    recs = units()[args.unit]
    ov = load_overlay(args.unit)
    n = 0
    bad = []
    for f in args.files:
        got = json.loads(Path(f).read_text(encoding="utf-8"))
        m, b = merge_into(recs, ov, got, f)
        n += m
        bad += b
    order = list(recs)
    ov = {k: ov[k] for k in order if k in ov}
    EN.mkdir(parents=True, exist_ok=True)
    (EN / f"{args.unit}.json").write_text(json.dumps(ov, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"merged {n} records into data/exam/en/{args.unit}.json")
    for b in bad:
        print("  !", b)
    return 1 if bad else 0


def status_counts() -> dict[str, dict[str, int]]:
    out = {}
    for unit, recs in units().items():
        ov = load_overlay(unit)
        c = {"en": 0, "stale": 0, "missing": 0}
        for k, r in recs.items():
            st = apply(r, ov.get(k))[1]
            if st != "none":
                c[st] += 1
        out[unit] = c
    return out


def cmd_report(args) -> int:
    for unit, c in status_counts().items():
        print(f"{unit:15s} translated {c['en']:4d}  stale {c['stale']:4d}  missing {c['missing']:4d}")
    if args.list:
        for unit, recs in units().items():
            ov = load_overlay(unit)
            for k, r in recs.items():
                st = apply(r, ov.get(k))[1]
                if st in ("stale", "missing"):
                    print(f"  {unit} {k}: {st}")
    return 0


def problems() -> list[str]:
    out = []
    all_units = units()
    for unit in all_units:
        ov = load_overlay(unit)
        for k, en in ov.items():
            if k not in all_units[unit]:
                out.append(f"{unit} {k}: record no longer exists")
                continue
            out.extend(f"{unit} {p}" for p in entry_problems(k, leaves(all_units[unit][k]), en))
    return out


def cmd_check(args) -> int:
    probs = problems()
    for p in probs:
        print(p)
    print(f"{len(probs)} problem(s)")
    return 1 if probs else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("unit")
    e.add_argument("--ids")
    e.add_argument("--out")
    e.add_argument("--all", action="store_true", help="include records already translated")
    m = sub.add_parser("merge")
    m.add_argument("unit")
    m.add_argument("files", nargs="+")
    r = sub.add_parser("report")
    r.add_argument("--list", action="store_true")
    sub.add_parser("check")
    args = ap.parse_args(argv)
    return {"extract": cmd_extract, "merge": cmd_merge, "report": cmd_report, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
