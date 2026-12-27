"""Keep public article cards in raw HTML; JavaScript only enhances navigation.

Preserve artwork and explicit editorial overrides while reconciling metadata
with the catalog. Remove unpublished cards from hubs.
Run before EN generation. --check verifies both language mirrors without writes.
"""
from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
HUBS = {"index.html": "dn-article-list", "blog/index.html": "articleList"}
OVERRIDE_FIELDS = {"title", "title_en", "tag", "tag_en"}
# Every card shows a category chip and a topic chip. Editorial category
# labels already on a card are preserved; a card without one reuses the same
# article's label from the other hub, else this default for its catalog cat
# (names match the existing hand-authored cards).
CATEGORY_CHIPS = {
    "myth": ("cat-myth", "迷思澄清", "Myth-busting"),
    "rx": ("cat-rx", "處方用藥", "Prescription"),
    "product": ("cat-product", "產品介紹", "Products"),
    "research": ("cat-rx", "最新研究", "Latest Research"),
    "note": ("cat-rx", "學習筆記", "Study notes"),
}
CATEGORY_CHIP_RE = re.compile(r'<span\b[^>]*\bclass="chip (cat-[a-z]+)"[^>]*>([\s\S]*?)</span>', re.I)
TOPIC_CHIP_RE = re.compile(r'<span\b[^>]*class="chip tag"[^>]*>[\s\S]*?</span>', re.I)
META_OPEN_RE = re.compile(r'<div\b[^>]*\bclass="al-meta"[^>]*>', re.I)
# The approved drawings (assets/tiles.svg, D-49). An article takes the drawing of the first
# topic listed here that it belongs to; a topic without a fitting drawing shows plain skin
# rather than another disease. ARTICLE_PICTURES overrides single articles.
TOPIC_PICTURES = {
    "帶狀疱疹 / 皮蛇": "zoster", "病毒疣 / HPV": "wart", "蕁麻疹": "urticaria", "手部濕疹": "hand",
    "口周皮膚炎": "mouth", "類天疱瘡": "blister", "指甲": "nail", "香港腳 / 灰指甲": "tinea",
    "落髮 / 圓禿": "hair", "肝斑 / 美白": "pigment", "痘痘 / 痘疤": "acne", "生物製劑": "biologics",
    "乾癬": "psoriasis", "接觸性皮膚炎": "dermatitis", "異位性皮膚炎 / 濕疹": "dermatitis",
    "類固醇藥膏": "cream", "酸類 / A 酸": "cream", "防曬": "cream",
}
ARTICLE_PICTURES = {
    "warts-overview": "plantar", "tinea-myths": "tinea", "psoriasis-overview": "psoriasis",
    "atopic-dermatitis-overview": "dermatitis", "contact-dermatitis": "dermatitis",
    "topical-steroids-guide": "cream", "psoriasis-biologic-monitoring": "lab",
    "hidradenitis-suppurativa": "plain",
}
CATEGORY_PICTURES = {"皮膚炎與過敏": "dermatitis", "痘痘與毛囊": "acne", "感染": "wart", "頭髮指甲": "hair",
                     "色素與腫瘤": "pigment", "治療與用藥": "cream"}
# Listed once in the index of all articles, by default under the first topic that names them. Exceptions:
# two belong to treatment, and nails deformed by shoes and foot shape are not an infection (owner, 2026-12-27).
INDEX_CATEGORY = {"biologics-overview": "治療與用藥", "topical-steroids-guide": "治療與用藥",
                  "toenail-mechanical-disorders": "頭髮指甲"}
PICTURE_RE = re.compile(r'<div\b[^>]*\bclass="al-(?:icon|pic)\b[^"]*"[^>]*>[\s\S]*?</div>\s*')


def attribute(tag: str, name: str) -> str | None:
    match = re.search(rf'''\s{re.escape(name)}\s*=\s*"([^"]*)"''', tag, flags=re.I)
    return html.unescape(match[1]) if match else None


def card_category_chip(card: str) -> tuple[str, str, str] | None:
    """Return (class, zh, en) of a card's existing category chip."""
    match = CATEGORY_CHIP_RE.search(card)
    if not match:
        return None
    opening = match[0][:match[0].index(">") + 1]
    zh = attribute(opening, "data-zh") or html.unescape(re.sub(r"<[^>]+>", "", match[2])).strip()
    en = attribute(opening, "data-en") or zh
    return match[1], zh, en


def category_chip(item: dict, language: str = "zh", shared: tuple[str, str, str] | None = None) -> str:
    css, zh, en = shared or CATEGORY_CHIPS.get(item.get("cat") or "note", CATEGORY_CHIPS["note"])
    display = en if language == "en" else zh
    return (f'<span class="chip {html.escape(css, quote=True)}" data-zh="{html.escape(zh, quote=True)}" '
            f'data-en="{html.escape(en, quote=True)}">{html.escape(display)}</span>')


def topic_chip(metadata: dict, language: str = "zh") -> str:
    tag = metadata.get("tag") or ""
    tag_en = metadata.get("tag_en") or tag
    display = tag_en if language == "en" else tag
    return (f'<span class="chip tag" data-zh="{html.escape(tag, quote=True)}" '
            f'data-en="{html.escape(tag_en, quote=True)}" data-dn-text-only="">{html.escape(display)}</span>')


def picture(name: str) -> str:
    from _normalize_css_links import ASSET_VERSION
    return ('<svg viewBox="0 0 240 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
            f'<use href="/assets/tiles.svg?v={ASSET_VERSION}#{name}"/></svg>')


def article_pictures(topics: list[dict]) -> dict[str, str]:
    groups = {tag: slugs for topic in topics for tag, slugs in topic["tags"].items()}
    found = dict(ARTICLE_PICTURES)
    for tag, name in TOPIC_PICTURES.items():
        for slug in groups[tag]:
            found.setdefault(slug, name)
    return found


def set_picture(card: str, name: str) -> str:
    """One drawing at the start of the card, in place of any older inline icon."""
    card = PICTURE_RE.sub("", card, count=1)
    opening = re.match(r"<a\b[^>]*>", card, flags=re.I)
    return f'{opening[0]}<div class="al-pic">{picture(name)}</div>{card[opening.end():].lstrip()}'


ARTICLE_HEAD_RE = re.compile(
    r'(<main\b[^>]*>\s*<section\b[^>]*>\s*)<div class="(?:dn-art-head )?max-w-3xl mx-auto px-5 sm:px-8">'
    r'(\s*)(?:<div class="al-pic">[\s\S]*?</div>)?')


def set_article_picture(source: str, name: str | None) -> str:
    """The drawing of the article's topic in its header. The plain piece of skin says nothing
    about an article by itself, so an article without a drawing of its own has none here."""
    if name == "plain":
        name = None
    head = ARTICLE_HEAD_RE.search(source)
    if head is None:
        if name:
            raise ValueError("article header not found")
        return source
    opening = 'max-w-3xl mx-auto px-5 sm:px-8">' + head[2]
    if name:
        markup = f'<div class="dn-art-head {opening}<div class="al-pic">{picture(name)}</div>'
    else:
        markup = f'<div class="{opening}'
    return source[:head.start()] + head[1] + markup + source[head.end():]


def ensure_chips(card: str, metadata: dict, language: str = "zh",
                 shared: tuple[str, str, str] | None = None) -> str:
    """Add a missing category/topic chip at the start of the card's meta row."""
    meta = META_OPEN_RE.search(card)
    if not meta:
        return card
    insert = ""
    if not CATEGORY_CHIP_RE.search(card):
        insert += category_chip(metadata, language, shared)
    if metadata.get("tag") and not TOPIC_CHIP_RE.search(card):
        insert += topic_chip(metadata, language)
    if not insert:
        return card
    # Keep an existing category chip first: a new topic chip goes after it.
    existing = CATEGORY_CHIP_RE.search(card, meta.end())
    at = existing.end() if existing and not insert.startswith('<span class="chip cat-') else meta.end()
    return card[:at] + insert + card[at:]


def load_overrides(catalog: list[dict], root: Path = ROOT) -> dict:
    overrides = json.loads((root / "_hub_card_overrides.json").read_text(encoding="utf-8"))
    slugs = {item["slug"] for item in catalog}
    if not isinstance(overrides, dict) or set(overrides) - set(HUBS):
        raise ValueError("Invalid card override hubs")
    for hub, cards in overrides.items():
        if not isinstance(cards, dict) or set(cards) - slugs:
            raise ValueError(f"Unknown card override slug: {hub}")
        for slug, fields in cards.items():
            if not isinstance(fields, dict) or set(fields) - OVERRIDE_FIELDS:
                raise ValueError(f"Invalid card override fields: {hub}/{slug}")
            if any(not isinstance(value, str) or not value.strip() for value in fields.values()):
                raise ValueError(f"Empty card override: {hub}/{slug}")
    return overrides


def set_attribute(tag: str, name: str, value: str) -> str:
    value = html.escape(value, quote=True)
    pattern = rf'''\s+{re.escape(name)}\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)'''
    tag = re.sub(pattern, "", tag, flags=re.I)
    return tag[:-1] + f' {name}="{value}">'


def sync_card(card: str, item: dict, overrides: dict, language: str = "zh",
              shared: tuple[str, str, str] | None = None) -> str:
    metadata = {**item, **overrides}
    opening = re.match(r"<a\b[^>]*>", card, flags=re.I)
    if not opening:
        raise ValueError(f"Missing card anchor: {item['slug']}")
    card = ensure_chips(card, metadata, language, shared)
    opening = re.match(r"<a\b[^>]*>", card, flags=re.I)
    tag = set_attribute(opening[0], "data-cat", item.get("cat") or "note")
    tag = set_attribute(tag, "data-tag-en", metadata.get("tag_en") or "")
    card = tag + card[opening.end():]

    def title(match):
        tag = set_attribute(match[1], "data-zh", metadata["title"])
        tag = set_attribute(tag, "data-en", metadata["title_en"])
        tag = set_attribute(tag, "data-dn-text-only", "")
        return tag + html.escape(metadata["title_en" if language == "en" else "title"]) + match[3]

    card, count = re.subn(r"(<h[23]\b[^>]*>)([\s\S]*?)(</h[23]>)", title, card, count=1, flags=re.I)
    if count != 1:
        raise ValueError(f"Missing card title: {item['slug']}")
    if metadata.get("tag"):
        def topic(match):
            tag = set_attribute(match[1], "data-zh", metadata["tag"])
            tag = set_attribute(tag, "data-en", metadata.get("tag_en") or metadata["tag"])
            tag = set_attribute(tag, "data-dn-text-only", "")
            display = (metadata.get("tag_en") or metadata["tag"]) if language == "en" else metadata["tag"]
            return tag + html.escape(display) + match[3]
        card = re.sub(r'(<span\b[^>]*class="chip tag"[^>]*>)([\s\S]*?)(</span>)', topic, card, count=1)
    return card


def read_literal(path: Path, name: str) -> list:
    # Parse the trusted repository's JS literal with JS string semantics, so
    # escaped apostrophes and Unicode are not truncated by a regex field parser.
    script = """
const fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const match = source.match(new RegExp('DN\\\\.' + process.argv[2] + '\\\\s*=\\\\s*(\\\\[[\\\\s\\\\S]*?\\\\]);'));
if (!match) throw Error('Missing DN.' + process.argv[2]);
process.stdout.write(JSON.stringify(vm.runInNewContext('(' + match[1] + ')', {}, {timeout: 1000})));
"""
    # The reader needs only the system toolchain and locale. Inherited Node
    # preloads can execute before our VM/script, including early CMS planning
    # that runs before the disposable rebuild's separate environment exists.
    allowed = {'PATH', 'PATHEXT', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'LANG', 'LC_ALL'}
    env = {key.upper(): value for key, value in os.environ.items() if key.upper() in allowed}
    result = subprocess.run(
        ["node", "-e", script, str(path), name],
        check=True, capture_output=True, encoding="utf-8", timeout=10, env=env,
    )
    return json.loads(result.stdout)


def load_topics(root: Path = ROOT) -> list[dict]:
    """The topics of the hub (blog/blog-hub.js) that list their articles by name."""
    topics = read_literal(root / "blog/blog-hub.js", "TAG_CATEGORIES")
    return [{**topic, "tags": {tag: slugs for tag, slugs in topic["tags"].items() if isinstance(slugs, list)}}
            for topic in topics]


def load_catalog(root: Path = ROOT) -> list[dict]:
    catalog = read_literal(root / "blog/blog-shared.js", "ARTICLES")
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("Empty or invalid article catalog")
    seen = set()
    for item in catalog:
        slug = item.get("slug", "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in seen:
            raise ValueError(f"Invalid or duplicate catalog slug: {slug}")
        seen.add(slug)
        if not item.get("title") or not item.get("title_en"):
            raise ValueError(f"Missing bilingual title: {slug}")
    return catalog


class CardList(HTMLParser):
    """Locate the actual list and its direct card children, preserving bytes."""

    def __init__(self, source: str, element_id: str):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.element_id = element_id
        self.lines = [0]
        for match in re.finditer("\n", source):
            self.lines.append(match.end())
        self.depth = 0
        self.start = self.end = None
        self.open_start = None
        self.card_start = None
        self.cards = []
        self.dates = {}
        self.time_text = None
        self.in_time = False
        self.feed(source)
        if self.start is None or self.end is None or self.card_start is not None:
            raise ValueError(f"Missing or malformed article list: {element_id}")

    def source_offset(self):
        row, col = self.getpos()
        return self.lines[row - 1] + col

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            if attrs.get("id") == self.element_id:
                if self.start is not None:
                    raise ValueError(f"Duplicate list: {self.element_id}")
                self.start = self.source_offset() + len(self.get_starttag_text())
                self.open_start = self.source_offset()
                self.depth = 1
            elif self.depth:
                self.depth += 1
        if tag == "a" and self.depth == 1:
            if self.card_start is not None:
                raise ValueError("Nested article card")
            if "article-list-item" not in attrs.get("class", "").split():
                raise ValueError("Unexpected link inside article list")
            match = re.fullmatch(r"/(?:en/)?blog/([a-z0-9-]+)", attrs.get("href", ""))
            if not match:
                raise ValueError("Noncanonical article card URL")
            self.card_start = self.source_offset()
            self.slug = match[1]
            self.time_text = None
            self.in_time = False
        if tag == "time" and self.card_start is not None and self.time_text is None:
            self.time_text = []
            self.in_time = True

    def handle_data(self, data):
        if self.in_time:
            self.time_text.append(data)

    def handle_endtag(self, tag):
        if tag == "time":
            self.in_time = False
        if tag == "a" and self.card_start is not None:
            end = self.source_offset() + len("</a>")
            self.cards.append((self.slug, self.card_start, end))
            self.dates[self.slug] = "".join(self.time_text or []).strip()
            self.in_time = False
            self.card_start = None
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.end = self.source_offset()


def public_catalog(catalog: list[dict], root: Path) -> list[dict]:
    published = []
    for item in catalog:
        if item.get("unpublished"):
            continue
        path = root / "blog" / (item["slug"] + ".html")
        source = path.read_text(encoding="utf-8")
        # Use parsed attributes; noindex may be beyond the first 5 KB.
        class Robots(HTMLParser):
            CDATA_CONTENT_ELEMENTS = ('script', 'style', 'textarea', 'title')

            def __init__(self):
                super().__init__()
                self.noindex = False
                self.template_depth = 0

            def handle_starttag(self, tag, attributes):
                if tag == 'template':
                    self.template_depth += 1
                if self.template_depth:
                    return
                attrs = dict(attributes)
                names = [(value or '').lower() for key, value in attributes if key == 'name']
                if tag == "meta" and set(names) & {"robots", "googlebot"}:
                    # Match search indexing: ambiguous visibility must not become public.
                    if len(names) != 1 or sum(key == 'content' for key, _ in attributes) != 1:
                        self.noindex = True
                    directives = set(re.split(r"[\s,]+", (attrs.get("content") or "").lower()))
                    self.noindex |= bool(directives & {'noindex', 'none'})

            def handle_endtag(self, tag):
                if tag == 'template' and self.template_depth:
                    self.template_depth -= 1

        robots = Robots()
        robots.feed(source)
        if not robots.noindex:
            published.append(item)
    if not published:
        raise ValueError("No public articles; refusing to empty hubs")
    return published


def render_card(item: dict, shared: tuple[str, str, str] | None = None) -> str:
    slug, title, english = (html.escape(item[key], quote=True) for key in ("slug", "title", "title_en"))
    category = html.escape(item.get("cat") or "note", quote=True)
    tag_en = html.escape(item.get("tag_en") or "", quote=True)
    date = html.escape(item.get("date") or "", quote=True)
    chips = category_chip(item, "zh", shared) + (topic_chip(item) if item.get("tag") else "")
    return (
        f'<a href="/blog/{slug}" class="article-list-item" data-cat="{category}" data-tag-en="{tag_en}">'
        f'<div class="al-body"><div class="al-meta">{chips}<time datetime="{date}">{date}</time></div>'
        f'<h2 data-zh="{title}" data-en="{english}" data-dn-text-only="">{title}</h2></div>'
        '<div class="al-arrow" aria-hidden="true">→</div></a>'
    )


def render_topic_index(articles: list[dict], topics: list[dict], overrides: dict) -> str:
    """Every public article once, under its topic: disease overviews first, then the newest."""
    by_slug = {item["slug"]: {**item, **overrides.get(item["slug"], {})} for item in articles}
    overview = {slug for topic in topics for slug in topic["tags"].get("疾病總覽", [])}
    topics = [topic for topic in topics if topic.get("card")]
    place = dict(INDEX_CATEGORY)
    for topic in topics:
        for slugs in topic["tags"].values():
            for slug in slugs:
                place.setdefault(slug, topic["label"])
    rank = {slug: i for i, slug in enumerate(by_slug)}
    text = lambda zh, en: (f'data-zh="{html.escape(zh, quote=True)}" data-en="{html.escape(en, quote=True)}" '
                           f'data-dn-text-only="">{html.escape(zh)}')
    out = []
    for topic in [*topics, {"label": "其他", "label_en": "Other"}]:
        slugs = sorted((slug for slug in by_slug if place.get(slug, "其他") == topic["label"]), reverse=True,
                       key=lambda s: (s in overview, by_slug[s].get("revised") or by_slug[s].get("date") or "", rank[s]))
        if not slugs:
            continue
        rows = "".join(
            f'<li><a href="/blog/{slug}">'
            + (f'<small {text("疾病總覽", "Disease overview")}</small>' if slug in overview else "")
            + f'<span {text(by_slug[slug]["title"], by_slug[slug]["title_en"])}</span></a></li>' for slug in slugs)
        out.append(f'<section class="dn-topic"><div class="dn-topic-head"><div class="al-pic">'
                   f'{picture(CATEGORY_PICTURES.get(topic["label"], "plain"))}</div>'
                   f'<h3 {text(topic["label"], topic["label_en"])}</h3></div><ul>{rows}</ul></section>')
    return "".join(out)


def sync_topic_index(source: str, markup: str) -> str:
    updated, count = re.subn(r'(<div id="dn-topic-index">)[\s\S]*?(</div><!-- /dn-topic-index -->)',
                             lambda m: m[1] + markup + m[2], source)
    if count != 1:
        raise ValueError("Missing or duplicate topic index")
    return updated


def sync_list_limit(source: str, element_id: str = 'dn-article-list') -> str:
    """Match the enhanced hub's initial limit before its deferred JS runs.

    Keep every card's markup and artwork in the HTML. Only the initial cards
    are live DOM nodes; the rest stay in an inert template until interaction.
    The full index and native All articles link remain usable without JS.

    Keep the hero rendered. The lower-section size hint reduces initial layout
    before first paint in the local diagnostic; auto remembers actual heights
    once rendered. This rule is homepage-only and must not target :first-child:
    main also contains inline style elements before its first section.
    """
    class HomeConfig(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.hubs = []
            self.head_ends = []
            self.lines = [0] + [match.end() for match in re.finditer("\n", source)]

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if attrs.get('id') == 'dn-hub':
                self.hubs.append(attrs)

        def handle_endtag(self, tag):
            if tag == 'head':
                row, col = self.getpos()
                self.head_ends.append(self.lines[row - 1] + col)

    config = HomeConfig()
    config.feed(source)
    if len(config.hubs) > 1:
        raise ValueError('Duplicate homepage hub')
    existing = list(re.finditer(r'<style data-home-card-limit>[\s\S]*?</style>', source))
    if len(existing) > 1:
        raise ValueError('Duplicate homepage card limit')
    templates = list(re.finditer(r'<template id="dn-home-card-rest">([\s\S]*?)</template>', source))
    if len(templates) > 1:
        raise ValueError('Duplicate remaining-home-card template')
    if templates:
        match = templates[0]
        parsed = CardList(source, element_id)
        if not parsed.start <= match.start() < match.end() <= parsed.end:
            raise ValueError('Remaining home cards must be inside their list')
        source = source[:match.start()] + match[1] + source[match.end():]
    if not config.hubs or config.hubs[0].get('data-hub-mode') not in ('homepage', 'index'):
        return re.sub(r'<style data-home-card-limit>[\s\S]*?</style>', '', source)
    count = config.hubs[0].get('data-show-count', '6')
    if not re.fullmatch(r'[1-9][0-9]{0,3}', count) or len(config.head_ends) != 1:
        raise ValueError('Missing head or invalid homepage card limit')
    parsed = CardList(source, element_id)
    if len(parsed.cards) > int(count):
        start, end = parsed.cards[int(count)][1], parsed.cards[-1][2]
        source = (source[:start] + '<template id="dn-home-card-rest">' + source[start:end] +
                  '</template>' + source[end:])
    # Retire the old fixed-six rule; the authored hub count is authoritative.
    source = re.sub(r'#dn-article-list\s*>\s*\.article-list-item:nth-child\(n\+7\)\s*\{\s*display:\s*none;\s*\}', '', source)
    config = HomeConfig()
    config.feed(source)
    existing = list(re.finditer(r'<style data-home-card-limit>[\s\S]*?</style>', source))
    rule = (f'<style data-home-card-limit>#{element_id}>.article-list-item:'
            f'nth-of-type(n+{int(count) + 1}){{display:none}}'
            + ('main>section:not(.mag-hero){content-visibility:auto;contain-intrinsic-size:auto 1000px}'
               if config.hubs[0].get('data-hub-mode') == 'homepage' else '') + '</style>')
    if existing:
        match = existing[0]
        if match.end() > config.head_ends[0]:
            raise ValueError('Homepage card limit must be in the head')
        return source[:match.start()] + rule + source[match.end():]
    offset = config.head_ends[0]
    return source[:offset] + rule + source[offset:]


def category_chips_by_slug(sources: list[tuple[str, str]]) -> dict:
    """Existing category chips per slug, first hub wins (for cross-hub reuse)."""
    chips = {}
    for source, element_id in sources:
        parsed = CardList(source, element_id)
        for slug, start, end in parsed.cards:
            chip = card_category_chip(source[start:end])
            if chip and slug not in chips:
                chips[slug] = chip
    return chips


def sync_source(source: str, element_id: str, articles: list[dict], overrides: dict | None = None,
                *, order: list[str] | None = None, shared_chips: dict | None = None,
                pictures: dict | None = None) -> str:
    shared_chips = shared_chips or {}
    parsed = CardList(source, element_id)
    existing = set()
    wanted = {item["slug"] for item in articles}
    if order is not None and not isinstance(order, list):
        raise ValueError('Invalid public article order')
    if order and (len(order) != len(wanted) or set(order) != wanted):
        raise ValueError('Incomplete public article order')
    catalog = {item["slug"]: item for item in articles}
    overrides = overrides or {}
    removals = []
    for slug, start, end in parsed.cards:
        # Legacy hubs can contain a second minimal card for the same article.
        # Keep the first editorial card; --check still rejects duplicate output.
        if slug not in wanted or slug in existing:
            removals.append((start, end))
        else:
            existing.add(slug)
    # Reconcile metadata while retaining artwork, dates, descriptions and layout.
    replacements = [(start, end, "") for start, end in removals]
    for slug, start, end in parsed.cards:
        if (start, end) not in removals:
            card = sync_card(source[start:end], catalog[slug], overrides.get(slug, {}),
                             shared=shared_chips.get(slug))
            if pictures is not None:
                card = set_picture(card, pictures.get(slug, 'plain'))
            replacements.append((start, end, card))
    additions = [render_card({**item, **overrides.get(item["slug"], {})}, shared_chips.get(item["slug"]))
                 for item in articles if item["slug"] not in existing]
    if pictures is not None:
        additions = [set_picture(card, pictures.get(re.search(r'/blog/([a-z0-9-]+)', card)[1], 'plain')) for card in additions]
    additions = "".join(additions)
    updated = source[:parsed.end] + additions + source[parsed.end:]
    for start, end, card in sorted(replacements, reverse=True):
        updated = updated[:start] + card + updated[end:]
    # Emit the visible order directly; catalog position breaks date ties without oscillating on
    # repeated builds or relying on the previously generated DOM order.
    parsed = CardList(updated, element_id)
    # Authored cards may display dates different from the catalog. Preserve
    # their visible date ordering without rewriting published content.
    rank = {item['slug']: (parsed.dates[item['slug']] or item.get('date') or '', i)
            for i, item in enumerate(articles)}
    cards = parsed.cards
    if order:
        positions = {slug: index for index, slug in enumerate(order)}
        ordered = sorted(cards, key=lambda card: positions[card[0]])
    else:
        ordered = sorted(cards, key=lambda card: rank[card[0]], reverse=True) if element_id in HUBS.values() else cards
    markup = [updated[start:end] for _, start, end in ordered]
    for (_, start, end), card_html in reversed(list(zip(cards, markup))):
        updated = updated[:start] + card_html + updated[end:]
    parsed = CardList(updated, element_id)
    opening = updated[parsed.open_start:parsed.start]
    opening = re.sub(r'''\s+data-dn-settings-order\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)''', '', opening, flags=re.I)
    if order:
        opening = set_attribute(opening, 'data-dn-settings-order', 'custom')
    updated = updated[:parsed.open_start] + opening + updated[parsed.start:]
    return sync_list_limit(updated, element_id)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    catalog = load_catalog()
    articles = public_catalog(catalog, ROOT)
    overrides = load_overrides(catalog)
    from _site_settings_data import load_settings
    settings, _ = load_settings(ROOT)
    expected = {item["slug"] for item in articles}
    pending = []
    sources = {}
    for relative in HUBS:
        with (ROOT / relative).open(encoding="utf-8", newline="") as stream:
            sources[relative] = stream.read()
    shared_chips = category_chips_by_slug([(sources[relative], element_id) for relative, element_id in HUBS.items()])
    topics = load_topics()
    pictures = article_pictures(topics)
    for relative, element_id in HUBS.items():
        path = ROOT / relative
        source = sources[relative]
        updated = sync_source(source, element_id, articles, overrides.get(relative), order=settings['order'],
                              shared_chips=shared_chips, pictures=pictures)
        if relative == 'blog/index.html':
            updated = sync_topic_index(updated, render_topic_index(articles, topics, overrides.get(relative, {})))
        pending.append((path, updated, source != updated))
        if args.check:
            if source != updated:
                raise ValueError(f"{relative}: stale public card metadata; regenerate hubs")
            for target in (path, ROOT / "en" / relative):
                target_source = target.read_text(encoding="utf-8")
                if sync_list_limit(target_source, element_id) != target_source:
                    raise ValueError(f"{target.relative_to(ROOT)}: stale card limit")
                parsed = CardList(target_source, element_id)
                slugs = [slug for slug, _, _ in parsed.cards]
                if set(slugs) != expected or len(slugs) != len(expected):
                    raise ValueError(f"{target.relative_to(ROOT)}: stale public article cards")
                if 'en' in target.relative_to(ROOT).parts:
                    english_source = target.read_text(encoding="utf-8")
                    by_slug = {item["slug"]: item for item in articles}
                    for slug, start, end in parsed.cards:
                        card = english_source[start:end]
                        normalized = sync_card(card, by_slug[slug], overrides.get(relative, {}).get(slug, {}), "en")
                        # The EN generator may serialize a text '&' literally.
                        # Compare decoded markup, not equivalent entity spellings.
                        if html.unescape(card) != html.unescape(normalized):
                            raise ValueError(f"{target.relative_to(ROOT)}: stale card metadata: {slug}")
    for item in articles:
        path = ROOT / "blog" / f'{item["slug"]}.html'
        with path.open(encoding="utf-8", newline="") as stream:
            source = stream.read()
        try:
            updated = set_article_picture(source, pictures.get(item["slug"]))
        except ValueError as error:
            raise ValueError(f"{path.relative_to(ROOT)}: {error}") from None
        if args.check and source != updated:
            raise ValueError(f"{path.relative_to(ROOT)}: stale header drawing; regenerate hubs")
        pending.append((path, updated, source != updated))
    # Validate every target before writing any of them.
    if not args.check:
        for path, updated, changed in pending:
            if changed:
                with path.open("w", encoding="utf-8", newline="") as stream:
                    stream.write(updated)
    print(f"[OK] Public hub cards: {len(expected)} articles, {'verified ZH + EN' if args.check else 'synced ZH'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
