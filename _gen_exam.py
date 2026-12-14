"""Generate the board-exam review section (/exam/**) from data/exam/.

Sources (hand-maintained):
  data/exam/questions.json     750 MCQs, built by _exam_import.py
  data/exam/tags.json          question id -> Fitzpatrick chapters / McKee / Kantor
  data/exam/explanations.json  per-question explanations with Fitzpatrick page refs
  data/exam/notes/fitz-<n>.frag  chapter study notes (trusted HTML fragments)
  data/exam/fitz_chapters.json chapter titles and printed page ranges
  data/exam/links.json         chapter DermNet / PathologyOutlines links
  data/exam/search_aliases.json  chapter -> standard abbreviations for the hub search
  data/exam/timemachine.json   physician-approved 「考試當年 vs 現行觀念」 notes per question
                               (text is verbatim; validated by validate_timemachine)
  data/exam/concepts/concepts.json  考點 (exam concepts), built by _import_exam_concepts.py
  data/exam/page_dates.json    page path -> {hash of the page's visible content, published,
                               modified}: the committed date ledger (see page_dates())
  data/exam/mock.json          模擬題 (newly written practice questions, NOT official exam
                               questions; validated by validate_mock). Used only by the
                               practice page's 模擬考 option, never by chapter/year pages,
                               concepts, the time machine, search or exam-data.json

Outputs (generated, never hand-edit):
  exam/index.html, exam/fitz-<n>.html, exam/year-<y>.html, exam/mckee.html,
  exam/kantor.html, exam/review.html, exam/concepts.html (考點 hub),
  exam/concepts-p<k>.html (考點 of Fitzpatrick Part k), exam/concepts-index.json,
  exam/exam-data.json, exam/search-index.json, exam/nav-search.json,
  exam/mock-data.json, data/exam/page_dates.json (new or changed pages only) and
  data/exam/og_cards.json (the share card each page uses; the PNGs under
  assets/og/exam/ are rendered from it by _gen_exam_og.py)

Pages reuse the normalized notes.html shell (head, header, footer), and the
output is already in its final normalized form. REGEN_STEPS runs it twice:
early (so the sitemap and normalizers see every page) and last (after every
step that edits notes.html); `--check` in CHECK_STEPS proves the committed
exam/** matches. It rewrites every output from scratch.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "exam"
OUT = ROOT / "exam"
DOMAIN = "https://chendermatologist.com"
TEMPLATE = ROOT / "notes.html"
SOURCE_LABEL = "臺灣皮膚科醫學會專科醫師甄審筆試"
SOURCE_URL = "https://www.derma.org.tw/specialist/download.php?id=9"
# Author choice 2026-11-18 (option A): the notes are the section's main point,
# then the past papers; the <title> adds what people search for.
HUB_TITLE = "皮膚科專科醫師考試重點整理"
HUB_SUBTITLE = "Fitzpatrick 各章筆記＋101–115 年考古題詳解"
HUB_DOC_TITLE = "皮膚科專科醫師考試重點整理與考古題｜Fitzpatrick 各章筆記・101–115 年詳解"
REFERENCE_BOOKS = [
    "McKee's Pathology of the Skin, 6th Edition (2026/7/21)",
    "Fitzpatrick's Dermatology in General Medicine, 9th Edition (2019/3/19)",
    "Dermatologic Surgery (by Jonathan Kantor) 1st Edition (2018/6/9)",
]
OTHER_BOOKS = {
    "mckee": ("McKee's Pathology of the Skin", "病理"),
    "kantor": ("Dermatologic Surgery (Kantor)", "皮膚外科"),
}
OTHER_BOOKS_EN = {"mckee": "Pathology", "kantor": "Dermatologic surgery"}


def book_names(book: str) -> tuple[str, str]:
    name, short = OTHER_BOOKS[book]
    return name, T(short, OTHER_BOOKS_EN[book])


# English build: records whose translation is missing or out of date with the zh
# text, per _exam_en unit; they render in Chinese, marked (user decision 2026-12-07).
EN_PENDING: dict[str, set[str]] = defaultdict(set)
EN_PENDING_NOTE = ('<p class="ex-en-pending">English translation pending; '
                   'the Chinese original is shown.</p>')
# A pending record's Chinese text runs get lang="zh-Hant" one by one, so English
# labels, placeholders and terms around them keep the page language.
ZH_RUN = re.compile(r"(?:(?<=>)|^)([^<>]*[㐀-鿿豈-﫿][^<>]*)(?=<|$)")


def zh_spans(html: str) -> str:
    return ZH_RUN.sub(lambda m: f'<span lang="zh-Hant">{m.group(1)}</span>', html)


EN_FREE_NOTE = {"官方公告此題送分": "Voided by the society: every answer scores"}


# ---------------------------------------------------------------- language
# The English section (/en/exam/**, DECISIONS D-25) is rendered by the same code
# with LANG[0] == "en": T(zh, en) picks the copy, ep() the URL, and the exam data
# is overlaid with data/exam/en/*.json (_exam_en.py). The zh-Hant output must stay
# byte-identical whatever this module does for English.
LANG = ["zh"]
EN_ROOT = ROOT / "en" / "exam"


def is_en() -> bool:
    return LANG[0] == "en"


def T(zh: str, en: str) -> str:
    return en if LANG[0] == "en" else zh


def ep(path: str) -> str:
    """Site path of an exam page in the current language ("/exam/x" -> "/en/exam/x")."""
    return "/en" + path if LANG[0] == "en" and (path == "/exam" or path.startswith("/exam/")) else path


def esc(text: str) -> str:
    return html.escape(text, quote=True)


ITALIC = re.compile(r"\[i\](.+?)\[/i\]")


def rich(text: str) -> str:
    """Escape explanation text; [i]Genus species[/i] becomes <em> (organism names)."""
    return ITALIC.sub(r"<em>\1</em>", esc(text))


def esc_lines(text: str) -> str:
    return "<br>".join(esc(line) for line in text.split("\n"))


def load() -> dict:
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    tags = json.loads((DATA / "tags.json").read_text(encoding="utf-8"))
    explanations = json.loads((DATA / "explanations.json").read_text(encoding="utf-8"))
    chapters = {c["chapter"]: c for c in json.loads((DATA / "fitz_chapters.json").read_text(encoding="utf-8"))}
    missing = [q["id"] for q in questions if q["id"] not in tags]
    if missing:
        raise SystemExit(f"tags.json is missing {len(missing)} questions, e.g. {missing[:5]}")
    unknown = [k for k in explanations if k not in {q['id'] for q in questions}]
    if unknown:
        raise SystemExit(f"explanations.json has unknown ids {unknown}")
    notes = {}
    # Notes are trusted HTML fragments, kept as .frag so page audits do not
    # mistake them for standalone pages.
    for path in sorted((DATA / "notes").glob("fitz-*.frag")):
        notes[int(path.stem.split("-")[1])] = path.read_text(encoding="utf-8")
    links_path = DATA / "links.json"
    links = {int(k): v for k, v in json.loads(links_path.read_text(encoding="utf-8")).items()} if links_path.exists() else {}
    aliases_path = DATA / "search_aliases.json"
    aliases = ({int(k): v for k, v in json.loads(aliases_path.read_text(encoding="utf-8")).items()}
               if aliases_path.exists() else {})
    bad = [k for k in aliases if k not in chapters]
    if bad:
        raise SystemExit(f"search_aliases.json has unknown chapters {bad}")
    # Owner-reviewed Chinese chapter names (2026-10-23), search only: the first
    # is shown next to the English title in search results, the rest are aliases.
    zh_path = DATA / "chapter_zh.json"
    zh_titles = ({int(k): v for k, v in json.loads(zh_path.read_text(encoding="utf-8")).items()}
                 if zh_path.exists() else {})
    bad = [k for k, v in zh_titles.items() if k not in chapters or not isinstance(v, list) or not v
           or not all(isinstance(t, str) and t.strip() == t and CJK.search(t) for t in v)]
    if bad:
        raise SystemExit(f"chapter_zh.json has unknown chapters or invalid names {bad}")
    tm_path = DATA / "timemachine.json"
    timemachine = json.loads(tm_path.read_text(encoding="utf-8")) if tm_path.exists() else {}
    errors = validate_timemachine(timemachine, {q["id"] for q in questions})
    if errors:
        raise SystemExit("timemachine.json is invalid:\n  " + "\n  ".join(errors))
    concepts_path = DATA / "concepts" / "concepts.json"
    concept_data = (json.loads(concepts_path.read_text(encoding="utf-8")) if concepts_path.exists()
                    else {"_meta": {"rule": ""}, "concepts": []})
    qids = {q["id"] for q in questions}
    for c in concept_data["concepts"]:
        unknown_q = [h["q"] for h in c["how"] if h["q"] not in qids]
        if unknown_q or any(ch not in chapters for ch in c["chs"]):
            raise SystemExit(f"concepts.json {c['id']}: unknown question/chapter {unknown_q or c['chs']}")
    mock_path = DATA / "mock.json"
    mock = (json.loads(mock_path.read_text(encoding="utf-8")) if mock_path.exists()
            else {"_meta": {"label": MOCK_LABEL}, "questions": []})
    errors = validate_mock(mock, chapters)
    if errors:
        raise SystemExit("mock.json is invalid:\n  " + "\n  ".join(errors))
    slides = load_slides()
    return {"questions": questions, "tags": tags, "explanations": explanations,
            "chapters": chapters, "notes": notes, "links": links, "aliases": aliases,
            "zh_titles": zh_titles,
            "timemachine": timemachine, "mock": mock["questions"],
            "concepts": concept_data["concepts"], "concept_rule": concept_data["_meta"]["rule"],
            "slides": slides,
            "slide_cards": load_slide_cards(slides, qids),
            "qmap": {q["id"]: q for q in questions}}


# ---------------------------------------------------------------- time machine
# 「考試當年 vs 現行觀念」: what the exam assumed in its year, what changed since,
# and whether the official answer still holds. The text is approved by the
# physician (D-01) and rendered verbatim; only escaping and layout are ours.

TM_LEVELS = ("不影響", "依現行觀念答案會不同")
TM_TEXT_FIELDS = ("then", "now", "changed")
# Simplified-only characters (each has a distinct Traditional form the site
# uses). Narrow on purpose: characters valid in both scripts (台、后、里、干…)
# are not listed, so a hit is always a real mistake.
HANS_ONLY = frozenset(
    "这们来时为说对会发过还进见现实问题经应样学没开关长门东车书产业从众优伤价儿写军农剂剧办动劳区医华单卖"
    "卫历压县参双变号吗听员围图国圆场坏块声处备复头夺奋妇宁宝将尔层岁岛带帮广庆张录怀态总恶惊战扩扫报护"
    "拥择换损据数断无旧显术机杀杂权条极构标检残气汉汤沟济测浓湿满灭灯炉点热爱状犹独环疗痒皱盐监盖盘确礼"
    "种积称稳穷简类粮纠红约级纪纤纸线练组细织终结给络统绝续维综绿缓编缩网罗职联肠肤肾肿胀胆胶脑脏脓脱节"
    "药获虽补观规视览觉触计认讨让训议记讲许论设证评识诊词试诚话该详语误请读谁调谈质贫购费资赖赶践转轻较"
    "辅边运远连选适遗释针钙钠钾铁银链销锌镜闭间阳阴际陆随隐难页项须预领频颈颜风饮马验鱼鸟齿龄疮疡癣疯痉"
    "挛螨体"
)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def validate_timemachine(tm, qids: set[str]) -> list[str]:
    """Every entry: a known question, the three text fields, an allowed impact
    level with a note, at least one source and a http(s) url on every source,
    and no simplified-only characters anywhere."""
    if not isinstance(tm, dict):
        return ["top level must be an object keyed by question id"]
    errors = []
    for qid, entry in tm.items():
        if qid not in qids:
            errors.append(f"{qid}: unknown question id")
        if not isinstance(entry, dict):
            errors.append(f"{qid}: entry must be an object")
            continue
        for field in TM_TEXT_FIELDS:
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                errors.append(f"{qid}: missing text '{field}'")
        impact = entry.get("answer_impact")
        if not isinstance(impact, dict):
            errors.append(f"{qid}: missing answer_impact")
        else:
            if impact.get("level") not in TM_LEVELS:
                errors.append(f"{qid}: answer_impact.level must be one of {list(TM_LEVELS)}, got {impact.get('level')!r}")
            if not isinstance(impact.get("note"), str) or not impact["note"].strip():
                errors.append(f"{qid}: missing answer_impact.note")
        sources = entry.get("sources")
        if not isinstance(sources, list) or not sources:
            errors.append(f"{qid}: needs at least one source")
        else:
            for i, src in enumerate(sources):
                if not isinstance(src, dict) or not isinstance(src.get("title"), str) or not src["title"].strip():
                    errors.append(f"{qid}: source {i + 1} has no title")
                url = src.get("url") if isinstance(src, dict) else None
                if not isinstance(url, str) or not re.fullmatch(r"https?://\S+", url):
                    errors.append(f"{qid}: source {i + 1} has no url")
        hans = sorted({c for text in _strings(entry) for c in text if c in HANS_ONLY})
        if hans:
            errors.append(f"{qid}: simplified characters {''.join(hans)}")
    return errors


# ---------------------------------------------------------------- mock exam
# 模擬題: questions written for practice from the two textbooks, each checked by
# a separate blind solver and a line-by-line source check before it is added.
# They are never official exam questions, so every place that shows one says so.

MOCK_LABEL = "模擬題，非官方考題"
MOCK_LABEL_EN = "practice questions, not official exam questions"
MOCK_ID = re.compile(r"M-\d{2,3}")
SINGLE_KEYS = ["A", "B", "C", "D"]
COMBO_OPTIONS = {"A": "①③", "B": "②④", "C": "①②③", "D": "④", "E": "①②③④"}
STATEMENT_IDS = ["①", "②", "③", "④"]
MOCK_POLARITY = ("positive", "negative")


def validate_mock(mock, chapters: dict) -> list[str]:
    """Shape of every mock question, its explanation and refs; for combination
    questions the answer must be exactly the true (positive stem) or false
    (negative stem) statements; no simplified-only characters."""
    if not isinstance(mock, dict) or not isinstance(mock.get("questions"), list):
        return ["top level must be {_meta, questions: [...]}"]
    if not isinstance(mock.get("_meta"), dict) or mock["_meta"].get("label") != MOCK_LABEL:
        return [f"_meta.label must be {MOCK_LABEL!r}"]
    errors, seen = [], set()
    for q in mock["questions"]:
        qid = q.get("id") if isinstance(q, dict) else None
        if not isinstance(qid, str) or not MOCK_ID.fullmatch(qid):
            errors.append(f"bad id {qid!r}")
            continue
        if qid in seen:
            errors.append(f"{qid}: duplicate id")
        seen.add(qid)
        for field in ("stem", "topic"):
            if not isinstance(q.get(field), str) or not q[field].strip():
                errors.append(f"{qid}: missing {field}")
        fitz = q.get("fitz")
        if not isinstance(fitz, list) or not fitz or any(c not in chapters for c in fitz):
            errors.append(f"{qid}: fitz must list known chapters, got {fitz!r}")
        answer, options = q.get("answer"), q.get("options")
        if not isinstance(answer, list) or len(answer) != 1 or not isinstance(options, dict) or answer[0] not in options:
            errors.append(f"{qid}: answer must be one option key")
            continue
        expl = q.get("expl")
        items = expl.get("items") if isinstance(expl, dict) else None
        if not isinstance(items, list) or not isinstance(expl.get("summary"), str) or not expl["summary"].strip():
            errors.append(f"{qid}: missing explanation")
            continue
        keys = [it.get("key") if isinstance(it, dict) else None for it in items]
        if q.get("statements") is not None:
            ids = [s.get("id") for s in q["statements"]] if isinstance(q["statements"], list) else None
            if ids != STATEMENT_IDS or options != COMBO_OPTIONS:
                errors.append(f"{qid}: combination questions need statements ①②③④ and options {COMBO_OPTIONS}")
            elif keys != STATEMENT_IDS:
                errors.append(f"{qid}: explanation items must be ①②③④")
            elif q.get("polarity") not in MOCK_POLARITY:
                errors.append(f"{qid}: polarity must be one of {list(MOCK_POLARITY)}")
            else:
                want = q["polarity"] == "positive"
                chosen = "".join(it["key"] for it in items if bool(it.get("ok")) == want)
                if COMBO_OPTIONS[answer[0]] != chosen:
                    errors.append(f"{qid}: answer {answer[0]} does not match statements {chosen or '(none)'}")
        else:
            if list(options) != SINGLE_KEYS:
                errors.append(f"{qid}: single-answer questions need options A-D")
            elif keys != SINGLE_KEYS:
                errors.append(f"{qid}: explanation items must be A-D")
            elif [it["key"] for it in items if it.get("ok")] != answer:
                errors.append(f"{qid}: explanation ok flags do not match the answer")
        for it in items:
            if not isinstance(it, dict):
                continue
            for field in ("label", "text"):
                if not isinstance(it.get(field), str) or not it[field].strip():
                    errors.append(f"{qid} {it.get('key')}: missing {field}")
            refs = it.get("refs")
            if not isinstance(refs, list) or not refs:
                errors.append(f"{qid} {it.get('key')}: needs at least one textbook ref")
                continue
            for ref in refs:
                ok = (isinstance(ref, list) and len(ref) == 2 and (ref[0] == "M" or ref[0] in chapters)
                      and isinstance(ref[1], str) and re.fullmatch(r"\d+(?:[–-]\d+)?", ref[1]))
                if not ok:
                    errors.append(f"{qid} {it.get('key')}: bad ref {ref!r}")
        hans = sorted({c for text in _strings(q) for c in text if c in HANS_ONLY})
        if hans:
            errors.append(f"{qid}: simplified characters {''.join(hans)}")
    return errors


def mock_client_data(data) -> dict:
    """The 模擬考 bank for the practice page (same row shape as exam-data.json)."""
    out = []
    for q in data["mock"]:
        row = {"id": q["id"], "mock": True, "stem": q["stem"], "options": q["options"], "answer": q["answer"],
               "fitz": q["fitz"]}
        if q.get("statements"):
            row["statements"] = q["statements"]
        row["expl"] = {"summary": q["expl"]["summary"], "items": [
            {"key": it["key"], "label": it["label"], "ok": it["ok"], "text": it["text"],
             "refs": [ref_label(r) for r in it["refs"]]} for it in q["expl"]["items"]]}
        if is_en() and q["id"] in EN_PENDING["mock"]:
            row["pending"] = True
        out.append(row)
    return {"label": T(MOCK_LABEL, MOCK_LABEL_EN[:1].upper() + MOCK_LABEL_EN[1:]), "questions": out}


# ---------------------------------------------------------------- page shell

def split_template() -> tuple[str, str, str]:
    src = TEMPLATE.read_text(encoding="utf-8")
    head_end = src.index("</head>")
    main_start = src.index('<main id="main-content">')
    main_end = src.index("</main>") + len("</main>")
    return src[:head_end], src[head_end:main_start], src[main_end:]


def set_head(head: str, *, title: str, description: str, path: str, og_title: str,
             jsonld: list[dict], image: str) -> str:
    url = DOMAIN + path
    subs = [
        (r'<meta property="og:image" content="[^"]*" />', f'<meta property="og:image" content="{image}" />'),
        (r'<meta name="twitter:image" content="[^"]*" />', f'<meta name="twitter:image" content="{image}" />'),
        (r"<title>.*?</title>", f"<title>{esc(title)}</title>"),
        (r'<meta name="robots" content="[^"]*" />',
         '<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" />'),
        (r'<meta name="description" content="[^"]*" />', f'<meta name="description" content="{esc(description)}" />'),
        (r'<link rel="canonical" href="[^"]*" />', f'<link rel="canonical" href="{url}" />'),
        (r'<meta property="og:url" content="[^"]*" />', f'<meta property="og:url" content="{url}" />'),
        (r'<meta property="og:title" content="[^"]*" />', f'<meta property="og:title" content="{esc(og_title)}" />'),
        (r'<meta property="og:description" content="[^"]*" />', f'<meta property="og:description" content="{esc(description)}" />'),
        (r'<meta name="twitter:title" content="[^"]*" />', f'<meta name="twitter:title" content="{esc(og_title)}" />'),
    ]
    for pattern, repl in subs:
        head, n = re.subn(pattern, lambda _m, r=repl: r, head, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"notes.html template is missing {pattern}")
    blocks = "".join(
        '<script type="application/ld+json">'
        + json.dumps(block, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        + "</script>\n"
        for block in jsonld
    )
    head, n = re.subn(r'(?:<script type="application/ld\+json">.*?</script>\s*)+', lambda _m: blocks, head, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("notes.html template has no JSON-LD block")
    head = head.replace("</head>", "")
    # _inject_nav_critical keeps its <style id="dn-nav-critical"> as the last
    # thing in <head>; inserting before it makes the raw output identical to
    # the normalized page, so this generator is order-independent and --check works.
    nav = head.rfind('<style id="dn-nav-critical"')
    if nav < 0:
        return head + EXAM_STYLE
    return head[:nav] + EXAM_STYLE + head[nav:]


def breadcrumb(items: list[tuple[str, str]]) -> dict:
    return {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": DOMAIN + path}
            for i, (name, path) in enumerate(items)
        ],
    }


def crumbs_html(items: list[tuple[str, str]]) -> str:
    parts = []
    for i, (name, path) in enumerate(items):
        if i == len(items) - 1:
            parts.append(f"<span>{esc(name)}</span>")
        else:
            parts.append(f'<a href="{path}">{esc(name)}</a>')
    sep = '<span class="ex-sep" aria-hidden="true">/</span>'
    return f'<nav class="crumbs" aria-label="{T("麵包屑", "Breadcrumb")}">{sep.join(parts)}</nav>'


DATA_VERSION = [""]  # content hash of exam-data.json, set by build() before any page renders
MOCK_VERSION = [""]  # content hash of mock-data.json, set by build()


def script_version() -> str:
    """Content hash of exam/exam.js so browsers refetch it whenever it changes."""
    raw = (OUT / "exam.js").read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()[:10]


# ---------------------------------------------------------------- page dates
# data/exam/page_dates.json is the committed date ledger: page path -> {hash of the
# page's visible content, published, modified}. A page keeps its dates while the
# hash matches; new or changed content takes the generation's content date (today,
# or --content-date YYYY-MM-DD, which _run_quality.py forwards). The rebuild in CI
# ("Canonical generated file consistency") therefore reproduces every date on any
# day, and an edit committed without regenerating fails that job instead of
# silently restamping. Same design as _content_dates.json for the articles
# (_normalize_date_modified.py). The dates feed JSON-LD datePublished/dateModified,
# the visible 「最後更新」 line and sitemap.xml <lastmod> (_gen_feeds.py).
PAGE_DATES = DATA / "page_dates.json"
LEDGER: dict[str, dict] = {}       # committed ledger, loaded by build()
NEW_LEDGER: dict[str, dict] = {}   # this build's ledger, filled by page()
CONTENT_DATE = [""]                # set by build()
# Navigation that repeats other text (the outline, breadcrumbs) is not content.
NOT_CONTENT = re.compile(r'<details class="ex-toc[^"]*">.*?</details>|<nav\b.*?</nav>', re.S)


def content_hash(body: str) -> str:
    """Hash of the text a reader sees in a page body. Markup, link targets and
    whitespace do not count, so a template or styling change keeps every date."""
    text = re.sub(r"\s+", "", html.unescape(TAGS.sub("", NOT_CONTENT.sub("", body))))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def page_dates(path: str, body: str) -> tuple[str, str]:
    digest = content_hash(body)
    old = LEDGER.get(path)
    if old and old.get("hash") == digest:
        entry = {"hash": digest, "published": old["published"], "modified": old["modified"]}
    else:
        today = CONTENT_DATE[0]
        published = old["published"] if old else today
        entry = {"hash": digest, "published": published, "modified": max(today, published)}
    NEW_LEDGER[path] = entry
    return entry["published"], entry["modified"]


def load_ledger() -> dict[str, dict]:
    if not PAGE_DATES.exists():
        return {}
    ledger = json.loads(PAGE_DATES.read_text(encoding="utf-8"))
    day = re.compile(r"\d{4}-\d{2}-\d{2}")
    bad = [p for p, e in ledger.items()
           if not isinstance(e, dict) or set(e) != {"hash", "published", "modified"}
           or not all(isinstance(e[k], str) for k in e)
           or not day.fullmatch(e["published"]) or not day.fullmatch(e["modified"])
           or e["modified"] < e["published"]]
    if bad:
        raise SystemExit(f"page_dates.json has invalid entries {bad[:5]}")
    return ledger


def ledger_text(ledger: dict[str, dict]) -> str:
    return json.dumps(ledger, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def with_updated(body: str, modified: str) -> str:
    """「最後更新」 at the end of the meta line under the H1 (its own line if there is none)."""
    stamp = f'<span class="ex-updated">{T("最後更新：", "Last updated: ")}<time datetime="{modified}">{modified}</time></span>'
    end = body.index("</h1>") + len("</h1>")
    if body.startswith('<p class="ex-meta">', end):
        close = body.index("</p>", end)
        return body[:close] + " · " + stamp + body[close:]
    return body[:end] + f'<p class="ex-meta">{stamp}</p>' + body[end:]


# ---------------------------------------------------------------- share cards
# Every page names a 1200x630 card under assets/og/exam/. The card text is
# recorded in data/exam/og_cards.json (written with the pages and compared by
# --check); _gen_exam_og.py renders the PNGs from it and its --check proves each
# committed PNG matches the recorded text, so a new chapter page fails CI until
# its card is rendered.
OG_SPECS = DATA / "og_cards.json"
OG_URL = DOMAIN + "/assets/og/exam/"
OG_CARDS: dict[str, dict] = {}  # card name -> text fields, filled by page()


def page(shell, *, path, title, description, og_title, crumbs, jsonld_type, body, page_kind, toc="",
         mock_data=False, card: tuple[str, dict], noindex: bool = False) -> str:
    """One exam page. `path` and the crumb paths are always the zh-Hant paths;
    the English build maps them with ep(); its canonical, og:url and JSON-LD url
    name the English page itself (D-26), and it reuses the zh page's dates and
    share card. main() adds the hreflang cluster once both builds exist."""
    head, mid, tail = shell
    crumb_items = [(T("首頁", "Home"), "/"), (T("專科考試", "Board Exam"), "/exam")] + crumbs
    if path == "/exam":
        crumb_items = [(T("首頁", "Home"), "/"), (T("專科考試", "Board Exam"), "/exam")]
    crumb_items = [(name, ep(p) if p != "/" else T("/", "/en")) for name, p in crumb_items]
    card_name, card_fields = card
    image = f"{OG_URL}{card_name}.png"
    if is_en():
        # The zh build ran first: same dates and share card as the zh page.
        dates = NEW_LEDGER.get(path) or LEDGER.get(path)
        if not dates:
            raise SystemExit(f"English page {path} has no zh page")
        published, modified = dates["published"], dates["modified"]
    else:
        if OG_CARDS.setdefault(card_name, card_fields) != card_fields:
            raise SystemExit(f"share card {card_name} is given different text by {path}")
        published, modified = page_dates(path, body)
    body = with_updated(body, modified)
    jsonld = [
        {"@context": "https://schema.org", "@type": jsonld_type, "name": og_title,
         # D-26: canonical, og:url and JSON-LD url all name the page itself.
         "description": description, "url": DOMAIN + ep(path), "inLanguage": T("zh-Hant-TW", "en"),
         "datePublished": published, "dateModified": modified,
         "image": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
         "author": {"@type": "Person", "name": T("陳翊嘉 醫師", "Dr. Yi-Jia Chen")},
         "audience": {"@type": "Audience", "audienceType": T("皮膚科住院醫師", "Dermatology residents")}},
        breadcrumb(crumb_items),
    ]
    out = set_head(head, title=title, description=description, path=ep(path), og_title=og_title,
                   jsonld=jsonld, image=image)
    if is_en():
        out, mid, tail = en_shell(out, mid, tail, noindex=noindex)
    content = f"{crumbs_html(crumb_items)}{body}"
    if toc:
        inner = f'<div class="ex-layout">{toc}<div class="ex-content">{content}</div></div>'
    else:
        inner = f'<div class="max-w-3xl mx-auto px-5 sm:px-8 pt-12 sm:pt-14 pb-16">{content}</div>'
    mock_attr = f' data-mock-data="{ep("/exam/mock-data.json")}?v={MOCK_VERSION[0]}"' if mock_data else ""
    main = (f'<main id="main-content" class="ex-main" data-exam-page="{page_kind}" '
            f'data-exam-data="{ep("/exam/exam-data.json")}?v={DATA_VERSION[0]}"{mock_attr}>{inner}</main>')
    tail = tail.replace("</body>", f'<script src="/exam/exam.js?v={script_version()}" defer></script>\n</body>', 1)
    return out + mid + main + tail


# The source notice box was removed from every exam page (author request 2026-11-18).
NOTICE = ""

def mode_bar() -> str:
    return (
        f'<div class="ex-toolbar" role="group" aria-label="{T("作答模式", "Answer mode")}">'
        f'<button type="button" class="ex-mode" data-mode="quiz" aria-pressed="false">{T("作答模式", "Quiz mode")}</button>'
        f'<button type="button" class="ex-mode" data-mode="browse" aria-pressed="true">{T("瀏覽模式", "Browse mode")}</button>'
        '<span class="ex-toolbar-hint">'
        + T("作答模式：選完送出才顯示詳解。瀏覽模式：直接顯示答案與詳解。",
            "Quiz mode: the explanation appears after you submit. Browse mode: answers and explanations are shown.")
        + "</span></div>"
    )


def en_shell(head: str, mid: str, tail: str, *, noindex: bool) -> tuple[str, str, str]:
    """English page shell from the zh one: lang, locale, robots, the nav/footer's data-en
    copy and links into the English mirror, and the English text of EXAM_STYLE's labels."""
    from _gen_en_pages import (EN_LANG_BOOTSTRAP, apply_data_en, rewrite_en_internal_links, set_noindex,
                               strip_zh_only, translate_aria_labels)

    head = re.sub(r'<html\s+lang="[^"]*"', '<html lang="en"', head, count=1)
    head = re.sub(r'<meta property="og:locale" content="[^"]*" ?/?>',
                  '<meta property="og:locale" content="en_US" />', head, count=1)
    if EXAM_STYLE not in head:
        raise SystemExit("the page head lost EXAM_STYLE")
    head = head.replace(EXAM_STYLE, EXAM_STYLE.removesuffix("</style>\n") + EN_CSS + "</style>\n")
    for zh, en in EN_STYLE_TEXT:
        if zh not in head:
            raise SystemExit(f"EXAM_STYLE no longer has {zh}")
        head = head.replace(zh, en)
    if noindex:
        head = set_noindex(head + "</head>").removesuffix("</head>")
    mid, tail = (rewrite_en_internal_links(en_header_attrs(translate_aria_labels(apply_data_en(strip_zh_only(part)))))
                 for part in (mid, tail))
    tail, n = re.subn(r'(<script\s+src="/blog/blog-shared(?:\.min)?\.js[^"]*"[^>]*></script>)',
                      lambda m: EN_LANG_BOOTSTRAP + "\n" + m.group(1), tail, count=1)
    if n != 1:
        raise SystemExit("notes.html no longer loads blog-shared.js in its tail")
    return head, mid, tail


def en_header_attrs(part: str) -> str:
    """The site header's Chinese aria-labels and tooltips, in English."""
    for zh, en in EN_HEADER_ATTRS:
        part = part.replace(zh, en)
    return part


# The same header copy _gen_en_pages.prefer_static_english_blocks swaps on /en pages.
EN_HEADER_ATTRS = (('aria-label="主導覽"', 'aria-label="Main navigation"'),
                   ('aria-label="搜尋"', 'aria-label="Search"'),
                   ('title="搜尋文章 (Cmd/Ctrl + K)"', 'title="Search articles (Cmd/Ctrl + K)"'),
                   ('aria-label="切換暗色模式"', 'aria-label="Toggle dark mode"'),
                   ('title="切換亮 / 暗"', 'title="Toggle light / dark"'),
                   ('aria-label="開啟選單"', 'aria-label="Open menu"'),
                   ('title="語言切換"', 'title="Language"'))


# English pages only: the pending marker.
EN_CSS = (".ex-en-pending{font-size:12.5px;color:#8a5a00;background:#fff7e6;border-left:3px solid #f0b44c;"
          "padding:4px 10px;margin:6px 0}\n")
# CSS ::before/::after labels of the mobile table layouts, English pages.
EN_STYLE_TEXT = (('content:"考過 "', 'content:"Tested in "'), ('content:" 年"', 'content:" years"'),
                 ('content:"玻片題 "', 'content:"Slides: "'), ('content:"照片題 "', 'content:"Photos: "'),
                 ('content:"為什麼算："', 'content:"Why it fits: "'), ('content:"怎麼分："', 'content:"How to tell: "'))


# ---------------------------------------------------------------- questions

def chapter_title(ch: dict) -> str:
    return f"Ch.{ch['chapter']} {ch['title']}"


def chapter_zh(data: dict, n: int) -> str:
    """Owner-approved Chinese chapter name (data/exam/chapter_zh.json, first item), or ""."""
    return (data["zh_titles"].get(n) or [""])[0]


SITE_SUFFIXES = (" | 陳翊嘉醫師 · ChenDermatologist", " | 陳翊嘉醫師", "")
SITE_SUFFIXES_EN = (" | Dr. Yi-Jia Chen · ChenDermatologist", " | ChenDermatologist", "")
TITLE_WIDTH_MAX = 100  # _check_meta.py TITLE_WIDTH_MAX


def suffixed(title: str) -> str:
    """A page <title> with the full site suffix."""
    return title + T(" | 陳翊嘉醫師 · ChenDermatologist", " | Dr. Yi-Jia Chen · ChenDermatologist")


def fit_title(title: str) -> str:
    """The longest site suffix that keeps <title> within _check_meta.py's width
    window; a long chapter name drops the "Fitzpatrick " prefix first."""
    from _check_meta_descriptions import cjk_width

    bare = title.removeprefix("Fitzpatrick ")
    for suffix in (SITE_SUFFIXES_EN if is_en() else SITE_SUFFIXES):
        for head in (title, bare):
            if cjk_width(esc(head + suffix)) <= TITLE_WIDTH_MAX:
                return head + suffix
    return bare


CHAPTER_PAGES: set[int] = set()  # chapters that get an exam/fitz-<n>.html page; set by build()


def ref_label(ref) -> str:
    chap, pages = ref
    return f"McKee 5e p.{pages}" if chap == "M" else f"Fitzpatrick 9e ch.{chap} p.{pages}"


def ref_html(ref, current_chapter: int | None, chapters: dict) -> str:
    chap, pages = ref
    label = ref_label(ref)
    if chap == "M":
        return f'<span class="ex-ref ex-ref-mckee">{esc(label)}</span>'
    if chap == current_chapter or chap not in CHAPTER_PAGES:
        return f'<span class="ex-ref">{esc(label)}</span>'
    return f'<a class="ex-ref" href="{ep(f"/exam/fitz-{chap}")}">{esc(label)}</a>'


def question_html(q: dict, data: dict, *, current_chapter: int | None = None, show_year=True) -> str:
    chapters = data["chapters"]
    tag = data["tags"][q["id"]]
    expl = data["explanations"].get(q["id"])
    qid = q["id"]
    chips = []
    for chap in tag["fitz"]:
        if chap == current_chapter:
            chips.append(f'<span class="ex-chip ex-chip-on">Ch.{chap}</span>')
        else:
            chips.append(f'<a class="ex-chip" href="{ep(f"/exam/fitz-{chap}")}#q-{qid}">Ch.{chap}</a>')
    for book in tag.get("other", []):
        name, short = book_names(book)
        chips.append(f'<a class="ex-chip ex-chip-book" href="{ep(f"/exam/{book}")}#q-{qid}" title="{esc(name)}">{esc(short)}</a>')
    number = T(f'{q["year"]} 年第 {q["number"]} 題', f'Year {q["year"]} · Q{q["number"]}')
    year_label = (f'<a href="{ep(f"/exam/year-{q["year"]}")}#q-{qid}">{number}</a>' if show_year
                  else T(f'第 {q["number"]} 題', f'Q{q["number"]}'))
    q_pending = qid in EN_PENDING["questions"]
    e_pending = qid in EN_PENDING["explanations"]
    statements = ""
    if q.get("statements"):
        statements = '<ul class="ex-stmts">' + "".join(
            f'<li><span class="ex-stmt-id">{esc(s["id"])}</span>{esc_lines(s["text"])}</li>' for s in q["statements"]
        ) + "</ul>"
    answer = set(q["answer"])
    opts = "".join(
        f'<label class="ex-opt" data-key="{k}"{" data-correct" if k in answer else ""}>'
        f'<input type="radio" name="ans-{qid}" value="{k}" aria-labelledby="o-{qid}-{k} t-{qid}-{k}">'
        f'<span class="ex-opt-key" id="o-{qid}-{k}">{k}</span>'
        f'<span class="ex-opt-text" id="t-{qid}-{k}">{esc_lines(v)}</span></label>'
        for k, v in q["options"].items()
    )
    note = (f'<span class="ex-flag">{esc(T(q["note"], EN_FREE_NOTE.get(q["note"], q["note"])))}</span>'
            if q.get("note") else "")
    answer_html = (f'<p class="ex-answer">{T("官方答案：", "Official answer: ")}'
                   f'<strong>{esc(T("、", ", ").join(q["answer"]))}</strong>{note}</p>')
    if expl:
        items = "".join(
            f'<li class="{"ex-ok" if it["ok"] else "ex-no"}"><span class="ex-item-key">{esc(it["key"])}</span>'
            f'<span class="ex-item-label">{esc(it["label"])}</span>'
            f'<span class="ex-item-text">{rich(it["text"])}</span>'
            f'<span class="ex-item-refs">{T("；", "; ").join(ref_html(r, current_chapter, chapters) for r in it["refs"])}</span></li>'
            for it in expl["items"]
        )
        flags = "".join(f'<p class="ex-flag-note"><span class="ex-flag-tag">{T("附註", "Note")}</span>{rich(f)}</p>'
                        for f in expl.get("flags", []))
        expl_html = (f'<p class="ex-summary">{rich(expl["summary"])}</p><ul class="ex-items">{items}</ul>'
                     f'{flags}{dispute_html(expl.get("dispute"))}')
        if e_pending:
            expl_html = EN_PENDING_NOTE + expl_html
    else:
        homes = [f'<a href="{ep(f"/exam/fitz-{c}")}">Ch.{c}</a>' for c in tag["fitz"]]
        where = T(f'（相關章節：{"、".join(homes)}）', f' (related chapters: {", ".join(homes)})') if homes else ""
        expl_html = f'<p class="ex-pending">{T("詳解尚未整理", "No explanation yet")}{where}{T("。", ".")}</p>'
    tm = data["timemachine"].get(qid)
    tm_html = timemachine_html(tm)
    t_pending = bool(tm) and qid in EN_PENDING["timemachine"]
    if t_pending:
        tm_html = EN_PENDING_NOTE + tm_html
    expl_html += tm_html
    quote = (f'<div class="ex-quote" data-ymyl="quoted-exam"><p class="ex-stem">{esc_lines(q["stem"])}</p>{statements}'
             f'<fieldset class="ex-opts"><legend class="ex-sr">{T("選項", "Options")}</legend>{opts}</fieldset></div>')
    html = (
        f'<article class="ex-q" id="q-{qid}" data-qid="{qid}" data-answer="{"".join(sorted(answer))}"'
        f'{" data-free" if q.get("free") else ""}>'
        f'<header class="ex-q-head"><span class="ex-q-no">{year_label}</span>'
        f'<span class="ex-chips">{"".join(chips)}</span></header>'
        # Verbatim official exam text: the YMYL claim audit skips this block
        # (the society's wording is quoted, not the site's own claim).
        + (EN_PENDING_NOTE + quote if q_pending else quote) +
        f'<div class="ex-actions"><button type="button" class="ex-submit">{T("送出答案", "Submit")}</button>'
        f'<button type="button" class="ex-reset">{T("重新作答", "Try again")}</button>'
        '<span class="ex-result" aria-live="polite"></span></div>'
        f'<div class="ex-reveal">{answer_html}<div class="ex-expl">{expl_html}</div></div>'
        "</article>"
    )
    # English page, part of the record pending: every Chinese text run in the card
    # (whichever field it is in) gets lang="zh-Hant"; the English text keeps the page's.
    return zh_spans(html) if q_pending or e_pending or t_pending else html


DISPUTE_KINDS = {
    "old": "舊版觀念", "missing": "課本未提及", "conflict": "說法矛盾",
    "ambiguous": "選項模稜兩可", "typo": "題目誤植", "figure": "缺圖或缺表",
}
DISPUTE_KINDS_EN = {
    "old": "outdated concept", "missing": "not in the textbooks", "conflict": "sources disagree",
    "ambiguous": "ambiguous options", "typo": "misprint in the question", "figure": "missing figure or table",
}


def labelled(text: str) -> str:
    """'考試答案：…' -> bold label + text (the label is part of the data).
    English: 'Exam answer: …' (a label of at most four words before ': ')."""
    if is_en() and not CJK.search(text):
        head, sep, body = text.partition(": ")
        if sep and 0 < len(head.split()) <= 4 and len(head) <= 24:
            return f"<strong>{esc(head)}</strong>: {rich(body)}"
        return rich(text)
    head, sep, body = text.partition("：")
    if sep and len(head) <= 6:
        return f"<strong>{esc(head)}</strong>：{rich(body)}"
    return rich(text)


def source_html(src: dict) -> str:
    year = T(f"（{src['year']}）", f" ({src['year']})") if src.get("year") else ""
    pmid = f" PMID {esc(str(src['pmid']))}" if src.get("pmid") else ""
    return (f'<li><a href="{esc(src["url"])}" target="_blank" rel="noopener noreferrer">{rich(src["title"])}</a>'
            f'{esc(year)}{pmid}</li>')


def dispute_html(dispute: dict | None) -> str:
    if not dispute:
        return ""
    kind = (DISPUTE_KINDS_EN.get(dispute.get("kind"), "disputed") if is_en()
            else DISPUTE_KINDS.get(dispute.get("kind"), "疑義"))
    parts = [f'<p class="ex-dispute-h">⚠ {T("疑義題", "Disputed question")} · {esc(kind)}</p>',
             f'<p>{labelled(dispute["exam"])}</p>']
    if dispute.get("current"):
        parts.append(f'<p>{labelled(dispute["current"])}</p>')
    if dispute.get("sources"):
        parts.append('<ul class="ex-sources">' + "".join(source_html(s) for s in dispute["sources"]) + "</ul>")
    return f'<div class="ex-dispute">{"".join(parts)}</div>'


def timemachine_html(tm: dict | None) -> str:
    """The 「考試當年 vs 現行觀念」 box, last inside .ex-expl so quiz mode hides it
    together with the answer until the question is graded."""
    if not tm:
        return ""
    impact = tm["answer_impact"]
    level_cls = "ex-tm-diff" if impact["level"] == TM_LEVELS[1] else "ex-tm-same"
    en = is_en() and not CJK.search(tm["then"])
    labels = ((("In the exam year", "then"), ("Current view", "now"), ("When it changed", "changed")) if en
              else (("考試當年", "then"), ("現行觀念", "now"), ("何時改變", "changed")))
    level = impact["level"]
    if en:
        level = "No effect on the answer" if level == TM_LEVELS[0] else "Answer differs under the current view"
    rows = "".join(f"<dt>{label}</dt><dd>{rich(tm[key])}</dd>" for label, key in labels)
    rows += (f'<dt>{"Effect on the answer" if en else "對答案的影響"}</dt>'
             f'<dd><span class="ex-tm-level {level_cls}">{esc(level)}</span>'
             f'{rich(impact["note"])}</dd>')
    return (f'<div class="ex-tm"><p class="ex-tm-h">{"Exam year vs current view" if en else "考試當年 vs 現行觀念"}</p>'
            f'<dl class="ex-tm-rows">{rows}</dl><p class="ex-tm-src-h">{"References" if en else "參考文獻"}</p>'
            f'<ul class="ex-sources">{"".join(source_html(s) for s in tm["sources"])}</ul></div>')


def links_html(links: dict | None) -> str:
    """Chapter image/reference links (DermNet, PathologyOutlines), verified by hand."""
    if not links:
        return ""
    groups = []
    for key, name in (("dermnet", T("DermNet（臨床照片與疾病介紹）", "DermNet (clinical photos and disease overviews)")),
                      ("pathologyoutlines", T("PathologyOutlines（病理圖片）", "PathologyOutlines (pathology images)"))):
        items = links.get(key) or []
        if items:
            lis = "".join(f'<li><a href="{esc(i["url"])}" target="_blank" rel="noopener noreferrer">{esc(i["label"])}</a></li>'
                          for i in items)
            groups.append(f'<div class="ex-links-group"><p class="ex-links-name">{esc(name)}</p><ul>{lis}</ul></div>')
    if not groups:
        return ""
    return ('<section class="ex-links" aria-labelledby="links-h"><h2 id="links-h" class="ex-h2 ex-h2-sm">'
            + T("圖片與延伸閱讀", "Images and further reading") + '</h2><p class="ex-meta">'
            + T("課本圖片有版權，請到以下網站看臨床與病理照片（外部網站，另開新分頁）。",
                "Textbook figures are copyrighted; see clinical and pathology photos on these sites (external, opens in a new tab).")
            + '</p>'
            f'{"".join(groups)}</section>')


NOTE_SECTION = re.compile(r'<section class="ex-note" id="([a-z0-9-]+)">(.*?)</section>', re.S)


def section_weight(inner: str) -> int:
    text = html.unescape(re.sub(r"<[^>]+>", "", inner))
    return max(1, len(re.sub(r"\s+", "", text)))


def add_note_weights(rendered: str, weights: dict[str, int] | None = None) -> str:
    """Add data-w="<weight>" to every rendered note section's start tag.

    The weight is the number of non-whitespace characters of the section's
    visible text (at least 1); exam.js uses it to size the time a section must
    stay on screen and to weigh each section in the chapter's reading coverage.
    Done on the rendered HTML, so the .frag sources stay untouched. `weights`
    (section id -> weight) overrides the computed value: English pages pass the
    zh page's weights, because both languages share one reading record per chapter.
    """
    def repl(m: re.Match) -> str:
        weight = (weights or {}).get(m.group(1)) or section_weight(m.group(2))
        return f'<section class="ex-note" id="{m.group(1)}" data-w="{weight}">{m.group(2)}</section>'
    return NOTE_SECTION.sub(repl, rendered)


def zh_note_weights(note: str, chapter: int, on_page: set[str]) -> dict[str, int]:
    """Section weights exactly as the zh chapter page computes them."""
    prev, LANG[0] = LANG[0], "zh"
    try:
        rendered = wrap_tables(expand_marks(expand_hits(note, chapter, on_page), on_page))
    finally:
        LANG[0] = prev
    return {m.group(1): section_weight(m.group(2)) for m in NOTE_SECTION.finditer(rendered)}


def wrap_tables(fragment: str) -> str:
    """Note tables scroll inside their own box so a wide table never widens the page."""
    return re.sub(r'(<table\b[^>]*>.*?</table>)', r'<div class="ex-table-wrap">\1</div>', fragment, flags=re.S)


def expand_hits(fragment: str, chapter: int, on_page: set[str]) -> str:
    def repl(m: re.Match) -> str:
        ids = [i.strip() for i in m.group(1).split(",") if i.strip()]
        links = []
        for qid in ids:
            year = qid.split("-")[0]
            href = f"#q-{qid}" if qid in on_page else f"{ep(f'/exam/year-{year}')}#q-{qid}"
            links.append(f'<a href="{href}">{esc(qid)}</a>')
        plural = "" if len(ids) == 1 else "s"
        return (f'<span class="ex-hit">{T(f"考過 {len(ids)} 題：", f"Tested in {len(ids)} question{plural}: ")}'
                f'{T("、", ", ").join(links)}</span>')
    out = re.sub(r"\{\{hit:([0-9,\- ]+)\}\}", repl, fragment)
    if "{{" in out:
        raise SystemExit(f"fitz-{chapter} notes: unexpanded placeholder")
    return out


MARK = re.compile(r'<mark data-q="([0-9,\- ]+)">(.*?)</mark>', re.S)
SECTION = re.compile(r'<section class="ex-note" id="([a-z0-9-]+)"(?: data-w="\d+")?>\s*<h2>(.*?)</h2>', re.S)


def expand_marks(fragment: str, on_page: set[str]) -> str:
    """<mark data-q="102-42,105-21">fact</mark> -> highlighted fact + plain question numbers.

    The superscripts are labels, not links: a mistaken tap must not jump the
    reader away from the notes (user request 2026-10-23).
    """
    def repl(m: re.Match) -> str:
        ids = [esc(i.strip()) for i in m.group(1).split(",") if i.strip()]
        return f'<mark class="ex-key">{m.group(2)}</mark><span class="ex-qref">{" ".join(ids)}</span>'
    return MARK.sub(repl, fragment)


CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
ZH_PAREN = re.compile(r"（[^（）]*）")
TAGS = re.compile(r"<[^>]+>")


def toc_label(title: str) -> tuple[str, str]:
    """(label html, plain full heading) for one 本章目錄 entry.

    Owner decision 2026-10-22: the outline shows English only so entries stay
    short. The label is the heading without its full-width parenthetical(s)
    that hold Chinese (「9. Drug-Induced Lichenoid Eruptions（苔蘚樣藥疹）」 ->
    「9. Drug-Induced Lichenoid Eruptions」); an abbreviation such as （NK） is
    kept. A heading with no English left (Chinese only) keeps its full text.
    The full heading goes to the tooltip and the accessible name."""
    full = re.sub(r"\s+", " ", TAGS.sub("", title)).strip()
    label = ZH_PAREN.sub(lambda m: "" if CJK.search(TAGS.sub("", m.group(0))) else m.group(0), title)
    label = re.sub(r"\s+", " ", label)
    label = re.sub(r"\s+([：；，、])", r"\1", label).strip()
    label = re.sub(r"[\s：；，、:;,]+$", "", label)
    if not re.search(r"[A-Za-z]", re.sub(r"^\d+\.\s*", "", TAGS.sub("", label))):
        label = title.strip()
    return label, full


def toc_item(sid: str, title: str) -> str:
    label, full = toc_label(title)
    name = re.sub(r"\s+", " ", TAGS.sub("", label)).strip()
    # An English page's pending (Chinese) heading: an attribute cannot carry
    # lang="zh-Hant", so the entry's accessible name stays its visible label; the
    # dropped part is the Chinese gloss of that label, and the section heading
    # itself shows the full text, language-tagged.
    extra = (f' title="{full}" aria-label="{full}"'
             if name != full and not (is_en() and CJK.search(full)) else "")
    return f'<li><a href="#{sid}"{extra}>{label}</a></li>'


def toc_html(note: str | None, qs_count: int, *, mobile: bool = False, concepts: int = 0) -> str:
    items = [toc_item(sid, title) for sid, title in SECTION.findall(note or "")]
    if concepts:  # the 本章考點 block sits between the notes and the questions
        items.append(f'<li class="ex-toc-cx"><a href="#concepts-h">'
                     f'{T(f"本章考點（{concepts}）", f"Key concepts ({concepts})")}</a></li>')
    if qs_count:  # chapters never tested have notes only
        items.append(f'<li class="ex-toc-qs"><a href="#qs-h">'
                     f'{T(f"考題（{qs_count} 題）", f"Questions ({qs_count})")}</a></li>')
    cls, state, label = (("ex-toc ex-toc-mobile", "", T("本章目錄（展開式）", "Chapter outline (expandable)")) if mobile
                         else ("ex-toc ex-toc-side", " open", T("本章目錄", "Chapter outline")))
    return (f'<details class="{cls}"{state}><summary>{T("本章目錄", "Chapter outline")}</summary>'
            f'<nav aria-label="{label}"><ol>{"".join(items)}</ol></nav></details>')


# ---------------------------------------------------------------- concepts (考點)
# data/exam/concepts/concepts.json lists every concept with one 考法 sentence per
# question that tested it and the misconceptions its wrong options relied on
# (counts already filtered by _import_exam_concepts.py). Chapter pages show the
# chapter's own concepts; /exam/concepts lists all of them. Everything is static
# HTML in collapsed <details>; exam.js only adds search, filter and paging.

# Doctor approved the layout 2026-10-18: every chapter page that has study notes
# (data/exam/notes/fitz-<n>.frag) gets a 「本章考點」 block. Chapters without notes
# show none yet; their concepts are still listed on the overview page.
CONCEPT_PAGE_SIZE = 50
FLAG_LABELS = {"official_conflict": ("官方答案有疑義", "Official answer disputed")}
# /exam/concepts used to render all 2,000+ concepts (1.9 MB). Each concept now
# lives on exactly one page per Fitzpatrick part, chosen by its own chapter
# (/exam/concepts-p<k>, flat so no concepts/ folder sits next to concepts.html);
# /exam/concepts is the hub: the most-tested concepts, the part list and a
# cross-page search over exam/concepts-index.json.
HUB_TOP_MIN = 3     # concepts tested by at least this many questions are listed on the hub
HUB_TOP_MAX = 150
PART_RE = re.compile(r"PART (\d+) (.+)")


def part_of(data: dict, chapter: int) -> int:
    return int(PART_RE.fullmatch(data["chapters"][chapter]["part"]).group(1))


SMALL_WORDS = {"and", "of", "the", "to", "in", "across"}


def part_name(data: dict, k: int) -> str:
    """'Part 19 Skin Changes across the Span of Life' from the book's upper-case part name."""
    for ch in data["chapters"].values():
        m = PART_RE.fullmatch(ch["part"])
        if int(m.group(1)) == k:
            words = m.group(2).lower().split()
            return f"Part {k} " + " ".join(
                w if i and w in SMALL_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words))
    raise KeyError(k)


def concept_href(data: dict, c: dict) -> str:
    return ep(f"/exam/concepts-p{part_of(data, c['ch'])}#c-{c['id']}")


def n_questions(n: int) -> str:
    return T(f"{n} 題", f"{n} question" + ("" if n == 1 else "s"))


def trap_count(t: dict) -> str:
    """How often a misconception was a distractor, and in how many questions when that differs."""
    n, nq = t["n"], t["nq"]
    return T(f"{n} 次" + (f"（{nq} 題）" if nq != n else ""),
             f"×{n}" + (f" ({n_questions(nq)})" if nq != n else ""))


def concept_pending(c: dict) -> bool:
    """English build: this concept still shows its Chinese text."""
    return is_en() and c["id"] in EN_PENDING["concepts"]


def concept_name(c: dict) -> str:
    """Chinese name on its own line, the English name below it in small muted type
    (doctor decision 2026-10-18: no back-to-back brackets such as 「（Dsg1）（PF autoantigen）」)."""
    en = f"<small>{esc(c['en'])}</small>" if c["en"] else ""
    name = zh_spans(esc(c["zh"])) if concept_pending(c) else esc(c["zh"])
    return f'<span class="cx-name">{name}{en}</span>'


def qid_href(qid: str, on_page: set[str]) -> str:
    return f"#q-{qid}" if qid in on_page else ep(f"/exam/year-{qid.split('-')[0]}") + f"#q-{qid}"


def concept_item(c: dict, data: dict, *, on_page: set[str], current_chapter: int | None,
                 overview: bool) -> str:
    """One concept as a collapsed <details>. The overview repeats this 2,000+ times,
    so the markup is terse: inside .cx-meta / .cx-how / .cx-traps, <b> <i> <em>
    are styled chips (see EXAM_STYLE), not emphasis."""
    qs = data["qmap"]
    n_traps = sum(t["n"] for t in c["traps"])
    meta = f'<b>{n_questions(len(c["how"]))}</b>'
    if overview:
        meta += f'<i>Ch.{c["ch"]}</i>'
    if n_traps:
        meta += f'<em>{T(f"陷阱 {n_traps} 次", f"trap ×{n_traps}")}</em>'
    years = [str(y) for y in c["years"]]
    meta += f'<span>{T("・".join(years) + " 年", "Year " + ", ".join(years))}</span>'
    how = []
    for h in sorted(c["how"], key=lambda h: h["q"]):
        q = qs[h["q"]]
        tag = f'<em>{T("誘答", "distractor")}</em>' if h.get("trap") else ""
        flags = "".join(f'<em class="cx-flag">{esc(T(*FLAG_LABELS[f]) if f in FLAG_LABELS else f)}</em>'
                        for f in h.get("flags", []))
        label = T(f'{q["year"]} 年第 {q["number"]} 題', f'Year {q["year"]} · Q{q["number"]}')
        how.append(f'<li><a href="{qid_href(h["q"], on_page)}">{label}</a>'
                   f'<b>{esc("".join(h["k"]))}</b>{tag}{flags}<span>{esc(h["t"])}</span></li>')
    parts = f'<ul class="cx-how" aria-label="{T("考法", "How it was tested")}">{"".join(how)}</ul>'
    if c["traps"]:
        traps = "".join(f'<li>{esc(t["desc"])}<b>{trap_count(t)}</b></li>' for t in c["traps"])
        parts += (f'<p class="cx-h">{T("常被當成陷阱的錯誤觀念", "Misconceptions used as traps")}</p>'
                  f'<ul class="cx-traps">{traps}</ul>')
    chips = []
    for ch in c["chs"]:
        # The overview names only the concept's own chapter in full (the filter lists every title).
        label = esc(f"Ch.{ch} {data['chapters'][ch]['title']}" if ch == c["ch"] or not overview else f"Ch.{ch}")
        if ch == c["ch"]:
            label = f"<strong>{label}</strong>"
        if ch == current_chapter or ch not in CHAPTER_PAGES:
            chips.append(label)
        else:
            chips.append(f'<a href="{ep(f"/exam/fitz-{ch}")}">{label}</a>')
    parts += f'<p class="cx-chs">{T("牽涉章節：", "Chapters involved: ")}{T("、", ", ").join(chips)}</p>'
    # data-ch: every chapter involved, the concept's own chapter first.
    chs = [c["ch"]] + [ch for ch in c["chs"] if ch != c["ch"]]
    attrs = f' data-ch="{" ".join(map(str, chs))}"' if overview else ""
    if concept_pending(c):
        parts = zh_spans(parts)
    return (f'<li id="c-{c["id"]}"{attrs}><details><summary>{concept_name(c)}'
            f'<span class="cx-meta">{meta}</span></summary><div>{parts}</div></details></li>')


def concept_rule(data: dict) -> str:
    rule = esc(data["concept_rule"])
    if is_en() and "_rule" in EN_PENDING["concepts"]:
        rule = zh_spans(rule)
    return f'<p class="cx-rule"><strong>{T("統計方式", "How we count")}</strong>{T("：", ": ")}{rule}</p>'


def chapter_concepts_html(data: dict, n: int, on_page: set[str]) -> tuple[str, int]:
    """「本章考點」 block of a chapter page and its concept count (0 = no block)."""
    if n not in data["notes"]:
        return "", 0
    own = [c for c in data["concepts"] if c["ch"] == n]
    if not own:
        return "", 0
    items = "".join(concept_item(c, data, on_page=on_page, current_chapter=n, overview=False) for c in own)
    # Concepts of other chapters that this page's own questions tested.
    also = []
    for c in data["concepts"]:
        if c["ch"] != n:
            here = sum(1 for h in c["how"] if h["q"] in on_page)
            if here:
                also.append((c, here))
    also_html = ""
    if also:
        lis = "".join(
            f'<li><a href="{concept_href(data, c)}">{concept_name(c)}</a>'
            f'<span class="cx-meta"><i>Ch.{c["ch"]}</i>'
            f'<span>{T(f"本章 {here} 題", f"{n_questions(here)} here")}</span></span></li>'
            for c, here in sorted(also, key=lambda x: (-x[1], x[0]["ch"], x[0]["id"])))
        summary = T(f"本章考題也考到的其他章考點（{len(also)}）",
                    f"Concepts of other chapters tested by this chapter's questions ({len(also)})")
        also_html = f'<details class="cx-also"><summary>{summary}</summary><ul>{lis}</ul></details>'
    total_q = len({h["q"] for c in own for h in c["how"]})
    k = part_of(data, n)
    part_link = f'<a href="{ep(f"/exam/concepts-p{k}")}?ch={n}">{esc(part_name(data, k))} {T("考點頁", "concepts page")}</a>'
    hub_link = f'<a href="{ep("/exam/concepts")}">{T("考點總覽", "Key concepts overview")}</a>'
    intro = T(f'本章 {len(own)} 個考點，出現在 {total_q} 題，依考過的題數排序。'
              '點開考點可看到每一次的考法；題號可直接跳到該題。'
              f'本章考點也收在{part_link}，所有章節的考點請見{hub_link}。',
              f'{len(own)} concepts from this chapter, tested in {n_questions(total_q)}, most tested first. '
              'Open a concept to see each way it was tested; a question number jumps to that question. '
              f'These concepts are also on the {part_link}; concepts of every chapter are in the {hub_link}.')
    html_out = (
        '<section class="cx-block" aria-labelledby="concepts-h">'
        f'<h2 id="concepts-h" class="ex-h2">{T("本章考點", "Key concepts")}</h2>'
        f'<p class="ex-meta">{intro}</p>'
        f'{concept_rule(data)}<ol class="cx-list">{items}</ol>{also_html}</section>'
    )
    return html_out, len(own)


def concept_tools(options: str, *, hub: bool) -> str:
    """Search box, chapter filter and sort switch (hidden until exam.js wires them)."""
    target = "cx-results" if hub else "cx-all"
    label = (T("搜尋所有考點（中文或英文名稱）", "Search all concepts (by name)") if hub
             else T("搜尋本頁考點（中文、英文或考法）", "Search this page's concepts (name or how tested)"))
    placeholder = T("例如 pemphigus、Dsg1、光敏感", "e.g. pemphigus, Dsg1, photosensitivity")
    return (
        '<div class="cx-tools" data-cx-tools hidden>'
        f'<label class="ex-search-label" for="cx-q">{label}</label>'
        '<input id="cx-q" class="ex-search-input cx-q" type="search" autocomplete="off" autocapitalize="off" '
        f'spellcheck="false" enterkeyhint="search" placeholder="{placeholder}" aria-controls="{target}">'
        '<div class="cx-filters">'
        f'<label class="ex-check">{T("章節", "Chapter")} <select class="ex-select cx-ch-select" '
        f'aria-label="{T("依章節篩選", "Filter by chapter")}" aria-controls="{target}">'
        f'<option value="">{T("全部章節", "All chapters")}</option>{options}</select></label>'
        f'<label class="ex-check">{T("排序", "Sort")} <select class="ex-select cx-sort" '
        f'aria-label="{T("排序方式", "Sort order")}" aria-controls="{target}">'
        f'<option value="n">{T("考過的題數", "Most tested")}</option>'
        f'<option value="ch">{T("章節順序", "Chapter order")}</option></select></label></div>'
        '<p class="cx-status" role="status" aria-live="polite"></p></div>'
    )


def chapter_options(data, concepts) -> str:
    per_chapter = Counter(ch for c in concepts for ch in c["chs"])
    return "".join(
        f'<option value="{ch}">Ch.{ch} {esc(data["chapters"][ch]["title"])}{T("（%d）", " (%d)") % per_chapter[ch]}</option>'
        for ch in sorted(per_chapter))


def concept_link(data, c: dict) -> str:
    """A concept as one line linking to its part page (hub lists)."""
    return (f'<li><a href="{concept_href(data, c)}">{concept_name(c)}</a>'
            f'<span class="cx-meta"><b>{n_questions(len(c["how"]))}</b><i>Ch.{c["ch"]}</i></span></li>')


def concepts_hub_page(shell, data, by_part: dict[int, list], index_url: str, card) -> str:
    concepts = data["concepts"]
    n_q = len({h["q"] for c in concepts for h in c["how"]})
    multi = sum(1 for c in concepts if len(c["how"]) >= 2)
    # sorted() is stable: equal counts keep the concepts.json order, like the part pages.
    top = [c for c in sorted(concepts, key=lambda c: -len(c["how"]))
           if len(c["how"]) >= HUB_TOP_MIN][:HUB_TOP_MAX]
    parts = "".join(
        f'<li><a href="{ep(f"/exam/concepts-p{k}")}">{esc(part_name(data, k))}</a>'
        f'<span class="cx-meta"><b>{T(f"{len(items)} 個考點", f"{len(items)} concepts")}</b></span></li>'
        for k, items in sorted(by_part.items()))
    empty = T("沒有符合的考點，請換個關鍵字或章節。", "No concepts match. Try another keyword or chapter.")
    body = (
        f'<p class="ex-kicker">{T("考點", "Key concepts")}</p>'
        f'<h1 class="ex-h1">{T("考點總覽", "Key Concepts Overview")}</h1>'
        '<p class="ex-lead">'
        + T(f'把 101–115 年 {n_q} 題拆成 {len(concepts)} 個考點，其中 {multi} 個考過兩題以上。'
            '考點依 Fitzpatrick 9e 的 Part 分頁，每頁依考過的題數排序；點開考點可看到每一次的考法、牽涉的章節，'
            '以及常被拿來當陷阱的錯誤觀念。',
            f'The {n_q} questions of ROC years 101–115 (2012–2026) broken down into {len(concepts)} tested concepts, '
            f'{multi} of them tested by two or more questions. Concepts are grouped by Fitzpatrick 9e Part, '
            'each page most tested first; open a concept to see each way it was tested, the chapters involved '
            'and the misconceptions used as distractors.')
        + '</p>'
        f'{NOTICE}{concept_rule(data)}'
        f'<div class="cx-hub" data-cx-hub="{index_url}">{concept_tools(chapter_options(data, concepts), hub=True)}'
        '<ol class="cx-links" id="cx-results" hidden></ol>'
        f'<p class="ex-pending cx-empty" hidden>{empty}</p>'
        '<div class="ex-more-wrap cx-more-wrap" hidden>'
        f'<button type="button" class="ex-more" aria-controls="cx-results">{T("載入更多", "Load more")}</button></div></div>'
        f'<section aria-labelledby="cx-parts-h"><h2 id="cx-parts-h" class="ex-h2">'
        f'{T("依 Fitzpatrick Part 瀏覽", "Browse by Fitzpatrick Part")}</h2>'
        f'<ul class="cx-links cx-parts">{parts}</ul></section>'
        f'<section aria-labelledby="cx-top-h"><h2 id="cx-top-h" class="ex-h2">{T("最常考的考點", "Most tested concepts")}</h2>'
        '<p class="ex-meta">'
        + T(f'考過 {HUB_TOP_MIN} 題以上的 {len(top)} 個考點，依題數排序；點選後到所屬 Part 的考點頁看完整考法。',
            f'The {len(top)} concepts tested by {HUB_TOP_MIN} or more questions, most tested first; '
            "each opens on its Part's page with every way it was tested.")
        + '</p>'
        f'<ol class="cx-links">{"".join(concept_link(data, c) for c in top)}</ol></section>'
    )
    title = T("皮膚科專科醫師考試考點總覽", "Dermatology Board Exam: Key Concepts Overview")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年考題拆解的 {len(concepts)} 個考點，依 Fitzpatrick Part 分頁、"
             "依出題次數排序，列出每次的考法、牽涉的章節與常見陷阱選項。",
             f"The {len(concepts)} concepts tested by the Taiwan dermatology board exam in ROC years 101–115 "
             "(2012–2026), grouped by Fitzpatrick Part and ranked by how often they were tested, with each way "
             "they were tested, the chapters involved and common distractors.")
    pending = is_en() and ("_rule" in EN_PENDING["concepts"] or any(concept_pending(c) for c in top))
    return page(shell, path="/exam/concepts", title=fit_title(title) if is_en() else f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=title, crumbs=[(T("考點總覽", "Key concepts"), "/exam/concepts")],
                jsonld_type="CollectionPage", body=body, page_kind="concepts-hub", card=card, noindex=pending)


def concepts_part_page(shell, data, k: int, concepts: list[dict], parts: list[int], card) -> str:
    """Every concept whose own chapter is in Fitzpatrick Part k, in full."""
    name = part_name(data, k)
    items = "".join(concept_item(c, data, on_page=set(), current_chapter=None, overview=True) for c in concepts)
    chapters = sorted({c["ch"] for c in concepts})
    at = parts.index(k)
    hub = T("考點總覽", "Key concepts overview")
    nav = []
    if at:
        nav.append(f'<a href="{ep(f"/exam/concepts-p{parts[at - 1]}")}">← {esc(part_name(data, parts[at - 1]))}</a>')
    nav.append(f'<a href="{ep("/exam/concepts")}">{hub}</a>')
    if at + 1 < len(parts):
        nav.append(f'<a href="{ep(f"/exam/concepts-p{parts[at + 1]}")}">{esc(part_name(data, parts[at + 1]))} →</a>')
    pager = f'<p class="ex-meta cx-pager">{" · ".join(nav)}</p>'
    span = f"Ch.{chapters[0]}–{chapters[-1]}" if len(chapters) > 1 else f"Ch.{chapters[0]}"
    hub_link = f'<a href="{ep("/exam/concepts")}">{hub}</a>'
    empty = T("沒有符合的考點，請換個關鍵字或章節。", "No concepts match. Try another keyword or chapter.")
    body = (
        f'<p class="ex-kicker">{T("考點", "Key concepts")} · Fitzpatrick 9e</p>'
        f'<h1 class="ex-h1">{esc(name)} {T("考點", "Concepts")}</h1>'
        '<p class="ex-lead">'
        + T(f'本頁收錄所屬章節在 {esc(name)}（{span}）的 {len(concepts)} 個考點，'
            '依考過的題數排序；點開考點可看到每一次的考法、牽涉的章節，以及常被拿來當陷阱的錯誤觀念。'
            f'其他 Part 的考點與跨頁搜尋請見{hub_link}。',
            f'The {len(concepts)} concepts whose own chapter is in {esc(name)} ({span}), most tested first; '
            'open a concept to see each way it was tested, the chapters involved and the misconceptions used '
            f'as distractors. Concepts of other Parts, and a search across all of them, are in the {hub_link}.')
        + f'</p>{pager}{NOTICE}{concept_rule(data)}'
        f'{concept_tools(chapter_options(data, concepts), hub=False)}'
        f'<ol class="cx-list" id="cx-all" data-cx-page="{CONCEPT_PAGE_SIZE}">{items}</ol>'
        f'<p class="ex-pending cx-empty" hidden>{empty}</p>'
        '<div class="ex-more-wrap cx-more-wrap" hidden>'
        f'<button type="button" class="ex-more" aria-controls="cx-all">{T("載入更多", "Load more")}</button></div>'
        f'{pager}'
    )
    title = T(f"專科考試考點：{name}", f"Board Exam Concepts: {name}")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年考點中，屬於 Fitzpatrick 9e {name}（{span}）"
             f"的 {len(concepts)} 個考點，依出題次數排序，列出每次的考法、牽涉的章節與常見陷阱選項。",
             f"The {len(concepts)} Taiwan dermatology board exam concepts (ROC years 101–115) from Fitzpatrick 9e "
             f"{name} ({span}), ranked by how often they were tested, with each way they were tested, "
             "the chapters involved and common distractors.")
    pending = is_en() and ("_rule" in EN_PENDING["concepts"] or any(concept_pending(c) for c in concepts))
    return page(shell, path=f"/exam/concepts-p{k}", title=fit_title(title),
                description=desc, og_title=title,
                crumbs=[(T("考點總覽", "Key concepts"), "/exam/concepts"), (name, f"/exam/concepts-p{k}")],
                jsonld_type="CollectionPage", body=body, page_kind="concepts", card=card, noindex=pending)


def concepts_index(data, concepts: list[dict]) -> dict:
    """exam/concepts-index.json, for the hub's cross-page search and for old
    /exam/concepts#c-<id> links. Rows are [id, 中文, English, own chapter,
    every chapter (own first), questions, part], most tested first."""
    rows = [[c["id"], c["zh"], c["en"], c["ch"], [c["ch"]] + [ch for ch in c["chs"] if ch != c["ch"]],
             len(c["how"]), part_of(data, c["ch"])] for c in concepts]
    return {"parts": {str(k): part_name(data, k) for k in sorted({r[6] for r in rows})},
            "concepts": rows}


NOTES_TOOLS = (
    '<div class="ex-notes-tools">'
    '<span class="ex-legend"><mark class="ex-key">螢光</mark>＝考過（後附題號）'
    '<span class="ex-legend-trap">紅框</span>＝易錯陷阱'
    '<strong class="ex-n">粗體數字</strong>＝門檻值</span></div>'
)
NOTES_TOOLS_EN = (
    '<div class="ex-notes-tools">'
    '<span class="ex-legend"><mark class="ex-key">Highlighted</mark> = tested (question numbers follow)'
    '<span class="ex-legend-trap">Red box</span> = common trap'
    '<strong class="ex-n">Bold numbers</strong> = cut-off values</span></div>'
)


# Filled and unhidden by exam.js (reading coverage of this chapter's notes);
# stays hidden without JS or storage.
READING_STATUS = '<p class="ex-reading" id="ex-reading" hidden></p>'


# ---------------------------------------------------------------- pages

def chapter_page(shell, data, chapter: dict, qs: list[dict]) -> str:
    n = chapter["chapter"]
    if is_en():
        return chapter_page_en(shell, data, chapter, qs)
    years = Counter(q["year"] for q in qs)
    on_page = {q["id"] for q in qs}
    note = data["notes"].get(n)
    explained = sum(1 for q in qs if q["id"] in data["explanations"])
    if note:
        notes_html = (f'<section class="ex-notes" aria-labelledby="notes-h"><h2 id="notes-h" class="ex-h2">重點整理</h2>'
                      f'{NOTES_TOOLS}{READING_STATUS}'
                      f'{add_note_weights(wrap_tables(expand_marks(expand_hits(note, n, on_page), on_page)))}</section>')
    else:
        notes_html = '<section class="ex-notes"><h2 class="ex-h2">重點整理</h2><p class="ex-pending">這一章的重點尚未整理。</p></section>'
    year_text = "、".join(f"{y} 年 {c} 題" for y, c in sorted(years.items()))
    concepts_html, n_concepts = chapter_concepts_html(data, n, on_page)
    zh = chapter_zh(data, n)
    zh_h1 = f' <span class="ex-h1-zh">{esc(zh)}</span>' if zh else ""
    body = (
        f'<p class="ex-kicker">Fitzpatrick 9e · {esc(chapter["part"].title() if chapter["part"] else "")}</p>'
        f'<h1 class="ex-h1">Ch.{n} {esc(chapter["title"])}{zh_h1}</h1>'
        f'<p class="ex-meta">原書 p.{chapter["pageStart"]}–{chapter["pageEnd"]} · '
        + (f'考題共 {len(qs)} 題（已有詳解 {explained} 題）</p><p class="ex-meta">{esc(year_text)}</p>' if qs
           else '101–115 年歷屆未出題</p>')
        + f'{NOTICE}{links_html(data["links"].get(n))}'
        f'{toc_html(note, len(qs), mobile=True, concepts=n_concepts)}{notes_html}{concepts_html}'
        + (f'<section aria-labelledby="qs-h"><h2 id="qs-h" class="ex-h2">考題</h2>{mode_bar()}'
           + "".join(question_html(q, data, current_chapter=n) for q in qs) + "</section>" if qs else "")
    )
    label = f"{zh} {chapter['title']}" if zh else chapter["title"]
    title = f"Fitzpatrick Ch.{n} {label} 重點與考題"
    named = f"{zh}（{chapter['title']}）" if zh else chapter["title"]
    desc = (f"皮膚科專科醫師考試讀書筆記：Fitzpatrick's Dermatology 9e 第 {n} 章 {named}"
            + (f"，整理 101–115 年考題 {len(qs)} 題" + ("與重點整理" if note else "") if qs
               else "，重點整理（101–115 年歷屆未出題）") + "。")
    foot = " · ".join(([f"考題 {len(qs)} 題"] if qs else []) + (["重點整理"] if note else []))
    card = (f"fitz-{n}", {"kicker": "Fitzpatrick 9e · 專科考試",
                          "title": f"Ch.{n} {zh}" if zh else f"Ch.{n}",
                          "subtitle": chapter["title"], "foot": foot})
    return page(shell, path=f"/exam/fitz-{n}", title=fit_title(title),
                description=desc, og_title=title,
                crumbs=[(f"Ch.{n} {zh}" if zh else f"Ch.{n}", f"/exam/fitz-{n}")],
                jsonld_type="WebPage", body=body, page_kind="chapter",
                toc=toc_html(note, len(qs), concepts=n_concepts), card=card)


def en_notes(n: int, note: str) -> tuple[str, set[str], int]:
    """(notes with every current translation applied, pending section ids, translated
    section count). A pending section (zh changed since translation, or not translated
    yet) keeps its Chinese text; chapter_page_en marks it."""
    import _exam_en

    unit = f"notes/fitz-{n}"
    pending: set[str] = set()
    done = [0]

    def translate(sid: str, runs: list[str]) -> list[str]:
        rec, status = EN_OVERLAY[0].get(unit, sid, runs)
        if status in ("stale", "missing"):
            EN_PENDING[unit].add(sid)
            pending.add(sid)
        elif status == "en":
            done[0] += 1
        return rec

    return EN_REF_GAP.sub(r"\1 ", _exam_en.render_notes(note, translate)), pending, done[0]


# The zh notes run a page reference straight into the next sentence (no spaces in
# Chinese); in English a word or highlighted fact after it needs a space.
EN_REF_GAP = re.compile(r'(<span class="ex-ref[^"]*">[^<]*</span>)(?=[A-Za-z0-9(]|<(?:mark|strong|em)\b)')


def mark_pending_sections(rendered: str, pending: set[str]) -> str:
    """Pending note sections: Chinese runs tagged lang="zh-Hant", a pending note under the heading."""
    def repl(m: re.Match) -> str:
        if m.group(1) not in pending:
            return m.group(0)
        sec = zh_spans(m.group(0))
        return re.sub(r"(</h2>)", lambda h: h.group(1) + EN_PENDING_NOTE, sec, count=1)
    return re.sub(r'<section class="ex-note" id="([a-z0-9-]+)"[^>]*>.*?</section>', repl, rendered, flags=re.S)


def chapter_page_en(shell, data, chapter: dict, qs: list[dict]) -> str:
    """English chapter page: the questions and the translated study notes in English
    (notes batches, user decision 2026-12-07). A section not translated yet, or edited
    in zh since translation, shows the Chinese, marked; this holds for every section of a
    chapter not translated at all, so its anchors and outline stay. noindex while any
    section of the chapter is untranslated."""
    n = chapter["chapter"]
    years = Counter(q["year"] for q in qs)
    note = data["notes"].get(n)
    explained = sum(1 for q in qs if q["id"] in data["explanations"])
    zh_path = f"/exam/fitz-{n}"
    on_page = {q["id"] for q in qs}
    pending: set[str] = set()
    note_en = None
    if note:
        note_en, pending, _done = en_notes(n, note)
        rendered = add_note_weights(wrap_tables(expand_marks(expand_hits(note_en, n, on_page), on_page)),
                                    zh_note_weights(note, n, on_page))
        notes_html = (f'<section class="ex-notes" aria-labelledby="notes-h"><h2 id="notes-h" class="ex-h2">Study notes</h2>'
                      f'{NOTES_TOOLS_EN}{READING_STATUS}{mark_pending_sections(rendered, pending)}</section>')
    else:
        notes_html = ('<section class="ex-notes"><h2 class="ex-h2">Study notes</h2>'
                      '<p class="ex-pending">Notes for this chapter have not been written yet.</p></section>')
    year_text = " · ".join(f"year {y}: {c}" for y, c in sorted(years.items()))
    concepts_html, n_concepts = chapter_concepts_html(data, n, on_page)
    # Pending concepts it shows: its own, and (by name) those of other chapters its questions tested.
    concepts_pending = bool(n_concepts) and (
        "_rule" in EN_PENDING["concepts"]
        or any(concept_pending(c) for c in data["concepts"]
               if c["ch"] == n or any(h["q"] in on_page for h in c["how"])))
    body = (
        f'<p class="ex-kicker">Fitzpatrick 9e · {esc(chapter["part"].title() if chapter["part"] else "")}</p>'
        f'<h1 class="ex-h1">Ch.{n} {esc(chapter["title"])}</h1>'
        f'<p class="ex-meta">Textbook pp. {chapter["pageStart"]}–{chapter["pageEnd"]} · '
        + (f'{len(qs)} questions ({explained} with explanations)</p><p class="ex-meta">{esc(year_text)}</p>' if qs
           else "not tested in ROC years 101–115</p>")
        + f'{NOTICE}{links_html(data["links"].get(n))}'
        + (zh_spans(toc_html(note_en, len(qs), mobile=True, concepts=n_concepts)) if note_en else "")
        + notes_html + concepts_html
        + (f'<section aria-labelledby="qs-h"><h2 id="qs-h" class="ex-h2">Questions</h2>{mode_bar()}'
           + "".join(question_html(q, data, current_chapter=n) for q in qs) + "</section>" if qs else "")
    )
    title = f"Fitzpatrick Ch.{n} {chapter['title']}: Board Exam Questions"
    desc = (f"Dermatology board exam review for Fitzpatrick's Dermatology 9e chapter {n}, {chapter['title']}"
            + (f": {len(qs)} past questions from ROC years 101–115 (2012–2026)"
               + (" with explanations." if explained else ".") if qs else "."))
    card = (f"fitz-{n}", {})
    return page(shell, path=zh_path, title=fit_title(title), description=desc, og_title=title,
                crumbs=[(f"Ch.{n}", zh_path)], jsonld_type="WebPage", body=body, page_kind="chapter",
                toc=zh_spans(toc_html(note_en, len(qs), concepts=n_concepts)) if note_en else "", card=card,
                noindex=bool(pending) or concepts_pending)


def year_page(shell, data, year: int, qs: list[dict]) -> str:
    n_expl = sum(1 for q in qs if q["id"] in data["explanations"])
    body = (
        f'<p class="ex-kicker">{T("年度考古卷", "Past paper")}</p><h1 class="ex-h1">'
        + T(f"{year} 年度皮膚科專科醫師甄審筆試 · 選擇題",
            f"Year {year} ({year + 1911}) Taiwan Dermatology Board Exam · Multiple Choice")
        + '</h1><p class="ex-meta">'
        + T(f"共 {len(qs)} 題 · 已有詳解 {n_expl} 題", f"{len(qs)} questions · {n_expl} with explanations")
        + f'</p>{NOTICE}'
        '<div class="ex-exam-bar" data-exam-bar>'
        f'<button type="button" class="ex-start">{T("開始計時作答", "Start timed attempt")}</button>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        f'<button type="button" class="ex-finish">{T("交卷並計分", "Finish and score")}</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        f"{mode_bar()}"
        + "".join(question_html(q, data, show_year=False) for q in qs)
    )
    title = T(f"{year} 年皮膚科專科醫師甄審筆試選擇題（考古卷）",
              f"Year {year} ({year + 1911}) Dermatology Board Exam Past Paper")
    desc = T(f"{year} 年度皮膚科專科醫師甄審筆試選擇題 {len(qs)} 題，可計時作答、交卷計分，並對照官方答案與 Fitzpatrick 詳解。",
             f"All {len(qs)} multiple-choice questions of the ROC year {year} ({year + 1911}) Taiwan dermatology "
             "board exam: timed attempt and scoring, official answers and explanations citing Fitzpatrick 9e.")
    card = (f"year-{year}", {"kicker": "專科考試 · 考古卷", "title": f"{year} 年甄審筆試",
                             "subtitle": "皮膚科專科醫師甄審筆試選擇題",
                             "foot": f"選擇題 {len(qs)} 題 · 計時作答"})
    return page(shell, path=f"/exam/year-{year}", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(T(f"{year} 年", f"Year {year}"), f"/exam/year-{year}")],
                jsonld_type="WebPage", body=body, page_kind="year", card=card)


def book_expl_note(data, qs: list[dict]) -> str:
    """How many of the page's questions have an explanation (worded from the data)."""
    done = sum(1 for q in qs if q["id"] in data["explanations"])
    if is_en():
        have = ("Every question has an explanation" if done == len(qs)
                else f"{done} of them have explanations; the rest show the official answer only")
        return (f"{have}. Sources are the textbook pages cited with each question; questions also covered "
                "by Fitzpatrick show the chapter next to the question number.")
    have = "每題都有詳解" if done == len(qs) else f"其中 {done} 題有詳解，其餘只列出官方答案"
    return f"{have}，依據見每題所附的書目頁碼；Fitzpatrick 也有涵蓋的題目，題號旁會標出章節。"


def book_page(shell, data, book: str, qs: list[dict]) -> str:
    name, zh_short = OTHER_BOOKS[book]
    short = book_names(book)[1]
    body = (
        f'<p class="ex-kicker">{T("其他參考書", "Other reference books")}</p><h1 class="ex-h1">'
        + T(f"{esc(short)}題 · {esc(name)}", f"{esc(short)} questions · {esc(name)}") + '</h1><p class="ex-meta">'
        + T(f"主要考 {esc(name)} 內容的考題，共 {len(qs)} 題。",
            f"Questions mainly on {esc(name)}: {len(qs)} in all. ")
        + f"{book_expl_note(data, qs)}</p>"
        f"{NOTICE}{mode_bar()}" + "".join(question_html(q, data) for q in qs)
    )
    title = T(f"皮膚科專科考試 {short}題（{name}）", f"Dermatology Board Exam {short} Questions ({name})")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年中以 {name} 為主的{short}題，共 {len(qs)} 題，附官方答案。",
             f"The {len(qs)} {short.lower()} questions of the ROC year 101–115 (2012–2026) Taiwan dermatology "
             f"board exams that mainly test {name}, with official answers.")
    card = (book, {"kicker": "專科考試 · 其他參考書", "title": f"{zh_short}題", "subtitle": name,
                   "foot": f"考題 {len(qs)} 題"})
    return page(shell, path=f"/exam/{book}", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(T(f"{short}題", f"{short} questions"), f"/exam/{book}")],
                jsonld_type="WebPage", body=body, page_kind="book", card=card)


def practice_chapters(data, by_chapter) -> str:
    """Chapter choice of the practice page, by Fitzpatrick Part: every chapter with a
    past or a mock question (chapters tested only by mock questions say so)."""
    groups: dict[int, list[int]] = {}
    tested = {c for c, qs in by_chapter.items() if qs}
    for n in sorted(tested | {c for q in data["mock"] for c in q["fitz"]}):
        groups.setdefault(part_of(data, n), []).append(n)
    out = []
    for k in sorted(groups):
        boxes = []
        for n in groups[k]:
            zh = chapter_zh(data, n)
            name = f"Ch.{n} {data['chapters'][n]['title']}" + (f"（{zh}）" if zh and not is_en() else "")
            count = (T(f"{len(by_chapter[n])} 題", f"{len(by_chapter[n])} Q") if n in tested
                     else T("0 題，僅模擬題", "0 Q, mock only"))
            boxes.append(
                f'<label class="ex-check"><input type="checkbox" name="ex-chap" value="{n}" aria-label="{esc(name)}"> '
                f'<span>{esc(name)} <span class="ex-chap-n">{count}</span></span></label>')
        out.append(
            f'<details class="ex-chap-part"><summary>{esc(part_name(data, k))} '
            f'<span class="ex-chap-n" data-part-picked="{k}">'
            + T(f"（{len(boxes)} 章）", f"({len(boxes)} chapters)") + '</span></summary>'
            f'<div class="ex-chap-list" data-part="{k}">'
            f'<button type="button" class="ex-part-all" aria-label="{esc(part_name(data, k))} '
            + T("全選或全不選", "select or clear all") + '">'
            + T("整個 Part 全選／全不選", "Select or clear the whole Part") + '</button>'
            f'{"".join(boxes)}</div></details>')
    if is_en():
        return (
            '<fieldset class="ex-fieldset ex-chap-set"><legend>Chapters</legend>'
            '<label class="ex-check"><input type="radio" name="ex-scope" value="all" aria-label="All chapters" checked> All chapters</label>'
            '<label class="ex-check"><input type="radio" name="ex-scope" value="pick" aria-label="Choose chapters"> Choose chapters</label>'
            '<div class="ex-chap-pick" hidden>'
            '<p class="ex-mock-note">Pick any number of chapters; a question can belong to several chapters and is included '
            'if any of them is picked. Counts are past questions from ROC years 101–115.</p>'
            '<div class="ex-toolbar"><button type="button" class="ex-chap-none">Clear chapter choice</button>'
            '<span class="ex-chap-count" aria-live="polite"></span></div>'
            f'{"".join(out)}</div></fieldset>')
    return (
        '<fieldset class="ex-fieldset ex-chap-set"><legend>章節</legend>'
        '<label class="ex-check"><input type="radio" name="ex-scope" value="all" aria-label="全部章節" checked> 全部章節</label>'
        '<label class="ex-check"><input type="radio" name="ex-scope" value="pick" aria-label="自選章節"> 自選章節</label>'
        '<div class="ex-chap-pick" hidden>'
        '<p class="ex-mock-note">可選多章；一題可能屬於多章，選到其中一章就會列入。題數為 101–115 年考古題。</p>'
        '<div class="ex-toolbar"><button type="button" class="ex-chap-none">清除章節選擇</button>'
        '<span class="ex-chap-count" aria-live="polite"></span></div>'
        f'{"".join(out)}</div></fieldset>')


def practice_page(shell, data, by_year, by_chapter, n_mock: int, card) -> str:
    if is_en():
        return practice_page_en(shell, data, by_year, by_chapter, n_mock, card)
    # 模擬考 replaces the year selection with the mock bank; shown only once the bank has questions.
    mock = (
        '<fieldset class="ex-fieldset ex-mock-set"><legend>模擬考</legend>'
        f'<label class="ex-check"><input type="checkbox" name="ex-mock" value="1" aria-label="模擬考（題庫 {n_mock} 題）">'
        f' 模擬考（題庫 {n_mock} 題）</label>'
        f'<p class="ex-mock-note">勾選後改從模擬題出題（{MOCK_LABEL}；年份選擇不適用，章節與作答狀況仍可選）。'
        "模擬題依 Fitzpatrick 與 McKee 新撰寫，比照歷屆題型，每題經獨立作答與逐句對照原文核對；"
        "作答紀錄另外保存，不計入考古題的作答統計與錯題本。</p></fieldset>"
    ) if n_mock else ""
    years = "".join(
        f'<label class="ex-check"><input type="checkbox" name="ex-year" value="{y}" checked aria-label="{y} 年"> {y} 年</label>'
        for y in sorted(by_year)
    )
    year_links = "".join(f'<li><a href="/exam/year-{y}">{y} 年</a></li>' for y in sorted(by_year))
    body = (
        '<p class="ex-kicker">考古卷</p><h1 class="ex-h1">自選年份／隨機出題</h1>'
        f"{NOTICE}"
        '<form class="ex-practice-form" data-practice-form>'
        f"{mock}"
        '<fieldset class="ex-fieldset ex-year-set"><legend>出題年份</legend>'
        f'<div class="ex-checks">{years}</div>'
        '<div class="ex-toolbar"><button type="button" class="ex-years-all">全選</button>'
        '<button type="button" class="ex-years-none">全不選</button></div></fieldset>'
        f"{practice_chapters(data, by_chapter)}"
        '<fieldset class="ex-fieldset"><legend>作答狀況</legend>'
        '<label class="ex-check"><input type="radio" name="ex-status" value="all" aria-label="不限" checked> 不限</label>'
        '<label class="ex-check"><input type="radio" name="ex-status" value="new" aria-label="沒做過"> 沒做過</label>'
        '<label class="ex-check"><input type="radio" name="ex-status" value="wrong" aria-label="答錯"> 答錯</label>'
        '<label class="ex-check"><input type="radio" name="ex-status" value="todo" aria-label="沒做過或答錯"> 沒做過或答錯</label>'
        '<p class="ex-mock-note">依這台裝置的作答紀錄；「答錯」指最近一次作答答錯的題目，與錯題本分開計算。</p></fieldset>'
        '<fieldset class="ex-fieldset"><legend>題數</legend><select name="ex-count" class="ex-select" aria-label="題數">'
        '<option value="10">10 題</option><option value="25">25 題</option><option value="50" selected>50 題</option>'
        '<option value="100">100 題</option><option value="0">全部</option></select></fieldset>'
        '<fieldset class="ex-fieldset"><legend>出題順序</legend>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="random" aria-label="隨機" checked> 隨機</label>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="year" aria-label="依年份與題號"> 依年份與題號</label></fieldset>'
        '<div class="ex-toolbar"><button type="button" class="ex-build">產生試卷並開始計時</button>'
        '<span class="ex-build-note" aria-live="polite"></span></div></form>'
        '<div class="ex-exam-bar" data-exam-bar hidden>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        '<button type="button" class="ex-finish">交卷並計分</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        '<div id="ex-practice-list" class="ex-review-list">'
        '<p class="ex-pending">選好出題範圍、題數與順序後按「產生試卷」。</p></div>'
        '<noscript><p class="ex-meta">這個功能需要啟用 JavaScript。未啟用時，可以直接開啟單一年度的考古卷：</p>'
        f'<ul class="ex-year-links">{year_links}</ul></noscript>'
    )
    title = "皮膚科專科醫師考試考古卷：自選年份與隨機出題"
    desc = ("從 101–115 年皮膚科專科醫師甄審筆試選擇題中自選年份、題數，隨機或依序出題，計時作答並交卷計分"
            + (f"；也可改做模擬考（{n_mock} 題{MOCK_LABEL}）。" if n_mock else "。"))
    return page(shell, path="/exam/practice", title=f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=title, crumbs=[("自選／隨機出題", "/exam/practice")],
                jsonld_type="WebPage", body=body, page_kind="practice", mock_data=bool(n_mock), card=card)


def practice_page_en(shell, data, by_year, by_chapter, n_mock: int, card) -> str:
    mock = (
        '<fieldset class="ex-fieldset ex-mock-set"><legend>Mock exam</legend>'
        f'<label class="ex-check"><input type="checkbox" name="ex-mock" value="1" aria-label="Mock exam (bank of {n_mock} questions)">'
        f' Mock exam (bank of {n_mock} questions)</label>'
        f'<p class="ex-mock-note">When ticked, questions come from the mock bank instead ({MOCK_LABEL_EN}; '
        "the year choice does not apply, chapters and attempt status still do). The mock questions were newly written "
        "from Fitzpatrick and McKee in the style of past exams; each was answered independently and checked sentence by "
        "sentence against the source. Their attempts are stored separately and do not count toward past-question "
        "statistics or the wrong-answer list.</p></fieldset>"
    ) if n_mock else ""
    years = "".join(
        f'<label class="ex-check"><input type="checkbox" name="ex-year" value="{y}" checked aria-label="Year {y}"> {y}</label>'
        for y in sorted(by_year)
    )
    year_links = "".join(f'<li><a href="{ep(f"/exam/year-{y}")}">Year {y}</a></li>' for y in sorted(by_year))
    radio = lambda name, value, label, checked="": (  # noqa: E731
        f'<label class="ex-check"><input type="radio" name="{name}" value="{value}" aria-label="{label}"{checked}> {label}</label>')
    body = (
        '<p class="ex-kicker">Past papers</p><h1 class="ex-h1">Choose years / random questions</h1>'
        f"{NOTICE}"
        '<form class="ex-practice-form" data-practice-form>'
        f"{mock}"
        '<fieldset class="ex-fieldset ex-year-set"><legend>Exam years (ROC)</legend>'
        f'<div class="ex-checks">{years}</div>'
        '<div class="ex-toolbar"><button type="button" class="ex-years-all">Select all</button>'
        '<button type="button" class="ex-years-none">Clear all</button></div></fieldset>'
        f"{practice_chapters(data, by_chapter)}"
        '<fieldset class="ex-fieldset"><legend>Attempt status</legend>'
        + radio("ex-status", "all", "Any", " checked") + radio("ex-status", "new", "Not attempted")
        + radio("ex-status", "wrong", "Answered wrong") + radio("ex-status", "todo", "Not attempted or wrong")
        + '<p class="ex-mock-note">Based on the attempts saved on this device; "Answered wrong" means the most recent '
        'attempt was wrong, counted separately from the wrong-answer list.</p></fieldset>'
        '<fieldset class="ex-fieldset"><legend>Number of questions</legend>'
        '<select name="ex-count" class="ex-select" aria-label="Number of questions">'
        '<option value="10">10</option><option value="25">25</option><option value="50" selected>50</option>'
        '<option value="100">100</option><option value="0">All</option></select></fieldset>'
        '<fieldset class="ex-fieldset"><legend>Order</legend>'
        + radio("ex-order", "random", "Random", " checked") + radio("ex-order", "year", "By year and number")
        + '</fieldset>'
        '<div class="ex-toolbar"><button type="button" class="ex-build">Build the paper and start the timer</button>'
        '<span class="ex-build-note" aria-live="polite"></span></div></form>'
        '<div class="ex-exam-bar" data-exam-bar hidden>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        '<button type="button" class="ex-finish">Finish and score</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        '<div id="ex-practice-list" class="ex-review-list">'
        '<p class="ex-pending">Choose the range, number and order, then press "Build the paper".</p></div>'
        '<noscript><p class="ex-meta">This feature needs JavaScript. Without it, open a single year\'s past paper:</p>'
        f'<ul class="ex-year-links">{year_links}</ul></noscript>'
    )
    title = "Dermatology Board Exam Past Papers: Choose Years or Random Questions"
    desc = ("Pick years and a question count from the ROC year 101–115 (2012–2026) Taiwan dermatology board exam "
            "multiple-choice questions, in random or exam order, with a timer and scoring"
            + (f"; or take a mock exam ({n_mock} practice questions, not official exam questions)." if n_mock else "."))
    return page(shell, path="/exam/practice", title=suffixed(title),
                description=desc, og_title=title, crumbs=[("Choose / random", "/exam/practice")],
                jsonld_type="WebPage", body=body, page_kind="practice", mock_data=bool(n_mock), card=card)


def review_page(shell, card) -> str:
    if is_en():
        body = (
            '<p class="ex-kicker">Review tools</p><h1 class="ex-h1">Wrong-answer list and Anki export</h1>'
            f"{NOTICE}"
            '<p class="ex-meta">Questions answered wrong in answer mode are saved in this device\'s browser '
            "(they do not sync between computers or phones). Once answered right, a question can be removed from the list.</p>"
            '<div class="ex-toolbar"><button type="button" class="ex-anki" data-scope="wrong">Export wrong answers to Anki (CSV)</button>'
            '<button type="button" class="ex-anki" data-scope="all">Export all questions to Anki (CSV)</button>'
            '<button type="button" class="ex-clear-wrong">Clear the wrong-answer list</button></div>'
            '<p class="ex-meta">To import into Anki: File → Import, field separator comma; the first field is the front, '
            'the second the back; tick "Allow HTML in fields".</p>'
            f"{mode_bar()}"
            '<div id="ex-review-list" class="ex-review-list"><p class="ex-pending">No wrong answers yet, '
            "or JavaScript is disabled in this browser.</p></div>"
        )
        title = "Dermatology Board Exam Wrong-Answer List"
        desc = ("Wrong-answer list for the dermatology board exam study notes: re-practise questions answered wrong "
                "in answer mode and export them as Anki cards.")
        return page(shell, path="/exam/review", title=suffixed(title),
                    description=desc, og_title=title, crumbs=[("Wrong answers", "/exam/review")],
                    jsonld_type="WebPage", body=body, page_kind="review", card=card)
    body = (
        '<p class="ex-kicker">複習工具</p><h1 class="ex-h1">錯題本與 Anki 匯出</h1>'
        f"{NOTICE}"
        '<p class="ex-meta">在作答模式答錯的題目會自動記在這台裝置的瀏覽器裡（不同電腦或手機不會同步）。'
        "答對後可以把題目移出錯題本。</p>"
        '<div class="ex-toolbar"><button type="button" class="ex-anki" data-scope="wrong">錯題匯出 Anki（CSV）</button>'
        '<button type="button" class="ex-anki" data-scope="all">全部題目匯出 Anki（CSV）</button>'
        '<button type="button" class="ex-clear-wrong">清空錯題本</button></div>'
        '<p class="ex-meta">Anki 匯入方式：檔案 → 匯入，欄位分隔選逗號，第一欄為正面、第二欄為背面，並勾選「允許在欄位中使用 HTML」。</p>'
        f"{mode_bar()}"
        '<div id="ex-review-list" class="ex-review-list"><p class="ex-pending">目前沒有錯題，或瀏覽器停用了 JavaScript。</p></div>'
    )
    title = "皮膚科專科考試錯題本"
    desc = "皮膚科專科醫師考試讀書筆記的錯題本：集中重練作答模式答錯的考題，並可匯出 Anki 卡片。"
    return page(shell, path="/exam/review", title=f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=title, crumbs=[("錯題本", "/exam/review")],
                jsonld_type="WebPage", body=body, page_kind="review", card=card)


# ---------------------------------------------------------------- exam information
# /exam/info: the society's announcements in one place (author request
# 2026-11-18). Every fact below was read from derma.org.tw on 2026-11-18;
# re-check the linked pages when the society posts a new year's announcement.
DERMA_SPECIALIST = "https://www.derma.org.tw/specialist/index.php?id="


def _ext(url: str, label: str) -> str:
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>'


def info_page(shell, card) -> str:
    if is_en():
        return info_page_en(shell, card)
    src = lambda n, label: _ext(f"{DERMA_SPECIALIST}{n}", label)  # noqa: E731
    years = "".join(f'<a href="/exam/year-{y}">{y}</a>{"、" if y < 115 else ""}' for y in range(101, 116))
    body = (
        '<p class="ex-kicker">考試資訊</p>'
        '<h1 class="ex-h1">皮膚科專科醫師甄審考試資訊</h1>'
        '<p class="ex-lead">116 年考試日期、報考資格、考試形式與及格標準，整理自'
        f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "臺灣皮膚科醫學會")}專科甄審公告。</p>'

        '<h2 class="ex-h2" id="dates">116 年度考試日期</h2>'
        '<table class="ex-table"><thead><tr><th scope="col">項目</th><th scope="col">日期與時間</th>'
        '<th scope="col">地點</th></tr></thead><tbody>'
        '<tr><td>筆試</td><td>116 年 8 月 22 日（日）上午</td><td>待定</td></tr>'
        '<tr><td>口試</td><td>116 年 8 月 22 日（日）下午</td><td>待定</td></tr>'
        '<tr><td>報名</td><td>日期與方式待定</td><td>—</td></tr>'
        '</tbody></table>'
        f'<p class="ex-meta">來源：{src(14, "116年度皮膚科專科醫師甄審")}。'
        '甄審原則規定報名、考試日期與地點於考前三個月公告。</p>'
        '<p class="ex-meta">參考上一年：115 年度報名期間為 115 年 7 月 15 日至 8 月 5 日，以書面掛號郵寄、郵戳為憑；'
        '筆試 8 月 23 日（日）上午 8–12 時、口試同日下午 1–6 時，地點在臺大醫學院'
        f'（{src(13, "115年度皮膚科專科醫師甄審")}）。</p>'

        '<h2 class="ex-h2" id="eligibility">報考資格</h2>'
        '<ul class="ex-list">'
        '<li>在國內皮膚科專科醫師訓練醫院完成訓練並取得證明：108 年 7 月 31 日以前開始訓練者至少 3 年 6 個月；'
        '108 年 8 月 1 日起開始訓練者至少 4 年。</li>'
        '<li>持有經學會認可的外國皮膚科專科醫師證書（可免筆試）。</li>'
        '<li>曾具皮膚科專科醫師資格而喪失者。</li>'
        '<li>前兩年內筆試及格、口試未通過者。</li>'
        '</ul>'
        '<p class="ex-meta">訓練年資計算至口試當日；中斷超過五年須重新訓練。因服役、產假或法令規定，'
        '最多可提前四個月報考，但須在發證前補足。'
        f'詳見{src(1, "皮膚科專科醫師甄審原則")}（115 年 10 月 12 日修正）。</p>'

        '<h2 class="ex-h2" id="format">考試形式</h2>'
        '<ul class="ex-list">'
        '<li><strong>筆試</strong>：選擇題＋實務測驗（跑檯），中文命題、專有名詞可用英文。</li>'
        '<li><strong>實務測驗</strong>：顯微鏡玻片的出題範圍為學會公布的 626 項疾病；'
        '黴菌題只出在實務測驗，以單選題呈現，範圍為住院醫師訓練核心真菌教學目錄 40 株。</li>'
        '<li><strong>口試</strong>：由至少五位口試委員進行，範圍與筆試相同。</li>'
        '</ul>'
        f'<p class="ex-meta">來源：{src(1, "皮膚科專科醫師甄審原則")}第三、四點（筆試與口試）、'
        f'{src(8, "甄審筆試出題參考範圍")}（玻片 626 項疾病與核心真菌 40 株）。</p>'

        '<h2 class="ex-h2" id="passing">及格標準</h2>'
        '<ul class="ex-list">'
        '<li>筆試：選擇題須達 60 分，且選擇題與實務測驗平均須達 60 分（百分制）。</li>'
        '<li>口試：各口試委員評分平均須達 60 分。</li>'
        '<li>筆試與口試都通過才算及格。所有考生都可參加口試，但筆試未通過者口試成績不保留；'
        '口試未通過者，筆試及格成績保留兩年。</li>'
        '<li>論文加分最多 10 分，加在筆試選擇題與實務測驗的平均分數：SCI／SCIE 期刊第一作者每篇 1 分；'
        'Dermatologica Sinica 原著 3 分、綜論 2 分、短篇報告或通訊 1 分。限單一第一作者，以接受日期為準。</li>'
        '</ul>'
        f'<p class="ex-meta">來源：{src(1, "皮膚科專科醫師甄審原則")}第三、五點。</p>'

        '<h2 class="ex-h2" id="past">歷屆考題</h2>'
        '<p class="ex-meta">學會在'
        f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "歷屆考題公告")}'
        '公開歷年選擇題、實務測驗與標準答案。本站把 101–115 年選擇題整理成可作答的考古卷，每題附詳解：'
        f'{years} 年；也可以<a href="/exam/practice">自選年份或隨機出題</a>。</p>'

    )
    title = "皮膚科專科醫師甄審考試資訊｜116 年考試日期、資格與及格標準"
    desc = ("皮膚科專科醫師甄審 116 年筆試與口試日期、報考資格、考試形式（選擇題、實務測驗、口試）、"
            "及格標準與論文加分，整理自臺灣皮膚科醫學會公告。")
    return page(shell, path="/exam/info", title=f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title="皮膚科專科醫師甄審考試資訊", crumbs=[("考試資訊", "/exam/info")],
                jsonld_type="WebPage", body=body, page_kind="info", card=card)


def info_page_en(shell, card) -> str:
    """English /en/exam/info: the same facts as info_page(); the linked announcements stay Chinese."""
    src = lambda n, label: _ext(f"{DERMA_SPECIALIST}{n}", label)  # noqa: E731
    zh_link = '<span lang="zh-Hant">{}</span>'.format
    years = ", ".join(f'<a href="{ep(f"/exam/year-{y}")}">{y}</a>' for y in range(101, 116))
    body = (
        '<p class="ex-kicker">Exam information</p>'
        '<h1 class="ex-h1">Taiwan Dermatology Board Certification Exam: Information</h1>'
        '<p class="ex-lead">Exam dates for ROC year 116 (2027), eligibility, exam format and pass marks, summarised from the '
        f'board certification announcements of the {_ext("https://www.derma.org.tw/specialist/download.php?id=9", "Taiwanese Dermatological Association")} '
        '(in Chinese).</p>'

        '<h2 class="ex-h2" id="dates">Exam dates, ROC year 116 (2027)</h2>'
        '<table class="ex-table"><thead><tr><th scope="col">Item</th><th scope="col">Date and time</th>'
        '<th scope="col">Venue</th></tr></thead><tbody>'
        '<tr><td>Written exam</td><td>Sunday 22 August 2027, morning</td><td>To be announced</td></tr>'
        '<tr><td>Oral exam</td><td>Sunday 22 August 2027, afternoon</td><td>To be announced</td></tr>'
        '<tr><td>Registration</td><td>Dates and method to be announced</td><td>—</td></tr>'
        '</tbody></table>'
        f'<p class="ex-meta">Source: {src(14, zh_link("116年度皮膚科專科醫師甄審"))}. '
        'The certification rules require registration, exam dates and venue to be announced three months before the exam.</p>'
        '<p class="ex-meta">For reference, the previous year (ROC 115, 2026): registration ran from 15 July to 5 August 2026 '
        'by registered post (postmark date counts); the written exam was on Sunday 23 August, 8 am to 12 noon, and the oral '
        'exam the same afternoon, 1 to 6 pm, at the National Taiwan University College of Medicine '
        f'({src(13, zh_link("115年度皮膚科專科醫師甄審"))}).</p>'

        '<h2 class="ex-h2" id="eligibility">Eligibility</h2>'
        '<ul class="ex-list">'
        '<li>Completed training at a dermatology residency training hospital in Taiwan, with a certificate: at least '
        '3 years 6 months for training started on or before 31 July 2019; at least 4 years for training started on or after 1 August 2019.</li>'
        '<li>Holders of a foreign dermatology specialist certificate recognised by the association (the written exam may be waived).</li>'
        '<li>Those who previously held dermatology specialist status and lost it.</li>'
        '<li>Those who passed the written exam within the previous two years but failed the oral exam.</li>'
        '</ul>'
        '<p class="ex-meta">Training time counts up to the day of the oral exam; a break of more than five years requires '
        'retraining. For military service, maternity leave or statutory reasons, candidates may sit the exam up to four '
        'months early but must make up the time before the certificate is issued. '
        f'See the {src(1, zh_link("皮膚科專科醫師甄審原則"))} (certification rules, amended 12 October 2026).</p>'

        '<h2 class="ex-h2" id="format">Exam format</h2>'
        '<ul class="ex-list">'
        '<li><strong>Written exam</strong>: multiple-choice questions plus a practical test (station rotation); '
        'questions are written in Chinese and technical terms may be in English.</li>'
        '<li><strong>Practical test</strong>: microscope slides are drawn from the 626 diseases listed by the association; '
        'fungus questions appear only in the practical test, as single-answer questions, drawn from the 40 strains of the '
        'core fungal teaching list for residents.</li>'
        '<li><strong>Oral exam</strong>: conducted by at least five examiners, covering the same scope as the written exam.</li>'
        '</ul>'
        f'<p class="ex-meta">Sources: {src(1, zh_link("皮膚科專科醫師甄審原則"))}, points 3 and 4 (written and oral exams); '
        f'{src(8, zh_link("甄審筆試出題參考範圍"))} (the 626 slide diseases and 40 core fungi).</p>'

        '<h2 class="ex-h2" id="passing">Pass marks</h2>'
        '<ul class="ex-list">'
        '<li>Written exam: at least 60 in the multiple-choice part, and an average of at least 60 across the multiple-choice '
        'part and the practical test (out of 100).</li>'
        '<li>Oral exam: the examiners\' average score must be at least 60.</li>'
        '<li>Passing requires both the written and the oral exam. All candidates may sit the oral exam, but the oral score is '
        'not kept for those who fail the written exam; for those who fail the oral exam, a written pass is kept for two years.</li>'
        '<li>Publications add up to 10 points to the average of the multiple-choice part and the practical test: 1 point per '
        'first-author paper in an SCI/SCIE journal; in Dermatologica Sinica, 3 points for an original article, 2 for a review, '
        '1 for a short report or correspondence. Sole first authorship only; the acceptance date counts.</li>'
        '</ul>'
        f'<p class="ex-meta">Source: {src(1, zh_link("皮膚科專科醫師甄審原則"))}, points 3 and 5.</p>'

        '<h2 class="ex-h2" id="past">Past exam papers</h2>'
        '<p class="ex-meta">The association publishes past multiple-choice questions, practical tests and answer keys in its '
        f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "past exam announcements")}. '
        'This site turns the ROC year 101–115 multiple-choice questions into answerable past papers, each question with an '
        f'explanation: years {years}; or <a href="{ep("/exam/practice")}">choose years or random questions</a>.</p>'
    )
    title = "Taiwan Dermatology Board Exam Information: 2027 Dates, Eligibility and Pass Marks"
    desc = ("Taiwan dermatology board certification exam for ROC year 116 (2027): written and oral exam dates, eligibility, "
            "format (multiple choice, practical test, oral exam), pass marks and publication points, summarised from the "
            "Taiwanese Dermatological Association announcements.")
    return page(shell, path="/exam/info", title=suffixed(title),
                description=desc, og_title="Taiwan Dermatology Board Exam Information",
                crumbs=[("Exam information", "/exam/info")],
                jsonld_type="WebPage", body=body, page_kind="info", card=card)


# ---------------------------------------------------------------- practical exam (實物測驗)
# /exam/slides (author request 2026-12-01, step 1 of the 實物測驗 plan): which
# diagnoses the 101–115 practical exams asked, mapped onto the society's
# 626-item slide list. data/exam/slides.json is hand-curated from the official
# answer keys (only the full-credit diagnosis counts; differential lists,
# partial-credit answers and sub-question associations do not). Question text
# and scoring rubrics are deliberately not published.
SLIDES_PATH = DATA / "slides.json"
SLIDE_YEARS = range(101, 116)
SLIDE_TYPES = ("slide", "culture", "photo")
# Rows of the 626 list that name the same entity under different wording.
SLIDE_SAME = ({126, 607}, {36, 388})


def slide_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower().replace("'s", "")).strip()


def load_slides() -> dict | None:
    if not SLIDES_PATH.exists():
        return None
    data = json.loads(SLIDES_PATH.read_text(encoding="utf-8"))
    lst, qs = data["list"], data["questions"]
    errors = []
    if [it["id"] for it in lst] != list(range(1, 627)):
        errors.append("list must hold ids 1–626 in order")
    per_year = Counter(q["y"] for q in qs)
    for y in SLIDE_YEARS:
        want = 25 if y <= 105 else 40
        if per_year.get(y) != want:
            errors.append(f"{y}: {per_year.get(y)} questions, expected {want}")
        if sorted(q["n"] for q in qs if q["y"] == y) != list(range(1, want + 1)):
            errors.append(f"{y}: question numbers are not 1–{want}")
    if set(per_year) - set(SLIDE_YEARS):
        errors.append(f"unknown years {sorted(set(per_year) - set(SLIDE_YEARS))}")
    for q in qs:
        where = f"{q.get('y')}-{q.get('n')}"
        if q.get("type") not in SLIDE_TYPES:
            errors.append(f"{where}: unknown type {q.get('type')}")
        block = data["_meta"]["slide_block"].get(str(q["y"]))
        if q["type"] == "slide" and not (block and q["n"] <= block):
            errors.append(f"{where}: slide question outside the year's slide block")
        if q["type"] == "photo" and block and q["n"] <= block:
            errors.append(f"{where}: photo question inside the year's slide block")
        for dx in q["dx"]:
            if any(not isinstance(dx.get(k), str) for k in ("variant", "also", "note")):
                errors.append(f"{where}: variant, also and note must be strings")
            if not dx.get("name") or dx["name"] != dx["name"].strip():
                errors.append(f"{where}: empty or padded diagnosis name")
            bad = [i for i in dx["ids"] if not 1 <= i <= 626]
            if bad or len(set(dx["ids"])) != len(dx["ids"]):
                errors.append(f"{where}: invalid list ids {dx['ids']}")
            if q["type"] == "culture" and dx["ids"]:
                errors.append(f"{where}: a culture slide is not on the 626 histology list")
    if errors:
        raise SystemExit("slides.json is invalid:\n  " + "\n  ".join(errors))
    # Same entity listed in several chapters: a hit marks every one of them.
    groups: dict[str, set[int]] = defaultdict(set)
    for it in lst:
        groups[slide_key(it["name"])].add(it["id"])
    same = {it["id"]: set(groups[slide_key(it["name"])]) for it in lst}
    for ids in SLIDE_SAME:
        for i in ids:
            same[i] |= ids
    data["same"] = same
    return data


SLIDE_CARDS_PATH = DATA / "slide_cards.json"
# Study-card fields in display order; the first five are required.
CARD_FIELDS = (("low", "低倍"), ("high", "高倍"), ("stains", "特殊染色／IHC"),
               ("ddx", "長得像、怎麼分"), ("assoc", "課本關聯"), ("forms", "考過的型別"))
CARD_LINKS = {"PathologyOutlines": "https://www.pathologyoutlines.com/topic/",
              "DermNet": "https://dermnetnz.org/topics/",
              # Dermatopathology for Residents (book 51): free account, readers must sign in.
              "PathPresenter": "https://publications.pathpresenter.net/#/book-diagnosis/51/"}
CARD_LINK_NOTE = {"PathPresenter": "（需登入）"}
CARD_NONE = "課本未提及"
CARD_FIELDS_EN = {"low": "Low power", "high": "High power", "stains": "Special stains / IHC",
                  "ddx": "Look-alikes and how to tell them apart", "assoc": "Textbook associations",
                  "forms": "Forms tested"}
CARD_NONE_EN = "Not mentioned in the textbook"
# The few Chinese notes in slides.json (answer-key remarks), for the English page.
SLIDE_NOTE_EN = {
    "anti-TNF 治療後": "after anti-TNF therapy",
    "tumor stage 或 large cell transformation": "tumor stage or large cell transformation",
    "皮膚病灶為 pilar leiomyoma；第二小題：renal cell carcinoma":
        "skin lesion: pilar leiomyoma; sub-question 2: renal cell carcinoma",
    "皮膚鏡": "dermoscopy",
    "皮膚鏡配對題": "dermoscopy matching question",
    "皮膚鏡（starburst pattern）": "dermoscopy (starburst pattern)",
    "第二小題：CD8+": "sub-question 2: CD8+",
    "第二小題：Melkersson-Rosenthal syndrome": "sub-question 2: Melkersson-Rosenthal syndrome",
    "第二小題：Mycobacterium marinum": "sub-question 2: Mycobacterium marinum",
    "第二小題：plasmacytosis": "sub-question 2: plasmacytosis",
    "考 Hurley 分期（stage 3）": "asks the Hurley stage (stage 3)",
    "考分期（stage IIB）": "asks the stage (stage IIB)",
}


def is_card_none(text: str) -> bool:
    return text in (CARD_NONE, CARD_NONE_EN)


def slide_note(text: str) -> str:
    return SLIDE_NOTE_EN.get(text, text) if is_en() else text


def card_slug(name: str) -> str:
    return slide_key(name).replace(" ", "-")


def card_text(text: str) -> str:
    """Escape a bullet, then restore the only markup cards may use: <em> and <b>."""
    return re.sub(r"&lt;(/?)(em|b)&gt;", r"<\1\2>", esc(text))


def load_slide_cards(slides: dict | None, qids: set[str]) -> dict[str, dict]:
    """data/exam/slide_cards.json: one study card per slide diagnosis, keyed by its name."""
    if slides is None or not SLIDE_CARDS_PATH.exists():
        return {}
    cards = json.loads(SLIDE_CARDS_PATH.read_text(encoding="utf-8"))["cards"]
    names = {dx["name"] for q in slides["questions"] if q["type"] == "slide" for dx in q["dx"]}
    out: dict[str, dict] = {}
    errors = []
    for c in cards:
        name = c.get("name", "")
        if name not in names:
            errors.append(f"{name!r}: not a slide diagnosis in slides.json")
        if name in out:
            errors.append(f"{name!r}: duplicate card")
        if not isinstance(c.get("zh"), str) or not c["zh"].strip():
            errors.append(f"{name!r}: missing zh name")
        for i, (field, _) in enumerate(CARD_FIELDS):
            bullets = c.get(field, [] if i >= 5 else None)
            if not isinstance(bullets, list) or (i < 5 and not bullets):
                errors.append(f"{name!r}: {field} must be a non-empty list")
                continue
            for b in bullets:
                text, refs = b.get("t"), b.get("refs")
                if not isinstance(text, str) or not text.strip() or not isinstance(refs, list):
                    errors.append(f"{name!r}: {field} bullet needs text and refs")
                    continue
                # "<1 cm" and ">6 個月" are fine (escaped on output); any other tag is not.
                if re.search(r"<\s*/?\s*[A-Za-z!?]", re.sub(r"</?(em|b)>", "", text)):
                    errors.append(f"{name!r}: {field} uses markup other than <em>/<b>: {text[:40]}")
                # 課本未提及 marks a whole field McKee does not cover, so it stands alone and cites nothing.
                if text == CARD_NONE and (refs or len(bullets) > 1):
                    errors.append(f"{name!r}: {field}: {CARD_NONE} must be the field's only bullet, without refs")
                elif not refs and text != CARD_NONE:
                    errors.append(f"{name!r}: {field} bullet has no McKee page: {text[:40]}")
                if any(not (isinstance(r, list) and len(r) == 2 and r[0] == "M"
                            and isinstance(r[1], str) and r[1].isdigit()) for r in refs):
                    errors.append(f"{name!r}: {field} refs must be [\"M\", \"<page>\"]")
        for m in c.get("mcq", []):
            if m.get("id") not in qids or not str(m.get("topic", "")).strip():
                errors.append(f"{name!r}: unknown MCQ {m.get('id')} or empty topic")
        for link in c.get("links", []):
            prefix = CARD_LINKS.get(link.get("site"))
            if not prefix or not str(link.get("url", "")).startswith(prefix):
                errors.append(f"{name!r}: link must be a PathologyOutlines or DermNet topic page: {link}")
        out[name] = c
    slugs = Counter(card_slug(n) for n in out)
    errors += [f"{s!r}: two cards share one anchor" for s, k in slugs.items() if k > 1]
    if errors:
        raise SystemExit("slide_cards.json is invalid:\n  " + "\n  ".join(errors))
    return out


# A bold name in 長得像、怎麼分 links to that diagnosis's own card when the names match
# exactly (after slide_key) or through this list of other names for the same entity.
# Subtypes and umbrella terms never link (e.g. "Granuloma annulare（interstitial）").
CARD_ALIASES = {
    "grover disease": "Transient acantholytic dermatosis (Grover's disease)",
    "bullous sle": "Bullous systemic lupus erythematosus",
    "eba": "Epidermolysis bullosa acquisita",
    "chondrodermatitis nodularis helicis": "Chondrodermatitis nodularis chronica helicis",
    "sweet syndrome": "Acute febrile neutrophilic dermatosis",
    "dfsp": "Dermatofibrosarcoma protuberans",
    "lupus erythematosus panniculitis": "Lupus erythematosus profundus",
    "hobnail targetoid hemosiderotic hemangioma": "Hobnail hemangioma",
    "myofibroma": "Myofibroma and myofibromatosis",
}
CARD_BOLD = re.compile(r"<b>(.*?)</b>")


def card_targets(cards: dict[str, dict]) -> dict[str, str]:
    targets = {slide_key(n): n for n in cards}
    for alias, name in CARD_ALIASES.items():
        if name not in cards:
            raise SystemExit(f"CARD_ALIASES: {alias!r} points to {name!r}, which has no card")
        targets[alias] = name
    return targets


def bold_target(inner: str, targets: dict[str, str]) -> str | None:
    return targets.get(slide_key(html.unescape(re.sub(r"<[^>]+>", "", inner))))


def card_backrefs(cards: dict[str, dict], targets: dict[str, str]) -> dict[str, list[str]]:
    """For each card, the other cards whose 長得像、怎麼分 field names it."""
    back: dict[str, set[str]] = defaultdict(set)
    for name, c in cards.items():
        for b in c.get("ddx", []):
            for inner in CARD_BOLD.findall(b["t"]):
                target = bold_target(inner, targets)
                if target and target != name:
                    back[target].add(name)
    return {n: sorted(s, key=str.lower) for n, s in back.items()}


def card_link(name: str, label: str, anchor: str = "card") -> str:
    """A link that opens a study card. Inside a card (fetched JSON) it points at the card row
    exam.js creates; on the static page ("dx") at the diagnosis row, so the anchor exists."""
    slug = card_slug(name)
    return f'<a class="sl-xref" href="#{anchor}-{slug}" data-card="{slug}">{label}</a>'


def slide_card_html(c: dict, targets: dict[str, str] | None = None,
                    backrefs: dict[str, list[str]] | None = None) -> str:
    def refs(rs: list) -> str:
        return f' <span class="sl-ref">McKee 5e p.{", ".join(p for _, p in rs)}</span>' if rs else ""

    def link_ddx(text: str) -> str:
        def sub(m: re.Match) -> str:
            target = bold_target(m.group(1), targets or {})
            return (f"<b>{card_link(target, m.group(1))}</b>" if target and target != c["name"]
                    else m.group(0))
        return CARD_BOLD.sub(sub, text)
    rows = []
    # English page, card translation pending: its Chinese bullets, marked.
    pending = is_en() and c["name"] in EN_PENDING["slide_cards"]
    if pending:
        rows.append(EN_PENDING_NOTE)
    for field, label in CARD_FIELDS:
        if c.get(field):
            lis = "".join(f"<li>{link_ddx(card_text(b['t'])) if field == 'ddx' else card_text(b['t'])}"
                          f"{refs(b['refs'])}</li>" for b in c[field])
            extra = ""
            if field == "ddx" and (backrefs or {}).get(c["name"]):
                extra = ('<p class="sl-backref">' + T("也把本病列為鑑別的重點卡：", "Cards that list this as a look-alike: ")
                         + T("、", ", ").join(card_link(n, esc(n)) for n in backrefs[c["name"]]) + "</p>")
            rows.append(f'<div class="sl-card-f"><h4>{T(label, CARD_FIELDS_EN[field])}</h4><ul>{lis}</ul>{extra}</div>')
    if c.get("mcq"):
        lis = "".join(f'<li><a href="{ep("/exam/year-" + m["id"].split("-")[0])}#q-{m["id"]}">{m["id"]}</a> '
                      f'{esc(m["topic"])}</li>' for m in sorted(c["mcq"], key=lambda m: m["id"]))
        rows.append(f'<div class="sl-card-f"><h4>{T("選擇題也考過", "Also asked in multiple-choice questions")}</h4>'
                    f'<ul>{lis}</ul></div>')
    pages = sorted({int(p) for field, _ in CARD_FIELDS for b in c.get(field, []) for _, p in b["refs"]})
    links = " · ".join(_ext(esc(link["url"]), esc(link["site"]))
                       + (CARD_LINK_NOTE.get(link["site"], "") if not is_en()
                          else " (sign-in required)" if link["site"] in CARD_LINK_NOTE else "")
                       for link in c.get("links", []))
    zh = "" if is_en() else f' <span>{esc(c["zh"])}</span>'
    html = (f'<div class="sl-card"><p class="sl-card-h">{esc(c["name"])}{zh}</p>'
            f'{"".join(rows)}<p class="sl-card-foot">'
            + (f'<span>{T("看圖：", "Images: ")}{links}</span>' if links else "")
            + f'<span class="sl-card-src">{T("依 McKee 5e 整理：p.", "From McKee 5e: p.")}{", ".join(map(str, pages))}</span></p></div>')
    # Pending card: every Chinese text run (bullets, MCQ topics) gets lang="zh-Hant".
    return zh_spans(html) if pending else html


# 自我測驗 on /exam/slides shows a card's 低倍/高倍 (and, as a hint, 特殊染色／IHC) with the
# diagnosis hidden: its name, the parts of a combined name, its Chinese name, other names
# for it and its initials are replaced by QUIZ_MASK.
QUIZ_MASK = "＿＿"
QUIZ_FIELDS = ("low", "high", "stains")
QUIZ_SKIP_WORDS = {"and", "of", "the"}
# Words in a card's own text that give its diagnosis away: the organism, a shortened or
# adjective form of the name, or one half of a combined name.
QUIZ_EXTRA = {
    "Actinomycosis": ["Actinomyces"],
    "Candidiasis": ["Candida"],
    "Cryptococcosis": ["cryptococcal", "Cryptococcus"],
    "Cytomegalovirus infection": ["cytomegalovirus", "CMV"],
    "Desmoplastic trichilemmoma": ["trichilemmoma"],
    "Eccrine porocarcinoma": ["porocarcinoma"],
    "Epithelioid angiosarcoma": ["angiosarcoma"],
    "Exogenous ochronosis": ["ochronosis", "ochronotic"],
    "Glomeruloid hemangioma": ["glomeruloid"],
    "Glomus tumor": ["glomus"],
    "Gout": ["gouty"],
    "Hand, foot and mouth disease": ["coxsackievirus", "coxsackie"],
    "Leprosy": ["lepromatous", "leprae", "lepra"],
    "Mastocytosis": ["mastocytoma"],
    "Molluscum contagiosum": ["molluscum"],
    "Mpox": ["monkeypox"],
    "Mycetoma": ["eumycetoma", "actinomycetoma", "eumycetic", "actinomycetic", "mycetomatis"],
    "Mycosis fungoides": ["mycosis"],
    "Myofibroma and myofibromatosis": ["myofibroma", "myofibromatosis"],
    "Nodular fasciitis": ["fasciitis"],
    "Pemphigus vegetans": ["pemphigus"],
    "Penicilliosis": ["Penicillium", "Talaromyces"],
    "Phaeohyphomycosis": ["Exophiala"],
    "Protothecosis": ["Prototheca"],
    "Radiation dermatitis": ["radiation"],
    "Rheumatoid nodule": ["rheumatoid"],
    "Scabies": ["Sarcoptes"],
    "Stasis dermatitis and acroangiodermatitis": ["stasis", "acroangiodermatitis"],
    "Syphilis": ["T. pallidum", "Treponema", "syphilitic", "chancre"],
    "Transient acantholytic dermatosis (Grover's disease)": ["Grover"],
    "Varicella and herpes zoster": ["varicella", "herpes zoster", "zoster", "VZV"],
    "Zygomycosis": ["mucormycosis", "zygomycete", "Mucor", "Rhizopus", "Absidia", "Lichtheimia"],
}


def quiz_zh_parts(zh: str) -> set[str]:
    return {z.strip() for z in [zh, *re.split(r"[（）]", zh)] if len(z.strip()) >= 2}


def quiz_patterns(name: str, zh: str) -> list[re.Pattern]:
    terms = {name, *(p for p in re.split(r"[/()]", name) if len(p.strip()) >= 4)}
    terms |= {alias for alias, target in CARD_ALIASES.items() if target == name}
    terms |= set(QUIZ_EXTRA.get(name, []))
    pats = []
    # Longest first, so "herpes zoster" is masked whole before "zoster" (and the output is stable).
    for term in sorted(terms, key=lambda t: (-len(t), t)):
        words = [w for w in re.split(r"[^A-Za-z0-9]+", term.replace("'s", "")) if w]
        if words:
            body = r"(?:'s)?[\s\-.]*".join(map(re.escape, words))
            pats.append(re.compile(rf"(?<![A-Za-z]){body}(?:'s|e?s)?(?![A-Za-z])", re.I))
    words = [w for w in re.split(r"[^A-Za-z]+", name.replace("'s", ""))
             if w and w.lower() not in QUIZ_SKIP_WORDS]
    initials = "".join(w[0] for w in words).upper()
    if len(initials) >= 2:
        pats.append(re.compile(rf"(?<![A-Za-z]){initials}s?(?![A-Za-z])"))
    # The Chinese name, and each part of it around full-width brackets (often another name).
    # A Latin part (AL, PEODDN, inverted type A nevus) only matches as whole words.
    for z in sorted(quiz_zh_parts(zh), key=lambda t: (-len(t), t)):
        latin = re.fullmatch(r"[A-Za-z0-9 .\-]+", z)
        pats.append(re.compile(rf"(?<![A-Za-z]){re.escape(z)}(?![A-Za-z])" if latin else re.escape(z), re.I))
    return pats


def quiz_mask(text: str, pats: list[re.Pattern]) -> str:
    """Mask the diagnosis in a card bullet, outside its <b>/<em> tags."""
    parts = re.split(r"(</?(?:b|em)>)", text)
    for i in range(0, len(parts), 2):
        for p in pats:
            parts[i] = p.sub(QUIZ_MASK, parts[i])
    return "".join(parts)


def slide_quiz(cards: dict[str, dict], meta: dict[str, tuple[str, int]]) -> list[dict]:
    """One entry per card: masked fields, its 626-list chapter group, years asked and MCQ ids."""
    unknown = set(QUIZ_EXTRA) - set(cards)
    if unknown:
        raise SystemExit(f"QUIZ_EXTRA names cards that do not exist: {sorted(unknown)}")
    out = []
    for name, c in sorted(cards.items(), key=lambda kv: kv[0].lower()):
        pats = quiz_patterns(name, c["zh"])
        g, years = meta[name]
        entry = {"s": card_slug(name), "name": name, "zh": T(c["zh"], ""), "g": g, "n": years,
                 "mcq": sorted(m["id"] for m in c.get("mcq", []))}
        if is_en() and name in EN_PENDING["slide_cards"]:
            entry["pending"] = True
        for field in QUIZ_FIELDS:
            entry[field] = [card_text(quiz_mask(b["t"], pats)) for b in c[field] if not is_card_none(b["t"])]
        out.append(entry)
    return out


def hit_label(q: dict) -> str:
    return f"{q['y']}-{q['n']}"


def hit_tip(dx: dict) -> str:
    parts = []
    if dx.get("variant"):
        parts.append(T("答案寫法：", "Answer written as: ") + dx["variant"])
    if dx.get("also"):
        parts.append(T("也給滿分：", "Also full credit: ") + dx["also"])
    if dx.get("note"):
        parts.append(T("附註：", "Note: ") + slide_note(dx["note"]))
    return T("；", "; ").join(parts)


def slide_hits_html(hits: list[tuple[dict, dict]]) -> str:
    out = []
    for q, dx in sorted(hits, key=lambda h: (h[0]["y"], h[0]["n"])):
        tip = hit_tip(dx)
        title = f' title="{esc(tip)}"' if tip else ""
        out.append(f'<span class="sl-hit"{title}>{hit_label(q)}</span>')
    return "".join(out)


def per_hit(hits: list[tuple[dict, dict]], field: str) -> list[tuple[str, list[str]]]:
    """Each distinct value of a diagnosis field with the questions it belongs to."""
    seen: dict[str, list[str]] = {}
    for q, dx in sorted(hits, key=lambda h: (h[0]["y"], h[0]["n"])):
        if dx.get(field):
            seen.setdefault(dx[field], []).append(hit_label(q))
    return list(seen.items())


def slide_dx_meta(slides: dict) -> dict[str, tuple[str, int]]:
    """Each slide diagnosis's 626-list chapter group (as in the table's data-g) and years asked."""
    items = {it["id"]: it for it in slides["list"]}
    hits: dict[str, list] = defaultdict(list)
    for q in slides["questions"]:
        if q["type"] == "slide":
            for dx in q["dx"]:
                hits[dx["name"]].append((q, dx))
    out = {}
    for name, hs in hits.items():
        ids = sorted({j for _, dx in hs for i in dx["ids"] for j in slides["same"][i]},
                     key=lambda i: (items[i]["ch"], i))
        out[name] = (str(items[ids[0]]["ch"]) if ids else "off", len({q["y"] for q, _ in hs}))
    return out


def slide_dx_rows(groups: dict[str, list], items: dict[int, dict], same: dict[int, set],
                  cards: dict[str, dict] | None = None, zh_names: dict[str, str] | None = None) -> str:
    def by_years(kv):
        hits = kv[1]
        return (-len({q["y"] for q, _ in hits}), -len(hits), kv[0].lower())

    def list_ids(hits):
        return sorted({j for _, dx in hits for i in dx["ids"] for j in same[i]},
                      key=lambda i: (items[i]["ch"], i))

    def by_list(kv):
        # 626-list order: the diagnosis's first list item; off-list diagnoses last.
        ids = list_ids(kv[1])
        return (0, items[ids[0]]["ch"], ids[0], kv[0].lower()) if ids else (1, 0, 0, kv[0].lower())
    years_rank = {name: n for n, (name, _) in enumerate(sorted(groups.items(), key=by_years))}
    rows = []
    group = None
    ordered = sorted(groups.items(), key=by_list)
    sizes = Counter(str(items[list_ids(h)[0]]["ch"]) if list_ids(h) else "off" for _, h in ordered)
    for rank, (name, hits) in enumerate(ordered):
        years = len({q["y"] for q, _ in hits})
        ids = list_ids(hits)
        g = str(items[ids[0]]["ch"]) if ids else "off"
        if g != group:
            group = g
            label = (f'Ch.{g} {esc(items[ids[0]]["chapter"])}' if ids
                     else T("清單外（626 項清單沒有對應項目）", "Off-list (no matching item on the 626 list)"))
            rows.append(f'<tr class="sl-grp" data-g="{g}"><th scope="colgroup" colspan="2">'
                        f'<span class="sl-grp-t">{label}</span>'
                        f'<span class="ex-count">{T(f"{sizes[g]} 個", str(sizes[g]))}</span></th></tr>')
        listed = "".join(f'<span class="sl-item">Ch.{items[i]["ch"]} {esc(items[i]["name"])}</span>'
                         for i in ids) or f'<span class="sl-off">{T("清單外", "Off-list")}</span>'
        more = (f'<span class="sl-more"><span class="sl-k">{T("考過", "Tested")}</span>{slide_hits_html(hits)}'
                f'<span class="sl-k">{T("626 項", "626 list")}</span>{listed}')
        texts = []
        for field, label in (("variant", T("答案寫法", "Answer written as")), ("also", T("也給滿分", "Also full credit")),
                             ("note", T("附註", "Note"))):
            values = per_hit(hits, field)
            if values:
                if is_en():
                    shown = "; ".join(f"{slide_note(v)} ({', '.join(where)})" for v, where in values)
                    more += f'<span class="sl-sub">{label}: {esc(shown)}</span>'
                    texts += [slide_note(v) for v, _ in values]
                else:
                    shown = "；".join(f"{v}（{'、'.join(where)}）" for v, where in values)
                    more += f'<span class="sl-sub">{label}：{esc(shown)}</span>'
                    texts += [v for v, _ in values]
        more += "</span>"
        card = (cards or {}).get(name)
        # The Chinese name comes from the study card, also for photo rows that have no card button.
        zh_name = "" if is_en() else (zh_names or {}).get(name, "")
        zh = f'<span class="sl-zh">{esc(zh_name)}</span>' if zh_name else ""
        search = " ".join([name, *([zh_name] if zh_name else []), *texts, *(items[i]["name"] for i in ids)]).lower()
        # Buttons stay hidden until exam.js runs; without it the record shows in full.
        if card:
            # The card text sits in slide-cards.json and is fetched on the first click.
            btn = (f'<button type="button" class="sl-card-btn" data-card="{card_slug(name)}" '
                   f'aria-expanded="false" hidden>{T("重點卡", "Study card")}</button>')
        else:
            btn = f'<button type="button" class="sl-rec-btn" aria-expanded="false" hidden>{T("考試紀錄", "Exam record")}</button>'
        anchor = f' id="dx-{card_slug(name)}"' if card else ""
        rows.append(
            f'<tr{anchor} data-s="{esc(search)}" data-g="{g}" data-l="{rank}" data-y="{years_rank[name]}" data-n="{years}">'
            f'<th scope="row">{esc(name)}{zh}{btn}{more}</th>'
            f'<td class="ex-num">{years}</td></tr>')
    return "".join(rows)


def slide_dx_table(caption_id: str, groups: dict[str, list], items: dict[int, dict], same: dict[int, set],
                   cards: dict[str, dict] | None = None, cards_url: str = "",
                   zh_names: dict[str, str] | None = None) -> str:
    attr = f' data-cards="{esc(cards_url)}"' if cards and cards_url else ""
    if is_en():
        return (
            f'<label class="ex-check sl-sort" hidden>Sort <select class="ex-select" data-sl-sort="{caption_id}" '
            'aria-label="Diagnosis table order"><option value="list">By 626-list chapter</option>'
            '<option value="years">By number of years tested</option></select></label>'
            f'<div class="ex-table-wrap"><table class="ex-table sl-table sl-dx" id="{caption_id}-t" data-sort="list" aria-labelledby="{caption_id}"{attr}>'
            '<thead><tr><th scope="col">Diagnosis (open "Study card" or "Exam record" for the year–question numbers and the 626 list)</th>'
            '<th scope="col">Years tested</th></tr></thead>'
            f'<tbody>{slide_dx_rows(groups, items, same, cards, zh_names)}</tbody></table></div>')
    return (
        f'<label class="ex-check sl-sort" hidden>排序 <select class="ex-select" data-sl-sort="{caption_id}" '
        'aria-label="診斷表排序方式"><option value="list">依 626 項清單章節</option>'
        '<option value="years">依考過年數</option></select></label>'
        f'<div class="ex-table-wrap"><table class="ex-table sl-table sl-dx" id="{caption_id}-t" data-sort="list" aria-labelledby="{caption_id}"{attr}>'
        '<thead><tr><th scope="col">診斷（點「重點卡」或「考試紀錄」看考過的年–題與 626 項清單）</th>'
        '<th scope="col">考過年數</th></tr></thead>'
        f'<tbody>{slide_dx_rows(groups, items, same, cards, zh_names)}</tbody></table></div>')


def slide_quiz_section(slides: dict, cards: dict[str, dict], quiz_url: str) -> str:
    """自我測驗 tab: exam.js fetches slide-quiz.json and fills it; hidden without JS."""
    meta = slide_dx_meta(slides)
    per_group = Counter(meta[n][0] for n in cards)
    labels = {str(it["ch"]): it["chapter"] for it in slides["list"]}
    order = sorted(per_group, key=lambda g: (g == "off", int(g) if g != "off" else 0))
    options = "".join(
        f'<option value="{g}">'
        + (f"Ch.{g} {esc(labels[g])}" if g != "off" else T("清單外", "Off-list"))
        + T(f"（{per_group[g]} 張）", f" ({per_group[g]} cards)") + "</option>"
        for g in order)
    n_hy = sum(1 for n in cards if meta[n][1] >= 3)
    if is_en():
        return (
            f'<section aria-labelledby="sl-quiz-h" class="sl-quiz" data-sl-quiz="{esc(quiz_url)}" hidden>'
            '<h2 class="ex-h2" id="sl-quiz-h">Self-test: guess the diagnosis from the features</h2>'
            f'<p class="ex-meta">Random questions from {len(cards)} study cards: first read the low- and high-power features '
            f'(the diagnosis, other names, abbreviations and the Chinese name are masked as "{QUIZ_MASK}"), '
            'decide on a diagnosis, then press "Reveal answer"; if stuck, look at the special stain / IHC hint first. '
            'Answers are not recorded. The features come from the study cards, summarised from McKee 5e; page numbers are on the full card.</p>'
            '<div class="sl-quiz-opts">'
            '<label class="ex-check">Range <select class="ex-select" id="sl-quiz-g" aria-label="Self-test range">'
            f'<option value="">All ({len(cards)} cards)</option>{options}</select></label>'
            '<label class="ex-check"><input type="checkbox" id="sl-quiz-hy" aria-label="Only diagnoses tested in 3 or more years"> '
            f'Only diagnoses tested in 3 or more years ({n_hy} cards)</label>'
            '<button type="button" class="sl-quiz-start">Start</button></div>'
            '<p class="sl-quiz-status" role="status" aria-live="polite"></p>'
            '<div class="sl-quiz-q" hidden>'
            f'{EN_PENDING_NOTE.replace("<p ", "<p hidden ", 1)}'
            '<div class="sl-card-f"><h3>Low power</h3><ul data-f="low"></ul></div>'
            '<div class="sl-card-f"><h3>High power</h3><ul data-f="high"></ul></div>'
            '<div class="sl-card-f sl-quiz-hint" hidden><h3>Special stains / IHC</h3><ul data-f="stains"></ul></div>'
            '<div class="sl-quiz-ans" tabindex="-1" hidden><p class="sl-card-h"><span class="sl-quiz-name"></span> '
            '<span class="sl-quiz-zh"></span></p><p class="sl-quiz-meta"></p></div>'
            '<div class="ex-toolbar sl-quiz-bar">'
            '<button type="button" class="sl-quiz-hintbtn">Show stain hint</button>'
            '<button type="button" class="sl-quiz-reveal">Reveal answer</button>'
            '<button type="button" class="sl-quiz-next">Next</button></div></div></section>')
    return (
        f'<section aria-labelledby="sl-quiz-h" class="sl-quiz" data-sl-quiz="{esc(quiz_url)}" hidden>'
        '<h2 class="ex-h2" id="sl-quiz-h">自我測驗：看特徵猜診斷</h2>'
        f'<p class="ex-meta">從 {len(cards)} 張重點卡隨機抽題：先看低倍與高倍特徵（診斷名稱、別名、縮寫與中文名已遮成「{QUIZ_MASK}」），'
        '在心裡想好診斷再按「揭曉答案」；想不出來可先看特殊染色／IHC 提示。作答不會記錄。'
        '特徵文字取自重點卡，依 McKee 5e 整理，頁碼見完整重點卡。</p>'
        '<div class="sl-quiz-opts">'
        '<label class="ex-check">範圍 <select class="ex-select" id="sl-quiz-g" aria-label="自我測驗出題範圍">'
        f'<option value="">全部（{len(cards)} 張）</option>{options}</select></label>'
        '<label class="ex-check"><input type="checkbox" id="sl-quiz-hy" aria-label="只抽考過 3 年以上的診斷"> '
        f'只抽考過 3 年以上的診斷（{n_hy} 張）</label>'
        '<button type="button" class="sl-quiz-start">開始抽題</button></div>'
        '<p class="sl-quiz-status" role="status" aria-live="polite"></p>'
        '<div class="sl-quiz-q" hidden>'
        '<div class="sl-card-f"><h3>低倍</h3><ul data-f="low"></ul></div>'
        '<div class="sl-card-f"><h3>高倍</h3><ul data-f="high"></ul></div>'
        '<div class="sl-card-f sl-quiz-hint" hidden><h3>特殊染色／IHC</h3><ul data-f="stains"></ul></div>'
        '<div class="sl-quiz-ans" tabindex="-1" hidden><p class="sl-card-h"><span class="sl-quiz-name"></span> '
        '<span class="sl-quiz-zh"></span></p><p class="sl-quiz-meta"></p></div>'
        '<div class="ex-toolbar sl-quiz-bar">'
        '<button type="button" class="sl-quiz-hintbtn">看染色提示</button>'
        '<button type="button" class="sl-quiz-reveal">揭曉答案</button>'
        '<button type="button" class="sl-quiz-next">下一題</button></div></div></section>')


# 型態索引 and 比較表 on /exam/slides (data/exam/slide_patterns.json): low-power patterns with
# the card diagnoses McKee describes as typical for each, and look-alike cards side by side.
# Every statement cites McKee 5e. A statement copied from a card keeps "from": [name, field,
# index]; it must equal that bullet, or be a shortened copy whose "src" is the digest of the
# bullet it was checked against, so a later card edit forces the copy to be checked again.
SLIDE_PATTERNS_PATH = DATA / "slide_patterns.json"
PAT_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CMP_ROWS = ("低倍分布／位置", "表皮", "浸潤細胞／特徵細胞", "特徵物質或結構", "特殊染色／IHC／DIF", "最好用的鑑別點")
CMP_ROWS_EN = dict(zip(CMP_ROWS, ("Low-power distribution / location", "Epidermis", "Infiltrate / characteristic cells",
                                  "Characteristic material or structures", "Special stains / IHC / DIF",
                                  "Most useful distinguishing point")))


def bullet_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load_slide_patterns(cards: dict[str, dict]) -> dict:
    if not cards or not SLIDE_PATTERNS_PATH.exists():
        return {"patterns": [], "tables": []}
    data = json.loads(SLIDE_PATTERNS_PATH.read_text(encoding="utf-8"))
    errors: list[str] = []

    def stmt(s, where: str, may_be_none: bool = False) -> None:
        text, refs = (s or {}).get("t"), (s or {}).get("refs")
        if not isinstance(text, str) or not text.strip() or not isinstance(refs, list):
            errors.append(f"{where}: needs text and refs")
            return
        if re.search(r"<\s*/?\s*[A-Za-z!?]", re.sub(r"</?(em|b)>", "", text)):
            errors.append(f"{where}: markup other than <em>/<b>: {text[:40]}")
        if text == CARD_NONE:
            if refs or not may_be_none:
                errors.append(f"{where}: {CARD_NONE} only in a comparison cell, without refs")
            return
        if not refs or any(not (isinstance(r, list) and len(r) == 2 and r[0] == "M"
                                and isinstance(r[1], str) and r[1].isdigit()) for r in refs):
            errors.append(f"{where}: refs must be [\"M\", \"<page>\"] and not empty")
        src = s.get("from")
        if src is not None:
            try:
                name, field, i = src
                bullet = cards[name][field][i]
            except (KeyError, IndexError, TypeError, ValueError):
                errors.append(f"{where}: from {src!r} does not point to a card bullet")
                return
            # A shortened copy carries the digest of the bullet it was checked against: any later
            # edit of that bullet (even one that keeps the copied words, such as an added "不")
            # fails here until the copy is checked again.
            pieces = [p for p in re.split("[；，]", text) if p]
            if text != bullet["t"] and (any(p not in bullet["t"] for p in pieces)
                                        or s.get("src") != bullet_digest(bullet["t"])):
                errors.append(f"{where}: no longer matches card bullet {src!r}; check it again")
            if any(p not in bullet["refs"] for p in refs):
                errors.append(f"{where}: cites a page the card bullet {src!r} does not")

    seen: set[str] = set()
    for p in data.get("patterns", []):
        pid = p.get("id", "")
        if not PAT_ID.fullmatch(pid) or f"pat-{pid}" in seen:
            errors.append(f"pattern {pid!r}: bad or duplicate id")
        seen.add(f"pat-{pid}")
        if not str(p.get("name", "")).strip():
            errors.append(f"pattern {pid!r}: missing name")
        stmt(p.get("def"), f"pattern {pid} def")
        names = [m.get("name") for m in p.get("members", [])]
        if len(names) < 2 or len(set(names)) != len(names):
            errors.append(f"pattern {pid}: needs at least two distinct members")
        for m in p.get("members", []):
            if m.get("name") not in cards:
                errors.append(f"pattern {pid}: {m.get('name')!r} has no card")
            for field in ("why", "tell"):
                stmt(m.get(field), f"pattern {pid} {m.get('name')} {field}")
    for t in data.get("tables", []):
        tid = t.get("id", "")
        if not PAT_ID.fullmatch(tid) or f"cmp-{tid}" in seen:
            errors.append(f"table {tid!r}: bad or duplicate id")
        seen.add(f"cmp-{tid}")
        cols = t.get("cols", [])
        if not str(t.get("title", "")).strip() or len(cols) < 2 or len(set(cols)) != len(cols):
            errors.append(f"table {tid}: needs a title and at least two distinct columns")
        for c in cols:
            if c not in cards:
                errors.append(f"table {tid}: column {c!r} has no card")
        for r in t.get("rows", []):
            if r.get("label") not in CMP_ROWS:
                errors.append(f"table {tid}: unknown row {r.get('label')!r}")
            if len(r.get("cells", [])) != len(cols):
                errors.append(f"table {tid} {r.get('label')}: {len(cols)} cells expected")
            for c, cell in zip(cols, r.get("cells", [])):
                stmt(cell, f"table {tid} {r.get('label')} {c}", may_be_none=True)
        if [r.get("label") for r in t.get("rows", [])] != [x for x in CMP_ROWS if x in
                                                           {r.get("label") for r in t.get("rows", [])}]:
            errors.append(f"table {tid}: rows out of order or repeated")
    if errors:
        raise SystemExit("slide_patterns.json is invalid:\n  " + "\n  ".join(errors))
    return {"patterns": data.get("patterns", []), "tables": data.get("tables", [])}


def stmt_html(s: dict) -> str:
    if is_card_none(s["t"]):
        return f'<span class="sl-none">{T(CARD_NONE, CARD_NONE_EN)}</span>'
    pages = ", ".join(dict.fromkeys(p for _, p in s["refs"]))
    return f'{card_text(s["t"])} <span class="sl-ref">McKee 5e p.{pages}</span>'


def slide_patterns_section(patterns: list[dict], cards: dict[str, dict]) -> str:
    """型態索引 tab: static, so it also reads without JS."""
    def pend(key: str, html: str) -> str:
        return zh_spans(html) if is_en() and key in EN_PENDING["slide_patterns"] else html
    nav = "".join(pend("pattern:" + p["id"], f'<li><a href="#pat-{p["id"]}">{esc(p["name"])}</a>')
                  + f' <span class="ex-count">{len(p["members"])}</span></li>' for p in patterns)
    blocks = []
    for p in patterns:
        # English page, pattern translation pending: its Chinese text, marked; the
        # English headers and diagnosis names keep the page language.
        pending = is_en() and "pattern:" + p["id"] in EN_PENDING["slide_patterns"]
        rows = "".join(
            f'<tr><th scope="row">{card_link(m["name"], esc(m["name"]), "dx")}'
            + ("" if is_en() else f'<span class="sl-zh">{esc(cards[m["name"]]["zh"])}</span>')
            + f'</th><td>{stmt_html(m["why"])}</td><td>{stmt_html(m["tell"])}</td></tr>'
            for m in p["members"])
        head = (f'<h3 class="sl-pat-h3" id="pat-{p["id"]}">{esc(p["name"])}'
                f'<span class="ex-count">{T(str(len(p["members"])) + " 個", str(len(p["members"])))}</span></h3>')
        def_html = f'<p class="sl-pat-def">{stmt_html(p["def"])}</p>'
        if pending:
            head, def_html, rows = zh_spans(head) + EN_PENDING_NOTE, zh_spans(def_html), zh_spans(rows)
        blocks.append(
            head + def_html +
            '<div class="ex-table-wrap"><table class="ex-table sl-pat">'
            f'<thead><tr><th scope="col">{T("診斷", "Diagnosis")}</th><th scope="col">{T("為什麼算這個型態", "Why it fits this pattern")}</th>'
            f'<th scope="col">{T("和同型態其他病怎麼分", "How to tell it from the others in this pattern")}</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')
    n = len({m["name"] for p in patterns for m in p["members"]})
    if is_en():
        return (
            '<section aria-labelledby="sl-pat-h" class="sl-pat-sec">'
            '<h2 class="ex-h2" id="sl-pat-h">Pattern index: what you see first at low power</h2>'
            f'<p class="ex-meta">{len(patterns)} low-power patterns and {n} diagnoses with study cards. A pattern lists only '
            'the diagnoses whose McKee section describes it as common or typical; those that show it only in a few cases, '
            'in particular subtypes or "sometimes" are left out. Click a diagnosis to open its study card. '
            'Summarised from McKee 5e, with a page number on every statement.</p>'
            f'<ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')
    return (
        '<section aria-labelledby="sl-pat-h" class="sl-pat-sec">'
        '<h2 class="ex-h2" id="sl-pat-h">型態索引：低倍先看到什麼</h2>'
        f'<p class="ex-meta">{len(patterns)} 個低倍型態、{n} 個有重點卡的診斷。每個型態只列 McKee 在該病段落寫成常見或典型表現的診斷；'
        '只在少數病例、特定亞型或「有時」才出現的不列。點診斷名稱會打開它的重點卡。'
        '內容依 McKee 5e 整理，每句標頁碼。</p>'
        f'<ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')


def slide_compare_section(tables: list[dict]) -> str:
    """比較表 tab: look-alike cards side by side, one row per feature."""
    def pending(t: dict) -> bool:
        return is_en() and "table:" + t["id"] in EN_PENDING["slide_patterns"]
    nav = "".join((zh_spans if pending(t) else str)(f'<li><a href="#cmp-{t["id"]}">{esc(t["title"])}</a></li>')
                  for t in tables)
    blocks = []
    for t in tables:
        head = "".join(f'<th scope="col">{card_link(c, esc(c), "dx")}</th>' for c in t["cols"])
        rows = "".join(f'<tr><th scope="row">{esc(T(r["label"], CMP_ROWS_EN.get(r["label"], r["label"])))}</th>'
                       + "".join(f"<td>{stmt_html(cell)}</td>" for cell in r["cells"]) + "</tr>"
                       for r in t["rows"])
        title = f'<h3 class="sl-pat-h3" id="cmp-{t["id"]}">{esc(t["title"])}</h3>'
        if pending(t):
            title, rows = zh_spans(title) + EN_PENDING_NOTE, zh_spans(rows)
        blocks.append(
            title
            + f'<div class="ex-table-wrap sl-cmp-wrap"><table class="ex-table sl-cmp" data-cols="{len(t["cols"])}">'
            f'<thead><tr><th scope="col"><span class="ex-sr">{T("比較項目", "Feature")}</span></th>{head}</tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')
    if is_en():
        return (
            '<section aria-labelledby="sl-cmp-h" class="sl-pat-sec">'
            '<h2 class="ex-h2" id="sl-cmp-h">Comparison tables: look-alikes side by side</h2>'
            f'<p class="ex-meta">{len(tables)} groups of diagnoses often confused with each other, compared on the same '
            f'features; cells McKee does not cover say "{CARD_NONE_EN}". Click a diagnosis at the top of a column to open its '
            'study card. On phones the tables scroll sideways. Summarised from McKee 5e, with a page number in every cell.</p>'
            f'<ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')
    return (
        '<section aria-labelledby="sl-cmp-h" class="sl-pat-sec">'
        '<h2 class="ex-h2" id="sl-cmp-h">比較表：長得像的病並排看</h2>'
        f'<p class="ex-meta">{len(tables)} 組常被拿來鑑別的診斷，依同一組項目並排比較；McKee 沒寫的格子標「{CARD_NONE}」。'
        '點欄位上的診斷名稱會打開它的重點卡。手機上表格可左右滑動。內容依 McKee 5e 整理，每格標頁碼。</p>'
        f'<ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')


def slides_page(shell, slides: dict, card, cards: dict[str, dict] | None = None, cards_url: str = "",
                quiz_url: str = "", patterns: dict | None = None) -> str:
    if is_en():
        return slides_page_en(shell, slides, card, cards, cards_url, quiz_url, patterns)
    items = {it["id"]: it for it in slides["list"]}
    qs = slides["questions"]
    zh_names = {n: c["zh"] for n, c in (cards or {}).items()}
    pats = (patterns or {}).get("patterns", [])
    tabs = (patterns or {}).get("tables", [])
    by_type: dict[str, dict[str, list]] = {t: defaultdict(list) for t in SLIDE_TYPES}
    item_hits: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for q in qs:
        for dx in q["dx"]:
            by_type[q["type"]][dx["name"]].append((q, dx))
            marked = set()
            for i in dx["ids"]:
                marked |= slides["same"][i]
            for i in marked:
                item_hits[i][q["type"]].append((q, dx))
    n_slide = sum(1 for q in qs if q["type"] == "slide")
    n_culture = sum(1 for q in qs if q["type"] == "culture")
    n_photo = sum(1 for q in qs if q["type"] == "photo")
    tested_items = sum(1 for i in items if item_hits[i].get("slide"))
    photo_only = sum(1 for i in items if item_hits[i].get("photo") and not item_hits[i].get("slide"))
    off_list = sum(1 for name, hits in by_type["slide"].items() if not any(dx["ids"] for _, dx in hits))
    no_card = sum(1 for name in by_type["slide"] if name not in (cards or {}))
    no_dx = sum(1 for q in qs if not q["dx"])
    blocks = slides["_meta"]["slide_block"]

    chapters: dict[int, list[dict]] = defaultdict(list)
    for it in slides["list"]:
        chapters[it["ch"]].append(it)
    ch_html = []
    for ch, its in sorted(chapters.items()):
        rows = []
        done = 0
        for it in its:
            hits = item_hits.get(it["id"], {})
            s, p = hits.get("slide", []), hits.get("photo", [])
            done += bool(s)
            state = "slide" if s else ("photo" if p else "none")
            sub = f'<span class="sl-sub">{esc(it["sub"])}</span>' if it["sub"] else ""
            rows.append(
                f'<tr data-s="{esc((it["name"] + " " + it["sub"]).lower())}" data-state="{state}">'
                f'<th scope="row">{esc(it["name"])}{sub}</th>'
                f'<td>{slide_hits_html(s) or "—"}</td><td>{slide_hits_html(p) or "—"}</td></tr>')
        ch_html.append(
            f'<details class="ex-part sl-ch" data-ch="{ch}"><summary>Ch.{ch} {esc(its[0]["chapter"])} '
            f'<span class="ex-count">{len(its)} 項 · 玻片考過 {done} 項</span></summary>'
            '<div class="ex-table-wrap"><table class="ex-table sl-table sl-list">'
            '<thead><tr><th scope="col">清單項目</th><th scope="col">玻片題</th><th scope="col">照片題</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')

    def culture_cell(q: dict) -> str:
        if not q["dx"]:
            return "（答案為選項代號）"
        return "；".join(esc(dx["name"]) + (f'<span class="sl-sub">也給滿分：{esc(dx["also"])}</span>'
                                             if dx["also"] else "") for dx in q["dx"])
    culture_rows = "".join(
        f'<tr data-s="{esc(" ".join(dx["name"] + " " + dx["also"] for dx in q["dx"]).lower())}">'
        f'<td>{hit_label(q)}</td><td>{culture_cell(q)}</td></tr>'
        for q in qs if q["type"] == "culture")
    block_text = "、".join(f"{y} 年前 {n} 題" for y, n in sorted(blocks.items()))
    body = (
        '<p class="ex-kicker">實物測驗</p>'
        '<h1 class="ex-h1">實物測驗：歷年考過哪些</h1>'
        f'<p class="ex-lead">把 101–115 年實物測驗 {len(qs)} 題的標準答案逐題整理成「診斷 × 年份」，'
        f'對到學會公告的 626 項「實物測驗（顯微鏡玻片）出題參考範圍」。其中顯微鏡玻片題 {n_slide} 題、'
        f'真菌培養玻片 {n_culture} 題、臨床照片題 {n_photo} 題。</p>'
        '<div class="sl-summary">'
        f'<p><b>{len(by_type["slide"])}</b><span>玻片題考過的診斷</span></p>'
        f'<p><b>{tested_items}</b><span>626 項中玻片題考過的項目</span></p>'
        f'<p><b>{626 - tested_items}</b><span>玻片題從沒考過的項目</span></p></div>'
        '<details class="sl-about"><summary>怎麼整理的（資料來源與計算方式）</summary><ul class="ex-list sl-notes">'
        '<li>只算標準答案給滿分的診斷。鑑別診斷清單、部分給分的答案、第二小題問的相關疾病或檢查都不算。'
        '標準答案同時接受另一個名稱時，列在「也給滿分」。</li>'
        f'<li>題型依各年試題本的題目文字判斷：每年前段是顯微鏡玻片題（{block_text}），'
        '其後是臨床照片題（有些附印在題本上的病理照片）。真菌培養玻片另外列出，不對 626 項清單。</li>'
        '<li>「年–題」如 <span class="sl-hit">109-3</span> 表示 109 年第 3 題；滑鼠移到上面可看到當年答案的寫法。'
        '「答案寫法」「也給滿分」「附註」後面的括號是出現該寫法的年–題。</li>'
        '<li>626 項清單裡同一個疾病出現在不同章時（例如 verruciform xanthoma），每一章都會標記。</li>'
        '<li>113 年的實物測驗題本檔案與 114 年相同，113 年題型依答案內容推定。'
        f'另有 {no_dx} 題的滿分答案不是病灶的診斷（例如鑑別診斷清單、病因或致病菌、外用藥強度排序），'
        '或只有選項代號，沒有列入；這些題目也不算在任何清單項目。</li>'
        '<li>只列診斷名稱與年份，不放題目原文與評分標準。</li>'
        + (f'<li>玻片題診斷表的診斷下方可點「重點卡」，展開低倍、高倍、特殊染色／IHC、長得像的疾病與怎麼分。'
           f"內容依 McKee's Pathology of the Skin 5th Edition 整理，每一點標頁碼；"
           f'課本沒寫的欄位標「{CARD_NONE}」。目前 {len(cards)} 張'
           + (f'，McKee 沒有專節的 {no_card} 個診斷沒有重點卡' if no_card else '')
           + '；看圖請點卡片下方的 PathologyOutlines、DermNet 或 PathPresenter（Dermatopathology for Residents，'
           '需免費註冊登入）連結。</li>' if cards else '')
        + '</ul></details>'
        f'<p class="ex-meta">來源：臺灣皮膚科醫學會 101–115 年度專科醫師甄審筆試實物測驗試題與標準答案、'
        f'{_ext("https://www.derma.org.tw/specialist/index.php?id=8", "甄審筆試出題參考範圍")}。'
        '116 年起參考書改用 McKee 第 6 版，清單章節以學會公告的清單為準。</p>'

        '<div class="sl-tabs" role="tablist" aria-label="實物測驗分類" hidden>'
        f'<button type="button" role="tab" data-tab="sl-slide-h">玻片題<span>{len(by_type["slide"])}</span></button>'
        + (f'<button type="button" role="tab" data-tab="sl-quiz-h" data-notools>自我測驗<span>{len(cards)}</span></button>'
           if cards and quiz_url else "")
        + (f'<button type="button" role="tab" data-tab="sl-pat-h" data-notools>型態索引<span>{len(pats)}</span></button>'
           if pats else "")
        + (f'<button type="button" role="tab" data-tab="sl-cmp-h" data-notools>比較表<span>{len(tabs)}</span></button>'
           if tabs else "") +
        f'<button type="button" role="tab" data-tab="sl-photo-h">照片題<span>{len(by_type["photo"])}</span></button>'
        f'<button type="button" role="tab" data-tab="sl-culture-h">真菌培養<span>{n_culture}</span></button>'
        '<button type="button" role="tab" data-tab="sl-list-h">626 清單<span>626</span></button></div>'
        '<div class="sl-tools" data-sl-tools hidden>'
        '<label class="ex-search-label" for="sl-q">搜尋診斷或清單項目（英文）</label>'
        '<input id="sl-q" class="ex-search-input" type="search" autocomplete="off" autocapitalize="off" '
        'spellcheck="false" enterkeyhint="search" placeholder="例如 leprosy、amyloid、Rosai">'
        '<label class="ex-check sl-hy"><input type="checkbox" id="sl-hy" aria-label="只看考過 3 年以上的診斷"> '
        '只看考過 3 年以上的診斷</label>'
        '<p class="sl-status" role="status" aria-live="polite"></p></div>'

        f'<section aria-labelledby="sl-slide-h"><h2 class="ex-h2 sl-h2" id="sl-slide-h">玻片題考過的診斷'
        f'<span class="ex-count">{len(by_type["slide"])} 個</span></h2>'
        '<p class="ex-meta">依 626 項清單的章節分組、照清單順序排列（同一疾病在多章出現時放在最前面的一章），'
        '點章名可收合；也可改為依考過的年數排序，年數相同時依題數。'
        f'「清單外」表示 626 項清單沒有對應項目（{off_list} 個），排在最後。</p>'
        f'{slide_dx_table("sl-slide-h", by_type["slide"], items, slides["same"], cards, cards_url, zh_names)}</section>'
        + (slide_quiz_section(slides, cards, quiz_url) if cards and quiz_url else "")
        + (slide_patterns_section(pats, cards) if pats else "")
        + (slide_compare_section(tabs) if tabs else "") +

        '<section aria-labelledby="sl-list-h"><h2 class="ex-h2" id="sl-list-h">626 項清單逐章對照</h2>'
        f'<p class="ex-meta">玻片題考過 {tested_items} 項，從沒考過 {626 - tested_items} 項；'
        f'其中 {photo_only} 項只在照片題出現過。點開各章看每一項考過的年份。</p>'
        '<label class="ex-check sl-filter" hidden>顯示 <select class="ex-select" id="sl-state" aria-label="依考過與否篩選">'
        '<option value="">全部項目</option><option value="slide">玻片題考過</option>'
        '<option value="none">玻片題從沒考過</option></select></label>'
        f'{"".join(ch_html)}</section>'

        '<section aria-labelledby="sl-culture-h"><h2 class="ex-h2 sl-h2" id="sl-culture-h">真菌培養玻片'
        f'<span class="ex-count">{n_culture} 題</span></h2>'
        '<p class="ex-meta">培養菌落的玻片，要寫出菌名或選出菌種。</p>'
        '<div class="ex-table-wrap"><table class="ex-table sl-table sl-culture" aria-labelledby="sl-culture-h">'
        f'<thead><tr><th scope="col">年–題</th><th scope="col">菌種</th></tr></thead><tbody>{culture_rows}</tbody>'
        '</table></div></section>'

        f'<section aria-labelledby="sl-photo-h"><h2 class="ex-h2 sl-h2" id="sl-photo-h">照片題考過的診斷'
        f'<span class="ex-count">{len(by_type["photo"])} 個</span></h2>'
        '<p class="ex-meta">臨床照片、皮膚鏡與題本附圖的題目，分組與排序方式同上。</p>'
        f'{slide_dx_table("sl-photo-h", by_type["photo"], items, slides["same"], zh_names=zh_names)}</section>'
        '<p class="ex-pending sl-empty" hidden>沒有符合的診斷或清單項目，請換個關鍵字。</p>'
    )
    title = "皮膚科專科醫師考試實物測驗考過哪些"
    desc = (f"皮膚科專科醫師甄審實物測驗 101–115 年 {len(qs)} 題標準答案整理：玻片題考過的 "
            f"{len(by_type['slide'])} 個診斷依 626 項清單章節分組，並逐章對照 626 項顯微鏡玻片出題範圍，"
            "另列真菌培養玻片與臨床照片題。")
    return page(shell, path="/exam/slides", title=f"{title}｜101–115 年玻片與 626 項清單 | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=title, crumbs=[("實物測驗", "/exam/slides")],
                jsonld_type="CollectionPage", body=body, page_kind="slides", card=card)


def slides_page_en(shell, slides: dict, card, cards: dict[str, dict] | None = None, cards_url: str = "",
                   quiz_url: str = "", patterns: dict | None = None) -> str:
    """English /en/exam/slides: the same tables as slides_page(), English copy, no Chinese names."""
    items = {it["id"]: it for it in slides["list"]}
    qs = slides["questions"]
    pats = (patterns or {}).get("patterns", [])
    tabs = (patterns or {}).get("tables", [])
    by_type: dict[str, dict[str, list]] = {t: defaultdict(list) for t in SLIDE_TYPES}
    item_hits: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for q in qs:
        for dx in q["dx"]:
            by_type[q["type"]][dx["name"]].append((q, dx))
            marked = set()
            for i in dx["ids"]:
                marked |= slides["same"][i]
            for i in marked:
                item_hits[i][q["type"]].append((q, dx))
    n_slide = sum(1 for q in qs if q["type"] == "slide")
    n_culture = sum(1 for q in qs if q["type"] == "culture")
    n_photo = sum(1 for q in qs if q["type"] == "photo")
    tested_items = sum(1 for i in items if item_hits[i].get("slide"))
    photo_only = sum(1 for i in items if item_hits[i].get("photo") and not item_hits[i].get("slide"))
    off_list = sum(1 for name, hits in by_type["slide"].items() if not any(dx["ids"] for _, dx in hits))
    no_card = sum(1 for name in by_type["slide"] if name not in (cards or {}))
    no_dx = sum(1 for q in qs if not q["dx"])
    blocks = slides["_meta"]["slide_block"]

    chapters: dict[int, list[dict]] = defaultdict(list)
    for it in slides["list"]:
        chapters[it["ch"]].append(it)
    ch_html = []
    for ch, its in sorted(chapters.items()):
        rows = []
        done = 0
        for it in its:
            hits = item_hits.get(it["id"], {})
            s, p = hits.get("slide", []), hits.get("photo", [])
            done += bool(s)
            state = "slide" if s else ("photo" if p else "none")
            sub = f'<span class="sl-sub">{esc(it["sub"])}</span>' if it["sub"] else ""
            rows.append(
                f'<tr data-s="{esc((it["name"] + " " + it["sub"]).lower())}" data-state="{state}">'
                f'<th scope="row">{esc(it["name"])}{sub}</th>'
                f'<td>{slide_hits_html(s) or "—"}</td><td>{slide_hits_html(p) or "—"}</td></tr>')
        ch_html.append(
            f'<details class="ex-part sl-ch" data-ch="{ch}"><summary>Ch.{ch} {esc(its[0]["chapter"])} '
            f'<span class="ex-count">{len(its)} items · {done} tested as slides</span></summary>'
            '<div class="ex-table-wrap"><table class="ex-table sl-table sl-list">'
            '<thead><tr><th scope="col">List item</th><th scope="col">Slide questions</th><th scope="col">Photo questions</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')

    def culture_cell(q: dict) -> str:
        if not q["dx"]:
            return "(answer is an option letter)"
        return "; ".join(esc(dx["name"]) + (f'<span class="sl-sub">Also full credit: {esc(dx["also"])}</span>'
                                             if dx["also"] else "") for dx in q["dx"])
    culture_rows = "".join(
        f'<tr data-s="{esc(" ".join(dx["name"] + " " + dx["also"] for dx in q["dx"]).lower())}">'
        f'<td>{hit_label(q)}</td><td>{culture_cell(q)}</td></tr>'
        for q in qs if q["type"] == "culture")
    block_text = ", ".join(f"year {y}: first {n}" for y, n in sorted(blocks.items()))
    body = (
        '<p class="ex-kicker">Practical exam</p>'
        '<h1 class="ex-h1">Practical exam: what has been tested</h1>'
        f'<p class="ex-lead">The answer keys of all {len(qs)} practical-exam questions from ROC years 101–115 (2012–2026), '
        'organised as "diagnosis × year" and matched to the 626-item practical exam (microscope slide) reference list '
        f'published by the association: {n_slide} microscope slide questions, {n_culture} fungal culture slides and '
        f'{n_photo} clinical photo questions.</p>'
        '<div class="sl-summary">'
        f'<p><b>{len(by_type["slide"])}</b><span>diagnoses tested as slides</span></p>'
        f'<p><b>{tested_items}</b><span>of the 626 items tested as slides</span></p>'
        f'<p><b>{626 - tested_items}</b><span>items never tested as slides</span></p></div>'
        '<details class="sl-about"><summary>How this was compiled (sources and counting)</summary><ul class="ex-list sl-notes">'
        '<li>Only diagnoses given full credit in the answer key count. Differential-diagnosis lists, partial-credit answers '
        'and related diseases or tests asked in a second sub-question do not. When the key also accepts another name, it is '
        'listed under "Also full credit".</li>'
        '<li>Question types follow the wording of each year\'s question booklet: each year opens with microscope slide '
        f'questions ({block_text}), followed by clinical photo questions (some with pathology photos printed in the booklet). '
        'Fungal culture slides are listed separately and not matched to the 626 list.</li>'
        '<li>A year–question label such as <span class="sl-hit">109-3</span> means year 109, question 3; hover over it to '
        'see how that year\'s key wrote the answer. The brackets after "Answer written as", "Also full credit" and "Note" '
        'give the year–question numbers where that wording appears.</li>'
        '<li>When the same disease appears in several chapters of the 626 list (for example verruciform xanthoma), every '
        'chapter is marked.</li>'
        '<li>The year 113 practical-exam booklet file is identical to year 114\'s, so year 113 question types are inferred '
        f'from the answers. Another {no_dx} questions whose full-credit answer is not a diagnosis of the lesion (for example '
        'a differential list, a cause or organism, or a ranking of topical steroid potency), or only an option letter, are '
        'left out and count toward no list item.</li>'
        '<li>Only diagnosis names and years are listed; question text and scoring rubrics are not published.</li>'
        + (f'<li>In the slide diagnosis table, "Study card" under a diagnosis opens its low power, high power, special stains / '
           f"IHC, look-alikes and how to tell them apart, summarised from McKee's Pathology of the Skin 5th Edition with a "
           f'page number on every point; fields the textbook does not cover say "{CARD_NONE_EN}". {len(cards)} cards so far'
           + (f'; the {no_card} diagnoses without their own McKee section have no card' if no_card else '')
           + '. For images, follow the PathologyOutlines, DermNet or PathPresenter (Dermatopathology for Residents, free '
           'account required) links at the foot of each card.</li>' if cards else '')
        + '</ul></details>'
        '<p class="ex-meta">Sources: practical-exam questions and answer keys of the Taiwanese Dermatological Association '
        'board certification exams, ROC years 101–115; the '
        f'{_ext("https://www.derma.org.tw/specialist/index.php?id=8", "written exam reference scope")} (in Chinese). '
        'From year 116 the reference book is McKee 6th edition; list chapters follow the list published by the association.</p>'

        '<div class="sl-tabs" role="tablist" aria-label="Practical exam sections" hidden>'
        f'<button type="button" role="tab" data-tab="sl-slide-h">Slides<span>{len(by_type["slide"])}</span></button>'
        + (f'<button type="button" role="tab" data-tab="sl-quiz-h" data-notools>Self-test<span>{len(cards)}</span></button>'
           if cards and quiz_url else "")
        + (f'<button type="button" role="tab" data-tab="sl-pat-h" data-notools>Pattern index<span>{len(pats)}</span></button>'
           if pats else "")
        + (f'<button type="button" role="tab" data-tab="sl-cmp-h" data-notools>Comparisons<span>{len(tabs)}</span></button>'
           if tabs else "") +
        f'<button type="button" role="tab" data-tab="sl-photo-h">Photos<span>{len(by_type["photo"])}</span></button>'
        f'<button type="button" role="tab" data-tab="sl-culture-h">Fungal cultures<span>{n_culture}</span></button>'
        '<button type="button" role="tab" data-tab="sl-list-h">626 list<span>626</span></button></div>'
        '<div class="sl-tools" data-sl-tools hidden>'
        '<label class="ex-search-label" for="sl-q">Search diagnoses or list items</label>'
        '<input id="sl-q" class="ex-search-input" type="search" autocomplete="off" autocapitalize="off" '
        'spellcheck="false" enterkeyhint="search" placeholder="e.g. leprosy, amyloid, Rosai">'
        '<label class="ex-check sl-hy"><input type="checkbox" id="sl-hy" aria-label="Only diagnoses tested in 3 or more years"> '
        'Only diagnoses tested in 3 or more years</label>'
        '<p class="sl-status" role="status" aria-live="polite"></p></div>'

        f'<section aria-labelledby="sl-slide-h"><h2 class="ex-h2 sl-h2" id="sl-slide-h">Diagnoses tested as slides'
        f'<span class="ex-count">{len(by_type["slide"])}</span></h2>'
        '<p class="ex-meta">Grouped by the chapters of the 626 list and in list order (a disease listed in several chapters '
        'sits under the first); click a chapter name to collapse it. You can also sort by the number of years tested, then '
        f'by number of questions. "Off-list" means the 626 list has no matching item ({off_list}); these come last.</p>'
        f'{slide_dx_table("sl-slide-h", by_type["slide"], items, slides["same"], cards, cards_url)}</section>'
        + (slide_quiz_section(slides, cards, quiz_url) if cards and quiz_url else "")
        + (slide_patterns_section(pats, cards) if pats else "")
        + (slide_compare_section(tabs) if tabs else "") +

        '<section aria-labelledby="sl-list-h"><h2 class="ex-h2" id="sl-list-h">The 626 list, chapter by chapter</h2>'
        f'<p class="ex-meta">{tested_items} items tested as slides, {626 - tested_items} never; '
        f'{photo_only} of these appeared only in photo questions. Open a chapter to see the years each item was tested.</p>'
        '<label class="ex-check sl-filter" hidden>Show <select class="ex-select" id="sl-state" aria-label="Filter by tested or not">'
        '<option value="">All items</option><option value="slide">Tested as slides</option>'
        '<option value="none">Never tested as slides</option></select></label>'
        f'{"".join(ch_html)}</section>'

        '<section aria-labelledby="sl-culture-h"><h2 class="ex-h2 sl-h2" id="sl-culture-h">Fungal culture slides'
        f'<span class="ex-count">{n_culture}</span></h2>'
        '<p class="ex-meta">Slides of culture colonies: name the organism or pick the species.</p>'
        '<div class="ex-table-wrap"><table class="ex-table sl-table sl-culture" aria-labelledby="sl-culture-h">'
        f'<thead><tr><th scope="col">Year–question</th><th scope="col">Organism</th></tr></thead><tbody>{culture_rows}</tbody>'
        '</table></div></section>'

        f'<section aria-labelledby="sl-photo-h"><h2 class="ex-h2 sl-h2" id="sl-photo-h">Diagnoses tested as photos'
        f'<span class="ex-count">{len(by_type["photo"])}</span></h2>'
        '<p class="ex-meta">Questions with clinical photos, dermoscopy and images printed in the booklet, grouped and sorted as above.</p>'
        f'{slide_dx_table("sl-photo-h", by_type["photo"], items, slides["same"])}</section>'
        '<p class="ex-pending sl-empty" hidden>No matching diagnosis or list item; try another word.</p>'
    )
    title = "Dermatology Board Exam Practical Test: What Has Been Tested"
    desc = (f"Answer keys of the {len(qs)} practical-exam questions of the ROC year 101–115 (2012–2026) Taiwan "
            f"dermatology board exams: the {len(by_type['slide'])} diagnoses tested as slides, grouped by the chapters of "
            "the 626-item slide list and matched item by item, plus fungal culture slides and clinical photo questions.")
    return page(shell, path="/exam/slides", title=suffixed(title),
                description=desc, og_title=title, crumbs=[("Practical exam", "/exam/slides")],
                jsonld_type="CollectionPage", body=body, page_kind="slides", card=card)


SEARCH_VERSION = [""]  # content hash of search-index.json, set by build()

# Hidden until exam.js loads the index, so a page without JS shows no dead box.
def search_box() -> str:
    """The notes search of the hub, reading the search-index.json of the build language."""
    index = esc(f"{ep('/exam/search-index.json')}?v={SEARCH_VERSION[0]}")
    return (
        f'<div class="ex-search" data-exam-search="{index}" hidden>'
        '<label class="ex-search-label" for="ex-search-input">'
        + T("搜尋疾病或主題（全名、縮寫或中文）", "Search diseases or topics (full name or abbreviation)") + '</label>'
        '<input id="ex-search-input" class="ex-search-input" type="text" role="combobox" '
        'aria-autocomplete="list" aria-expanded="false" aria-controls="ex-search-results" '
        'aria-describedby="ex-search-hint" autocomplete="off" autocapitalize="off" spellcheck="false" '
        'enterkeyhint="search" placeholder="' + T("例如 HES、pemphigus、梅毒", "e.g. HES, pemphigus, syphilis") + '">'
        '<p id="ex-search-hint" class="ex-search-hint">'
        + T("結果依章節分組，點選後直接跳到該章的段落；可用上下鍵選擇、Enter 開啟。",
            "Results are grouped by chapter and open the matching section of the chapter; "
            "use the arrow keys to choose and Enter to open.") + '</p>'
        '<p id="ex-search-status" class="ex-search-status" role="status" aria-live="polite"></p>'
        '<div id="ex-search-results" class="ex-search-results" role="listbox" aria-label="'
        + T("搜尋結果", "Search results") + '" hidden></div>'
        "</div>"
    )


def hub_page(shell, data, by_chapter, by_year, by_book, card) -> str:
    if is_en():
        return hub_page_en(shell, data, by_chapter, by_year, by_book, card)
    chapters = data["chapters"]
    total = len(data["questions"])
    explained = len(data["explanations"])
    # Every chapter with questions is listed; exam.js shows data-rank-page rows
    # at a time behind a 「載入更多」 button, and without JS the whole table shows.
    ranked = sorted(by_chapter.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    peak = len(ranked[0][1]) if ranked else 1
    # data-ch lets exam.js add a ✓N badge (rounds of the chapter's notes read on
    # this device) after the link; nothing shows without JS or a finished round.
    rows = "".join(
        f'<tr data-ch="{n}"><td><a href="/exam/fitz-{n}">Ch.{n} {esc(chapters[n]["title"])}</a></td>'
        f'<td class="ex-num">{len(qs)}</td>'
        f'<td class="ex-bar-cell"><span class="ex-bar" style="width:{round(100 * len(qs) / peak)}%"></span></td></tr>'
        for n, qs in ranked
    )
    parts = defaultdict(list)
    for n, ch in sorted(chapters.items()):
        parts[ch["part"]].append(n)
    part_html = []
    for part, nums in parts.items():
        prog_rows = []
        for idx, n in enumerate(nums):
            qs = by_chapter.get(n, [])
            title = esc(chapters[n]["title"])
            name = (f'<a href="/exam/fitz-{n}">Ch.{n} {title}</a>' if qs or n in data["notes"] else f'Ch.{n} {title}')
            # 閱讀 cell: filled by exam.js for chapters with notes (round count and
            # coverage of the current round); the others stay "—".
            reading_cell = ('<td class="ex-num ex-pg-reading">—</td>' if n in data["notes"]
                            else '<td class="ex-num ex-pg-reading" title="本章尚無重點整理">—</td>')
            # Progress cells start as "—" and are filled from this browser's
            # localStorage by exam.js; data-qids lists the chapter's questions,
            # counted from the answers given on /exam/fitz-<data-ch> only.
            prog_rows.append(
                f'<tr data-ch="{n}" data-order="{idx}" data-qids="{",".join(q["id"] for q in qs)}"'
                f'{" data-notes=\"1\"" if n in data["notes"] else ""}'
                f'{" class=\"ex-none\"" if not qs else ""}>'
                f'<th scope="row">{name}</th>{reading_cell}<td class="ex-num">{len(qs)}</td>'
                '<td class="ex-num ex-pg-done">—</td><td class="ex-num ex-pg-acc">—</td><td class="ex-pg-date">—</td>'
                f'<td class="ex-pg-readcell"><input type="checkbox" class="ex-pg-read" data-ch="{n}" '
                f'aria-label="Ch.{n} 課本已讀完" disabled></td></tr>'
            )
        count = sum(len(by_chapter.get(n, [])) for n in nums)
        part_html.append(
            f'<details class="ex-part"><summary>{esc((part or "").title())} <span class="ex-count">{count} 題次</span></summary>'
            '<div class="ex-table-wrap"><table class="ex-progress"><thead><tr><th scope="col">章節</th>'
            '<th scope="col">閱讀</th><th scope="col">題數</th><th scope="col">已做</th><th scope="col">正確率</th>'
            '<th scope="col">最後作答</th><th scope="col">課本已讀完</th></tr></thead>'
            f'<tbody>{"".join(prog_rows)}</tbody></table></div></details>'
        )
    books = "".join(
        f'<li><a href="/exam/{b}">{esc(OTHER_BOOKS[b][1])}題（{esc(OTHER_BOOKS[b][0])}）</a> <span class="ex-count">{len(qs)} 題</span></li>'
        for b, qs in sorted(by_book.items())
    )
    refs = "".join(f"<li>{esc(book)}</li>" for book in REFERENCE_BOOKS)
    body = (
        f'<h1 class="ex-h1">{HUB_TITLE}<span class="ex-h1-zh">{HUB_SUBTITLE}</span></h1>'
        f'<p class="ex-meta">101–115 年考古題 {total} 題 · {len(data["notes"])} 章重點整理</p>'
        '<a class="ex-info-banner" href="/exam/info"><span class="ex-info-banner-k">116 年考試資訊</span>'
        '<span class="ex-info-banner-t">筆試與口試日期、報考資格、考試形式與及格標準</span>'
        '<span class="ex-info-banner-go" aria-hidden="true">→</span></a>'
        '<h2 class="ex-h2 ex-h2-sm">目前甄審筆試出題參考範圍</h2>'
        f'<ol class="ex-refs">{refs}</ol>{NOTICE}'
        # 考古卷, 考點總覽 and 實物測驗 sit side by side (stacked on phones).
        '<div class="ex-hub-cards">'
        '<section class="ex-hub-card" aria-labelledby="hub-practice-h"><h2 class="ex-h2" id="hub-practice-h">考古卷</h2>'
        '<p class="ex-meta">選擇年份成卷，或從歷年考題隨機出題'
        + (f'；也可改做模擬考（{len(data["mock"])} 題{MOCK_LABEL}）' if data["mock"] else "") + '。</p>'
        '<p class="ex-meta"><a class="ex-cta" href="/exam/practice">自選年份／隨機出題</a></p></section>'
        + (('<section class="ex-hub-card" aria-labelledby="hub-concepts-h"><h2 class="ex-h2" id="hub-concepts-h">考點總覽</h2>'
            f'<p class="ex-meta">把歷年考題拆成 {len(data["concepts"])} 個考點，依考過的題數排序，'
            '列出每次的考法、牽涉的章節與常見陷阱；可搜尋、依章節篩選。</p>'
            '<p class="ex-meta"><a class="ex-cta" href="/exam/concepts">看考點總覽</a></p></section>')
           if data["concepts"] else "") +
        (('<section class="ex-hub-card" aria-labelledby="hub-slides-h"><h2 class="ex-h2" id="hub-slides-h">實物測驗</h2>'
          f'<p class="ex-meta">101–115 年實物測驗 {len(data["slides"]["questions"])} 題的標準答案，'
          '整理成玻片題考過的診斷與年份，並逐章對照 626 項玻片出題範圍。</p>'
          '<p class="ex-meta"><a class="ex-cta" href="/exam/slides">看實物測驗總表</a></p></section>')
         if data["slides"] else "") +
        '</div>'
        f'{search_box()}'
        # Filled by exam.js from this device's reading places; hidden without JS or records.
        '<section class="ex-continue" aria-labelledby="ex-continue-h" hidden></section>'
        '<h2 class="ex-h2">依章節瀏覽與讀書進度</h2>'
        '<p class="ex-meta">已做題數、正確率（以每題最近一次作答計算）與「課本已讀完」只存在這台裝置的瀏覽器，'
        '不同電腦或手機不會同步。正確率低於 60% 以紅字標示。</p>'
        '<p class="ex-meta">章節統計只計算在該章頁面作答的題目。</p>'
        '<p class="ex-meta">「閱讀」欄記錄各章重點整理的閱讀進度：每一段在畫面上停留夠久才算讀過，'
        '讀過約 75% 算讀完一次（✓ 後面是次數），之後從 0% 開始下一輪；同樣只存在這台裝置。</p>'
        f'<div class="ex-toolbar ex-progress-bar" data-exam-total="{total}"><span id="ex-progress-summary" class="ex-meta" aria-live="polite"></span>'
        '<label class="ex-check">排序 <select class="ex-select ex-progress-sort" aria-label="章節排序" disabled>'
        '<option value="order">章節順序</option><option value="todo">尚未作答優先</option>'
        '<option value="low">正確率低優先</option><option value="reading">閱讀進度低優先</option></select></label></div>' + "".join(part_html)
        + '<h2 class="ex-h2" id="rank-h">出題頻率：最常考的章節</h2>'
        f'<p class="ex-meta">有考題的 {len(ranked)} 章依題數排序。一題可能計入多章，所以加總會超過題數。</p>'
        '<table class="ex-rank" id="ex-rank" aria-labelledby="rank-h" data-rank-page="25"><thead><tr><th scope="col">章節</th>'
        '<th scope="col">題數</th><th scope="col"><span class="ex-sr">比例</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        '<div class="ex-more-wrap" hidden><span class="ex-more-count" aria-live="polite"></span>'
        '<button type="button" class="ex-more" aria-controls="ex-rank">載入更多</button></div>'
        + '<h2 class="ex-h2">其他參考書與工具</h2>'
        f'<ul class="ex-chapter-list">{books}<li><a href="/exam/review">錯題本與 Anki 匯出</a></li></ul>'
    )
    title = HUB_DOC_TITLE
    desc = (f"皮膚科專科醫師甄審筆試重點整理：依 Fitzpatrick 9e 各章整理考點與表格，附 101–115 年 {total} 題"
            "考古題與詳解、病理（McKee）與皮膚外科（Kantor）題、出題頻率統計、模擬考與錯題本。")
    return page(shell, path="/exam", title=f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=HUB_TITLE, crumbs=[],
                jsonld_type="CollectionPage", body=body, page_kind="hub", card=card)


def hub_page_en(shell, data, by_chapter, by_year, by_book, card) -> str:
    """English /en/exam: the hub, with the notes search over the English notes."""
    chapters = data["chapters"]
    total = len(data["questions"])
    ranked = sorted(by_chapter.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    peak = len(ranked[0][1]) if ranked else 1
    rows = "".join(
        f'<tr data-ch="{n}"><td><a href="{ep(f"/exam/fitz-{n}")}">Ch.{n} {esc(chapters[n]["title"])}</a></td>'
        f'<td class="ex-num">{len(qs)}</td>'
        f'<td class="ex-bar-cell"><span class="ex-bar" style="width:{round(100 * len(qs) / peak)}%"></span></td></tr>'
        for n, qs in ranked
    )
    parts = defaultdict(list)
    for n, ch in sorted(chapters.items()):
        parts[ch["part"]].append(n)
    part_html = []
    for part, nums in parts.items():
        prog_rows = []
        for idx, n in enumerate(nums):
            qs = by_chapter.get(n, [])
            title = esc(chapters[n]["title"])
            name = (f'<a href="{ep(f"/exam/fitz-{n}")}">Ch.{n} {title}</a>' if qs or n in data["notes"] else f'Ch.{n} {title}')
            reading_cell = ('<td class="ex-num ex-pg-reading">—</td>' if n in data["notes"]
                            else '<td class="ex-num ex-pg-reading" title="No notes for this chapter yet">—</td>')
            prog_rows.append(
                f'<tr data-ch="{n}" data-order="{idx}" data-qids="{",".join(q["id"] for q in qs)}"'
                f'{" data-notes=\"1\"" if n in data["notes"] else ""}'
                f'{" class=\"ex-none\"" if not qs else ""}>'
                f'<th scope="row">{name}</th>{reading_cell}<td class="ex-num">{len(qs)}</td>'
                '<td class="ex-num ex-pg-done">—</td><td class="ex-num ex-pg-acc">—</td><td class="ex-pg-date">—</td>'
                f'<td class="ex-pg-readcell"><input type="checkbox" class="ex-pg-read" data-ch="{n}" '
                f'aria-label="Ch.{n} textbook chapter read" disabled></td></tr>'
            )
        count = sum(len(by_chapter.get(n, [])) for n in nums)
        part_html.append(
            f'<details class="ex-part"><summary>{esc((part or "").title())} <span class="ex-count">{count} question tags</span></summary>'
            '<div class="ex-table-wrap"><table class="ex-progress"><thead><tr><th scope="col">Chapter</th>'
            '<th scope="col">Reading</th><th scope="col">Questions</th><th scope="col">Done</th><th scope="col">Accuracy</th>'
            '<th scope="col">Last attempt</th><th scope="col">Textbook read</th></tr></thead>'
            f'<tbody>{"".join(prog_rows)}</tbody></table></div></details>'
        )
    books = "".join(
        f'<li><a href="{ep(f"/exam/{b}")}">{esc(book_names(b)[1])} questions ({esc(OTHER_BOOKS[b][0])})</a> '
        f'<span class="ex-count">{len(qs)}</span></li>'
        for b, qs in sorted(by_book.items())
    )
    refs = "".join(f"<li>{esc(book)}</li>" for book in REFERENCE_BOOKS)
    body = (
        '<h1 class="ex-h1">Taiwan Dermatology Board Exam Review'
        '<span class="ex-h1-zh">Past questions from ROC years 101–115 with explanations, by Fitzpatrick chapter</span></h1>'
        f'<p class="ex-meta">{total} past questions, ROC years 101–115 (2012–2026) · chapter notes in Chinese</p>'
        f'<a class="ex-info-banner" href="{ep("/exam/info")}"><span class="ex-info-banner-k">2027 exam information</span>'
        '<span class="ex-info-banner-t">Written and oral exam dates, eligibility, format and pass marks</span>'
        '<span class="ex-info-banner-go" aria-hidden="true">→</span></a>'
        '<h2 class="ex-h2 ex-h2-sm">Current reference books for the written exam</h2>'
        f'<ol class="ex-refs">{refs}</ol>{NOTICE}'
        '<div class="ex-hub-cards">'
        '<section class="ex-hub-card" aria-labelledby="hub-practice-h"><h2 class="ex-h2" id="hub-practice-h">Past papers</h2>'
        '<p class="ex-meta">Build a paper from chosen years, or draw random questions from all years'
        + (f'; or take a mock exam ({len(data["mock"])} {MOCK_LABEL_EN})' if data["mock"] else "") + '.</p>'
        f'<p class="ex-meta"><a class="ex-cta" href="{ep("/exam/practice")}">Choose years / random questions</a></p></section>'
        + (('<section class="ex-hub-card" aria-labelledby="hub-concepts-h"><h2 class="ex-h2" id="hub-concepts-h">Key concepts</h2>'
            f'<p class="ex-meta">The past questions broken down into {len(data["concepts"])} tested concepts, ranked by how often '
            'they were asked, with how each was asked, the chapters involved and common traps.</p>'
            '<p class="ex-meta"><a class="ex-cta" href="/en/exam/concepts">See the key concepts</a></p></section>')
           if data["concepts"] else "") +
        (('<section class="ex-hub-card" aria-labelledby="hub-slides-h"><h2 class="ex-h2" id="hub-slides-h">Practical exam</h2>'
          f'<p class="ex-meta">Answer keys of the {len(data["slides"]["questions"])} practical-exam questions from ROC years '
          '101–115, organised as the diagnoses tested as slides and the years, matched chapter by chapter to the 626-item slide list.</p>'
          f'<p class="ex-meta"><a class="ex-cta" href="{ep("/exam/slides")}">See the practical exam tables</a></p></section>')
         if data["slides"] else "") +
        '</div>'
        f'{search_box()}'
        '<section class="ex-continue" aria-labelledby="ex-continue-h" hidden></section>'
        '<h2 class="ex-h2">Chapters and study progress</h2>'
        '<p class="ex-meta">Questions done, accuracy (from the most recent attempt at each question) and "Textbook read" are '
        'stored only in this device\'s browser and do not sync between computers or phones. Accuracy below 60% is shown in red.</p>'
        '<p class="ex-meta">Chapter statistics count only the questions answered on that chapter\'s page.</p>'
        '<p class="ex-meta">The "Reading" column tracks reading of each chapter\'s notes (on the Chinese pages): a section counts '
        'as read after it stays on screen long enough, about 75% read completes a round (the number after ✓), and the next '
        'round starts from 0%; also stored only on this device.</p>'
        f'<div class="ex-toolbar ex-progress-bar" data-exam-total="{total}"><span id="ex-progress-summary" class="ex-meta" aria-live="polite"></span>'
        '<label class="ex-check">Sort <select class="ex-select ex-progress-sort" aria-label="Chapter order" disabled>'
        '<option value="order">Chapter order</option><option value="todo">Not attempted first</option>'
        '<option value="low">Lowest accuracy first</option><option value="reading">Least read first</option></select></label></div>'
        + "".join(part_html)
        + '<h2 class="ex-h2" id="rank-h">Most tested chapters</h2>'
        f'<p class="ex-meta">The {len(ranked)} chapters with questions, by number of questions. A question can count toward '
        'several chapters, so the sum exceeds the number of questions.</p>'
        '<table class="ex-rank" id="ex-rank" aria-labelledby="rank-h" data-rank-page="25"><thead><tr><th scope="col">Chapter</th>'
        '<th scope="col">Questions</th><th scope="col"><span class="ex-sr">Share</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        '<div class="ex-more-wrap" hidden><span class="ex-more-count" aria-live="polite"></span>'
        '<button type="button" class="ex-more" aria-controls="ex-rank">Show more</button></div>'
        + '<h2 class="ex-h2">Other reference books and tools</h2>'
        f'<ul class="ex-chapter-list">{books}<li><a href="{ep("/exam/review")}">Wrong-answer list and Anki export</a></li></ul>'
    )
    title = "Taiwan Dermatology Board Exam Review: Past Questions with Explanations"
    desc = (f"Taiwan dermatology board exam review: {total} past multiple-choice questions from ROC years 101–115 "
            "(2012–2026) with explanations citing Fitzpatrick 9e, pathology (McKee) and dermatologic surgery (Kantor) "
            "questions, chapter frequency, a mock exam and a wrong-answer list.")
    return page(shell, path="/exam", title=suffixed(title),
                description=desc, og_title="Taiwan Dermatology Board Exam Review", crumbs=[],
                jsonld_type="CollectionPage", body=body, page_kind="hub", card=card)


# ---------------------------------------------------------------- search index
# The hub's disease search (exam.js) reads exam/search-index.json. Every note
# section contributes the names a reader would type: its h2/h3 headings, the
# first cell of each table row, <strong> terms (not the ex-n threshold numbers
# or the 易錯 label) and <em> organism names. "Full name（ABBR）",
# "ABBR（full name）" and "English（中文）" are split so the full name, the
# abbreviation and the Chinese name all find the same section.

TAG = re.compile(r"<[^>]+>")
CJK = re.compile(r"[\u3400-\u9fff]")
LATIN = re.compile(r"[A-Za-z]")
# A name in the notes' own non-Latin script: Han, kana or Hangul. Only the zh index
# adds Chinese chapter names; the other languages index the names of their own notes.
NATIVE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")
SECTION_BLOCK = re.compile(r'<section class="ex-note" id="([a-z0-9-]+)"(?: data-w="\d+")?>(.*?)</section>', re.S)
PAREN = re.compile(r"[（(]([^（）()]*)[）)]")
NAME_SOURCES = (
    re.compile(r"<h[23][^>]*>(.*?)</h[23]>", re.S),
    re.compile(r"<tbody>.*?</tbody>", re.S),  # expanded to first cells below
    re.compile(r"<strong>(.*?)</strong>", re.S),  # bare <strong> only: class="ex-n" are numbers
    re.compile(r"<em>(.*?)</em>", re.S),
)
FIRST_CELL = re.compile(r"<tr>\s*<t[dh][^>]*>(.*?)</t[dh]>", re.S)
SKIP_NAMES = {"易錯", "mckee 補充"}


def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub("", fragment))).strip()


def is_abbr(text: str) -> bool:
    """SJS, HES, IgA, MBP-1, CD35 — short tokens that are mostly capitals."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9\-]{1,9}", text):
        return False
    letters = [c for c in text if c.isalpha()]
    caps = sum(c.isupper() for c in letters)
    return caps >= 2 and caps * 2 >= len(letters)


def long_form(abbr: str, before: str) -> str | None:
    """Schwartz-Hearst: the shortest run of words before '（ABBR）' whose letters spell ABBR."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", re.split(r"[^A-Za-z0-9'\- ]", before)[-1])
    letters = [c.lower() for c in abbr if c.isalnum()]
    if not words or not letters:
        return None
    words = words[-min(len(letters) + 5, len(letters) * 2):]
    text = " ".join(words)
    si, li = len(text) - 1, len(letters) - 1
    while li >= 0:
        ch = letters[li]
        while si >= 0 and (text[si].lower() != ch or (li == 0 and si > 0 and text[si - 1].isalnum())):
            si -= 1
        if si < 0:
            return None
        si -= 1
        li -= 1
    found = text[text.rfind(" ", 0, si + 1) + 1:]
    if found.lower() == abbr.lower() or len(found) <= len(abbr):
        return None
    return found


def split_name(raw: str) -> tuple[list[str], list[str], list[tuple[str, str]]]:
    """'7. Hypereosinophilic Syndromes（嗜酸性球增多症候群，HES）' ->
    names [Hypereosinophilic Syndromes, 嗜酸性球增多症候群], abbrs [HES],
    pairs [(full, HES), (full, 嗜酸性球增多症候群)] (a full English name with its
    abbreviation or its Chinese name)."""
    text = re.sub(r"^\s*\d+[.)、]\s*", "", raw).strip(" ：:;；，,。")
    base = PAREN.sub(" ", text)
    base = re.sub(r"\s+", " ", base).strip(" ：:;；，,")
    parts = [base] + [p for group in PAREN.findall(text) for p in re.split(r"[，,、；;/]", group)]
    names, abbrs, pairs = [], [], []
    for part in parts:
        part = part.strip()
        if (len(part) < 2 or len(part) > 80 or part.lower() in SKIP_NAMES
                or re.fullmatch(r"(?:p\.|Table|Fig).*|[\d\s.,\-–+%≥≤<>=/]+", part)):
            continue
        if is_abbr(part):
            abbrs.append(part)
        elif LATIN.search(part) or NATIVE.search(part):
            names.append(part)
    if base and not is_abbr(base) and LATIN.search(base):
        pairs.extend((base, a) for a in abbrs if long_form(a, base))
        pairs.extend((base, n) for n in names[1:] if CJK.search(n) and not LATIN.search(n))
    return names, abbrs, pairs


def prose_pairs(text: str) -> list[tuple[str, str]]:
    """'Bowenoid papulosis（BP）' anywhere in a section -> (Bowenoid papulosis, BP)."""
    pairs = []
    for m in PAREN.finditer(text):
        inner = re.split(r"[，,]", m.group(1))[-1].strip()
        if is_abbr(inner):
            full = long_form(inner, text[max(0, m.start() - 120):m.start()])
            if full:
                pairs.append((full, inner))
    return pairs


def name_key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\-‐–—_/]", " ", text.lower())).strip()


def gloss_key(text: str) -> str:
    """name_key without plural -s, so 'Hypereosinophilic Syndromes' and '... syndrome' meet."""
    return re.sub(r"(?<=[a-z]{3})s\b", "", name_key(text))


class Terms:
    """Names and abbreviations of one index entry, de-duplicated in first-seen order."""

    def __init__(self) -> None:
        self.names: list[str] = []
        self.abbrs: list[str] = []
        self.seen: set[str] = set()

    def add(self, names=(), abbrs=()) -> None:
        for target, items in ((self.names, names), (self.abbrs, abbrs)):
            for item in items:
                key = name_key(item)
                if key and key not in self.seen:
                    self.seen.add(key)
                    target.append(item)


def nav_search(data, pages, index: dict) -> list:
    """Section headings for the site-wide search (header search button).

    Pagefind splits Traditional Chinese into single characters, so 「乾癬」
    alone misses most chapters. The site search matches these headings as
    plain substrings first: [[chapter, title, [[section id, heading], ...],
    [chapter-level names and abbreviations from the hub search, e.g. 乾癬],
    Chinese chapter name shown in results or ""], ...]."""
    names: dict[int, list[str]] = {}
    for n, sid, _, found, abbrs, primary, primary_abbrs in index["entries"]:
        if sid == "":
            names[n] = [t for t in found[:primary] + abbrs[:primary_abbrs] if t != data["chapters"][n]["title"]]
    out = []
    for n in sorted(pages):
        heads = [[sid, plain(title)] for sid, title in SECTION.findall(data["notes"].get(n) or "")]
        zh = local_titles(data).get(n, [])
        out.append([n, data["chapters"][n]["title"], heads,
                    list(dict.fromkeys(names.get(n, []) + zh)), zh[0] if zh else ""])
    return out


def index_data(data) -> dict:
    """The data the notes search indexes: the notes as the build language shows them.
    English indexes the translated notes; a section still pending translation (its page
    shows the Chinese) is left out until it is translated."""
    if LANG[0] == "zh":
        return data
    notes = {}
    for n, note in data["notes"].items():
        text, pending, _done = en_notes(n, note)
        notes[n] = SECTION_BLOCK.sub(lambda m: "" if m.group(1) in pending else m.group(0), text)
    return dict(data, notes=notes)


def local_titles(data) -> dict:
    """Chapter names in the build language, searched beside the English titles (and shown
    after them in the site search). English has none: its titles are the English ones."""
    return data["zh_titles"] if LANG[0] == "zh" else {}


def search_index(data, by_chapter) -> dict:
    """Entries are [chapter, section id ("" = chapter page), section title, names,
    abbreviations, n primary names, n primary abbreviations]; primary terms come
    from the section's own h2 (or the chapter title and its listed aliases) and
    rank above terms that merely occur inside the section."""
    chapters = data["chapters"]
    glossary: dict[str, set[str]] = defaultdict(set)  # gloss_key(full name) -> abbreviations
    chinese: dict[str, list[str]] = defaultdict(list)  # gloss_key(English name) -> Chinese names
    sections = []
    for n in sorted(data["notes"]):
        if n not in by_chapter:
            continue  # no chapter page to link to
        for sid, body in SECTION_BLOCK.findall(data["notes"][n]):
            heading = plain(re.search(r"<h2>(.*?)</h2>", body, re.S).group(1))
            terms = Terms()
            names, abbrs, pairs = split_name(heading)
            terms.add(names, abbrs)
            primary = (len(terms.names), len(terms.abbrs))
            raw_names = []
            for pattern in NAME_SOURCES:
                for m in pattern.finditer(body):
                    if m.group(0).startswith("<tbody>"):
                        raw_names.extend(plain(c) for c in FIRST_CELL.findall(m.group(0)))
                    elif not m.group(0).startswith("<h2"):
                        raw_names.append(plain(m.group(1)))
            for raw in raw_names:
                got_names, got_abbrs, got_pairs = split_name(raw)
                terms.add(got_names, got_abbrs)
                pairs += got_pairs
            for full, other in pairs + prose_pairs(plain(body)):
                if CJK.search(other):
                    if other not in chinese[gloss_key(full)]:
                        chinese[gloss_key(full)].append(other)
                    continue
                glossary[gloss_key(full)].add(other)
                terms.add([full], [other])
            sections.append((n, sid, re.sub(r"^\s*\d+[.)、]\s*", "", heading), terms, primary))
    fulls = sorted((f for f in glossary if len(f) >= 6), key=lambda f: (-len(f), f))
    known = (re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, fulls)) + r")(?![a-z0-9])")
             if fulls else None)

    def glossary_abbrs(texts) -> list[str]:
        """An abbreviation defined anywhere also finds names that only spell it out."""
        found = []
        for text in texts:
            for m in (known.finditer(gloss_key(text)) if known else ()):
                found.extend(sorted(glossary[m.group(0)]))
        return found

    def chinese_names(texts) -> list[str]:
        """Chinese names the notes give for exactly this English name: 'Syphilis（梅毒）'."""
        return [zh for text in texts for zh in chinese.get(gloss_key(text), [])]

    entries = []
    for n in sorted(by_chapter):
        title = chapters[n]["title"]
        terms = Terms()
        names, abbrs, _ = split_name(title)
        terms.add([title] + names, abbrs + data["aliases"].get(n, []))
        terms.add(chinese_names([title] + names) + local_titles(data).get(n, []), glossary_abbrs([title]))
        primary = (len(terms.names), len(terms.abbrs))
        for group in ("dermnet", "pathologyoutlines"):
            for item in (data["links"].get(n) or {}).get(group, []):
                label = re.sub(r"\s+(?:images|\(overview\))$", "", item["label"], flags=re.I)
                got_names, got_abbrs, _ = split_name(label)
                terms.add(got_names, got_abbrs)
        terms.add(chinese_names(terms.names[primary[0]:]), glossary_abbrs(terms.names[primary[0]:]))
        entries.append([n, "", "", terms.names, terms.abbrs, *primary])
    for n, sid, heading, terms, primary in sections:
        head_abbrs = glossary_abbrs(terms.names[:primary[0]])
        terms.add(abbrs=head_abbrs)
        if len(terms.abbrs) > primary[1] and head_abbrs:
            # glossary abbreviations of the heading itself are primary too
            moved = [a for a in terms.abbrs[primary[1]:] if a in head_abbrs]
            terms.abbrs = terms.abbrs[:primary[1]] + moved + [a for a in terms.abbrs[primary[1]:] if a not in moved]
            primary = (primary[0], primary[1] + len(moved))
        terms.add(abbrs=glossary_abbrs(terms.names[primary[0]:]))
        entries.append([n, sid, heading, terms.names, terms.abbrs, *primary])
    return {
        "chapters": {str(n): chapters[n]["title"] for n in sorted(by_chapter)},
        "notes": sorted(n for n in data["notes"] if n in by_chapter),
        "entries": entries,
    }


def client_data(data) -> dict:
    """Compact data for the review page and Anki export."""
    out = []
    for q in data["questions"]:
        row = {k: q[k] for k in ("id", "year", "number", "stem", "options", "answer")}
        if q.get("statements"):
            row["statements"] = q["statements"]
        if q.get("free"):
            row["free"] = True
            row["note"] = q.get("note", "")
        row["fitz"] = data["tags"][q["id"]]["fitz"]
        expl = data["explanations"].get(q["id"])
        if expl:
            row["expl"] = {"summary": expl["summary"], "items": [
                {"key": it["key"], "label": it["label"], "ok": it["ok"], "text": it["text"],
                 "refs": [ref_label([c, p]) for c, p in it["refs"]]} for it in expl["items"]]}
            if expl.get("flags"):
                row["expl"]["flags"] = expl["flags"]
            if expl.get("dispute"):
                row["expl"]["dispute"] = expl["dispute"]
        tm = data["timemachine"].get(q["id"])
        if tm:
            row["tm"] = tm
        # English page: which parts still show the Chinese original (each marked where it is).
        if is_en():
            if q["id"] in EN_PENDING["questions"]:
                row["pending"] = True
            if expl and q["id"] in EN_PENDING["explanations"]:
                row["expl_pending"] = True
            if tm and q["id"] in EN_PENDING["timemachine"]:
                row["tm_pending"] = True
        out.append(row)
    return {"questions": out}


EN_OVERLAY: list = [None]  # _exam_en.Overlay of the English build


def en_put(unit: str, key: str, record):
    """The English version of a zh record, or the zh record marked pending."""
    rec, status = EN_OVERLAY[0].get(unit, key, record)
    if status in ("stale", "missing"):
        EN_PENDING[unit].add(key)
    return rec


def en_data(data: dict) -> dict:
    """The exam data with data/exam/en/*.json applied (validation ran on the zh data in load())."""
    import _exam_en

    EN_OVERLAY[0] = _exam_en.Overlay()
    EN_PENDING.clear()
    data = dict(data)
    data["questions"] = [en_put("questions", q["id"], q) for q in data["questions"]]
    data["qmap"] = {q["id"]: q for q in data["questions"]}
    data["explanations"] = {k: en_put("explanations", k, v) for k, v in data["explanations"].items()}
    data["mock"] = [en_put("mock", q["id"], q) for q in data["mock"]]
    data["timemachine"] = {k: en_put("timemachine", k, v) for k, v in data["timemachine"].items()}
    data["slide_cards_zh"] = data["slide_cards"]
    data["slide_cards"] = {k: en_put("slide_cards", k, v) for k, v in data["slide_cards"].items()}
    concepts = []
    for c in data["concepts"]:
        rec = en_put("concepts", c["id"], _exam_en.concept_record(c))
        concepts.append(dict(c, zh=rec["name"],
                             how=[dict(h, t=r["t"]) for h, r in zip(c["how"], rec["how"], strict=True)],
                             traps=[dict(t, desc=r["desc"]) for t, r in zip(c["traps"], rec["traps"], strict=True)]))
    data["concepts"] = concepts
    if data["concepts"]:
        data["concept_rule"] = en_put("concepts", "_rule", {"rule": data["concept_rule"]})["rule"]
    return data


def build(content_date: str | None = None) -> dict[str, str]:
    """Every exam/ output by file name (en/exam/ when LANG is "en"). Also fills NEW_LEDGER
    (page dates) and OG_CARDS (share card text); main() writes those to data/exam/. The
    English build runs after the zh build and reuses its dates."""
    data = load()
    if is_en():
        data = en_data(data)
    shell = split_template()
    if not is_en():
        LEDGER.clear()
        LEDGER.update(load_ledger())
        NEW_LEDGER.clear()
        OG_CARDS.clear()
    CONTENT_DATE[0] = content_date or date.today().isoformat()
    by_chapter: dict[int, list] = defaultdict(list)
    by_year: dict[int, list] = defaultdict(list)
    by_book: dict[str, list] = defaultdict(list)
    for q in data["questions"]:
        by_year[q["year"]].append(q)
        tag = data["tags"][q["id"]]
        for chap in tag["fitz"]:
            if chap not in data["chapters"]:
                raise SystemExit(f"{q['id']}: unknown chapter {chap}")
            by_chapter[chap].append(q)
        for book in tag.get("other", []):
            if book not in OTHER_BOOKS:
                raise SystemExit(f"{q['id']}: unknown book {book}")
            by_book[book].append(q)
    # Chapter and book pages list the newest exam first (user request
    # 2026-10-16); within a year the original question order is kept.
    for group in (*by_chapter.values(), *by_book.values()):
        group.sort(key=lambda q: (-q["year"], q["number"]))
    for qid in data["explanations"]:
        if not data["tags"][qid]["fitz"]:
            raise SystemExit(f"{qid} has an explanation but no Fitzpatrick chapter")
    # Every chapter with questions gets a page, and so does every chapter that has
    # notes but was never tested (batch 10, 2026-10-21); the hub ranking still lists
    # tested chapters only.
    pages: dict[int, list] = dict(by_chapter)
    for n in data["notes"]:
        pages.setdefault(n, [])
    CHAPTER_PAGES.clear()
    CHAPTER_PAGES.update(pages)
    client = json.dumps(client_data(data), ensure_ascii=False, separators=(",", ":")) + "\n"
    DATA_VERSION[0] = hashlib.sha256(client.encode("utf-8")).hexdigest()[:10]
    mock = json.dumps(mock_client_data(data), ensure_ascii=False, separators=(",", ":")) + "\n"
    MOCK_VERSION[0] = hashlib.sha256(mock.encode("utf-8")).hexdigest()[:10]
    searched = index_data(data)
    hub_index = search_index(searched, pages)
    index = json.dumps(hub_index, ensure_ascii=False, separators=(",", ":")) + "\n"
    SEARCH_VERSION[0] = hashlib.sha256(index.encode("utf-8")).hexdigest()[:10]
    files: dict[str, str] = {}
    total = len(data["questions"])
    hub_card = ("hub", {"kicker": "專科考試", "title": "皮膚科專科醫師考試", "subtitle": "重點整理及考題",
                        "foot": f"101–115 年 {total} 題 · Fitzpatrick 9e 章節重點"})
    files["index.html"] = hub_page(shell, data, by_chapter, by_year, by_book, hub_card)
    for n, qs in sorted(pages.items()):
        files[f"fitz-{n}.html"] = chapter_page(shell, data, data["chapters"][n], qs)
    for y, qs in sorted(by_year.items()):
        files[f"year-{y}.html"] = year_page(shell, data, y, qs)
    for b, qs in sorted(by_book.items()):
        files[f"{b}.html"] = book_page(shell, data, b, qs)
    files["practice.html"] = practice_page(shell, data, by_year, by_chapter, len(data["mock"]), hub_card)
    files["review.html"] = review_page(shell, hub_card)
    files["info.html"] = info_page(shell, hub_card)
    if data["slides"]:
        cards_url = quiz_url = ""
        cards = data["slide_cards"]
        if cards:
            targets = card_targets(cards)
            backrefs = card_backrefs(cards, targets)
            cards_json = json.dumps({card_slug(n): slide_card_html(c, targets, backrefs)
                                     for n, c in sorted(cards.items())},
                                    ensure_ascii=False, separators=(",", ":")) + "\n"
            cards_url = f"{ep('/exam/slide-cards.json')}?v={hashlib.sha256(cards_json.encode('utf-8')).hexdigest()[:10]}"
            files["slide-cards.json"] = cards_json
            quiz_json = json.dumps(slide_quiz(cards, slide_dx_meta(data["slides"])),
                                   ensure_ascii=False, separators=(",", ":")) + "\n"
            quiz_url = f"{ep('/exam/slide-quiz.json')}?v={hashlib.sha256(quiz_json.encode('utf-8')).hexdigest()[:10]}"
            files["slide-quiz.json"] = quiz_json
        # Shortened copies of card bullets are checked against the zh cards.
        patterns = load_slide_patterns(data.get("slide_cards_zh", cards))
        if is_en():
            patterns = {"patterns": [en_put("slide_patterns", "pattern:" + p["id"], p) for p in patterns["patterns"]],
                        "tables": [en_put("slide_patterns", "table:" + t["id"], t) for t in patterns["tables"]]}
        files["slides.html"] = slides_page(shell, data["slides"], hub_card, cards, cards_url, quiz_url, patterns)
    if data["concepts"]:
        by_part: dict[int, list] = defaultdict(list)
        for c in data["concepts"]:
            by_part[part_of(data, c["ch"])].append(c)
        # The English pages reuse the zh share card (page() ignores the text there).
        concepts_card = ("concepts", {} if is_en() else {
            "kicker": "專科考試 · 考點", "title": "考點總覽",
            "subtitle": f"歷屆考題拆成 {len(data['concepts'])} 個考點",
            "foot": "依出題次數排序 · 考法與常見陷阱"})
        cx_index = json.dumps(concepts_index(data, data["concepts"]), ensure_ascii=False,
                              separators=(",", ":")) + "\n"
        cx_url = f"{ep('/exam/concepts-index.json')}?v={hashlib.sha256(cx_index.encode('utf-8')).hexdigest()[:10]}"
        files["concepts.html"] = concepts_hub_page(shell, data, by_part, cx_url, concepts_card)
        for k, items in sorted(by_part.items()):
            files[f"concepts-p{k}.html"] = concepts_part_page(shell, data, k, items, sorted(by_part), concepts_card)
        files["concepts-index.json"] = cx_index
    files["exam-data.json"] = client
    files["search-index.json"] = index
    files["nav-search.json"] = json.dumps(nav_search(searched, pages, hub_index), ensure_ascii=False, separators=(",", ":")) + "\n"
    if data["mock"]:
        files["mock-data.json"] = mock
    return files


EXAM_STYLE = """<style data-exam-style>
.ex-main .crumbs{font-size:12.5px;color:var(--muted);margin-bottom:18px}
.ex-main .crumbs a{color:var(--teal-deep);font-weight:600;text-decoration:none}
.ex-sep{margin:0 6px;opacity:.5}
.ex-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.ex-kicker{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#0c5159;font-weight:700;margin:0 0 8px}
.ex-h1{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:28px;line-height:1.3;margin:0 0 12px}
.ex-h1-zh{display:block;font-size:19px;font-weight:600;color:var(--ink-2);margin-top:4px}
.ex-updated{white-space:nowrap}
.ex-h2{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:21px;margin:36px 0 14px}
.ex-main h3{font-weight:700;font-size:16px;margin:18px 0 8px}
.ex-lead{font-size:15.5px;line-height:1.9;color:var(--ink-2)}
.ex-meta{font-size:13px;color:var(--ink-2);line-height:1.8;margin:4px 0}
.ex-notice{background:#fff7ed;border:1px solid #fed7aa;border-radius:12px;padding:12px 16px;margin:18px 0;font-size:13px;color:#7c2d12;line-height:1.8}
.ex-notice a{color:#7c2d12;text-decoration:underline}
.ex-note{border-top:1px solid var(--line);padding-top:6px;margin-top:10px}
.ex-note h2{font-size:18px;font-weight:700;margin:18px 0 10px}
.ex-note p,.ex-note li{font-size:14.5px;line-height:1.85}
.ex-note ul{padding-left:20px;margin:6px 0}
.ex-ref{font-size:11.5px;color:#4d6358;background:#f1ece4;border-radius:6px;padding:1px 6px;margin-left:4px;white-space:nowrap;text-decoration:none}
.ex-cite{font-size:12px;color:var(--muted);margin:4px 0 12px}
.ex-table,.ex-rank{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0;background:#fff}
.ex-table th,.ex-table td,.ex-rank th,.ex-rank td{border:1px solid var(--border);padding:6px 9px;text-align:left;vertical-align:top}
.ex-table th,.ex-rank th{background:#f1ece4}
.ex-num{text-align:right;width:3.5em}
.ex-bar-cell{width:30%}
.ex-bar{display:block;height:9px;border-radius:9px;background:#7a9285}
.ex-hit{display:inline-block;font-size:11.5px;font-weight:600;color:#854d0e;background:#fef3c7;border-radius:9999px;padding:2px 10px;margin-left:6px;vertical-align:middle}
.ex-hit a{color:#854d0e}
.ex-badge{font-size:10.5px;font-weight:700;color:#14532d;background:#dcfce7;border-radius:9999px;padding:1px 7px}
.ex-count{font-size:12px;color:var(--muted)}
.ex-part{border:1px solid var(--border);border-radius:12px;background:#fff;margin:8px 0;padding:8px 14px}
.ex-part summary{cursor:pointer;font-weight:700;font-size:14px}
.ex-chapter-list{list-style:none;padding:0;margin:8px 0;font-size:14px;line-height:1.9}
.ex-chapter-list a{color:var(--teal-deep)}
.ex-year-links{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0}
.ex-year-links a{display:inline-block;border:1px solid var(--border);border-radius:9999px;padding:4px 14px;text-decoration:none;font-weight:600;color:var(--teal-deep)}
.ex-none{color:var(--muted)}
.ex-toolbar,.ex-exam-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:14px 0}
.ex-exam-bar[hidden]{display:none}
.ex-toolbar button,.ex-exam-bar button,.ex-actions button{border:1px solid #4d6358;border-radius:9999px;padding:6px 14px;font-size:13px;font-weight:600;background:#fff;color:#4d6358;cursor:pointer}
.ex-mode[aria-pressed="true"]{background:#4d6358;color:#fff}
.ex-toolbar-hint{font-size:12px;color:var(--muted)}
.ex-timer{font-family:Inter,ui-monospace,monospace;font-size:15px;font-weight:700;min-width:4.5em}
.ex-score{font-weight:700;color:#0c5159}
.ex-q{background:#fff;border:1px solid var(--border);border-radius:14px;padding:16px 18px;margin:14px 0}
.ex-q-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;font-size:12px;color:var(--muted);margin-bottom:8px}
.ex-q-no a{color:var(--teal-deep);font-weight:700}
.ex-chips{display:flex;flex-wrap:wrap;gap:4px}
.ex-chip{font-size:11px;font-weight:600;border-radius:9999px;padding:1px 8px;background:#f1ece4;color:#4d6358;text-decoration:none}
.ex-chip-on{background:#4d6358;color:#fff}
.ex-chip-book{background:#ede9fe;color:#5b21b6}
.ex-stem{font-size:15px;line-height:1.85;font-weight:600;margin:0 0 8px}
.ex-stmts{list-style:none;padding:0;margin:0 0 8px;font-size:14px;line-height:1.8}
.ex-stmt-id{font-weight:700;margin-right:6px}
.ex-opts{border:0;padding:0;margin:0}
.ex-opt{display:flex;gap:8px;align-items:flex-start;border:1px solid var(--line);border-radius:10px;padding:7px 10px;margin:5px 0;font-size:14px;line-height:1.7;cursor:pointer}
.ex-opt input{margin-top:6px}
.ex-opt-key{font-weight:700;min-width:1.2em}
.ex-actions{display:none;align-items:center;gap:8px;margin-top:10px}
.ex-result{font-weight:700}
.ex-reveal{margin-top:12px;border-top:1px dashed var(--border);padding-top:10px}
.ex-answer{font-size:14px;margin:0 0 6px}
.ex-flag{margin-left:8px;font-size:12px;color:#854d0e;background:#fef3c7;border-radius:6px;padding:1px 6px}
.ex-summary{font-size:14px;font-weight:600;margin:6px 0}
.ex-items{list-style:none;padding:0;margin:0}
.ex-items li{display:grid;grid-template-columns:2em auto 1fr;gap:4px 8px;font-size:13.5px;line-height:1.75;padding:6px 0;border-bottom:1px solid var(--line)}
.ex-item-key{font-weight:700}
.ex-item-label{font-size:11.5px;font-weight:700;border-radius:6px;padding:1px 6px;height:fit-content}
.ex-ok .ex-item-label{background:#dcfce7;color:#14532d}
.ex-no .ex-item-label{background:#fee2e2;color:#7f1d1d}
.ex-item-text{grid-column:3}
.ex-item-refs{grid-column:3;font-size:11.5px}
.ex-warn{font-size:12.5px;color:#854d0e;background:#fffbeb;border-radius:8px;padding:6px 10px;margin:8px 0 0}
.ex-flag-note{font-size:12.5px;color:#475569;background:#f8fafc;border-radius:8px;padding:6px 10px;margin:8px 0 0}
.ex-flag-tag{display:inline-block;font-size:11px;font-weight:700;color:#0c5159;margin-right:6px}
.ex-dispute{border:1px solid #f0c27b;border-left:4px solid #d97706;background:#fffbeb;border-radius:8px;padding:8px 12px;margin:10px 0 0;font-size:13.5px;line-height:1.75}
.ex-dispute p{margin:4px 0}.ex-dispute-h{font-weight:700;color:#92400e}
.ex-sources{margin:4px 0 0;padding-left:20px;font-size:12.5px}.ex-sources a{color:#0c5159}
.ex-ref-mckee{background:#f3e8ff;color:#5b21b6}
.ex-tm{border:1px solid #bfdbfe;border-left:4px solid #2563eb;background:#eff6ff;border-radius:8px;padding:8px 12px;margin:10px 0 0;font-size:13.5px;line-height:1.75;color:#1e293b;overflow-wrap:anywhere}
.ex-tm p{margin:4px 0}.ex-tm-h{font-weight:700;color:#1e40af}
.ex-tm-rows{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 12px;margin:4px 0}
.ex-tm-rows dt{font-weight:700;color:#1e3a8a;white-space:nowrap}.ex-tm-rows dd{margin:0}
.ex-tm-level{display:inline-block;font-size:12px;font-weight:700;border-radius:6px;padding:0 7px;margin-right:6px}
.ex-tm-same{background:#dcfce7;color:#14532d}.ex-tm-diff{background:#fee2e2;color:#7f1d1d}
.ex-tm-src-h{font-weight:700;font-size:12.5px;color:#1e3a8a}.ex-tm .ex-sources a{color:#1d4ed8}
@media (max-width:560px){.ex-tm-rows{grid-template-columns:minmax(0,1fr);gap:0}.ex-tm-rows dd{margin-bottom:6px}}
/* a long McKee reference inside the notes must wrap, or it widens the page on phones */
.ex-note .ex-ref{white-space:normal;overflow-wrap:anywhere}
.ex-links{border:1px solid var(--border);border-radius:12px;padding:10px 14px;margin:14px 0;background:#fff}
.ex-links ul{margin:4px 0 8px;padding-left:20px;font-size:14px;line-height:1.8}.ex-links a{color:var(--teal-deep);text-decoration:underline;text-underline-offset:2px}.ex-links-name{font-weight:700;font-size:13.5px;margin:8px 0 0}
.ex-progress-bar{flex-wrap:wrap;gap:10px;align-items:center}
.ex-table-wrap{overflow-x:auto}
.ex-progress{width:100%;border-collapse:collapse;font-size:13.5px;margin:8px 0;background:#fff;min-width:640px}
.ex-progress th,.ex-progress td{border:1px solid var(--border);padding:6px 8px;text-align:left;vertical-align:middle}
.ex-progress thead th{background:#f1ece4;font-size:12.5px;white-space:nowrap}
.ex-progress tbody th{font-weight:500}.ex-progress tbody th a{color:var(--teal-deep)}
.ex-progress .ex-num,.ex-pg-date,.ex-pg-readcell{white-space:nowrap;text-align:center}
.ex-progress tr.ex-none th{color:var(--muted)}
.ex-pg-low{color:#b91c1c;font-weight:700}
.ex-pending{font-size:13px;color:var(--muted)}
body.ex-quiz .ex-actions{display:flex}
body.ex-quiz .ex-q:not(.ex-done) .ex-reveal{display:none}
.ex-q.ex-done .ex-opt[data-correct]{border-color:#16a34a;background:#f0fdf4}
.ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){border-color:#dc2626;background:#fef2f2}
body:not(.ex-quiz) .ex-opt[data-correct]{border-color:#16a34a;background:#f0fdf4}
body:not(.ex-quiz) .ex-opt input{display:none}
:root[data-theme="dark"] .ex-q,:root[data-theme="dark"] .ex-part,:root[data-theme="dark"] .ex-table,:root[data-theme="dark"] .ex-rank{background:#24211c;border-color:#3a352c}
:root[data-theme="dark"] .ex-table th,:root[data-theme="dark"] .ex-rank th{background:#3a352c;color:#f5efe6}
:root[data-theme="dark"] .ex-table td,:root[data-theme="dark"] .ex-rank td,:root[data-theme="dark"] .ex-opt,:root[data-theme="dark"] .ex-items li{border-color:#3a352c}
:root[data-theme="dark"] .ex-ref,:root[data-theme="dark"] .ex-chip{background:#3a352c;color:#cfe0d6}
:root[data-theme="dark"] .ex-chip-on{background:#a4b5a8;color:#16140f}
:root[data-theme="dark"] .ex-chip-book{background:#2e1065;color:#ddd6fe}
:root[data-theme="dark"] .ex-notice{background:#3a2818;color:#fed7aa;border-color:#9a3412}
:root[data-theme="dark"] .ex-notice a{color:#fed7aa}
:root[data-theme="dark"] .ex-mock-notice{background:#3a2818;color:#fed7aa;border-color:#9a3412}
:root[data-theme="dark"] .ex-mock-tag{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .ex-hit,:root[data-theme="dark"] .ex-flag,:root[data-theme="dark"] .ex-warn{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .ex-dispute{background:#332a14;border-color:#92400e;color:#fde68a}
:root[data-theme="dark"] .ex-dispute-h{color:#fcd34d}:root[data-theme="dark"] .ex-sources a{color:#fde68a}
:root[data-theme="dark"] .ex-flag-note{background:#24211c;color:#d6d3cd}:root[data-theme="dark"] .ex-flag-tag{color:#a4d4c4}
:root[data-theme="dark"] .ex-ref-mckee{background:#2e1065;color:#ddd6fe}
:root[data-theme="dark"] .ex-tm{background:#172036;border-color:#1e3a8a;border-left-color:#60a5fa;color:#dbeafe}
:root[data-theme="dark"] .ex-tm-h,:root[data-theme="dark"] .ex-tm-rows dt,:root[data-theme="dark"] .ex-tm-src-h{color:#93c5fd}
:root[data-theme="dark"] .ex-tm .ex-sources a{color:#bfdbfe}
:root[data-theme="dark"] .ex-tm-same{background:#14532d;color:#dcfce7}:root[data-theme="dark"] .ex-tm-diff{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .ex-links,:root[data-theme="dark"] .ex-progress{background:#24211c;border-color:#3a352c}
:root[data-theme="dark"] .ex-progress th,:root[data-theme="dark"] .ex-progress td{border-color:#3a352c}
:root[data-theme="dark"] .ex-progress thead th{background:#3a352c;color:#f5efe6}
:root[data-theme="dark"] .ex-pg-low{color:#fca5a5}
:root[data-theme="dark"] .ex-hit a{color:#fde68a}
:root[data-theme="dark"] .ex-badge,:root[data-theme="dark"] .ex-ok .ex-item-label{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-no .ex-item-label{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .ex-kicker,:root[data-theme="dark"] .ex-score,:root[data-theme="dark"] .ex-main .crumbs a,:root[data-theme="dark"] .ex-q-no a,:root[data-theme="dark"] .ex-chapter-list a{color:#a4b5a8}
:root[data-theme="dark"] .ex-toolbar button,:root[data-theme="dark"] .ex-exam-bar button,:root[data-theme="dark"] .ex-actions button{background:transparent;color:#a4b5a8;border-color:#a4b5a8}
:root[data-theme="dark"] .ex-mode[aria-pressed="true"]{background:#a4b5a8;color:#16140f}
:root[data-theme="dark"] .ex-bar{background:#a4b5a8}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt[data-correct],:root[data-theme="dark"] body:not(.ex-quiz) .ex-opt[data-correct]{background:#12301d;border-color:#16a34a}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){background:#3a1a1a;border-color:#dc2626}
.ex-h2-sm{font-size:17px;margin:20px 0 6px}
.ex-refs{font-size:14px;line-height:1.9;padding-left:22px;margin:0 0 8px}
.ex-list{font-size:14px;line-height:1.9;padding-left:22px;margin:6px 0;list-style:disc}
.ex-list li::marker{color:var(--teal-deep)}
.ex-info-banner{display:flex;align-items:center;gap:10px 14px;flex-wrap:wrap;margin:14px 0 22px;padding:12px 16px;border:1px solid #cfe3d9;border-left:4px solid #4d6358;border-radius:12px;background:#eef6f2;text-decoration:none;color:var(--ink)}
.ex-info-banner:hover{background:#e3f0e9}
.ex-info-banner-k{font-weight:700;color:#4d6358;font-size:15px}
.ex-info-banner-t{font-size:13.5px;color:var(--ink-2);flex:1 1 220px}
.ex-info-banner-go{font-weight:700;color:#4d6358}
:root[data-theme="dark"] .ex-info-banner{background:#1f2a25;border-color:#3b4d44;border-left-color:#a4b5a8}
:root[data-theme="dark"] :is(.ex-info-banner-k,.ex-info-banner-go){color:#a4b5a8}
.ex-main[data-exam-page="info"] :is(.ex-meta,.ex-lead,.ex-list) a{color:var(--teal-deep);text-decoration:underline;text-underline-offset:2px}
:root[data-theme="dark"] .ex-main[data-exam-page="info"] :is(.ex-meta,.ex-lead,.ex-list) a{color:#a4b5a8}
.ex-cta{display:inline-block;border-radius:9999px;padding:6px 16px;background:#4d6358;color:#fff;font-weight:700;text-decoration:none}
.ex-fieldset{border:1px solid var(--border);border-radius:12px;padding:10px 14px;margin:10px 0}
.ex-fieldset legend{font-weight:700;font-size:14px;padding:0 4px}
.ex-fieldset:disabled{opacity:.55}
.ex-mock-note{font-size:12.5px;color:var(--ink-2);line-height:1.7;margin:6px 0 2px}
.ex-mock-tag{font-size:11px;font-weight:700;border-radius:9999px;padding:1px 8px;background:#fef3c7;color:#854d0e}
.ex-mock-notice{background:#fff7ed;border:1px solid #fed7aa;border-radius:12px;padding:10px 14px;margin:0 0 14px;font-size:13px;font-weight:600;color:#7c2d12;line-height:1.7}
.ex-checks{display:flex;flex-wrap:wrap;gap:6px 14px}
.ex-check{font-size:14px;display:inline-flex;align-items:center;gap:4px;margin-right:12px}
.ex-chap-pick[hidden]{display:none}
.ex-chap-part{border-top:1px solid var(--border);padding:8px 0}
.ex-chap-part summary{cursor:pointer;font-size:14px;font-weight:600;line-height:1.6}
.ex-chap-list{display:grid;gap:8px;padding:8px 0 4px}
.ex-chap-list .ex-check{align-items:flex-start;gap:8px;line-height:1.5}
.ex-chap-list .ex-check input{margin-top:4px;flex:none}
.ex-chap-n{font-size:12.5px;font-weight:400;color:var(--ink-2)}
.ex-part-all{justify-self:start;font-size:13px;border:1px solid var(--border);border-radius:9999px;padding:4px 12px;background:transparent;color:inherit;cursor:pointer}
.ex-select{border:1px solid var(--border);border-radius:8px;padding:4px 8px;font-size:14px;background:#fff;color:inherit}
:root[data-theme="dark"] .ex-cta{background:#a4b5a8;color:#16140f}
:root[data-theme="dark"] .ex-select{background:#24211c;border-color:#3a352c}
.ex-layout{max-width:48rem;margin:0 auto;padding:3rem 1.25rem 4rem}
.ex-content{min-width:0}
.ex-toc-side{display:none}
@media (min-width:1100px){.ex-layout{max-width:76rem;display:grid;grid-template-columns:250px minmax(0,48rem);gap:44px;justify-content:center}.ex-toc-side{display:block;position:sticky;top:84px;align-self:start;max-height:calc(100vh - 110px);overflow:auto}.ex-toc-mobile{display:none}}
.ex-toc{border:1px solid var(--border);border-radius:12px;background:#fff;padding:10px 14px;margin-bottom:16px;font-size:13px}
.ex-toc summary{font-weight:700;cursor:pointer}
.ex-toc ol{margin:6px -6px 0;padding-left:0;line-height:1.45;list-style:none}
.ex-toc li{margin:0}
.ex-toc a{display:block;color:var(--teal-deep);text-decoration:none;padding:3px 6px;border-radius:6px;overflow-wrap:break-word;scroll-margin:8px}
.ex-toc a:hover{background:rgba(77,99,88,.08)}
.ex-toc a:focus-visible{outline:2px solid var(--teal-deep);outline-offset:1px}
.ex-toc a[aria-current="location"]{background:#e3ece5;color:var(--ink);font-weight:600}
@media (max-width:1099px),(pointer:coarse){.ex-toc a{padding:7px 8px;min-height:32px;box-sizing:border-box}}
.ex-toc-qs{font-weight:700;margin-top:4px;border-top:1px solid var(--line);padding-top:4px}
.ex-note ul{list-style:disc;padding-left:22px}
.ex-note li{margin:4px 0}
mark.ex-key{background:linear-gradient(transparent 42%,#fde9a8 42%);color:inherit;padding:0 1px}
.ex-qref{font-size:10.5px;margin-left:3px;vertical-align:super;white-space:nowrap;color:#b45309;font-weight:600}
.ex-trap{border-left:4px solid #f87171;background:#fef5f5;border-radius:8px;padding:8px 12px;margin:10px 0;font-size:14px;line-height:1.8}
.ex-trap>strong:first-child{display:inline-block;background:#ef5350;color:#fff;border-radius:6px;font-size:11px;padding:0 7px;margin-right:8px}
.ex-n{font-family:Inter,ui-monospace,monospace;font-weight:700;color:#0c5159;white-space:nowrap}
.ex-notes-tools{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:6px 0 14px;font-size:12px;color:var(--muted)}
.ex-legend{display:inline-flex;flex-wrap:wrap;gap:4px 12px;align-items:center}
.ex-legend-trap{border-left:3px solid #f87171;background:#fef5f5;padding:0 6px;border-radius:4px}
:root[data-theme="dark"] .ex-toc{background:#24211c;border-color:#3a352c}
:root[data-theme="dark"] .ex-toc a{color:#a4b5a8}
:root[data-theme="dark"] .ex-toc a:hover{background:rgba(164,181,168,.1)}
:root[data-theme="dark"] .ex-toc a[aria-current="location"]{background:rgba(164,181,168,.2);color:#eef3ef}
:root[data-theme="dark"] mark.ex-key{background:linear-gradient(transparent 42%,rgba(234,179,8,.32) 42%)}
:root[data-theme="dark"] .ex-qref{color:#f2c14e}
:root[data-theme="dark"] .ex-trap,:root[data-theme="dark"] .ex-legend-trap{background:rgba(127,29,29,.3);border-left-color:#b45454;color:inherit}
:root[data-theme="dark"] .ex-trap>strong:first-child{background:#c24141;color:#fff}
:root[data-theme="dark"] .ex-n{color:#a4b5a8}
.ex-note{scroll-margin-top:80px}
.ex-note:target{animation:ex-flash 2.6s ease-out 1}
@keyframes ex-flash{0%,35%{background:#fef3c7;box-shadow:0 0 0 8px #fef3c7}100%{background:transparent;box-shadow:0 0 0 8px transparent}}
:root[data-theme="dark"] .ex-note:target{animation-name:ex-flash-dark}
@keyframes ex-flash-dark{0%,35%{background:#332a14;box-shadow:0 0 0 8px #332a14}100%{background:transparent;box-shadow:0 0 0 8px transparent}}
@media (prefers-reduced-motion:reduce){.ex-note:target{animation:none}}
.ex-search{margin:20px 0 6px}
.ex-search[hidden],.ex-search-results[hidden],.ex-more-wrap[hidden],.ex-rank tr[hidden]{display:none}
.ex-search-label{display:block;font-weight:700;font-size:14.5px;margin:0 0 6px}
.ex-search-input{display:block;width:100%;box-sizing:border-box;border:1.5px solid #4d6358;border-radius:12px;padding:10px 14px;font-size:16px;line-height:1.4;background:#fff;color:inherit}
.ex-search-input:focus{outline:2px solid #0c5159;outline-offset:2px}
.ex-search-hint{font-size:12px;color:var(--muted);margin:6px 0 0;line-height:1.7}
.ex-search-status{font-size:13px;color:var(--ink-2);margin:4px 0 0}
.ex-search-status:empty{display:none}
.ex-search-results{border:1px solid var(--border);border-radius:12px;background:#fff;margin-top:8px;max-height:min(62vh,560px);overflow:auto;overscroll-behavior:contain}
.ex-s-group+.ex-s-group{border-top:1px solid var(--line)}
.ex-s-ch{font-size:12.5px;font-weight:700;color:#0c5159;padding:8px 14px 2px;margin:0}
.ex-s-opt{display:block;position:relative;padding:6px 14px 7px;text-decoration:none;color:inherit;font-size:14px;line-height:1.6}
.ex-s-opt:hover,.ex-s-opt[aria-selected="true"]{background:#f1ece4}
.ex-s-opt[aria-selected="true"]{box-shadow:inset 3px 0 0 #4d6358}
.ex-s-sec{font-weight:600;color:var(--teal-deep)}
.ex-s-hit{display:block;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.ex-s-more{font-size:12px;color:var(--muted);padding:0 14px 8px;margin:0}
.ex-more-wrap{display:flex;flex-direction:column;align-items:center;gap:6px;margin:8px 0 16px}
.ex-more-count{font-size:12.5px;color:var(--muted)}
.ex-more{flex:none;white-space:nowrap;border:1px solid #4d6358;border-radius:9999px;padding:6px 20px;font-size:13px;font-weight:600;background:#fff;color:#4d6358;cursor:pointer}
.ex-hub-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:22px 0 6px}
.sl-summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0 6px}
.sl-summary p{margin:0;border:1px solid var(--line);border-radius:12px;padding:10px 14px;background:rgba(77,99,88,.05)}
.sl-summary b{display:block;font-size:24px;color:#0c5159}
.sl-summary span{font-size:12.5px;color:var(--ink-2)}
.sl-notes{font-size:13.5px;line-height:1.8}
.sl-tools{margin:20px 0 6px}
.sl-tools[hidden],.sl-filter[hidden],.sl-empty[hidden],.sl-table tr[hidden],.sl-ch[hidden]{display:none}
.sl-status{font-size:13px;color:var(--ink-2);margin:4px 0 0}
.sl-status:empty{display:none}
.sl-table th[scope="row"]{font-weight:600}
.sl-dx th[scope="row"]{width:auto}
.sl-dx td.ex-num{width:5.5em}
.sl-h2 .ex-count{margin-left:8px;font-weight:400}
@media (max-width:639px){.sl-dx thead,.sl-list thead{display:none}.sl-dx,.sl-list{border:0}.sl-dx tr,.sl-list tr{display:block;border:1px solid var(--border);border-width:1px 0 0;padding:8px 0}.sl-dx th,.sl-dx td,.sl-list th,.sl-list td{display:block;border:0;padding:2px 6px;width:auto;min-width:0}.sl-dx td:nth-child(2)::before{content:"考過 "}.sl-dx td:nth-child(2)::after{content:" 年"}.sl-dx td.ex-num{width:auto;text-align:left;font-size:12.5px;color:var(--ink-2)}.sl-list td:nth-child(2)::before{content:"玻片題 ";font-size:12px;color:var(--muted)}.sl-list td:nth-child(3)::before{content:"照片題 ";font-size:12px;color:var(--muted)}.sl-dx th[scope="row"],.sl-list th[scope="row"]{width:auto;background:none}.sl-dx .sl-card-row>td{padding:10px 8px}.sl-card-row .sl-card-f,.sl-quiz .sl-card-f{grid-template-columns:1fr}}
:root[data-theme="dark"] .sl-dx tr,:root[data-theme="dark"] .sl-list tr{border-color:#3a352c}
.sl-sub{display:block;font-size:12px;font-weight:400;color:var(--muted);margin-top:2px}
.sl-hit{display:inline-block;white-space:nowrap;font-size:12px;line-height:1.5;padding:0 7px;margin:1px 4px 1px 0;border-radius:9999px;background:#e3ebe6;color:#24403a;font-variant-numeric:tabular-nums}
.sl-item{display:block;font-size:12.5px}
.sl-off{font-size:12.5px;color:var(--muted)}
.sl-list td:not(:first-child){min-width:7em}
.sl-filter{display:inline-flex;margin:4px 0 8px}
.sl-sort{display:inline-flex;margin:0 0 8px}
.sl-about{margin:8px 0 14px;border:1px solid var(--line);border-radius:10px;padding:6px 12px}
.sl-about>summary{cursor:pointer;font-weight:600;color:#0c5159}
.sl-about .sl-notes{margin:8px 0 2px}
.sl-tabs{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 10px}
.sl-tabs[hidden]{display:none}
.sl-tabs button{font:inherit;font-size:14px;font-weight:600;padding:6px 14px;border:1px solid #0c5159;border-radius:9999px;background:#fff;color:#0c5159;cursor:pointer}
.sl-tabs button span{margin-left:6px;font-weight:500;opacity:.75}
.sl-tabs button[aria-selected="true"]{background:#0c5159;color:#fff}
.sl-hy{display:inline-flex;gap:6px;align-items:center;margin:6px 0 0;font-size:14px}
.sl-zh{margin-left:6px;font-weight:500;color:var(--ink-2);font-size:13.5px}
.sl-dx .sl-card-btn,.sl-dx .sl-rec-btn{float:right;margin:0 0 0 8px}
.sl-rec-btn{font:inherit;font-size:12.5px;font-weight:600;line-height:1.4;padding:3px 12px;border:1px solid var(--line);border-radius:9999px;background:transparent;color:var(--ink-2);cursor:pointer}
.sl-rec-btn[hidden]{display:none}
.sl-rec-btn[aria-expanded="true"]{background:var(--line)}
.sl-more{display:block;clear:both;margin-top:4px;font-weight:400;font-size:13px}
.sl-k{display:inline-block;font-size:12px;color:var(--muted);margin:2px 6px 0 0}
.sl-k~.sl-k{margin-left:6px}
.sl-js .sl-more{display:none}
.sl-js tr.sl-open .sl-more{display:block}
.sl-grp-t{font-weight:700}
.sl-grp-btn{all:unset;cursor:pointer;display:flex;align-items:baseline;gap:6px;width:100%}
.sl-grp-btn::before{content:"▾";font-size:12px}
.sl-grp-btn[aria-expanded="false"]::before{content:"▸"}
.sl-grp-btn:focus-visible{outline:2px solid #0c5159;outline-offset:2px}
.sl-dx tr.sl-folded{display:none}
.sl-sort[hidden]{display:none}
.sl-grp>th{background:rgba(12,81,89,.07);color:#0c5159;font-size:13.5px;font-weight:700;padding:7px 10px;text-align:left}
.sl-grp .ex-count{margin-left:8px;font-weight:600}
.sl-card-btn{display:block;margin:6px 0 0;font:inherit;font-size:12.5px;font-weight:600;line-height:1.4;padding:3px 12px;border:1px solid #0c5159;border-radius:9999px;background:#fff;color:#0c5159;cursor:pointer}
.sl-card-btn[aria-expanded="true"]{background:#0c5159;color:#fff}
.sl-card-btn[hidden]{display:none}
.sl-card-row>td{background:rgba(77,99,88,.05);padding:12px 14px}
.sl-card-h{margin:0 0 4px;font-weight:700;font-size:15px}
.sl-card-h span{font-weight:600;color:var(--ink-2);margin-left:4px}
.sl-card-f{display:grid;grid-template-columns:7.5em 1fr;gap:2px 12px;border-top:1px solid var(--line);padding:6px 0}
.sl-card-f h4,.sl-card-f h3{margin:0;font-size:13px;color:#0c5159}
.sl-card-f ul{margin:0;padding-left:1.1em}
.sl-card-f li{margin:0 0 2px}
.sl-ref{font-size:11.5px;color:var(--muted);white-space:nowrap}
.sl-card-foot{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;border-top:1px solid var(--line);margin:0;padding-top:6px;font-size:12.5px}
.sl-card-src{color:var(--muted)}
.sl-card-err{margin:0;color:#9a3412;font-size:13px}
.sl-xref{color:inherit;text-decoration:underline;text-decoration-color:#0c5159;text-underline-offset:2px}
.sl-backref{margin:4px 0 0;font-size:12.5px;color:var(--ink-2)}
@media (min-width:640px){.sl-card-f>.sl-backref{grid-column:2}}
.sl-quiz [hidden]{display:none}
.sl-card-row{scroll-margin-top:80px}
.sl-dx tr[data-s]{scroll-margin-top:80px}
.sl-tools.sl-off,.sl-empty.sl-off{display:none}
.sl-quiz-opts{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin:8px 0}
.sl-quiz-start,.sl-quiz-bar button{font:inherit;font-size:14px;font-weight:600;padding:6px 16px;border:1px solid #0c5159;border-radius:9999px;background:#fff;color:#0c5159;cursor:pointer}
.sl-quiz-start,.sl-quiz-reveal{background:#0c5159;color:#fff}
.sl-quiz-bar button[hidden]{display:none}
.sl-quiz-status{margin:6px 0;font-size:13.5px;color:var(--ink-2)}
.sl-quiz-q{border:1px solid var(--line);border-radius:12px;padding:8px 14px 12px;background:rgba(77,99,88,.05)}
.sl-quiz-ans{border-top:2px solid #0c5159;margin-top:6px;padding-top:8px}
.sl-quiz-ans:focus{outline:none}
.sl-quiz-name{font-size:17px}
.sl-quiz-meta{margin:2px 0 0;font-size:13px}
.sl-quiz-bar{margin-top:10px}
.sl-pat-nav{display:flex;flex-wrap:wrap;gap:6px 8px;list-style:none;margin:10px 0 4px;padding:0}
.sl-pat-nav li{margin:0;border:1px solid var(--line);border-radius:9999px;padding:2px 10px;font-size:13.5px}
.sl-pat-nav a{color:#0c5159;font-weight:600;text-decoration:none}
.sl-pat-nav .ex-count{margin-left:2px}
.sl-pat-sec h3.sl-pat-h3{font-family:'Noto Serif TC',Georgia,serif;font-size:17.5px;margin:30px 0 6px;scroll-margin-top:80px}
.sl-pat-h3 .ex-count{margin-left:8px}
.sl-pat-def{margin:0 0 8px;padding:6px 12px;border-radius:8px;background:rgba(77,99,88,.07);font-size:14px}
.sl-pat,.sl-cmp{font-size:13.5px}
.sl-pat th,.sl-pat td,.sl-cmp th,.sl-cmp td{vertical-align:top;text-align:left}
.sl-pat th[scope="row"]{width:13em}
.sl-pat th[scope="row"] .sl-zh{display:block;font-weight:400}
.sl-cmp{min-width:44em}
.sl-cmp th[scope="row"]{width:7.5em;min-width:7.5em;position:sticky;left:0;z-index:1}
.sl-cmp thead th:first-child{position:sticky;left:0;z-index:2}
.sl-none{color:var(--muted)}
@media (max-width:639px){.sl-pat thead{display:none}.sl-pat,.sl-pat tbody,.sl-pat tr,.sl-pat th,.sl-pat td{display:block;width:auto}.sl-pat{border:0}.sl-pat tr{border-top:1px solid var(--line);padding:8px 0}.sl-pat th[scope="row"],.sl-pat td{border:0;padding:2px 4px;width:auto;background:none}.sl-pat td:nth-child(2)::before{content:"為什麼算：";font-weight:700;color:#0c5159}.sl-pat td:nth-child(3)::before{content:"怎麼分：";font-weight:700;color:#0c5159}.sl-cmp th[scope="row"]{width:4.6em;min-width:4.6em;padding:6px 5px;font-size:12.5px}.sl-cmp{min-width:40em}}
:root[data-theme="dark"] .sl-pat-nav a,:root[data-theme="dark"] .sl-pat td::before{color:#a4b5a8}
:root[data-theme="dark"] .sl-pat-nav li{border-color:#3a352c}
:root[data-theme="dark"] .sl-pat-def{background:rgba(164,181,168,.08)}
:root[data-theme="dark"] .sl-xref{text-decoration-color:#a4b5a8}
:root[data-theme="dark"] .sl-quiz-q{border-color:#3a352c;background:rgba(164,181,168,.06)}
:root[data-theme="dark"] .sl-quiz-ans{border-color:#a4b5a8}
:root[data-theme="dark"] .sl-quiz-start,:root[data-theme="dark"] .sl-quiz-bar button{background:transparent;border-color:#a4b5a8;color:#a4b5a8}
:root[data-theme="dark"] .sl-quiz-start,:root[data-theme="dark"] .sl-quiz-reveal{background:#a4b5a8;color:#1d1b17}
:root[data-theme="dark"] .sl-summary p{border-color:#3a352c}
:root[data-theme="dark"] .sl-summary b{color:#a4b5a8}
:root[data-theme="dark"] .sl-hit{background:#3a352c;color:#e8e1d6}
:root[data-theme="dark"] .sl-card-btn{background:transparent;border-color:#a4b5a8;color:#a4b5a8}
:root[data-theme="dark"] .sl-card-btn[aria-expanded="true"]{background:#a4b5a8;color:#1d1b17}
:root[data-theme="dark"] .sl-card-row>td{background:rgba(164,181,168,.06)}
:root[data-theme="dark"] .sl-card-f,:root[data-theme="dark"] .sl-card-foot{border-color:#3a352c}
:root[data-theme="dark"] .sl-card-f h4,:root[data-theme="dark"] .sl-card-f h3{color:#a4b5a8}
:root[data-theme="dark"] .sl-card-err{color:#fdba74}
:root[data-theme="dark"] .sl-grp>th{background:rgba(164,181,168,.1);color:#a4b5a8}
:root[data-theme="dark"] .sl-tabs button{background:transparent;border-color:#a4b5a8;color:#a4b5a8}
:root[data-theme="dark"] .sl-tabs button[aria-selected="true"]{background:#a4b5a8;color:#1d1b17}
:root[data-theme="dark"] .sl-about{border-color:#3a352c}
:root[data-theme="dark"] .sl-about>summary{color:#a4b5a8}
:root[data-theme="dark"] .sl-rec-btn{border-color:#3a352c;color:#c9c0b3}
:root[data-theme="dark"] .sl-rec-btn[aria-expanded="true"]{background:#3a352c}
.ex-hub-card{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:14px;padding:4px 18px 14px;background:rgba(77,99,88,.05)}
.ex-hub-card .ex-h2{margin-top:12px}
.ex-hub-card .ex-meta:last-child{margin-top:auto;padding-top:6px}
:root[data-theme="dark"] .ex-search-input{background:#24211c;border-color:#a4b5a8}
:root[data-theme="dark"] .ex-search-input:focus{outline-color:#a4b5a8}
:root[data-theme="dark"] .ex-search-results{background:#24211c;border-color:#3a352c}
:root[data-theme="dark"] .ex-s-group+.ex-s-group{border-color:#3a352c}
:root[data-theme="dark"] .ex-s-ch,:root[data-theme="dark"] .ex-s-sec{color:#a4b5a8}
:root[data-theme="dark"] .ex-s-opt:hover,:root[data-theme="dark"] .ex-s-opt[aria-selected="true"]{background:#3a352c}
:root[data-theme="dark"] .ex-s-opt[aria-selected="true"]{box-shadow:inset 3px 0 0 #a4b5a8}
:root[data-theme="dark"] .ex-more{background:transparent;color:#a4b5a8;border-color:#a4b5a8}
.ex-q{scroll-margin-top:80px}
.ex-answer-bar{display:none;flex-wrap:wrap;align-items:center;gap:8px;margin:2px 0 14px;padding:8px 12px;border:1px dashed var(--border);border-radius:12px;font-size:13px}
body.ex-quiz .ex-answer-bar:not([hidden]){display:flex}
.ex-answer-count{font-weight:700;color:#0c5159;margin-right:4px}
.ex-answer-bar button{border:1px solid #4d6358;border-radius:9999px;padding:4px 12px;font-size:12.5px;font-weight:600;background:#fff;color:#4d6358;cursor:pointer}
.ex-answer-bar button[aria-pressed="true"]{background:#4d6358;color:#fff}
.ex-answer-bar button:disabled{opacity:.45;cursor:default}
body.ex-quiz .ex-q.ex-hide{display:none}
.ex-resume{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:40;display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;width:max-content;max-width:calc(100% - 32px);box-sizing:border-box;background:#2f3b35;color:#fff;border-radius:12px;padding:8px 8px 8px 14px;font-size:13px;line-height:1.5;box-shadow:0 6px 20px rgba(0,0,0,.18)}
.ex-resume button{border:0;background:transparent;color:#fde9a8;font:inherit;font-weight:700;cursor:pointer;padding:4px 6px;text-decoration:underline;text-underline-offset:2px}
.ex-resume .ex-resume-close{text-decoration:none;font-size:18px;line-height:1;color:#fff}
@media (max-width:767px){.ex-resume{left:16px;right:72px;transform:none;width:auto;max-width:none}body.dn-has-sticky-cta .ex-resume{bottom:70px}}
:root[data-theme="dark"] .ex-answer-count{color:#a4b5a8}
:root[data-theme="dark"] .ex-answer-bar{border-color:#3a352c}
:root[data-theme="dark"] .ex-answer-bar button{background:transparent;color:#a4b5a8;border-color:#a4b5a8}
:root[data-theme="dark"] .ex-answer-bar button[aria-pressed="true"]{background:#a4b5a8;color:#16140f}
:root[data-theme="dark"] .ex-resume{background:#e8e2d6;color:#16140f}
:root[data-theme="dark"] .ex-resume button{color:#0c5159}
:root[data-theme="dark"] .ex-resume .ex-resume-close{color:#16140f}
.ex-resume.ex-resume-up{bottom:72px}
@media (max-width:767px){body.dn-has-sticky-cta .ex-resume.ex-resume-up{bottom:124px}}
.ex-continue{border:1px solid var(--line);border-radius:14px;padding:2px 18px 14px;margin:16px 0 0;background:rgba(77,99,88,.05)}
.ex-continue[hidden]{display:none}
.ex-continue .ex-h2{margin:12px 0 8px}
.ex-continue-main{margin:0;font-size:15.5px;line-height:1.6;font-weight:700;overflow-wrap:anywhere}
.ex-continue-sub{margin:2px 0 0;font-size:13px;line-height:1.7;color:var(--muted)}
.ex-continue-go{margin:10px 0 0}
.ex-continue-more{margin:10px 0 0;font-size:13px;line-height:1.8;color:var(--ink-2)}
.ex-continue-more a{color:var(--teal-deep);text-underline-offset:2px;overflow-wrap:anywhere}
.ex-continue-sep{margin:0 6px;opacity:.5}
:root[data-theme="dark"] .ex-continue{background:rgba(164,181,168,.07)}
:root[data-theme="dark"] .ex-continue-more a{color:#a4b5a8}
.ex-reading{display:flex;flex-wrap:wrap;align-items:center;gap:2px 10px;margin:0 0 10px;padding:6px 12px;border-radius:10px;background:rgba(77,99,88,.07);font-size:13px;line-height:1.7}
.ex-reading[hidden]{display:none}
.ex-reading-reset{border:0;background:transparent;color:var(--teal-deep);font:inherit;font-size:12.5px;cursor:pointer;padding:2px 4px;text-decoration:underline;text-underline-offset:2px}
:root[data-theme="dark"] .ex-reading{background:rgba(164,181,168,.09)}
:root[data-theme="dark"] .ex-reading-reset{color:#a4b5a8}
.ex-progress .ex-pg-reading{white-space:normal;min-width:92px}
.ex-rd{display:inline-flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:2px 5px}
@media (max-width:767px){.ex-progress tbody th{max-width:190px}}
.ex-rd-meter{display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
.ex-rd-badge{font-size:11px;font-weight:700;color:#14532d;background:#dcfce7;border-radius:9999px;padding:0 6px;white-space:nowrap}
.ex-rd-bar{display:inline-block;width:40px;max-width:48px;height:6px;border-radius:9999px;background:#e7e0d3;overflow:hidden;vertical-align:middle}
.ex-rd-fill{display:block;height:100%;background:#4d6358}
.ex-rd-pct{font-size:12px;white-space:nowrap}
.ex-rank .ex-rd-badge{display:inline-block;margin-left:6px;vertical-align:1px}
:root[data-theme="dark"] .ex-rd-badge{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-rd-bar{background:#3a352c}
:root[data-theme="dark"] .ex-rd-fill{background:#a4b5a8}
.cx-rule{font-size:12.5px;line-height:1.75;color:var(--ink-2);background:#f6f3ee;border-radius:8px;padding:6px 10px;margin:8px 0 12px}
.cx-list{list-style:none;padding:0;margin:10px 0}
.cx-list>li{content-visibility:auto;contain-intrinsic-size:auto 56px;scroll-margin-top:80px}
.cx-list>li[hidden],.cx-tools[hidden],.cx-empty[hidden]{display:none}
.cx-list details{border:1px solid var(--border);border-radius:12px;background:#fff;margin:8px 0}
.cx-list summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;padding:10px 14px 10px 32px;position:relative}
.cx-list summary::-webkit-details-marker{display:none}
.cx-list summary::before{content:"";position:absolute;left:14px;top:17px;border:5px solid transparent;border-left:7px solid #4d6358;border-right:0;transition:transform .15s}
.cx-list details[open]>summary::before{transform:rotate(90deg)}
.cx-list details[open]>summary{border-bottom:1px dashed var(--border)}
.cx-list details>div{padding:2px 14px 12px}
.cx-name{flex:1 1 18em;min-width:0;font-weight:700;font-size:14.5px;line-height:1.65;overflow-wrap:anywhere}
.cx-name small{display:block;font-weight:500;font-size:12.5px;line-height:1.5;color:var(--muted);margin-top:1px}
.cx-meta{display:inline-flex;flex-wrap:wrap;align-items:center;gap:4px 6px;font-size:12px;color:var(--muted)}
.cx-meta b,.cx-meta i,.cx-meta em{font-style:normal;font-weight:700;border-radius:9999px;padding:1px 8px;white-space:nowrap}
.cx-meta b{background:#e3efe9;color:#0c5159}
.cx-meta i{background:#f1ece4;color:#4d6358}
.cx-meta em{background:#fee2e2;color:#7f1d1d}
.cx-meta span{white-space:nowrap}
.cx-h{font-size:12.5px;font-weight:700;color:#0c5159;margin:10px 0 4px}
.cx-how,.cx-traps{list-style:none;padding:0;margin:0}
.cx-how li{font-size:13.5px;line-height:1.75;padding:6px 0;border-bottom:1px solid var(--line)}
.cx-how a{font-weight:700;color:var(--teal-deep);margin-right:6px;white-space:nowrap}
.cx-how b{display:inline-block;font-size:11.5px;border:1px solid var(--border);border-radius:6px;padding:0 6px;margin-right:6px;line-height:1.6}
.cx-how em{display:inline-block;font-style:normal;font-size:11px;font-weight:700;border-radius:6px;padding:0 6px;margin-right:6px;line-height:1.7;background:#fee2e2;color:#7f1d1d}
.cx-how em.cx-flag{background:#fef3c7;color:#854d0e}
.cx-how span{display:block;overflow-wrap:anywhere}
.cx-traps li{border-left:3px solid #f87171;background:#fef5f5;border-radius:6px;padding:5px 10px;margin:5px 0;font-size:13.5px;line-height:1.75;overflow-wrap:anywhere}
.cx-traps b{color:#b91c1c;white-space:nowrap;margin-left:8px}
.cx-chs{font-size:12.5px;color:var(--ink-2);margin:10px 0 0;line-height:1.8}
.cx-chs a{color:var(--teal-deep)}
.cx-also{border:1px solid var(--border);border-radius:12px;background:#fff;padding:8px 14px;margin:10px 0}
.cx-also summary{cursor:pointer;font-weight:700;font-size:14px}
.cx-also ul{list-style:none;padding:0;margin:6px 0 0}
.cx-also li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:5px 0;border-top:1px solid var(--line);font-size:13.5px}
.cx-also a{flex:1 1 16em;min-width:0;color:var(--teal-deep);text-decoration:none}
.cx-also .cx-name{font-size:13.5px}
.cx-links{list-style:none;padding:0;margin:8px 0}
.cx-links li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:6px 0;border-top:1px solid var(--line);font-size:13.5px}
.cx-links a{flex:1 1 16em;min-width:0;color:var(--teal-deep);text-decoration:none}
.cx-links .cx-name{font-size:13.5px}
.cx-links[hidden]{display:none}
.cx-parts a{font-weight:700}
.cx-pager a{color:var(--teal-deep);font-weight:600}
.cx-tools{margin:16px 0 8px}
.cx-filters{display:flex;flex-wrap:wrap;gap:6px 4px;margin:10px 0 0}
.cx-filters .ex-select{max-width:min(100%,22rem)}
.cx-filters .ex-check{flex-wrap:wrap;max-width:100%}
.cx-status{font-size:13px;color:var(--ink-2);margin:8px 0 0}
.cx-status:empty{display:none}
.ex-toc-cx{font-weight:700;margin-top:4px;border-top:1px solid var(--line);padding-top:4px}
.ex-toc-cx+.ex-toc-qs{margin-top:0;border-top:0;padding-top:0}
:root[data-theme="dark"] .cx-rule{background:#24211c;color:#d6d3cd}
:root[data-theme="dark"] .cx-list details,:root[data-theme="dark"] .cx-also{background:#24211c;border-color:#3a352c}
:root[data-theme="dark"] .cx-list details[open]>summary,:root[data-theme="dark"] .cx-how li,:root[data-theme="dark"] .cx-also li,:root[data-theme="dark"] .cx-how b{border-color:#3a352c}
:root[data-theme="dark"] .cx-list summary::before{border-left-color:#a4b5a8}
:root[data-theme="dark"] .cx-chs{color:#c9c3b8}
:root[data-theme="dark"] .cx-name small{color:#a8a094}
:root[data-theme="dark"] .cx-meta b{background:#1f3a33;color:#bfe3d6}
:root[data-theme="dark"] .cx-meta i{background:#3a352c;color:#cfe0d6}
:root[data-theme="dark"] .cx-meta em,:root[data-theme="dark"] .cx-how em{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .cx-how em.cx-flag{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .cx-h{color:#a4d4c4}
:root[data-theme="dark"] .cx-how a,:root[data-theme="dark"] .cx-chs a,:root[data-theme="dark"] .cx-also a,:root[data-theme="dark"] .cx-links a,:root[data-theme="dark"] .cx-pager a{color:#a4b5a8}
:root[data-theme="dark"] .cx-links li{border-color:#3a352c}
:root[data-theme="dark"] .ex-h1-zh{color:#c9c3b8}
:root[data-theme="dark"] .cx-traps li{background:rgba(127,29,29,.3);border-left-color:#b45454}
:root[data-theme="dark"] .cx-traps b{color:#fca5a5}
</style>
"""


PREVIEW_CSS = ROOT / "admin" / "exam-preview.css"

# The admin exam editor previews a note fragment in a script-less sandboxed
# iframe. The pages get their variables and body font from the site shell, which
# the preview does not load, so the values it needs are repeated here (copied
# from notes.html; the exam CSS uses only these five variables).
PREVIEW_BASE = """/* Generated by _gen_exam.py from EXAM_STYLE: do not edit. Used only by the admin
   exam editor's note preview (admin/exam-editor.js). */
:root{--ink:#2a2620;--ink-2:#5e574e;--line:#ebe4d8;--border:#dcd5c8;--muted:#8b8378;--teal-deep:#4d6358}
html{-webkit-text-size-adjust:100%}
body{margin:0;padding:16px 20px 32px;background:#fff;color:var(--ink);font-family:Inter,'Noto Sans TC','PingFang TC','Microsoft JhengHei',-apple-system,system-ui,sans-serif;font-size:15px;line-height:1.7}
.ex-main{max-width:60rem;overflow-wrap:anywhere}
.ex-main table{display:block;overflow-x:auto}
mark[data-q]{background:linear-gradient(transparent 42%,#fde9a8 42%);color:inherit;padding:0 1px}
mark[data-q]::after{content:attr(data-q);font-size:10.5px;margin-left:2px;vertical-align:super;white-space:nowrap;color:#b45309;font-weight:600}
"""


def preview_css() -> str:
    match = re.fullmatch(r"<style data-exam-style>\n(.*)</style>\n", EXAM_STYLE, re.S)
    if not match:
        raise SystemExit("EXAM_STYLE is no longer a single <style data-exam-style> block")
    return PREVIEW_BASE + match.group(1)


CANONICAL_TAG_RE = re.compile(r'<link rel="canonical" href="[^"]*" />')


def add_hreflang(files: dict[str, str], en_files: dict[str, str]) -> None:
    """DECISIONS D-26: reciprocal hreflang on every exam page that has an English page.

    Both versions of a page carry the same cluster (zh-Hant / zh-Hant-TW /
    x-default = the zh page, en = the English page); an English page that is
    noindex (chapter notes still pending) is left out of it and gets none
    itself. Pages without an English version (the 考點 pages) carry no cluster.
    The cluster goes right after the canonical link."""
    from _gen_en_pages import hreflang_cluster, is_noindex

    for name, zh_html in files.items():
        if not name.endswith(".html") or name not in en_files:
            continue
        zh_route = "/exam" if name == "index.html" else "/exam/" + name[:-len(".html")]
        en_html = en_files[name]
        en_ok = not is_noindex(en_html)
        cluster = hreflang_cluster(zh_route, ep_en(zh_route) if en_ok else None)
        pages = [(files, name, zh_html)] + ([(en_files, name, en_html)] if en_ok else [])
        for target, key, html in pages:
            out, n = CANONICAL_TAG_RE.subn(lambda m: m.group(0) + "\n" + cluster, html, count=1)
            if n != 1:
                raise SystemExit(f"exam page {key} has no canonical link")
            target[key] = out


def ep_en(path: str) -> str:
    """The English URL of a zh exam path (ep() for the English build)."""
    return "/en" + path


def main(argv: list[str] | None = None) -> int:
    import argparse

    from _normalize_date_modified import content_date_argument

    parser = argparse.ArgumentParser(description="Generate the /exam/** pages.")
    parser.add_argument("--check", action="store_true", help="compare with the committed output; write nothing")
    parser.add_argument("--content-date", type=content_date_argument,
                        help="date for new or changed pages (YYYY-MM-DD; default today)")
    args = parser.parse_args(argv)
    if args.check and args.content_date:
        parser.error("--content-date has no effect with --check")
    check = args.check
    files = build(args.content_date)
    LANG[0] = "en"
    try:
        en_files = build(args.content_date)
    finally:
        LANG[0] = "zh"
    add_hreflang(files, en_files)
    stale = []
    # The date ledger and the share card text are written with the pages. Under
    # --check a page whose content changed without regeneration shows up here
    # (its hash differs from the committed ledger) as well as in its own file.
    extras = {PREVIEW_CSS: preview_css(), PAGE_DATES: ledger_text(NEW_LEDGER),
              OG_SPECS: json.dumps(OG_CARDS, ensure_ascii=False, indent=1, sort_keys=True) + "\n"}
    for path, content in extras.items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path))
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    for root, outputs in ((OUT, files), (EN_ROOT, en_files)):
        for name, content in outputs.items():
            path = root / name
            label = path.relative_to(ROOT).as_posix()
            if check:
                if not path.exists() or path.read_text(encoding="utf-8") != content:
                    stale.append(label)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    if check:
        unexpected = [p.relative_to(ROOT).as_posix() for p in EN_ROOT.glob("*")
                      if p.is_file() and p.name not in en_files] if EN_ROOT.exists() else []
        if stale or unexpected:
            print(f"exam pages out of date: {(stale + unexpected)[:5]} (run python _gen_exam.py)")
            return 1
        return 0
    for root, expected in ((OUT, set(files) | {"exam.js"}), (EN_ROOT, set(en_files))):
        for path in root.iterdir():
            if path.is_file() and path.name not in expected:
                path.unlink()
    pending = {unit: len(keys) for unit, keys in EN_PENDING.items() if keys and not unit.startswith("notes/")}
    note_units = [keys for unit, keys in EN_PENDING.items() if keys and unit.startswith("notes/")]
    if note_units:
        pending["notes"] = f"{sum(map(len, note_units))} sections in {len(note_units)} chapters"
    print(f"wrote {len(files)} exam files and {len(en_files)} English exam files"
          + (f"; English pending: {pending} (python _exam_en.py report --list)" if pending else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
