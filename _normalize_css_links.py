#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Normalize local CSS links to CSP-friendly stylesheet links."""

from __future__ import annotations

import hashlib
import os
import re
import html
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from _html_scan import iter_tags, tag_name, attributes, blank_script_style, mask_inert_regions
from _site_html import site_html_files
from _regen_fixed_points import FixedPoints


ROOT = os.path.dirname(os.path.abspath(__file__))
ASSET_VERSION = "202612280200"
# Browsers keep the icons for 30 days (vercel.json). Raise this only when _gen_logo.py draws
# something else; sw.js and manifest.json carry the same number.
ICON_VERSION = "2"
ICON_RE = re.compile(r'((?:href|src)="/(?:icon\.svg|icon-\d+\.png|favicon\.ico|apple-touch-icon\.png))(?:\?v=\d+)?"')


def normalize_text_color_utilities(src: str) -> str:
    """Repair the mini stylesheet's three known color-valued text utilities.

    Arbitrary text values can represent sizes or colors. These existing site
    tokens are colors; leave numeric sizes and other custom variables alone.
    """
    for variable in ('muted', 'teal-deep', 'ink-2'):
        selector = '.text-\\[var\\(--' + variable + '\\)\\]'
        src = src.replace(selector + '{font-size:var(--' + variable + ')}',
                          selector + '{color:var(--' + variable + ')}')
    return src


FONT_LOADER_RE = re.compile(
    r'<script\b[^>]*src="/assets/inline/font-loader\.js(?:\?v=\d+)?"[^>]*></script>')


# The reader's theme, set before anything is painted; same rule as DN.initDarkMode (blog-shared.js).
THEME_SCRIPT = (
    '<script id="dn-theme">(function(){var t;try{t=localStorage.getItem(\'dn-theme\')}catch(e){}'
    "if(t!=='dark'&&t!=='light')t=window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';"
    "document.documentElement.setAttribute('data-theme',t)})();</script>"
)
THEME_SCRIPT_RE = re.compile(r'<script id="dn-theme">[^<]*</script>')


def normalize_theme_script(src: str) -> str:
    """Pages that run DN.initBlog follow the reader's theme from the first paint (D-40).

    It stands beside the font loader, which every such page has. The others (404, support,
    offline) have no theme and stay light, and so does the editor (see the caller).
    """
    src = THEME_SCRIPT_RE.sub('', src)
    if 'DN.initBlog(' not in src and '/assets/inline/dn-init.js' not in src:
        return src
    return FONT_LOADER_RE.sub(lambda m: THEME_SCRIPT + m.group(0), src, count=1)


def normalize_font_loading(src: str) -> str:
    """Text uses the reader's own fonts; web fonts never block the first paint.

    The loader script also marks where _inject_heading_font.py puts the page's heading
    font. A page that has neither a Google Fonts link nor the loader stays without both.
    """
    src = re.sub(r'<noscript><link\b[^>]*data-dn-fonts-fallback[^>]*></noscript>', '', src)
    loader = f'<script defer src="/assets/inline/font-loader.js?v={ASSET_VERSION}"></script>'
    found = FONT_LOADER_RE.search(src)
    loader_added = found is not None
    if found:
        src = src[:found.start()] + loader + FONT_LOADER_RE.sub('', src[found.end():])
    edits = []
    for offset, tag in iter_tags(mask_inert_regions(blank_script_style(src))):
        attrs = attributes(tag)
        if tag_name(tag) != 'link' or attrs.get('rel') != 'stylesheet':
            continue
        url = html.unescape(attrs.get('href', ''))
        if not url.startswith('https://fonts.googleapis.com/css2?'):
            continue
        # One file with only this page's heading characters (_inject_heading_font.py).
        if 'data-dn-serif' in attrs:
            continue
        # CJK unicode-range webfont shards caused dozens of downloads and
        # repeated whole-page layout. Inter arrived too late for a first visit and
        # changed the text from the second page on (D-39). Both are system fonts now.
        parts = urlsplit(url)
        query = [(key, value) for key, value in parse_qsl(parts.query)
                 if not (key == 'family' and value.split(':')[0] in ('Inter', 'Noto Sans TC', 'Noto Serif TC'))]
        if not any(key == 'family' for key, _ in query):
            edits.append((offset, offset + len(tag), '' if loader_added else loader))
            loader_added = True
            continue
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        attrs['href'] = url
        attrs['media'] = 'print'
        attrs['data-dn-fonts'] = ''
        rendered = '<link' + ''.join(
            f' {key}="{html.escape(html.unescape(value), quote=True)}"'
            for key, value in attrs.items()) + '>'
        rendered += ('<noscript><link rel="stylesheet" href="'
                     + html.escape(url, quote=True) + '" data-dn-fonts-fallback=""></noscript>')
        # Keep the loader beside its stylesheet. Other generators append
        # head entries, so placing it at </head> makes rebuild order drift.
        if not loader_added:
            rendered = loader + rendered
            loader_added = True
        edits.append((offset, offset + len(tag), rendered))
    for start, end, replacement in reversed(edits):
        src = src[:start] + replacement + src[end:]
    return src

PRELOAD_TW_MINI_RE = re.compile(
    r'<link\s+rel="preload"\s+as="style"\s+href="([^"]*tw-mini\.css[^"]*)"\s+'
    r'onload="this\.onload=null;this\.rel=\'stylesheet\'"\s*/?>'
    r'\s*<noscript><link\s+rel="stylesheet"\s+href="\1"\s*/?></noscript>',
    re.IGNORECASE,
)
PRELOAD_TW_MINI_SINGLE_RE = re.compile(
    r'<link\s+rel="preload"\s+as="style"\s+href="([^"]*tw-mini\.css[^"]*)"\s+'
    r'onload="this\.onload=null;this\.rel=\'stylesheet\'"\s*/?>',
    re.IGNORECASE,
)
PRELOAD_GOOGLE_FONTS_RE = re.compile(
    r'\s*<link\s+rel="preload"\s+as="style"\s+href="https://fonts\.googleapis\.com/css2\?[^"]+"\s*/?>',
    re.IGNORECASE,
)
FONT_PRECONNECT_RE = re.compile(
    r'<link\s+rel="preconnect"\s+href="https://fonts\.(?:googleapis|gstatic)\.com"(?:\s+crossorigin)?\s*/?>',
    re.IGNORECASE,
)
PRELOAD_BLOG_SHARED_RE = re.compile(
    r'\s*<link\s+rel="(?:modulepreload|preload)"(?:\s+as="script")?\s+href="[^"]*blog-shared(?:\.min)?\.js[^"]*"\s*/?>',
    re.IGNORECASE,
)
BLOG_SHARED_SCRIPT_RE = re.compile(
    r'\s*<script\s+src="[^"]*/blog/blog-shared(?:\.min)?\.js[^"]*"\s+defer></script>',
    re.IGNORECASE,
)
ARTICLE_AD_RE = re.compile(r'<script defer src="/assets/inline/article-ad\.js[^"]*"></script>')
BLOG_SHARED_SRC_RE = re.compile(r'(/blog/blog-shared\.min\.js)(?:\?v=\d+)?')
TW_MINI_SRC_RE = re.compile(r"(/assets/tw-mini\.css)(?:\?v=\d+)?(?=[\"'])")
SHARED_CSS_SRC_RE = re.compile(r'(/assets/dn-(?:below-fold|print)\.css)(?:\?v=\d+)?')
DRAWINGS_SRC_RE = re.compile(r'(/assets/tiles\.svg)(?:\?v=\d+)?(?=#)')
INLINE_SCRIPT_SRC_RE = re.compile(r'(/assets/inline/[a-z0-9-]+\.js)(?:\?v=\d+)?', re.I)


def html_files() -> list[str]:
    return [str(path) for path in site_html_files(ROOT)]


def normalize_file(path: str, fixed_points: FixedPoints | None = None) -> bool:
    with open(path, 'r', encoding='utf-8') as fp:
        src = fp.read()
    # Text this build already proved unchanged by this function: skip it.
    # See _regen_fixed_points.py; output bytes are identical either way.
    if fixed_points is not None and fixed_points.unchanged_since_proven(path, src):
        return False
    next_src = PRELOAD_TW_MINI_RE.sub(
        lambda m: f'<link rel="stylesheet" href="{m.group(1)}">',
        src,
    )
    next_src = PRELOAD_TW_MINI_SINGLE_RE.sub(
        lambda m: f'<link rel="stylesheet" href="{m.group(1)}">',
        next_src,
    )
    next_src = PRELOAD_GOOGLE_FONTS_RE.sub("", next_src)
    next_src = normalize_font_loading(next_src)
    if os.path.relpath(path, ROOT).split(os.sep)[0] not in ('admin.html', 'admin'):
        next_src = normalize_theme_script(next_src)
    tags = list(iter_tags(mask_inert_regions(blank_script_style(next_src))))
    is_article = any(tag_name(tag) == 'article' and not tag.startswith('</') for _, tag in tags)
    has_shared_css = any(tag_name(tag) == 'link' and
                         attributes(tag).get('href', '').split('?')[0] == '/assets/dn-below-fold.css'
                         for _, tag in tags)
    if is_article and not has_shared_css:
        next_src = next_src.replace('</head>',
            f'<link rel="stylesheet" href="/assets/dn-below-fold.css?v={ASSET_VERSION}" id="dn-below-fold-css"></head>', 1)
    next_src = PRELOAD_BLOG_SHARED_RE.sub("", next_src)
    next_src = BLOG_SHARED_SRC_RE.sub(rf"\1?v={ASSET_VERSION}", next_src)
    next_src = TW_MINI_SRC_RE.sub(rf"\1?v={ASSET_VERSION}", next_src)
    next_src = SHARED_CSS_SRC_RE.sub(rf"\1?v={ASSET_VERSION}", next_src)
    next_src = DRAWINGS_SRC_RE.sub(rf"\1?v={ASSET_VERSION}", next_src)
    next_src = ICON_RE.sub(rf'\1?v={ICON_VERSION}"', next_src)
    next_src = INLINE_SCRIPT_SRC_RE.sub(rf"\1?v={ASSET_VERSION}", next_src)
    # No ads (D-43): an article written while they were on loses its script tag.
    next_src = ARTICLE_AD_RE.sub('', next_src)
    # 2026-05-25 — old heuristic was: "if DN.initBlog is not in the HTML
    # source, the blog-shared.min.js script must be unused, so strip it."
    # That broke after audit follow-up E extracted the inline DN.initBlog
    # bootstrap to /assets/inline/dn-init.js — `DN.initBlog`
    # is now in the external file, not the HTML, so this heuristic
    # silently stripped blog-shared.min.js from 80+ articles.
    # New rule: only strip blog-shared.min.js if NEITHER `DN.initBlog`
    # NOR the inline DN-init bootstrap reference appears. The extracted
    # bootstrap file MUST be the same name shipped from
    # _extract_inline_scripts (rename it together with this check).
    has_dn_init = (
        "DN.initBlog" in next_src
        or "/assets/inline/dn-init.js" in next_src
    )
    if not has_dn_init:
        next_src = BLOG_SHARED_SCRIPT_RE.sub("", next_src)
    seen_fonts: set[str] = set()

    def keep_first_font_preconnect(match: re.Match[str]) -> str:
        tag = match.group(0)
        key = "gstatic" if "fonts.gstatic.com" in tag else "googleapis"
        if key in seen_fonts:
            return ""
        seen_fonts.add(key)
        return tag

    next_src = FONT_PRECONNECT_RE.sub(keep_first_font_preconnect, next_src)
    if next_src == src:
        if fixed_points is not None:
            fixed_points.record_unchanged(path, src)
        return False
    with open(path, 'w', encoding='utf-8') as fp:
        fp.write(next_src)
    if fixed_points is not None:
        fixed_points.forget(path)
    return True


CMUH_ASSET_RE = re.compile(r'(/assets/cmuh/app\.(?:css|js))(?:\?v=[0-9a-f]+)?(?=")')


def normalize_cmuh_assets() -> bool:
    """/cmuh: one version for its stylesheet, script and data files, from their content.

    The script requests the JSON files with its own ?v=, so any change to one of
    them gives every file of the section a new URL (they are cached as immutable).
    """
    path = os.path.join(ROOT, 'cmuh.html')
    if not os.path.exists(path):  # the partial trees of the maintenance tests
        return False
    digest = hashlib.sha256()
    folder = os.path.join(ROOT, 'assets', 'cmuh')
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), 'rb') as fp:
            digest.update(name.encode() + b'\0' + fp.read().replace(b'\r\n', b'\n'))
    with open(path, 'r', encoding='utf-8') as fp:
        src = fp.read()
    next_src, count = CMUH_ASSET_RE.subn(rf'\1?v={digest.hexdigest()[:12]}', src)
    if count != 2:
        raise SystemExit(f'cmuh.html should load its stylesheet and its script once each, found {count}')
    if next_src == src:
        return False
    with open(path, 'w', encoding='utf-8') as fp:
        fp.write(next_src)
    return True


JS_LOADER_RE = re.compile(
    r"(/blog/blog-(?:shared|support|hub|article-reading|diagrams|calculators|article-visuals|article-footer|search|lang)\.min\.js\?v=)(\d+)"
)


def normalize_js_loaders() -> int:
    """Bump ?v= asset version inside JS source files that issue dynamic <script> tags.

    Without this, HTML (normalized above) and JS sources can drift, which
    _check_runtime_smoke.py blocks. Targets both .js and .min.js so a partial
    minify state doesn't leave the .min.js stale.
    """
    targets = [
        os.path.join(ROOT, 'blog', name)
        for name in (
            'blog-shared.js',
            'blog-shared.min.js',
            'blog-article-reading.js',
            'blog-article-reading.min.js',
        )
    ]
    changed = 0
    for path in targets:
        if not os.path.exists(path):
            continue
        with open(path, 'r', encoding='utf-8') as fp:
            src = fp.read()
        next_src = JS_LOADER_RE.sub(lambda m: m.group(1) + ASSET_VERSION, src)
        if next_src != src:
            with open(path, 'w', encoding='utf-8') as fp:
                fp.write(next_src)
            changed += 1
    return changed


def main() -> None:
    paths = html_files()
    css_path = os.path.join(ROOT, 'assets', 'tw-mini.css')
    if os.path.exists(css_path):
        with open(css_path, 'r', encoding='utf-8') as fp:
            css = fp.read()
        next_css = normalize_text_color_utilities(css)
        if next_css != css:
            with open(css_path, 'w', encoding='utf-8') as fp:
                fp.write(next_css)
            print('Normalized mini stylesheet text-color utilities')
    fixed_points = FixedPoints('_normalize_css_links', ROOT)
    changed = sum(1 for path in paths if normalize_file(path, fixed_points))
    fixed_points.save()
    print(f'Normalized CSS links in {changed} files')
    if normalize_cmuh_assets():
        print('Normalized the asset version of cmuh.html')
    js_changed = normalize_js_loaders()
    if js_changed:
        print(f'Normalized JS dynamic-loader asset-version in {js_changed} files')


if __name__ == '__main__':
    main()
