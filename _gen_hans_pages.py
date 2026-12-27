#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate the zh-Hans (Simplified Chinese) mirror under /zh-hans/.

DECISIONS D-24 (owner's choice 2026-12-07):
  * Source of truth stays zh-Hant. This mirror is regenerated from the fully
    normalized zh-Hant pages, so it runs near the end of REGEN_STEPS and
    inherits every head/schema/navigation normalization.
  * Conversion = OpenCC script conversion (Taiwan -> mainland characters, no
    OpenCC vocabulary dictionary) + the physician-approved term table in
    data/zh-hans/terms.json. See _hans_core.mjs.
  * The mirror is independently indexable: self canonical, hreflang
    zh-Hant / zh-Hant-TW / zh-Hans / x-default (x-default stays zh-Hant), and
    sitemap entries (_gen_feeds.py). /en is indexed the same way (D-26).
  * Every page carries a notice that the content follows Taiwan's medical
    context, NHI rules and drug approvals.

What is converted: visible text, <title>, human-facing attributes (alt, title,
aria-label, placeholder, meta content, data-zh*), and string values inside
JSON-LD. What is not: ids, hrefs and other URLs, class names, executable
inline scripts (their CSP hashes must stay identical) and English text.
Strings that executable scripts render at runtime are converted in the
browser by assets/hans/hans.bundle.js (blog-shared.js loads it on zh-Hans
pages).

The board-exam section (D-31) is mirrored like every other page, from the
finished exam/*.html, so this runs after _gen_exam.py; its header-search index
is zh-hans/exam/nav-search.json.

    python _gen_hans_pages.py          # write zh-hans/**
    python _gen_hans_pages.py --check  # exit 1 if zh-hans/** is stale
"""

from __future__ import annotations

import html as html_lib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from _gen_en_pages import set_noindex
from _inject_heading_font import inject as heading_font
from _hans_routes import (HANS_DIR, ROOT, has_hans_mirror, hans_file_for,
                          hans_route_for, source_files, zh_route_for_file)

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

DOMAIN = 'https://chendermatologist.com'
CJK_RE = re.compile(r'[\u3400-\u9fff\uf900-\ufaff]')
TOKEN_RE = re.compile(
    r'<!--[\s\S]*?-->'
    r'|<script\b[^>]*>[\s\S]*?</script\s*>'
    r'|<style\b[^>]*>[\s\S]*?</style\s*>'
    r'|<[A-Za-z!/][^<>]*>',
    re.I,
)
ATTR_RE = re.compile(r'''([^\s=/>"']+)(\s*=\s*)("([^"]*)"|'([^']*)')''')
JSON_STRING_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
CONVERT_ATTRS = {'alt', 'title', 'aria-label', 'aria-description', 'aria-roledescription',
                 'placeholder', 'label', 'content', 'data-zh'}
SEARCH_ATTR = 'data-s'  # exam tables (exam.js row filter)
# Site-wide entity identifiers stay shared between language versions.
GLOBAL_ENTITY_FRAGMENTS = ('#physician', '#person', '#organization', '#website', '#logo')
FONT_SWAPS = (
    ("'Noto Sans TC'", "'Noto Sans SC'"),
    ("'Noto Serif TC'", "'Noto Serif SC'"),
    ('Noto Serif TC', 'Noto Serif SC'),
    ('Noto Sans TC', 'Noto Sans SC'),
    ("'PingFang TC'", "'PingFang SC'"),
    ("'Microsoft JhengHei'", "'Microsoft YaHei'"),
)
HANS_FONT_STYLE = (
    '<style id="dn-hans-fonts">'
    ":root{--sans:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei','Noto Sans SC',sans-serif}"
    ".font-display{font-family:'Noto Serif SC','Microsoft YaHei','PingFang SC',Georgia,'Times New Roman',serif}"
    '</style>'
)
NOTICE = (
    '<div id="dn-hans-notice" role="note" style="background:linear-gradient(180deg,#fffbeb,#fef3c7);'
    'border-bottom:1px solid #fcd34d;padding:9px 18px;text-align:center;font-size:12px;color:#713f12;'
    'line-height:1.6;font-weight:600">'
    '本页由繁体中文版自动转换，内容依台湾医疗环境与健保规定撰写；药品核准、给付与商品名以当地规定为准。'
    '<a id="dn-hans-notice-hant" href="{zh}" lang="zh-Hant" '
    'style="margin-left:6px;color:#46607a;text-decoration:underline">閱讀繁體中文原文</a></div>'
)


def is_url_like(value: str) -> bool:
    return value.startswith(('http://', 'https://', '/', '#', 'mailto:', 'tel:', 'data:'))


class Collector:
    """First pass records every string to convert; second pass applies.

    mode 'full' applies the approved term table; mode 'script' converts
    characters only. Titles of cited documents (the visible reference list, the
    sources on exam pages and ScholarlyArticle JSON-LD) are proper names, so they use 'script'
    (physician decision 2026-12-07, D-24).
    """

    def __init__(self) -> None:
        self.pending: dict[str, set[str]] = {'full': set(), 'script': set()}
        self.table: dict[str, dict[str, str]] | None = None

    def __call__(self, text: str, mode: str = 'full') -> str:
        if not CJK_RE.search(text):
            return text
        if self.table is None:
            self.pending[mode].add(text)
            return text
        return self.table[mode][text]


def convert_attrs(tag: str, conv: Collector, mode: str = 'full') -> str:
    if not CJK_RE.search(tag) or tag.startswith(('</', '<!')):
        return tag

    def patch(m: re.Match[str]) -> str:
        name = m.group(1).lower()
        if not (name in CONVERT_ATTRS or name == SEARCH_ATTR or name.startswith('data-zh-')):
            return m.group(0)
        value = m.group(4) if m.group(4) is not None else m.group(5)
        if not CJK_RE.search(value) or is_url_like(value):
            return m.group(0)
        quote = '"' if m.group(4) is not None else "'"
        if name == SEARCH_ATTR:
            # Text a table filter matches, not shown: found by either script.
            return m.group(1) + m.group(2) + quote + value + ' ' + conv(value, mode) + quote
        return m.group(1) + m.group(2) + quote + conv(value, mode) + quote

    return ATTR_RE.sub(patch, tag)


CITATION_TYPES = {'ScholarlyArticle'}


PERSON_TYPES = {'Person', 'Physician'}


def jsonld_string_modes(body: str) -> tuple[set[str], set[str]]:
    """Strings of one JSON-LD block that skip the full conversion.

    Returns (cited, kept): every string inside a cited-work object converts
    script-only; every string of a shared site entity (/about#physician,
    /#website …, the same @id on both language versions) or of a person stays
    exactly as in zh-Hant, because a person's name is not localized and both
    versions must describe one entity (_audit_jsonld.py checks the name).
    """
    try:
        data = json.loads(body)
    except ValueError:
        return set(), set()
    cited: set[str] = set()
    kept: set[str] = set()

    def strings(node: object, found: set[str]) -> None:
        if isinstance(node, str):
            found.add(node)
        elif isinstance(node, list):
            for item in node:
                strings(item, found)
        elif isinstance(node, dict):
            for item in node.values():
                strings(item, found)

    def walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            types = node.get('@type')
            types = set(types) if isinstance(types, list) else {types}
            node_id = node.get('@id')
            shared = isinstance(node_id, str) and node_id.startswith(DOMAIN) and any(
                node_id.endswith(fragment) for fragment in GLOBAL_ENTITY_FRAGMENTS)
            if shared or types & PERSON_TYPES:
                strings(node, kept)
            elif types & CITATION_TYPES:
                strings(node, cited)
            else:
                for item in node.values():
                    walk(item)

    walk(data)
    return cited, kept


def convert_jsonld(body: str, conv: Collector) -> str:
    cited, kept = jsonld_string_modes(body)

    def patch(m: re.Match[str]) -> str:
        value = m.group(1)
        if not CJK_RE.search(value) or is_url_like(value):
            return m.group(0)
        try:
            decoded = json.loads('"' + value + '"')
        except ValueError:
            decoded = None
        if decoded in kept:
            return m.group(0)
        return '"' + conv(value, 'script' if decoded in cited else 'full') + '"'

    return JSON_STRING_RE.sub(patch, body)


# <ol class="references"> of articles; <ul class="ex-sources"> of exam pages.
REFERENCES_OPEN_RE = re.compile(r'<(?:ol|ul)\b[^>]*\bclass\s*=\s*["\'][^"\']*\b(?:references|ex-sources)\b', re.I)


def swap_fonts(text: str) -> str:
    for old, new in FONT_SWAPS:
        text = text.replace(old, new)
    return text


def convert_document(src: str, conv: Collector) -> str:
    out: list[str] = []
    pos = 0
    refs_depth = 0  # >0 while inside a list of cited titles
    for m in TOKEN_RE.finditer(src):
        mode = 'script' if refs_depth else 'full'
        if m.start() > pos:
            out.append(conv(src[pos:m.start()], mode))
        token = m.group(0)
        low = token[:8].lower()
        if refs_depth and low.startswith(('<ol', '<ul')):
            refs_depth += 1
        elif refs_depth and low.startswith(('</ol', '</ul')):
            refs_depth -= 1
        elif REFERENCES_OPEN_RE.match(token):
            refs_depth = 1
            mode = 'script'
            # The browser runtime must not apply the term table here either.
            token = token[:3] + ' data-hans-script' + token[3:]
        if low.startswith('<!--'):
            out.append(token)
        elif low.startswith('<script'):
            open_end = token.index('>') + 1
            open_tag = token[:open_end]
            if re.search(r'type\s*=\s*["\']application/ld\+json["\']', open_tag, re.I):
                close_start = token.lower().rindex('</script')
                out.append(open_tag + convert_jsonld(token[open_end:close_start], conv) + token[close_start:])
            else:
                out.append(token)
        elif low.startswith('<style'):
            out.append(swap_fonts(token))
        else:
            tag = convert_attrs(token, conv, mode)
            if 'style=' in tag:
                tag = swap_fonts(tag)
            out.append(tag)
        pos = m.end()
    if pos < len(src):
        out.append(conv(src[pos:]))
    return ''.join(out)


def rewrite_internal_links(src: str) -> str:
    def patch(m: re.Match[str]) -> str:
        prefix, quote, href = m.groups()
        if not href.startswith('/') or href.startswith('//'):
            return m.group(0)
        path, suffix = href, ''
        for marker in ('#', '?'):
            if marker in path:
                path, tail = path.split(marker, 1)
                suffix = marker + tail
                break
        if not has_hans_mirror(path):
            return m.group(0)
        clean = path[:-len('.html')] if path.endswith('.html') else path
        if clean.endswith('/index'):
            clean = clean[:-len('/index')] or '/'
        return prefix + quote + hans_route_for(clean) + suffix + quote

    return re.sub(r'(<a\b[^>]*?\bhref=)(["\'])([^"\']+)\2', patch, src, flags=re.I)


def rewrite_jsonld_urls(src: str, zh_route: str) -> str:
    """Point this page's own URL and mirrored page URLs at the zh-Hans mirror.

    The site root (/) and global entity ids (/about#physician, /#website …)
    stay shared so both language versions describe the same entities.
    """

    def url_patch(m: re.Match[str]) -> str:
        url = m.group(1)
        path, frag = (url.split('#', 1) + [''])[:2]
        frag = '#' + frag if frag else ''
        route = path[len(DOMAIN):] or '/'
        if route == '/' or '?' in route or frag in GLOBAL_ENTITY_FRAGMENTS:
            return m.group(0)
        if not has_hans_mirror(route):
            return m.group(0)
        return '"' + DOMAIN + hans_route_for(route.rstrip('/') or '/') + frag + '"'

    def block(m: re.Match[str]) -> str:
        body = re.sub(r'"(' + re.escape(DOMAIN) + r'[^"]*)"', url_patch, m.group(2))
        body = re.sub(r'("inLanguage"\s*:\s*)"zh-(?:Hant-TW|Hant|TW)"', r'\1"zh-Hans"', body)
        return m.group(1) + body + m.group(3)

    return re.sub(r'(<script\b[^>]*application/ld\+json[^>]*>)([\s\S]*?)(</script\s*>)', block, src, flags=re.I)


# Records the page as generated before any page script runs, so the browser
# converts only what page scripts render later (_hans_watch.mjs). Must be the
# first external script: deferred scripts run in document order.
WATCH_SCRIPT = '<script defer src="/assets/hans/hans-watch.js"></script>'
LANG_PREF_RE = re.compile(r'<script id="dn-lang-pref">[^<]*</script>')
EXTERNAL_SCRIPT_RE = re.compile(r'<script\b[^>]*\bsrc=')


def add_watch_script(s: str) -> str:
    m = LANG_PREF_RE.search(s)
    if not m:
        raise SystemExit('zh-Hans mirror page has no #dn-lang-pref script to anchor hans-watch.js')
    s = s[:m.end()] + WATCH_SCRIPT + s[m.end():]
    first = EXTERNAL_SCRIPT_RE.search(s)
    if not first or not s.startswith(WATCH_SCRIPT, first.start()):
        raise SystemExit('hans-watch.js must be the first external script of a zh-Hans mirror page')
    return s


# The language bundle (blog/blog-lang.js) runs right after the shared runtime,
# before DN.initBlog: the menu's 简体/繁體/EN handling, Cmd-K link mapping and
# the converter loader then exist before the reader can use them. The menu
# stays disabled until blog-lang.js enables it, so a failed bundle leaves it
# inert instead of handling the mirror path as a zh-Hant one.
BLOG_SHARED_TAG_RE = re.compile(r'<script src="/blog/blog-shared\.min\.js\?v=(\d+)" defer></script>')
LANG_SELECT = '<select id="langToggle" '


def add_lang_script(s: str) -> str:
    m = BLOG_SHARED_TAG_RE.search(s)
    if not m:
        return s
    tag = f'<script src="/blog/blog-lang.min.js?v={m.group(1)}" defer></script>'
    s = s[:m.end()] + tag + s[m.end():]
    if s.count(LANG_SELECT) == 1:
        s = s.replace(LANG_SELECT, LANG_SELECT + 'disabled ', 1)
    return s


MAIN_RE = re.compile(r'<main id="main-content"[^>]*>')


def finish_page(src: str, zh_route: str) -> str:
    hans_route = hans_route_for(zh_route)
    hans_url = DOMAIN + hans_route
    s = re.sub(r'<html\s+lang="[^"]*"', '<html lang="zh-Hans"', src, count=1)
    # Inner language tags of converted text (not hreflang).
    s = re.sub(r'(?<![\w-])lang="zh-(?:Hant-TW|Hant|TW)"', 'lang="zh-Hans"', s)
    s = re.sub(r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
               lambda m: f'<link rel="canonical" href="{hans_url}" />', s, count=1)
    s = re.sub(r'(<meta\s+property="og:url"\s+content=")[^"]*(")',
               lambda m: m.group(1) + hans_url + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale"\s+content=")[^"]*(")',
               lambda m: m.group(1) + 'zh_CN' + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale:alternate"\s+content=")[^"]*(")',
               lambda m: m.group(1) + 'zh_TW' + m.group(2), s, count=1, flags=re.I)
    s = rewrite_jsonld_urls(s, zh_route)
    if zh_route == '/exam' or zh_route.startswith('/exam/'):
        s = set_noindex(s)  # D-44: search engines list only the zh-Hant exam pages
    # The language toggle, the notice's own link and the hreflang cluster keep
    # their zh-Hant targets; every other mirrored page link stays on zh-Hans.
    s = rewrite_internal_links(s)
    s = s.replace('<option value="zh">中文</option>',
                  '<option value="zh" lang="zh-Hant">繁體</option><option value="hans" selected>简体</option>', 1)
    if '</head>' in s:
        s = s.replace('</head>', HANS_FONT_STYLE + '</head>', 1)
    s = add_watch_script(s)
    s = add_lang_script(s)
    notice = NOTICE.replace('{zh}', html_lib.escape(zh_route, quote=True))
    main = MAIN_RE.search(s)
    if main:
        s = s[:main.end()] + notice + s[main.end():]
    else:
        s = re.sub(r'(<body\b[^>]*>)', lambda m: m.group(1) + notice, s, count=1)
    return s


def run_converter(strings: dict[str, list[str]]) -> dict[str, dict[str, str]]:
    if not any(strings.values()):
        return {mode: {} for mode in strings}
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'in.json'
        dst = Path(tmp) / 'out.json'
        src.write_text(json.dumps(strings, ensure_ascii=False), encoding='utf-8')
        subprocess.run(['node', str(ROOT / '_hans_convert.mjs'), str(src), str(dst)], check=True, cwd=ROOT)
        converted = json.loads(dst.read_text(encoding='utf-8'))
    table: dict[str, dict[str, str]] = {}
    for mode, texts in strings.items():
        if len(converted.get(mode, [])) != len(texts):
            raise SystemExit('zh-Hans converter returned a different number of strings')
        table[mode] = dict(zip(texts, converted[mode]))
    return table


NAV_SEARCH = 'exam/nav-search.json'


def convert_json(node: object, conv: Collector) -> object:
    if isinstance(node, str):
        return conv(node)
    if isinstance(node, list):
        return [convert_json(item, conv) for item in node]
    if isinstance(node, dict):
        return {key: convert_json(value, conv) for key, value in node.items()}
    return node


def convert_nav(nav: list, conv: Collector) -> list:
    """nav-search.json rows [chapter, title, headings, aliases, zh name]: the Traditional names
    stay as aliases (matched, never shown), so a Traditional query finds the chapter too."""
    rows = []
    for row in nav:
        new = convert_json(row, conv)
        if len(row) > 3:
            for name in [*row[3], *(n for n in row[4:5] if n)]:
                if name not in new[3]:
                    new[3].append(name)
        rows.append(new)
    return rows


def build() -> dict[Path, str]:
    pages = [(p, zh_route_for_file(p), p.read_text(encoding='utf-8')) for p in source_files()]
    nav = json.loads((ROOT / NAV_SEARCH).read_text(encoding='utf-8'))
    conv = Collector()
    for _, _, src in pages:
        convert_document(src, conv)
    convert_json(nav, conv)
    conv.table = run_converter({mode: sorted(texts) for mode, texts in conv.pending.items()})
    outputs: dict[Path, str] = {}
    for _, route, src in pages:
        outputs[hans_file_for(route)] = heading_font(finish_page(convert_document(src, conv), route))
    outputs[ROOT / HANS_DIR / NAV_SEARCH] = json.dumps(
        convert_nav(nav, conv), ensure_ascii=False, separators=(',', ':')) + '\n'
    return outputs


def existing_outputs() -> set[Path]:
    base = ROOT / HANS_DIR
    return set(base.rglob('*.html')) if base.exists() else set()


def main(argv: list[str]) -> int:
    check = '--check' in argv
    outputs = build()
    stale = [p for p, text in outputs.items()
             if not p.exists() or p.read_text(encoding='utf-8') != text]
    orphans = sorted(existing_outputs() - set(outputs))
    if check:
        for p in stale + orphans:
            print(f'stale zh-Hans mirror file: {p.relative_to(ROOT).as_posix()}')
        if stale or orphans:
            print('Run: python _gen_hans_pages.py')
            return 1
        print(f'zh-Hans mirror is current ({len(outputs)} files)')
        return 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(outputs[p])
    for p in orphans:
        p.unlink()
    print(f'zh-Hans mirror: {len(outputs)} files, {len(stale)} written, {len(orphans)} removed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
