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
OTHER_BOOKS_KO = {"mckee": "병리", "kantor": "피부외과"}
OTHER_BOOKS_JA = {"mckee": "病理", "kantor": "皮膚外科"}


def book_names(book: str) -> tuple[str, str]:
    name, short = OTHER_BOOKS[book]
    return name, T(short, OTHER_BOOKS_EN[book], OTHER_BOOKS_KO[book], OTHER_BOOKS_JA[book])


# Translated builds (English, Korean, Japanese): records whose translation is missing or out of
# date with the zh text, per _exam_en unit; they render in Chinese, marked (user
# decision 2026-12-07). The name is historical: it holds the current build language's.
EN_PENDING: dict[str, set[str]] = defaultdict(set)
EN_PENDING_NOTE = ('<p class="ex-en-pending">English translation pending; '
                   'the Chinese original is shown.</p>')
KO_PENDING_NOTE = '<p class="ex-en-pending">한국어 번역 준비 중입니다. 중국어 원문을 표시합니다.</p>'
JA_PENDING_NOTE = '<p class="ex-en-pending">日本語訳は準備中です。中国語の原文を表示しています。</p>'
# Every pending record a page shows carries the note; no language menu offers a translated page showing one.
PENDING_MARK = '<p class="ex-en-pending">'
PENDING_ATTR = ' data-pending'  # on <html> of a translated page that shows one


def pending_note() -> str:
    return by_lang(EN_PENDING_NOTE, KO_PENDING_NOTE, JA_PENDING_NOTE)
# A pending record's Chinese text runs get lang="zh-Hant" one by one, so English
# labels, placeholders and terms around them keep the page language.
ZH_RUN = re.compile(r"(?:(?<=>)|^)([^<>]*[㐀-鿿豈-﫿][^<>]*)(?=<|$)")


def zh_spans(html: str) -> str:
    """Only for the fields of a pending record, never for HTML with the generator's own labels:
    Japanese labels are written with Han too (選択肢, 公式解答) and must keep the page language."""
    return ZH_RUN.sub(lambda m: f'<span lang="zh-Hant">{m.group(1)}</span>', html)


def as_is(html: str) -> str:
    return html


def zh_if(pending: bool):
    """What a renderer applies to each field of a record: zh_spans while it is still Chinese."""
    return zh_spans if pending else as_is


def ja_year(year: int) -> str:
    """Japanese name of an exam year: the ROC year with the Western one (DECISIONS D-30)."""
    return f"民国{year}年（{year + 1911}年）"


EN_FREE_NOTE = {"官方公告此題送分": "Voided by the society: every answer scores"}
KO_FREE_NOTE = {"官方公告此題送分": "학회 공고로 전원 정답 처리"}
JA_FREE_NOTE = {"官方公告此題送分": "学会の告知により全員正解扱い"}


# ---------------------------------------------------------------- language
# The English section (/en/exam/**, DECISIONS D-25), the Korean one (/ko/exam/**, D-28)
# and the Japanese one (/ja/exam/**, D-30) are rendered by the same code with LANG[0] ==
# "en" / "ko" / "ja": T(zh, en, ko, ja) picks the copy, ep() the URL, and the exam data is
# overlaid with data/exam/<lang>/*.json (_exam_en.py). The zh-Hant output must stay
# byte-identical whatever this module does for the translations. ep() maps /exam paths
# only; site_link() maps the others to their Korean page once it is published (D-29).
LANG = ["zh"]
# The translated builds main() writes, in order. Japanese ("ja") is complete but not
# published: add it here and every link, menu, search and sitemap entry follows.
TRANSLATIONS = ("en", "ko", "ja")
# Copy a Korean or Japanese build asked for without a text in that language (the zh text
# of a T() call, the English of a TR() call); main() fails the build while any is left.
TR_MISSING: set[str] = set()


def is_en() -> bool:
    return LANG[0] == "en"


def is_ko() -> bool:
    return LANG[0] == "ko"


def is_ja() -> bool:
    return LANG[0] == "ja"


def is_tr() -> bool:
    """A translated build (English, Korean or Japanese): the overlay, pending records, own URLs."""
    return LANG[0] != "zh"


def by_lang(en, ko, ja):
    """The value (a table, a template, a label) of the current translated build."""
    return {"en": en, "ko": ko, "ja": ja}[LANG[0]]


def _copy(source: str, en: str, ko: str | None, ja: str | None) -> str:
    text = by_lang(en, ko, ja)
    if text is None:
        TR_MISSING.add(source)
        return en
    return text


def T(zh: str, en: str, ko: str | None = None, ja: str | None = None) -> str:
    return _copy(zh, en, ko, ja) if is_tr() else zh


def TR(en: str, ko: str | None = None, ja: str | None = None) -> str:
    """Copy of the translated builds only (code that never runs for zh)."""
    return _copy(en, en, ko, ja) if is_tr() else en


def ep(path: str) -> str:
    """Site path of an exam page in the current language ("/exam/x" -> "/en/exam/x")."""
    return ("/" + LANG[0] + path if is_tr() and (path == "/exam" or path.startswith("/exam/"))
            else path)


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
MOCK_LABEL_KO = "모의 문제, 공식 기출 문제 아님"
MOCK_LABEL_JA = "模擬問題、公式の過去問ではありません"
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
        if is_tr() and q["id"] in EN_PENDING["mock"]:
            row["pending"] = True
        out.append(row)
    return {"label": T(MOCK_LABEL, MOCK_LABEL_EN[:1].upper() + MOCK_LABEL_EN[1:], MOCK_LABEL_KO, MOCK_LABEL_JA),
            "questions": out}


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
    return f'<nav class="crumbs" aria-label="{T("麵包屑", "Breadcrumb", "현재 위치", "パンくずリスト")}">{sep.join(parts)}</nav>'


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
# Navigation that repeats other text (the outline, breadcrumbs) and the label of a fold are not content.
NOT_CONTENT = re.compile(r'<details class="ex-toc[^"]*">.*?</details>|<nav\b.*?</nav>'
                         r'|(?<=<details class="ex-more-info">)<summary>.*?</summary>', re.S)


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
    stamp = f'<span class="ex-updated">{T("最後更新：", "Last updated: ", "최종 업데이트: ", "最終更新：")}<time datetime="{modified}">{modified}</time></span>'
    end = body.index("</h1>") + len("</h1>")
    if body.startswith('<p class="ex-meta">', end):
        close = body.index("</p>", end)
        return body[:close] + '<span class="ex-dot"> · </span>' + stamp + body[close:]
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
         mock_data=False, card: tuple[str, dict], pending: bool = False) -> str:
    """One exam page. `path` and the crumb paths are always the zh-Hant paths;
    the English build maps them with ep(); its canonical, og:url and JSON-LD url
    name the English page itself (D-26), and it reuses the zh page's dates and
    share card. main() adds the links to the other languages once all builds exist."""
    head, mid, tail = shell
    home = [(T("首頁", "Home", "홈", "ホーム"), "/"), (T("專科考試", "Board Exam", "전문의 시험", "専門医試験"), "/exam")]
    crumb_items = home + crumbs
    if path == "/exam":
        crumb_items = home
    # The Korean Home crumb is /ko once the Korean home page is published (D-29).
    crumb_items = [(name, ep(p) if p != "/" else T("/", "/en", site_link("/"), site_link("/"))) for name, p in crumb_items]
    card_name, card_fields = card
    image = f"{OG_URL}{card_name}.png"
    if is_tr():
        # A translated page showing a pending record (it carries the pending note) is not offered as a version.
        pending = pending or PENDING_MARK in body
        # The zh build ran first: same dates and share card as the zh page.
        dates = NEW_LEDGER.get(path) or LEDGER.get(path)
        if not dates:
            raise SystemExit(f"translated page {path} has no zh page")
        published, modified = dates["published"], dates["modified"]
    else:
        if OG_CARDS.setdefault(card_name, card_fields) != card_fields:
            raise SystemExit(f"share card {card_name} is given different text by {path}")
        published, modified = page_dates(path, body)
    body = with_updated(body, modified)
    jsonld = [
        {"@context": "https://schema.org", "@type": jsonld_type, "name": og_title,
         # D-26: canonical, og:url and JSON-LD url all name the page itself.
         "description": description, "url": DOMAIN + ep(path), "inLanguage": T("zh-Hant-TW", "en", "ko", "ja"),
         "datePublished": published, "dateModified": modified,
         "image": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
         "author": {"@type": "Person", "name": T("陳翊嘉 醫師", "Dr. Yi-Jia Chen", "Dr. Yi-Jia Chen", "Dr. Yi-Jia Chen")},
         "audience": {"@type": "Audience",
                      "audienceType": T("皮膚科住院醫師", "Dermatology residents", "피부과 전공의", "皮膚科専攻医")}},
        breadcrumb(crumb_items),
    ]
    out = set_head(head, title=title, description=description, path=ep(path), og_title=og_title,
                   jsonld=jsonld, image=image)
    if is_tr():
        out, mid, tail = tr_shell(out, mid, tail, pending=pending)
    content = f"{crumbs_html(crumb_items)}{body}"
    if toc:
        inner = f'<div class="ex-layout">{toc}<div class="ex-content">{content}</div></div>'
    else:
        inner = f'<div class="{"max-w-6xl" if page_kind == "hub" else "max-w-3xl"} mx-auto px-5 sm:px-8 pt-12 sm:pt-14 pb-16">{content}</div>'
    mock_attr = f' data-mock-data="{ep("/exam/mock-data.json")}?v={MOCK_VERSION[0]}"' if mock_data else ""
    if is_ko() or is_ja():
        # Published site pages of this language (D-29, D-30): exam.js points header-search links
        # to them at once, before any search code or data has loaded.
        from _ko_site import published_routes
        mock_attr += f' data-site-routes="{html.escape(" ".join(sorted(published_routes(lang=LANG[0]))))}"'
    main = (f'<main id="main-content" class="ex-main" data-exam-page="{page_kind}" '
            f'data-exam-data="{ep("/exam/exam-data.json")}?v={DATA_VERSION[0]}"{mock_attr}>{inner}</main>')
    tail = tail.replace("</body>", f'<script src="/exam/exam.js?v={script_version()}" defer></script>\n</body>', 1)
    return out + mid + main + tail


# The source notice box was removed from every exam page (author request 2026-11-18).
NOTICE = ""

def mode_bar() -> str:
    return (
        f'<div class="ex-toolbar" role="group" aria-label="{T("作答模式", "Answer mode", "풀이 방식", "解答モード")}">'
        f'<button type="button" class="ex-mode" data-mode="quiz" aria-pressed="false">{T("作答模式", "Quiz mode", "풀이 모드", "解答モード")}</button>'
        f'<button type="button" class="ex-mode" data-mode="browse" aria-pressed="true">{T("瀏覽模式", "Browse mode", "보기 모드", "閲覧モード")}</button>'
        '<span class="ex-toolbar-hint">'
        + T("作答模式：選完送出才顯示詳解。瀏覽模式：直接顯示答案與詳解。",
            "Quiz mode: the explanation appears after you submit. Browse mode: answers and explanations are shown.",
            "풀이 모드: 답을 고르고 제출해야 해설이 표시됨. 보기 모드: 정답과 해설이 바로 표시됨.",
            "解答モード：選択して送信すると解説が表示されます。閲覧モード：正解と解説がそのまま表示されます。")
        + "</span></div>"
    )


def tr_shell(head: str, mid: str, tail: str, *, pending: bool) -> tuple[str, str, str]:
    """Translated page shell from the zh one: lang, locale, robots, the pending CSS and the
    text of EXAM_STYLE's labels; English also takes the nav/footer's data-en copy and links
    into the English mirror, Korean and Japanese the _ko_ui / _ja_ui chrome (site_chrome)."""
    from _gen_en_pages import (EN_LANG_BOOTSTRAP, apply_data_en, rewrite_en_internal_links, set_noindex,
                               strip_zh_only, translate_aria_labels)
    from _ko_site import ja_fonts

    lang, locale = LANG[0], by_lang("en_US", "ko_KR", "ja_JP")
    head = re.sub(r'<html\s+lang="[^"]*"', f'<html lang="{lang}"' + (PENDING_ATTR if pending else ""), head, count=1)
    head = re.sub(r'<meta property="og:locale" content="[^"]*" ?/?>',
                  f'<meta property="og:locale" content="{locale}" />', head, count=1)
    if EXAM_STYLE not in head:
        raise SystemExit("the page head lost EXAM_STYLE")
    head = head.replace(EXAM_STYLE, EXAM_STYLE.removesuffix("</style>\n") + EN_CSS
                        + (ja_fonts() if is_ja() else "") + "</style>\n")
    for zh, text in by_lang(EN_STYLE_TEXT, KO_STYLE_TEXT, JA_STYLE_TEXT):
        if zh not in head:
            raise SystemExit(f"EXAM_STYLE no longer has {zh}")
        head = head.replace(zh, text)
    # D-44: search engines list only the zh-Hant exam pages.
    head = set_noindex(head + "</head>").removesuffix("</head>")
    if not is_en():
        return head, site_chrome(strip_zh_only(mid)), site_chrome(strip_zh_only(tail))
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
EN_CSS = (".ex-en-pending{font-size:13px;color:#854d0e;background:#f7f1e3;border-left:3px solid #f0b44c;"
          "padding:4px 10px;margin:6px 0}\n")
# CSS ::before/::after labels of the mobile table layouts, English pages.
EN_STYLE_TEXT = (('content:"考過 "', 'content:"Tested in "'), ('content:" 年"', 'content:" years"'),
                 ('content:"玻片題 "', 'content:"Slides: "'), ('content:"照片題 "', 'content:"Photos: "'),
                 ('content:"為什麼算："', 'content:"Why it fits: "'), ('content:"怎麼分："', 'content:"How to tell: "'))
KO_STYLE_TEXT = (('content:"考過 "', 'content:"출제 "'), ('content:" 年"', 'content:"개 연도"'),
                 ('content:"玻片題 "', 'content:"슬라이드 문제 "'), ('content:"照片題 "', 'content:"사진 문제 "'),
                 ('content:"為什麼算："', 'content:"해당 이유: "'), ('content:"怎麼分："', 'content:"감별법: "'))
JA_STYLE_TEXT = (('content:"考過 "', 'content:"出題 "'), ('content:" 年"', 'content:" 年分"'),
                 ('content:"玻片題 "', 'content:"スライド問題 "'), ('content:"照片題 "', 'content:"写真問題 "'),
                 ('content:"為什麼算："', 'content:"該当する理由："'), ('content:"怎麼分："', 'content:"見分け方："'))


# Korean and Japanese pages: the site chrome (header and footer of notes.html) from
# _ko_ui.UI / _ja_ui.UI. An element whose text is its data-zh value gets the translation;
# data-zh/data-en stay for blog-shared.js. Chinese attribute values and the mobile nav's
# CSS labels are swapped too. Exam links go to the language's own exam section; every
# other link leads to the zh-Hant page or, through site_links(), to the Korean one (D-29).
# Any Chinese without a translation fails the build.
CHROME_TEXT = re.compile(r'(<([a-z][a-z0-9]*)\b[^<>]*?\sdata-zh="([^"]*)"[^<>]*>)([^<]*)(</\2>)')
CHROME_ATTR = re.compile(r'\b(aria-label|title|alt|placeholder)="([^"]*)"')
CHROME_CSS = re.compile(r"content:'([^']*)'")
CHROME_EXAM_LINK = re.compile(r'href="(/exam(?:[/?#][^"]*)?)"')
# Chinese that stays: data-zh/data-en values, HTML comments (build notes) and the
# language menu's own name for Chinese.
CHROME_KEEP = re.compile(r'\sdata-(?:zh|en)(?:-[a-z-]+)?="[^"]*"|<!--.*?-->|<option value="zh">中文</option>', re.S)


def site_link(path: str) -> str:
    """The Korean or Japanese site page for a zh path when it is published (D-29, D-30),
    else the path."""
    if not (is_ko() or is_ja()):
        return path
    from _ko_site import ko_route_if_published
    return ko_route_if_published(path, lang=LANG[0]) or path


SITE_LINK = re.compile(r'(<a\b[^>]*?\bhref=")(/(?!(?:exam|ko|ja|en)(?:[/?#"]|$)|zh-hans)[^"]*)(")')


def site_links(page: str) -> str:
    """Links of a translated exam page to the home page, About and articles lead to the
    pages of its language once published (D-29); exam links are already in that language."""
    def patch(m: re.Match) -> str:
        href = m.group(2)
        cut = min([i for i in (href.find("#"), href.find("?")) if i >= 0] or [len(href)])
        target = site_link(href[:cut])
        return m.group(0) if target == href[:cut] else m.group(1) + target + href[cut:] + m.group(3)

    return SITE_LINK.sub(patch, page)


def chrome_ui() -> dict[str, str]:
    """{zh chrome string: text} of the current Korean or Japanese build."""
    if is_ja():
        from _ja_ui import UI
    else:
        from _ko_ui import UI
    return UI


def site_chrome(part: str) -> str:
    ui = chrome_ui()
    missing: list[str] = []

    def tr(zh: str) -> str:
        if zh not in ui:
            missing.append(zh)
            return zh
        return ui[zh]

    def text(m: re.Match) -> str:
        if m.group(4) != m.group(3) or not m.group(4).strip():
            return m.group(0)
        return m.group(1) + esc(tr(html.unescape(m.group(4)))) + m.group(5)

    def attr(m: re.Match) -> str:
        if not CJK.search(m.group(2)):
            return m.group(0)
        return f'{m.group(1)}="{esc(tr(html.unescape(m.group(2))))}"'

    def css(m: re.Match) -> str:
        return f"content:'{tr(m.group(1))}'" if CJK.search(m.group(1)) else m.group(0)

    part = CHROME_TEXT.sub(text, part)
    part = CHROME_ATTR.sub(attr, part)
    part = CHROME_CSS.sub(css, part)
    part = CHROME_EXAM_LINK.sub(lambda m: f'href="{ep(m.group(1))}"', part)
    # Japanese has Han of its own: a text run, attribute or CSS label equal to a
    # translation is fine, any other run holding Han was never translated.
    done = {esc(v) for v in ui.values()}
    rest = CHROME_KEEP.sub("", part)
    for pattern, group in ((CHROME_ATTR, 2), (CHROME_CSS, 1)):
        rest = pattern.sub(lambda m, g=group: "" if m.group(g) in done else m.group(0), rest)
    left = [run for run in re.split(r"<[^<>]*>", rest) if CJK.search(run) and run.strip() not in done]
    left += [tag for tag in re.findall(r"<[^<>]*>", rest) if CJK.search(tag)]
    if missing or left:
        raise SystemExit(f"_{LANG[0]}_ui.UI has no text for the site chrome: {sorted(set(missing))}"
                         f"{'; Chinese left: ' + ' '.join(left)[:80] if left else ''}")
    return part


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
    return title + T(" | 陳翊嘉醫師 · ChenDermatologist", " | Dr. Yi-Jia Chen · ChenDermatologist",
                     " | Dr. Yi-Jia Chen · ChenDermatologist",
                     " | Dr. Yi-Jia Chen · ChenDermatologist")


def fit_title(title: str) -> str:
    """The longest site suffix that keeps <title> within _check_meta.py's width
    window; a long chapter name drops the "Fitzpatrick " prefix first."""
    from _check_meta_descriptions import cjk_width

    bare = title.removeprefix("Fitzpatrick ")
    for suffix in (SITE_SUFFIXES_EN if is_tr() else SITE_SUFFIXES):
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
    number = T(f'{q["year"]} 年第 {q["number"]} 題', f'Year {q["year"]} · Q{q["number"]}',
               f'{q["year"]}년 {q["number"]}번',
               f'民国{q["year"]}年 第{q["number"]}問')
    year_label = (f'<a href="{ep(f"/exam/year-{q["year"]}")}#q-{qid}">{number}</a>' if show_year
                  else T(f'第 {q["number"]} 題', f'Q{q["number"]}', f'{q["number"]}번', f'第{q["number"]}問'))
    q_pending = qid in EN_PENDING["questions"]
    e_pending = qid in EN_PENDING["explanations"]
    zq, ze = zh_if(q_pending), zh_if(e_pending)
    statements = ""
    if q.get("statements"):
        statements = '<ul class="ex-stmts">' + "".join(
            f'<li><span class="ex-stmt-id">{esc(s["id"])}</span>{zq(esc_lines(s["text"]))}</li>' for s in q["statements"]
        ) + "</ul>"
    answer = set(q["answer"])
    opts = "".join(
        f'<label class="ex-opt" data-key="{k}"{" data-correct" if k in answer else ""}>'
        f'<input type="radio" name="ans-{qid}" value="{k}" aria-labelledby="o-{qid}-{k} t-{qid}-{k}">'
        f'<span class="ex-opt-key" id="o-{qid}-{k}">{k}</span>'
        f'<span class="ex-opt-text" id="t-{qid}-{k}">{zq(esc_lines(v))}</span></label>'
        for k, v in q["options"].items()
    )
    note = (f'<span class="ex-flag">{esc(T(q["note"], EN_FREE_NOTE.get(q["note"], q["note"]), KO_FREE_NOTE.get(q["note"], q["note"]), JA_FREE_NOTE.get(q["note"], q["note"])))}</span>'
            if q.get("note") else "")
    answer_html = (f'<p class="ex-answer">{T("官方答案：", "Official answer: ", "공식 정답: ", "公式解答：")}'
                   f'<strong>{esc(T("、", ", ", ", ", "、").join(q["answer"]))}</strong>{note}</p>')
    if expl:
        items = "".join(
            f'<li class="{"ex-ok" if it["ok"] else "ex-no"}"><span class="ex-item-key">{esc(it["key"])}</span>'
            f'<span class="ex-item-label">{ze(esc(it["label"]))}</span>'
            f'<span class="ex-item-text">{ze(rich(it["text"]))}</span>'
            f'<span class="ex-item-refs">{T("；", "; ", "; ", "、").join(ref_html(r, current_chapter, chapters) for r in it["refs"])}</span></li>'
            for it in expl["items"]
        )
        flags = "".join(f'<p class="ex-flag-note"><span class="ex-flag-tag">{T("附註", "Note", "참고", "注記")}</span>{ze(rich(f))}</p>'
                        for f in expl.get("flags", []))
        expl_html = (f'<p class="ex-summary">{ze(rich(expl["summary"]))}</p><ul class="ex-items">{items}</ul>'
                     f'{flags}{dispute_html(expl.get("dispute"), pending=e_pending)}')
        if e_pending:
            expl_html = pending_note() + expl_html
    else:
        homes = [f'<a href="{ep(f"/exam/fitz-{c}")}">Ch.{c}</a>' for c in tag["fitz"]]
        where = T(f'（相關章節：{"、".join(homes)}）', f' (related chapters: {", ".join(homes)})',
                  f' (관련 챕터: {", ".join(homes)})',
                  f'（関連する章：{"、".join(homes)}）') if homes else ""
        expl_html = (f'<p class="ex-pending">{T("詳解尚未整理", "No explanation yet", "해설 준비 중", "解説は準備中")}{where}'
                     f'{T("。", ".", ".", "。")}</p>')
    tm = data["timemachine"].get(qid)
    t_pending = bool(tm) and qid in EN_PENDING["timemachine"]
    tm_html = timemachine_html(tm, pending=t_pending)
    if t_pending:  # its labels are Chinese too
        tm_html = pending_note() + zh_spans(tm_html)
    expl_html += tm_html
    quote = (f'<div class="ex-quote" data-ymyl="quoted-exam"><p class="ex-stem">{zq(esc_lines(q["stem"]))}</p>{statements}'
             f'<fieldset class="ex-opts"><legend class="ex-sr">{T("選項", "Options", "선택지", "選択肢")}</legend>{opts}</fieldset></div>')
    return (
        f'<article class="ex-q" id="q-{qid}" data-qid="{qid}" data-answer="{"".join(sorted(answer))}"'
        f'{" data-free" if q.get("free") else ""}>'
        f'<header class="ex-q-head"><span class="ex-q-no">{year_label}</span>'
        f'<span class="ex-chips">{"".join(chips)}</span></header>'
        # Verbatim official exam text: the YMYL claim audit skips this block
        # (the society's wording is quoted, not the site's own claim).
        + (pending_note() + quote if q_pending else quote) +
        f'<div class="ex-actions"><button type="button" class="ex-submit">{T("送出答案", "Submit", "답안 제출", "解答を送信")}</button>'
        f'<button type="button" class="ex-reset">{T("重新作答", "Try again", "다시 풀기", "解き直す")}</button>'
        '<span class="ex-result" aria-live="polite"></span></div>'
        f'<div class="ex-reveal">{answer_html}<div class="ex-expl">{expl_html}</div></div>'
        "</article>"
    )


DISPUTE_KINDS = {
    "old": "舊版觀念", "missing": "課本未提及", "conflict": "說法矛盾",
    "ambiguous": "選項模稜兩可", "typo": "題目誤植", "figure": "缺圖或缺表",
}
DISPUTE_KINDS_EN = {
    "old": "outdated concept", "missing": "not in the textbooks", "conflict": "sources disagree",
    "ambiguous": "ambiguous options", "typo": "misprint in the question", "figure": "missing figure or table",
}
DISPUTE_KINDS_KO = {
    "old": "예전 개념", "missing": "교재에 언급 없음", "conflict": "출처 간 상충",
    "ambiguous": "선택지가 모호함", "typo": "문제 오기", "figure": "그림 또는 표 누락",
}
DISPUTE_KINDS_JA = {
    "old": "以前の考え方", "missing": "教科書に記載なし", "conflict": "資料間で相違",
    "ambiguous": "選択肢があいまい", "typo": "問題文の誤植", "figure": "図または表の欠落",
}


def labelled(text: str) -> str:
    """'考試答案：…' -> bold label + text (the label is part of the data).
    English, Korean: 'Exam answer: …' (a label of at most four words before ': ').
    Japanese keeps the full-width colon: 「試験の正答：…」."""
    if is_tr() and not is_ja() and not CJK.search(text):
        head, sep, body = text.partition(": ")
        if sep and 0 < len(head.split()) <= 4 and len(head) <= 24:
            return f"<strong>{esc(head)}</strong>: {rich(body)}"
        return rich(text)
    head, sep, body = text.partition("：")
    if sep and len(head) <= (8 if is_ja() else 6):
        return f"<strong>{esc(head)}</strong>：{rich(body)}"
    return rich(text)


def source_html(src: dict, *, pending: bool = False) -> str:
    year = T(f"（{src['year']}）", f" ({src['year']})", f" ({src['year']})", f"（{src['year']}）") if src.get("year") else ""
    pmid = f" PMID {esc(str(src['pmid']))}" if src.get("pmid") else ""
    return (f'<li><a href="{esc(src["url"])}" target="_blank" rel="noopener noreferrer">{zh_if(pending)(rich(src["title"]))}</a>'
            f'{esc(year)}{pmid}</li>')


def dispute_html(dispute: dict | None, *, pending: bool = False) -> str:
    if not dispute:
        return ""
    zh = zh_if(pending)
    kinds, other = (by_lang((DISPUTE_KINDS_EN, "disputed"), (DISPUTE_KINDS_KO, "이의"), (DISPUTE_KINDS_JA, "疑義"))
                    if is_tr() else (DISPUTE_KINDS, "疑義"))
    kind = kinds.get(dispute.get("kind"), other)
    parts = [f'<p class="ex-dispute-h">⚠ {T("疑義題", "Disputed question", "이의 제기 문항", "疑義のある問題")} · {esc(kind)}</p>',
             f'<p>{zh(labelled(dispute["exam"]))}</p>']
    if dispute.get("current"):
        parts.append(f'<p>{zh(labelled(dispute["current"]))}</p>')
    if dispute.get("sources"):
        parts.append('<ul class="ex-sources">' + "".join(source_html(s, pending=pending) for s in dispute["sources"]) + "</ul>")
    return f'<div class="ex-dispute">{"".join(parts)}</div>'


def timemachine_html(tm: dict | None, *, pending: bool = False) -> str:
    """The 「考試當年 vs 現行觀念」 box, last inside .ex-expl so quiz mode hides it
    together with the answer until the question is graded."""
    if not tm:
        return ""
    impact = tm["answer_impact"]
    level_cls = "ex-tm-diff" if impact["level"] == TM_LEVELS[1] else "ex-tm-same"
    # A pending entry (still Chinese) keeps the Chinese labels.
    tr = is_tr() and not pending

    def lab(zh: str, en: str, ko: str, ja: str) -> str:
        return T(zh, en, ko, ja) if tr else zh
    labels = ((lab("考試當年", "In the exam year", "시험 당시", "出題当時"), "then"), (lab("現行觀念", "Current view", "현재 개념", "現行の考え方"), "now"),
              (lab("何時改變", "When it changed", "변경 시점", "変わった時期"), "changed"))
    level = impact["level"]
    if tr:
        level = (T(level, "No effect on the answer", "정답에 영향 없음", "正解に影響なし") if level == TM_LEVELS[0]
                 else T(level, "Answer differs under the current view", "현재 개념으로는 정답이 달라짐", "現行の考え方では正解が異なる"))
    rows = "".join(f"<dt>{label}</dt><dd>{rich(tm[key])}</dd>" for label, key in labels)
    rows += (f'<dt>{lab("對答案的影響", "Effect on the answer", "정답에 대한 영향", "正答への影響")}</dt>'
             f'<dd><span class="ex-tm-level {level_cls}">{esc(level)}</span>'
             f'{rich(impact["note"])}</dd>')
    return (f'<div class="ex-tm"><p class="ex-tm-h">{lab("考試當年 vs 現行觀念", "Exam year vs current view", "시험 당시 vs 현재 개념", "出題当時 vs 現行の考え方")}</p>'
            f'<dl class="ex-tm-rows">{rows}</dl><p class="ex-tm-src-h">{lab("參考文獻", "References", "참고문헌", "参考文献")}</p>'
            f'<ul class="ex-sources">{"".join(source_html(s) for s in tm["sources"])}</ul></div>')


def links_title() -> str:
    return T("圖片與延伸閱讀", "Images and further reading", "사진 및 추가 자료", "画像と参考資料")


def links_html(links: dict | None) -> str:
    """Chapter image/reference links (DermNet, PathologyOutlines), verified by hand."""
    if not links:
        return ""
    groups = []
    for key, name in (("dermnet", T("DermNet（臨床照片與疾病介紹）", "DermNet (clinical photos and disease overviews)",
                                    "DermNet (임상 사진과 질환 소개)",
                                    "DermNet（臨床写真と疾患の紹介）")),
                      ("pathologyoutlines", T("PathologyOutlines（病理圖片）", "PathologyOutlines (pathology images)",
                                              "PathologyOutlines (병리 사진)",
                                              "PathologyOutlines（病理画像）"))):
        items = links.get(key) or []
        if items:
            lis = "".join(f'<li><a href="{esc(i["url"])}" target="_blank" rel="noopener noreferrer">{esc(i["label"])}</a></li>'
                          for i in items)
            groups.append(f'<div class="ex-links-group"><p class="ex-links-name">{esc(name)}</p><ul>{lis}</ul></div>')
    if not groups:
        return ""
    return ('<section class="ex-links" aria-labelledby="links-h"><details><summary><h2 id="links-h" class="ex-h2 ex-h2-sm">'
            + links_title() + '</h2></summary><p class="ex-meta">'
            + T("課本圖片有版權，請到以下網站看臨床與病理照片（外部網站，另開新分頁）。",
                "Textbook figures are copyrighted; see clinical and pathology photos on these sites (external, opens in a new tab).",
                "교재 그림은 저작권이 있으므로 아래 사이트에서 임상 및 병리 사진을 볼 것 (외부 사이트, 새 탭에서 열림).",
                "教科書の図版には著作権があるため、臨床写真・病理写真は以下のサイトでご覧ください（外部サイト、新しいタブで開きます）。")
            + '</p>'
            f'{"".join(groups)}</details></section>')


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


def _free_long_value(match: re.Match) -> str:
    """A value keeps to one line ("10 mg"), but one longer than a phone is wide must be able to break."""
    text = html.unescape(re.sub(r"<[^>]+>", "", match.group(1)))
    wide = sum(2 if ord(c) > 0x2E7F else 1 for c in text)
    return f'<strong class="ex-n ex-n-long">{match.group(1)}</strong>' if wide > 24 else match.group(0)


def wrap_tables(fragment: str) -> str:
    """Note tables scroll inside their own box so a wide table never widens the page."""
    fragment = re.sub(r'<strong class="ex-n">(.*?)</strong>', _free_long_value, fragment, flags=re.S)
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
        return (f'<span class="ex-hit">{T(f"考過 {len(ids)} 題：", f"Tested in {len(ids)} question{plural}: ", f"{len(ids)}문항 출제: ", f"{len(ids)}問に出題：")}'
                f'{T("、", ", ", ", ", "、").join(links)}</span>')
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
    # Korean and Japanese notes gloss their English headings in their own script: dropped the same way.
    gloss = NATIVE if is_ko() or is_ja() else CJK
    label = ZH_PAREN.sub(lambda m: "" if gloss.search(TAGS.sub("", m.group(0))) else m.group(0), title)
    label = re.sub(r"\s+", " ", label)
    label = re.sub(r"\s+([：；，、])", r"\1", label).strip()
    label = re.sub(r"[\s：；，、:;,]+$", "", label)
    if not re.search(r"[A-Za-z]", re.sub(r"^\d+\.\s*", "", TAGS.sub("", label))):
        label = title.strip()
    return label, full


def toc_item(sid: str, title: str, *, pending: bool = False) -> str:
    label, full = toc_label(title)
    name = re.sub(r"\s+", " ", TAGS.sub("", label)).strip()
    # A translated page's pending (Chinese) heading: an attribute cannot carry
    # lang="zh-Hant", so the entry's accessible name stays its visible label; the
    # dropped part is the Chinese gloss of that label, and the section heading
    # itself shows the full text, language-tagged.
    extra = (f' title="{full}" aria-label="{full}"'
             if name != full and not pending else "")
    if pending:
        label = zh_spans(label)
    return f'<li><a href="#{sid}"{extra}>{label}</a></li>'


def toc_html(note: str | None, qs_count: int, *, mobile: bool = False, concepts: int = 0, links: bool = False,
             pending: set[str] | frozenset[str] = frozenset()) -> str:
    """`pending`: ids of the sections a translated page still shows in Chinese."""
    items = [toc_item(sid, title, pending=sid in pending) for sid, title in SECTION.findall(note or "")]
    if links:  # the image links follow the notes, so the outline names them
        items.append(f'<li class="ex-toc-cx"><a href="#links-h">{links_title()}</a></li>')
    if concepts:  # the 本章考點 block sits between the notes and the questions
        items.append(f'<li class="ex-toc-cx"><a href="#concepts-h">'
                     f'{T(f"本章考點（{concepts}）", f"Key concepts ({concepts})", f"이 챕터의 출제 포인트 ({concepts})", f"この章の出題ポイント（{concepts}）")}</a></li>')
    if qs_count:  # chapters never tested have notes only
        items.append(f'<li class="ex-toc-qs"><a href="#qs-h">'
                     f'{T(f"考題（{qs_count} 題）", f"Questions ({qs_count})", f"기출문제 ({qs_count}문항)", f"過去問（{qs_count}問）")}</a></li>')
    cls, state, label = (("ex-toc ex-toc-mobile", "", T("本章目錄（展開式）", "Chapter outline (expandable)",
                                                       "이 챕터 목차 (펼치기)",
                                                        "この章の目次（展開式）")) if mobile
                         else ("ex-toc ex-toc-side", " open", T("本章目錄", "Chapter outline", "이 챕터 목차", "この章の目次")))
    return (f'<details class="{cls}"{state}><summary>{T("本章目錄", "Chapter outline", "이 챕터 목차", "この章の目次")}</summary>'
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
FLAG_LABELS = {"official_conflict": ("官方答案有疑義", "Official answer disputed", "공식 정답에 이의 있음",
                                     "公式解答に疑義あり")}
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
    return T(f"{n} 題", f"{n} question" + ("" if n == 1 else "s"), f"{n}문항", f"{n}問")


def trap_count(t: dict) -> str:
    """How often a misconception was a distractor, and in how many questions when that differs."""
    n, nq = t["n"], t["nq"]
    return T(f"{n} 次" + (f"（{nq} 題）" if nq != n else ""),
             f"×{n}" + (f" ({n_questions(nq)})" if nq != n else ""),
             f"{n}회" + (f" ({n_questions(nq)})" if nq != n else ""),
             f"{n}回" + (f"（{nq}問）" if nq != n else ""))


def concept_pending(c: dict) -> bool:
    """Translated build: this concept still shows its Chinese text."""
    return is_tr() and c["id"] in EN_PENDING["concepts"]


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
    zh = zh_if(concept_pending(c))
    n_traps = sum(t["n"] for t in c["traps"])
    meta = f'<b>{n_questions(len(c["how"]))}</b>'
    if overview:
        meta += f'<i>Ch.{c["ch"]}</i>'
    if n_traps:
        meta += f'<em>{T(f"陷阱 {n_traps} 次", f"trap ×{n_traps}", f"함정 {n_traps}회", f"ひっかけ{n_traps}回")}</em>'
    years = [str(y) for y in c["years"]]
    meta += f'<span>{T("・".join(years) + " 年", "Year " + ", ".join(years), "・".join(years) + "년", "民国" + "・".join(years) + "年")}</span>'
    how = []
    for h in sorted(c["how"], key=lambda h: h["q"]):
        q = qs[h["q"]]
        tag = f'<em>{T("誘答", "distractor", "오답 유도", "誤答肢")}</em>' if h.get("trap") else ""
        flags = "".join(f'<em class="cx-flag">{esc(T(*FLAG_LABELS[f]) if f in FLAG_LABELS else f)}</em>'
                        for f in h.get("flags", []))
        label = T(f'{q["year"]} 年第 {q["number"]} 題', f'Year {q["year"]} · Q{q["number"]}',
                  f'{q["year"]}년 {q["number"]}번',
                  f'民国{q["year"]}年 第{q["number"]}問')
        how.append(f'<li><a href="{qid_href(h["q"], on_page)}">{label}</a>'
                   f'<b>{esc("".join(h["k"]))}</b>{tag}{flags}<span>{zh(esc(h["t"]))}</span></li>')
    parts = f'<ul class="cx-how" aria-label="{T("考法", "How it was tested", "출제 방식", "出題のされ方")}">{"".join(how)}</ul>'
    if c["traps"]:
        traps = "".join(f'<li>{zh(esc(t["desc"]))}<b>{trap_count(t)}</b></li>' for t in c["traps"])
        parts += (f'<p class="cx-h">{T("常被當成陷阱的錯誤觀念", "Misconceptions used as traps", "함정으로 자주 쓰인 잘못된 개념", "ひっかけによく使われる誤った理解")}</p>'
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
    parts += f'<p class="cx-chs">{T("牽涉章節：", "Chapters involved: ", "관련 챕터: ", "関連する章：")}{T("、", ", ", ", ", "、").join(chips)}</p>'
    # data-ch: every chapter involved, the concept's own chapter first.
    chs = [c["ch"]] + [ch for ch in c["chs"] if ch != c["ch"]]
    attrs = f' data-ch="{" ".join(map(str, chs))}"' if overview else ""
    return (f'<li id="c-{c["id"]}"{attrs}><details><summary>{concept_name(c)}'
            f'<span class="cx-meta">{meta}</span></summary><div>{parts}</div></details></li>')


def concept_rule(data: dict) -> str:
    rule = esc(data["concept_rule"])
    if is_tr() and "_rule" in EN_PENDING["concepts"]:
        rule = zh_spans(rule)
    return (f'<p class="cx-rule"><strong>{T("統計方式", "How we count", "집계 방식", "集計方法")}</strong>'
            f'{T("：", ": ", ": ", "：")}{rule}</p>')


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
            f'<span>{T(f"本章 {here} 題", f"{n_questions(here)} here", f"이 챕터 {here}문항", f"この章で{here}問")}</span></span></li>'
            for c, here in sorted(also, key=lambda x: (-x[1], x[0]["ch"], x[0]["id"])))
        summary = T(f"本章考題也考到的其他章考點（{len(also)}）",
                    f"Concepts of other chapters tested by this chapter's questions ({len(also)})",
                    f"이 챕터 문제가 함께 다룬 다른 챕터의 출제 포인트 ({len(also)})",
                    f"この章の過去問で併せて問われた他の章の出題ポイント（{len(also)}）")
        also_html = f'<details class="cx-also"><summary>{summary}</summary><ul>{lis}</ul></details>'
    total_q = len({h["q"] for c in own for h in c["how"]})
    k = part_of(data, n)
    part_link = (f'<a href="{ep(f"/exam/concepts-p{k}")}?ch={n}">{esc(part_name(data, k))} '
                 f'{T("考點頁", "concepts page", "출제 포인트 페이지", "出題ポイントのページ")}</a>')
    hub_link = f'<a href="{ep("/exam/concepts")}">{T("考點總覽", "Key concepts overview", "출제 포인트 총정리", "出題ポイント総覧")}</a>'
    intro = T(f'本章 {len(own)} 個考點，出現在 {total_q} 題，依考過的題數排序。'
              '點開考點可看到每一次的考法；題號可直接跳到該題。'
              f'本章考點也收在{part_link}，所有章節的考點請見{hub_link}。',
              f'{len(own)} concepts from this chapter, tested in {n_questions(total_q)}, most tested first. '
              'Open a concept to see each way it was tested; a question number jumps to that question. '
              f'These concepts are also on the {part_link}; concepts of every chapter are in the {hub_link}.',
              f'이 챕터의 출제 포인트 {len(own)}개, {n_questions(total_q)}에 출제됨, 출제 문항 수 순으로 정렬. '
              '출제 포인트를 펼치면 매번의 출제 방식이 보이고, 문항 번호를 누르면 해당 문제로 이동함. '
              f'이 챕터의 출제 포인트는 {part_link}에도 있으며, 모든 챕터의 출제 포인트는 {hub_link}에서 볼 수 있음.',
              f'この章の出題ポイントは{len(own)}個で、{total_q}問に出題されています。過去問での出題数が多い順に並べています。'
              '出題ポイントを開くと毎回の出題のされ方が確認でき、問題番号を押すとその問題に移動します。'
              f'この章の出題ポイントは{part_link}にも掲載しています。全章の出題ポイントは{hub_link}をご覧ください。')
    html_out = (
        '<section class="cx-block" aria-labelledby="concepts-h">'
        f'<h2 id="concepts-h" class="ex-h2">{T("本章考點", "Key concepts", "이 챕터의 출제 포인트", "この章の出題ポイント")}</h2>'
        f'<p class="ex-meta">{intro}</p>'
        f'{concept_rule(data)}<ol class="cx-list">{items}</ol>{also_html}</section>'
    )
    return html_out, len(own)


def concept_tools(options: str, *, hub: bool) -> str:
    """Search box, chapter filter and sort switch (hidden until exam.js wires them)."""
    target = "cx-results" if hub else "cx-all"
    label = (T("搜尋所有考點（中文或英文名稱）", "Search all concepts (by name)", "모든 출제 포인트 검색 (이름)", "すべての出題ポイントを検索（日本語名または英語名）") if hub
             else T("搜尋本頁考點（中文、英文或考法）", "Search this page's concepts (name or how tested)",
                    "이 페이지의 출제 포인트 검색 (이름 또는 출제 방식)",
                    "このページの出題ポイントを検索（日本語名、英語名、出題のされ方）"))
    placeholder = T("例如 pemphigus、Dsg1、光敏感", "e.g. pemphigus, Dsg1, photosensitivity", "예: pemphigus, Dsg1, 광과민", "例：pemphigus、Dsg1、光線過敏")
    return (
        '<div class="cx-tools" data-cx-tools hidden>'
        f'<label class="ex-search-label" for="cx-q">{label}</label>'
        '<input id="cx-q" class="ex-search-input cx-q" type="search" autocomplete="off" autocapitalize="off" '
        f'spellcheck="false" enterkeyhint="search" placeholder="{placeholder}" aria-controls="{target}">'
        '<div class="cx-filters">'
        f'<label class="ex-check">{T("章節", "Chapter", "챕터", "章")} <select class="ex-select cx-ch-select" '
        f'aria-label="{T("依章節篩選", "Filter by chapter", "챕터별 필터", "章で絞り込み")}" aria-controls="{target}">'
        f'<option value="">{T("全部章節", "All chapters", "전체 챕터", "すべての章")}</option>{options}</select></label>'
        f'<label class="ex-check">{T("排序", "Sort", "정렬", "並べ替え")} <select class="ex-select cx-sort" '
        f'aria-label="{T("排序方式", "Sort order", "정렬 방식", "並べ替えの方法")}" aria-controls="{target}">'
        f'<option value="n">{T("考過的題數", "Most tested", "출제 문항 수", "出題数")}</option>'
        f'<option value="ch">{T("章節順序", "Chapter order", "챕터 순서", "章の順")}</option></select></label></div>'
        '<p class="cx-status" role="status" aria-live="polite"></p></div>'
    )


def chapter_options(data, concepts) -> str:
    per_chapter = Counter(ch for c in concepts for ch in c["chs"])
    return "".join(
        f'<option value="{ch}">Ch.{ch} {esc(data["chapters"][ch]["title"])}{T("（%d）", " (%d)", " (%d)", "（%d）") % per_chapter[ch]}</option>'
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
        f'<span class="cx-meta"><b>{T(f"{len(items)} 個考點", f"{len(items)} concepts", f"출제 포인트 {len(items)}개", f"{len(items)}個の出題ポイント")}</b></span></li>'
        for k, items in sorted(by_part.items()))
    empty = T("沒有符合的考點，請換個關鍵字或章節。", "No concepts match. Try another keyword or chapter.",
              "일치하는 출제 포인트가 없음. 다른 키워드나 챕터로 찾아볼 것.",
              "該当する出題ポイントがありません。キーワードや章を変えてお試しください。")
    body = (
        f'<p class="ex-kicker">{T("考點", "Key concepts", "출제 포인트", "出題ポイント")}</p>'
        f'<h1 class="ex-h1">{T("考點總覽", "Key Concepts Overview", "출제 포인트 총정리", "出題ポイント総覧")}</h1>'
        '<p class="ex-lead">'
        + T(f'把 101–115 年 {n_q} 題拆成 {len(concepts)} 個考點，其中 {multi} 個考過兩題以上。'
            '考點依 Fitzpatrick 9e 的 Part 分頁，每頁依考過的題數排序；點開考點可看到每一次的考法、牽涉的章節，'
            '以及常被拿來當陷阱的錯誤觀念。',
            f'The {n_q} questions of ROC years 101–115 (2012–2026) broken down into {len(concepts)} tested concepts, '
            f'{multi} of them tested by two or more questions. Concepts are grouped by Fitzpatrick 9e Part, '
            'each page most tested first; open a concept to see each way it was tested, the chapters involved '
            'and the misconceptions used as distractors.',
            f'민국 101–115년(2012–2026년) 기출 {n_q}문항을 출제 포인트 {len(concepts)}개로 나누었고, '
            f'그중 {multi}개는 2문항 이상 출제됨. 출제 포인트는 Fitzpatrick 9e의 Part별로 페이지를 나누고, '
            '각 페이지는 출제 문항 수 순으로 정렬함. 출제 포인트를 펼치면 매번의 출제 방식, 관련 챕터, '
            '함정으로 자주 쓰인 잘못된 개념을 볼 수 있음.',
            f'民国101–115年（2012–2026年）の{n_q}問を{len(concepts)}個の出題ポイントに分け、そのうち{multi}個は2問以上に出題されています。'
            'Fitzpatrick 9eのPartごとにページを分け、各ページは出題数が多い順に並べています。出題ポイントを開くと、'
            '毎回の出題のされ方、関連する章、ひっかけによく使われる誤った理解を確認できます。')
        + '</p>'
        f'{NOTICE}{concept_rule(data)}'
        f'<div class="cx-hub" data-cx-hub="{index_url}">{concept_tools(chapter_options(data, concepts), hub=True)}'
        '<ol class="cx-links" id="cx-results" hidden></ol>'
        f'<p class="ex-pending cx-empty" hidden>{empty}</p>'
        '<div class="ex-more-wrap cx-more-wrap" hidden>'
        f'<button type="button" class="ex-more" aria-controls="cx-results">{T("載入更多", "Load more", "더 보기", "さらに読み込む")}</button></div></div>'
        f'<section aria-labelledby="cx-parts-h"><h2 id="cx-parts-h" class="ex-h2">'
        f'{T("依 Fitzpatrick Part 瀏覽", "Browse by Fitzpatrick Part", "Fitzpatrick Part별 보기", "Fitzpatrick Partから探す")}</h2>'
        f'<ul class="cx-links cx-parts">{parts}</ul></section>'
        f'<section aria-labelledby="cx-top-h"><h2 id="cx-top-h" class="ex-h2">'
        f'{T("最常考的考點", "Most tested concepts", "가장 많이 출제된 출제 포인트", "出題数の多い出題ポイント")}</h2>'
        '<p class="ex-meta">'
        + T(f'考過 {HUB_TOP_MIN} 題以上的 {len(top)} 個考點，依題數排序；點選後到所屬 Part 的考點頁看完整考法。',
            f'The {len(top)} concepts tested by {HUB_TOP_MIN} or more questions, most tested first; '
            "each opens on its Part's page with every way it was tested.",
            f'{HUB_TOP_MIN}문항 이상 출제된 출제 포인트 {len(top)}개, 출제 문항 수 순. '
            '누르면 해당 Part의 출제 포인트 페이지에서 전체 출제 방식을 볼 수 있음.',
            f'{HUB_TOP_MIN}問以上に出題された{len(top)}個の出題ポイントを、出題数の多い順に表示します。'
            '選択すると、所属するPartの出題ポイントのページで出題のされ方をすべて確認できます。')
        + '</p>'
        f'<ol class="cx-links">{"".join(concept_link(data, c) for c in top)}</ol></section>'
    )
    title = T("皮膚科專科醫師考試考點總覽", "Dermatology Board Exam: Key Concepts Overview",
              "피부과 전문의 시험 출제 포인트 총정리",
              "皮膚科専門医試験の出題ポイント総覧")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年考題拆解的 {len(concepts)} 個考點，依 Fitzpatrick Part 分頁、"
             "依出題次數排序，列出每次的考法、牽涉的章節與常見陷阱選項。",
             f"The {len(concepts)} concepts tested by the Taiwan dermatology board exam in ROC years 101–115 "
             "(2012–2026), grouped by Fitzpatrick Part and ranked by how often they were tested, with each way "
             "they were tested, the chapters involved and common distractors.",
             f"대만 피부과 전문의 시험 민국 101–115년(2012–2026년) 기출문제를 나눈 출제 포인트 {len(concepts)}개를 "
             "Fitzpatrick Part별로 나누고 출제 횟수 순으로 정렬해, 매번의 출제 방식, 관련 챕터와 "
             "자주 나오는 함정 선택지를 정리함.",
             f"皮膚科専門医試験（台湾）の筆記試験、民国101–115年（2012–2026年）の過去問を分解した{len(concepts)}個の出題ポイントを、"
             "Fitzpatrick Partごとにページを分け、出題回数順に並べて、毎回の出題のされ方、関連する章、"
             "よくあるひっかけ選択肢をまとめています。")
    pending = is_tr() and ("_rule" in EN_PENDING["concepts"] or any(concept_pending(c) for c in top))
    return page(shell, path="/exam/concepts", title=fit_title(title) if is_tr() else f"{title} | 陳翊嘉醫師 · ChenDermatologist",
                description=desc, og_title=title, crumbs=[(T("考點總覽", "Key concepts", "출제 포인트 총정리", "出題ポイント総覧"), "/exam/concepts")],
                jsonld_type="CollectionPage", body=body, page_kind="concepts-hub", card=card, pending=pending)


def concepts_part_page(shell, data, k: int, concepts: list[dict], parts: list[int], card) -> str:
    """Every concept whose own chapter is in Fitzpatrick Part k, in full."""
    name = part_name(data, k)
    items = "".join(concept_item(c, data, on_page=set(), current_chapter=None, overview=True) for c in concepts)
    chapters = sorted({c["ch"] for c in concepts})
    at = parts.index(k)
    hub = T("考點總覽", "Key concepts overview", "출제 포인트 총정리", "出題ポイント総覧")
    nav = []
    if at:
        nav.append(f'<a href="{ep(f"/exam/concepts-p{parts[at - 1]}")}">← {esc(part_name(data, parts[at - 1]))}</a>')
    nav.append(f'<a href="{ep("/exam/concepts")}">{hub}</a>')
    if at + 1 < len(parts):
        nav.append(f'<a href="{ep(f"/exam/concepts-p{parts[at + 1]}")}">{esc(part_name(data, parts[at + 1]))} →</a>')
    pager = f'<p class="ex-meta cx-pager">{" · ".join(nav)}</p>'
    span = f"Ch.{chapters[0]}–{chapters[-1]}" if len(chapters) > 1 else f"Ch.{chapters[0]}"
    hub_link = f'<a href="{ep("/exam/concepts")}">{hub}</a>'
    empty = T("沒有符合的考點，請換個關鍵字或章節。", "No concepts match. Try another keyword or chapter.",
              "일치하는 출제 포인트가 없음. 다른 키워드나 챕터로 찾아볼 것.",
              "該当する出題ポイントがありません。キーワードや章を変えてお試しください。")
    body = (
        f'<p class="ex-kicker">{T("考點", "Key concepts", "출제 포인트", "出題ポイント")} · Fitzpatrick 9e</p>'
        f'<h1 class="ex-h1">{esc(name)} {T("考點", "Concepts", "출제 포인트", "出題ポイント")}</h1>'
        '<p class="ex-lead">'
        + T(f'本頁收錄所屬章節在 {esc(name)}（{span}）的 {len(concepts)} 個考點，'
            '依考過的題數排序；點開考點可看到每一次的考法、牽涉的章節，以及常被拿來當陷阱的錯誤觀念。'
            f'其他 Part 的考點與跨頁搜尋請見{hub_link}。',
            f'The {len(concepts)} concepts whose own chapter is in {esc(name)} ({span}), most tested first; '
            'open a concept to see each way it was tested, the chapters involved and the misconceptions used '
            f'as distractors. Concepts of other Parts, and a search across all of them, are in the {hub_link}.',
            f'소속 챕터가 {esc(name)}({span})에 속하는 출제 포인트 {len(concepts)}개, 출제 문항 수 순. '
            '출제 포인트를 펼치면 매번의 출제 방식, 관련 챕터, 함정으로 자주 쓰인 잘못된 개념을 볼 수 있음. '
            f'다른 Part의 출제 포인트와 전체 검색은 {hub_link}에서 볼 수 있음.',
            f'所属する章が{esc(name)}（{span}）にある{len(concepts)}個の出題ポイントです。'
            '出題数の多い順に並べています。出題ポイントを開くと、毎回の出題のされ方、関連する章、ひっかけによく使われる誤った理解を確認できます。'
            f'他のPartの出題ポイントと横断検索は{hub_link}をご覧ください。')
        + f'</p>{pager}{NOTICE}{concept_rule(data)}'
        f'{concept_tools(chapter_options(data, concepts), hub=False)}'
        f'<ol class="cx-list" id="cx-all" data-cx-page="{CONCEPT_PAGE_SIZE}">{items}</ol>'
        f'<p class="ex-pending cx-empty" hidden>{empty}</p>'
        '<div class="ex-more-wrap cx-more-wrap" hidden>'
        f'<button type="button" class="ex-more" aria-controls="cx-all">{T("載入更多", "Load more", "더 보기", "さらに読み込む")}</button></div>'
        f'{pager}'
    )
    title = T(f"專科考試考點：{name}", f"Board Exam Concepts: {name}", f"전문의 시험 출제 포인트: {name}", f"専門医試験の出題ポイント：{name}")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年考點中，屬於 Fitzpatrick 9e {name}（{span}）"
             f"的 {len(concepts)} 個考點，依出題次數排序，列出每次的考法、牽涉的章節與常見陷阱選項。",
             f"The {len(concepts)} Taiwan dermatology board exam concepts (ROC years 101–115) from Fitzpatrick 9e "
             f"{name} ({span}), ranked by how often they were tested, with each way they were tested, "
             "the chapters involved and common distractors.",
             f"대만 피부과 전문의 시험 민국 101–115년 출제 포인트 가운데 Fitzpatrick 9e {name}({span})에 속하는 "
             f"{len(concepts)}개를 출제 횟수 순으로 정렬하고, 매번의 출제 방식, 관련 챕터와 자주 나오는 함정 선택지를 정리함.",
             f"皮膚科専門医試験（台湾）の民国101–115年（2012–2026年）の出題ポイントのうち、Fitzpatrick 9e {name}（{span}）に属する"
             f"{len(concepts)}個を出題回数順に並べ、毎回の出題のされ方、関連する章、よくあるひっかけ選択肢をまとめています。")
    pending = is_tr() and ("_rule" in EN_PENDING["concepts"] or any(concept_pending(c) for c in concepts))
    return page(shell, path=f"/exam/concepts-p{k}", title=fit_title(title),
                description=desc, og_title=title,
                crumbs=[(T("考點總覽", "Key concepts", "출제 포인트 총정리", "出題ポイント総覧"), "/exam/concepts"), (name, f"/exam/concepts-p{k}")],
                jsonld_type="CollectionPage", body=body, page_kind="concepts", card=card, pending=pending)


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
    '<span class="ex-legend"><span><mark class="ex-key">螢光</mark>＝考過（後附題號）</span>'
    '<span><span class="ex-legend-trap">紅框</span>＝易錯陷阱</span>'
    '<span><strong class="ex-n">粗體數字</strong>＝門檻值</span></span></div>'
)
NOTES_TOOLS_EN = (
    '<div class="ex-notes-tools">'
    '<span class="ex-legend"><span><mark class="ex-key">Highlighted</mark> = tested (question numbers follow)</span>'
    '<span><span class="ex-legend-trap">Red box</span> = common trap</span>'
    '<span><strong class="ex-n">Bold numbers</strong> = cut-off values</span></span></div>'
)
NOTES_TOOLS_KO = (
    '<div class="ex-notes-tools">'
    '<span class="ex-legend"><span><mark class="ex-key">형광 표시</mark> = 출제됨 (뒤에 문항 번호)</span>'
    '<span><span class="ex-legend-trap">빨간 상자</span> = 자주 틀리는 함정</span>'
    '<span><strong class="ex-n">굵은 숫자</strong> = 기준값</span></span></div>'
)
NOTES_TOOLS_JA = (
    '<div class="ex-notes-tools">'
    '<span class="ex-legend"><span><mark class="ex-key">マーカー</mark> = 出題あり（後ろに問題番号）</span>'
    '<span><span class="ex-legend-trap">赤枠</span> = よくある落とし穴</span>'
    '<span><strong class="ex-n">太字の数字</strong> = 基準値</span></span></div>'
)


# Filled and unhidden by exam.js (reading coverage of this chapter's notes);
# stays hidden without JS or storage.
READING_STATUS = '<p class="ex-reading" id="ex-reading" hidden></p>'


# ---------------------------------------------------------------- pages

def chapter_page(shell, data, chapter: dict, qs: list[dict]) -> str:
    n = chapter["chapter"]
    if is_tr():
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
    # After the notes, so a chapter opens on its first section (user decision 2026-12-25).
    links = links_html(data["links"].get(n))
    body = (
        f'<p class="ex-kicker">Fitzpatrick 9e · {esc(chapter["part"].title() if chapter["part"] else "")}</p>'
        f'<h1 class="ex-h1">Ch.{n} {esc(chapter["title"])}{zh_h1}</h1>'
        f'<p class="ex-meta">原書 p.{chapter["pageStart"]}–{chapter["pageEnd"]} · '
        + (f'考題共 {len(qs)} 題（已有詳解 {explained} 題）</p>{years_html(year_text)}' if qs
           else '101–115 年歷屆未出題</p>')
        + f'{NOTICE}{toc_html(note, len(qs), mobile=True, concepts=n_concepts, links=bool(links))}'
        f'{notes_html}{links}{concepts_html}'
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
                toc=toc_html(note, len(qs), concepts=n_concepts, links=bool(links)), card=card)


def en_notes(n: int, note: str) -> tuple[str, set[str], int]:
    """(notes with every current translation applied, pending section ids, translated
    section count) in the build language. A pending section (zh changed since
    translation, or not translated yet) keeps its Chinese text; chapter_page_en marks it."""
    import _exam_en

    unit = f"notes/fitz-{n}"
    pending: set[str] = set()
    done = [0]

    def translate(sid: str, runs: list[str]) -> list[str]:
        rec, status = overlay_get(unit, sid, runs)
        if status in ("stale", "missing"):
            EN_PENDING[unit].add(sid)
            pending.add(sid)
        elif status == "en":
            done[0] += 1
        return rec

    return EN_REF_GAP.sub(r"\1 ", _exam_en.render_notes(note, translate)), pending, done[0]


# The zh notes run a page reference straight into the next sentence (no spaces in
# Chinese); in English a word or highlighted fact after it needs a space.
EN_REF_GAP = re.compile(r'(<span class="ex-ref[^"]*">[^<]*</span>)(?=[A-Za-z0-9(가-힯]|<(?:mark|strong|em)\b)')


def mark_pending_sections(note: str, pending: set[str]) -> str:
    """Pending note sections: Chinese runs tagged lang="zh-Hant", a pending note under the heading.
    Runs on the note source: a {{hit:…}} placeholder stays outside the tags, because expand_hits()
    puts a label in the page language there."""
    def repl(m: re.Match) -> str:
        if m.group(1) not in pending:
            return m.group(0)
        sec = "".join(part if part.startswith("{{hit:") else zh_spans(part)
                      for part in re.split(r"(\{\{hit:[^{}]*\}\})", m.group(0)))
        return re.sub(r"(</h2>)", lambda h: h.group(1) + pending_note(), sec, count=1)
    return re.sub(r'<section class="ex-note" id="([a-z0-9-]+)"[^>]*>.*?</section>', repl, note, flags=re.S)


def chapter_page_en(shell, data, chapter: dict, qs: list[dict]) -> str:
    """Translated (English, Korean) chapter page: the questions and the translated study
    notes (notes batches, user decision 2026-12-07). A section not translated yet, or edited
    in zh since translation, shows the Chinese, marked; this holds for every section of a
    chapter not translated at all, so its anchors and outline stay. Pending while any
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
        marked = mark_pending_sections(note_en, pending)
        rendered = add_note_weights(wrap_tables(expand_marks(expand_hits(marked, n, on_page), on_page)),
                                    zh_note_weights(note, n, on_page))
        notes_html = (f'<section class="ex-notes" aria-labelledby="notes-h"><h2 id="notes-h" class="ex-h2">'
                      f'{TR("Study notes", "핵심 정리", "章の要点")}</h2>'
                      f'{by_lang(NOTES_TOOLS_EN, NOTES_TOOLS_KO, NOTES_TOOLS_JA)}{READING_STATUS}'
                      f'{rendered}</section>')
    else:
        notes_html = (f'<section class="ex-notes"><h2 class="ex-h2">{TR("Study notes", "핵심 정리", "章の要点")}</h2>'
                      f'<p class="ex-pending">{TR("Notes for this chapter have not been written yet.", "이 챕터의 핵심 정리는 아직 준비 중임.", "この章の要点はまだ準備中です。")}'
                      '</p></section>')
    year_text = TR(" · ", " · ", " · ").join(TR(f"year {y}: {c}", f"{y}년: {c}문항", f"{ja_year(y)}：{c}問") for y, c in sorted(years.items()))
    concepts_html, n_concepts = chapter_concepts_html(data, n, on_page)
    # Pending concepts it shows: its own, and (by name) those of other chapters its questions tested.
    concepts_pending = bool(n_concepts) and (
        "_rule" in EN_PENDING["concepts"]
        or any(concept_pending(c) for c in data["concepts"]
               if c["ch"] == n or any(h["q"] in on_page for h in c["how"])))
    # After the notes, so a chapter opens on its first section (user decision 2026-12-25).
    links = links_html(data["links"].get(n))
    body = (
        f'<p class="ex-kicker">Fitzpatrick 9e · {esc(chapter["part"].title() if chapter["part"] else "")}</p>'
        f'<h1 class="ex-h1">Ch.{n} {esc(chapter["title"])}</h1>'
        f'<p class="ex-meta">{TR("Textbook pp.", "교재", "教科書")} {chapter["pageStart"]}–{chapter["pageEnd"]}{TR("", "쪽", "ページ")} · '
        + (TR(f'{len(qs)} questions ({explained} with explanations)', f'기출 {len(qs)}문항 (해설 {explained}문항)', f'過去問{len(qs)}問（解説あり{explained}問）')
           + f'</p>{years_html(year_text)}' if qs
           else TR("not tested in ROC years 101–115", "민국 101–115년 기출 없음", "民国101–115年（2012–2026年）の出題なし") + "</p>")
        + NOTICE
        + (toc_html(note_en, len(qs), mobile=True, concepts=n_concepts, links=bool(links), pending=pending) if note_en else "")
        + notes_html + links + concepts_html
        + (f'<section aria-labelledby="qs-h"><h2 id="qs-h" class="ex-h2">{TR("Questions", "기출문제", "過去問")}</h2>{mode_bar()}'
           + "".join(question_html(q, data, current_chapter=n) for q in qs) + "</section>" if qs else "")
    )
    title = TR(f"Fitzpatrick Ch.{n} {chapter['title']}: Board Exam Questions",
               f"Fitzpatrick Ch.{n} {chapter['title']}: 전문의 시험 핵심 정리와 기출문제",
               f"Fitzpatrick Ch.{n} {chapter['title']}：専門医試験の要点と過去問")
    desc = TR(f"Dermatology board exam review for Fitzpatrick's Dermatology 9e chapter {n}, {chapter['title']}"
              + (f": {len(qs)} past questions from ROC years 101–115 (2012–2026)"
                 + (" with explanations." if explained else ".") if qs else "."),
              f"피부과 전문의 시험 공부 노트: Fitzpatrick's Dermatology 9e Ch.{n} {chapter['title']}"
              + (f". 민국 101–115년(2012–2026년) 기출 {len(qs)}문항을 공식 정답"
                 + (", 교재 쪽수를 밝힌 해설" if explained else "")
                 + ("과 함께 싣고 핵심 정리를 덧붙임." if note else "과 함께 실음.") if qs
                 else ". 민국 101–115년(2012–2026년)에는 출제되지 않았으며 핵심 정리를 실음."),
              f"皮膚科専門医試験の学習ノート：Fitzpatrick's Dermatology 9e Ch.{n} {chapter['title']}"
              + (f"。民国101–115年（2012–2026年）の過去問{len(qs)}問を公式解答"
              + ("と、教科書のページを示した解説" if explained else "")
              + ("とともに掲載し、章の要点もまとめています。" if note else "とともに掲載しています。") if qs
              else "。民国101–115年（2012–2026年）には出題がなく、章の要点をまとめています。"))
    card = (f"fitz-{n}", {})
    return page(shell, path=zh_path, title=fit_title(title), description=desc, og_title=title,
                crumbs=[(f"Ch.{n}", zh_path)], jsonld_type="WebPage", body=body, page_kind="chapter",
                toc=toc_html(note_en, len(qs), concepts=n_concepts, links=bool(links), pending=pending) if note_en else "", card=card,
                pending=bool(pending) or concepts_pending)


def year_page(shell, data, year: int, qs: list[dict]) -> str:
    n_expl = sum(1 for q in qs if q["id"] in data["explanations"])
    body = (
        f'<p class="ex-kicker">{T("年度考古卷", "Past paper", "연도별 기출문제", "年度別過去問")}</p><h1 class="ex-h1">'
        + T(f"{year} 年度皮膚科專科醫師甄審筆試 · 選擇題",
            f"Year {year} ({year + 1911}) Taiwan Dermatology Board Exam · Multiple Choice",
            f"민국 {year}년({year + 1911}년) 대만 피부과 전문의 필기시험 · 객관식",
            f"民国{year}年（{year + 1911}年）皮膚科専門医試験（台湾）の筆記試験 · 選択式問題")
        + '</h1><p class="ex-meta">'
        + T(f"共 {len(qs)} 題 · 已有詳解 {n_expl} 題", f"{len(qs)} questions · {n_expl} with explanations",
            f"총 {len(qs)}문항 · 해설 {n_expl}문항",
            f"全{len(qs)}問 · 解説あり{n_expl}問")
        + f'</p>{NOTICE}'
        '<div class="ex-exam-bar" data-exam-bar>'
        f'<button type="button" class="ex-start">{T("開始計時作答", "Start timed attempt", "시간 재며 풀기 시작", "時間を計って解答を開始")}</button>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        f'<button type="button" class="ex-finish">{T("交卷並計分", "Finish and score", "제출하고 채점", "提出して採点")}</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        f"{mode_bar()}"
        + "".join(question_html(q, data, show_year=False) for q in qs)
    )
    title = T(f"{year} 年皮膚科專科醫師甄審筆試選擇題（考古卷）",
              f"Year {year} ({year + 1911}) Dermatology Board Exam Past Paper",
              f"민국 {year}년({year + 1911}년) 피부과 전문의 시험 기출문제",
              f"民国{year}年（{year + 1911}年）皮膚科専門医試験（台湾）の過去問")
    desc = T(f"{year} 年度皮膚科專科醫師甄審筆試選擇題 {len(qs)} 題，可計時作答、交卷計分，並對照官方答案與 Fitzpatrick 詳解。",
             f"All {len(qs)} multiple-choice questions of the ROC year {year} ({year + 1911}) Taiwan dermatology "
             "board exam: timed attempt and scoring, official answers and explanations citing Fitzpatrick 9e.",
             f"민국 {year}년({year + 1911}년) 대만 피부과 전문의 필기시험 객관식 {len(qs)}문항 전체. "
             "시간을 재며 풀고 제출해 채점할 수 있으며, 공식 정답과 Fitzpatrick 9e 쪽수를 밝힌 해설을 함께 확인할 수 있음.",
             f"民国{year}年（{year + 1911}年）の台湾皮膚科専門医試験の筆記試験、選択式問題{len(qs)}問を全問掲載しています。"
             "時間を計って解答し、提出して採点できるほか、公式解答とFitzpatrick 9eのページを示した解説を確認できます。")
    card = (f"year-{year}", {"kicker": "專科考試 · 考古卷", "title": f"{year} 年甄審筆試",
                             "subtitle": "皮膚科專科醫師甄審筆試選擇題",
                             "foot": f"選擇題 {len(qs)} 題 · 計時作答"})
    return page(shell, path=f"/exam/year-{year}", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(T(f"{year} 年", f"Year {year}", f"{year}년", ja_year(year)), f"/exam/year-{year}")],
                jsonld_type="WebPage", body=body, page_kind="year", card=card)


def book_expl_note(data, qs: list[dict]) -> str:
    """How many of the page's questions have an explanation (worded from the data)."""
    done = sum(1 for q in qs if q["id"] in data["explanations"])
    if is_tr():
        have = (TR("Every question has an explanation", "모든 문항에 해설이 있음", "全問に解説があります") if done == len(qs)
                else TR(f"{done} of them have explanations; the rest show the official answer only",
                        f"그중 {done}문항에 해설이 있고, 나머지는 공식 정답만 표시함",
                        f"うち{done}問に解説があり、残りは公式解答のみ表示します"))
        return have + TR(". Sources are the textbook pages cited with each question; questions also covered "
                         "by Fitzpatrick show the chapter next to the question number.",
                         ". 근거는 각 문항에 붙은 교재 쪽수를 참고할 것. Fitzpatrick에서도 다루는 문항은 "
                         "문항 번호 옆에 챕터를 표시함.",
                         "。根拠は各問題に付記した教科書のページを参照してください。Fitzpatrickでも扱われる問題は、"
                         "問題番号の横に章を表示します。")
    have = "每題都有詳解" if done == len(qs) else f"其中 {done} 題有詳解，其餘只列出官方答案"
    return f"{have}，依據見每題所附的書目頁碼；Fitzpatrick 也有涵蓋的題目，題號旁會標出章節。"


def book_page(shell, data, book: str, qs: list[dict]) -> str:
    name, zh_short = OTHER_BOOKS[book]
    short = book_names(book)[1]
    body = (
        f'<p class="ex-kicker">{T("其他參考書", "Other reference books", "기타 참고서", "その他の参考書")}</p><h1 class="ex-h1">'
        + T(f"{esc(short)}題 · {esc(name)}", f"{esc(short)} questions · {esc(name)}",
            f"{esc(short)} 문제 · {esc(name)}",
            f"{esc(short)}問題 · {esc(name)}") + '</h1><p class="ex-meta">'
        + T(f"主要考 {esc(name)} 內容的考題，共 {len(qs)} 題。",
            f"Questions mainly on {esc(name)}: {len(qs)} in all. ",
            f"주로 {esc(name)} 내용을 묻는 문제, 총 {len(qs)}문항. ",
            f"主に{esc(name)}の内容を問う問題、全{len(qs)}問。")
        + f"{book_expl_note(data, qs)}</p>"
        f"{NOTICE}{mode_bar()}" + "".join(question_html(q, data) for q in qs)
    )
    title = T(f"皮膚科專科考試 {short}題（{name}）", f"Dermatology Board Exam {short} Questions ({name})",
              f"피부과 전문의 시험 {short} 문제 ({name})",
              f"皮膚科専門医試験の{short}問題（{name}）")
    desc = T(f"皮膚科專科醫師甄審筆試 101–115 年中以 {name} 為主的{short}題，共 {len(qs)} 題，附官方答案。",
             f"The {len(qs)} {short.lower()} questions of the ROC year 101–115 (2012–2026) Taiwan dermatology "
             f"board exams that mainly test {name}, with official answers.",
             f"대만 피부과 전문의 필기시험 민국 101–115년(2012–2026년) 기출 가운데 주로 {name} 내용을 묻는 "
             f"{short} 문제 {len(qs)}문항을 공식 정답과 함께 정리함.",
             f"台湾皮膚科専門医試験の筆記試験、民国101–115年（2012–2026年）の過去問のうち、主に{name}の内容を問う"
             f"{short}問題{len(qs)}問を、公式解答とともにまとめています。")
    card = (book, {"kicker": "專科考試 · 其他參考書", "title": f"{zh_short}題", "subtitle": name,
                   "foot": f"考題 {len(qs)} 題"})
    return page(shell, path=f"/exam/{book}", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(T(f"{short}題", f"{short} questions", f"{short} 문제", f"{short}問題"), f"/exam/{book}")],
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
            name = f"Ch.{n} {data['chapters'][n]['title']}" + (f"（{zh}）" if zh and not is_tr() else "")
            count = (T(f"{len(by_chapter[n])} 題", f"{len(by_chapter[n])} Q", f"{len(by_chapter[n])}문항", f"{len(by_chapter[n])}問") if n in tested
                     else T("0 題，僅模擬題", "0 Q, mock only", "0문항, 모의 문제만", "0問、模擬問題のみ"))
            boxes.append(
                f'<label class="ex-check"><input type="checkbox" name="ex-chap" value="{n}" aria-label="{esc(name)}"> '
                f'<span>{esc(name)} <span class="ex-chap-n">{count}</span></span></label>')
        out.append(
            f'<details class="ex-chap-part"><summary>{esc(part_name(data, k))} '
            f'<span class="ex-chap-n" data-part-picked="{k}">'
            + T(f"（{len(boxes)} 章）", f"({len(boxes)} chapters)", f"({len(boxes)}개 챕터)", f"（{len(boxes)}章）") + '</span></summary>'
            f'<div class="ex-chap-list" data-part="{k}">'
            f'<button type="button" class="ex-part-all" aria-label="{esc(part_name(data, k))} '
            + T("全選或全不選", "select or clear all", "전체 선택 또는 해제", "全選択・全解除") + '">'
            + T("整個 Part 全選／全不選", "Select or clear the whole Part", "Part 전체 선택/해제", "Part全体を全選択・全解除") + '</button>'
            f'{"".join(boxes)}</div></details>')
    if is_tr():
        every, pick = TR("All chapters", "전체 챕터", "すべての章"), TR("Choose chapters", "챕터 직접 선택", "章を選択")
        return (
            f'<fieldset class="ex-fieldset ex-chap-set"><legend>{TR("Chapters", "챕터", "章")}</legend>'
            f'<label class="ex-check"><input type="radio" name="ex-scope" value="all" aria-label="{every}" checked> {every}</label>'
            f'<label class="ex-check"><input type="radio" name="ex-scope" value="pick" aria-label="{pick}"> {pick}</label>'
            '<div class="ex-chap-pick" hidden>'
            '<p class="ex-mock-note">'
            + TR('Pick any number of chapters; a question can belong to several chapters and is included '
                 'if any of them is picked. Counts are past questions from ROC years 101–115.',
                 '여러 챕터를 고를 수 있음. 한 문제가 여러 챕터에 속할 수 있으며, 그중 하나만 골라도 포함됨. '
                 '문항 수는 민국 101–115년 기출문제 기준.',
                 '章はいくつでも選択できます。1つの問題が複数の章に属することがあり、そのうち1つでも選択すれば出題対象に含まれます。'
                 '問題数は民国101–115年（2012–2026年）の過去問の件数です。')
            + '</p><div class="ex-toolbar"><button type="button" class="ex-chap-none">'
            + TR("Clear chapter choice", "챕터 선택 해제", "章の選択を解除") + '</button>'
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
    if is_tr():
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
        f'<fieldset class="ex-fieldset ex-mock-set"><legend>{TR("Mock exam", "모의고사", "模擬試験")}</legend>'
        f'<label class="ex-check"><input type="checkbox" name="ex-mock" value="1" aria-label="'
        + TR(f"Mock exam (bank of {n_mock} questions)", f"모의고사 (문제은행 {n_mock}문항)", f"模擬試験（問題バンク{n_mock}問）") + '">'
        f' {TR(f"Mock exam (bank of {n_mock} questions)", f"모의고사 (문제은행 {n_mock}문항)", f"模擬試験（問題バンク{n_mock}問）")}</label>'
        '<p class="ex-mock-note">'
        + TR(f'When ticked, questions come from the mock bank instead ({MOCK_LABEL_EN}; '
             "the year choice does not apply, chapters and attempt status still do). The mock questions were newly written "
             "from Fitzpatrick and McKee in the style of past exams; each was answered independently and checked sentence by "
             "sentence against the source. Their attempts are stored separately and do not count toward past-question "
             "statistics or the wrong-answer list.",
             f'선택하면 모의 문제에서 출제함 ({MOCK_LABEL_KO}; 연도 선택은 적용되지 않고, 챕터와 풀이 상태는 선택 가능). '
             '모의 문제는 Fitzpatrick과 McKee를 바탕으로 역대 기출 유형에 맞춰 새로 작성했으며, 문항마다 독립적으로 풀어 보고 '
             '원문과 한 문장씩 대조해 확인함. 풀이 기록은 따로 저장되며 기출문제 풀이 통계와 오답 노트에는 포함되지 않음.',
             f'チェックすると、過去問の代わりに模擬問題から出題します（{MOCK_LABEL_JA}。年の選択は適用されませんが、章と解答状況の選択は有効です）。'
             "模擬問題はFitzpatrickとMcKeeをもとに、過去問の形式に合わせて新たに作成したもので、1問ずつ独立して解き、"
             "原典と1文ずつ照合して確認しています。解答記録は別に保存され、過去問の解答統計や間違いノートには含まれません。")
        + "</p></fieldset>"
    ) if n_mock else ""
    years = "".join(
        f'<label class="ex-check"><input type="checkbox" name="ex-year" value="{y}" checked '
        f'aria-label="{TR(f"Year {y}", f"{y}년", ja_year(y))}"> {TR(str(y), f"{y}년", ja_year(y))}</label>'
        for y in sorted(by_year)
    )
    year_links = "".join(f'<li><a href="{ep(f"/exam/year-{y}")}">{TR(f"Year {y}", f"{y}년", ja_year(y))}</a></li>'
                         for y in sorted(by_year))
    radio = lambda name, value, label, checked="": (  # noqa: E731
        f'<label class="ex-check"><input type="radio" name="{name}" value="{value}" aria-label="{label}"{checked}> {label}</label>')
    body = (
        f'<p class="ex-kicker">{TR("Past papers", "기출문제", "過去問")}</p>'
        f'<h1 class="ex-h1">{TR("Choose years / random questions", "연도 선택 / 무작위 출제", "年を選択・ランダム出題")}</h1>'
        f"{NOTICE}"
        '<form class="ex-practice-form" data-practice-form>'
        f"{mock}"
        f'<fieldset class="ex-fieldset ex-year-set"><legend>{TR("Exam years (ROC)", "출제 연도 (민국)", "出題年（民国）")}</legend>'
        f'<div class="ex-checks">{years}</div>'
        f'<div class="ex-toolbar"><button type="button" class="ex-years-all">{TR("Select all", "전체 선택", "すべて選択")}</button>'
        f'<button type="button" class="ex-years-none">{TR("Clear all", "전체 해제", "すべて解除")}</button></div></fieldset>'
        f"{practice_chapters(data, by_chapter)}"
        f'<fieldset class="ex-fieldset"><legend>{TR("Attempt status", "풀이 상태", "解答状況")}</legend>'
        + radio("ex-status", "all", TR("Any", "전체", "すべて"), " checked") + radio("ex-status", "new", TR("Not attempted", "안 푼 문제", "未解答"))
        + radio("ex-status", "wrong", TR("Answered wrong", "틀린 문제", "不正解"))
        + radio("ex-status", "todo", TR("Not attempted or wrong", "안 풀었거나 틀린 문제", "未解答または不正解"))
        + '<p class="ex-mock-note">'
        + TR('Based on the attempts saved on this device; "Answered wrong" means the most recent '
             'attempt was wrong, counted separately from the wrong-answer list.',
             '이 기기에 저장된 풀이 기록 기준. "틀린 문제"는 가장 최근 풀이에서 틀린 문제를 뜻하며, 오답 노트와는 별도로 집계함.',
             'この端末に保存された解答記録に基づきます。「不正解」は直近の解答が不正解だった問題を指し、'
             '間違いノートとは別に集計します。')
        + '</p></fieldset>'
        f'<fieldset class="ex-fieldset"><legend>{TR("Number of questions", "문항 수", "問題数")}</legend>'
        f'<select name="ex-count" class="ex-select" aria-label="{TR("Number of questions", "문항 수", "問題数")}">'
        + "".join(f'<option value="{v}"{" selected" if v == 50 else ""}>{TR(str(v), f"{v}문항", f"{v}問")}</option>'
                  for v in (10, 25, 50, 100))
        + f'<option value="0">{TR("All", "전체", "すべて")}</option></select></fieldset>'
        f'<fieldset class="ex-fieldset"><legend>{TR("Order", "출제 순서", "出題順")}</legend>'
        + radio("ex-order", "random", TR("Random", "무작위", "ランダム"), " checked")
        + radio("ex-order", "year", TR("By year and number", "연도와 문항 번호 순", "年と問題番号順"))
        + '</fieldset>'
        '<div class="ex-toolbar"><button type="button" class="ex-build">'
        + TR("Build the paper and start the timer", "시험지 생성 및 타이머 시작", "試験問題を作成してタイマーを開始") + '</button>'
        '<span class="ex-build-note" aria-live="polite"></span></div></form>'
        '<div class="ex-exam-bar" data-exam-bar hidden>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        f'<button type="button" class="ex-finish">{TR("Finish and score", "제출하고 채점", "提出して採点")}</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        '<div id="ex-practice-list" class="ex-review-list">'
        '<p class="ex-pending">'
        + TR('Choose the range, number and order, then press "Build the paper".',
             '출제 범위, 문항 수와 순서를 고른 뒤 "시험지 생성"을 누를 것.',
             '出題範囲、問題数、出題順を選び、「試験問題を作成」を押してください。') + '</p></div>'
        '<noscript><p class="ex-meta">'
        + TR("This feature needs JavaScript. Without it, open a single year's past paper:",
             "이 기능은 JavaScript가 필요함. 사용할 수 없으면 연도별 기출문제를 바로 열 것:",
             "この機能にはJavaScriptが必要です。使用できない場合は、年度別の過去問を直接開いてください：") + '</p>'
        f'<ul class="ex-year-links">{year_links}</ul></noscript>'
    )
    title = TR("Dermatology Board Exam Past Papers: Choose Years or Random Questions",
               "피부과 전문의 시험 기출문제: 연도 선택과 무작위 출제",
               "皮膚科専門医試験の過去問：年の選択とランダム出題")
    desc = TR("Pick years and a question count from the ROC year 101–115 (2012–2026) Taiwan dermatology board exam "
              "multiple-choice questions, in random or exam order, with a timer and scoring"
              + (f"; or take a mock exam ({n_mock} practice questions, not official exam questions)." if n_mock else "."),
              "대만 피부과 전문의 필기시험 민국 101–115년(2012–2026년) 객관식 기출문제에서 연도와 문항 수를 골라 "
              "무작위 또는 출제 순서대로 풀고, 시간을 재며 제출해 채점할 수 있음"
              + (f". 모의고사({n_mock}문항, {MOCK_LABEL_KO})도 풀 수 있음." if n_mock else "."),
              "台湾皮膚科専門医試験の筆記試験、民国101–115年（2012–2026年）の選択式過去問から年と問題数を選び、"
              "ランダムまたは出題順で、時間を計りながら解答して提出・採点できます"
              + (f"。模擬試験（{n_mock}問、{MOCK_LABEL_JA}）も利用できます。" if n_mock else "。"))
    return page(shell, path="/exam/practice", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(TR("Choose / random", "연도 선택 / 무작위", "選択・ランダム"), "/exam/practice")],
                jsonld_type="WebPage", body=body, page_kind="practice", mock_data=bool(n_mock), card=card,
                # The mock bank renders at runtime from mock-data.json: while any mock record is
                # still untranslated the page would show Chinese questions, so it stays pending.
                pending=bool(EN_PENDING["mock"]))


def review_page(shell, card) -> str:
    if is_tr():
        body = (
            f'<p class="ex-kicker">{TR("Review tools", "복습 도구", "復習ツール")}</p>'
            f'<h1 class="ex-h1">{TR("Wrong-answer list and Anki export", "오답 노트와 Anki 내보내기", "間違いノートと Anki へのエクスポート")}</h1>'
            f"{NOTICE}"
            '<p class="ex-meta">'
            + TR("Questions answered wrong in answer mode are saved in this device's browser "
                 "(they do not sync between computers or phones). Once answered right, a question can be removed from the list.",
                 "풀이 모드에서 틀린 문제는 이 기기의 브라우저에 자동 저장됨 (다른 컴퓨터나 휴대폰과 동기화되지 않음). "
                 "맞히고 나면 오답 노트에서 뺄 수 있음.",
                 "解答モードで間違えた問題は、この端末のブラウザに自動的に保存されます（他のパソコンやスマートフォンとは同期されません）。"
                 "正解できた問題は、間違いノートから外せます。") + '</p>'
            '<div class="ex-toolbar"><button type="button" class="ex-anki" data-scope="wrong">'
            + TR("Export wrong answers to Anki (CSV)", "오답을 Anki로 내보내기 (CSV)", "間違えた問題をAnkiにエクスポート（CSV）") + '</button>'
            '<button type="button" class="ex-anki" data-scope="all">'
            + TR("Export all questions to Anki (CSV)", "전체 문제를 Anki로 내보내기 (CSV)", "全問題をAnkiにエクスポート（CSV）") + '</button>'
            '<button type="button" class="ex-clear-wrong">'
            + TR("Clear the wrong-answer list", "오답 노트 비우기", "間違いノートを空にする") + '</button></div>'
            '<p class="ex-meta">'
            + TR('To import into Anki: File → Import, field separator comma; the first field is the front, '
                 'the second the back; tick "Allow HTML in fields".',
                 'Anki로 가져오기: 파일 → 가져오기에서 필드 구분자를 쉼표로 고르고, 첫째 필드는 앞면, 둘째 필드는 뒷면이며, '
                 '"필드에서 HTML 허용"을 선택할 것.',
                 'Ankiへのインポート方法：ファイル → インポートで、フィールドの区切り文字をカンマにします。1番目のフィールドが表面、'
                 '2番目のフィールドが裏面です。「フィールドでHTMLを許可」にチェックを入れてください。') + '</p>'
            f"{mode_bar()}"
            '<div id="ex-review-list" class="ex-review-list"><p class="ex-pending">'
            + TR("No wrong answers yet, or JavaScript is disabled in this browser.",
                 "아직 틀린 문제가 없거나, 이 브라우저에서 JavaScript가 꺼져 있음.",
                 "間違えた問題がまだないか、このブラウザでJavaScriptが無効になっています。") + "</p></div>"
        )
        title = TR("Dermatology Board Exam Wrong-Answer List", "피부과 전문의 시험 오답 노트", "皮膚科専門医試験の間違いノート")
        desc = TR("Wrong-answer list for the dermatology board exam study notes: re-practise questions answered wrong "
                  "in answer mode and export them as Anki cards.",
                  "피부과 전문의 시험 공부 노트의 오답 노트: 풀이 모드에서 틀린 기출문제를 모아 다시 풀고, "
                  "Anki 카드로 내보낼 수 있음. 기록은 이 기기의 브라우저에만 저장되며 다른 기기와 동기화되지 않음.",
                  "皮膚科専門医試験の間違いノート：解答モードで間違えた過去問をまとめて解き直し、Ankiカードとしてエクスポートできます。"
                  "記録はこの端末のブラウザにのみ保存され、他の端末とは同期されません。")
        return page(shell, path="/exam/review", title=suffixed(title),
                    description=desc, og_title=title, crumbs=[(TR("Wrong answers", "오답 노트", "間違いノート"), "/exam/review")],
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
    if is_tr():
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
    """Translated /en/exam/info, /ko/exam/info: the same facts as info_page(); the linked
    announcements stay Chinese."""
    src = lambda n, label: _ext(f"{DERMA_SPECIALIST}{n}", label)  # noqa: E731
    zh_link = '<span lang="zh-Hant">{}</span>'.format
    years = ", ".join(f'<a href="{ep(f"/exam/year-{y}")}">{y}</a>' for y in range(101, 116))
    rules = src(1, zh_link("皮膚科專科醫師甄審原則"))
    scope = src(8, zh_link("甄審筆試出題參考範圍"))
    body = (
        f'<p class="ex-kicker">{TR("Exam information", "시험 정보", "試験情報")}</p>'
        '<h1 class="ex-h1">'
        + TR("Taiwan Dermatology Board Certification Exam: Information", "대만 피부과 전문의 자격시험 정보", "皮膚科専門医資格試験（台湾）の試験情報") + '</h1>'
        '<p class="ex-lead">'
        + TR('Exam dates for ROC year 116 (2027), eligibility, exam format and pass marks, summarised from the '
             f'board certification announcements of the {_ext("https://www.derma.org.tw/specialist/download.php?id=9", "Taiwanese Dermatological Association")} '
             '(in Chinese).',
             '민국 116년(2027년) 시험 일정, 응시 자격, 시험 형식과 합격 기준을 '
             f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "대만피부과학회")}의 전문의 자격시험 공고(중국어)에서 정리함.',
             '民国116年（2027年）の試験日程、受験資格、試験形式、合格基準を、'
             f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "台湾皮膚科医学会")}の'
             '専門医資格試験の公告（中国語）からまとめています。')
        + '</p>'

        '<h2 class="ex-h2" id="dates">' + TR("Exam dates, ROC year 116 (2027)", "민국 116년(2027년) 시험 일정", "民国116年（2027年）の試験日程") + '</h2>'
        f'<table class="ex-table"><thead><tr><th scope="col">{TR("Item", "항목", "項目")}</th>'
        f'<th scope="col">{TR("Date and time", "날짜와 시간", "日時")}</th>'
        f'<th scope="col">{TR("Venue", "장소", "会場")}</th></tr></thead><tbody>'
        f'<tr><td>{TR("Written exam", "필기시험", "筆記試験")}</td><td>{TR("Sunday 22 August 2027, morning", "2027년 8월 22일(일) 오전", "2027年8月22日（日）午前")}</td>'
        f'<td>{TR("To be announced", "미정", "未定")}</td></tr>'
        f'<tr><td>{TR("Oral exam", "구술시험", "口頭試験")}</td><td>{TR("Sunday 22 August 2027, afternoon", "2027년 8월 22일(일) 오후", "2027年8月22日（日）午後")}</td>'
        f'<td>{TR("To be announced", "미정", "未定")}</td></tr>'
        f'<tr><td>{TR("Registration", "접수", "受験申込")}</td><td>{TR("Dates and method to be announced", "날짜와 방법 미정", "日程と方法は未定")}</td><td>—</td></tr>'
        '</tbody></table>'
        '<p class="ex-meta">'
        + TR(f'Source: {src(14, zh_link("116年度皮膚科專科醫師甄審"))}. '
             'The certification rules require registration, exam dates and venue to be announced three months before the exam.',
             f'출처: {src(14, zh_link("116年度皮膚科專科醫師甄審"))}. '
             '자격시험 규정상 접수, 시험 날짜와 장소는 시험 3개월 전에 공고함.',
             f'出典：{src(14, zh_link("116年度皮膚科專科醫師甄審"))}。'
             '専門医認定規程では、受付、試験日程と会場を試験の3か月前までに公告することになっています。')
        + '</p><p class="ex-meta">'
        + TR('For reference, the previous year (ROC 115, 2026): registration ran from 15 July to 5 August 2026 '
             'by registered post (postmark date counts); the written exam was on Sunday 23 August, 8 am to 12 noon, and the oral '
             'exam the same afternoon, 1 to 6 pm, at the National Taiwan University College of Medicine '
             f'({src(13, zh_link("115年度皮膚科專科醫師甄審"))}).',
             '참고로 전년도(민국 115년, 2026년)에는 접수 기간이 2026년 7월 15일부터 8월 5일까지였고 등기우편으로 접수했으며 '
             '소인 날짜 기준이었음. 필기시험은 8월 23일(일) 오전 8–12시, 구술시험은 같은 날 오후 1–6시였고, '
             f'장소는 국립대만대학교 의과대학이었음 ({src(13, zh_link("115年度皮膚科專科醫師甄審"))}).',
             '参考までに、前年度（民国115年、2026年）は、受付期間が2026年7月15日から8月5日まで、書留郵便での受付'
             '（消印有効）でした。筆記試験は8月23日（日）の午前8時から正午まで、口頭試験は同日の午後1時から6時まで'
             'で、会場は国立台湾大学医学院でした'
             f'（{src(13, zh_link("115年度皮膚科專科醫師甄審"))}）。')
        + '</p>'

        '<h2 class="ex-h2" id="eligibility">' + TR("Eligibility", "응시 자격", "受験資格") + '</h2>'
        '<ul class="ex-list"><li>'
        + TR('Completed training at a dermatology residency training hospital in Taiwan, with a certificate: at least '
             '3 years 6 months for training started on or before 31 July 2019; at least 4 years for training started on or after 1 August 2019.',
             '대만 국내 피부과 전문의 수련병원에서 수련을 마치고 증명서를 받은 자: 2019년 7월 31일 이전에 수련을 시작한 경우 '
             '3년 6개월 이상, 2019년 8월 1일부터 수련을 시작한 경우 4년 이상.',
             '台湾国内の皮膚科専門医研修病院で研修を修了し、修了証明書を取得した者：'
             '2019年7月31日以前に研修を開始した場合は3年6か月以上、2019年8月1日以降に開始した場合は4年以上。')
        + '</li><li>'
        + TR('Holders of a foreign dermatology specialist certificate recognised by the association (the written exam may be waived).',
             '학회가 인정하는 외국 피부과 전문의 자격증 소지자 (필기시험 면제 가능).',
             '学会が認定する外国の皮膚科専門医資格の保有者（筆記試験が免除される場合があります）。')
        + '</li><li>'
        + TR('Those who previously held dermatology specialist status and lost it.', '피부과 전문의 자격을 가졌다가 상실한 자.', '皮膚科専門医の資格を有していたが、失効した者。')
        + '</li><li>'
        + TR('Those who passed the written exam within the previous two years but failed the oral exam.',
             '최근 2년 이내에 필기시험에 합격했으나 구술시험에 불합격한 자.',
             '過去2年以内に筆記試験に合格したが、口頭試験に不合格となった者。')
        + '</li></ul><p class="ex-meta">'
        + TR('Training time counts up to the day of the oral exam; a break of more than five years requires '
             'retraining. For military service, maternity leave or statutory reasons, candidates may sit the exam up to four '
             'months early but must make up the time before the certificate is issued. '
             f'See the {rules} (certification rules, amended 12 October 2026).',
             '수련 기간은 구술시험 당일까지 계산하며, 5년 넘게 중단하면 다시 수련해야 함. 병역, 출산휴가 또는 법령에 따른 사유가 '
             '있으면 최대 4개월 앞당겨 응시할 수 있으나 자격증 발급 전까지 부족한 기간을 채워야 함. '
             f'자세한 내용은 {rules}(자격시험 규정, 2026년 10월 12일 개정) 참고.',
             '研修期間は口頭試験当日まで計算し、5年を超えて中断した場合は再研修が必要です。兵役、産前産後休暇'
             'または法令上の事由がある場合は、最大4か月前倒しで受験できますが、証書の発行までに不足期間を補う必要があります。'
             f'詳細は{rules}（専門医認定規程、2026年10月12日改正）を参照してください。')
        + '</p>'

        '<h2 class="ex-h2" id="format">' + TR("Exam format", "시험 형식", "試験形式") + '</h2>'
        '<ul class="ex-list"><li>'
        + TR('<strong>Written exam</strong>: multiple-choice questions plus a practical test (station rotation); '
             'questions are written in Chinese and technical terms may be in English.',
             '<strong>필기시험</strong>: 객관식 + 실물 시험(스테이션 순환). 문제는 중국어로 출제하며 전문 용어는 영어를 쓸 수 있음.',
             '<strong>筆記試験</strong>：多肢選択式問題と実物試験（ステーション巡回方式）。'
             '問題は中国語で出題され、専門用語は英語の場合があります。')
        + '</li><li>'
        + TR('<strong>Practical test</strong>: microscope slides are drawn from the 626 diseases listed by the association; '
             'fungus questions appear only in the practical test, as single-answer questions, drawn from the 40 strains of the '
             'core fungal teaching list for residents.',
             '<strong>실물 시험</strong>: 현미경 슬라이드는 학회가 공고한 626개 질환에서 출제함. 진균 문제는 실물 시험에만 '
             '단일 정답형으로 나오며, 범위는 전공의 수련 핵심 진균 교육 목록 40균주임.',
             '<strong>実物試験</strong>：顕微鏡スライドは、学会が公表した626疾患から出題されます。'
             '真菌の問題は実物試験にのみ単一解答形式で出題され、範囲は専攻医研修の中核真菌教育リスト40菌株です。')
        + '</li><li>'
        + TR('<strong>Oral exam</strong>: conducted by at least five examiners, covering the same scope as the written exam.',
             '<strong>구술시험</strong>: 구술 위원 5명 이상이 진행하며, 범위는 필기시험과 같음.',
             '<strong>口頭試験</strong>：試験委員5名以上で実施し、'
             '範囲は筆記試験と同じです。')
        + '</li></ul><p class="ex-meta">'
        + TR(f'Sources: {rules}, points 3 and 4 (written and oral exams); '
             f'{scope} (the 626 slide diseases and 40 core fungi).',
             f'출처: {rules} 제3, 4항(필기시험과 구술시험), {scope}(슬라이드 626개 질환과 핵심 진균 40균주).',
             f'出典：{rules} 第3、4項（筆記試験と口頭試験）、'
             f'{scope}（スライドの626疾患と中核真菌40株）。')
        + '</p>'

        '<h2 class="ex-h2" id="passing">' + TR("Pass marks", "합격 기준", "合格基準") + '</h2>'
        '<ul class="ex-list"><li>'
        + TR('Written exam: at least 60 in the multiple-choice part, and an average of at least 60 across the multiple-choice '
             'part and the practical test (out of 100).',
             '필기시험: 객관식 60점 이상, 그리고 객관식과 실물 시험의 평균 60점 이상 (100점 만점).',
             '筆記試験：多肢選択式部分が60点以上、かつ多肢選択式部分と実物試験の平均が60点以上'
             '（100点満点）。')
        + '</li><li>'
        + TR("Oral exam: the examiners' average score must be at least 60.", '구술시험: 구술 위원 평가 점수의 평균 60점 이상.', "口頭試験：試験委員の評価点の平均が60点以上。")
        + '</li><li>'
        + TR('Passing requires both the written and the oral exam. All candidates may sit the oral exam, but the oral score is '
             'not kept for those who fail the written exam; for those who fail the oral exam, a written pass is kept for two years.',
             '필기시험과 구술시험에 모두 통과해야 합격임. 모든 응시자가 구술시험을 볼 수 있으나, 필기시험 불합격자의 구술시험 '
             '성적은 유지되지 않음. 구술시험 불합격자의 필기시험 합격 성적은 2년간 유지됨.',
             '合格には筆記試験と口頭試験の両方に合格する必要があります。受験者は全員口頭試験を受けられますが、'
             '筆記試験に不合格の場合、口頭試験の成績は保持されません。口頭試験に不合格の場合、筆記試験の合格成績は2年間保持されます。')
        + '</li><li>'
        + TR('Publications add up to 10 points to the average of the multiple-choice part and the practical test: 1 point per '
             'first-author paper in an SCI/SCIE journal; in Dermatologica Sinica, 3 points for an original article, 2 for a review, '
             '1 for a short report or correspondence. Sole first authorship only; the acceptance date counts.',
             '논문 가산점은 최대 10점이며 객관식과 실물 시험의 평균 점수에 더함: SCI/SCIE 학술지 제1저자 논문 편당 1점, '
             'Dermatologica Sinica 원저 3점, 종설 2점, 단보 또는 서신 1점. 단독 제1저자만 인정하며 게재 승인일 기준.',
             '論文の加点は最大10点で、多肢選択式部分と実物試験の平均点に加算されます：SCI/SCIE 収載誌の筆頭著者論文は1編につき1点、'
             'Dermatologica Sinica では原著3点、総説2点、短報または書簡1点。'
             '筆頭著者単独の論文のみ対象で、採択日を基準とします。')
        + '</li></ul><p class="ex-meta">'
        + TR(f'Source: {rules}, points 3 and 5.', f'출처: {rules} 제3, 5항.', f'出典：{rules} 第3、5項。')
        + '</p>'

        '<h2 class="ex-h2" id="past">' + TR("Past exam papers", "역대 기출문제", "過去問") + '</h2>'
        '<p class="ex-meta">'
        + TR('The association publishes past multiple-choice questions, practical tests and answer keys in its '
             f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "past exam announcements")}. '
             'This site turns the ROC year 101–115 multiple-choice questions into answerable past papers, each question with an '
             f'explanation: years {years}; or <a href="{ep("/exam/practice")}">choose years or random questions</a>.',
             '학회는 '
             f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "역대 기출문제 공고")}에서 '
             '역대 객관식, 실물 시험과 공식 정답을 공개함. 이 사이트는 민국 101–115년 객관식을 풀 수 있는 기출문제로 정리하고 '
             f'문항마다 해설을 붙임: {years}년. <a href="{ep("/exam/practice")}">연도를 골라 풀거나 무작위로 출제</a>할 수도 있음.',
             '学会は'
             f'{_ext("https://www.derma.org.tw/specialist/download.php?id=9", "過去問の公告")}で、'
             '過去の多肢選択式問題、実物試験および公式解答を公開しています。当サイトは民国101–115年（2012–2026年）の多肢選択式問題を、'
             f'解答できる過去問として整理し、各問に解説を付けています（対象：{years}年）。'
             f'<a href="{ep("/exam/practice")}">年度を選んで解く、またはランダムに出題</a>することもできます。')
        + '</p>'
    )
    title = TR("Taiwan Dermatology Board Exam Information: 2027 Dates, Eligibility and Pass Marks",
               "대만 피부과 전문의 시험 정보: 2027년 일정, 응시 자격과 합격 기준",
               "皮膚科専門医試験（台湾）の情報：2027年の日程・受験資格・合格基準")
    desc = TR("Taiwan dermatology board certification exam for ROC year 116 (2027): written and oral exam dates, eligibility, "
              "format (multiple choice, practical test, oral exam), pass marks and publication points, summarised from the "
              "Taiwanese Dermatological Association announcements.",
              "대만 피부과 전문의 자격시험 민국 116년(2027년) 필기시험과 구술시험 일정, 응시 자격, 시험 형식(객관식, 실물 시험, "
              "구술시험), 합격 기준과 논문 가산점을 대만피부과학회 공고에서 정리함.",
              "台湾の皮膚科専門医認定試験（民国116年、2027年）の筆記試験・口頭試験の日程、受験資格、"
              "試験形式（多肢選択式、実物試験、口頭試験）、合格基準、論文加点を、台湾皮膚科医学会の公告からまとめています。")
    return page(shell, path="/exam/info", title=suffixed(title),
                description=desc, og_title=TR("Taiwan Dermatology Board Exam Information", "대만 피부과 전문의 시험 정보", "皮膚科専門医試験（台湾）の情報"),
                crumbs=[(TR("Exam information", "시험 정보", "試験情報"), "/exam/info")],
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
CARD_FIELDS_KO = {"low": "저배율", "high": "고배율", "stains": "특수 염색 / IHC",
                  "ddx": "비슷한 질환과 감별법", "assoc": "교재 관련 사항", "forms": "출제된 형태"}
# The Korean overlay writes a field McKee does not cover as exactly this text.
CARD_NONE_KO = "교과서에 언급 없음"
CARD_FIELDS_JA = {"low": "弱拡大", "high": "強拡大", "stains": "特殊染色／IHC",
                  "ddx": "似ている疾患と見分け方", "assoc": "教科書の関連事項", "forms": "出題された形式"}
# The Japanese overlay's text for the same field.
CARD_NONE_JA = "教科書に記載なし"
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
SLIDE_NOTE_KO = {
    "anti-TNF 治療後": "anti-TNF 치료 후",
    "tumor stage 或 large cell transformation": "tumor stage 또는 large cell transformation",
    "皮膚病灶為 pilar leiomyoma；第二小題：renal cell carcinoma":
        "피부 병변은 pilar leiomyoma; 둘째 소문항: renal cell carcinoma",
    "皮膚鏡": "피부확대경",
    "皮膚鏡配對題": "피부확대경 짝짓기 문제",
    "皮膚鏡（starburst pattern）": "피부확대경 (starburst pattern)",
    "第二小題：CD8+": "둘째 소문항: CD8+",
    "第二小題：Melkersson-Rosenthal syndrome": "둘째 소문항: Melkersson-Rosenthal syndrome",
    "第二小題：Mycobacterium marinum": "둘째 소문항: Mycobacterium marinum",
    "第二小題：plasmacytosis": "둘째 소문항: plasmacytosis",
    "考 Hurley 分期（stage 3）": "Hurley 병기를 물음 (stage 3)",
    "考分期（stage IIB）": "병기를 물음 (stage IIB)",
}
SLIDE_NOTE_JA = {
    "anti-TNF 治療後": "anti-TNF 治療後",
    "tumor stage 或 large cell transformation": "tumor stage または large cell transformation",
    "皮膚病灶為 pilar leiomyoma；第二小題：renal cell carcinoma":
        "皮膚病変は pilar leiomyoma、小問 2：renal cell carcinoma",
    "皮膚鏡": "ダーモスコピー",
    "皮膚鏡配對題": "ダーモスコピーの組み合わせ問題",
    "皮膚鏡（starburst pattern）": "ダーモスコピー（starburst pattern）",
    "第二小題：CD8+": "小問 2：CD8+",
    "第二小題：Melkersson-Rosenthal syndrome": "小問 2：Melkersson-Rosenthal syndrome",
    "第二小題：Mycobacterium marinum": "小問 2：Mycobacterium marinum",
    "第二小題：plasmacytosis": "小問 2：plasmacytosis",
    "考 Hurley 分期（stage 3）": "Hurley 病期を問う（stage 3）",
    "考分期（stage IIB）": "病期を問う（stage IIB）",
}


def is_card_none(text: str) -> bool:
    return text in (CARD_NONE, CARD_NONE_EN, CARD_NONE_KO, CARD_NONE_JA)


def slide_note(text: str) -> str:
    return by_lang(SLIDE_NOTE_EN, SLIDE_NOTE_KO, SLIDE_NOTE_JA).get(text, text) if is_tr() else text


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
    # Translated page, card translation pending: its Chinese bullets, marked.
    pending = is_tr() and c["name"] in EN_PENDING["slide_cards"]
    zh_text = zh_if(pending)
    if pending:
        rows.append(pending_note())
    for field, label in CARD_FIELDS:
        if c.get(field):
            lis = "".join(f"<li>{zh_text(link_ddx(card_text(b['t'])) if field == 'ddx' else card_text(b['t']))}"
                          f"{refs(b['refs'])}</li>" for b in c[field])
            extra = ""
            if field == "ddx" and (backrefs or {}).get(c["name"]):
                extra = ('<p class="sl-backref">' + T("也把本病列為鑑別的重點卡：", "Cards that list this as a look-alike: ",
                                                      "이 질환을 감별 대상으로 든 요점 카드: ",
                                                      "この疾患を鑑別対象として挙げている要点カード：")
                         + T("、", ", ", ", ", "、").join(card_link(n, esc(n)) for n in backrefs[c["name"]]) + "</p>")
            rows.append(f'<div class="sl-card-f"><h4>{T(label, CARD_FIELDS_EN[field], CARD_FIELDS_KO[field], CARD_FIELDS_JA[field])}</h4>'
                        f'<ul>{lis}</ul>{extra}</div>')
    if c.get("mcq"):
        lis = "".join(f'<li><a href="{ep("/exam/year-" + m["id"].split("-")[0])}#q-{m["id"]}">{m["id"]}</a> '
                      f'{zh_text(esc(m["topic"]))}</li>' for m in sorted(c["mcq"], key=lambda m: m["id"]))
        rows.append(f'<div class="sl-card-f"><h4>{T("選擇題也考過", "Also asked in multiple-choice questions", "객관식에서도 출제됨", "選択式問題でも出題")}</h4>'
                    f'<ul>{lis}</ul></div>')
    pages = sorted({int(p) for field, _ in CARD_FIELDS for b in c.get(field, []) for _, p in b["refs"]})
    links = " · ".join(_ext(esc(link["url"]), esc(link["site"]))
                       + (CARD_LINK_NOTE.get(link["site"], "") if not is_tr()
                          else TR(" (sign-in required)", " (로그인 필요)", "（ログインが必要）") if link["site"] in CARD_LINK_NOTE else "")
                       for link in c.get("links", []))
    zh = "" if is_tr() else f' <span>{esc(c["zh"])}</span>'
    return (f'<div class="sl-card"><p class="sl-card-h">{esc(c["name"])}{zh}</p>'
            f'{"".join(rows)}<p class="sl-card-foot">'
            + (f'<span>{T("看圖：", "Images: ", "사진 보기: ", "画像を見る：")}{links}</span>' if links else "")
            + f'<span class="sl-card-src">{T("依 McKee 5e 整理：p.", "From McKee 5e: p.", "McKee 5e 기준 정리: p.", "McKee 5e に基づく整理：p.")}'
            f'{", ".join(map(str, pages))}</span></p></div>')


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
        entry = {"s": card_slug(name), "name": name, "zh": T(c["zh"], "", "", ""), "g": g, "n": years,
                 "mcq": sorted(m["id"] for m in c.get("mcq", []))}
        if is_tr() and name in EN_PENDING["slide_cards"]:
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
        parts.append(T("答案寫法：", "Answer written as: ", "답안 표기: ", "解答の表記：") + dx["variant"])
    if dx.get("also"):
        parts.append(T("也給滿分：", "Also full credit: ", "만점 인정: ", "満点となる別解：") + dx["also"])
    if dx.get("note"):
        parts.append(T("附註：", "Note: ", "참고: ", "注記：") + slide_note(dx["note"]))
    return T("；", "; ", "; ", "、").join(parts)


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
                     else T("清單外（626 項清單沒有對應項目）", "Off-list (no matching item on the 626 list)",
                            "목록 외 (626항목 목록에 해당 항목 없음)",
                            "リスト外（626項目リストに該当項目なし）"))
            rows.append(f'<tr class="sl-grp" data-g="{g}"><th scope="colgroup" colspan="2">'
                        f'<span class="sl-grp-t">{label}</span>'
                        f'<span class="ex-count">{T(f"{sizes[g]} 個", str(sizes[g]), f"{sizes[g]}개", f"{sizes[g]}件")}</span></th></tr>')
        listed = "".join(f'<span class="sl-item">Ch.{items[i]["ch"]} {esc(items[i]["name"])}</span>'
                         for i in ids) or f'<span class="sl-off">{T("清單外", "Off-list", "목록 외", "リスト外")}</span>'
        more = (f'<span class="sl-more"><span class="sl-k">{T("考過", "Tested", "출제", "出題")}</span>{slide_hits_html(hits)}'
                f'<span class="sl-k">{T("626 項", "626 list", "626항목", "626項目")}</span>{listed}')
        texts = []
        for field, label in (("variant", T("答案寫法", "Answer written as", "답안 표기", "解答の表記")),
                             ("also", T("也給滿分", "Also full credit", "만점 인정", "満点となる別解")),
                             ("note", T("附註", "Note", "참고", "注記"))):
            values = per_hit(hits, field)
            if values:
                if is_tr():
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
        zh_name = "" if is_tr() else (zh_names or {}).get(name, "")
        zh = f'<span class="sl-zh">{esc(zh_name)}</span>' if zh_name else ""
        search = " ".join([name, *([zh_name] if zh_name else []), *texts, *(items[i]["name"] for i in ids)]).lower()
        # Buttons stay hidden until exam.js runs; without it the record shows in full.
        if card:
            # The card text sits in slide-cards.json and is fetched on the first click.
            btn = (f'<button type="button" class="sl-card-btn" data-card="{card_slug(name)}" '
                   f'aria-expanded="false" hidden>{T("重點卡", "Study card", "요점 카드", "要点カード")}</button>')
        else:
            btn = (f'<button type="button" class="sl-rec-btn" aria-expanded="false" hidden>'
                   f'{T("考試紀錄", "Exam record", "출제 기록", "出題記録")}</button>')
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
    if is_tr():
        return (
            f'<label class="ex-check sl-sort" hidden>{TR("Sort", "정렬", "並べ替え")} <select class="ex-select" data-sl-sort="{caption_id}" '
            f'aria-label="{TR("Diagnosis table order", "진단 표 정렬 방식", "診断表の並び順")}"><option value="list">'
            f'{TR("By 626-list chapter", "626항목 목록 챕터 순", "626項目リストの章順")}</option>'
            f'<option value="years">{TR("By number of years tested", "출제 연도 수 순", "出題年数順")}</option></select></label>'
            f'<div class="ex-table-wrap"><table class="ex-table sl-table sl-dx" id="{caption_id}-t" data-sort="list" aria-labelledby="{caption_id}"{attr}>'
            '<thead><tr><th scope="col">'
            + TR('Diagnosis (open "Study card" or "Exam record" for the year–question numbers and the 626 list)',
                 '진단 ("요점 카드" 또는 "출제 기록"을 누르면 출제 연도–문항과 626항목 목록이 보임)',
                 '診断（「要点カード」または「出題記録」を開くと、出題年度–問題番号と626項目リストが表示されます）')
            + f'</th><th scope="col">{TR("Years tested", "출제 연도 수", "出題年数")}</th></tr></thead>'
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
        + (f"Ch.{g} {esc(labels[g])}" if g != "off" else T("清單外", "Off-list", "목록 외", "リスト外"))
        + T(f"（{per_group[g]} 張）", f" ({per_group[g]} cards)", f" ({per_group[g]}장)", f"（{per_group[g]}枚）") + "</option>"
        for g in order)
    n_hy = sum(1 for n in cards if meta[n][1] >= 3)
    if is_tr():
        hy = TR("Only diagnoses tested in 3 or more years", "3개 연도 이상 출제된 진단만", "3年以上で出題された診断のみ")
        return (
            f'<section aria-labelledby="sl-quiz-h" class="sl-quiz" data-sl-quiz="{esc(quiz_url)}" hidden>'
            '<h2 class="ex-h2" id="sl-quiz-h">'
            + TR("Self-test: guess the diagnosis from the features", "자가 테스트: 소견을 보고 진단 맞히기", "セルフテスト：所見から診断を当てる") + '</h2>'
            '<p class="ex-meta">'
            + TR(f'Random questions from {len(cards)} study cards: first read the low- and high-power features '
                 f'(the diagnosis, other names, abbreviations and the Chinese name are masked as "{QUIZ_MASK}"), '
                 'decide on a diagnosis, then press "Reveal answer"; if stuck, look at the special stain / IHC hint first. '
                 'Answers are not recorded. The features come from the study cards, summarised from McKee 5e; page numbers are on the full card.',
                 f'요점 카드 {len(cards)}장에서 무작위로 출제: 먼저 저배율과 고배율 소견을 읽고 '
                 f'(진단명, 다른 이름, 약어와 중국어 이름은 "{QUIZ_MASK}"로 가림), 진단을 정한 뒤 "정답 보기"를 누를 것. '
                 '떠오르지 않으면 특수 염색 / IHC 힌트를 먼저 볼 것. 풀이는 기록되지 않음. '
                 '소견은 McKee 5e를 바탕으로 정리한 요점 카드에서 가져왔으며, 쪽수는 전체 요점 카드에 있음.',
                 f'要点カード{len(cards)}枚からランダムに出題します。まず弱拡大と強拡大の所見を読み'
                 f'（診断名、別名、略語、中国語名は「{QUIZ_MASK}」で伏せてあります）、診断を決めてから「解答を表示」を押してください。'
                 '思い浮かばないときは、先に特殊染色 / IHC のヒントを見てください。解答は記録されません。'
                 '所見は McKee 5e をもとに整理した要点カードのもので、ページ番号は要点カード全体に記載しています。')
            + '</p><div class="sl-quiz-opts">'
            f'<label class="ex-check">{TR("Range", "범위", "範囲")} <select class="ex-select" id="sl-quiz-g" '
            f'aria-label="{TR("Self-test range", "자가 테스트 출제 범위", "セルフテストの出題範囲")}">'
            f'<option value="">{TR(f"All ({len(cards)} cards)", f"전체 ({len(cards)}장)", f"すべて（{len(cards)}枚）")}</option>{options}</select></label>'
            f'<label class="ex-check"><input type="checkbox" id="sl-quiz-hy" aria-label="{hy}"> '
            f'{hy} ({TR(f"{n_hy} cards", f"{n_hy}장", f"{n_hy}枚")})</label>'
            f'<button type="button" class="sl-quiz-start">{TR("Start", "시작", "開始")}</button></div>'
            '<p class="sl-quiz-status" role="status" aria-live="polite"></p>'
            '<div class="sl-quiz-q" hidden>'
            f'{pending_note().replace("<p ", "<p hidden ", 1)}'
            f'<div class="sl-card-f"><h3>{TR("Low power", "저배율", "弱拡大")}</h3><ul data-f="low"></ul></div>'
            f'<div class="sl-card-f"><h3>{TR("High power", "고배율", "強拡大")}</h3><ul data-f="high"></ul></div>'
            f'<div class="sl-card-f sl-quiz-hint" hidden><h3>{TR("Special stains / IHC", "특수 염색 / IHC", "特殊染色 / IHC")}</h3>'
            '<ul data-f="stains"></ul></div>'
            '<div class="sl-quiz-ans" tabindex="-1" hidden><p class="sl-card-h"><span class="sl-quiz-name"></span> '
            '<span class="sl-quiz-zh"></span></p><p class="sl-quiz-meta"></p></div>'
            '<div class="ex-toolbar sl-quiz-bar">'
            f'<button type="button" class="sl-quiz-hintbtn">{TR("Show stain hint", "염색 힌트 보기", "染色のヒントを表示")}</button>'
            f'<button type="button" class="sl-quiz-reveal">{TR("Reveal answer", "정답 보기", "解答を表示")}</button>'
            f'<button type="button" class="sl-quiz-next">{TR("Next", "다음 문제", "次の問題")}</button></div></div></section>')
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
CMP_ROWS_KO = dict(zip(CMP_ROWS, ("저배율 분포 / 위치", "표피", "침윤 세포 / 특징적 세포", "특징적 물질 또는 구조",
                                  "특수 염색 / IHC / DIF", "가장 유용한 감별점")))
CMP_ROWS_JA = dict(zip(CMP_ROWS, ("弱拡大での分布／部位", "表皮", "浸潤細胞／特徴的な細胞", "特徴的な物質または構造",
                                  "特殊染色／IHC／DIF", "最も役立つ鑑別点")))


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


def stmt_html(s: dict, *, pending: bool = False) -> str:
    if is_card_none(s["t"]):
        return f'<span class="sl-none">{T(CARD_NONE, CARD_NONE_EN, CARD_NONE_KO, CARD_NONE_JA)}</span>'
    pages = ", ".join(dict.fromkeys(p for _, p in s["refs"]))
    return f'{zh_if(pending)(card_text(s["t"]))} <span class="sl-ref">McKee 5e p.{pages}</span>'


def slide_patterns_section(patterns: list[dict], cards: dict[str, dict]) -> str:
    """型態索引 tab: static, so it also reads without JS."""
    def pend(key: str, html: str) -> str:
        return zh_spans(html) if is_tr() and key in EN_PENDING["slide_patterns"] else html
    nav = "".join(pend("pattern:" + p["id"], f'<li><a href="#pat-{p["id"]}">{esc(p["name"])}</a>')
                  + f' <span class="ex-count">{len(p["members"])}</span></li>' for p in patterns)
    blocks = []
    for p in patterns:
        # English page, pattern translation pending: its Chinese text, marked; the
        # English headers and diagnosis names keep the page language.
        pending = is_tr() and "pattern:" + p["id"] in EN_PENDING["slide_patterns"]
        rows = "".join(
            f'<tr><th scope="row">{card_link(m["name"], esc(m["name"]), "dx")}'
            + ("" if is_tr() else f'<span class="sl-zh">{esc(cards[m["name"]]["zh"])}</span>')
            + f'</th><td>{stmt_html(m["why"], pending=pending)}</td><td>{stmt_html(m["tell"], pending=pending)}</td></tr>'
            for m in p["members"])
        head = (f'<h3 class="sl-pat-h3" id="pat-{p["id"]}">{zh_if(pending)(esc(p["name"]))}'
                f'<span class="ex-count">{T(str(len(p["members"])) + " 個", str(len(p["members"])), str(len(p["members"])) + "개", str(len(p["members"])) + "件")}</span></h3>')
        def_html = f'<p class="sl-pat-def">{stmt_html(p["def"], pending=pending)}</p>'
        if pending:
            head += pending_note()
        blocks.append(
            head + def_html +
            '<div class="ex-table-wrap"><table class="ex-table sl-pat">'
            f'<thead><tr><th scope="col">{T("診斷", "Diagnosis", "진단", "診断")}</th>'
            f'<th scope="col">{T("為什麼算這個型態", "Why it fits this pattern", "이 패턴에 해당하는 이유", "このパターンに当てはまる理由")}</th>'
            f'<th scope="col">{T("和同型態其他病怎麼分", "How to tell it from the others in this pattern", "같은 패턴의 다른 질환과 감별법", "同じパターンの他の疾患との見分け方")}</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')
    n = len({m["name"] for p in patterns for m in p["members"]})
    if is_tr():
        return (
            '<section aria-labelledby="sl-pat-h" class="sl-pat-sec">'
            '<h2 class="ex-h2" id="sl-pat-h">'
            + TR("Pattern index: what you see first at low power", "패턴 색인: 저배율에서 먼저 보이는 것", "パターン索引：弱拡大でまず目に入るもの") + '</h2>'
            '<p class="ex-meta">'
            + TR(f'{len(patterns)} low-power patterns and {n} diagnoses with study cards. A pattern lists only '
                 'the diagnoses whose McKee section describes it as common or typical; those that show it only in a few cases, '
                 'in particular subtypes or "sometimes" are left out. Click a diagnosis to open its study card. '
                 'Summarised from McKee 5e, with a page number on every statement.',
                 f'저배율 패턴 {len(patterns)}개, 요점 카드가 있는 진단 {n}개. 각 패턴에는 McKee의 해당 질환 항목에서 '
                 '흔하거나 전형적인 소견으로 기술한 진단만 실었고, 일부 증례나 특정 아형에서만 또는 "때때로" 보이는 경우는 '
                 '제외함. 진단명을 누르면 요점 카드가 열림. McKee 5e를 바탕으로 정리했으며 문장마다 쪽수를 표시함.',
                 f'弱拡大パターン{len(patterns)}件、要点カードのある診断{n}件。各パターンには、McKee の該当項目で'
                 '一般的または典型的な所見として記載されている診断のみを載せ、一部の症例や特定の亜型、「時に」しか'
                 '見られないものは除いています。診断名を押すと要点カードが開きます。'
                 'McKee 5e をもとに整理し、各文にページ番号を付けています。')
            + f'</p><ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')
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
        return is_tr() and "table:" + t["id"] in EN_PENDING["slide_patterns"]
    nav = "".join((zh_spans if pending(t) else str)(f'<li><a href="#cmp-{t["id"]}">{esc(t["title"])}</a></li>')
                  for t in tables)
    blocks = []
    for t in tables:
        head = "".join(f'<th scope="col">{card_link(c, esc(c), "dx")}</th>' for c in t["cols"])
        rows = "".join(f'<tr><th scope="row">{esc(T(r["label"], CMP_ROWS_EN.get(r["label"], r["label"]), CMP_ROWS_KO.get(r["label"], r["label"]),
                                                              CMP_ROWS_JA.get(r["label"], r["label"])))}</th>'
                       + "".join(f"<td>{stmt_html(cell, pending=pending(t))}</td>" for cell in r["cells"]) + "</tr>"
                       for r in t["rows"])
        title = f'<h3 class="sl-pat-h3" id="cmp-{t["id"]}">{zh_if(pending(t))(esc(t["title"]))}</h3>'
        if pending(t):
            title += pending_note()
        blocks.append(
            title
            + f'<div class="ex-table-wrap sl-cmp-wrap"><table class="ex-table sl-cmp" data-cols="{len(t["cols"])}">'
            f'<thead><tr><th scope="col"><span class="ex-sr">{T("比較項目", "Feature", "비교 항목", "比較項目")}</span></th>{head}</tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')
    if is_tr():
        return (
            '<section aria-labelledby="sl-cmp-h" class="sl-pat-sec">'
            '<h2 class="ex-h2" id="sl-cmp-h">'
            + TR("Comparison tables: look-alikes side by side", "비교표: 비슷한 질환 나란히 보기", "比較表：似た疾患を並べて見る") + '</h2>'
            '<p class="ex-meta">'
            + TR(f'{len(tables)} groups of diagnoses often confused with each other, compared on the same '
                 f'features; cells McKee does not cover say "{CARD_NONE_EN}". Click a diagnosis at the top of a column to open its '
                 'study card. On phones the tables scroll sideways. Summarised from McKee 5e, with a page number in every cell.',
                 f'자주 감별 대상이 되는 진단 {len(tables)}개 묶음을 같은 항목으로 나란히 비교함. McKee에 없는 칸은 '
                 f'"{CARD_NONE_KO}"으로 표시함. 열 위쪽의 진단명을 누르면 요점 카드가 열림. 휴대폰에서는 표를 좌우로 밀어 볼 수 있음. '
                 'McKee 5e를 바탕으로 정리했으며 칸마다 쪽수를 표시함.',
                 f'互いに鑑別対象になりやすい診断の組を{len(tables)}組、同じ項目で並べて比較しています。McKee に記載のないセルは'
                 f'「{CARD_NONE_JA}」と表示します。列の上部の診断名を押すと要点カードが開きます。スマートフォンでは表を横にスクロールできます。'
                 'McKee 5e をもとに整理し、各セルにページ番号を付けています。')
            + f'</p><ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')
    return (
        '<section aria-labelledby="sl-cmp-h" class="sl-pat-sec">'
        '<h2 class="ex-h2" id="sl-cmp-h">比較表：長得像的病並排看</h2>'
        f'<p class="ex-meta">{len(tables)} 組常被拿來鑑別的診斷，依同一組項目並排比較；McKee 沒寫的格子標「{CARD_NONE}」。'
        '點欄位上的診斷名稱會打開它的重點卡。手機上表格可左右滑動。內容依 McKee 5e 整理，每格標頁碼。</p>'
        f'<ul class="sl-pat-nav">{nav}</ul>{"".join(blocks)}</section>')


def slides_page(shell, slides: dict, card, cards: dict[str, dict] | None = None, cards_url: str = "",
                quiz_url: str = "", patterns: dict | None = None) -> str:
    if is_tr():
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
            f'<span class="ex-count">{TR(f"{len(its)} items · {done} tested as slides", f"{len(its)}항목 · 슬라이드 출제 {done}항목", f"{len(its)}項目・うちスライド問題で出題{done}項目")}</span></summary>'
            '<div class="ex-table-wrap"><table class="ex-table sl-table sl-list">'
            f'<thead><tr><th scope="col">{TR("List item", "목록 항목", "リスト項目")}</th><th scope="col">{TR("Slide questions", "슬라이드 문제", "スライド問題")}</th>'
            f'<th scope="col">{TR("Photo questions", "사진 문제", "写真問題")}</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')

    def culture_cell(q: dict) -> str:
        if not q["dx"]:
            return TR("(answer is an option letter)", "(정답이 선택지 기호임)", "（解答は選択肢の記号）")
        return "; ".join(esc(dx["name"]) + (f'<span class="sl-sub">{TR("Also full credit", "만점 인정", "満点となる別解")}: {esc(dx["also"])}</span>'
                                             if dx["also"] else "") for dx in q["dx"])
    culture_rows = "".join(
        f'<tr data-s="{esc(" ".join(dx["name"] + " " + dx["also"] for dx in q["dx"]).lower())}">'
        f'<td>{hit_label(q)}</td><td>{culture_cell(q)}</td></tr>'
        for q in qs if q["type"] == "culture")
    block_text = ", ".join(TR(f"year {y}: first {n}", f"{y}년: 앞 {n}문항", f"{y}年：先頭{n}問") for y, n in sorted(blocks.items()))
    hy = TR("Only diagnoses tested in 3 or more years", "3개 연도 이상 출제된 진단만", "3年以上で出題された診断のみ")
    body = (
        f'<p class="ex-kicker">{TR("Practical exam", "실물 시험", "実物試験")}</p>'
        f'<h1 class="ex-h1">{TR("Practical exam: what has been tested", "실물 시험: 역대 출제 내용", "実物試験：これまでの出題内容")}</h1>'
        '<p class="ex-lead">'
        + TR(f'The answer keys of all {len(qs)} practical-exam questions from ROC years 101–115 (2012–2026), '
             'organised as "diagnosis × year" and matched to the 626-item practical exam (microscope slide) reference list '
             f'published by the association: {n_slide} microscope slide questions, {n_culture} fungal culture slides and '
             f'{n_photo} clinical photo questions.',
             f'민국 101–115년(2012–2026년) 실물 시험 {len(qs)}문항의 공식 정답을 "진단 × 연도"로 정리하고, '
             '학회가 공고한 626항목 "실물 시험(현미경 슬라이드) 출제 참고 범위"와 대조함. 그중 현미경 슬라이드 문제 '
             f'{n_slide}문항, 진균 배양 슬라이드 {n_culture}문항, 임상 사진 문제 {n_photo}문항.',
             f'民国101–115年（2012–2026年）の実物試験{len(qs)}問の公式解答を「診断 × 年度」で整理し、'
             '学会が公表している626項目の「実物試験（顕微鏡スライド）出題参考範囲」と照合しています。内訳は顕微鏡スライド問題'
             f'{n_slide}問、真菌培養スライド{n_culture}問、臨床写真問題{n_photo}問です。')
        + '</p><div class="sl-summary">'
        f'<p><b>{len(by_type["slide"])}</b><span>{TR("diagnoses tested as slides", "슬라이드 문제로 출제된 진단", "スライド問題で出題された診断")}</span></p>'
        f'<p><b>{tested_items}</b><span>{TR("of the 626 items tested as slides", "626항목 중 슬라이드 문제로 출제된 항목", "626項目のうちスライド問題で出題された項目")}</span></p>'
        f'<p><b>{626 - tested_items}</b><span>{TR("items never tested as slides", "슬라이드 문제로 출제된 적 없는 항목", "スライド問題で出題されたことのない項目")}</span></p></div>'
        f'<details class="sl-about"><summary>{TR("How this was compiled (sources and counting)", "정리 방법 (자료 출처와 집계 방식)", "集計方法（資料の出典と数え方）")}</summary>'
        '<ul class="ex-list sl-notes"><li>'
        + TR('Only diagnoses given full credit in the answer key count. Differential-diagnosis lists, partial-credit answers '
             'and related diseases or tests asked in a second sub-question do not. When the key also accepts another name, it is '
             'listed under "Also full credit".',
             '공식 정답에서 만점을 준 진단만 집계함. 감별 진단 목록, 부분 점수 답안, 둘째 소문항에서 묻는 관련 질환이나 검사는 '
             '포함하지 않음. 공식 정답이 다른 이름도 함께 인정하면 "만점 인정"에 표시함.',
             '公式解答で満点とされた診断のみを集計しています。鑑別診断のリスト、部分点の解答、第2小問で問われる関連疾患や検査は'
             '含みません。公式解答が別の名称も認めている場合は、「満点となる別解」に記載しています。')
        + '</li><li>'
        + TR('Question types follow the wording of each year\'s question booklet: each year opens with microscope slide '
             f'questions ({block_text}), followed by clinical photo questions (some with pathology photos printed in the booklet). '
             'Fungal culture slides are listed separately and not matched to the 626 list.',
             f'문제 유형은 해마다 시험지의 문제 문구로 판단함: 매년 앞부분은 현미경 슬라이드 문제({block_text})이고, '
             '그 뒤는 임상 사진 문제(일부는 시험지에 인쇄된 병리 사진 포함)임. 진균 배양 슬라이드는 따로 정리했으며 '
             '626항목 목록과 대조하지 않음.',
             f'問題の種類は、各年度の問題冊子の設問文に従って判断しています。毎年、冒頭は顕微鏡スライド問題（{block_text}）で、'
             'その後に臨床写真問題（冊子に印刷された病理写真を伴うものもあります）が続きます。'
             '真菌培養スライドは別に整理しており、626項目リストとは照合していません。')
        + '</li><li>'
        + TR('A year–question label such as <span class="sl-hit">109-3</span> means year 109, question 3; hover over it to '
             'see how that year\'s key wrote the answer. The brackets after "Answer written as", "Also full credit" and "Note" '
             'give the year–question numbers where that wording appears.',
             '"연도–문항"은 예를 들어 <span class="sl-hit">109-3</span>이면 109년 3번 문항임. 마우스를 올리면 그해 정답의 '
             '표기가 보임. "답안 표기", "만점 인정", "참고" 뒤 괄호는 그 표기가 나온 연도–문항임.',
             '「年度–問題番号」は、たとえば <span class="sl-hit">109-3</span> なら109年の3問目を指します。'
             'マウスを重ねると、その年の公式解答での表記が表示されます。「解答の表記」「満点となる別解」「注記」の後ろの'
             'かっこは、その表記が現れた年度–問題番号です。')
        + '</li><li>'
        + TR('When the same disease appears in several chapters of the 626 list (for example verruciform xanthoma), every '
             'chapter is marked.',
             '626항목 목록에서 같은 질환이 여러 챕터에 나오면(예: verruciform xanthoma) 모든 챕터에 표시함.',
             '626項目リストで同じ疾患が複数の章に出てくる場合（例：verruciform xanthoma）は、'
             'すべての章に印を付けています。')
        + '</li><li>'
        + TR('The year 113 practical-exam booklet file is identical to year 114\'s, so year 113 question types are inferred '
             f'from the answers. Another {no_dx} questions whose full-credit answer is not a diagnosis of the lesion (for example '
             'a differential list, a cause or organism, or a ranking of topical steroid potency), or only an option letter, are '
             'left out and count toward no list item.',
             '113년 실물 시험 시험지 파일은 114년과 같아서 113년 문제 유형은 정답 내용으로 추정함. '
             f'이 밖에 만점 답안이 병변의 진단이 아닌 {no_dx}문항(예: 감별 진단 목록, 원인이나 원인균, 국소 스테로이드 '
             '강도 순서)이나 선택지 기호만 있는 문항은 넣지 않았으며, 어떤 목록 항목에도 집계하지 않음.',
             '113年の実物試験の問題冊子ファイルは114年のものと同一のため、113年の問題の種類は解答内容から推定しています。'
             f'このほか、満点の解答が病変の診断ではない{no_dx}問（例：鑑別診断のリスト、原因や原因菌、外用ステロイドの'
             '強さの順位付け）や、選択肢の記号のみの問題は掲載しておらず、どのリスト項目にも集計していません。')
        + '</li><li>'
        + TR('Only diagnosis names and years are listed; question text and scoring rubrics are not published.',
             '진단명과 연도만 실었으며, 문제 원문과 채점 기준은 싣지 않음.',
             '診断名と年度のみを掲載しており、問題の原文や採点基準は掲載していません。')
        + '</li>'
        + ('<li>' + TR(f'In the slide diagnosis table, "Study card" under a diagnosis opens its low power, high power, special stains / '
                       f"IHC, look-alikes and how to tell them apart, summarised from McKee's Pathology of the Skin 5th Edition with a "
                       f'page number on every point; fields the textbook does not cover say "{CARD_NONE_EN}". {len(cards)} cards so far'
                       + (f'; the {no_card} diagnoses without their own McKee section have no card' if no_card else '')
                       + '. For images, follow the PathologyOutlines, DermNet or PathPresenter (Dermatopathology for Residents, free '
                       'account required) links at the foot of each card.',
                       '슬라이드 문제 진단 표에서 진단 아래의 "요점 카드"를 누르면 저배율, 고배율, 특수 염색 / IHC, '
                       "비슷한 질환과 감별법이 펼쳐짐. 내용은 McKee's Pathology of the Skin 5th Edition을 바탕으로 정리했으며 "
                       f'항목마다 쪽수를 표시하고, 교재에 없는 칸은 "{CARD_NONE_KO}"으로 표시함. 현재 {len(cards)}장'
                       + (f'이며, McKee에 독립 항목이 없는 진단 {no_card}개는 요점 카드가 없음' if no_card else '임')
                       + '. 사진은 카드 아래의 PathologyOutlines, DermNet 또는 PathPresenter(Dermatopathology for Residents, '
                       '무료 가입 후 로그인 필요) 링크에서 볼 것.',
                       'スライド問題の診断表で、診断の下の「要点カード」を押すと、弱拡大、強拡大、特殊染色 / IHC、'
                       "似た疾患とその見分け方が展開されます。内容は McKee's Pathology of the Skin 5th Edition をもとに整理し、"
                       '各項目にページ番号を付けています。'
                       f'教科書に記載のない欄は「{CARD_NONE_JA}」と表示します。現在{len(cards)}枚'
                       + (f'で、McKee に独立した項目のない診断{no_card}件は要点カードがありません' if no_card else 'です')
                       + '。画像は、各カード下部の PathologyOutlines、DermNet、PathPresenter（Dermatopathology for Residents、'
                       '無料登録とログインが必要）のリンクから確認してください。') + '</li>' if cards else '')
        + '</ul></details>'
        '<p class="ex-meta">'
        + TR('Sources: practical-exam questions and answer keys of the Taiwanese Dermatological Association '
             'board certification exams, ROC years 101–115; the '
             f'{_ext("https://www.derma.org.tw/specialist/index.php?id=8", "written exam reference scope")} (in Chinese). '
             'From year 116 the reference book is McKee 6th edition; list chapters follow the list published by the association.',
             '출처: 대만피부과학회 민국 101–115년 전문의 필기시험 실물 시험 문제와 공식 정답, '
             f'{_ext("https://www.derma.org.tw/specialist/index.php?id=8", "필기시험 출제 참고 범위")} (중국어). '
             '116년부터 참고서는 McKee 6판으로 바뀌며, 목록의 챕터는 학회가 공고한 목록을 기준으로 함.',
             '出典：台湾皮膚科医学会の専門医試験（民国101–115年、2012–2026年）の実物試験問題と公式解答、'
             f'{_ext("https://www.derma.org.tw/specialist/index.php?id=8", "筆記試験の出題参考範囲")}（中国語）。'
             '民国116年（2027年）以降の参考書は McKee 第6版となり、リストの章は学会が公表しているリストに従っています。')
        + '</p>'

        f'<div class="sl-tabs" role="tablist" aria-label="{TR("Practical exam sections", "실물 시험 분류", "実物試験の区分")}" hidden>'
        f'<button type="button" role="tab" data-tab="sl-slide-h">{TR("Slides", "슬라이드", "スライド")}<span>{len(by_type["slide"])}</span></button>'
        + (f'<button type="button" role="tab" data-tab="sl-quiz-h" data-notools>{TR("Self-test", "자가 테스트", "セルフテスト")}<span>{len(cards)}</span></button>'
           if cards and quiz_url else "")
        + (f'<button type="button" role="tab" data-tab="sl-pat-h" data-notools>{TR("Pattern index", "패턴 색인", "パターン索引")}<span>{len(pats)}</span></button>'
           if pats else "")
        + (f'<button type="button" role="tab" data-tab="sl-cmp-h" data-notools>{TR("Comparisons", "비교표", "比較表")}<span>{len(tabs)}</span></button>'
           if tabs else "") +
        f'<button type="button" role="tab" data-tab="sl-photo-h">{TR("Photos", "사진", "写真")}<span>{len(by_type["photo"])}</span></button>'
        f'<button type="button" role="tab" data-tab="sl-culture-h">{TR("Fungal cultures", "진균 배양", "真菌培養")}<span>{n_culture}</span></button>'
        f'<button type="button" role="tab" data-tab="sl-list-h">{TR("626 list", "626항목 목록", "626項目リスト")}<span>626</span></button></div>'
        '<div class="sl-tools" data-sl-tools hidden>'
        f'<label class="ex-search-label" for="sl-q">{TR("Search diagnoses or list items", "진단 또는 목록 항목 검색 (영문)", "診断またはリスト項目を検索（英語）")}</label>'
        '<input id="sl-q" class="ex-search-input" type="search" autocomplete="off" autocapitalize="off" '
        f'spellcheck="false" enterkeyhint="search" placeholder="{TR("e.g. leprosy, amyloid, Rosai", "예: leprosy, amyloid, Rosai", "例：leprosy, amyloid, Rosai")}">'
        f'<label class="ex-check sl-hy"><input type="checkbox" id="sl-hy" aria-label="{hy}"> '
        f'{hy}</label>'
        '<p class="sl-status" role="status" aria-live="polite"></p></div>'

        f'<section aria-labelledby="sl-slide-h"><h2 class="ex-h2 sl-h2" id="sl-slide-h">{TR("Diagnoses tested as slides", "슬라이드 문제로 출제된 진단", "スライド問題で出題された診断")}'
        f'<span class="ex-count">{TR(str(len(by_type["slide"])), str(len(by_type["slide"])) + "개", str(len(by_type["slide"])) + "件")}</span></h2>'
        '<p class="ex-meta">'
        + TR('Grouped by the chapters of the 626 list and in list order (a disease listed in several chapters '
             'sits under the first); click a chapter name to collapse it. You can also sort by the number of years tested, then '
             f'by number of questions. "Off-list" means the 626 list has no matching item ({off_list}); these come last.',
             '626항목 목록의 챕터별로 묶어 목록 순서로 배열함(여러 챕터에 나오는 질환은 가장 앞 챕터에 둠). 챕터명을 누르면 접힘. '
             '출제 연도 수 순으로도 정렬할 수 있으며, 연도 수가 같으면 문항 수 순. '
             f'"목록 외"는 626항목 목록에 해당 항목이 없다는 뜻이며({off_list}개), 맨 뒤에 둠.',
             '626項目リストの章ごとに、リスト順に並べています（複数の章に載っている疾患は最初の章に置いています）。'
             '章名を押すと折りたためます。出題年数順に並べ替えることもでき、年数が同じ場合は問題数順になります。'
             f'「リスト外」は626項目リストに該当項目がないことを示し（{off_list}件）、末尾に置いています。')
        + f'</p>{slide_dx_table("sl-slide-h", by_type["slide"], items, slides["same"], cards, cards_url)}</section>'
        + (slide_quiz_section(slides, cards, quiz_url) if cards and quiz_url else "")
        + (slide_patterns_section(pats, cards) if pats else "")
        + (slide_compare_section(tabs) if tabs else "") +

        f'<section aria-labelledby="sl-list-h"><h2 class="ex-h2" id="sl-list-h">{TR("The 626 list, chapter by chapter", "626항목 목록 챕터별 대조", "626項目リストの章ごとの照合")}</h2>'
        '<p class="ex-meta">'
        + TR(f'{tested_items} items tested as slides, {626 - tested_items} never; '
             f'{photo_only} of these appeared only in photo questions. Open a chapter to see the years each item was tested.',
             f'슬라이드 문제로 출제된 항목 {tested_items}개, 출제된 적 없는 항목 {626 - tested_items}개. '
             f'그중 {photo_only}개는 사진 문제에만 나왔음. 챕터를 펼치면 항목별 출제 연도를 볼 수 있음.',
             f'スライド問題で出題された項目は{tested_items}件、出題されたことのない項目は{626 - tested_items}件です。'
             f'うち{photo_only}件は写真問題にのみ出題されています。章を開くと、項目ごとの出題年度を確認できます。')
        + f'</p><label class="ex-check sl-filter" hidden>{TR("Show", "표시", "表示")} <select class="ex-select" id="sl-state" '
        f'aria-label="{TR("Filter by tested or not", "출제 여부로 필터", "出題の有無で絞り込み")}">'
        f'<option value="">{TR("All items", "전체 항목", "すべての項目")}</option><option value="slide">{TR("Tested as slides", "슬라이드 문제로 출제됨", "スライド問題で出題あり")}</option>'
        f'<option value="none">{TR("Never tested as slides", "슬라이드 문제로 출제된 적 없음", "スライド問題で出題なし")}</option></select></label>'
        f'{"".join(ch_html)}</section>'

        f'<section aria-labelledby="sl-culture-h"><h2 class="ex-h2 sl-h2" id="sl-culture-h">{TR("Fungal culture slides", "진균 배양 슬라이드", "真菌培養スライド")}'
        f'<span class="ex-count">{TR(str(n_culture), f"{n_culture}문항", f"{n_culture}問")}</span></h2>'
        f'<p class="ex-meta">{TR("Slides of culture colonies: name the organism or pick the species.", "배양 집락 슬라이드로, 균 이름을 쓰거나 균종을 고르는 문제.", "培養コロニーのスライドで、菌名を答えるか菌種を選ぶ問題です。")}</p>'
        '<div class="ex-table-wrap"><table class="ex-table sl-table sl-culture" aria-labelledby="sl-culture-h">'
        f'<thead><tr><th scope="col">{TR("Year–question", "연도–문항", "年度–問題番号")}</th><th scope="col">{TR("Organism", "균종", "菌種")}</th></tr></thead>'
        f'<tbody>{culture_rows}</tbody>'
        '</table></div></section>'

        f'<section aria-labelledby="sl-photo-h"><h2 class="ex-h2 sl-h2" id="sl-photo-h">{TR("Diagnoses tested as photos", "사진 문제로 출제된 진단", "写真問題で出題された診断")}'
        f'<span class="ex-count">{TR(str(len(by_type["photo"])), str(len(by_type["photo"])) + "개", str(len(by_type["photo"])) + "件")}</span></h2>'
        '<p class="ex-meta">'
        + TR('Questions with clinical photos, dermoscopy and images printed in the booklet, grouped and sorted as above.',
             '임상 사진, 피부확대경 사진과 시험지에 인쇄된 그림이 나오는 문제이며, 묶음과 정렬 방식은 위와 같음.',
             '臨床写真、ダーモスコピー画像、問題冊子に印刷された図が出る問題です。'
             'グループ分けと並べ方は上記と同じです。')
        + f'</p>{slide_dx_table("sl-photo-h", by_type["photo"], items, slides["same"])}</section>'
        '<p class="ex-pending sl-empty" hidden>'
        + TR("No matching diagnosis or list item; try another word.", "일치하는 진단이나 목록 항목이 없음. 다른 키워드로 찾아볼 것.", "該当する診断やリスト項目がありません。別のキーワードでお試しください。")
        + '</p>'
    )
    title = TR("Dermatology Board Exam Practical Test: What Has Been Tested",
               "피부과 전문의 시험 실물 시험: 역대 출제 내용",
               "皮膚科専門医試験（台湾）の実物試験：これまでの出題内容")
    desc = TR(f"Answer keys of the {len(qs)} practical-exam questions of the ROC year 101–115 (2012–2026) Taiwan "
              f"dermatology board exams: the {len(by_type['slide'])} diagnoses tested as slides, grouped by the chapters of "
              "the 626-item slide list and matched item by item, plus fungal culture slides and clinical photo questions.",
              f"대만 피부과 전문의 시험 민국 101–115년(2012–2026년) 실물 시험 {len(qs)}문항의 공식 정답 정리: "
              f"슬라이드 문제로 출제된 진단 {len(by_type['slide'])}개를 626항목 슬라이드 목록의 챕터별로 묶어 항목마다 대조하고, "
              "진균 배양 슬라이드와 임상 사진 문제도 함께 정리함.",
              f"台湾の皮膚科専門医試験（民国101–115年、2012–2026年）の実物試験{len(qs)}問の公式解答を整理しました。"
              f"スライド問題で出題された診断{len(by_type['slide'])}件を、626項目スライドリストの章ごとにまとめて項目単位で照合し、"
              "真菌培養スライドと臨床写真問題も掲載しています。")
    return page(shell, path="/exam/slides", title=suffixed(title),
                description=desc, og_title=title, crumbs=[(TR("Practical exam", "실물 시험", "実物試験"), "/exam/slides")],
                jsonld_type="CollectionPage", body=body, page_kind="slides", card=card)


SEARCH_VERSION = [""]  # content hash of search-index.json, set by build()

# Hidden until exam.js loads the index, so a page without JS shows no dead box.
def search_box() -> str:
    """The notes search of the hub, reading the search-index.json of the build language."""
    index = esc(f"{ep('/exam/search-index.json')}?v={SEARCH_VERSION[0]}")
    return (
        f'<div class="ex-search" data-exam-search="{index}" hidden>'
        '<label class="ex-search-label" for="ex-search-input">'
        + T("搜尋疾病或主題（全名、縮寫或中文）", "Search diseases or topics (full name or abbreviation)",
            "질환 또는 주제 검색 (전체 이름, 약어 또는 한국어)",
            "疾患またはトピックを検索（正式名称、略語または日本語）") + '</label>'
        '<input id="ex-search-input" class="ex-search-input" type="text" role="combobox" '
        'aria-autocomplete="list" aria-expanded="false" aria-controls="ex-search-results" '
        'aria-describedby="ex-search-hint" autocomplete="off" autocapitalize="off" spellcheck="false" '
        'enterkeyhint="search" placeholder="' + T("例如 HES、pemphigus、梅毒", "e.g. HES, pemphigus, syphilis",
                                                  "예: HES, pemphigus, 매독",
                                                  "例：HES, pemphigus, 梅毒") + '">'
        '<p id="ex-search-hint" class="ex-search-hint">'
        + T("結果依章節分組，點選後直接跳到該章的段落；可用上下鍵選擇、Enter 開啟。",
            "Results are grouped by chapter and open the matching section of the chapter; "
            "use the arrow keys to choose and Enter to open.",
            "결과는 챕터별로 묶이며, 누르면 해당 챕터의 단락으로 바로 이동함. 위아래 화살표 키로 고르고 Enter로 열 수 있음.",
            "結果は章ごとにまとめて表示され、押すとその章の該当する段落へ直接移動します。上下キーで選択し、Enter で開けます。") + '</p>'
        '<p id="ex-search-status" class="ex-search-status" role="status" aria-live="polite"></p>'
        '<div id="ex-search-results" class="ex-search-results" role="listbox" aria-label="'
        + T("搜尋結果", "Search results", "검색 결과", "検索結果") + '" hidden></div>'
        "</div>"
    )


def part_bar(count: int, peak: int) -> str:
    """Question tags of a part next to its number, relative to the most tested part."""
    return f'<span class="ex-part-bar" aria-hidden="true"><span style="width:{round(100 * count / max(peak, 1))}%"></span></span>'


def years_html(year_text: str) -> str:
    """Questions of each exam year of a chapter, folded under its title."""
    label = T("各年度出題數", "Questions by exam year", "연도별 문항 수", "年度別の問題数")
    return f'<details class="ex-more-info"><summary>{label}</summary><p class="ex-meta">{esc(year_text)}</p></details>'


def hub_page(shell, data, by_chapter, by_year, by_book, card) -> str:
    if is_tr():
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
    peak_part = max((sum(len(by_chapter.get(n, [])) for n in nums) for nums in parts.values()), default=0)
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
            f'<details class="ex-part"><summary>{esc((part or "").title())} <span class="ex-count">{count} 題次</span>{part_bar(count, peak_part)}</summary>'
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
        f'{search_box()}'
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
        '<a class="ex-info-banner" href="/exam/info"><span class="ex-info-banner-k">116 年考試資訊</span>'
        '<span class="ex-info-banner-t">筆試與口試日期、報考資格、考試形式與及格標準</span>'
        '<span class="ex-info-banner-go" aria-hidden="true">→</span></a>'
        f'<details class="ex-more-info"><summary>目前甄審筆試出題參考範圍（{len(REFERENCE_BOOKS)} 本）</summary>'
        f'<ol class="ex-refs">{refs}</ol></details>{NOTICE}'
        # Filled by exam.js from this device's reading places; hidden without JS or records.
        # exam.js writes this same heading again: here it puts its characters in the heading font.
        '<section class="ex-continue" aria-labelledby="ex-continue-h" hidden><h2 class="ex-h2 ex-h2-sm" id="ex-continue-h">繼續閱讀</h2></section>'
        '<h2 class="ex-h2">依章節瀏覽與讀書進度</h2>'
        '<details class="ex-more-info"><summary>進度怎麼計算</summary>'
        '<p class="ex-meta">已做題數、正確率（以每題最近一次作答計算）與「課本已讀完」只存在這台裝置的瀏覽器，'
        '不同電腦或手機不會同步。正確率低於 60% 以紅字標示。</p>'
        '<p class="ex-meta">章節統計只計算在該章頁面作答的題目。</p>'
        '<p class="ex-meta">「閱讀」欄記錄各章重點整理的閱讀進度：每一段在畫面上停留夠久才算讀過，'
        '讀過約 75% 算讀完一次（✓ 後面是次數），之後從 0% 開始下一輪；同樣只存在這台裝置。</p></details>'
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
    """Translated /en/exam, /ko/exam, /ja/exam: the hub, with the notes search over the translated notes."""
    # Korean and Japanese hubs (D-28, D-30): say how many chapters' notes still show the Chinese
    # source, so the indexable hub does not promise notes the pages do not have yet.
    notes_pending = 0 if is_en() else sum(1 for n, note in data["notes"].items() if en_notes(n, note)[1])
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
    peak_part = max((sum(len(by_chapter.get(n, [])) for n in nums) for nums in parts.values()), default=0)
    for part, nums in parts.items():
        prog_rows = []
        for idx, n in enumerate(nums):
            qs = by_chapter.get(n, [])
            title = esc(chapters[n]["title"])
            name = (f'<a href="{ep(f"/exam/fitz-{n}")}">Ch.{n} {title}</a>' if qs or n in data["notes"] else f'Ch.{n} {title}')
            reading_cell = ('<td class="ex-num ex-pg-reading">—</td>' if n in data["notes"]
                            else '<td class="ex-num ex-pg-reading" title="'
                            + TR("No notes for this chapter yet", "이 챕터는 아직 핵심 정리가 없음", "この章の要点はまだありません") + '">—</td>')
            prog_rows.append(
                f'<tr data-ch="{n}" data-order="{idx}" data-qids="{",".join(q["id"] for q in qs)}"'
                f'{" data-notes=\"1\"" if n in data["notes"] else ""}'
                f'{" class=\"ex-none\"" if not qs else ""}>'
                f'<th scope="row">{name}</th>{reading_cell}<td class="ex-num">{len(qs)}</td>'
                '<td class="ex-num ex-pg-done">—</td><td class="ex-num ex-pg-acc">—</td><td class="ex-pg-date">—</td>'
                f'<td class="ex-pg-readcell"><input type="checkbox" class="ex-pg-read" data-ch="{n}" '
                f'aria-label="Ch.{n} {TR("textbook chapter read", "교재 다 읽음", "教科書読了")}" disabled></td></tr>'
            )
        count = sum(len(by_chapter.get(n, [])) for n in nums)
        part_html.append(
            f'<details class="ex-part"><summary>{esc((part or "").title())} '
            f'<span class="ex-count">{TR(f"{count} question tags", f"문항 태그 {count}개", f"問題タグ{count}件")}</span>{part_bar(count, peak_part)}</summary>'
            '<div class="ex-table-wrap"><table class="ex-progress"><thead><tr>'
            f'<th scope="col">{TR("Chapter", "챕터", "章")}</th>'
            f'<th scope="col">{TR("Reading", "읽기", "読み進み")}</th><th scope="col">{TR("Questions", "문항 수", "問題数")}</th>'
            f'<th scope="col">{TR("Done", "푼 문항", "解答済み")}</th><th scope="col">{TR("Accuracy", "정답률", "正答率")}</th>'
            f'<th scope="col">{TR("Last attempt", "마지막 풀이", "最終解答")}</th><th scope="col">{TR("Textbook read", "교재 다 읽음", "教科書読了")}</th></tr></thead>'
            f'<tbody>{"".join(prog_rows)}</tbody></table></div></details>'
        )
    books = "".join(
        f'<li><a href="{ep(f"/exam/{b}")}">{esc(book_names(b)[1])}{TR(" questions", " 문제", "問")} ({esc(OTHER_BOOKS[b][0])})</a> '
        f'<span class="ex-count">{TR(str(len(qs)), f"{len(qs)}문항", f"{len(qs)}問")}</span></li>'
        for b, qs in sorted(by_book.items())
    )
    refs = "".join(f"<li>{esc(book)}</li>" for book in REFERENCE_BOOKS)
    body = (
        '<h1 class="ex-h1">'
        + TR("Taiwan Dermatology Board Exam Review", "대만 피부과 전문의 시험 핵심 정리", "皮膚科専門医試験（台湾）の要点整理")
        + '<span class="ex-h1-zh">'
        + TR("Past questions from ROC years 101–115 with explanations, by Fitzpatrick chapter",
             "Fitzpatrick 챕터별 핵심 정리 + 민국 101–115년 기출문제 해설",
             "Fitzpatrick の章別要点と、民国101–115年（2012–2026年）の過去問の解説")
        + '</span></h1>'
        '<p class="ex-meta">'
        + TR(f"{total} past questions, ROC years 101–115 (2012–2026) · chapter notes in Chinese",
             f"민국 101–115년(2012–2026년) 기출 {total}문항 · 챕터 {len(data['notes'])}개 핵심 정리"
             + (f" (이 중 {notes_pending}개 챕터는 한국어 번역 준비 중이라 중국어 원문으로 표시됨)" if notes_pending else ""),
             f"民国101–115年（2012–2026年）の過去問{total}問・章の要点{len(data['notes'])}章"
             + (f"（うち{notes_pending}章は日本語訳を準備中のため、中国語原文で表示しています）" if notes_pending else ""))
        + '</p>'
        f'{search_box()}'
        '<div class="ex-hub-cards">'
        '<section class="ex-hub-card" aria-labelledby="hub-practice-h"><h2 class="ex-h2" id="hub-practice-h">'
        + TR("Past papers", "기출문제", "過去問") + '</h2>'
        '<p class="ex-meta">'
        + TR("Build a paper from chosen years, or draw random questions from all years",
             "연도를 골라 시험지를 만들거나 전체 기출에서 무작위로 출제",
             "年度を選んで試験問題を作成、または全年度の過去問からランダムに出題")
        + (TR(f'; or take a mock exam ({len(data["mock"])} {MOCK_LABEL_EN})',
              f'. 모의고사({len(data["mock"])}문항, {MOCK_LABEL_KO})도 풀 수 있음',
              f'。模擬問題（{len(data["mock"])}問）にも取り組めます（{MOCK_LABEL_JA}）') if data["mock"] else "") + by_lang(".", ".", "。") + '</p>'
        f'<p class="ex-meta"><a class="ex-cta" href="{ep("/exam/practice")}">'
        + TR("Choose years / random questions", "연도 선택 / 무작위 출제", "年を選択・ランダム出題") + '</a></p></section>'
        + (('<section class="ex-hub-card" aria-labelledby="hub-concepts-h"><h2 class="ex-h2" id="hub-concepts-h">'
            + TR("Key concepts", "출제 포인트 총정리", "出題ポイント総覧") + '</h2>'
            '<p class="ex-meta">'
            + TR(f'The past questions broken down into {len(data["concepts"])} tested concepts, ranked by how often '
                 'they were asked, with how each was asked, the chapters involved and common traps.',
                 f'역대 기출을 출제 포인트 {len(data["concepts"])}개로 나누어 출제 문항 수 순으로 정렬하고, '
                 '매번의 출제 방식, 관련 챕터와 자주 나오는 함정을 정리함. 검색과 챕터별 필터 가능.',
                 f'過去問を出題ポイント{len(data["concepts"])}件に分け、出題数の多い順に並べ、'
                 '毎回の出題のされ方、関連する章、よくある落とし穴をまとめています。検索と章ごとの絞り込みもできます。')
            + f'</p><p class="ex-meta"><a class="ex-cta" href="{ep("/exam/concepts")}">'
            + TR("See the key concepts", "출제 포인트 총정리 보기", "出題ポイント総覧を見る") + '</a></p></section>')
           if data["concepts"] else "") +
        (('<section class="ex-hub-card" aria-labelledby="hub-slides-h"><h2 class="ex-h2" id="hub-slides-h">'
          + TR("Practical exam", "실물 시험", "実物試験") + '</h2>'
          '<p class="ex-meta">'
          + TR(f'Answer keys of the {len(data["slides"]["questions"])} practical-exam questions from ROC years '
               '101–115, organised as the diagnoses tested as slides and the years, matched chapter by chapter to the 626-item slide list.',
               f'민국 101–115년 실물 시험 {len(data["slides"]["questions"])}문항의 공식 정답을 슬라이드 문제로 출제된 '
               '진단과 연도로 정리하고, 626항목 슬라이드 출제 범위와 챕터별로 대조함.',
               f'民国101–115年（2012–2026年）の実物試験{len(data["slides"]["questions"])}問の公式解答を、スライド問題で出題された'
               '診断と年度として整理し、626項目スライドリストと章ごとに照合しています。')
          + f'</p><p class="ex-meta"><a class="ex-cta" href="{ep("/exam/slides")}">'
          + TR("See the practical exam tables", "실물 시험 총정리 보기", "実物試験の総まとめを見る") + '</a></p></section>')
         if data["slides"] else "") +
        '</div>'
        f'<a class="ex-info-banner" href="{ep("/exam/info")}"><span class="ex-info-banner-k">'
        + TR("2027 exam information", "2027년 시험 정보", "2027年の試験情報") + '</span>'
        '<span class="ex-info-banner-t">'
        + TR("Written and oral exam dates, eligibility, format and pass marks",
             "필기시험과 구술시험 일정, 응시 자격, 시험 형식과 합격 기준",
             "筆記試験・口頭試験の日程、受験資格、試験形式、合格基準") + '</span>'
        '<span class="ex-info-banner-go" aria-hidden="true">→</span></a>'
        '<details class="ex-more-info"><summary>'
        + TR("Current reference books for the written exam", "현재 필기시험 출제 참고 범위", "筆記試験の現行の出題参考書")
        + f' ({len(REFERENCE_BOOKS)})</summary>'
        f'<ol class="ex-refs">{refs}</ol></details>{NOTICE}'
        '<section class="ex-continue" aria-labelledby="ex-continue-h" hidden><h2 class="ex-h2 ex-h2-sm" id="ex-continue-h">'
        + TR("Continue reading", "이어서 읽기", "続きを読む") + '</h2></section>'
        '<h2 class="ex-h2">' + TR("Chapters and study progress", "챕터별 보기와 공부 진도", "章別の表示と学習の進み具合") + '</h2>'
        '<details class="ex-more-info"><summary>'
        + TR("How progress is counted", "진도 계산 방법", "進み具合の数え方") + '</summary><p class="ex-meta">'
        + TR('Questions done, accuracy (from the most recent attempt at each question) and "Textbook read" are '
             'stored only in this device\'s browser and do not sync between computers or phones. Accuracy below 60% is shown in red.',
             '푼 문항 수, 정답률(문항별 가장 최근 풀이 기준)과 "교재 다 읽음"은 이 기기의 브라우저에만 저장되며, '
             '다른 컴퓨터나 휴대폰과 동기화되지 않음. 정답률 60% 미만은 빨간색으로 표시함.',
             '解答済みの問題数、正答率（問題ごとの最新の解答に基づく）と「教科書読了」は、この端末のブラウザにのみ保存され、'
             '他のパソコンやスマートフォンとは同期されません。正答率60%未満は赤で表示されます。')
        + '</p><p class="ex-meta">'
        + TR("Chapter statistics count only the questions answered on that chapter's page.",
             "챕터 통계는 해당 챕터 페이지에서 푼 문항만 집계함.",
             "章ごとの統計は、その章のページで解いた問題のみ集計されます。")
        + '</p><p class="ex-meta">'
        + TR('The "Reading" column tracks reading of each chapter\'s notes (on the Chinese pages): a section counts '
             'as read after it stays on screen long enough, about 75% read completes a round (the number after ✓), and the next '
             'round starts from 0%; also stored only on this device.',
             '"읽기" 열은 챕터별 핵심 정리의 읽기 진도를 기록함: 각 단락이 화면에 충분히 오래 머물러야 읽은 것으로 치고, '
             '약 75%를 읽으면 한 번 완독(✓ 뒤 숫자가 횟수)이며, 그다음은 0%부터 새로 시작함. 역시 이 기기에만 저장됨.',
             '「読み進み」列は、章ごとの要点の読み進み状況を記録します。各段落が画面に十分長く表示されると読んだものとして数え、'
             '約75%を読むと1周となり（✓ の後ろの数字が周回数）、次は0%から新たに始まります。これもこの端末にのみ保存されます。')
        + '</p></details>'
        f'<div class="ex-toolbar ex-progress-bar" data-exam-total="{total}"><span id="ex-progress-summary" class="ex-meta" aria-live="polite"></span>'
        f'<label class="ex-check">{TR("Sort", "정렬", "並べ替え")} <select class="ex-select ex-progress-sort" '
        f'aria-label="{TR("Chapter order", "챕터 정렬", "章の並べ替え")}" disabled>'
        f'<option value="order">{TR("Chapter order", "챕터 순서", "章順")}</option>'
        f'<option value="todo">{TR("Not attempted first", "안 푼 챕터 먼저", "未解答の章を先に")}</option>'
        f'<option value="low">{TR("Lowest accuracy first", "정답률 낮은 순", "正答率の低い順")}</option>'
        f'<option value="reading">{TR("Least read first", "읽기 진도 낮은 순", "読み進みの少ない順")}</option></select></label></div>'
        + "".join(part_html)
        + '<h2 class="ex-h2" id="rank-h">' + TR("Most tested chapters", "출제 빈도: 가장 많이 출제된 챕터", "出題頻度：最も多く出題された章") + '</h2>'
        '<p class="ex-meta">'
        + TR(f'The {len(ranked)} chapters with questions, by number of questions. A question can count toward '
             'several chapters, so the sum exceeds the number of questions.',
             f'기출이 있는 챕터 {len(ranked)}개를 문항 수 순으로 정렬함. 한 문항이 여러 챕터에 집계될 수 있어 '
             '합계가 문항 수보다 많음.',
             f'問題のある章{len(ranked)}件を問題数順に並べています。1問が複数の章に集計されることがあるため、'
             '合計は問題数を上回ります。')
        + '</p>'
        '<table class="ex-rank" id="ex-rank" aria-labelledby="rank-h" data-rank-page="25"><thead><tr>'
        f'<th scope="col">{TR("Chapter", "챕터", "章")}</th>'
        f'<th scope="col">{TR("Questions", "문항 수", "問題数")}</th><th scope="col"><span class="ex-sr">{TR("Share", "비율", "割合")}</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        '<div class="ex-more-wrap" hidden><span class="ex-more-count" aria-live="polite"></span>'
        f'<button type="button" class="ex-more" aria-controls="ex-rank">{TR("Show more", "더 보기", "もっと見る")}</button></div>'
        + '<h2 class="ex-h2">' + TR("Other reference books and tools", "기타 참고서와 도구", "その他の参考書とツール") + '</h2>'
        f'<ul class="ex-chapter-list">{books}<li><a href="{ep("/exam/review")}">'
        + TR("Wrong-answer list and Anki export", "오답 노트와 Anki 내보내기", "間違いノートと Anki へのエクスポート") + '</a></li></ul>'
    )
    title = TR("Taiwan Dermatology Board Exam Review: Past Questions with Explanations",
               "피부과 전문의 시험 핵심 정리와 기출문제: Fitzpatrick 챕터별 노트·민국 101–115년 해설",
               "皮膚科専門医試験（台湾）の要点整理：Fitzpatrick の章別要点と民国101–115年（2012–2026年）の過去問解説")
    desc = TR(f"Taiwan dermatology board exam review: {total} past multiple-choice questions from ROC years 101–115 "
              "(2012–2026) with explanations citing Fitzpatrick 9e, pathology (McKee) and dermatologic surgery (Kantor) "
              "questions, chapter frequency, a mock exam and a wrong-answer list.",
              "대만 피부과 전문의 필기시험 핵심 정리: Fitzpatrick 9e 챕터별 출제 포인트와 표, 민국 101–115년(2012–2026년) "
              f"기출 {total}문항과 해설, 병리(McKee)와 피부외과(Kantor) 문제, 출제 빈도 통계, 모의고사와 오답 노트.",
              "台湾の皮膚科専門医筆記試験対策：Fitzpatrick 9e の章別出題ポイントと表、民国101–115年（2012–2026年）の"
              f"過去問{total}問と解説、病理（McKee）と皮膚外科（Kantor）の問題、出題頻度の統計、模擬問題と間違いノート。")
    return page(shell, path="/exam", title=suffixed(title),
                description=desc, og_title=TR("Taiwan Dermatology Board Exam Review", "대만 피부과 전문의 시험 핵심 정리", "皮膚科専門医試験（台湾）の要点整理"),
                crumbs=[], jsonld_type="CollectionPage", body=body, page_kind="hub", card=card)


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
SKIP_NAMES = {"易錯", "mckee 補充", "間違えやすい点", "mckee による補足"}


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
        pairs.extend((base, n) for n in names[1:] if NATIVE.search(n) and not LATIN.search(n))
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
                if NATIVE.search(other):  # a native-language name (Chinese, Korean, Japanese)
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
        # Translated page: which parts still show the Chinese original (each marked where it is).
        if is_tr():
            if q["id"] in EN_PENDING["questions"]:
                row["pending"] = True
            if expl and q["id"] in EN_PENDING["explanations"]:
                row["expl_pending"] = True
            if tm and q["id"] in EN_PENDING["timemachine"]:
                row["tm_pending"] = True
        out.append(row)
    return {"questions": out}


EN_OVERLAY: list = [None]  # _exam_en.Overlay of the current translated build


JA_PUNCT = str.maketrans({"，": "、", "；": "、"})


def ja_punct(value):
    """A record with the Chinese ， and ； as 、: text without any Chinese word in it (an option
    「Garlic，NSAIDs」, a note's 「AR；」) is not in the overlay, so it keeps the zh marks (D-30)."""
    if isinstance(value, str):
        return value.translate(JA_PUNCT)
    if isinstance(value, dict):
        return {k: ja_punct(v) for k, v in value.items()}
    return [ja_punct(v) for v in value] if isinstance(value, list) else value


def overlay_get(unit: str, key: str, record):
    """(record in the build language, status); a pending record stays the Chinese original."""
    rec, status = EN_OVERLAY[0].get(unit, key, record)
    return (ja_punct(rec) if is_ja() and status not in ("stale", "missing") else rec), status


def en_put(unit: str, key: str, record):
    """The translated version of a zh record, or the zh record marked pending."""
    rec, status = overlay_get(unit, key, record)
    if status in ("stale", "missing"):
        EN_PENDING[unit].add(key)
    return rec


def en_data(data: dict) -> dict:
    """The exam data with data/exam/<lang>/*.json applied (validation ran on the zh data in load())."""
    import _exam_en

    EN_OVERLAY[0] = _exam_en.Overlay(LANG[0])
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
    """Every exam/ output by file name (<lang>/exam/ when LANG is a translation). Also
    fills NEW_LEDGER (page dates) and OG_CARDS (share card text); main() writes those to
    data/exam/. The translated builds run after the zh build and reuse its dates."""
    data = load()
    if is_tr():
        data = en_data(data)
    shell = split_template()
    if not is_tr():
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
        if is_tr():
            patterns = {"patterns": [en_put("slide_patterns", "pattern:" + p["id"], p) for p in patterns["patterns"]],
                        "tables": [en_put("slide_patterns", "table:" + t["id"], t) for t in patterns["tables"]]}
        files["slides.html"] = slides_page(shell, data["slides"], hub_card, cards, cards_url, quiz_url, patterns)
    if data["concepts"]:
        by_part: dict[int, list] = defaultdict(list)
        for c in data["concepts"]:
            by_part[part_of(data, c["ch"])].append(c)
        # The English pages reuse the zh share card (page() ignores the text there).
        concepts_card = ("concepts", {} if is_tr() else {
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
.ex-main .crumbs{margin-bottom:18px}
.ex-sep{margin:0 6px;opacity:.5}
.ex-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.ex-kicker{font-size:12px;letter-spacing:.08em;color:var(--ac);font-weight:700;margin:0 0 8px}
@media (min-width:768px){.ex-main .ex-h1{font-size:40px}}
.ex-h1{font-family:inherit;font-weight:700;font-size:30px;line-height:1.3;margin:0 0 12px}
.ex-h1-zh{display:block;font-size:18px;font-weight:600;color:var(--ink-2);margin-top:4px}
.ex-updated{white-space:nowrap}
@media(max-width:639px){.ex-dot{display:none}.ex-updated{display:block}}
.ex-h2{font-family:inherit;font-weight:700;font-size:22px;margin:36px 0 14px}
.ex-main h3{font-weight:700;font-size:18px;margin:18px 0 8px}
.ex-lead{font-size:16px;line-height:1.9;color:var(--ink-2)}
.ex-meta{font-size:14px;color:var(--muted);line-height:1.8;margin:4px 0}
.ex-notice{background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;padding:12px 16px;margin:18px 0;font-size:14px;color:#9a3412;line-height:1.8}
.ex-notice a{color:#9a3412;text-decoration:underline}
.ex-note{border-top:1px solid var(--line);padding-top:6px;margin-top:10px}
.ex-note h2{font-size:22px;font-weight:700;margin:18px 0 10px}
.ex-note p,.ex-note li{font-size:16px;line-height:1.85}
.ex-note ul{padding-left:20px;margin:6px 0}
.ex-ref{font-size:12px;color:var(--muted);margin-left:4px;white-space:nowrap;text-decoration:none}
a.ex-ref{text-decoration:underline;text-underline-offset:2px}
.ex-cite{font-size:12px;color:var(--muted);margin:4px 0 12px}
.ex-table,.ex-rank{width:100%;border-collapse:collapse;font-size:14px;margin:10px 0;background:#fff}
.ex-table th,.ex-table td,.ex-rank th,.ex-rank td{border:1px solid var(--border);padding:6px 9px;text-align:left;vertical-align:top}
.ex-table th,.ex-rank th{background:#f5f2ec}
.ex-num{text-align:right;width:3.5em}
.ex-bar-cell{width:30%}
.ex-bar{display:block;height:9px;border-radius:8px;background:#7c93a8}
.ex-hit{display:inline-block;font-size:12px;font-weight:600;color:#854d0e;background:#fef3c7;border-radius:9999px;padding:2px 10px;margin-left:6px;vertical-align:middle}
.ex-hit a{color:#854d0e}
.ex-badge{font-size:12px;font-weight:700;color:#14532d;background:#dcfce7;border-radius:9999px;padding:1px 7px}
.ex-count{font-size:12px;color:var(--muted)}
.ex-part{border-bottom:1px solid var(--border)}
.ex-part summary{display:flex;align-items:center;gap:12px;min-height:48px;padding:8px 0;box-sizing:border-box;cursor:pointer;font-weight:600;font-size:16px;line-height:1.4;list-style:none}
.ex-part summary::-webkit-details-marker{display:none}
.ex-part summary::after{content:"";flex:none;width:8px;height:8px;margin:-4px 6px 0 0;border:solid var(--ac);border-width:0 2px 2px 0;transform:rotate(45deg);transition:transform .15s}
.ex-part[open]>summary::after{margin-top:4px;transform:rotate(225deg)}
.ex-part summary .ex-count{margin-left:auto;font-size:14px;font-weight:400;white-space:nowrap}
.ex-part-bar{flex:none;width:72px;height:4px;border-radius:4px;background:var(--line);overflow:hidden}
.ex-part-bar span{display:block;height:100%;background:var(--ac-fill)}
@media (max-width:639px){.ex-part-bar{display:none}}
@media (prefers-reduced-motion:reduce){.ex-part summary::after{transition:none}}
.ex-chapter-list{list-style:none;padding:0;margin:8px 0;font-size:14px;line-height:1.9}
.ex-chapter-list a{color:var(--teal-deep)}
.ex-year-links{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0}
.ex-year-links a{display:inline-block;border:1px solid var(--border);border-radius:9999px;padding:4px 14px;text-decoration:none;font-weight:600;color:var(--teal-deep)}
.ex-none{color:var(--muted)}
.ex-toolbar,.ex-exam-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:14px 0}
.ex-exam-bar[hidden]{display:none}
.ex-toolbar button,.ex-exam-bar button,.ex-actions button{border:1px solid var(--ac);border-radius:9999px;padding:6px 14px;font-size:14px;font-weight:600;background:#fff;color:var(--ac);cursor:pointer}
.ex-mode[aria-pressed="true"]{background:var(--ac-fill);color:var(--on-ac)}
.ex-toolbar-hint{font-size:12px;color:var(--muted)}
.ex-timer{font-family:inherit;font-size:14px;font-weight:700;min-width:4.5em}
.ex-score{font-weight:700;color:var(--ac)}
.ex-q{background:#fff;border:1px solid var(--border);border-radius:8px;padding:16px 18px;margin:14px 0}
.ex-q-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;font-size:12px;color:var(--muted);margin-bottom:8px}
.ex-q-no a{color:var(--teal-deep);font-weight:700}
.ex-chips{display:flex;flex-wrap:wrap;gap:4px}
.ex-chip{font-size:12px;font-weight:600;border-radius:9999px;padding:1px 8px;background:#f5f2ec;color:var(--ac);text-decoration:none}
.ex-chip-on{background:var(--ac-fill);color:var(--on-ac)}
.ex-chip-book{background:#ede9fe;color:#5b21b6}
.ex-stem{font-size:16px;line-height:1.85;font-weight:600;margin:0 0 8px}
.ex-stmts{list-style:none;padding:0;margin:0 0 8px;font-size:16px;line-height:1.8}
.ex-stmt-id{font-weight:700;margin-right:6px}
.ex-opts{border:0;padding:0;margin:0}
.ex-opt{display:flex;gap:8px;align-items:flex-start;border:1px solid var(--line);border-radius:8px;padding:7px 10px;margin:5px 0;font-size:16px;line-height:1.7;cursor:pointer}
.ex-opt input{margin-top:6px}
.ex-opt-key{font-weight:700;min-width:1.2em}
.ex-actions{display:none;align-items:center;gap:8px;margin-top:10px}
.ex-result{font-weight:700}
.ex-reveal{margin-top:12px;border-top:1px dashed var(--border);padding-top:10px}
.ex-answer{font-size:14px;margin:0 0 6px}
.ex-flag{margin-left:8px;font-size:12px;color:#854d0e;background:#fef3c7;border-radius:8px;padding:1px 6px}
.ex-summary{font-size:14px;font-weight:600;margin:6px 0}
.ex-items{list-style:none;padding:0;margin:0}
.ex-items li{display:grid;grid-template-columns:2em auto minmax(0,1fr);overflow-wrap:break-word;gap:4px 8px;font-size:14px;line-height:1.75;padding:6px 0;border-bottom:1px solid var(--line)}
.ex-item-key{font-weight:700}
.ex-item-label{font-size:12px;font-weight:700;border-radius:8px;padding:1px 6px;height:fit-content}
.ex-ok .ex-item-label{background:#dcfce7;color:#14532d}
.ex-no .ex-item-label{background:#fee2e2;color:#991b1b}
.ex-item-text{grid-column:3}
.ex-item-refs{grid-column:3;font-size:12px}
.ex-warn{font-size:12px;color:#854d0e;background:#fffbeb;border-radius:8px;padding:6px 10px;margin:8px 0 0}
.ex-flag-note{font-size:12px;color:#4d4a45;background:#f5f2ec;border-radius:8px;padding:6px 10px;margin:8px 0 0}
.ex-flag-tag{display:inline-block;font-size:12px;font-weight:700;color:var(--ac);margin-right:6px}
.ex-dispute{border:1px solid #f0c27b;border-left:4px solid #d97706;background:#f7f1e3;border-radius:8px;padding:8px 12px;margin:10px 0 0;font-size:14px;line-height:1.75}
.ex-dispute p{margin:4px 0}.ex-dispute-h{font-weight:700;color:#854d0e}
.ex-sources{margin:4px 0 0;padding-left:20px;font-size:12px}.ex-sources a{color:var(--ac)}
.ex-tm{border:1px solid #bfdbfe;border-left:4px solid #2563eb;background:#eef1f4;border-radius:8px;padding:8px 12px;margin:10px 0 0;font-size:14px;line-height:1.75;color:#262523;overflow-wrap:anywhere}
.ex-tm p{margin:4px 0}.ex-tm-h{font-weight:700;color:#2f4358}
.ex-tm-rows{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 12px;margin:4px 0}
.ex-tm-rows dt{font-weight:700;color:#2f4358;white-space:nowrap}.ex-tm-rows dd{margin:0}
.ex-tm-level{display:inline-block;font-size:12px;font-weight:700;border-radius:8px;padding:0 7px;margin-right:6px}
.ex-tm-same{background:#dcfce7;color:#14532d}.ex-tm-diff{background:#fee2e2;color:#991b1b}
.ex-tm-src-h{font-weight:700;font-size:12px;color:#2f4358}.ex-tm .ex-sources a{color:#2f4358}
@media (max-width:560px){.ex-tm-rows{grid-template-columns:minmax(0,1fr);gap:0}.ex-tm-rows dd{margin-bottom:6px}}
/* a long McKee reference inside the notes must wrap, or it widens the page on phones */
:is(.ex-note,.ex-items) .ex-ref{white-space:normal;overflow-wrap:anywhere}
.ex-links{border:1px solid var(--border);border-radius:8px;padding:10px 14px;margin:32px 0 14px}
@media (min-width:768px){.ex-links-group{display:inline-block;vertical-align:top;box-sizing:border-box;width:50%;padding-right:16px}}
.ex-links li a{display:inline-block;min-height:24px}
.ex-links ul{margin:4px 0 8px;padding-left:20px;font-size:14px;line-height:1.8}.ex-links a{color:var(--teal-deep);text-decoration:underline;text-underline-offset:2px}.ex-links-name{font-weight:700;font-size:14px;margin:8px 0 0}
.ex-progress-bar{flex-wrap:wrap;gap:10px;align-items:center}
.ex-table-wrap{overflow-x:auto}
.ex-links summary{cursor:pointer}.ex-links summary h2{display:inline;margin:0}.ex-links details[open] summary{margin-bottom:6px}
@media print,(min-width:768px){.ex-links details[open]>summary{list-style:none;cursor:default;pointer-events:none}.ex-links details[open]>summary::-webkit-details-marker{display:none}.ex-links details::details-content{content-visibility:visible;block-size:auto}}
/* A closed list is no longer a control only where the rule above shows it: without that and without a script it must open. */
@supports selector(::details-content){@media print,(min-width:768px){.ex-links summary{list-style:none;cursor:default;pointer-events:none}.ex-links summary::-webkit-details-marker{display:none}}}
.ex-table-wrap.ex-wide{overscroll-behavior-x:contain}
.ex-table-wrap.ex-wide tr>:first-child :is(.ex-qref,.ex-ref){white-space:normal}
#qs-h,#concepts-h,#links-h{scroll-margin-top:80px}
.ex-table-wrap.ex-wide:not(.ex-end){-webkit-mask-image:linear-gradient(to right,#000 calc(100% - 32px),rgba(0,0,0,.25));mask-image:linear-gradient(to right,#000 calc(100% - 32px),rgba(0,0,0,.25))}
.ex-table-wrap.ex-wide tr>:first-child{position:sticky;left:0;z-index:1;max-width:38vw;background:#fff;box-shadow:inset -1px 0 0 var(--border)}
.ex-table-wrap.ex-wide th:first-child{background:#f5f2ec}
:root[data-theme="dark"] .ex-table-wrap.ex-wide tr>:first-child{background:#25231f;box-shadow:inset -1px 0 0 #38342e}
:root[data-theme="dark"] .ex-table-wrap.ex-wide th:first-child{background:#38342e}
.ex-progress{width:100%;border-collapse:collapse;font-size:14px;margin:8px 0;background:#fff;min-width:640px}
.ex-progress th,.ex-progress td{border:1px solid var(--border);padding:6px 8px;text-align:left;vertical-align:middle}
.ex-progress thead th{background:#f5f2ec;font-size:12px;white-space:nowrap}
.ex-progress tbody th{font-weight:500}.ex-progress tbody th a{color:var(--teal-deep)}
.ex-progress .ex-num,.ex-pg-date,.ex-pg-readcell{white-space:nowrap;text-align:center}
.ex-progress tr.ex-none th{color:var(--muted)}
.ex-pg-low{color:#991b1b;font-weight:700}
.ex-pending{font-size:14px;color:var(--muted)}
body.ex-quiz .ex-actions{display:flex}
body.ex-quiz .ex-q:not(.ex-done) .ex-reveal{display:none}
.ex-q.ex-done .ex-opt[data-correct]{border-color:#16a34a;background:#f0fdf4}
.ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){border-color:#dc2626;background:#fef2f2}
body:not(.ex-quiz) .ex-opt[data-correct]{border-color:#16a34a;background:#f0fdf4}
body:not(.ex-quiz) .ex-opt input{display:none}
:root[data-theme="dark"] .ex-q,:root[data-theme="dark"] .ex-table,:root[data-theme="dark"] .ex-rank{background:#25231f;border-color:#38342e}
:root[data-theme="dark"] .ex-table th,:root[data-theme="dark"] .ex-rank th{background:#38342e;color:#f0ebe2}
:root[data-theme="dark"] .ex-table td,:root[data-theme="dark"] .ex-rank td,:root[data-theme="dark"] .ex-opt,:root[data-theme="dark"] .ex-items li{border-color:#38342e}
:root[data-theme="dark"] .ex-chip{background:#38342e;color:#cfdbe6}
:root[data-theme="dark"] .ex-chip-on{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .ex-chip-book{background:#2e1065;color:#ddd6fe}
:root[data-theme="dark"] .ex-notice{background:#3a2818;color:#fed7aa;border-color:#9a3412}
:root[data-theme="dark"] .ex-notice a{color:#fed7aa}
:root[data-theme="dark"] .ex-mock-notice{background:#3a2818;color:#fed7aa;border-color:#9a3412}
:root[data-theme="dark"] .ex-mock-tag{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .ex-hit,:root[data-theme="dark"] .ex-flag,:root[data-theme="dark"] .ex-warn{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .ex-dispute{background:#332a14;border-color:#92400e;color:#fde68a}
:root[data-theme="dark"] .ex-dispute-h{color:#fcd34d}:root[data-theme="dark"] .ex-sources a{color:#fde68a}
:root[data-theme="dark"] .ex-flag-note{background:#25231f;color:#dcd7cc}:root[data-theme="dark"] .ex-flag-tag{color:#b9cbdb}
:root[data-theme="dark"] .ex-tm{background:#172036;border-color:#1e3a8a;border-left-color:#60a5fa;color:#dbeafe}
:root[data-theme="dark"] .ex-tm-h,:root[data-theme="dark"] .ex-tm-rows dt,:root[data-theme="dark"] .ex-tm-src-h{color:#93c5fd}
:root[data-theme="dark"] .ex-tm .ex-sources a{color:#bfdbfe}
:root[data-theme="dark"] .ex-tm-same{background:#14532d;color:#dcfce7}:root[data-theme="dark"] .ex-tm-diff{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .ex-progress{background:#25231f;border-color:#38342e}
:root[data-theme="dark"] .ex-progress th,:root[data-theme="dark"] .ex-progress td{border-color:#38342e}
:root[data-theme="dark"] .ex-progress thead th{background:#38342e;color:#f0ebe2}
:root[data-theme="dark"] .ex-pg-low{color:#fca5a5}
:root[data-theme="dark"] .ex-hit a{color:#fde68a}
:root[data-theme="dark"] .ex-badge,:root[data-theme="dark"] .ex-ok .ex-item-label{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-no .ex-item-label{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .ex-kicker,:root[data-theme="dark"] .ex-score,:root[data-theme="dark"] .ex-main .crumbs a,:root[data-theme="dark"] .ex-q-no a,:root[data-theme="dark"] .ex-chapter-list a{color:#a9bccd}
:root[data-theme="dark"] .ex-toolbar button,:root[data-theme="dark"] .ex-exam-bar button,:root[data-theme="dark"] .ex-actions button{background:transparent;color:#a9bccd;border-color:#a9bccd}
:root[data-theme="dark"] .ex-mode[aria-pressed="true"]{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .ex-bar{background:#a9bccd}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt[data-correct],:root[data-theme="dark"] body:not(.ex-quiz) .ex-opt[data-correct]{background:#12301d;border-color:#16a34a}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){background:#3a1a1a;border-color:#dc2626}
.ex-h2-sm{font-size:18px;margin:20px 0 6px}
.ex-refs{font-size:14px;line-height:1.9;padding-left:22px;margin:0 0 8px}
.ex-list{font-size:14px;line-height:1.9;padding-left:22px;margin:6px 0;list-style:disc}
.ex-list li::marker{color:var(--teal-deep)}
.ex-info-banner{display:grid;grid-template-columns:1fr auto;align-items:center;gap:2px 14px;margin:14px 0 22px;padding:12px 16px;border-radius:8px;background:var(--ac-soft);text-decoration:none;color:var(--ink)}
.ex-info-banner:hover{text-decoration:underline;text-underline-offset:3px}
.ex-info-banner-k{font-weight:700;color:var(--ac);font-size:14px;grid-column:1;grid-row:1}
.ex-info-banner-t{font-size:14px;color:var(--ink-2);grid-row:2}
.ex-info-banner-go{font-weight:700;color:var(--ac);grid-column:2;grid-row:1/3}
@media(min-width:640px){.ex-info-banner{grid-template-columns:auto 1fr auto}.ex-info-banner-t{grid-column:2;grid-row:1}.ex-info-banner-go{grid-column:3;grid-row:1}}
:root[data-theme="dark"] :is(.ex-info-banner-k,.ex-info-banner-go){color:#a9bccd}
.ex-main[data-exam-page="info"] :is(.ex-meta,.ex-lead,.ex-list) a{color:var(--teal-deep);text-decoration:underline;text-underline-offset:2px}
:root[data-theme="dark"] .ex-main[data-exam-page="info"] :is(.ex-meta,.ex-lead,.ex-list) a{color:#a9bccd}
.ex-cta{display:inline-flex;align-items:center;min-height:44px;box-sizing:border-box;border-radius:8px;padding:8px 18px;font-size:16px;line-height:1.4;background:var(--ac-fill);color:var(--on-ac);font-weight:600;text-decoration:none}
.ex-fieldset{border:1px solid var(--border);border-radius:8px;padding:10px 14px;margin:10px 0}
.ex-fieldset legend{font-weight:700;font-size:14px;padding:0 4px}
.ex-fieldset:disabled{opacity:.55}
.ex-mock-note{font-size:12px;color:var(--ink-2);line-height:1.7;margin:6px 0 2px}
.ex-mock-tag{font-size:12px;font-weight:700;border-radius:9999px;padding:1px 8px;background:#fef3c7;color:#854d0e}
.ex-mock-notice{background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;padding:10px 14px;margin:0 0 14px;font-size:14px;font-weight:600;color:#9a3412;line-height:1.7}
.ex-checks{display:flex;flex-wrap:wrap;gap:6px 14px}
.ex-check{font-size:14px;display:inline-flex;align-items:center;gap:4px;margin-right:12px}
.ex-chap-pick[hidden]{display:none}
.ex-chap-part{border-top:1px solid var(--border);padding:8px 0}
.ex-chap-part summary{cursor:pointer;font-size:14px;font-weight:600;line-height:1.6}
.ex-chap-list{display:grid;gap:8px;padding:8px 0 4px}
.ex-chap-list .ex-check{align-items:flex-start;gap:8px;line-height:1.5}
.ex-chap-list .ex-check input{margin-top:4px;flex:none}
.ex-chap-n{font-size:12px;font-weight:400;color:var(--ink-2)}
.ex-part-all{justify-self:start;font-size:14px;border:1px solid var(--border);border-radius:9999px;padding:4px 12px;background:transparent;color:inherit;cursor:pointer}
.ex-select{border:1px solid var(--border);border-radius:8px;padding:4px 8px;font-size:14px;background:#fff;color:inherit}
:root[data-theme="dark"] .ex-cta{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .ex-select{background:#25231f;border-color:#38342e}
.ex-layout{max-width:48rem;margin:0 auto;padding:3rem 1.25rem 4rem}
.ex-content{min-width:0}
.ex-toc-side{display:none}
/* Desktop: outline and text are one block under the page header (its 72rem and 2rem padding, less the 4px round the logo), text a step smaller
   (user decision 2026-12-28, D-53). */
@media (min-width:1100px){.ex-layout{max-width:72rem;padding-inline:2.25rem;display:grid;grid-template-columns:240px minmax(0,1fr);gap:40px}.ex-toc-side{display:block;position:sticky;top:84px;align-self:start;max-height:calc(100vh - 110px);overflow:auto}.ex-toc-mobile{display:none}.ex-toc.ex-toc-side{border:0;border-right:1px solid var(--border);border-radius:0;background:none;padding:0 16px 0 0}
.ex-content .ex-h1{font-size:30px}.ex-content :is(.ex-h2,.ex-note h2){font-size:20px}.ex-content .ex-h2.ex-h2-sm{font-size:18px}.ex-content h3{font-size:17px}.ex-content :is(.ex-note p,.ex-note li,.ex-stem,.ex-stmts,.ex-opt){font-size:15px;line-height:1.8}.ex-content .ex-note p.ex-cite{font-size:12px}.ex-content .ex-table{line-height:1.6}}
.ex-toc{border:1px solid var(--border);border-radius:8px;background:#fff;padding:10px 14px;margin-bottom:16px;font-size:14px}
.ex-toc summary{font-weight:700;cursor:pointer;padding:4px 0}
.ex-toc ol{margin:6px -6px 0;padding-left:0;line-height:1.45;list-style:none}
.ex-toc li{margin:0}
.ex-toc a{display:block;color:var(--muted);text-decoration:none;padding:3px 6px;border-radius:8px;overflow-wrap:break-word;scroll-margin:8px}
.ex-toc a:hover{background:var(--ac-soft)}
.ex-toc a:focus-visible{outline:2px solid var(--teal-deep);outline-offset:1px}
.ex-toc a[aria-current="location"]{background:var(--ac-soft);color:var(--ac);font-weight:600}
@media (max-width:1099px),(pointer:coarse){.ex-toc a{padding:7px 8px;min-height:32px;box-sizing:border-box}}
.ex-toc-qs{font-weight:700;margin-top:4px;border-top:1px solid var(--line);padding-top:4px}
.ex-note ul{list-style:disc;padding-left:22px}
.ex-note li{margin:4px 0}
mark.ex-key{background:linear-gradient(transparent 42%,#fde9a8 42%);color:inherit;padding:0 1px}
.ex-qref{font-size:12px;margin-left:3px;vertical-align:super;white-space:nowrap;color:#854d0e;font-weight:600}
.ex-trap{border-left:4px solid #f87171;background:#fef2f2;border-radius:8px;padding:8px 12px;margin:10px 0;font-size:14px;line-height:1.8}
.ex-trap>strong:first-child{display:inline-block;background:#c62828;color:#fff;border-radius:8px;font-size:12px;padding:0 7px;margin-right:8px}
.ex-n{font-family:inherit;font-weight:700;color:var(--ac);white-space:nowrap}
.ex-n.ex-n-long{white-space:normal}
.ex-notes-tools{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:6px 0 14px;font-size:12px;color:var(--muted)}
.ex-legend{display:inline-flex;flex-wrap:wrap;gap:4px 16px;align-items:center}
.ex-legend-trap{border-left:3px solid #f87171;background:#fef2f2;padding:0 6px;border-radius:4px}
:root[data-theme="dark"] .ex-toc{background:#25231f;border-color:#38342e}
:root[data-theme="dark"] .ex-toc:is(.ex-toc-mobile,.ex-toc-side){background:none}
:root[data-theme="dark"] .ex-toc a{color:#a9bccd}
:root[data-theme="dark"] .ex-toc a:hover{background:rgba(169,188,205,.1)}
:root[data-theme="dark"] .ex-toc a[aria-current="location"]{background:rgba(169,188,205,.2);color:#f5f2ec}
:root[data-theme="dark"] mark.ex-key{background:linear-gradient(transparent 42%,rgba(234,179,8,.32) 42%)}
:root[data-theme="dark"] .ex-qref{color:#f2c14e}
:root[data-theme="dark"] .ex-trap,:root[data-theme="dark"] .ex-legend-trap{background:rgba(127,29,29,.3);border-left-color:#b45454;color:inherit}
:root[data-theme="dark"] .ex-trap>strong:first-child{background:#c24141;color:#fff}
:root[data-theme="dark"] .ex-n{color:#a9bccd}
.ex-note{scroll-margin-top:80px}
.ex-note:target{animation:ex-flash 2.6s ease-out 1}
@keyframes ex-flash{0%,35%{background:#fef3c7;box-shadow:0 0 0 8px #fef3c7}100%{background:transparent;box-shadow:0 0 0 8px transparent}}
:root[data-theme="dark"] .ex-note:target{animation-name:ex-flash-dark}
@keyframes ex-flash-dark{0%,35%{background:#332a14;box-shadow:0 0 0 8px #332a14}100%{background:transparent;box-shadow:0 0 0 8px transparent}}
@media (prefers-reduced-motion:reduce){.ex-note:target{animation:none}}
.ex-search{margin:20px 0 6px}
/* Every folded line looks the same: one size, one marker, a hairline between them. */
.ex-more-info{margin:0 0 12px}
:is(.ex-more-info,.ex-toc-mobile)>summary{display:flex;align-items:center;min-height:48px;padding:0;cursor:pointer;font-size:16px;font-weight:600;color:var(--ac);list-style:none}
:is(.ex-more-info,.ex-toc-mobile)>summary::after{content:"";flex:none;width:8px;height:8px;margin:-4px 6px 0 auto;border:solid var(--ac);border-width:0 2px 2px 0;transform:rotate(45deg)}:is(.ex-more-info,.ex-toc-mobile)[open]>summary::after{margin-top:4px;transform:rotate(225deg)}
:is(.ex-more-info,.ex-toc-mobile)>summary::-webkit-details-marker{display:none}
.ex-toc.ex-toc-mobile{margin:0;padding:0;border:0;border-radius:0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);background:none}.ex-meta+.ex-toc.ex-toc-mobile{margin-top:12px}
.ex-meta+.ex-more-info:has(~.ex-toc-mobile){margin:12px 0 0;border-top:1px solid var(--border)}
@media not print{@media(max-width:767px){.ex-links{margin:24px 0 0;padding:0;border:0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);border-radius:0}
.ex-links summary{display:flex;align-items:center;min-height:48px;list-style:none;color:var(--ac)}.ex-links summary::-webkit-details-marker{display:none}
.ex-links summary::after{content:"";flex:none;width:8px;height:8px;margin:-4px 6px 0 auto;border:solid var(--ac);border-width:0 2px 2px 0;transform:rotate(45deg)}.ex-links details[open]>summary::after{margin-top:4px;transform:rotate(225deg)}
.ex-links summary .ex-h2{font-family:inherit!important;font-size:16px;font-weight:600!important;color:inherit}}}
.ex-search[hidden],.ex-search-results[hidden],.ex-more-wrap[hidden],.ex-rank tr[hidden]{display:none}
.ex-search-label{display:block;font-weight:700;font-size:14px;margin:0 0 6px}
.ex-search-input{display:block;width:100%;box-sizing:border-box;border:1px solid var(--ink);border-radius:8px;min-height:52px;padding:12px 16px;font-size:16px;line-height:1.4;background:var(--surface,#fff);color:inherit}
.ex-search-input:focus{outline:2px solid var(--ac);outline-offset:2px}
.ex-search-hint{font-size:12px;color:var(--muted);margin:6px 0 0;line-height:1.7}
.ex-search-status{font-size:14px;color:var(--ink-2);margin:4px 0 0}
.ex-search-status:empty{display:none}
.ex-search-results{border:1px solid var(--border);border-radius:8px;background:#fff;margin-top:8px;max-height:min(62vh,560px);overflow:auto;overscroll-behavior:contain}
.ex-s-group+.ex-s-group{border-top:1px solid var(--line)}
.ex-s-ch{font-size:12px;font-weight:700;color:var(--ac);padding:8px 14px 2px;margin:0}
.ex-s-opt{display:block;position:relative;padding:6px 14px 7px;text-decoration:none;color:inherit;font-size:14px;line-height:1.6}
.ex-s-opt:hover,.ex-s-opt[aria-selected="true"]{background:#f5f2ec}
.ex-s-opt[aria-selected="true"]{box-shadow:inset 3px 0 0 var(--ac)}
.ex-s-sec{font-weight:600;color:var(--teal-deep)}
.ex-s-hit{display:block;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.ex-s-more{font-size:12px;color:var(--muted);padding:0 14px 8px;margin:0}
.ex-more-wrap{display:flex;flex-direction:column;align-items:center;gap:6px;margin:8px 0 16px}
.ex-more-count{font-size:12px;color:var(--muted)}
.ex-more{flex:none;white-space:nowrap;border:1px solid var(--ac);border-radius:9999px;padding:6px 20px;font-size:14px;font-weight:600;background:#fff;color:var(--ac);cursor:pointer}
.ex-hub-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 32px;margin:22px 0 6px;border-top:1px solid var(--border)}
.sl-summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0 6px}
.sl-summary p{margin:0;border:1px solid var(--line);border-radius:8px;padding:10px 14px;background:var(--ac-soft)}
.sl-summary b{display:block;font-size:22px;color:var(--ac)}
.sl-summary span{font-size:12px;color:var(--ink-2)}
.sl-notes{font-size:14px;line-height:1.8}
.sl-tools{margin:20px 0 6px}
.sl-tools[hidden],.sl-filter[hidden],.sl-empty[hidden],.sl-table tr[hidden],.sl-ch[hidden]{display:none}
.sl-status{font-size:14px;color:var(--ink-2);margin:4px 0 0}
.sl-status:empty{display:none}
.sl-table th[scope="row"]{font-weight:600}
.sl-dx th[scope="row"]{width:auto}
.sl-dx td.ex-num{width:5.5em}
.sl-h2 .ex-count{margin-left:8px;font-weight:400}
@media (max-width:639px){.sl-dx thead,.sl-list thead{display:none}.sl-dx,.sl-list{border:0}.sl-dx tr,.sl-list tr{display:block;border:1px solid var(--border);border-width:1px 0 0;padding:8px 0}.sl-dx th,.sl-dx td,.sl-list th,.sl-list td{display:block;border:0;padding:2px 6px;width:auto;min-width:0}.sl-dx td:nth-child(2)::before{content:"考過 "}.sl-dx td:nth-child(2)::after{content:" 年"}.sl-dx td.ex-num{width:auto;text-align:left;font-size:12px;color:var(--ink-2)}.sl-list td:nth-child(2)::before{content:"玻片題 ";font-size:12px;color:var(--muted)}.sl-list td:nth-child(3)::before{content:"照片題 ";font-size:12px;color:var(--muted)}.sl-dx th[scope="row"],.sl-list th[scope="row"]{width:auto;background:none}.sl-dx .sl-card-row>td{padding:10px 8px}.sl-card-row .sl-card-f,.sl-quiz .sl-card-f{grid-template-columns:1fr}}
:root[data-theme="dark"] .sl-dx tr,:root[data-theme="dark"] .sl-list tr{border-color:#38342e}
.sl-sub{display:block;font-size:12px;font-weight:400;color:var(--muted);margin-top:2px}
.sl-hit{display:inline-block;white-space:nowrap;font-size:12px;line-height:1.5;padding:0 7px;margin:1px 4px 1px 0;border-radius:9999px;background:#eef1f4;color:#2f4358;font-variant-numeric:tabular-nums}
.sl-item{display:block;font-size:12px}
.sl-off{font-size:12px;color:var(--muted)}
.sl-list td:not(:first-child){min-width:7em}
.sl-filter{display:inline-flex;margin:4px 0 8px}
.sl-sort{display:inline-flex;margin:0 0 8px}
.sl-about{margin:8px 0 14px;border:1px solid var(--line);border-radius:8px;padding:6px 12px}
.sl-about>summary{cursor:pointer;font-weight:600;color:var(--ac)}
.sl-about .sl-notes{margin:8px 0 2px}
.sl-tabs{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 10px}
.sl-tabs[hidden]{display:none}
.sl-tabs button{font:inherit;font-size:14px;font-weight:600;padding:6px 14px;border:1px solid var(--ac);border-radius:9999px;background:#fff;color:var(--ac);cursor:pointer}
.sl-tabs button span{margin-left:6px;font-weight:500;opacity:.75}
.sl-tabs button[aria-selected="true"]{background:var(--ac-fill);color:var(--on-ac)}
.sl-hy{display:inline-flex;gap:6px;align-items:center;margin:6px 0 0;font-size:14px}
.sl-zh{margin-left:6px;font-weight:500;color:var(--ink-2);font-size:14px}
.sl-dx .sl-card-btn,.sl-dx .sl-rec-btn{float:right;margin:0 0 0 8px}
.sl-rec-btn{font:inherit;font-size:12px;font-weight:600;line-height:1.4;padding:3px 12px;border:1px solid var(--line);border-radius:9999px;background:transparent;color:var(--ink-2);cursor:pointer}
.sl-rec-btn[hidden]{display:none}
.sl-rec-btn[aria-expanded="true"]{background:var(--line)}
.sl-more{display:block;clear:both;margin-top:4px;font-weight:400;font-size:14px}
.sl-k{display:inline-block;font-size:12px;color:var(--muted);margin:2px 6px 0 0}
.sl-k~.sl-k{margin-left:6px}
.sl-js .sl-more{display:none}
.sl-js tr.sl-open .sl-more{display:block}
.sl-grp-t{font-weight:700}
.sl-grp-btn{all:unset;cursor:pointer;display:flex;align-items:baseline;gap:6px;width:100%;padding:6px 0}
.sl-grp-btn::before{content:"▾";font-size:12px}
.sl-grp-btn[aria-expanded="false"]::before{content:"▸"}
.sl-grp-btn:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.sl-dx tr.sl-folded{display:none}
.sl-sort[hidden]{display:none}
.sl-grp>th{background:var(--ac-soft);color:var(--ac);font-size:14px;font-weight:700;padding:7px 10px;text-align:left}
.sl-grp .ex-count{margin-left:8px;font-weight:600}
.sl-card-btn{display:block;margin:6px 0 0;font:inherit;font-size:12px;font-weight:600;line-height:1.4;padding:3px 12px;border:1px solid var(--ac);border-radius:9999px;background:#fff;color:var(--ac);cursor:pointer}
.sl-card-btn[aria-expanded="true"]{background:var(--ac-fill);color:var(--on-ac)}
.sl-card-btn[hidden]{display:none}
.sl-card-row>td{background:var(--ac-soft);padding:12px 14px}
.sl-card-h{margin:0 0 4px;font-weight:700;font-size:14px}
.sl-card-h span{font-weight:600;color:var(--ink-2);margin-left:4px}
.sl-card-f{display:grid;grid-template-columns:7.5em 1fr;gap:2px 12px;border-top:1px solid var(--line);padding:6px 0}
.sl-card-f h4,.sl-card-f h3{margin:0;font-size:14px;color:var(--ac)}
.sl-card-f ul{margin:0;padding-left:1.1em}
.sl-card-f li{margin:0 0 2px}
.sl-ref{font-size:12px;color:var(--muted);white-space:nowrap}
.sl-card-foot{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;border-top:1px solid var(--line);margin:0;padding-top:6px;font-size:12px}
.sl-card-src{color:var(--muted)}
.sl-card-err{margin:0;color:#9a3412;font-size:14px}
.sl-xref{color:inherit;text-decoration:underline;text-decoration-color:var(--ac);text-underline-offset:2px}
.sl-backref{margin:4px 0 0;font-size:12px;color:var(--ink-2)}
@media (min-width:640px){.sl-card-f>.sl-backref{grid-column:2}}
.sl-quiz [hidden]{display:none}
.sl-card-row{scroll-margin-top:80px}
.sl-dx tr[data-s]{scroll-margin-top:80px}
.sl-tools.sl-off,.sl-empty.sl-off{display:none}
.sl-quiz-opts{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin:8px 0}
.sl-quiz-start,.sl-quiz-bar button{font:inherit;font-size:14px;font-weight:600;padding:6px 16px;border:1px solid var(--ac);border-radius:9999px;background:#fff;color:var(--ac);cursor:pointer}
.sl-quiz-start,.sl-quiz-reveal{background:var(--ac-fill);color:var(--on-ac)}
.sl-quiz-bar button[hidden]{display:none}
.sl-quiz-status{margin:6px 0;font-size:14px;color:var(--ink-2)}
.sl-quiz-q{border:1px solid var(--line);border-radius:8px;padding:8px 14px 12px;background:var(--ac-soft)}
.sl-quiz-ans{border-top:2px solid var(--ac);margin-top:6px;padding-top:8px}
.sl-quiz-ans:focus{outline:none}
.sl-quiz-name{font-size:18px}
.sl-quiz-meta{margin:2px 0 0;font-size:14px}
.sl-quiz-bar{margin-top:10px}
.sl-pat-nav{display:flex;flex-wrap:wrap;gap:6px 8px;list-style:none;margin:10px 0 4px;padding:0}
.sl-pat-nav li{margin:0;border:1px solid var(--line);border-radius:9999px;padding:2px 10px;font-size:14px}
.sl-pat-nav a{color:var(--ac);font-weight:600;text-decoration:none}
.sl-pat-nav .ex-count{margin-left:2px}
.sl-pat-sec h3.sl-pat-h3{font-family:inherit;font-size:18px;margin:30px 0 6px;scroll-margin-top:80px}
.sl-pat-h3 .ex-count{margin-left:8px}
.sl-pat-def{margin:0 0 8px;padding:6px 12px;border-radius:8px;background:var(--ac-soft);font-size:14px}
.sl-pat,.sl-cmp{font-size:14px}
.sl-pat th,.sl-pat td,.sl-cmp th,.sl-cmp td{vertical-align:top;text-align:left}
.sl-pat th[scope="row"]{width:13em}
.sl-pat th[scope="row"] .sl-zh{display:block;font-weight:400}
.sl-cmp{min-width:44em}
.sl-cmp th[scope="row"]{width:7.5em;min-width:7.5em;position:sticky;left:0;z-index:1}
.sl-cmp thead th:first-child{position:sticky;left:0;z-index:2}
.sl-none{color:var(--muted)}
@media (max-width:639px){.sl-pat thead{display:none}.sl-pat,.sl-pat tbody,.sl-pat tr,.sl-pat th,.sl-pat td{display:block;width:auto}.sl-pat{border:0}.sl-pat tr{border-top:1px solid var(--line);padding:8px 0}.sl-pat th[scope="row"],.sl-pat td{border:0;padding:2px 4px;width:auto;background:none}.sl-pat td:nth-child(2)::before{content:"為什麼算：";font-weight:700;color:var(--ac)}.sl-pat td:nth-child(3)::before{content:"怎麼分：";font-weight:700;color:var(--ac)}.sl-cmp th[scope="row"]{width:4.6em;min-width:4.6em;padding:6px 5px;font-size:12px}.sl-cmp{min-width:40em}}
:root[data-theme="dark"] .sl-pat-nav a,:root[data-theme="dark"] .sl-pat td::before{color:#a9bccd}
:root[data-theme="dark"] .sl-pat-nav li{border-color:#38342e}
:root[data-theme="dark"] .sl-pat-def{background:rgba(169,188,205,.08)}
:root[data-theme="dark"] .sl-xref{text-decoration-color:#a9bccd}
:root[data-theme="dark"] .sl-quiz-q{border-color:#38342e;background:rgba(169,188,205,.06)}
:root[data-theme="dark"] .sl-quiz-ans{border-color:#a9bccd}
:root[data-theme="dark"] .sl-quiz-start,:root[data-theme="dark"] .sl-quiz-bar button{background:transparent;border-color:#a9bccd;color:#a9bccd}
:root[data-theme="dark"] .sl-quiz-start,:root[data-theme="dark"] .sl-quiz-reveal{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .sl-summary p{border-color:#38342e}
:root[data-theme="dark"] .sl-summary b{color:#a9bccd}
:root[data-theme="dark"] .sl-hit{background:#38342e;color:#e8e1d6}
:root[data-theme="dark"] .sl-card-btn{background:transparent;border-color:#a9bccd;color:#a9bccd}
:root[data-theme="dark"] .sl-card-btn[aria-expanded="true"]{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .sl-card-row>td{background:rgba(169,188,205,.06)}
:root[data-theme="dark"] .sl-card-f,:root[data-theme="dark"] .sl-card-foot{border-color:#38342e}
:root[data-theme="dark"] .sl-card-f h4,:root[data-theme="dark"] .sl-card-f h3{color:#a9bccd}
:root[data-theme="dark"] .sl-card-err{color:#fdba74}
:root[data-theme="dark"] .sl-grp>th{background:rgba(169,188,205,.1);color:#a9bccd}
:root[data-theme="dark"] .sl-tabs button{background:transparent;border-color:#a9bccd;color:#a9bccd}
:root[data-theme="dark"] .sl-tabs button[aria-selected="true"]{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .sl-about{border-color:#38342e}
:root[data-theme="dark"] .sl-about>summary{color:#a9bccd}
:root[data-theme="dark"] .sl-rec-btn{border-color:#38342e;color:#c9c0b3}
:root[data-theme="dark"] .sl-rec-btn[aria-expanded="true"]{background:#38342e}
.ex-hub-card{display:flex;flex-direction:column;border-bottom:1px solid var(--border);padding:18px 0}
.ex-hub-card .ex-h2{font-size:18px;margin:0 0 4px}
.ex-hub-card .ex-meta:last-child{margin-top:auto;padding-top:6px}
:root[data-theme="dark"] .ex-search-input{background:#25231f;border-color:#a9bccd}
:root[data-theme="dark"] .ex-search-input:focus{outline-color:#a9bccd}
:root[data-theme="dark"] .ex-search-results{background:#25231f;border-color:#38342e}
:root[data-theme="dark"] .ex-s-group+.ex-s-group{border-color:#38342e}
:root[data-theme="dark"] .ex-s-ch,:root[data-theme="dark"] .ex-s-sec{color:#a9bccd}
:root[data-theme="dark"] .ex-s-opt:hover,:root[data-theme="dark"] .ex-s-opt[aria-selected="true"]{background:#38342e}
:root[data-theme="dark"] .ex-s-opt[aria-selected="true"]{box-shadow:inset 3px 0 0 #a9bccd}
:root[data-theme="dark"] .ex-more{background:transparent;color:#a9bccd;border-color:#a9bccd}
.ex-q{scroll-margin-top:80px}
.ex-answer-bar{display:none;flex-wrap:wrap;align-items:center;gap:8px;margin:2px 0 14px;padding:8px 12px;border:1px dashed var(--border);border-radius:8px;font-size:14px}
body.ex-quiz .ex-answer-bar:not([hidden]){display:flex}
.ex-answer-count{font-weight:700;color:var(--ac);margin-right:4px}
.ex-answer-bar button{border:1px solid var(--ac);border-radius:9999px;padding:4px 12px;font-size:12px;font-weight:600;background:#fff;color:var(--ac);cursor:pointer}
.ex-answer-bar button[aria-pressed="true"]{background:var(--ac-fill);color:var(--on-ac)}
.ex-answer-bar button:disabled{opacity:.45;cursor:default}
body.ex-quiz .ex-q.ex-hide{display:none}
.ex-resume{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:40;display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;width:max-content;max-width:calc(100% - 32px);box-sizing:border-box;background:#2d333a;color:#fff;border-radius:8px;padding:8px 8px 8px 14px;font-size:14px;line-height:1.5;box-shadow:0 6px 20px rgba(0,0,0,.18)}
.ex-resume button{border:0;background:transparent;color:#fde9a8;font:inherit;font-weight:700;cursor:pointer;padding:4px 6px;text-decoration:underline;text-underline-offset:2px}
.ex-resume .ex-resume-close{text-decoration:none;font-size:18px;line-height:1;color:#fff}
@media (max-width:767px){.ex-resume{left:16px;right:72px;transform:none;width:auto;max-width:none}body.dn-has-sticky-cta .ex-resume{bottom:70px}}
:root[data-theme="dark"] .ex-answer-count{color:#a9bccd}
:root[data-theme="dark"] .ex-answer-bar{border-color:#38342e}
:root[data-theme="dark"] .ex-answer-bar button{background:transparent;color:#a9bccd;border-color:#a9bccd}
:root[data-theme="dark"] .ex-answer-bar button[aria-pressed="true"]{background:#a9bccd;color:#1a1816}
:root[data-theme="dark"] .ex-resume{background:#e8e2d6;color:#1a1816}
:root[data-theme="dark"] .ex-resume button{color:#46607a}
:root[data-theme="dark"] .ex-resume .ex-resume-close{color:#1a1816}
.ex-resume.ex-resume-up{bottom:72px}
@media (max-width:767px){body.dn-has-sticky-cta .ex-resume.ex-resume-up{bottom:124px}}
.ex-continue{border:1px solid var(--line);border-radius:8px;padding:2px 18px 14px;margin:16px 0 0;background:var(--ac-soft)}
.ex-continue[hidden]{display:none}
.ex-continue .ex-h2{margin:12px 0 8px}
.ex-continue-main{margin:0;font-size:16px;line-height:1.6;font-weight:700;overflow-wrap:anywhere}
.ex-continue-sub{margin:2px 0 0;font-size:14px;line-height:1.7;color:var(--muted)}
.ex-continue-go{margin:10px 0 0}
.ex-continue-more{margin:10px 0 0;font-size:14px;line-height:1.8;color:var(--ink-2)}
.ex-continue-more a{display:block;padding:4px 0;color:var(--teal-deep);text-underline-offset:2px;overflow-wrap:anywhere}
:root[data-theme="dark"] .ex-continue{background:rgba(169,188,205,.07)}
:root[data-theme="dark"] .ex-continue-more a{color:#a9bccd}
.ex-reading{display:flex;flex-wrap:wrap;align-items:center;gap:2px 10px;margin:0 0 10px;padding:6px 12px;border-radius:8px;background:var(--ac-soft);font-size:14px;line-height:1.7}
.ex-reading[hidden]{display:none}
.ex-reading-reset{border:0;background:transparent;color:var(--teal-deep);font:inherit;cursor:pointer;padding:2px 4px;text-decoration:underline;text-underline-offset:2px}
:root[data-theme="dark"] .ex-reading{background:rgba(169,188,205,.09)}
:root[data-theme="dark"] .ex-reading-reset{color:#a9bccd}
.ex-progress .ex-pg-reading{white-space:normal;min-width:92px}
.ex-rd{display:inline-flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:2px 5px}
@media (max-width:767px){.ex-progress tbody th{max-width:190px}}
.ex-rd-meter{display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
.ex-rd-badge{font-size:12px;font-weight:700;color:#14532d;background:#dcfce7;border-radius:9999px;padding:0 6px;white-space:nowrap}
.ex-rd-bar{display:inline-block;width:40px;max-width:48px;height:6px;border-radius:9999px;background:#e0dbd1;overflow:hidden;vertical-align:middle}
.ex-rd-fill{display:block;height:100%;background:var(--ac-fill)}
.ex-rd-pct{font-size:12px;white-space:nowrap}
.ex-rank .ex-rd-badge{display:inline-block;margin-left:6px;vertical-align:1px}
:root[data-theme="dark"] .ex-rd-badge{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-rd-bar{background:#38342e}
:root[data-theme="dark"] .ex-rd-fill{background:#a9bccd}
.cx-rule{font-size:12px;line-height:1.75;color:var(--ink-2);background:#f5f2ec;border-radius:8px;padding:6px 10px;margin:8px 0 12px}
.cx-list{list-style:none;padding:0;margin:10px 0}
.cx-list>li{content-visibility:auto;contain-intrinsic-size:auto 56px;scroll-margin-top:80px}
.cx-list>li[hidden],.cx-tools[hidden],.cx-empty[hidden]{display:none}
.cx-list details{border:1px solid var(--border);border-radius:8px;background:#fff;margin:8px 0}
.cx-list summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;padding:10px 38px 10px 14px;position:relative}
.cx-list summary::-webkit-details-marker{display:none}
.cx-list summary::before{content:"";position:absolute;right:16px;top:17px;width:8px;height:8px;border:solid var(--ac);border-width:0 2px 2px 0;transform:rotate(45deg);transition:transform .15s}
.cx-list details[open]>summary::before{top:22px;transform:rotate(225deg)}
.cx-list details[open]>summary{border-bottom:1px dashed var(--border)}
.cx-list details>div{padding:2px 14px 12px}
.cx-name{flex:1 1 18em;min-width:0;font-weight:700;font-size:14px;line-height:1.65;overflow-wrap:anywhere}
.cx-name small{display:block;font-weight:500;font-size:12px;line-height:1.5;color:var(--muted);margin-top:1px}
.cx-meta{display:inline-flex;flex-wrap:wrap;align-items:center;gap:4px 6px;font-size:12px;color:var(--muted)}
.cx-meta b,.cx-meta i,.cx-meta em{font-style:normal;font-weight:700;border-radius:9999px;padding:1px 8px;white-space:nowrap}
.cx-meta b{background:#eef1f4;color:var(--ac)}
.cx-meta i{background:#f5f2ec;color:var(--ac)}
.cx-meta em{background:#fee2e2;color:#991b1b}
.cx-meta span{white-space:nowrap}
.cx-h{font-size:12px;font-weight:700;color:var(--ac);margin:10px 0 4px}
.cx-how,.cx-traps{list-style:none;padding:0;margin:0}
.cx-how li{font-size:14px;line-height:1.75;padding:6px 0;border-bottom:1px solid var(--line)}
.cx-how a{font-weight:700;color:var(--teal-deep);margin-right:6px;white-space:nowrap}
.cx-how b{display:inline-block;font-size:12px;border:1px solid var(--border);border-radius:8px;padding:0 6px;margin-right:6px;line-height:1.6}
.cx-how em{display:inline-block;font-style:normal;font-size:12px;font-weight:700;border-radius:8px;padding:0 6px;margin-right:6px;line-height:1.7;background:#fee2e2;color:#991b1b}
.cx-how em.cx-flag{background:#fef3c7;color:#854d0e}
.cx-how span{display:block;overflow-wrap:anywhere}
.cx-traps li{border-left:3px solid #f87171;background:#fef2f2;border-radius:8px;padding:5px 10px;margin:5px 0;font-size:14px;line-height:1.75;overflow-wrap:anywhere}
.cx-traps b{color:#991b1b;white-space:nowrap;margin-left:8px}
.cx-chs{font-size:12px;color:var(--ink-2);margin:10px 0 0;line-height:1.8}
.cx-chs a{color:var(--teal-deep)}
.cx-also{border:1px solid var(--border);border-radius:8px;background:#fff;padding:8px 14px;margin:10px 0}
.cx-also summary{cursor:pointer;font-weight:700;font-size:14px;padding:4px 0}
.cx-also ul{list-style:none;padding:0;margin:6px 0 0}
.cx-also li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:5px 0;border-top:1px solid var(--line);font-size:14px}
.cx-also a{flex:1 1 16em;min-width:0;color:var(--teal-deep);text-decoration:none}
.cx-also .cx-name{font-size:14px}
.cx-links{list-style:none;padding:0;margin:8px 0}
.cx-links li{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:6px 0;border-top:1px solid var(--line);font-size:14px}
.cx-links a{flex:1 1 16em;min-width:0;color:var(--teal-deep);text-decoration:none}
.cx-links .cx-name{font-size:14px}
.cx-links[hidden]{display:none}
.cx-parts a{font-weight:700}
.cx-pager a{color:var(--teal-deep);font-weight:600}
.cx-tools{margin:16px 0 8px}
.cx-filters{display:flex;flex-wrap:wrap;gap:6px 4px;margin:10px 0 0}
.cx-filters .ex-select{max-width:min(100%,22rem)}
.cx-filters .ex-check{flex-wrap:wrap;max-width:100%}
.cx-status{font-size:14px;color:var(--ink-2);margin:8px 0 0}
.cx-status:empty{display:none}
.ex-toc-cx{font-weight:700;margin-top:4px;border-top:1px solid var(--line);padding-top:4px}
.ex-toc-cx+:is(.ex-toc-cx,.ex-toc-qs){margin-top:0;border-top:0;padding-top:0}
:root[data-theme="dark"] .cx-rule{background:#25231f;color:#dcd7cc}
:root[data-theme="dark"] .cx-list details,:root[data-theme="dark"] .cx-also{background:#25231f;border-color:#38342e}
:root[data-theme="dark"] .cx-list details[open]>summary,:root[data-theme="dark"] .cx-how li,:root[data-theme="dark"] .cx-also li,:root[data-theme="dark"] .cx-how b{border-color:#38342e}
:root[data-theme="dark"] .cx-chs{color:#c9c3b8}
:root[data-theme="dark"] .cx-name small{color:#a8a094}
:root[data-theme="dark"] .cx-meta b{background:#26303a;color:#b9cbdb}
:root[data-theme="dark"] .cx-meta i{background:#38342e;color:#cfdbe6}
:root[data-theme="dark"] .cx-meta em,:root[data-theme="dark"] .cx-how em{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .cx-how em.cx-flag{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .cx-h{color:#b9cbdb}
:root[data-theme="dark"] .cx-how a,:root[data-theme="dark"] .cx-chs a,:root[data-theme="dark"] .cx-also a,:root[data-theme="dark"] .cx-links a,:root[data-theme="dark"] .cx-pager a{color:#a9bccd}
:root[data-theme="dark"] .cx-links li{border-color:#38342e}
:root[data-theme="dark"] .ex-h1-zh{color:#c9c3b8}
:root[data-theme="dark"] .cx-traps li{background:rgba(127,29,29,.3);border-left-color:#b45454}
:root[data-theme="dark"] .cx-traps b{color:#fca5a5}
.ex-pg-read{width:24px;height:24px;margin:0;accent-color:var(--ac-fill)}
.ex-progress tbody th a,.ex-rank td a,.ex-q-no a,.cx-how a,.ex-chapter-list a{display:inline-block;min-height:24px;line-height:24px}
.ex-progress tbody th a,.ex-rank td a{line-height:1.6;padding:2px 0}
a.ex-chip{display:inline-flex;align-items:center;min-height:24px;box-sizing:border-box}
.ex-reading-reset,.ex-answer-bar button,.sl-card-btn,.sl-rec-btn{min-height:28px}
</style>
"""


PREVIEW_CSS = ROOT / "admin" / "exam-preview.css"

# The admin exam editor previews a note fragment in a script-less sandboxed
# iframe. The pages get their variables and body font from the site shell, which
# the preview does not load, so the values it needs are repeated here (copied
# from notes.html; the exam CSS uses only these variables).
PREVIEW_BASE = """/* Generated by _gen_exam.py from EXAM_STYLE: do not edit. Used only by the admin
   exam editor's note preview (admin/exam-editor.js). */
:root{--ink:#262523;--ink-2:#4d4a45;--line:#e0dbd1;--border:#e0dbd1;--muted:#6b675f;--teal-deep:#46607a;--ac:#46607a;--ac-fill:#46607a;--on-ac:#fff;--ac-soft:#f5f2ec}
html{-webkit-text-size-adjust:100%}
body{margin:0;padding:16px 20px 32px;background:#fff;color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang TC','Microsoft JhengHei','Noto Sans TC',sans-serif;font-size:15px;line-height:1.7}
.ex-main{max-width:60rem;overflow-wrap:anywhere}
.ex-main table{display:block;overflow-x:auto}
mark[data-q]{background:linear-gradient(transparent 42%,#fde9a8 42%);color:inherit;padding:0 1px}
mark[data-q]::after{content:attr(data-q);font-size:12px;margin-left:2px;vertical-align:super;white-space:nowrap;color:#854d0e;font-weight:600}
"""


def preview_css() -> str:
    match = re.fullmatch(r"<style data-exam-style>\n(.*)</style>\n", EXAM_STYLE, re.S)
    if not match:
        raise SystemExit("EXAM_STYLE is no longer a single <style data-exam-style> block")
    return PREVIEW_BASE + match.group(1)


CANONICAL_TAG_RE = re.compile(r'<link rel="canonical" href="[^"]*" />')


def add_versions(files: dict[str, str], translated: dict[str, dict[str, str]]) -> None:
    """The other languages of each exam page, for the language menu and the remembered choice.

    D-44: search engines list only the zh-Hant exam pages, so these are not
    rel="alternate" hreflang annotations (Google drops those that name a noindex page)
    but rel="dn-version" links, which only DN.alternatePath and LANG_PREF_SCRIPT read.
    A translated page with records still pending is left out and carries none itself.
    Pages without a translated version carry none. The links go right after the
    canonical link. `translated` is {language: {file name: content}}."""
    from _gen_en_pages import hreflang_cluster

    for name, zh_html in files.items():
        if not name.endswith(".html") or not any(name in pages for pages in translated.values()):
            continue
        zh_route = "/exam" if name == "index.html" else "/exam/" + name[:-len(".html")]
        listed = [lang for lang, pages in translated.items() if name in pages and not is_pending(pages[name])]
        routes = {lang: f"/{lang}{zh_route}" for lang in listed}
        cluster = hreflang_cluster(zh_route, routes.get("en"), ko_canonical_path=routes.get("ko"),
                                   ja_canonical_path=routes.get("ja"))
        links = "\n".join(line.replace('rel="alternate"', 'rel="dn-version"') for line in cluster.split("\n")
                          if not re.search(r'hreflang="(?:x-default|zh-Hant-TW)"', line))
        for target, html in [(files, zh_html), *((translated[lang], translated[lang][name]) for lang in listed)]:
            out, n = CANONICAL_TAG_RE.subn(lambda m: m.group(0) + "\n" + links, html, count=1)
            if n != 1:
                raise SystemExit(f"exam page {name} has no canonical link")
            target[name] = out


def is_pending(html: str) -> bool:
    return bool(re.search(r"<html\b[^>]*" + PENDING_ATTR, html))


def pending_summary() -> dict:
    """{unit: count} of the records the last translated build left pending."""
    pending = {unit: len(keys) for unit, keys in EN_PENDING.items() if keys and not unit.startswith("notes/")}
    note_units = [keys for unit, keys in EN_PENDING.items() if keys and unit.startswith("notes/")]
    if note_units:
        pending["notes"] = f"{sum(map(len, note_units))} sections in {len(note_units)} chapters"
    return pending


def main(argv: list[str] | None = None) -> int:
    import argparse

    from _inject_heading_font import inject as heading_font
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
    # The translated builds run after the zh one and reuse its page dates and share cards.
    translated: dict[str, dict[str, str]] = {}
    pending: dict[str, dict] = {}
    try:
        for lang in TRANSLATIONS:
            LANG[0] = lang
            TR_MISSING.clear()
            translated[lang] = {name: site_links(content) if name.endswith(".html") else content
                                for name, content in build(args.content_date).items()}
            pending[lang] = pending_summary()
            if TR_MISSING:
                raise SystemExit(f"{len(TR_MISSING)} exam strings have no {lang} text (give T()/TR() one): "
                                 + "; ".join(sorted(TR_MISSING)[:10]))
    finally:
        LANG[0] = "zh"
    add_versions(files, translated)
    # The shell carries the font link of notes.html; each page asks for its own characters.
    for pages in (files, *translated.values()):
        pages.update({name: heading_font(content) for name, content in pages.items() if name.endswith(".html")})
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
    outputs_by_root = ((OUT, files), *((ROOT / lang / "exam", pages) for lang, pages in translated.items()))
    for root, outputs in outputs_by_root:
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
        unexpected = [p.relative_to(ROOT).as_posix() for root, outputs in outputs_by_root[1:] if root.exists()
                      for p in root.glob("*") if p.is_file() and p.name not in outputs]
        if stale or unexpected:
            print(f"exam pages out of date: {(stale + unexpected)[:5]} (run python _gen_exam.py)")
            return 1
        return 0
    for root, outputs in outputs_by_root:
        for path in root.iterdir():
            if path.is_file() and path.name not in outputs and not (root == OUT and path.name == "exam.js"):
                path.unlink()
    print(f"wrote {len(files)} exam files, " + ", ".join(f"{len(pages)} {lang}" for lang, pages in translated.items())
          + "".join(f"; {lang} pending: {left} (python _exam_en.py --lang {lang} report --list)"
                    for lang, left in pending.items() if left))
    return 0


if __name__ == "__main__":
    sys.exit(main())
