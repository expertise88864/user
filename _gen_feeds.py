#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Regenerate sitemap.xml plus RSS / Atom feeds.

The sitemap is derived from actual public HTML files and DN.ARTICLES metadata.
That prevents stale /en/ URLs and articles missing from the JS catalog from
drifting out of the sitemap.
"""

from __future__ import annotations

import html
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from _hans_routes import has_hans_mirror, hans_route_for


def _parse_date_safe(date_str: str, slug: str = "") -> datetime:
    """Parse a DN.ARTICLES date string. CODE_REVIEW — was a bare
    datetime.strptime() that crashed on any malformed date and killed
    the entire build. Now logs the offender and falls back to today
    so the feed still publishes (degraded vs broken).
    """
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        print(f"[feeds] WARN — malformed date for slug={slug!r}: {date_str!r}; "
              f"falling back to today")
        return datetime.now(tz=timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


# CODE_REVIEW — UTF-8 console on Windows (cp950 default crashes on CJK).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).parent
DOMAIN = 'https://chendermatologist.com'
SITE_NAME = 'ChenDermatologist · 皮膚科衛教筆記'
AUTHOR = '陳翊嘉 醫師'
EMAIL = 'expertise88864@gmail.com'


def clean_text(src: str) -> str:
    src = re.sub(r'<[^>]+>', ' ', src)
    return re.sub(r'\s+', ' ', html.unescape(src)).strip()


def route_for_file(path: Path) -> str:
    rel = path.relative_to(ROOT).as_posix()
    if rel == 'index.html':
        return '/'
    if rel.endswith('/index.html'):
        return '/' + rel[:-10].rstrip('/')
    return '/' + rel[:-5]


def file_for_route(route: str) -> Path:
    if route == '/':
        return ROOT / 'index.html'
    if route.endswith('/'):
        return ROOT / route.strip('/') / 'index.html'
    rel = route.strip('/')
    html_file = ROOT / (rel + '.html')
    return html_file if html_file.exists() else ROOT / rel / 'index.html'


def html_meta(path: Path) -> dict[str, str]:
    src = path.read_text(encoding='utf-8')
    title = clean_text(re.search(r'<title>([\s\S]*?)</title>', src, re.I).group(1)) if re.search(r'<title>([\s\S]*?)</title>', src, re.I) else ''
    desc_m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', src, re.I)
    desc = html.unescape(desc_m.group(1)).strip() if desc_m else ''
    date_m = re.search(r'"date(?:Published|Modified)"\s*:\s*"(\d{4}-\d{2}-\d{2})"', src)
    og_m = re.search(r'<meta\s+property="og:image"\s+content="([^"]+)"', src, re.I)
    return {
        'title': title,
        'description': desc,
        'date': date_m.group(1) if date_m else datetime.now(timezone.utc).strftime('%Y-%m-%d'),
        'og': og_m.group(1) if og_m else '',
    }


def existing_match(path: Path, pattern: str, fallback: str) -> str:
    if not path.exists():
        return fallback
    src = path.read_text(encoding='utf-8')
    m = re.search(pattern, src)
    return m.group(1) if m else fallback


def existing_sitemap_lastmods() -> dict[str, str]:
    path = ROOT / 'sitemap.xml'
    if not path.exists():
        return {}
    src = path.read_text(encoding='utf-8')
    out: dict[str, str] = {}
    for m in re.finditer(r'<url>\s*<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>', src):
        out[m.group(1)] = m.group(2)
    return out


def is_indexable(path: Path) -> bool:
    if not path.exists():
        return False
    src = path.read_text(encoding='utf-8')
    robots_m = re.search(r'<meta\s+name="robots"\s+content="([^"]*)"', src, re.I)
    return not (robots_m and 'noindex' in robots_m.group(1).lower())


def parse_article_catalog() -> dict[str, dict[str, str]]:
    from _sync_hub_catalog import load_catalog
    # Use the shared trusted JS-literal reader. Regex truncates escaped
    # apostrophes and cannot read JSON-keyed legacy/new catalog entries.
    return {item['slug']: {'slug': item['slug'], 'title': item['title'],
                          'tag': item.get('tag', ''), 'date': item.get('date', '2026-01-01'),
                          'revised': item.get('revised', ''),
                          'cat': item.get('cat', 'myth')}
            for item in load_catalog(ROOT) if not item.get('unpublished')}


def get_unpublished_slugs() -> set[str]:
    """Read blog-shared.js and return slugs marked unpublished:true."""
    from _sync_hub_catalog import load_catalog
    return {item['slug'] for item in load_catalog(ROOT) if item.get('unpublished')}


def discover_articles() -> list[dict[str, str]]:
    catalog = parse_article_catalog()
    unpublished = get_unpublished_slugs()
    blog_dir = ROOT / 'blog'
    slugs = sorted(
        p.stem for p in blog_dir.glob('*.html')
        if p.name not in {'index.html', 'topics.html'}
    )
    articles = []
    for slug in slugs:
        if slug in unpublished:
            continue  # admin marked this {unpublished:true}; skip from feeds/sitemap
        meta = html_meta(blog_dir / f'{slug}.html')
        row = catalog.get(slug, {
            'slug': slug,
            'title': meta['title'].split('|')[0].strip() or slug,
            'tag': '',
            'date': meta['date'],
            'cat': 'article',
        })
        if not row.get('date'):
            row['date'] = meta['date']
        articles.append(row)
    articles.sort(key=lambda a: a['date'], reverse=True)
    return articles


ARTICLES: list[dict[str, str]] = []

STATIC_PAGES = [
    {'url': '/', 'priority': '1.0', 'changefreq': 'weekly'},
    {'url': '/about', 'priority': '0.8', 'changefreq': 'monthly'},
    {'url': '/blog', 'priority': '0.9', 'changefreq': 'weekly'},
    {'url': '/blog/topics', 'priority': '0.7', 'changefreq': 'monthly'},
    {'url': '/tools', 'priority': '0.8', 'changefreq': 'monthly'},
    {'url': '/glossary', 'priority': '0.7', 'changefreq': 'monthly'},
    {'url': '/cmuh', 'priority': '0.7', 'changefreq': 'weekly'},
    {'url': '/support', 'priority': '0.5', 'changefreq': 'monthly'},
    {'url': '/dashboard', 'priority': '0.5', 'changefreq': 'monthly'},
    {'url': '/notes', 'priority': '0.5', 'changefreq': 'monthly'},
    {'url': '/privacy', 'priority': '0.3', 'changefreq': 'yearly'},
]


def exam_pages() -> list[Path]:
    """Indexable /exam/** pages written by _gen_exam.py, hub first."""
    exam_dir = ROOT / 'exam'
    if not exam_dir.is_dir():
        return []
    pages = sorted(exam_dir.glob('*.html'), key=lambda p: (p.name != 'index.html', p.name))
    return [p for p in pages if is_indexable(p)]


def exam_page_dates() -> dict[str, str]:
    """Route -> dateModified, from the ledger _gen_exam.py keeps (data/exam/page_dates.json)."""
    import json

    path = ROOT / 'data' / 'exam' / 'page_dates.json'
    if not path.exists():
        return {}
    return {route: entry['modified']
            for route, entry in json.loads(path.read_text(encoding='utf-8')).items()}


def en_route_for(zh_url: str) -> str | None:
    """The English URL of a zh page when that English page exists and is indexable.

    DECISIONS D-26 (2026-12-13, supersedes D-17): /en pages are indexed on
    their own -- self canonical, in the sitemap and in every hreflang
    alternate set. A missing or noindex English page has no English URL here.
    """
    en_url = '/en' if zh_url == '/' else '/en' + zh_url
    if zh_url == '/':
        en_file = ROOT / 'en' / 'index.html'
    elif zh_url in ('/blog', '/exam'):
        en_file = ROOT / 'en' / zh_url.strip('/') / 'index.html'
    else:
        en_file = ROOT / 'en' / (zh_url.strip('/') + '.html')
    return en_url if is_indexable(en_file) else None


def translated_route_for(zh_url: str, lang: str) -> str | None:
    """The Korean or Japanese URL of a zh page when that page exists and is indexable
    (DECISIONS D-28, D-30: those pages are indexed on their own, like /en under D-26).

    Site pages (D-29) are written by _gen_ko_pages.py after this runs, so they come
    from the publication manifest and the zh page's own robots (the translated page
    copies them), not from a file that may not exist yet."""
    url = f'/{lang}' if zh_url == '/' else f'/{lang}{zh_url}'
    if zh_url == '/exam' or zh_url.startswith('/exam/'):
        name = 'index' if zh_url == '/exam' else zh_url[len('/exam/'):]
        return url if is_indexable(ROOT / lang / 'exam' / f'{name}.html') else None
    from _ko_site import ko_route_if_published
    return url if ko_route_if_published(zh_url, lang=lang) and is_indexable(file_for_route(zh_url)) else None


def ko_route_for(zh_url: str) -> str | None:
    return translated_route_for(zh_url, 'ko')


def ja_route_for(zh_url: str) -> str | None:
    return translated_route_for(zh_url, 'ja')


DATE_MODIFIED_RE = re.compile(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})')


def _article_date_modified(slug: str) -> str | None:
    """The article page's own dateModified, or None if it has none."""
    path = ROOT / 'blog' / f'{slug}.html'
    if not path.exists():
        return None
    m = DATE_MODIFIED_RE.search(path.read_text(encoding='utf-8', errors='replace'))
    return m.group(1) if m else None


def resolve_og(slug: str) -> str | None:
    static_path = ROOT / 'assets' / 'og' / f'{slug}.png'
    if static_path.exists():
        return f'{DOMAIN}/assets/og/{slug}.png'
    meta = html_meta(ROOT / 'blog' / f'{slug}.html')
    return meta['og'] or None


def emit_url(out: list[str], loc: str, lastmod: str, changefreq: str, priority: str,
             alternates: dict[str, str] | None = None, image: str | None = None,
             image_title: str | None = None, image_caption: str | None = None) -> None:
    out.append('  <url>')
    out.append(f'    <loc>{DOMAIN}{loc}</loc>')
    out.append(f'    <lastmod>{lastmod}</lastmod>')
    out.append(f'    <changefreq>{changefreq}</changefreq>')
    out.append(f'    <priority>{priority}</priority>')
    if alternates:
        for lang, href in alternates.items():
            out.append(f'    <xhtml:link rel="alternate" hreflang="{lang}" href="{DOMAIN}{href}"/>')
    if image:
        out.append('    <image:image>')
        # First unescape any HTML entities in the source (og:image content
        # already has &amp; encoded), then re-encode for XML. Without the
        # unescape step we double-encode `&` → `&amp;amp;` which breaks
        # the OG image URL when Google's image fetcher parses it.
        clean_image = html.unescape(image).replace('&', '&amp;')
        out.append(f'      <image:loc>{clean_image}</image:loc>')
        if image_title:
            out.append(f'      <image:title>{html.escape(image_title)}</image:title>')
        # SEO_AUDIT C3 — Google supports <image:caption> for richer
        # image-search context. We use the article meta description
        # (already SEO-tuned) — capped at 200 chars so it doesn't
        # bloat the sitemap.
        if image_caption:
            cap = image_caption[:200].rstrip() + ('…' if len(image_caption) > 200 else '')
            out.append(f'      <image:caption>{html.escape(cap)}</image:caption>')
        out.append('    </image:image>')
    out.append('  </url>')


def alternates_for(zh_url: str, en_url: str | None) -> dict[str, str]:
    # Same members as the pages' own hreflang cluster (_gen_en_pages.hreflang_cluster):
    # zh-Hant and zh-Hant-TW and x-default name the zh page.
    alts = {'zh-Hant': zh_url, 'zh-Hant-TW': zh_url, 'x-default': zh_url}
    if en_url:
        alts['en'] = en_url
    ko_url = ko_route_for(zh_url)
    if ko_url:
        alts['ko'] = ko_url
    ja_url = ja_route_for(zh_url)
    if ja_url:
        alts['ja'] = ja_url
    # DECISIONS D-24 — the generated zh-Hans mirror is an indexable alternate.
    hans = hans_route_for_sitemap(zh_url)
    if hans:
        alts['zh-Hans'] = hans
    return alts


def hans_route_for_sitemap(zh_url: str) -> str | None:
    return hans_route_for(zh_url) if has_hans_mirror(zh_url) else None


def build_sitemap() -> str:
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    current_lastmods = existing_sitemap_lastmods()
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]

    for p in STATIC_PAGES:
        zh = p['url']
        zh_file = file_for_route(zh)
        if not zh_file.exists():
            continue
        # SEO_AUDIT — skip noindex pages from sitemap (e.g., /notes is
        # currently noindex while content is being drafted). The
        # sitemap audit gate ALSO catches this; mirror its rule here.
        if not is_indexable(zh_file):
            continue
        en = en_route_for(zh)
        emit_url(out, zh, current_lastmods.get(f'{DOMAIN}{zh}', today), p['changefreq'], p['priority'], alternates_for(zh, en))

    # Board-exam review section (generated by _gen_exam.py). Its English pages under
    # en/exam/ are listed further down with the other /en URLs (D-26).
    # <lastmod> is the page's own dateModified from _gen_exam.py's committed date
    # ledger, which moves only when the page's visible content changes. It used to
    # reuse the first-seen date forever, so 228 of 238 exam URLs kept claiming
    # 2026-10-14 while their content changed through 2026-10-28.
    exam_dates = exam_page_dates()
    for exam_file in exam_pages():
        route = '/exam' if exam_file.name == 'index.html' else f'/exam/{exam_file.stem}'
        priority = '0.6' if route == '/exam' else '0.4'
        if route not in exam_dates:
            raise SystemExit(f'{route} has no entry in data/exam/page_dates.json; run python _gen_exam.py')
        emit_url(out, route, exam_dates[route], 'monthly', priority, alternates_for(route, en_route_for(route)))

    for a in ARTICLES:
        zh = f'/blog/{a["slug"]}'
        en = en_route_for(zh)
        # SEO_AUDIT C3 — also include caption from the article meta
        # description for richer image-search context.
        zh_meta = html_meta(ROOT / 'blog' / f'{a["slug"]}.html')
        # CODE_REVIEW TD-06 — normalize article lastmod through the same
        # _parse_date_safe guard the RSS/Atom pubDates use. A malformed
        # date in DN.ARTICLES would otherwise flow raw into <lastmod> and
        # produce an invalid W3C datetime. Valid dates round-trip identically.
        #
        # CODE_REVIEW SEO-3 — the value used to be a['date'], the article's
        # PUBLICATION date from DN.ARTICLES. <lastmod> means last modified, so
        # the sitemap was telling crawlers nothing had changed since May while
        # the pages' own dateModified said otherwise: two contradictory
        # freshness signals for the same URL. It now reads the page's
        # dateModified, which _normalize_date_modified derives from the prose
        # itself, and falls back to the publication date when a page has none.
        lastmod_src = _article_date_modified(a['slug']) or a['date']
        lastmod = _parse_date_safe(lastmod_src, a.get('slug', '')).strftime('%Y-%m-%d')
        emit_url(
            out, zh, lastmod, 'monthly', '0.8',
            alternates_for(zh, en),
            image=resolve_og(a['slug']),
            image_title=a['title'],
            image_caption=zh_meta.get('description') or '',
        )

    # zh-Hans mirror URLs (DECISIONS D-24): same lastmod as the zh-Hant page
    # they are generated from, one step lower priority, same alternate set.
    for p in STATIC_PAGES:
        zh = p['url']
        hans = hans_route_for_sitemap(zh)
        if not hans or not file_for_route(zh).exists() or not is_indexable(file_for_route(zh)):
            continue
        emit_url(out, hans, current_lastmods.get(f'{DOMAIN}{zh}', today), p['changefreq'],
                 f'{max(float(p["priority"]) - 0.1, 0.1):.1f}', alternates_for(zh, en_route_for(zh)))

    for a in ARTICLES:
        zh = f'/blog/{a["slug"]}'
        hans = hans_route_for_sitemap(zh)
        if not hans:
            continue
        lastmod_src = _article_date_modified(a['slug']) or a['date']
        lastmod = _parse_date_safe(lastmod_src, a.get('slug', '')).strftime('%Y-%m-%d')
        emit_url(out, hans, lastmod, 'monthly', '0.7', alternates_for(zh, en_route_for(zh)))

    for exam_file in exam_pages():
        route = '/exam' if exam_file.name == 'index.html' else f'/exam/{exam_file.stem}'
        emit_url(out, hans_route_for(route), exam_dates[route], 'monthly', '0.5' if route == '/exam' else '0.3',
                 alternates_for(route, en_route_for(route)))

    # English URLs (DECISIONS D-26): same lastmod as the zh page they are
    # generated from, one step lower priority, same alternate set.
    for p in STATIC_PAGES:
        zh = p['url']
        en = en_route_for(zh)
        if not en or not is_indexable(file_for_route(zh)):
            continue
        emit_url(out, en, current_lastmods.get(f'{DOMAIN}{zh}', today), p['changefreq'],
                 f'{max(float(p["priority"]) - 0.1, 0.1):.1f}', alternates_for(zh, en))

    for exam_file in exam_pages():
        route = '/exam' if exam_file.name == 'index.html' else f'/exam/{exam_file.stem}'
        en = en_route_for(route)
        if not en:
            continue
        emit_url(out, en, exam_dates[route], 'monthly', '0.5' if route == '/exam' else '0.3',
                 alternates_for(route, en))

    for a in ARTICLES:
        zh = f'/blog/{a["slug"]}'
        en = en_route_for(zh)
        if not en:
            continue
        lastmod_src = _article_date_modified(a['slug']) or a['date']
        lastmod = _parse_date_safe(lastmod_src, a.get('slug', '')).strftime('%Y-%m-%d')
        emit_url(out, en, lastmod, 'monthly', '0.7', alternates_for(zh, en))

    # Korean and Japanese URLs (DECISIONS D-28, D-30): listed like the English ones, only where
    # the page exists and is indexable (pages still pending translation are noindex).
    for lang in ('ko', 'ja'):
        for p in STATIC_PAGES:
            zh = p['url']
            url = translated_route_for(zh, lang)
            if not url or not is_indexable(file_for_route(zh)):
                continue
            emit_url(out, url, current_lastmods.get(f'{DOMAIN}{zh}', today), p['changefreq'],
                     f'{max(float(p["priority"]) - 0.1, 0.1):.1f}', alternates_for(zh, en_route_for(zh)))

        for exam_file in exam_pages():
            route = '/exam' if exam_file.name == 'index.html' else f'/exam/{exam_file.stem}'
            url = translated_route_for(route, lang)
            if not url:
                continue
            emit_url(out, url, exam_dates[route], 'monthly', '0.5' if route == '/exam' else '0.3',
                     alternates_for(route, en_route_for(route)))

        for a in ARTICLES:
            zh = f'/blog/{a["slug"]}'
            url = translated_route_for(zh, lang)
            if not url:
                continue
            lastmod_src = _article_date_modified(a['slug']) or a['date']
            lastmod = _parse_date_safe(lastmod_src, a.get('slug', '')).strftime('%Y-%m-%d')
            emit_url(out, url, lastmod, 'monthly', '0.7', alternates_for(zh, en_route_for(zh)))

    out.append('</urlset>')
    return '\n'.join(out) + '\n'


def build_rss() -> str:
    fallback = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')
    today = existing_match(ROOT / 'blog' / 'feed.xml', r'<lastBuildDate>([^<]+)</lastBuildDate>', fallback)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">',
        '  <channel>',
        f'    <title>{html.escape(SITE_NAME)}</title>',
        f'    <link>{DOMAIN}/</link>',
        '    <description>皮膚科衛教與學習筆記，整理常見皮膚疾病、治療選項與醫學指引。</description>',
        '    <language>zh-Hant-TW</language>',
        f'    <lastBuildDate>{today}</lastBuildDate>',
        f'    <atom:link href="{DOMAIN}/blog/feed.xml" rel="self" type="application/rss+xml"/>',
        '    <generator>DermNotes auto-feed</generator>',
    ]
    for a in ARTICLES[:30]:
        d = _parse_date_safe(a['date'], a.get('slug', ''))
        rfc822 = d.strftime('%a, %d %b %Y 00:00:00 +0000')
        out += [
            '    <item>',
            f'      <title>{html.escape(a["title"])}</title>',
            f'      <link>{DOMAIN}/blog/{a["slug"]}</link>',
            f'      <guid isPermaLink="true">{DOMAIN}/blog/{a["slug"]}</guid>',
            f'      <pubDate>{rfc822}</pubDate>',
            f'      <dc:creator>{AUTHOR}</dc:creator>',
            f'      <category>{html.escape(a.get("tag", ""))}</category>',
            f'      <description>{html.escape(a["title"])} | ChenDermatologist 皮膚科衛教筆記</description>',
            '    </item>',
        ]
    out += ['  </channel>', '</rss>']
    return '\n'.join(out) + '\n'


def build_atom() -> str:
    fallback = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    today = existing_match(ROOT / 'blog' / 'atom.xml', r'<updated>([^<]+)</updated>', fallback)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="zh-Hant-TW">',
        f'  <title>{html.escape(SITE_NAME)}</title>',
        f'  <link href="{DOMAIN}/" rel="alternate"/>',
        f'  <link href="{DOMAIN}/blog/atom.xml" rel="self"/>',
        f'  <id>{DOMAIN}/</id>',
        f'  <updated>{today}</updated>',
        '  <author>',
        f'    <name>{AUTHOR}</name>',
        f'    <email>{EMAIL}</email>',
        '  </author>',
        '  <generator uri="https://chendermatologist.com">DermNotes auto-feed</generator>',
    ]
    for a in ARTICLES[:30]:
        d = _parse_date_safe(a['date'], a.get('slug', ''))
        iso = d.strftime('%Y-%m-%dT00:00:00Z')
        # A rewritten article keeps its first publication in <published> and
        # announces the rewrite through <updated> (catalog `revised`).
        updated = (_parse_date_safe(a['revised'], a.get('slug', '')).strftime('%Y-%m-%dT00:00:00Z')
                   if a.get('revised') else iso)
        out += [
            '  <entry>',
            f'    <title>{html.escape(a["title"])}</title>',
            f'    <link href="{DOMAIN}/blog/{a["slug"]}" rel="alternate"/>',
            f'    <id>{DOMAIN}/blog/{a["slug"]}</id>',
            f'    <updated>{updated}</updated>',
            f'    <published>{iso}</published>',
            f'    <category term="{html.escape(a.get("tag", ""))}"/>',
            f'    <summary>{html.escape(a["title"])} | ChenDermatologist 皮膚科衛教筆記</summary>',
            '  </entry>',
        ]
    out.append('</feed>')
    return '\n'.join(out) + '\n'


def main() -> None:
    global ARTICLES
    ARTICLES = discover_articles()
    (ROOT / 'sitemap.xml').write_text(build_sitemap(), encoding='utf-8')
    print(f'Wrote sitemap.xml ({len(ARTICLES)} articles + {len(STATIC_PAGES)} static candidates)')
    (ROOT / 'blog').mkdir(exist_ok=True)
    (ROOT / 'blog' / 'feed.xml').write_text(build_rss(), encoding='utf-8')
    print(f'Wrote blog/feed.xml ({min(30, len(ARTICLES))} items)')
    (ROOT / 'blog' / 'atom.xml').write_text(build_atom(), encoding='utf-8')
    print(f'Wrote blog/atom.xml ({min(30, len(ARTICLES))} items)')


if __name__ == '__main__':
    main()
