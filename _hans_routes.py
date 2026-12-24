#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared route rules for the generated zh-Hans mirror (DECISIONS D-24).

The mirror covers the same pages as the /en mirror: the public root pages,
every blog/*.html page and, since 2026-12-16 (D-31), the board-exam section.

zh route            zh-Hans route          output file
/                   /zh-hans               zh-hans/index.html
/about              /zh-hans/about         zh-hans/about.html
/blog               /zh-hans/blog          zh-hans/blog/index.html
/blog/<slug>        /zh-hans/blog/<slug>   zh-hans/blog/<slug>.html
/exam               /zh-hans/exam          zh-hans/exam/index.html
/exam/<page>        /zh-hans/exam/<page>   zh-hans/exam/<page>.html
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent
HANS_DIR = 'zh-hans'
HANS_PREFIX = '/' + HANS_DIR
# Root pages that are application shells, drafts or utilities, not content.
# Same exclusions as _gen_en_pages.SKIP. cmuh.html (D-36) is zh-Hant only: its data and
# its script's text are in Traditional Chinese.
SKIP_ROOT = {'cmuh.html', '404.html', 'offline.html', 'admin.html', 'notes.html', 'reset-sw.html'}


def unpublished_slugs(root: Path = ROOT) -> set[str]:
    # Hidden articles (DN.ARTICLES unpublished:true) stay zh-Hant only, as they
    # do for /en (_gen_en_pages skips them too).
    from _sync_hub_catalog import load_catalog
    return {item['slug'] for item in load_catalog(root) if item.get('unpublished')}


def source_files(root: Path = ROOT) -> list[Path]:
    """zh-Hant source pages that get a zh-Hans mirror, in a stable order."""
    files = [p for p in sorted(root.glob('*.html')) if p.name not in SKIP_ROOT]
    hidden = unpublished_slugs(root)
    files += [p for p in sorted((root / 'blog').glob('*.html')) if p.stem not in hidden]
    files += sorted((root / 'exam').glob('*.html'))
    return files


def zh_route_for_file(path: Path, root: Path = ROOT) -> str:
    rel = path.relative_to(root).as_posix()
    if rel == 'index.html':
        return '/'
    if rel.endswith('/index.html'):
        return '/' + rel[:-len('/index.html')]
    return '/' + rel[:-len('.html')]


def hans_route_for(zh_route: str) -> str:
    return HANS_PREFIX if zh_route == '/' else HANS_PREFIX + zh_route


def hans_file_for(zh_route: str, root: Path = ROOT) -> Path:
    if zh_route == '/':
        return root / HANS_DIR / 'index.html'
    if zh_route in ('/blog', '/exam'):
        return root / HANS_DIR / zh_route[1:] / 'index.html'
    return root / HANS_DIR / (zh_route.strip('/') + '.html')


def mirrored_routes(root: Path = ROOT) -> set[str]:
    return {zh_route_for_file(p, root) for p in source_files(root)}


def has_hans_mirror(zh_route: str, root: Path = ROOT) -> bool:
    clean = zh_route.split('?', 1)[0].split('#', 1)[0]
    if clean != '/' and clean.endswith('/'):
        clean = clean.rstrip('/')
    if clean.endswith('.html'):
        clean = clean[:-len('.html')]
        if clean.endswith('/index'):
            clean = clean[:-len('/index')] or '/'
    return clean in _mirrored_cache(root)


_CACHE: dict[Path, frozenset[str]] = {}


def _mirrored_cache(root: Path) -> frozenset[str]:
    if root not in _CACHE:
        _CACHE[root] = frozenset(mirrored_routes(root))
    return _CACHE[root]
