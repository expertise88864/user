#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate the Korean and Japanese site pages /ko, /ko/about, /ja/blog/<slug> … (D-29, D-30).

Each published page (data/<lang>/site/pages.json) is its zh-Hant source with the
English prose block and zh/en attribute pairs removed (_ko_site.prepare), every
translation unit replaced by its translation (_ko_site.walk with the page's table),
and the head, links and JSON-LD pointed at the page's own route. The board-exam
section has its own build (_gen_exam.py, D-28, D-30).

A unit whose Chinese changed after translation keeps showing the new Chinese
until it is translated again; `python _ko_site.py [--lang ja] report` lists such units.

    python _gen_ko_pages.py            write ko/** and ja/** (except */exam/**)
    python _gen_ko_pages.py --check    exit 1 when they are stale
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _gen_hans_pages import GLOBAL_ENTITY_FRAGMENTS
from _inject_heading_font import inject as heading_font
import hashlib
import json

from _ko_site import (DOMAIN, LANGS, ROOT, Lookup, clean_route, has_ko_page, ja_fonts, ko_file_for,
                      ko_route_for, load_table, COMMON, prepare, published_routes, runtime_table,
                      source_pages, walk, TOKEN_RE, has_cjk)

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NAMES = {'ko': 'Korean', 'ja': 'Japanese'}
LOCALES = {'ko': 'ko_KR', 'ja': 'ja_JP'}


def ko_href(path: str, lang: str = 'ko') -> str | None:
    """The translated route for an internal zh path, or None to keep the zh link."""
    clean = clean_route(path)
    if clean == '/exam' or clean.startswith('/exam/'):
        target = 'index' if clean == '/exam' else clean[len('/exam/'):]
        return f'/{lang}{clean}' if (ROOT / lang / 'exam' / f'{target}.html').exists() else None
    return ko_route_for(clean, lang) if has_ko_page(clean, lang=lang) else None


def split_suffix(href: str) -> tuple[str, str]:
    for marker in ('#', '?'):
        if marker in href:
            path, tail = href.split(marker, 1)
            return path, marker + tail
    return href, ''


def rewrite_internal_links(src: str, lang: str = 'ko') -> str:
    def patch(m: re.Match[str]) -> str:
        prefix, quote, href = m.groups()
        if not href.startswith('/') or href.startswith('//'):
            return m.group(0)
        path, suffix = split_suffix(href)
        target = ko_href(path, lang)
        if target is None:
            return m.group(0)
        return prefix + quote + target + suffix + quote

    return re.sub(r'(<a\b[^>]*?\bhref=)(["\'])([^"\']+)\2', patch, src, flags=re.I)


def shared_entity(frag: str) -> bool:
    """Entity ids every language shares (DECISIONS D-26): the physician, the
    site, the glossary's term set and terms, the calculators."""
    return frag in GLOBAL_ENTITY_FRAGMENTS or frag == '#termset' or frag.startswith(('#term-', '#tool-'))


ZH_LANG_RE = re.compile(r'("inLanguage"\s*:\s*)"zh-(?:Hant-TW|Hant|TW)"')


def chinese_objects(data, lang: str = 'ko') -> list[bool]:
    """For each zh inLanguage, in source order: whether its object's url still
    leads to a Chinese page (a page with no translated version yet), so it stays zh."""
    out: list[bool] = []

    def walk(node) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            url = node.get('url')
            route = url[len(DOMAIN):].split('#')[0] if isinstance(url, str) and url.startswith(DOMAIN) else None
            for key, value in node.items():
                if key == 'inLanguage' and isinstance(value, str) and ZH_LANG_RE.fullmatch(f'"inLanguage":"{value}"'):
                    out.append(route not in (None, '', '/') and not (route == f'/{lang}' or route.startswith(f'/{lang}/')))
                walk(value)

    walk(data)
    return out


def rewrite_jsonld_urls(src: str, lang: str = 'ko') -> str:
    """Point published page URLs at their translated route; the site root and the
    shared entity ids (/about#physician, /#website, /tools#tool-… …) stay.
    inLanguage becomes `lang` except on an object whose url is a Chinese page."""

    def url_patch(m: re.Match[str]) -> str:
        url = m.group(1)
        path, frag = (url.split('#', 1) + [''])[:2]
        frag = '#' + frag if frag else ''
        route = path[len(DOMAIN):] or '/'
        if route == '/' or '?' in route or shared_entity(frag):
            return m.group(0)
        if not has_ko_page(route, lang=lang):
            return m.group(0)
        return '"' + DOMAIN + ko_route_for(clean_route(route), lang) + frag + '"'

    def block(m: re.Match[str]) -> str:
        body = re.sub(r'"(' + re.escape(DOMAIN) + r'[^"]*)"', url_patch, m.group(2))
        try:
            keep = iter(chinese_objects(json.loads(body), lang))
        except ValueError:
            keep = iter(())
        body = ZH_LANG_RE.sub(lambda lm: lm.group(0) if next(keep, False) else lm.group(1) + f'"{lang}"', body)
        return m.group(1) + body + m.group(3)

    return re.sub(r'(<script\b[^>]*application/ld\+json[^>]*>)([\s\S]*?)(</script\s*>)', block, src, flags=re.I)


RUNTIME_SOURCE = '_ko_runtime.js'
RUNTIME_MARK = '/*KO_RUNTIME_DATA*/{ t: {}, p: [], x: false }'
RUNTIME_LANG_MARK = "/*RUNTIME_LANG*/'ko'"
EXTERNAL_SCRIPT_RE = re.compile(r'<script\b[^>]*\bsrc=')


def runtime_file(lang: str = 'ko') -> str:
    return f'assets/{lang}/{lang}-runtime.js'


def runtime_script(root: Path = ROOT, lang: str = 'ko') -> str:
    engine = (root / RUNTIME_SOURCE).read_text(encoding='utf-8')
    for mark in (RUNTIME_MARK, RUNTIME_LANG_MARK):
        if engine.count(mark) != 1:
            raise SystemExit(f'{RUNTIME_SOURCE} must hold the marker {mark!r} once')
    data = {'t': dict(sorted(runtime_table(root, lang).items())), 'p': sorted(published_routes(root, lang)),
            'x': (root / lang / 'exam' / 'index.html').exists()}
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    # Inside a script: keep "</script" and U+2028/2029 from ending or breaking it.
    text = text.replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    header = f'// Generated by _gen_ko_pages.py from _ko_runtime.js and data/{lang}/site/*.json. Do not edit.\n'
    return header + engine.replace(RUNTIME_LANG_MARK, f"'{lang}'").replace(RUNTIME_MARK, text)


def runtime_tag(script: str, lang: str = 'ko') -> str:
    version = hashlib.sha256(script.encode('utf-8')).hexdigest()[:10]
    return f'<script defer src="/{runtime_file(lang)}?v={version}"></script>'


def add_runtime_script(s: str, tag: str) -> str:
    """The runtime goes first among the external scripts (deferred scripts run in
    document order), so it observes everything page scripts render."""
    m = EXTERNAL_SCRIPT_RE.search(s)
    if not m:
        raise SystemExit('translated page has no external script to anchor its runtime')
    return s[:m.start()] + tag + s[m.start():]


# Full-width punctuation that Korean writes in ASCII. Text without Chinese
# characters is not a translation unit ('（Differin）', '30-50、PA+++'), so it
# keeps the source punctuation unless it is changed here.
KO_PUNCT = {'（': '(', '）': ')', '：': ':', '；': ';', '、': ',', '，': ',', '。': '.', '！': '!', '？': '?'}
KO_PUNCT_RE = re.compile(r'([（）：；、，。！？])(\s*)')
SPACED = set(':;,.!?')


def korean_punctuation(text: str, words_follow: bool = False) -> str:
    """words_follow: the text is followed by an opening tag (more words)."""
    def one(m: re.Match) -> str:
        mark = KO_PUNCT[m.group(1)]
        if m.group(2) or mark not in SPACED:
            return mark + m.group(2)
        if m.end() >= len(text):
            return mark + (' ' if words_follow else '')
        closes = text[m.end()] in ')]}>"\'' or KO_PUNCT_RE.match(text, m.end())
        return mark + ('' if closes else ' ')
    return KO_PUNCT_RE.sub(one, text)


# Japanese writes the same full-width marks except the Chinese comma and semicolon.
JA_PUNCT = str.maketrans({'，': '、', '；': '、'})


def normalize_text(src: str, lang: str = 'ko') -> str:
    """The language's punctuation in visible text; drop HTML comments in Chinese (build notes)."""
    def punctuation(text: str, words_follow: bool = False) -> str:
        return text.translate(JA_PUNCT) if lang == 'ja' else korean_punctuation(text, words_follow)
    out = []
    pos = 0
    for m in TOKEN_RE.finditer(src):
        token = m.group(0)
        out.append(punctuation(src[pos:m.start()], re.match(r'<[A-Za-z]', token) is not None))
        out.append('' if token.startswith('<!--') and has_cjk(token) else token)
        pos = m.end()
    out.append(punctuation(src[pos:]))
    return ''.join(out)


def finish_page(src: str, zh_route: str, lang: str = 'ko') -> str:
    ko_url = DOMAIN + ko_route_for(zh_route, lang)
    s = re.sub(r'<html\s+lang="[^"]*"', f'<html lang="{lang}"', src, count=1)
    # Inner language tags of translated text (not hreflang).
    s = re.sub(r'(?<![\w-])lang="zh-(?:Hant-TW|Hant|TW)"', f'lang="{lang}"', s)
    s = re.sub(r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
               lambda m: f'<link rel="canonical" href="{ko_url}" />', s, count=1)
    s = re.sub(r'(<meta\s+property="og:url"\s+content=")[^"]*(")',
               lambda m: m.group(1) + ko_url + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale"\s+content=")[^"]*(")',
               lambda m: m.group(1) + LOCALES[lang] + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale:alternate"\s+content=")[^"]*(")',
               lambda m: m.group(1) + 'zh_TW' + m.group(2), s, count=1, flags=re.I)
    s = rewrite_jsonld_urls(s, lang)
    if lang == 'ja':
        s = s.replace('</head>', f'<style>{ja_fonts()}</style>\n</head>', 1)
    # One final newline: a source page's trailing blank lines would be new
    # whitespace errors in a new file (git diff --check).
    return normalize_text(rewrite_internal_links(s, lang), lang).rstrip('\n') + '\n'


def build(root: Path = ROOT, lang: str = 'ko') -> tuple[dict[Path, str], dict[str, list[str]]]:
    pages = source_pages(root)
    if not published_routes(root, lang):
        return {}, {}
    common = load_table(COMMON, root, lang)
    outputs: dict[Path, str] = {}
    drift: dict[str, list[str]] = {}
    script = runtime_script(root, lang)
    tag = runtime_tag(script, lang)
    for route in sorted(published_routes(root, lang)):
        lookup = Lookup(route, root, common, lang)
        body = walk(prepare(pages[route].read_text(encoding='utf-8')), lookup)
        if lookup.missing:
            drift[route] = list(dict.fromkeys(lookup.missing))
        page = add_runtime_script(finish_page(body, route, lang), tag)
        # New files: no trailing spaces (git diff --check in the delivery gate).
        outputs[ko_file_for(route, root, lang)] = heading_font(re.sub(r'[ \t]+(?=\r?\n)', '', page))
    outputs[root / runtime_file(lang)] = script
    return outputs, drift


def existing_outputs(root: Path = ROOT, lang: str = 'ko') -> set[Path]:
    base = root / lang
    found = set()
    if base.exists():
        found = {p for p in base.rglob('*.html') if 'exam' not in p.relative_to(base).parts[:1]}
    runtime = root / runtime_file(lang)
    return found | ({runtime} if runtime.exists() else set())


def run(lang: str, check: bool) -> int:
    name = NAMES[lang]
    outputs, drift = build(lang=lang)
    for route, missing in drift.items():
        # A Chinese edit after translation: the page shows that Chinese until
        # the unit is translated again (not a build failure, so CMS edits pass).
        print(f'{name} page {route}: {len(missing)} units not translated (shown in Chinese); '
              f'run python _ko_site.py --lang {lang} report --list')
    stale = [p for p, text in outputs.items()
             if not p.exists() or p.read_text(encoding='utf-8') != text]
    orphans = sorted(existing_outputs(lang=lang) - set(outputs))
    if check:
        for p in stale + orphans:
            print(f'stale {name} page: {p.relative_to(ROOT).as_posix()}')
        if stale or orphans:
            print('Run: python _gen_ko_pages.py')
            return 1
        print(f'{name} pages are current ({len(outputs)} pages)')
        return 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(outputs[p])
    for p in orphans:
        p.unlink()
    print(f'{name} pages: {len(outputs)} pages, {len(stale)} written, {len(orphans)} removed')
    return 0


def main(argv: list[str]) -> int:
    return max(run(lang, '--check' in argv) for lang in LANGS)


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
