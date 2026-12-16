#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Translation overlays for the exam section: English (/en/exam/**, DECISIONS D-25),
Korean (/ko/exam/**, D-28) and Japanese (/ja/exam/**, D-30), one directory per language:
data/exam/<lang>/ (`--lang`, default en). The format below is the same for each.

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
Units: questions, explanations, mock, slide_cards, slide_patterns, timemachine, concepts
(考點: name / how.<i>.t / traps.<i>.desc, plus _rule) and
notes/fitz-<n> (one per chapter; records are note sections, paths are text-run indices).
    check                                     validate overlays (no CJK, paths, numbers, Latin terms)
Every subcommand takes --lang (en, ko, ja); the checks are per language.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "exam"
EN = DATA / "en"
LANGS = ("en", "ko", "ja")


def lang_dir(lang: str = "en") -> Path:
    """data/exam/<lang>/: the overlays of one target language."""
    if lang not in LANGS:
        raise ValueError(f"unknown exam overlay language {lang!r}")
    return DATA / lang

CJK = re.compile(r"[㐀-鿿豈-﫿]")
# Keys whose values are never shown as prose or are enum codes the generator maps itself.
SKIP_KEYS = {"zh", "refs", "from", "src", "url", "pmid", "kind", "key", "id", "answer", "answerRaw",
             "level", "check", "ok", "fitz", "mckee", "year", "number"}


def _load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


# ── chapter notes ───────────────────────────────────────────────────────────
# data/exam/notes/fitz-<n>.frag is trusted HTML: <section class="ex-note" id=...>
# blocks of headings, lists, tables and asides. Each section is one record of unit
# "notes/fitz-<n>" (overlay data/exam/en/notes/fitz-<n>.json). The record is the
# list of the section's text runs: what lies between two block-level tags, inline
# markup (strong, span, mark, em, br) included. Translators only ever see runs, so
# the block structure (tables, lists, section ids) always comes from the zh file.
NOTES = DATA / "notes"
NOTE_SECTION = re.compile(r'(<section class="ex-note" id="([a-z0-9-]+)">)(.*?)(</section>)', re.S)
NOTE_BLOCK = re.compile(r"(</?(?:section|h[1-6]|p|ul|ol|li|table|thead|tbody|tfoot|tr|th|td|aside|div|"
                        r"blockquote|dl|dt|dd|figure|figcaption|caption|details|summary)\b[^<>]*>)")


def note_runs(inner: str) -> tuple[list[str], list[str]]:
    """(runs, block tags) of a section body; join_runs() puts them back together."""
    parts = NOTE_BLOCK.split(inner)
    return parts[0::2], parts[1::2]


def join_runs(runs: list[str], blocks: list[str]) -> str:
    out = [runs[0]]
    for b, r in zip(blocks, runs[1:]):
        out += [b, r]
    return "".join(out)


def note_chapters() -> dict[int, str]:
    return {int(p.stem.split("-")[1]): p.read_text(encoding="utf-8") for p in sorted(NOTES.glob("fitz-*.frag"))}


def note_sections(frag: str) -> dict[str, list[str]]:
    """{section id: runs} of one chapter's notes."""
    return {m.group(2): note_runs(m.group(3))[0] for m in NOTE_SECTION.finditer(frag)}


def render_notes(frag: str, translate) -> str:
    """The notes with each section body rebuilt from translate(section id, runs) -> runs."""
    def repl(m: re.Match) -> str:
        runs, blocks = note_runs(m.group(3))
        return m.group(1) + join_runs(translate(m.group(2), runs), blocks) + m.group(4)
    return NOTE_SECTION.sub(repl, frag)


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
        "concepts": concept_records(),
        **{f"notes/fitz-{n}": note_sections(frag) for n, frag in note_chapters().items()},
    }


def concept_record(c: dict) -> dict:
    """The prose of one 考點 (data/exam/concepts/concepts.json): its name sentence,
    each 考法 line and each trap. Ids, chapters, years and answer keys are structure."""
    return {"name": c["zh"], "how": [{"t": h["t"]} for h in c["how"]],
            "traps": [{"desc": t["desc"]} for t in c["traps"]]}


def concept_records() -> dict[str, dict]:
    path = DATA / "concepts" / "concepts.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"_rule": {"rule": data["_meta"]["rule"]}, **{c["id"]: concept_record(c) for c in data["concepts"]}}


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


def load_overlay(unit: str, lang: str = "en") -> dict[str, dict]:
    path = lang_dir(lang) / f"{unit}.json"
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

    def __init__(self, lang: str = "en"):
        self.lang = lang
        self._cache: dict[str, dict] = {}
        self.status: dict[str, dict[str, str]] = {}

    def get(self, unit: str, key: str, record):
        if unit not in self._cache:
            self._cache[unit] = load_overlay(unit, self.lang)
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


CN_SCALE = {"萬": 10 ** 4, "億": 10 ** 8}


MAGNITUDES = ((1, ""), (10 ** 3, "thousand"), (10 ** 6, "million"), (10 ** 9, "billion"))


SCALED = re.compile(r"(?<![\d.])(?<!\d,)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*([萬億])")


def scaled_counts(en: str, value: float) -> int:
    """How many times the English states `value`: as "700 million", "0.7 billion"
    or "700,000,000" (a number at the end of a sentence counts). `en` has no commas."""
    count = 0
    for div, word in MAGNITUDES:
        v = round(value / div, 6)
        text = re.escape(str(int(v)) if v == int(v) else f"{v:g}")
        after = (rf"[\s-]*{word}\b" if word
                 else r"(?![\s-]*(?:thousand|million|billion)\b)")
        count += len(re.findall(rf"(?<![\d.]){text}(?!\.?\d){after}", en, re.I))
    return count


def scaled_lost(zh: str, en: str) -> tuple[list[str], str]:
    """(zh numbers written with 萬/億 whose quantity the English does not state as
    often as the zh does, zh text with those quantities removed). Each quantity is
    checked on its own: "7 萬至 7 億" needs both 70 thousand and 700 million;
    a grouped coefficient counts whole ("1,200 萬" is 12 million)."""
    found = [(m.group(1), float(m.group(1).replace(",", "")) * CN_SCALE[m.group(2)])
             for m in SCALED.finditer(zh)]
    values = Counter(v for _, v in found)
    nums = {v: num for num, v in found}
    lost = [nums[v] for v, need in values.items() if scaled_counts(en, v) < need]
    return lost, SCALED.sub(" ", zh)


HANGUL = re.compile(r"[\uac00-\ud7af]")


def ko_problems(key: str, p: str, z: str, k: str) -> list[str]:
    """Korean text checks of one value (D-28): no Han characters left (Korean is written
    in Hangul; Han here means untranslated Chinese, which holds for Korean only), Hangul
    present, every number kept (萬/億 become 만/억 with the same digits, so the digits
    survive as written) and every Latin term kept."""
    out = []
    if CJK.search(k):
        out.append(f"{key} {p}: Han characters left in Korean: {CJK.findall(k)[:6]}")
    zt, kt = TAG.sub(" ", z), TAG.sub(" ", k)
    if not HANGUL.search(kt):
        out.append(f"{key} {p}: no Hangul in Korean: {kt[:60]}")
    ko_nums = set(NUM.findall(kt)) | set(NUM.findall(kt.replace(",", "")))
    miss = sorted(n for n in set(NUM.findall(zt)) if n not in ko_nums)
    if miss:
        out.append(f"{key} {p}: numbers lost {miss}")
    klow = kt.lower()
    lost = sorted({w for w in LATIN.findall(zt) if w.lower() not in klow})
    if lost:
        out.append(f"{key} {p}: Latin terms lost {lost[:6]}")
    return out


KANA = re.compile(r"[\u3041-\u309f\u30a0-\u30ff]")
# Characters correct Japanese never contains: Chinese function words, Traditional forms
# whose modern Japanese form differs (學 -> 学, 癢 -> 痒, 皰 -> 疱 …; not 鬆 搔 剝 頰, which
# Japanese medical writing uses: 骨粗鬆症, 搔破) and Simplified forms
# Japanese does not share. Japanese is written with kanji, so "Han left" cannot mean
# "untranslated" (D-28); these characters and missing kana can.
JA_FORBIDDEN = set(
    "這們嗎呢吧您妳她牠哪麼沒讓很喔"
    "與會說從對將點體學醫藥發關經實變屬價續隨齡歲劑檢驗斷顯傳應處當區廣觀邊總圖譯歷稱舊彈"
    "齒寫讀聽擴擊據證黃狀腦氣灣戰數樣號歐亞惡壓圍參雜雙鐵縣蟲癢濕囊臟脫髮壞歸盡輕嚴獨舉樂"
    "驅覺營勞燒鹽隱靜爭淨稅惱擔膽兒帶滯遞臉皰臺"
    "攝錄黏絲綠棕顏腳鬍軀眾鄰彎擠抓啟侷觸"
    "这们个吗对说从发关经实变价续龄岁剂检验显传应处广观边总图译历弹"
)
ZH_PUNCT = re.compile(r"[，；]")
# A Chinese sentence, not a bare term (尋常性天疱瘡 may stay all kanji in Japanese), has
# these; 的/在 alone also occur inside terms (生物學的製劑, 潛在性), hence the count.
ZH_FUNCTION = re.compile(r"[的是在與和或於也但而若則會將這該並及]")
# Inclusive / exclusive cutoffs (以下 includes N, 未滿 excludes it); Japanese uses the same
# words, so a different or missing one there changes who a rule applies to. The number of a
# page reference is not a cutoff ("p.417 以下把…" means "the following").
CUT_NUM = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
CUT_UNIT = (r"(?<![\d.])" + CUT_NUM + r"\s*(?:歲|個月|週|天|年|小時|分鐘|公斤|次|[A-Za-zµμ%°]{1,8}[23]?(?:/[A-Za-z]{1,6}[23]?){0,3})?\s*")
ZH_CUT_AFTER = ((r"(?<!不)以下|以內|或更[少低小短輕]", "le"), (r"(?<!不)以上|或更[多高久長大]", "ge"))
# 多於 is left out: in these texts "多於 2 年內緩解" is 多 + 於 (mostly within 2 years).
ZH_CUT_BEFORE = ((r"未滿|不到|不滿|[小少低]於(?!或?等於)", "lt"), (r"超過|[大高]於(?!或?等於)", "gt"),
                 (r"[小少低]於或?等於|最多|至多", "le"), (r"[大多高]於或?等於|至少|最少|起碼", "ge"))
# 不超過, 不宜超過, 最好不要低於: the negated word states the opposite side of the same
# boundary. Japanese says that (以下, を超えない) or negates the clause (を超えて使用しない,
# sense "gt!"); a plain を超える is the reverse of the rule. A negative further off may belong
# to another word (未治療可持續超過 3 年, 不建議連續使用超過 10 天), so both readings pass there.
ZH_NEGATED = re.compile(r"(?:不|未|沒有|沒|勿|別|無法)(?:[應宜可能得要會該再]|需要|建議|允許|曾|得以|可以)*$")
ZH_NEGATIVE_NEAR = re.compile(r"(?:不|未|沒有|勿|避免)[^\d，。；、]{0,6}$")
CUT_OPPOSITE = {"gt": "le", "le": "gt", "lt": "ge", "ge": "lt"}
# What may stand between a Japanese number and its word: the end of a range or ratio
# (3–4, 4:1, 3–4:1, 1/3), a unit (J/cm2) and a parenthesis (20°C（68°F）).
JA_CUT_TAIL = (r"(?:\s*%?\s*[-–—~～〜/:：]\s*\d[\d.,]*){0,2}\s*[A-Za-zµμ°%]{0,12}[23]?(?:/[A-Za-zµμ%]{1,8}[23]?){0,3}"
               r"\s*(?:（[^（）]{0,40}）)?[^\d、。]{0,14}?")
JA_CUT_AFTER = {
    "le": r"以下|以内|まで|を(?:超え|越え|超さ|上回ら)な",
    "lt": r"未満|に満たな|弱(?=[でのが、）]|$)|より[^\d、。]{0,6}(?:小さ|少な|低|短|若|軽)|を(?:はるかに|大きく)?下回(?!らな)",
    "ge": r"以上|を下回らな",
    "gt": r"超(?!え|さ)|を(?:はるかに|大きく)?(?:超え|越え|超す|上回)(?!な|らな)"
          r"|より[^\d、。]{0,6}(?:大き|多|高|長|重|厚)",
}
JA_CUT_BEFORE = {"le": r"≤|≦|最大|最長|最高|多くても|せいぜい", "lt": r"<|&lt;|＜",
                 "ge": r"≥|≧|少なくとも|最低|最少", "gt": r">|&gt;|＞"}
# 超えてはならない, 超えるべきでない: the comparison itself is negated. A negative later in the
# sentence (2週を超える患者には使わない, 4週を超えて治癒しない) may belong to another verb, so there both senses stand.
JA_NEGATED = re.compile(r"[るっ]?(?:ては(?:なら[なず]|いけな|だめ)|べきで(?:は)?な|こと(?:は|が|の)?な"
                        r"|に(?:は)?し(?:ない|ては)|ず)")
JA_NEGATION = re.compile(r"ない|なく|なけれ|ず|べから|避け|禁|不可|控え")
JA_CUT_WORD = {"le": "以下", "lt": "未満", "ge": "以上", "gt": "超（を超える）"}


def zh_cutoffs(t: str) -> list[tuple[str, set[str]]]:
    """(number, accepted Japanese senses) of every cutoff a Chinese text states."""
    out = []
    for pat, q in ZH_CUT_AFTER:
        out += [(m.group(1), {q}) for m in re.finditer(CUT_UNIT + "(?:" + pat + ")", t)]
    for pat, q in ZH_CUT_BEFORE:
        # "94% 高於 2 mg/kg/day 的 75%" compares with the 75%, not with the dose.
        for m in re.finditer("(?:" + pat + r")\s*約?\s*" + CUT_NUM + r"(?![\d.,]|\s*[A-Za-z/]+\s*的\s*\d)", t):
            before, senses = t[max(0, m.start() - 10):m.start()], {q}
            if not re.match(r"至|最|起", m.group(0)):
                if ZH_NEGATED.search(before):
                    senses = {CUT_OPPOSITE[q], q + "!"}
                elif ZH_NEGATIVE_NEAR.search(before):
                    senses = {q, CUT_OPPOSITE[q], q + "!"}
            out.append((m.group(1), senses))
    return [(n.replace(",", ""), qs) for n, qs in out]


# The reverse: a cutoff only the Japanese states. Chinese has more ways to say one than
# zh_cutoffs reads (2 週內, 滿 18 歲, 40 歲後, >5), so any of those near the number counts.
JA_CUT_STRICT = re.compile(CUT_NUM + r"\s*(?:歳|か月|カ月|ヶ月|週間?|日間?|年間?|時間|分|回|個|例|人|[A-Za-zµμ%°]{1,6}(?:/[A-Za-z]{1,4})*)?"
                           r"\s*(以下|未満|以上|超(?!え|さ|音|微|短|長|軟|高|広|急|低))")
ZH_CUT_HINT = re.compile(r"以[上下內]|或更|[內多餘逾滿後前起達至到破]|不足|不[及超]|超[過出]|[大小少高低快慢長短早晚厚薄]於|至少|最[多少大高低長短]"
                         r"|[<>≤≥≦≧＜＞+＋]|&[lg]t;|more|less|least|most|over|under|above|below|up to|within|exceed")


def ja_added_cutoffs(zt: str, jt: str) -> list[str]:
    zn, out = re.sub(r"(?<=\d),(?=\d{3})", "", zt), []
    if re.search(r"[一二兩三四五六七八九十半][^\d，。；、]{0,3}以[上下內]", zn):
        return []  # 一週以上 -> 1週間以上: the number is not a digit in the Chinese
    for num, word in JA_CUT_STRICT.findall(jt):
        near = [zn[max(0, m.start() - 12):m.end() + 12]
                for m in re.finditer(r"(?<![\d.])" + re.escape(num.replace(",", "")) + r"(?![\d.])", zn)]
        if near and not any(ZH_CUT_HINT.search(c) for c in near):
            out.append(num + word)
    return out


def ja_cutoffs(t: str, num: str) -> set[str]:
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    n = r"(?<![\d.])" + re.escape(num) + r"(?![\d.])"
    out = {q for q, pat in JA_CUT_BEFORE.items() if re.search("(?:" + pat + r")[^\d、。]{0,4}" + n, t)}
    for q, pat in JA_CUT_AFTER.items():
        for m in re.finditer(n + JA_CUT_TAIL + "(?:" + pat + ")", t):
            if JA_NEGATED.match(t, m.end()):
                out.add(q + "!")
                continue
            out.add(q)
            if JA_NEGATION.search(t[m.end():m.end() + 40].split("。")[0]):
                out.add(q + "!")
    return out


# Quantities with 萬/億 (Japanese 万/億) compare by value, so 100,000 = 10万 is fine and
# 1,200萬 -> 1,200億 is not.
JA_SCALE = {"萬": 10 ** 4, "万": 10 ** 4, "億": 10 ** 8, "千萬": 10 ** 7, "千万": 10 ** 7,
            "百萬": 10 ** 6, "百万": 10 ** 6, "十萬": 10 ** 5, "十万": 10 ** 5}
QUANTITY = re.compile(r"(?<![\d.])(?<!\d,)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
                      r"\s*([千百十][萬万]|[萬万億])?")

# 每百萬人, 十萬分之一, 每萬人: a magnitude with no digits (數百萬 = 数百万 counts the same way).
BARE_SCALE = re.compile(r"(?<![一二三四五六七八九兩])([千百十][萬万])|(?<=每)\s*([萬億])")


def quantities(t: str) -> tuple[list[float], list[float]]:
    """(values written with 萬/億, all values) of a text, occurrences kept."""
    scaled, every, spans = [], [], []
    for m in QUANTITY.finditer(t):
        v = round(float(m.group(1).replace(",", "")) * JA_SCALE.get(m.group(2) or "", 1), 6)
        every.append(v)
        if m.group(2):
            scaled.append(v)
            spans.append(m.span(2))
    for m in BARE_SCALE.finditer(t):  # 每百萬人 -> 100万人あたり: the population is part of the rate
        if not any(a < m.end() and m.start() < b for a, b in spans):  # 5 百萬 is already counted
            scaled.append(JA_SCALE[m.group(1) or m.group(2)])
            every.append(scaled[-1])
    return scaled, every


# A number and the unit written right after it. Latin units stay as they are; a Chinese
# unit may become the Latin or the Japanese word.
UNIT_LATIN = (r"(?:mmHg|mmol|[µμ]mol|nmol|mm|cm|nm|[µμ]m|km|m|mg|kg|[µμ]g|mcg|ng|pg|g|m[Ll]|d[Ll]|[µμ][Ll]|[Ll]|"
              r"mJ|kJ|J|mW|W|kHz|MHz|Hz|kDa|Da|kb|bp|mIU|IU|U|Gy|°C|℃|%)[23²³]?(?![A-Za-z])")
UNIT_PER = {"天": "day", "日": "day", "d": "day", "週": "week", "wk": "week", "月": "month", "年": "year",
            "yr": "year", "次": "dose", "回": "dose", "小時": "h", "時間": "h", "hr": "h", "hour": "h",
            "分鐘": "min", "分": "min", "公斤": "kg"}
UNIT_DENOM = r"(?:[A-Za-zµμ]{1,6}[23²³]?(?![A-Za-z])|小時|時間|分鐘|公斤|[天日週月年次回分])"
UNIT_PAIR = re.compile(r"(?<![\d.A-Za-z])(\d+(?:,\d{3})*(?:\.\d+)?)\s*(" + UNIT_LATIN + r")((?:\s*/\s*" + UNIT_DENOM + ")*)")


def unit_pairs(t: str) -> Counter:
    """(number, whole unit with its denominators) occurrences: 5 mg/kg/天 is ("5", "mg/kg/day")."""
    out: Counter = Counter()
    for num, unit, per in UNIT_PAIR.findall(t):
        parts = [unit] + [UNIT_PER.get(d.strip(), d.strip()) for d in per.split("/")[1:]]
        whole = "/".join(parts).translate(str.maketrans("μ²³", "µ23")).replace("℃", "°C").replace("mcg", "µg")
        out[num.replace(",", ""), re.sub(r"(?<=[mdµ])l\b", "L", whole)] += 1
    return out


def ja_problems(key: str, p: str, z: str, j: str) -> list[str]:
    """Japanese text checks of one value (D-30): no Chinese-only characters or Chinese
    punctuation, kana in the translation of a Chinese sentence, the same inclusive or
    exclusive cutoffs, every number and Latin term kept."""
    out = []
    zt, jt = TAG.sub(" ", z), TAG.sub(" ", j)
    bad = sorted({c for c in jt.replace("面皰", "") if c in JA_FORBIDDEN})  # 面皰 (comedo) is Japanese
    if bad:
        out.append(f"{key} {p}: Chinese-only characters in Japanese: {bad[:8]}")
    if ZH_PUNCT.search(jt):
        out.append(f"{key} {p}: Chinese punctuation ， or ； in Japanese")
    fn = len(ZH_FUNCTION.findall(zt))
    if (fn >= 2 or fn and len(CJK.findall(zt)) >= 12) and not KANA.search(jt):
        out.append(f"{key} {p}: no kana in Japanese: {jt[:60]}")
    both = {m.replace(",", "") for m in re.findall(r"超過\s*" + CUT_UNIT + "以上", zt)}
    for num, qs in zh_cutoffs(zt):
        if num in both:  # 超過 4mm 以上 names both: either word is faithful
            qs = {"gt", "ge"}
        got = ja_cutoffs(jt, num)
        if not qs & got:
            words = "/".join(JA_CUT_WORD[q] for q in sorted(qs) if q in JA_CUT_WORD)
            out.append(f"{key} {p}: cutoff {num} is {words} in the Chinese, not {sorted(got) or 'stated'}")
    added = ja_added_cutoffs(zt, jt)
    if added:
        out.append(f"{key} {p}: cutoff only in the Japanese {added[:4]}")
    (zh_big, zh_all), (ja_big, ja_all) = quantities(zt), quantities(jt)
    changed = list((Counter(zh_big) - Counter(ja_all)).elements()) + list((Counter(ja_big) - Counter(zh_all)).elements())
    if changed:
        out.append(f"{key} {p}: 萬/億 quantity changed {[f'{v:,.0f}' for v in changed[:4]]}")
    ja_units = unit_pairs(jt)
    units = unit_pairs(zt) - ja_units
    for num, unit in list(units):  # 每日 5 mg/kg may be written 5 mg/kg/日
        if any(re.search(pat, zt) and ja_units[num, unit + per] for pat, per in
               ((r"每[日天]|[一1]\s*[日天]", "/day"), (r"每[週周]", "/week"), (r"每次|單次", "/dose"))):
            del units[num, unit]
    if units:
        out.append(f"{key} {p}: number with unit lost {[' '.join(u) for u in sorted(units)][:6]}")
    ja_nums = set(NUM.findall(jt)) | set(NUM.findall(jt.replace(",", "")))
    miss = sorted(n for n in set(NUM.findall(zt)) if n not in ja_nums)
    if miss:
        out.append(f"{key} {p}: numbers lost {miss}")
    jlow = jt.lower()
    lost = sorted({w for w in LATIN.findall(zt) if w.lower() not in jlow})
    if lost:
        out.append(f"{key} {p}: Latin terms lost {lost[:6]}")
    return out


def entry_problems(key: str, zh: dict[str, str], en: dict, *, html_text: bool = False,
                   lang: str = "en") -> list[str]:
    """Problems of one translated record; html_text: its values are HTML (notes), not plain text."""
    if lang in ("ko", "ja"):
        return cjk_entry_problems(key, zh, en, html_text=html_text, lang=lang)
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
        en_nums = set(NUM.findall(et)) | set(NUM.findall(et.replace(",", "")))
        lost_scaled, rest = scaled_lost(zt, et.replace(",", ""))
        miss = sorted(set(lost_scaled) | (set(NUM.findall(rest)) - en_nums - months))
        if miss:
            out.append(f"{key} {p}: numbers lost {miss}")
        elow = et.lower()
        lost = sorted({w for w in LATIN.findall(zt) if w.lower() not in elow})
        if lost:
            out.append(f"{key} {p}: Latin terms lost {lost[:6]}")
        if sorted(TAG.findall(z)) != sorted(TAG.findall(e)):
            out.append(f"{key} {p}: markup differs")
        if html_text and re.search(r"[<>]|&(?![a-zA-Z]+;|#\d+;)", TAG.sub("", e)):
            out.append(f"{key} {p}: bare < > or & (write &lt; &gt; &amp;)")
    extra = sorted(set(en) - set(zh) - {"_src"})
    if extra:
        out.append(f"{key}: unknown paths {extra[:4]}")
    return out


def cjk_entry_problems(key: str, zh: dict[str, str], ko: dict, *, html_text: bool = False,
                       lang: str = "ko") -> list[str]:
    """Korean or Japanese record checks; the text rules differ (ko_problems / ja_problems)."""
    out = []
    if ko.get("_src") != src_hash(zh):
        return []  # stale entries are reported, not validated
    text_problems = ko_problems if lang == "ko" else ja_problems
    for p, z in zh.items():
        k = ko.get(p)
        if not isinstance(k, str) or not k.strip():
            out.append(f"{key} {p}: missing {'Korean' if lang == 'ko' else 'Japanese'}")
            continue
        out += text_problems(key, p, z, k)
        if sorted(TAG.findall(z)) != sorted(TAG.findall(k)):
            out.append(f"{key} {p}: markup differs")
        if html_text and re.search(r"[<>]|&(?![a-zA-Z]+;|#\d+;)", TAG.sub("", k)):
            out.append(f"{key} {p}: bare < > or & (write &lt; &gt; &amp;)")
    extra = sorted(set(ko) - set(zh) - {"_src"})
    if extra:
        out.append(f"{key}: unknown paths {extra[:4]}")
    return out


def cmd_extract(args) -> int:
    recs = units()[args.unit]
    ov = load_overlay(args.unit, args.lang)
    ids = args.ids.split(",") if args.ids else list(recs)
    out = {}
    for k in ids:
        zh = leaves(recs[k])
        if not zh:
            continue
        if not args.all and apply(recs[k], ov.get(k))[1] == "en":  # "en" = translated, any language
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
    ov = load_overlay(args.unit, args.lang)
    n = 0
    bad = []
    for f in args.files:
        got = json.loads(Path(f).read_text(encoding="utf-8"))
        m, b = merge_into(recs, ov, got, f)
        n += m
        bad += b
    order = list(recs)
    ov = {k: ov[k] for k in order if k in ov}
    out = lang_dir(args.lang) / f"{args.unit}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ov, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"merged {n} records into data/exam/{args.lang}/{args.unit}.json")
    for b in bad:
        print("  !", b)
    return 1 if bad else 0


def status_counts(lang: str = "en") -> dict[str, dict[str, int]]:
    out = {}
    for unit, recs in units().items():
        ov = load_overlay(unit, lang)
        c = {"en": 0, "stale": 0, "missing": 0}
        for k, r in recs.items():
            st = apply(r, ov.get(k))[1]
            if st != "none":
                c[st] += 1
        out[unit] = c
    return out


def cmd_report(args) -> int:
    notes = {"en": 0, "stale": 0, "missing": 0}
    started = []  # chapters with at least one translated section
    for unit, c in status_counts(args.lang).items():
        if unit.startswith("notes/"):
            for k in notes:
                notes[k] += c[k]
            if c["en"]:
                started.append(f"{unit[6:]}" + (f" ({c['stale']} stale, {c['missing']} missing)"
                                                if c["stale"] or c["missing"] else ""))
            continue
        print(f"{unit:15s} translated {c['en']:4d}  stale {c['stale']:4d}  missing {c['missing']:4d}")
    print(f"{'notes':15s} translated {notes['en']:4d}  stale {notes['stale']:4d}  missing {notes['missing']:4d}"
          f"  (sections; {len(started)} chapters started)")
    if started:
        print("  chapters: " + ", ".join(started))
    if args.list:
        for unit, recs in units().items():
            ov = load_overlay(unit, args.lang)
            for k, r in recs.items():
                st = apply(r, ov.get(k))[1]
                if st in ("stale", "missing"):
                    print(f"  {unit} {k}: {st}")
    return 0


def problems(lang: str = "en") -> list[str]:
    out = []
    all_units = units()
    for unit in all_units:
        ov = load_overlay(unit, lang)
        for k, en in ov.items():
            if k not in all_units[unit]:
                out.append(f"{unit} {k}: record no longer exists")
                continue
            out.extend(f"{unit} {p}" for p in entry_problems(k, leaves(all_units[unit][k]), en,
                                                              html_text=unit.startswith("notes/"), lang=lang))
    return out


def cmd_check(args) -> int:
    probs = problems(args.lang)
    for p in probs:
        print(p)
    print(f"{len(probs)} problem(s)")
    return 1 if probs else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", choices=LANGS, default="en", help="target language of the overlays")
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
