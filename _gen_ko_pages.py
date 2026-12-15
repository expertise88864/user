#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate the Korean site pages /ko, /ko/about, /ko/blog/<slug> … (DECISIONS D-29).

Each published page (data/ko/site/pages.json) is its zh-Hant source with the
English prose block and zh/en attribute pairs removed (_ko_site.prepare), every
translation unit replaced by its Korean (_ko_site.walk with the page's table),
and the head, links and JSON-LD pointed at the Korean route. The board-exam
section has its own Korean build (_gen_exam.py, D-28).

A unit whose Chinese changed after translation keeps showing the new Chinese
until it is translated again; `python _ko_site.py report` lists such units.

    python _gen_ko_pages.py            write ko/** (except ko/exam/**)
    python _gen_ko_pages.py --check    exit 1 when ko/** is stale
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _gen_hans_pages import GLOBAL_ENTITY_FRAGMENTS
import hashlib
import json

from _ko_site import (DOMAIN, KO_DIR, ROOT, Lookup, clean_route, has_ko_page, ko_file_for,
                      ko_route_for, load_table, COMMON, prepare, published_routes, runtime_table,
                      source_pages, walk, TOKEN_RE, has_cjk)

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

EXAM_DIR = ROOT / KO_DIR / 'exam'


def ko_href(path: str) -> str | None:
    """The Korean route for an internal zh path, or None to keep the zh link."""
    clean = clean_route(path)
    if clean == '/exam' or clean.startswith('/exam/'):
        target = 'index' if clean == '/exam' else clean[len('/exam/'):]
        return '/ko' + clean if (EXAM_DIR / f'{target}.html').exists() else None
    return ko_route_for(clean) if has_ko_page(clean) else None


def split_suffix(href: str) -> tuple[str, str]:
    for marker in ('#', '?'):
        if marker in href:
            path, tail = href.split(marker, 1)
            return path, marker + tail
    return href, ''


def rewrite_internal_links(src: str) -> str:
    def patch(m: re.Match[str]) -> str:
        prefix, quote, href = m.groups()
        if not href.startswith('/') or href.startswith('//'):
            return m.group(0)
        path, suffix = split_suffix(href)
        target = ko_href(path)
        if target is None:
            return m.group(0)
        return prefix + quote + target + suffix + quote

    return re.sub(r'(<a\b[^>]*?\bhref=)(["\'])([^"\']+)\2', patch, src, flags=re.I)


def shared_entity(frag: str) -> bool:
    """Entity ids every language shares (DECISIONS D-26): the physician, the
    site, the glossary's term set and terms, the calculators."""
    return frag in GLOBAL_ENTITY_FRAGMENTS or frag == '#termset' or frag.startswith(('#term-', '#tool-'))


ZH_LANG_RE = re.compile(r'("inLanguage"\s*:\s*)"zh-(?:Hant-TW|Hant|TW)"')


def chinese_objects(data) -> list[bool]:
    """For each zh inLanguage, in source order: whether its object's url still
    leads to a Chinese page (a page with no Korean version yet), so it stays zh."""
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
                    out.append(route not in (None, '', '/') and not (route == '/ko' or route.startswith('/ko/')))
                walk(value)

    walk(data)
    return out


def rewrite_jsonld_urls(src: str) -> str:
    """Point published page URLs at their Korean route; the site root and the
    shared entity ids (/about#physician, /#website, /tools#tool-… …) stay.
    inLanguage becomes ko except on an object whose url is a Chinese page."""

    def url_patch(m: re.Match[str]) -> str:
        url = m.group(1)
        path, frag = (url.split('#', 1) + [''])[:2]
        frag = '#' + frag if frag else ''
        route = path[len(DOMAIN):] or '/'
        if route == '/' or '?' in route or shared_entity(frag):
            return m.group(0)
        if not has_ko_page(route):
            return m.group(0)
        return '"' + DOMAIN + ko_route_for(clean_route(route)) + frag + '"'

    def block(m: re.Match[str]) -> str:
        body = re.sub(r'"(' + re.escape(DOMAIN) + r'[^"]*)"', url_patch, m.group(2))
        try:
            keep = iter(chinese_objects(json.loads(body)))
        except ValueError:
            keep = iter(())
        body = ZH_LANG_RE.sub(lambda lm: lm.group(0) if next(keep, False) else lm.group(1) + '"ko"', body)
        return m.group(1) + body + m.group(3)

    return re.sub(r'(<script\b[^>]*application/ld\+json[^>]*>)([\s\S]*?)(</script\s*>)', block, src, flags=re.I)


RUNTIME_SOURCE = '_ko_runtime.js'
RUNTIME_FILE = 'assets/ko/ko-runtime.js'
RUNTIME_MARK = '/*KO_RUNTIME_DATA*/{ t: {}, p: [] }'
EXTERNAL_SCRIPT_RE = re.compile(r'<script\b[^>]*\bsrc=')


def runtime_script(root: Path = ROOT) -> str:
    engine = (root / RUNTIME_SOURCE).read_text(encoding='utf-8')
    if engine.count(RUNTIME_MARK) != 1:
        raise SystemExit(f'{RUNTIME_SOURCE} must hold the data marker {RUNTIME_MARK!r} once')
    data = {'t': dict(sorted(runtime_table(root).items())), 'p': sorted(published_routes(root))}
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    # Inside a script: keep "</script" and U+2028/2029 from ending or breaking it.
    text = text.replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    header = '// Generated by _gen_ko_pages.py from _ko_runtime.js and data/ko/site/*.json. Do not edit.\n'
    return header + engine.replace(RUNTIME_MARK, text)


def runtime_tag(script: str) -> str:
    version = hashlib.sha256(script.encode('utf-8')).hexdigest()[:10]
    return f'<script defer src="/{RUNTIME_FILE}?v={version}"></script>'


def add_runtime_script(s: str, tag: str) -> str:
    """The runtime goes first among the external scripts (deferred scripts run in
    document order), so it observes everything page scripts render."""
    m = EXTERNAL_SCRIPT_RE.search(s)
    if not m:
        raise SystemExit('Korean page has no external script to anchor ko-runtime.js')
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


def normalize_text(src: str) -> str:
    """ASCII punctuation in visible text; drop HTML comments in Chinese (build notes)."""
    out = []
    pos = 0
    for m in TOKEN_RE.finditer(src):
        token = m.group(0)
        out.append(korean_punctuation(src[pos:m.start()], re.match(r'<[A-Za-z]', token) is not None))
        out.append('' if token.startswith('<!--') and has_cjk(token) else token)
        pos = m.end()
    out.append(korean_punctuation(src[pos:]))
    return ''.join(out)


def finish_page(src: str, zh_route: str) -> str:
    ko_url = DOMAIN + ko_route_for(zh_route)
    s = re.sub(r'<html\s+lang="[^"]*"', '<html lang="ko"', src, count=1)
    # Inner language tags of translated text (not hreflang).
    s = re.sub(r'(?<![\w-])lang="zh-(?:Hant-TW|Hant|TW)"', 'lang="ko"', s)
    s = re.sub(r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
               lambda m: f'<link rel="canonical" href="{ko_url}" />', s, count=1)
    s = re.sub(r'(<meta\s+property="og:url"\s+content=")[^"]*(")',
               lambda m: m.group(1) + ko_url + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale"\s+content=")[^"]*(")',
               lambda m: m.group(1) + 'ko_KR' + m.group(2), s, count=1, flags=re.I)
    s = re.sub(r'(<meta\s+property="og:locale:alternate"\s+content=")[^"]*(")',
               lambda m: m.group(1) + 'zh_TW' + m.group(2), s, count=1, flags=re.I)
    s = rewrite_jsonld_urls(s)
    # One final newline: a source page's trailing blank lines would be new
    # whitespace errors in a new Korean file (git diff --check).
    return normalize_text(rewrite_internal_links(s)).rstrip('\n') + '\n'



def build(root: Path = ROOT) -> tuple[dict[Path, str], dict[str, list[str]]]:
    pages = source_pages(root)
    common = load_table(COMMON, root)
    outputs: dict[Path, str] = {}
    drift: dict[str, list[str]] = {}
    script = runtime_script(root)
    tag = runtime_tag(script)
    for route in sorted(published_routes(root)):
        lookup = Lookup(route, root, common)
        body = walk(prepare(pages[route].read_text(encoding='utf-8')), lookup)
        if lookup.missing:
            drift[route] = list(dict.fromkeys(lookup.missing))
        page = add_runtime_script(finish_page(body, route), tag)
        # New files: no trailing spaces (git diff --check in the delivery gate).
        outputs[ko_file_for(route, root)] = re.sub(r'[ \t]+(?=\r?\n)', '', page)
    outputs[root / RUNTIME_FILE] = script
    return outputs, drift


def existing_outputs(root: Path = ROOT) -> set[Path]:
    base = root / KO_DIR
    found = set()
    if base.exists():
        found = {p for p in base.rglob('*.html') if 'exam' not in p.relative_to(base).parts[:1]}
    runtime = root / RUNTIME_FILE
    return found | ({runtime} if runtime.exists() else set())


def main(argv: list[str]) -> int:
    check = '--check' in argv
    outputs, drift = build()
    for route, missing in drift.items():
        # A Chinese edit after translation: the page shows that Chinese until
        # the unit is translated again (not a build failure, so CMS edits pass).
        print(f'Korean page {route}: {len(missing)} units not translated (shown in Chinese); '
              f'run python _ko_site.py report --list')
    stale = [p for p, text in outputs.items()
             if not p.exists() or p.read_text(encoding='utf-8') != text]
    orphans = sorted(existing_outputs() - set(outputs))
    if check:
        for p in stale + orphans:
            print(f'stale Korean page: {p.relative_to(ROOT).as_posix()}')
        if stale or orphans:
            print('Run: python _gen_ko_pages.py')
            return 1
        print(f'Korean pages are current ({len(outputs)} pages)')
        return 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(outputs[p])
    for p in orphans:
        p.unlink()
    print(f'Korean pages: {len(outputs)} pages, {len(stale)} written, {len(orphans)} removed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
