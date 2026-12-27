#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""SSG-inject the "你可能也會想看 / You might also like" related-articles section.

Render named native article links for readers with or without JavaScript.
Selected patient journeys use explicit existing-article selections; avoid padding
them with unrelated articles merely because both have the same content type.
Other pages keep the existing scoring order. All destinations use the public
catalog visibility policy. Static HTML does not promise ranking or CTR gains.

The static nav also tells the legacy client renderer not to duplicate cards.

Run as part of the build pipeline (after blog-shared.js DN.ARTICLES is
the source of truth, before _gen_en_pages.py copies HTML).
"""
from __future__ import annotations

import html as html_lib
import json
from _json_html import script_json
import re
import sys
from pathlib import Path

from _sync_hub_catalog import article_pictures, load_catalog, load_topics, picture, public_catalog

ROOT = Path(__file__).resolve().parent
DOMAIN = "https://chendermatologist.com"

# ─── 1. Parse DN.ARTICLES catalog from blog-shared.js ─────────────────────
def parse_articles() -> list[dict]:
    # Use the same trusted JS-literal parser as hubs/search. A regex field
    # parser truncated escaped apostrophes, e.g. "7 Athlete's Foot ...".
    fields = ("slug", "title", "title_en", "cat", "tag", "tag_en", "date")
    return [{**{key: item.get(key) or "" for key in fields},
             "unpublished": bool(item.get("unpublished"))} for item in load_catalog(ROOT)]


def load_overrides(catalog: list[dict], root: Path = ROOT) -> dict[str, list[str]]:
    overrides = json.loads((root / "_related_article_overrides.json").read_text(encoding="utf-8"))
    slugs = {item["slug"] for item in catalog}
    if not isinstance(overrides, dict) or set(overrides) - slugs:
        raise ValueError("Unknown related-article source")
    for source, targets in overrides.items():
        if not isinstance(targets, list) or not 1 <= len(targets) <= 4 or any(
                not isinstance(target, str) or target not in slugs or target == source for target in targets):
            raise ValueError("Invalid related-article destinations: " + source)
        if len(set(targets)) != len(targets):
            raise ValueError("Duplicate related-article destination: " + source)
    return overrides


def select_related(cur: dict, public: list[dict], groups: dict[str, list[str]],
                   overrides: dict[str, list[str]]) -> list[dict]:
    if cur["slug"] not in overrides:
        return score_related(cur, public, groups)
    visible = {item["slug"]: item for item in public}
    # If an author hides a selected article, remove it without unrelated
    # fallback cards. Unknown catalog slugs are rejected by load_overrides.
    return [visible[slug] for slug in overrides[cur["slug"]] if slug in visible]

# ─── 2. Reconstruct TAG_GROUPS the same way blog-hub.js does ──────────────
def parse_tag_categories() -> list[dict]:
    js = (ROOT / "blog" / "blog-hub.js").read_text(encoding="utf-8")
    m = re.search(r"DN\.TAG_CATEGORIES\s*=\s*\[([\s\S]*?)\n\s*\];", js)
    if not m:
        raise SystemExit("DN.TAG_CATEGORIES not found")
    # Parse each `tags: { 'name': ['slug', ...], ... }` block out.
    # Lightweight parse — we only need the leaf slug lists per tag name.
    text = m.group(1)
    cats = []
    for tags_block_m in re.finditer(r"tags:\s*\{([\s\S]*?)\n\s*\}", text):
        tb = tags_block_m.group(1)
        cat_tags = {}
        # Match `'tagname': ['slug', 'slug', ...]` OR `'tagname': { _from_cat: 'xxx' }`
        for entry_m in re.finditer(
            r"'([^']+)':\s*(\[[^\]]*\]|\{\s*_from_cat:\s*'([^']+)'\s*\})", tb
        ):
            name = entry_m.group(1)
            val_str = entry_m.group(2)
            from_cat = entry_m.group(3)
            if from_cat:
                cat_tags[name] = {"_from_cat": from_cat}
            else:
                slugs = re.findall(r"'([a-z0-9-]+)'", val_str)
                cat_tags[name] = slugs
        cats.append({"tags": cat_tags})
    return cats

def build_tag_groups(catalog: list[dict]) -> dict[str, list[str]]:
    cats = parse_tag_categories()
    flat: dict[str, list[str]] = {}
    for cat in cats:
        for name, val in cat["tags"].items():
            if isinstance(val, dict) and "_from_cat" in val:
                flat[name] = [a["slug"] for a in catalog if a["cat"] == val["_from_cat"]]
            else:
                flat[name] = val
    return flat

# ─── 3. Identical scoring port ─────────────────────────────────────────────
COMMON_TOKENS = {"皮膚", "完整", "衛教", "迷思", "治療", "藥物", "副作用", "常見"}
_CJK_TOKEN_RE = re.compile(r"[一-鿿]{2,}")

def tokens(a: dict) -> set[str]:
    text = (a["title"] + " " + (a["tag"] or "") + " " + (a["tag_en"] or "")).lower()
    words = {w for w in re.split(r"[\s/\-,()·]+", text) if len(w) > 1}
    words.update(_CJK_TOKEN_RE.findall(text))
    return words

def groups_containing(slug: str, TG: dict[str, list[str]]) -> list[str]:
    return [k for k, v in TG.items() if slug in (v or [])]

def score_related(cur: dict, all_articles: list[dict], TG: dict[str, list[str]]) -> list[dict]:
    cur_groups = set(groups_containing(cur["slug"], TG))
    cur_tok = tokens(cur)
    scored = []
    for a in all_articles:
        if a["slug"] == cur["slug"] or a["unpublished"]:
            continue
        a_groups = groups_containing(a["slug"], TG)
        shared = [g for g in a_groups if g in cur_groups]
        group_bonus = len(shared) * 20
        tag_bonus = 12 if a["tag"] == cur["tag"] else 0
        cat_bonus = 2 if a["cat"] == cur["cat"] else 0
        overlap = 0
        if not shared:
            a_tok = tokens(a)
            overlap = sum(1 for t in a_tok if t in cur_tok and t not in COMMON_TOKENS)
        s = group_bonus + tag_bonus + cat_bonus + overlap
        if s > 0:
            scored.append((s, a))
    # Sort by score desc, then date desc (newer first), then raw date string asc.
    # CODE_REVIEW TD-45 — an earlier pass claimed to reduce this to "one composite
    # sort" but left TWO: a first sort keyed on the raw date STRING ascending,
    # immediately overwritten by the composite one. Collapsed for real here.
    # The third key is NOT decoration: _date_sort_key() maps every malformed date
    # to 0, so two candidates tied on score with non-canonical dates tie on the
    # numeric key too, and the discarded sort was what ordered them. Keeping the
    # raw string as the final tiebreak makes this single sort exactly equivalent
    # to the old pair for canonical AND malformed dates alike.
    scored.sort(key=lambda x: (-x[0], -_date_sort_key(x[1]["date"]), x[1]["date"] or ""))
    return [a for _, a in scored[:4]]


def _date_sort_key(date_str: str) -> int:
    """Return an int for date sorting (YYYY-MM-DD → YYYYMMDD)."""
    if not date_str:
        return 0
    try:
        return int(date_str.replace("-", ""))
    except ValueError:
        return 0

# ─── 4. Build the SSG HTML block (mirrors the JS-injected layout) ────────
def build_related_html(cur_slug: str, related: list[dict], pictures: dict[str, str] | None = None) -> str:
    if not related:
        # Keep the static signal so legacy JS cannot repopulate stale cards.
        return ('\n<nav id="dn-related-static" class="max-w-3xl mx-auto px-5 sm:px-8 my-10" '
                'aria-label="Related articles"><a href="/blog" data-zh="瀏覽全部文章 →" '
                'data-en="Browse all →">瀏覽全部文章 →</a></nav>\n')
    pictures = pictures or {}
    cards = []
    for a in related:
        title_escaped = html_lib.escape(a["title"], quote=True)
        title_en_escaped = html_lib.escape(a["title_en"] or a["title"], quote=True)
        tag_en = html_lib.escape(a["tag_en"] or a["tag"] or "")
        tag_zh = html_lib.escape(a["tag"] or "")
        cards.append(
            f'<a class="dn-related-card" href="/blog/{a["slug"]}">'
            f'<div class="al-pic">{picture(pictures.get(a["slug"], "plain"))}</div>'
            f'<span><small data-zh="{tag_zh}" data-en="{tag_en}" data-dn-text-only>{tag_zh}</small>'
            f'<b data-zh="{title_escaped}" data-en="{title_en_escaped}" data-dn-text-only>'
            f'{html_lib.escape(a["title"])}</b></span></a>'
        )

    # 2026-05-17 — id="dn-related-static" is the signal for
    # DN.addRelatedArticles() to bail early and not double-render.
    # Also embed an ItemList JSON-LD block so Googlebot sees the
    # related-articles structured data without needing to execute JS.
    item_list = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "Related dermatology articles",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i + 1,
                "url": f"{DOMAIN}/blog/{a['slug']}",
                "name": a["title"],
            }
            for i, a in enumerate(related)
        ],
    }
    jsonld = (
        '<script type="application/ld+json">'
        + script_json(item_list)
        + '</script>'
    )
    return (
        '\n<nav id="dn-related-static" class="max-w-3xl mx-auto px-5 sm:px-8 my-10" '
        'aria-label="Related articles">'
        '<div><div class="dn-rel-head"><div class="dn-rel-title" data-zh="你可能也會想看" '
        'data-en="You might also like">你可能也會想看</div>'
        '<a href="/blog" data-zh="瀏覽全部文章 →" data-en="Browse all →">瀏覽全部文章 →</a></div>'
        '<div class="dn-related-grid">'
        + "".join(cards) +
        '</div></div>'
        + jsonld +
        '</nav>\n'
    )

# ─── 5. Inject into each blog/*.html right before </main> ─────────────────
RELATED_BLOCK_RE = re.compile(
    r'\n?<nav id="dn-related-static"[\s\S]*?</nav>\n?',
    re.IGNORECASE,
)
def inject(catalog: list[dict], TG: dict[str, list[str]], *, public: list[dict] | None = None,
           overrides: dict[str, list[str]] | None = None) -> tuple[int, int]:
    files_changed = 0
    cards_total = 0
    by_slug = {a["slug"]: a for a in catalog}
    blog_dir = ROOT / "blog"
    public = public_catalog(catalog, ROOT) if public is None else public
    overrides = load_overrides(catalog) if overrides is None else overrides
    pictures = article_pictures(load_topics())

    for fp in sorted(blog_dir.glob("*.html")):
        # Skip listing pages and the home page
        if fp.name in {"index.html", "topics.html"}:
            continue
        slug = fp.stem
        cur = by_slug.get(slug)
        if not cur or cur["unpublished"]:
            continue
        related = select_related(cur, public, TG, overrides)
        block = build_related_html(slug, related, pictures)

        original = fp.read_text(encoding="utf-8")
        # Remove any prior injection (so re-runs are idempotent)
        src = RELATED_BLOCK_RE.sub("", original)
        # Insert right before </main>
        if "</main>" not in src:
            continue
        new = src.replace("</main>", block + "</main>", 1)
        if new == original:
            continue
        fp.write_text(new, encoding="utf-8")
        files_changed += 1
        cards_total += len(related)

    return files_changed, cards_total


def main() -> int:
    catalog = parse_articles()
    TG = build_tag_groups(catalog)
    files_changed, cards_total = inject(catalog, TG)
    print(f"SSG-injected related cards: {cards_total} cards across {files_changed} articles")
    print(f"Average cards/article: {cards_total / max(files_changed, 1):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
