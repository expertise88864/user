#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Korean and Japanese site pages: the root pages and the blog (DECISIONS D-29, D-30).

Every function takes the target language (lang='ko' unless given); what is said of
Korean below holds for Japanese with /ja, data/ja/site/ and `--lang ja`.

The board-exam section has its own build (/ko/exam/**, /ja/exam/**, _gen_exam.py,
D-28, D-30). This module covers everything else the zh-Hans mirror covers: the
public root pages and every published blog/*.html page.

zh route            Korean route        output file
/                   /ko                 ko/index.html
/about              /ko/about           ko/about.html
/blog               /ko/blog            ko/blog/index.html
/blog/<slug>        /ko/blog/<slug>     ko/blog/<slug>.html

Translations live in data/ko/site/ as plain {zh: ko} tables, one file per
page plus common.json for strings that appear on two or more pages (site
chrome, article titles in lists). A zh string is its own key, so editing the
Chinese source makes its Korean entry unused instead of silently wrong: the
page then shows the new Chinese text there until it is translated again
(`python _ko_site.py report` lists those).

A page gets a Korean version only once it is listed in data/ko/site/pages.json
(`python _ko_site.py publish <route>`, which requires every string of the page
to be translated). The list is the single source for has_ko_page(), so the
hreflang cluster, sitemap, links and the generator agree whatever order the
build runs them in.

Translation units:
  html  a run of text and inline markup between block boundaries, as an HTML
        fragment (Korean word order needs the whole sentence; the translator
        keeps every tag);
  attr  a human-facing attribute value (alt, title, aria-label, placeholder,
        label, meta content), HTML-escaped as in the page;
  json  a JSON-LD string value, decoded.

    python _ko_site.py report [--list]
    python _ko_site.py extract --routes /,/about --out batch.json [--limit N]
    python _ko_site.py merge batch.json out.json [--dry-run] [--partial]
    python _ko_site.py publish / /about ...
    python _ko_site.py --lang ja report ...      the same for Japanese
"""

from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from _hans_routes import ROOT, source_files, zh_route_for_file

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

DOMAIN = 'https://chendermatologist.com'
LANGS = ('ko', 'ja')
COMMON = 'common'

CJK_RE = re.compile(r'[㐀-鿿豈-﫿]')
TOKEN_RE = re.compile(
    r'<!--[\s\S]*?-->'
    r'|<script\b[^>]*>[\s\S]*?</script\s*>'
    r'|<style\b[^>]*>[\s\S]*?</style\s*>'
    # Quote-aware: some data-zh values hold markup (data-zh="…<span …>…").
    r'|<[A-Za-z!/][^<>"\']*(?:(?:"[^"]*"|\'[^\']*\')[^<>"\']*)*>',
    re.I,
)
ATTR_RE = re.compile(r'''([^\s=/>"']+)(\s*=\s*)("([^"]*)"|'([^']*)')''')
JSON_STRING_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
TAG_NAME_RE = re.compile(r'</?([A-Za-z][A-Za-z0-9-]*)')
# Inline elements stay inside a translation unit; any other tag ends it.
INLINE = {'a', 'abbr', 'b', 'bdi', 'bdo', 'br', 'cite', 'code', 'del', 'dfn', 'em', 'i',
          'img', 'ins', 'kbd', 'mark', 'q', 's', 'samp', 'small', 'span', 'strong', 'sub',
          'sup', 'u', 'var', 'wbr'}
VOID = {'br', 'img', 'wbr'}
TRANSLATE_ATTRS = {'alt', 'title', 'aria-label', 'aria-description', 'aria-roledescription',
                   'placeholder', 'label', 'content'}
# Bilingual pairs drive the zh/en runtime switch. A Korean page drops the
# text pairs (data-zh / data-en) and the English attribute variants; the
# Chinese attribute variants (data-zh-aria-label …) are translated instead,
# since the runtime copies them into the attribute for any non-English page.
LANG_PAIR_ATTR_RE = re.compile(r'\s(?:data-(?:zh|en)|data-en-[a-z-]+)\s*=\s*("[^"]*"|\'[^\']*\')', re.I)
LANG_SELECT_OPEN = '<select id="langToggle"'


def is_url_like(value: str) -> bool:
    return value.startswith(('http://', 'https://', '/', '#', 'mailto:', 'tel:', 'data:'))


def has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text))


def tag_name(token: str) -> str:
    m = TAG_NAME_RE.match(token)
    return m.group(1).lower() if m else ''


def key_of(text: str) -> str:
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:12]


# ── Routes ────────────────────────────────────────────────────────────────


def page_key(zh_route: str) -> str:
    return zh_route.strip('/').replace('/', '__') or 'index'


def ko_route_for(zh_route: str, lang: str = 'ko') -> str:
    return f'/{lang}' if zh_route == '/' else f'/{lang}{zh_route}'


def ko_file_for(zh_route: str, root: Path = ROOT, lang: str = 'ko') -> Path:
    if zh_route == '/':
        return root / lang / 'index.html'
    if zh_route == '/blog':
        return root / lang / 'blog' / 'index.html'
    return root / lang / (zh_route.strip('/') + '.html')


def clean_route(path: str) -> str:
    clean = path.split('?', 1)[0].split('#', 1)[0]
    if clean != '/' and clean.endswith('/'):
        clean = clean.rstrip('/')
    if clean.endswith('.html'):
        clean = clean[:-len('.html')]
        if clean.endswith('/index'):
            clean = clean[:-len('/index')] or '/'
        elif clean == '/index':
            clean = '/'
    return clean or '/'


def ja_fonts() -> str:
    """@font-face rules for Japanese pages: the Traditional Chinese families every stylesheet and
    script names show kanji and kana with the reader's Japanese system fonts instead (a TC font
    draws 、 and 。 in the middle of the line). Latin text keeps the next family in each stack."""
    sans = {400: ("Hiragino Sans W3", "HiraginoSans-W3", "Yu Gothic Medium", "Meiryo", "Noto Sans CJK JP", "Noto Sans JP"),
            700: ("Hiragino Sans W6", "HiraginoSans-W6", "Yu Gothic Bold", "Meiryo Bold", "Noto Sans CJK JP Bold",
                  "Noto Sans JP Bold")}
    serif = {400: ("Hiragino Mincho ProN W3", "HiraMinProN-W3", "Yu Mincho Regular", "Yu Mincho", "Noto Serif CJK JP", "Noto Serif JP",
                   "Yu Gothic Medium", "Meiryo"),
             700: ("Hiragino Mincho ProN W6", "HiraMinProN-W6", "Yu Mincho Demibold", "Noto Serif CJK JP Bold",
                   "Noto Serif JP Bold", "Yu Gothic Bold")}
    rules = []
    for families, faces in ((("Microsoft JhengHei", "PingFang TC", "Noto Sans TC"), sans), (("Noto Serif TC",), serif)):
        for family in families:
            for weight, names in faces.items():
                src = ",".join(f"local('{n}')" for n in names)
                rules.append(f"@font-face{{font-family:'{family}';font-weight:{weight};src:{src};"
                             "unicode-range:U+3000-30FF,U+3400-9FFF,U+F900-FAFF,U+FF00-FFEF}")
    return "\n".join(rules) + "\n"


def source_pages(root: Path = ROOT) -> dict[str, Path]:
    """The site pages: the zh-Hans mirror's pages without the exam section, which _gen_exam.py translates."""
    pages = {zh_route_for_file(p, root): p for p in source_files(root)}
    return {route: p for route, p in pages.items() if route != '/exam' and not route.startswith('/exam/')}


_PUBLISHED: dict[tuple[Path, str], frozenset[str]] = {}


def manifest_path(root: Path = ROOT, lang: str = 'ko') -> Path:
    return store_path('pages', root, lang)


def published_routes(root: Path = ROOT, lang: str = 'ko') -> frozenset[str]:
    if (root, lang) not in _PUBLISHED:
        manifest = manifest_path(root, lang)
        routes: list[str] = []
        if manifest.exists():
            routes = json.loads(manifest.read_text(encoding='utf-8')).get('published', [])
        available = set(source_pages(root))
        _PUBLISHED[root, lang] = frozenset(r for r in routes if r in available)
    return _PUBLISHED[root, lang]


def has_ko_page(zh_route: str, root: Path = ROOT, lang: str = 'ko') -> bool:
    return clean_route(zh_route) in published_routes(root, lang)


def ko_route_if_published(zh_route: str, root: Path = ROOT, lang: str = 'ko') -> str | None:
    route = clean_route(zh_route)
    return ko_route_for(route, lang) if route in published_routes(root, lang) else None


# ── Preparing a zh page ───────────────────────────────────────────────────


def strip_lang_pairs(tag: str) -> str:
    return LANG_PAIR_ATTR_RE.sub('', tag)


def remove_element(src: str, open_marker: str, name: str = 'div') -> str:
    """Remove the element whose opening tag starts with open_marker."""
    start = src.find(open_marker)
    if start < 0:
        return src
    depth = 0
    pattern = re.compile(r'<(/?)' + name + r'\b[^>]*>', re.I)
    for m in pattern.finditer(src, start):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return src[:start] + src[m.end():]
    raise ValueError(f'unbalanced <{name}> after {open_marker!r}')


# The physician reviewed the Chinese page, not its translation (D-33): the
# structured data of a translated page must not claim a review.
JSONLD_SCRIPT_RE = re.compile(r'<script\b[^>]*application/ld\+json', re.I)
REVIEW_CLAIM_RE = re.compile(r',\s*"(?:reviewedBy"\s*:\s*\{[^{}]*\}|lastReviewed"\s*:\s*"[^"]*")')


def drop_review_claims(script: str) -> str:
    script = REVIEW_CLAIM_RE.sub('', script)
    if '"reviewedBy"' in script or '"lastReviewed"' in script:
        raise ValueError('a review claim survived in the structured data')
    return script


# Menu link to the section that exists only in Traditional Chinese (D-36). Other links marked
# data-dn-zh-only stay: the pinned exam card points at this language's own exam area.
ZH_ONLY_SECTION_RE = re.compile(r'<a href="/cmuh"[^>]*>[^<]*</a>')


def prepare(src: str) -> str:
    """The zh page as a translated page starts from: no English prose block, no
    zh/en attribute pairs (outside scripts and styles), no link to /cmuh, no review
    claim in the structured data."""
    src = remove_element(ZH_ONLY_SECTION_RE.sub('', src), '<div id="proseEn"')
    if 'id="proseEn"' in src:
        raise ValueError('an English prose block survived; its opening tag must start with <div id="proseEn"')
    out: list[str] = []
    pos = 0
    for m in TOKEN_RE.finditer(src):
        out.append(src[pos:m.start()])
        token = m.group(0)
        if token.startswith('<') and not token.startswith(('<!--', '</')) and \
                tag_name(token) not in ('script', 'style'):
            token = strip_lang_pairs(token)
        elif JSONLD_SCRIPT_RE.match(token):
            token = drop_review_claims(token)
        out.append(token)
        pos = m.end()
    out.append(src[pos:])
    return ''.join(out)


# ── Walking translation units ─────────────────────────────────────────────


def balanced(tokens: list[str]) -> bool:
    stack: list[str] = []
    for t in tokens:
        if not t.startswith('<'):
            continue
        name = tag_name(t)
        if name in VOID or t.endswith('/>'):
            continue
        if t.startswith('</'):
            if not stack or stack.pop() != name:
                return False
        else:
            stack.append(name)
    return not stack


def translate_attrs(tag: str, fn) -> str:
    if not has_cjk(tag) or tag.startswith(('</', '<!')):
        return tag

    def patch(m: re.Match[str]) -> str:
        name = m.group(1).lower()
        if not (name in TRANSLATE_ATTRS or name.startswith('data-zh-')):
            return m.group(0)
        value = m.group(4) if m.group(4) is not None else m.group(5)
        if not has_cjk(value) or is_url_like(value):
            return m.group(0)
        quote = '"' if m.group(4) is not None else "'"
        return m.group(1) + m.group(2) + quote + fn('attr', value) + quote

    return ATTR_RE.sub(patch, tag)


# The physician's structured-data name is one form in every language
# (_audit_jsonld PHYSICIAN_NAMES, TD-72); pages show the translated name.
JSONLD_KEEP = {'陳翊嘉 醫師'}


def translate_jsonld(body: str, fn) -> str:
    def patch(m: re.Match[str]) -> str:
        value = m.group(1)
        if not has_cjk(value):
            return m.group(0)
        try:
            decoded = json.loads('"' + value + '"')
        except ValueError:
            return m.group(0)
        if is_url_like(decoded) or decoded in JSONLD_KEEP:
            return m.group(0)
        ko = fn('json', decoded)
        if ko == decoded:
            return m.group(0)
        return json.dumps(ko, ensure_ascii=False)

    return JSON_STRING_RE.sub(patch, body)


CSS_CONTENT_RE = re.compile(r"(?<=content:)(['\"])([^'\"]*)\1")
SEPARATOR_RE = re.compile(r'^[\s·•|/,、，;；:：\-–—]*$')


def top_level(tokens: list[str]) -> list[list[str]]:
    """Split a balanced run into its top-level items: text tokens and whole elements."""
    items: list[list[str]] = []
    depth = 0
    for t in tokens:
        if depth == 0:
            items.append([t])
        else:
            items[-1].append(t)
        if t.startswith('<'):
            name = tag_name(t)
            if name in VOID or t.endswith('/>'):
                continue
            depth += -1 if t.startswith('</') else 1
    return items


def is_text(item: list[str]) -> bool:
    return len(item) == 1 and not item[0].startswith('<')


def run_units(tokens: list[str], fn) -> str:
    """Translate one run of text and inline markup.

    A run that is a single inline element (plus whitespace) is peeled, and a run
    of sibling elements separated only by whitespace or punctuation is split, so
    a unit's key carries as little markup as possible: `衛教文章`, not the link
    around it."""
    joined = ''.join(tokens)
    if not has_cjk(re.sub(r'<[^>]*>', '', joined)):
        return ''.join(translate_attrs(t, fn) if t.startswith('<') else t for t in tokens)
    if not balanced(tokens):
        # Inline markup that opens or closes across a block boundary:
        # translate each text node separately.
        out = []
        for t in tokens:
            if t.startswith('<'):
                out.append(translate_attrs(t, fn))
            elif has_cjk(t):
                lead = t[:len(t) - len(t.lstrip())]
                trail = t[len(t.rstrip()):]
                out.append(lead + fn('html', t.strip()) + trail)
            else:
                out.append(t)
        return ''.join(out)
    items = top_level(tokens)
    elems = [i for i in items if not is_text(i)]
    texts = [i[0] for i in items if is_text(i)]
    containers = [i for i in elems if len(i) > 1]
    if containers and all(SEPARATOR_RE.match(t) for t in texts):
        if len(elems) == 1:
            # Peel the wrapper: translate its attributes and its content.
            el = elems[0]
            body = translate_attrs(el[0], fn) + run_units(el[1:-1], fn) + el[-1]
            return ''.join(body if i is el else ''.join(i) for i in items)
        return ''.join(run_units(i, fn) if not is_text(i) and len(i) > 1
                       else ''.join(translate_attrs(t, fn) if t.startswith('<') else t for t in i)
                       for i in items)
    lead = joined[:len(joined) - len(joined.lstrip())]
    trail = joined[len(joined.rstrip()):]
    ko = fn('html', joined.strip())
    # The translated fragment keeps the source tags; their human-facing
    # attributes are translated on their own.
    ko = TOKEN_RE.sub(lambda m: translate_attrs(m.group(0), fn), ko)
    return lead + ko + trail


def walk(src: str, fn) -> str:
    """Rebuild src with every translation unit passed through fn(kind, text).

    fn returns the replacement (or the text itself to keep it)."""
    out: list[str] = []
    run: list[str] = []
    in_lang_select = False

    def flush() -> None:
        if not run:
            return
        if in_lang_select:
            out.append(''.join(run))
        else:
            out.append(run_units(run, fn))
        run.clear()

    pos = 0
    for m in TOKEN_RE.finditer(src):
        if m.start() > pos:
            run.append(src[pos:m.start()])
        token = m.group(0)
        pos = m.end()
        low = token[:8].lower()
        if low.startswith('<!--'):
            flush()
            out.append(token)
            continue
        if low.startswith('<script'):
            flush()
            open_end = token.index('>') + 1
            open_tag = token[:open_end]
            if re.search(r'type\s*=\s*["\']application/ld\+json["\']', open_tag, re.I):
                close_start = token.lower().rindex('</script')
                out.append(open_tag + translate_jsonld(token[open_end:close_start], fn) + token[close_start:])
            else:
                out.append(token)
            continue
        if low.startswith('<style'):
            flush()
            # CSS labels of the mobile nav (content:'切換暗色').
            out.append(CSS_CONTENT_RE.sub(
                lambda c: c.group(1) + fn('css', c.group(2)) + c.group(1) if has_cjk(c.group(2)) else c.group(0),
                token))
            continue
        name = tag_name(token)
        if name in INLINE:
            run.append(token)
            continue
        flush()
        # The language menu keeps each language's own name (中文 / EN).
        if token.startswith(LANG_SELECT_OPEN):
            in_lang_select = True
            out.append(translate_attrs(token, fn))
            continue
        if in_lang_select and token.lower().startswith('</select'):
            in_lang_select = False
        out.append(token if in_lang_select else translate_attrs(token, fn))
    if pos < len(src):
        run.append(src[pos:])
    flush()
    return ''.join(out)


def units(src: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    def record(kind: str, text: str) -> str:
        found.append((kind, text))
        return text

    walk(prepare(src), record)
    return found


# ── Store ─────────────────────────────────────────────────────────────────


def store_path(name: str, root: Path = ROOT, lang: str = 'ko') -> Path:
    return root / 'data' / lang / 'site' / f'{name}.json'


def load_table(name: str, root: Path = ROOT, lang: str = 'ko') -> dict[str, str]:
    path = store_path(name, root, lang)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))


def save_table(name: str, table: dict[str, str], root: Path = ROOT, lang: str = 'ko') -> None:
    path = store_path(name, root, lang)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(dict(sorted(table.items())), ensure_ascii=False, indent=1) + '\n'
    path.write_text(text, encoding='utf-8', newline='\n')


def page_units(root: Path = ROOT) -> dict[str, list[tuple[str, str]]]:
    return {route: units(path.read_text(encoding='utf-8'))
            for route, path in source_pages(root).items()}


def common_texts(all_units: dict[str, list[tuple[str, str]]]) -> set[str]:
    counts = Counter(text for found in all_units.values() for text in {t for _, t in found})
    return {text for text, n in counts.items() if n >= 2}


# Personal names in Latin script, as on the translated exam pages.
# Not sent to translators.
NAMES = {'陳': 'Chen', '翊嘉': 'Yi-Jia', '陳翊嘉': 'Yi-Jia Chen', '陳翊嘉醫師': 'Dr. Yi-Jia Chen',
         '陳翊嘉 醫師': 'Dr. Yi-Jia Chen'}


def chrome_table(lang: str = 'ko') -> dict[str, str]:
    """The site chrome's text (header, footer), shared with the exam pages (_ko_ui.UI, _ja_ui.UI)."""
    if lang == 'ja':
        from _ja_ui import UI
    else:
        from _ko_ui import UI
    return UI


# The date of this label moves with every edit of an article, so no table can list every date.
DATED_LABELS = {'內容更新': {'ko': '내용 업데이트', 'ja': '内容更新'},
                # The physician reviewed the Chinese original (D-33).
                '醫師審閱': {'ko': '중국어 원문 의사 검토', 'ja': '中国語原文の医師校閲'}}
DATED_LABEL_RE = re.compile(r'(' + '|'.join(DATED_LABELS) + r') (\d{4}-\d{2}-\d{2})')


def dated_label(text: str, lang: str) -> str | None:
    m = DATED_LABEL_RE.fullmatch(text)
    return f'{DATED_LABELS[m.group(1)][lang]} {m.group(2)}' if m else None


class Lookup:
    """The translation of a zh unit: the page's own table, then common.json, then
    the site chrome table the exam pages use (chrome_table)."""

    def __init__(self, route: str, root: Path = ROOT, common: dict[str, str] | None = None,
                 lang: str = 'ko') -> None:
        self.own = load_table(page_key(route), root, lang)
        self.common = load_table(COMMON, root, lang) if common is None else common
        self.chrome = chrome_table(lang)
        self.lang = lang
        self.missing: list[str] = []

    def __call__(self, kind: str, text: str) -> str:
        ko = self.own.get(text)
        if ko is None:
            ko = self.common.get(text)
        if ko is None:
            ko = self.chrome.get(html_lib.unescape(text) if kind in ('html', 'attr') else text)
            if ko is not None and kind in ('html', 'attr'):
                ko = html_lib.escape(ko, quote=kind == 'attr')
        if ko is None:
            ko = NAMES.get(text)
        if ko is None:
            ko = dated_label(text, self.lang)
        if ko is None:
            self.missing.append(text)
            return text
        return ko


def page_status(route: str, found: list[tuple[str, str]], root: Path = ROOT,
                common: dict[str, str] | None = None, lang: str = 'ko') -> tuple[int, list[str]]:
    lookup = Lookup(route, root, common, lang)
    for kind, text in found:
        lookup(kind, text)
    return len({t for _, t in found}), list(dict.fromkeys(lookup.missing))


# ── Runtime strings ───────────────────────────────────────────────────────
# Text that page scripts render after load (article cards, reading tools,
# diagrams, calculators …). On Korean pages assets/ko/ko-runtime.js replaces a
# text node or attribute whose whole (trimmed) value is one of these strings.

RUNTIME_SOURCES = ('blog/blog-shared.js', 'blog/blog-hub.js', 'blog/blog-article-reading.js',
                   'blog/blog-article-footer.js', 'blog/blog-support.js', 'blog/blog-diagrams.js',
                   'blog/blog-article-visuals.js', 'blog/blog-search.js', 'blog/blog-calculators.js',
                   'assets/inline/nav-burger.js')
RUNTIME = 'runtime'
# Never shown on these pages: the search's character-variant map and its labels for the zh-Hans mirror.
RUNTIME_SKIP_RE = r'(?m)^\s*(?:var (?:VARIANT|HANS|HANT|ALIKE)\s*=|hans:\s*\{).*$|^  function (?:traditional|fold)\([\s\S]*?^  \}|^  var (?:WORDS|SYMPTOMS|UNCOVERED) = [\[{][\s\S]*?^  [\]}];'
# Language names stay in their own language wherever they appear (menu, bars).
RUNTIME_KEEP = {'中文', '繁體', '简体', '繁體中文', '简体中文', '한국어', '日本語', 'English',
                # The scripts' own Japanese interface words written without kana.
                '過去問', '全文検索中…',
                # Menu entry of the Chinese-only section /cmuh (D-36): never shown on these pages.
                '中國醫便民工具'}
# Kana: the scripts' own Japanese interface text (exam.js, blog-search.js), not Chinese to translate.
KANA_RE = re.compile(r'[\u3041-\u309f\u30a1-\u30fa\u30fc-\u30ff]')
JS_LITERAL_RE = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")


def js_unescape(lit: str) -> str:
    try:
        return json.loads('"' + lit.replace('\\\'', "'").replace('"', '\\"') + '"')
    except ValueError:
        return lit


RUNTIME_ATTR_RE = r'(?:data-zh(?:-[a-z-]+)?|placeholder|aria-label|title|alt)=["\']([^"\']*)'
def strip_names(text: str) -> str:
    """The text without the author's name: a string that is only the name and
    punctuation needs no entry (the runtime joins NAMES with the rest)."""
    for name in sorted(NAMES, key=len, reverse=True):
        text = text.replace(name, '')
    return text


RUNTIME_ATTR_EDGE_RE = r'"\s*(?:[\w:-]+\s*=\s*"|/?>|$)|^\s*[\w:-]+\s*=\s*"'
RUNTIME_TAG_RE = r'<[A-Za-z/!][^<>]*>|^[^<>]*?=\s*["\'][^"\']*["\'][^<>]*>|<[A-Za-z/!][^<>]*$|^[^<>]*"\s*>'


# A page's own inline script (not JSON data, not an external file).
INLINE_SCRIPT_RE = re.compile(r'<script\b(?![^>]*\bsrc=)(?![^>]*\btype=["\']application/(?:ld\+)?json)[^>]*>(.*?)</script>',
                              re.S | re.I)


def runtime_scripts(root: Path = ROOT) -> list[str]:
    """The runtime scripts, then the inline scripts of every site page: a
    page's own script may write Chinese text after load too (the glossary's
    no-result message)."""
    scripts = [(root / rel).read_text(encoding='utf-8') for rel in RUNTIME_SOURCES]
    for path in source_pages(root).values():
        scripts += INLINE_SCRIPT_RE.findall(path.read_text(encoding='utf-8'))
    return scripts


def runtime_strings(root: Path = ROOT) -> list[str]:
    """Chinese strings of the runtime scripts, in source order, without duplicates."""
    found: dict[str, None] = {}
    for src in runtime_scripts(root):
        src = re.sub(r'/\*[\s\S]*?\*/', '', src)
        src = re.sub(r'(?m)^\s*//.*$', '', src)
        src = re.sub(RUNTIME_SKIP_RE, '', src)
        for m in JS_LITERAL_RE.finditer(src):
            lit = js_unescape(m.group(1) if m.group(1) is not None else m.group(2))
            if not has_cjk(lit):
                continue
            parts = [lit]
            if '<' in lit or '>' in lit:
                # A literal may hold markup, or start or end inside a tag
                # ('…">查看完整 ' + name): keep the text between tags and the
                # visible attribute values.
                parts = re.findall(RUNTIME_ATTR_RE, lit) + re.split(RUNTIME_TAG_RE, lit)
            pieces = []
            for part in parts:
                # A literal that starts or ends inside a tag's attributes
                # ('" aria-label="第 ' + i + ' 天風團'): keep the values only.
                pieces += re.split(RUNTIME_ATTR_EDGE_RE, part) if '"' in part else [part]
            for part in pieces:
                part = html_lib.unescape(part).strip()
                if has_cjk(part) and not re.search(r'<[A-Za-z/!]|[<>]\s*$|^\s*[<>]|\[(?:data|aria)-', part) \
                        and part not in RUNTIME_KEEP and not KANA_RE.search(part) \
                        and has_cjk(strip_names(part)):
                    found.setdefault(part, None)
    return list(found)


def runtime_table(root: Path = ROOT, lang: str = 'ko') -> dict[str, str]:
    """{zh: translation} for every translated runtime string: runtime.json first,
    then the page tables (a full article title is already translated there)."""
    own = load_table(RUNTIME, root, lang)
    pages: dict[str, str] = {}
    for path in sorted(store_path(RUNTIME, root, lang).parent.glob('*.json')):
        if path.stem in ('pages', RUNTIME):
            continue
        for zh, ko in load_table(path.stem, root, lang).items():
            if '<' not in zh and '&' not in zh:
                pages.setdefault(zh, ko)
    chrome = chrome_table(lang)
    table: dict[str, str] = dict(NAMES)
    for zh in runtime_strings(root):
        ko = own.get(zh) or pages.get(zh) or chrome.get(zh) or NAMES.get(zh)
        if ko is not None:
            table[zh] = html_lib.unescape(ko) if zh not in own else ko
    return table


def cmd_extract_runtime(args) -> int:
    table = runtime_table(lang=args.lang)
    batch = {}
    for zh in runtime_strings():
        if zh in table:
            continue
        batch[key_of(zh)] = {'kind': 'runtime', 'zh': zh, 'page': RUNTIME}
    Path(args.out).write_text(json.dumps(batch, ensure_ascii=False, indent=1) + '\n',
                              encoding='utf-8', newline='\n')
    han = sum(len(CJK_RE.findall(v['zh'])) for v in batch.values())
    print(f'{len(batch)} runtime strings ({han} han) -> {args.out}')
    return 0


# ── CLI ───────────────────────────────────────────────────────────────────


def cmd_report(args) -> int:
    all_units = page_units()
    common = load_table(COMMON, lang=args.lang)
    published = published_routes(lang=args.lang)
    total_missing = 0
    for route, found in all_units.items():
        n, missing = page_status(route, found, common=common, lang=args.lang)
        total_missing += len(missing)
        han = sum(len(CJK_RE.findall(t)) for t in missing)
        flag = 'published' if route in published else ''
        print(f'{route:48} units {n:4}  missing {len(missing):4}  han {han:6}  {flag}')
        if args.list and route in published:
            for t in missing:
                print('    -', t[:100])
    print(f'{len(all_units)} pages, {len(published)} published, {total_missing} missing units')
    return 0


def cmd_extract(args) -> int:
    all_units = page_units()
    shared = common_texts(all_units)
    common = load_table(COMMON, lang=args.lang)
    routes = [r for r in args.routes.split(',') if r] if args.routes else list(all_units)
    batch: dict[str, dict[str, str]] = {}
    for route in routes:
        if route not in all_units:
            raise SystemExit(f'unknown route {route}')
        _, missing = page_status(route, all_units[route], common=common, lang=args.lang)
        kinds = {t: k for k, t in all_units[route]}
        for text in missing:
            if args.only_common and text not in shared:
                continue
            if args.skip_common and text in shared:
                continue
            batch[key_of(text)] = {'kind': kinds[text], 'zh': text,
                                   'page': COMMON if text in shared else page_key(route)}
            if args.limit and len(batch) >= args.limit:
                break
        if args.limit and len(batch) >= args.limit:
            break
    Path(args.out).write_text(json.dumps(batch, ensure_ascii=False, indent=1) + '\n',
                              encoding='utf-8', newline='\n')
    han = sum(len(CJK_RE.findall(v['zh'])) for v in batch.values())
    print(f'{len(batch)} units ({han} han) -> {args.out}')
    return 0


BARE_HTML_RE = re.compile(r'[<>]|&(?![a-zA-Z]+;|#\d+;|#x[0-9a-fA-F]+;)')


def text_kinds(all_units: dict[str, list[tuple[str, str]]]) -> dict[str, set[str]]:
    kinds: dict[str, set[str]] = {}
    for found in all_units.values():
        for kind, text in found:
            kinds.setdefault(text, set()).add(kind)
    return kinds


def unit_problems(key: str, zh: str, ko: str, kinds: set[str], lang: str = 'ko') -> list[str]:
    """Why a translated unit cannot be stored (D-29; the exam checks of D-28 and D-30 plus markup)."""
    from _exam_en import TAG, ja_problems, ko_problems
    if not isinstance(ko, str) or not ko.strip():
        return [f'{key}: empty translation']
    from _check_text_integrity import MOJIBAKE_RE
    out = (ja_problems if lang == 'ja' else ko_problems)(key, '/'.join(sorted(kinds)), zh, ko)
    # A unit that is only a name (`Dupilumab（杜避炎）` -> `Dupilumab`) needs no Hangul
    # when the Korean keeps nothing but Latin words of the source.
    plain = re.sub(r'<[^>]*>', ' ', ko)
    if not re.search(r'[\uac00-\ud7af]', plain) and re.search(r'[A-Za-z]', plain) and \
            set(re.findall(r'[A-Za-z][A-Za-z0-9-]*', plain)) <= set(re.findall(r'[A-Za-z][A-Za-z0-9-]*', zh)):
        out = [o for o in out if 'no Hangul' not in o]
    # Han inside a tag kept exactly as in the source (a mailto subject) is not
    # untranslated text: the reader never sees it.
    zh_tags = set(TAG.findall(zh))
    if not CJK_RE.search(TAG.sub('', ko)) and all(t in zh_tags for t in TAG.findall(ko) if CJK_RE.search(t)):
        out = [o for o in out if 'Han characters left' not in o]
    if MOJIBAKE_RE.search(ko):
        out.append(f'{key}: accented letter directly before {"Japanese" if lang == "ja" else "Hangul"} reads as mojibake '
                   f'({MOJIBAKE_RE.search(ko).group(0)!r}); add a noun or a space')
    if sorted(TAG.findall(zh)) != sorted(TAG.findall(ko)):
        out.append(f'{key}: markup differs (keep every tag exactly as in the source)')
    rest = TAG.sub('', ko)
    if 'html' in kinds and BARE_HTML_RE.search(rest):
        out.append(f'{key}: bare < > or & (write &lt; &gt; &amp;)')
    if 'attr' in kinds and (re.search(r'["\'<>]', ko) or BARE_HTML_RE.search(ko)):
        out.append(f'{key}: attribute value must not contain quotes, < > or a bare &')
    if 'css' in kinds and re.search(r'["\'\\]', ko):
        out.append(f'{key}: CSS label must not contain quotes or backslashes')
    if 'json' in kinds and len(kinds) > 1 and re.search(r'[<>&"]', ko) and ko.count('&') != zh.count('&'):
        out.append(f'{key}: text used as JSON-LD and HTML must not add < > & or quotes')
    return out


def cmd_merge(args) -> int:
    batch = json.loads(Path(args.batch).read_text(encoding='utf-8'))
    out = json.loads(Path(args.out).read_text(encoding='utf-8'))
    kinds = text_kinds(page_units())
    runtime = set(runtime_strings()) if any(r.get('kind') == 'runtime' for r in batch.values()) else set()
    tables: dict[str, dict[str, str]] = {}
    problems: list[str] = []
    ready: list[tuple[dict, str]] = []
    for key, rec in batch.items():
        ko = out.get(key)
        if ko is None:
            problems.append(f'{key}: no translation')
            continue
        if isinstance(ko, dict):
            ko = ko.get(args.lang)
        if rec.get('kind') == 'runtime':
            if rec['zh'] not in runtime:
                problems.append(f'{key}: the runtime string is gone from the scripts; extract again')
                continue
            unit_kinds = {'runtime'}
        elif rec['zh'] not in kinds:
            problems.append(f'{key}: the Chinese source changed since extraction; extract again')
            continue
        else:
            unit_kinds = kinds[rec['zh']]
        found = unit_problems(key, rec['zh'], ko, unit_kinds, args.lang)
        if found:
            problems += found
            continue
        ready.append((rec, ko))
    unknown = sorted(set(out) - set(batch))
    if unknown:
        problems.append(f'unknown keys {unknown[:5]}')
    for p in problems:
        print(p)
    if args.dry_run:
        print(f'{len(ready)} of {len(batch)} units pass, {len(problems)} problems')
        return 1 if problems else 0
    if problems and not args.partial:
        print(f'{len(problems)} problems; nothing merged (use --partial to merge the good units)')
        return 1
    for rec, ko in ready:
        table = tables.setdefault(rec['page'], load_table(rec['page'], lang=args.lang))
        table[rec['zh']] = ko
    for name, table in tables.items():
        save_table(name, table, lang=args.lang)
    print(f'merged {len(ready)} of {len(batch)} units into {len(tables)} tables')
    return 1 if problems else 0


def cmd_publish(args) -> int:
    all_units = page_units()
    common = load_table(COMMON, lang=args.lang)
    manifest = manifest_path(lang=args.lang)
    current = json.loads(manifest.read_text(encoding='utf-8')).get('published', []) if manifest.exists() else []
    routes = set(current)
    for route in args.routes:
        if route not in all_units:
            raise SystemExit(f'unknown route {route}')
        _, missing = page_status(route, all_units[route], common=common, lang=args.lang)
        if missing:
            raise SystemExit(f'{route}: {len(missing)} units not translated yet')
        routes.add(route)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({'published': sorted(routes)}, ensure_ascii=False, indent=1) + '\n',
                        encoding='utf-8', newline='\n')
    print(f'{len(routes)} published /{args.lang} pages')
    return 0


def kept_entries(name: str, table: dict[str, str], used: dict[str, set[str]]) -> dict[str, str]:
    """The entries of one table that a current page still uses. used maps a
    table name to its texts, with COMMON the texts on two or more pages."""
    if name == COMMON:
        # Text shared by two pages may become unique to one after an edit; that
        # page's translation still lives here (lookup reads common after its own).
        anywhere = set().union(*used.values())
        return {k: v for k, v in table.items() if k in anywhere}
    return {k: v for k, v in table.items() if k in used.get(name, set()) or k in used.get(COMMON, set())}


def cmd_prune(args) -> int:
    """Drop entries no current page uses (after Chinese edits)."""
    all_units = page_units()
    used: dict[str, set[str]] = {COMMON: common_texts(all_units)}
    for route, found in all_units.items():
        used.setdefault(page_key(route), set()).update(t for _, t in found)
    removed = 0
    for path in sorted(manifest_path(lang=args.lang).parent.glob('*.json')):
        if path.name == 'pages.json' or path.name.startswith('runtime'):
            continue
        name = path.stem
        table = load_table(name, lang=args.lang)
        keep = kept_entries(name, table, used)
        if len(keep) != len(table):
            removed += len(table) - len(keep)
            save_table(name, keep, lang=args.lang)
    runtime = load_table(RUNTIME, lang=args.lang)
    current = set(runtime_strings())
    keep = {k: v for k, v in runtime.items() if k in current}
    if len(keep) != len(runtime):
        removed += len(runtime) - len(keep)
        save_table(RUNTIME, keep, lang=args.lang)
    print(f'removed {removed} unused entries')
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--lang', choices=LANGS, default='ko', help='target language')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('report')
    p.add_argument('--list', action='store_true')
    p.set_defaults(func=cmd_report)
    p = sub.add_parser('extract')
    p.add_argument('--routes', default='')
    p.add_argument('--out', required=True)
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--only-common', action='store_true')
    p.add_argument('--skip-common', action='store_true')
    p.set_defaults(func=cmd_extract)
    p = sub.add_parser('merge')
    p.add_argument('batch')
    p.add_argument('out')
    p.add_argument('--partial', action='store_true')
    p.add_argument('--dry-run', action='store_true', help='check only, store nothing')
    p.set_defaults(func=cmd_merge)
    p = sub.add_parser('extract-runtime')
    p.add_argument('--out', required=True)
    p.set_defaults(func=cmd_extract_runtime)
    p = sub.add_parser('publish')
    p.add_argument('routes', nargs='+')
    p.set_defaults(func=cmd_publish)
    p = sub.add_parser('prune')
    p.set_defaults(func=cmd_prune)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
