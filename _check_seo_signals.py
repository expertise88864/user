#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""CI guard for SEO signals shipped in batch12-17.

Locks in every signal added to maximize SERP impressions + CTR:

  - robots meta directives: max-image-preview:large, max-snippet:-1
  - JSON-LD enrichment: wordCount, timeRequired, speakable,
    articleSection, keywords
  - Article author: PHYSICIAN_REF in MedicalWebPage/Article schemas
  - OG article:* on every blog article: published_time, modified_time,
    author, section, ≥1 tag
  - OG image dimensions: og:image:width + og:image:height
  - Twitter card: twitter:image:alt, twitter:label1, twitter:data1
  - Homepage Organization schema with logo (knowledge panel branding)
  - WebSite SearchAction (sitelinks search box)
  - Sitemap image:loc not double-encoded (&amp;amp; bug)
  - canonical present on every indexable page

Each failure prevents deploy. Run after _normalize_* + _gen_* steps.
"""
from __future__ import annotations

import io
import os
import re
import sys
from pathlib import Path

from _gen_csp_hashes import LOCAL_AUDIT_DIRS

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent
DOMAIN = "https://chendermatologist.com"

errors: list[str] = []
warnings: list[str] = []


def err(scope: str, msg: str) -> None:
    errors.append(f"  [{scope}] {msg}")


def warn(scope: str, msg: str) -> None:
    warnings.append(f"  [{scope}] {msg}")


# ─── 1. Robots SERP directives ───────────────────────────────────────
def check_robots_serp_directives() -> None:
    required = ["max-image-preview", "max-snippet"]
    skip_names = {"404.html", "offline.html", "reset-sw.html", "admin.html"}
    skip_dirs = {".git", "node_modules", "pagefind", "admin"}
    bad = 0
    for fp in sorted(ROOT.rglob("*.html")):
        if fp.relative_to(ROOT).parts[0] in LOCAL_AUDIT_DIRS:
            continue
        parts = fp.relative_to(ROOT).parts
        if any(p in skip_dirs for p in parts):
            continue
        if fp.name in skip_names:
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        m = re.search(
            r'<meta\s+name="robots"\s+content="([^"]+)"', src, re.I)
        content = m.group(1) if m else ""
        missing = [d for d in required if d not in content]
        if missing:
            err(fp.relative_to(ROOT).as_posix(),
                f"robots meta missing directives: {missing} — "
                f"reduces image preview size & snippet length in SERPs")
            bad += 1
    if bad == 0:
        print("[OK] robots SERP directives present on every page")


# ─── 2. JSON-LD enrichment on blog articles ──────────────────────────
def check_jsonld_enrichment() -> None:
    required_fields = {
        "wordCount": '"wordCount"',
        "timeRequired": '"timeRequired"',
        "speakable": '"speakable"',
        "articleSection": '"articleSection"',
    }
    # Clinical-depth pages are intentionally not in DN.ARTICLES (hidden
    # from main listings); _normalize_schema can't look up their cat so
    # articleSection won't be set. Skip them for the section check only.
    no_section_ok = {"isotretinoin-clinical", "topical-acids-clinical"}
    targets: list[Path] = []
    for d in ("blog", "en/blog"):
        dpath = ROOT / d
        if dpath.exists():
            for fp in sorted(dpath.glob("*.html")):
                if fp.name in {"index.html", "topics.html"}:
                    continue
                targets.append(fp)
    bad = 0
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        missing = [k for k, v in required_fields.items() if v not in src]
        if fp.stem in no_section_ok and missing == ["articleSection"]:
            continue  # known exception
        if "articleSection" in missing and fp.stem in no_section_ok:
            missing.remove("articleSection")
            if not missing:
                continue
        if missing:
            err(fp.relative_to(ROOT).as_posix(),
                f"JSON-LD missing fields: {missing}")
            bad += 1
    if bad == 0:
        print(f"[OK] JSON-LD enrichment present on {len(targets)} articles")


# ─── 3. OpenGraph article:* on blog articles ─────────────────────────
def check_og_article_props() -> None:
    required = [
        "article:published_time",
        "article:modified_time",
        "article:author",
        "article:section",
        "og:image:width",
        "og:image:height",
        "og:image:alt",
    ]
    # CODE_REVIEW TD-51 — this used to skip three slugs WHOLESALE because they
    # lacked a DN.ARTICLES entry. Two problems: severe-scabies-treatment is in
    # the catalog and carries every property, so its exemption hid nothing but
    # cost coverage; and the two clinical pages are indexable, sitemapped and
    # internally linked, so blanket-skipping them meant nothing noticed they
    # had NO og-extras block at all. _normalize_og_article_meta now injects the
    # catalog-independent fields there, so the exemption is narrowed to exactly
    # the two properties that genuinely need a catalog record (cat -> section,
    # tag -> article:tag) and everything else is enforced everywhere.
    catalog_only_props = {"article:section", "article:tag"}
    no_catalog_slugs = {"isotretinoin-clinical", "topical-acids-clinical"}
    targets: list[Path] = []
    for d in ("blog", "en/blog"):
        dpath = ROOT / d
        if dpath.exists():
            for fp in sorted(dpath.glob("*.html")):
                if fp.name in {"index.html", "topics.html"}:
                    continue
                targets.append(fp)
    bad = 0
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        exempt = catalog_only_props if fp.stem in no_catalog_slugs else set()
        missing = [p for p in required
                   if p not in exempt
                   and f'property="{p}"' not in src
                   and f"property='{p}'" not in src]
        if missing:
            err(fp.relative_to(ROOT).as_posix(),
                f"OG meta missing: {missing} — "
                f"social cards (FB/LinkedIn/Discord) won't render rich")
            bad += 1
        # At least one article:tag
        if ("article:tag" not in exempt
                and 'property="article:tag"' not in src):
            err(fp.relative_to(ROOT).as_posix(),
                f"no article:tag — required for topical relevance")
            bad += 1
    if bad == 0:
        print(f"[OK] OpenGraph article:* meta present on {len(targets)} articles")


# ─── 4. Twitter card customization ───────────────────────────────────
def check_twitter_cards() -> None:
    # CODE_REVIEW TD-51 — none of these labels need a DN.ARTICLES record
    # (label2/data2 are constants, image:alt falls back to <title>), so the
    # three-slug exemption that used to sit here bought nothing and only
    # removed coverage. All three now carry every property; enforced for all.
    required = ["twitter:image:alt", "twitter:label2", "twitter:data2"]
    targets: list[Path] = []
    for d in ("blog", "en/blog"):
        dpath = ROOT / d
        if dpath.exists():
            for fp in sorted(dpath.glob("*.html")):
                if fp.name in {"index.html", "topics.html"}:
                    continue
                targets.append(fp)
    bad = 0
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        missing = [p for p in required if f'name="{p}"' not in src]
        if missing:
            err(fp.relative_to(ROOT).as_posix(),
                f"Twitter card meta missing: {missing}")
            bad += 1
    if bad == 0:
        print(f"[OK] Twitter custom labels present on {len(targets)} articles")


# ─── 5. Homepage Organization + WebSite SearchAction ─────────────────
def check_homepage_brand_schema() -> None:
    fp = ROOT / "index.html"
    if not fp.exists():
        err("index.html", "missing")
        return
    src = fp.read_text(encoding="utf-8")
    issues = []
    if '"@type":"Organization"' not in src and '"@type": "Organization"' not in src:
        issues.append('no Organization JSON-LD (knowledge panel won\'t '
                      'show site logo)')
    elif '"logo"' not in src:
        issues.append('Organization missing logo field')
    if '"@type":"WebSite"' not in src and '"@type": "WebSite"' not in src:
        issues.append('no WebSite JSON-LD')
    if '"SearchAction"' not in src:
        issues.append('no SearchAction (no sitelinks search box in SERPs)')
    if issues:
        for i in issues:
            err("index.html", i)
    else:
        print("[OK] Homepage Organization + WebSite + SearchAction in place")


# ─── 6. Sitemap image encoding sanity ────────────────────────────────
def check_sitemap_image_encoding() -> None:
    fp = ROOT / "sitemap.xml"
    if not fp.exists():
        return
    src = fp.read_text(encoding="utf-8")
    double = src.count("&amp;amp;")
    if double:
        err("sitemap.xml",
            f"{double} instances of &amp;amp; (double-encoded) — "
            f"breaks OG image URLs for Google image fetcher")
    else:
        images = src.count("<image:image>")
        print(f"[OK] sitemap image encoding clean ({images} image entries)")


# ─── 7. Canonical present on every indexable page ───────────────────
def check_canonical_coverage() -> None:
    skip_names = {"404.html", "offline.html", "reset-sw.html"}
    skip_dirs = {".git", "node_modules", "pagefind", "admin"}
    bad = 0
    total = 0
    for fp in sorted(ROOT.rglob("*.html")):
        if fp.relative_to(ROOT).parts[0] in LOCAL_AUDIT_DIRS:
            continue
        parts = fp.relative_to(ROOT).parts
        if any(p in skip_dirs for p in parts):
            continue
        if fp.name in skip_names or fp.name == "admin.html":
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        # Skip noindex pages — canonical still useful but not blocking
        if not re.search(r'<link\s+rel="canonical"\s+href="', src, re.I):
            err(fp.relative_to(ROOT).as_posix(), "missing canonical link")
            bad += 1
        total += 1
    if bad == 0:
        print(f"[OK] canonical link present on all {total} pages")


# ─── 8. Schema uniqueness — no duplicate MedicalWebPage per article ──
def check_no_duplicate_medical_webpage() -> None:
    """CODE_REVIEW C1: every article must have exactly ONE MedicalWebPage
    JSON-LD block. Earlier normalize_schema bug left 46/48 articles with
    duplicates — now deduped in _normalize_schema.dedupe_jsonld_type.
    """
    import json
    pattern = re.compile(
        r'<script\s+type="application/ld\+json"[^>]*>([\s\S]*?)</script>',
        re.I)
    targets: list[Path] = []
    for d in ("blog", "en/blog"):
        dpath = ROOT / d
        if dpath.exists():
            for fp in sorted(dpath.glob("*.html")):
                if fp.name in {"index.html", "topics.html"}:
                    continue
                targets.append(fp)
    bad = 0
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        count = 0
        for m in pattern.finditer(src):
            try:
                obj = json.loads(m.group(1))
            except json.JSONDecodeError as _exc:
                # CODE_REVIEW 2026-05-25 — narrowed + logged.
                print(f"[check_seo_signals] skip malformed JSON-LD in {fp}: {_exc.msg}",
                      file=__import__('sys').stderr)
                continue
            if isinstance(obj, dict) and obj.get("@type") == "MedicalWebPage":
                count += 1
        if count > 1:
            err(fp.relative_to(ROOT).as_posix(),
                f"{count} MedicalWebPage JSON-LD blocks found — should be 1. "
                f"Run _normalize_schema.py to dedupe.")
            bad += 1
    if bad == 0:
        print(f"[OK] no duplicate MedicalWebPage blocks ({len(targets)} articles)")


# ─── 9. Speakable cssSelector must reference real DOM ────────────────
def check_speakable_selectors_resolve() -> None:
    """CODE_REVIEW C4: every selector in speakable.cssSelector must
    match at least one element on the page. Empty selectors leave
    Google Assistant TTS with no audio source.
    """
    import json
    pattern = re.compile(
        r'<script\s+type="application/ld\+json"[^>]*>([\s\S]*?)</script>',
        re.I)
    targets: list[Path] = []
    for d in ("blog", "en/blog"):
        dpath = ROOT / d
        if dpath.exists():
            for fp in sorted(dpath.glob("*.html")):
                if fp.name in {"index.html", "topics.html"}:
                    continue
                targets.append(fp)
    bad = 0
    for fp in targets:
        src = fp.read_text(encoding="utf-8", errors="replace")
        selectors: list[str] = []
        for m in pattern.finditer(src):
            try:
                obj = json.loads(m.group(1))
            except json.JSONDecodeError as _exc:
                # CODE_REVIEW 2026-05-25 — narrowed + logged.
                print(f"[check_seo_signals] skip malformed JSON-LD in {fp}: {_exc.msg}",
                      file=__import__('sys').stderr)
                continue
            if not isinstance(obj, dict):
                continue
            sp = obj.get("speakable")
            if isinstance(sp, dict):
                sel = sp.get("cssSelector")
                if isinstance(sel, list):
                    selectors.extend(sel)
        if not selectors:
            continue  # not all pages have speakable
        unresolved: list[str] = []
        for sel in selectors:
            # Lightweight check on the ROOT term of each selector. Strips
            # combinators (>, +, ~, ' ') and pseudo (:first-of-type, etc.)
            # before testing — we just want to detect "selector targets a
            # completely missing concept" (e.g., itemprop=description when
            # nothing on site uses itemprop). Exact CSS resolution would
            # require parsing the DOM.
            root = re.split(r'\s|>|\+|~', sel.strip(), maxsplit=1)[0]
            root = root.split(':', 1)[0]  # drop pseudo-class
            ok = False
            if root.startswith('#'):
                ok = f'id="{root[1:]}"' in src
            elif root.startswith('.'):
                cls = root[1:]
                ok = (f'class="{cls}"' in src
                      or f'class="{cls} ' in src
                      or f' {cls}"' in src
                      or f' {cls} ' in src)
            elif root.startswith('['):
                am = re.match(r"\[([a-zA-Z-]+)=['\"]([^'\"]+)['\"]\]", root)
                if am:
                    ok = f'{am.group(1)}="{am.group(2)}"' in src
            elif re.match(r'^[a-z][a-z0-9]*$', root):
                # Tag selector — h1, h2, p, div, etc.
                ok = f'<{root}' in src
            if not ok:
                unresolved.append(sel)
        # Spec allows multiple cssSelector entries — Google uses
        # whichever matches. Only flag if NONE resolve (which is the
        # original C4 bug). Partial overlap is fine and expected
        # across heterogeneous article templates.
        if unresolved and len(unresolved) == len(selectors):
            err(fp.relative_to(ROOT).as_posix(),
                f"NO speakable.cssSelector entries resolve to DOM: "
                f"{unresolved}")
            bad += 1
    if bad == 0:
        print(f"[OK] speakable selectors resolve on every article")


# ─── 10. llms-full.txt — no raw data-* attribute bleed ────────────────
def check_llms_full_clean() -> None:
    """CODE_REVIEW C2: llms-full.txt is the AI/LLM corpus. Any raw
    data-en / data-zh / data-cat attribute strings leaking into it
    confuse RAG ingestion (the LLM sees broken HTML in 'clean text').
    """
    fp = ROOT / "llms-full.txt"
    if not fp.exists():
        return
    src = fp.read_text(encoding="utf-8")
    issues = []
    for attr in ("data-en", "data-zh", "data-cat", "data-tag-en"):
        count = src.count(f'{attr}=')
        if count:
            issues.append(f"{count}× {attr}=")
    if issues:
        err("llms-full.txt",
            f"raw HTML attribute strings bleed into RAG corpus: {issues}. "
            f"Update _gen_llms_full.extract_clean_body to strip attrs "
            f"before tag stripping.")
    else:
        print(f"[OK] llms-full.txt has no raw attribute leakage")


# ─── 11. Language versions: self canonical + one reciprocal hreflang cluster ──
HREFLANG_RE = re.compile(r'<link\s+rel="alternate"\s+hreflang="([^"]+)"\s+href="([^"]+)"', re.I)
CANONICAL_RE = re.compile(r'<link\s+rel="canonical"\s+href="([^"]+)"', re.I)
NOINDEX_RE = re.compile(r'<meta[^>]+name="robots"[^>]+content="[^"]*noindex', re.I)


def _file_for_url(url: str) -> Path | None:
    if not url.startswith(DOMAIN + "/"):
        return None
    route = url[len(DOMAIN):].split("#", 1)[0].split("?", 1)[0].rstrip("/")
    if not route:
        return ROOT / "index.html"
    rel = route.lstrip("/")
    for candidate in (ROOT / (rel + ".html"), ROOT / rel / "index.html"):
        if candidate.exists():
            return candidate
    return None


def _url_for_file(fp: Path) -> str:
    rel = fp.relative_to(ROOT).as_posix()
    if rel == "index.html":
        return DOMAIN + "/"
    if rel.endswith("/index.html"):
        return DOMAIN + "/" + rel[:-len("/index.html")]
    return DOMAIN + "/" + rel[:-len(".html")]


# Translated trees: English (D-26), Korean (D-28), Japanese (D-30) and the zh-Hans mirror (D-24).
TRANSLATED_DIRS = ("en", "ko", "ja", "zh-hans")


def check_hreflang_clusters() -> None:
    """DECISIONS D-26 (supersedes D-17): every language version is indexed on
    its own, except the exam section, listed in zh-Hant only (D-44). Google drops one-way or inconsistent hreflang annotations, so:

    * an indexable page under en/, ko/, ja/ or zh-hans/ has a self-referencing canonical;
    * every page that carries hreflang links is itself in its cluster;
    * every member of a cluster exists, is indexable, canonicals to the URL the
      cluster names, and carries the identical cluster (reciprocity);
    * zh-Hant (or zh-Hant-TW) and x-default are present and name the same
      zh-Hant page, which on a zh-Hant page is the page itself;
    * every indexable en/, ko/, ja/ and zh-hans/ page is listed in another page's
      cluster (its original's), not only in its own.
    """
    pages = 0
    bad = 0
    members_seen: set[str] = set()
    for fp in sorted(ROOT.rglob("*.html")):
        parts = fp.relative_to(ROOT).parts
        if parts[0] in LOCAL_AUDIT_DIRS or parts[0] in {".git", "node_modules", "pagefind", "admin"}:
            continue
        if fp.name == "admin.html":
            continue  # the editor's article scaffold, not a published page
        src = fp.read_text(encoding="utf-8", errors="replace")
        rel = fp.relative_to(ROOT).as_posix()
        own = _url_for_file(fp)
        noindex = bool(NOINDEX_RE.search(src))
        exam_dir = parts[1] if parts[0] in TRANSLATED_DIRS and len(parts) > 2 else parts[0]
        if exam_dir == "exam" and len(parts) > 1 and noindex != (parts[0] in TRANSLATED_DIRS):
            err(rel, "D-44: search engines list the zh-Hant exam pages and none of their translations")
            bad += 1
        canon_m = CANONICAL_RE.search(src)
        canon = canon_m.group(1) if canon_m else ""
        if not noindex and parts[0] in TRANSLATED_DIRS and canon != own:
            err(rel, f"translated page must canonical to itself ({own}), found {canon or 'none'}")
            bad += 1
        cluster = sorted(set(HREFLANG_RE.findall(src)))
        if not cluster:
            if not noindex and parts[0] in TRANSLATED_DIRS:
                err(rel, "indexable translated page has no hreflang cluster")
                bad += 1
            continue
        if noindex:
            err(rel, "noindex page carries an hreflang cluster")
            bad += 1
            continue
        pages += 1
        hrefs = {href for _lang, href in cluster}
        langs = [lang for lang, _href in cluster]
        if len(langs) != len(set(langs)):
            err(rel, f"hreflang cluster repeats a language: {langs}")
            bad += 1
        if canon not in hrefs:
            err(rel, f"hreflang cluster does not include the page's canonical ({canon})")
            bad += 1
        by_lang = dict(cluster)
        x_default = by_lang.get("x-default")
        zh_page = by_lang.get("zh-Hant") or by_lang.get("zh-Hant-TW")
        if not x_default or not zh_page or x_default != zh_page:
            err(rel, f"cluster must name the zh-Hant page as zh-Hant/zh-Hant-TW and x-default "
                     f"(x-default={x_default}, zh-Hant={zh_page})")
            bad += 1
        elif parts[0] not in TRANSLATED_DIRS and zh_page != canon:
            err(rel, f"zh-Hant page's cluster must name the page itself as zh-Hant ({zh_page})")
            bad += 1
        for lang, href in cluster:
            target = _file_for_url(href)
            if target is None:
                err(rel, f"hreflang {lang} target has no local page: {href}")
                bad += 1
                continue
            if target == fp:
                # Membership of a translated page is established only by another
                # page's cluster (its original's), never by its own self-reference.
                continue
            tsrc = target.read_text(encoding="utf-8", errors="replace")
            trel = target.relative_to(ROOT).as_posix()
            if NOINDEX_RE.search(tsrc):
                err(rel, f"hreflang {lang} advertises noindex page {trel}")
                bad += 1
                continue
            tcanon = CANONICAL_RE.search(tsrc)
            if not tcanon or tcanon.group(1) != href:
                err(rel, f"hreflang {lang} target {trel} canonicals elsewhere "
                         f"({tcanon.group(1) if tcanon else 'none'})")
                bad += 1
            if sorted(set(HREFLANG_RE.findall(tsrc))) != cluster:
                err(rel, f"hreflang {lang} target {trel} carries a different cluster (not reciprocal)")
                bad += 1
            members_seen.add(trel)
    for fp in sorted(p for d in TRANSLATED_DIRS for p in (ROOT / d).rglob("*.html")):
        trel = fp.relative_to(ROOT).as_posix()
        if trel in members_seen or NOINDEX_RE.search(fp.read_text(encoding="utf-8", errors="replace")):
            continue
        err(trel, "indexable translated page is not in its original's hreflang cluster")
        bad += 1
    if bad == 0:
        print(f"[OK] hreflang clusters self-consistent and reciprocal on {pages} pages")


# ─── 12. Mojibake detector — no literal '????' bleed in data-* attrs ──
def check_no_mojibake_in_data_attrs() -> None:
    """CODE_REVIEW (post-launch) — detected on 2026-05-19 that
    blog/index.html + en/blog/index.html each carried one hand-injected
    article card where every CJK char in data-zh / text content was
    replaced with literal '?' (likely from a cp950 console paste or
    an ASCII-coerced copy step).

    Heuristic: any `data-(zh|en|cat|tag)="...??...??..."` value with
    3+ consecutive '?' chars is almost certainly mojibake, not real
    content. Catches both pre-baked cards in index files and any
    future hand-edits.

    The dynamic loader in blog-hub.js renders cards from DN.ARTICLES
    (which carries proper UTF-8), so stray static cards are usually
    duplicates anyway — best to delete rather than repair.
    """
    skip_dirs = {".git", "node_modules", "pagefind", "admin"}
    skip_names = {"404.html", "offline.html", "reset-sw.html",
                  "admin.html", "CODE_REVIEW.md"}
    bad = 0
    # Match `data-WHATEVER="...???..."` or chip body with 3+ literal ?s
    mojibake_attr_re = re.compile(
        r'data-(?:zh|en|cat|tag|tag-en|emoji)="[^"]*\?{3,}[^"]*"',
        re.IGNORECASE,
    )
    for fp in sorted(ROOT.rglob("*.html")):
        if fp.relative_to(ROOT).parts[0] in LOCAL_AUDIT_DIRS:
            continue
        parts = fp.relative_to(ROOT).parts
        if any(p in skip_dirs for p in parts):
            continue
        if fp.name in skip_names:
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        m = mojibake_attr_re.search(src)
        if m:
            err(fp.relative_to(ROOT).as_posix(),
                f"mojibake in data-* attribute (3+ consecutive '?' literals): "
                f"{m.group(0)[:80]}... — likely cp950/ASCII coercion damage. "
                f"Delete the offending card if it's a hand-injected duplicate "
                f"of a DN.ARTICLES entry; the dynamic loader will render it.")
            bad += 1
    if bad == 0:
        print(f"[OK] no mojibake '????' literals detected in data-* attrs")


# ─── 13. Drug schema MUST BE ABSENT (GSC WNC-10030322 fix 2026-05-23) ─
def check_drug_schema_present() -> None:
    """INVERTED 2026-05-23: Drug schema was retracted because Google
    Search Console started flagging the blocks as "Product snippets"
    requiring offers / review / aggregateRating (WNC-10030322).

    Now we check the OPPOSITE: no article should carry a dn-drug-schema
    block. If one drifts back in (e.g., from a half-reverted commit or
    a stale local edit), the build should fail until cleaned.
    """
    blog = ROOT / "blog"
    en_blog = ROOT / "en" / "blog"
    stray = 0
    for base in (blog, en_blog):
        if not base.exists():
            continue
        for fp in sorted(base.glob("*.html")):
            src = fp.read_text(encoding="utf-8", errors="replace")
            if 'id="dn-drug-schema"' in src:
                err(fp.relative_to(ROOT).as_posix(),
                    "carries <script id=\"dn-drug-schema\"> block — "
                    "Drug schema was retracted 2026-05-23 to fix GSC "
                    "Product-snippet validation error. Re-run "
                    "_normalize_drug_schema.py to strip.")
                stray += 1
    if stray == 0:
        print("[OK] Drug schema correctly absent (GSC WNC-10030322 fix)")


# ─── 14. Citations @graph present on every blog article ──────────────
def check_citations_block_present() -> None:
    """Every indexable blog article must carry `<script id="dn-citations">`
    with a non-empty ScholarlyArticle @graph. Locks in the 673 Vancouver
    refs auto-parsed and shipped 2026-05-21.
    Skip articles where the references section is intentionally empty
    (FAQ pages, NHI policy summaries)."""
    skip = {"dermatology-faq", "nhi-derm-drugs"}
    blog = ROOT / "blog"
    if not blog.exists():
        return
    missing = 0
    for fp in sorted(blog.glob("*.html")):
        if fp.stem in skip or fp.name in {"index.html", "topics.html"}:
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        if 'id="dn-citations"' not in src:
            # Check whether the article has a references section at all
            if '<ol class="references"' in src:
                err(fp.relative_to(ROOT).as_posix(),
                    "has <ol class=\"references\"> but no "
                    "<script id=\"dn-citations\"> block — re-run "
                    "_normalize_citations.py")
                missing += 1
    if missing == 0:
        print(f"[OK] Citation @graph blocks present on all articles with references")


# ─── 15. Glossary DefinedTermSet populated (≥50 entries) ─────────────
def check_glossary_termset_populated() -> None:
    """Both glossary pages must carry a DefinedTermSet with at least 50
    hasDefinedTerm entries. Catches legacy-stub regression (the page
    historically shipped a `DefinedTermSet` block with `hasDefinedTerm:
    []` — empty schema is worse than no schema)."""
    import json as _json
    for rel in ("glossary.html", "en/glossary.html"):
        fp = ROOT / rel
        if not fp.exists():
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        found = False
        for m in re.finditer(
            r'<script type="application/ld\+json">([\s\S]*?)</script>',
            src,
        ):
            try:
                obj = _json.loads(m.group(1))
            except _json.JSONDecodeError:
                continue
            if obj.get("@type") != "DefinedTermSet":
                continue
            terms = obj.get("hasDefinedTerm") or []
            if not isinstance(terms, list) or len(terms) < 50:
                err(rel,
                    f"DefinedTermSet has only {len(terms) if isinstance(terms, list) else 0} "
                    f"hasDefinedTerm entries (≥50 required) — re-run "
                    f"_normalize_glossary_schema.py")
                continue
            found = True
            break
        if not found:
            err(rel, "no populated DefinedTermSet found")
    if not any('glossary' in e for e in errors[-2:]):
        print(f"[OK] Glossary DefinedTermSet populated (≥50 entries on each locale)")


# ─── 16. WebApplication @graph on /tools (≥10 apps) ──────────────────
def check_tools_schema_present() -> None:
    """tools.html (+ EN mirror) must carry a populated WebApplication
    @graph (≥10 apps) — one per calculator. Lower count = regression
    on the 2026-05-21 calculator-schema shipment."""
    import json as _json
    for rel in ("tools.html", "en/tools.html"):
        fp = ROOT / rel
        if not fp.exists():
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        m = re.search(
            r'<script type="application/ld\+json" id="dn-tools-schema">'
            r'([\s\S]*?)</script>',
            src,
        )
        if not m:
            err(rel, "no <script id=\"dn-tools-schema\"> block found — "
                     "re-run _normalize_tools_schema.py")
            continue
        try:
            obj = _json.loads(m.group(1))
        except _json.JSONDecodeError:
            err(rel, "dn-tools-schema block is not valid JSON")
            continue
        graph = obj.get("@graph") or []
        if len(graph) < 10:
            err(rel,
                f"dn-tools-schema @graph has {len(graph)} apps (≥10 required)")
    if not any('tools' in e for e in errors[-2:]):
        print(f"[OK] Tools WebApplication @graph populated (≥10 apps on each locale)")


# ─── 17. Article metadata: keywords + lastReviewed + audience ────────
def check_article_metadata_fields() -> None:
    """Every MedicalWebPage block on a blog article must carry the
    three fields shipped on 2026-05-21:
      - keywords (string)
      - lastReviewed (YYYY-MM-DD)
      - audience.audienceType (Patient or [Patient,Clinician])
    Missing any of these = regression on _normalize_article_metadata.py
    """
    import json as _json
    blog = ROOT / "blog"
    if not blog.exists():
        return
    skip = {"index.html", "topics.html"}
    bad = 0
    for fp in sorted(blog.glob("*.html")):
        if fp.name in skip:
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(
            r'<script type="application/ld\+json">([\s\S]*?)</script>',
            src,
        ):
            try:
                obj = _json.loads(m.group(1))
            except _json.JSONDecodeError:
                continue
            if obj.get("@type") != "MedicalWebPage":
                continue
            missing = []
            if not obj.get("keywords"):
                missing.append("keywords")
            if not obj.get("lastReviewed"):
                missing.append("lastReviewed")
            aud = obj.get("audience")
            if not (isinstance(aud, dict) and aud.get("audienceType")):
                missing.append("audience.audienceType")
            if missing:
                err(fp.relative_to(ROOT).as_posix(),
                    f"MedicalWebPage missing field(s): {', '.join(missing)} — "
                    f"re-run _normalize_article_metadata.py")
                bad += 1
            break
    if bad == 0:
        print(f"[OK] Article keywords + lastReviewed + audience fields present")


def check_no_ad_placeholder_text() -> None:
    """CODE_REVIEW TD-49 — SEO_AUDIT A2 stripped the visible '廣告位 · AdSense'
    placeholder from ad-slot divs so Googlebot stops indexing empty ad inventory,
    but nothing asserted the result. `_normalize_ad_slots.py` fails soft (it just
    reports how many it cleared and returns 0), so if its anchors ever stop
    matching, the placeholder text quietly returns to indexable pages with a
    green gate. This is the missing product-side control for that generator.
    """
    # Scoped to ad-slot elements so prose that legitimately discusses AdSense is
    # never flagged. The placeholder forms are enumerated INDEPENDENTLY of
    # _normalize_ad_slots.PLACEHOLDER_BODY_RE on purpose — same rule as
    # _check_robots.REQUIRED_BLOCKED: importing the generator's pattern would let
    # a future narrowing of the stripper silently narrow this guard with it.
    # Keep this list a superset of what the stripper handles.
    # Match ANY element whose class token list contains ad-slot, with either
    # quote style — not just `<div class="...">`. Copying the normalizer's
    # narrower anchor would inherit its blind spots (e.g. `<section>` or
    # single-quoted attributes) and defeat the point of an independent product
    # assertion. The body is compared after stripping nested tags so
    # `<span>AdSense</span>` inside the slot is still caught.
    # Match only the OPENING tag, then read forward to its closing tag. Matching
    # the whole element in one regex looks tidier but silently misses nested
    # slots: an enclosing `<div class="prose">…` matches first and finditer
    # resumes after it, swallowing the ad-slot inside. (Caught by testing a slot
    # inserted into a real article rather than a bare string.)
    slot_open_re = re.compile(
        r"""<(?P<tag>[a-z][\w-]*)\b[^>]*\bclass\s*=\s*(?P<q>["'])(?P<cls>[^"']*)(?P=q)[^>]*>""",
        re.I,
    )
    placeholder_body_re = re.compile(
        r'^\s*(?:廣告位\s*[·•]?\s*AdSense|廣告位|Ad\s+slot[^<]*|Ad\s+placement[^<]*|AdSense)\s*$',
        re.I,
    )
    # Either quote style, to match slot_open_re — a single-quoted
    # data-zh='廣告位' is just as invisible to a reader of the rendered page.
    placeholder_attr_re = re.compile(
        r"""\bdata-(?:zh|en)\s*=\s*(?P<aq>["'])\s*"""
        r"""(?:廣告位|Ad\s+slot|Ad\s+placement|AdSense)[^"']*(?P=aq)""",
        re.I,
    )
    bad = 0
    for fp in sorted(ROOT.rglob("*.html")):
        if fp.relative_to(ROOT).parts[0] in LOCAL_AUDIT_DIRS:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        if any(part in {".git", "node_modules", "pagefind"} for part in fp.relative_to(ROOT).parts):
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        if re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', src, re.I):
            continue
        for m in slot_open_re.finditer(src):
            if "ad-slot" not in m.group("cls").split():
                continue
            # Depth-balanced close: taking the FIRST </tag> would stop at a
            # same-tag child, e.g. `<div class="ad-slot"><div/>AdSense</div>`
            # would yield only the inner div and miss the visible placeholder.
            # Same counting approach as _normalize_schema._extract_prose_container.
            tag = m.group("tag")
            tag_re = re.compile(rf"<(?P<slash>/?){re.escape(tag)}\b[^>]*>", re.I)
            depth, pos, end = 1, m.end(), None
            while depth > 0:
                nxt = tag_re.search(src, pos)
                if not nxt:
                    break
                depth += -1 if nxt.group("slash") else 1
                pos = nxt.end()
                if depth == 0:
                    end = nxt.start()
            body = src[m.end():end] if end is not None else src[m.end():m.end() + 300]
            rendered = re.sub(r"<[^>]+>", "", body)
            if placeholder_body_re.match(rendered) or placeholder_attr_re.search(m.group(0)):
                err(rel, "indexable page still renders ad-slot placeholder text/attrs "
                         "— re-run _normalize_ad_slots.py")
                bad += 1
                break
    if bad == 0:
        print("[OK] No ad-slot placeholder text on indexable pages")


# ─── 20. Share images are rasters, sized, and per-page ───────────────
# CODE_REVIEW SEO-1/2/4 — every rule below is a defect that shipped, not a
# hypothetical. og:image pointed at /api/og on 28 articles and on support.html,
# and that endpoint answers image/svg+xml, which Facebook, X and LINE all
# ignore: those pages shared with no preview card at all, for months, while
# every checker here reported success. The homepage shared a 512x512 logo.
# Ten pages declared no dimensions. And the JSON-LD `image` on 55 articles was
# the site logo, so Search and Discover drew the same thumbnail for all of them.
SHARE_PAGE_SKIP = {"404.html", "offline.html", "admin.html", "reset-sw.html"}
RASTER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
# Article-scoped floors (blog/ only). MIN_SHARE_PAGES below covers the
# share-image sweep, which spans both locales and is therefore much larger.
# D-22 merges several older pages of one disease into a single overview, so the
# article count falls on purpose (54 after the psoriasis merge). The floor only
# catches a scan that silently found too little; it is not a quality bar.
MIN_ARTICLE_NODES = 50
MIN_SHARE_PAGES = 120
MIN_SITEMAP_ARTICLES = 50      # a noindex article is legitimately not listed
MIN_CARD_EDGE = 600            # Facebook/X want >=600px on the short side


def _share_pages() -> list[Path]:
    """Every page that can be shared — BOTH locales.

    CODE_REVIEW TD-70 — this enumerated the ZH root and blog/ only, so the
    whole /en mirror was outside every share-image rule here. Those pages are
    index,follow and carry their own OG and Twitter metadata, so half the
    site's share cards were unchecked while the gate reported success. They
    happen to be clean (they inherit from the ZH pages), which is exactly why
    nobody would have noticed the coverage hole.
    """
    pages: list[Path] = []
    for directory in (ROOT, ROOT / "blog", ROOT / "en", ROOT / "en" / "blog", ROOT / "exam"):
        if directory.exists():
            pages += [p for p in sorted(directory.glob("*.html"))
                      if p.name not in SHARE_PAGE_SKIP]
    return pages


def _local_asset(url: str) -> Path | None:
    if not url.startswith(DOMAIN + "/"):
        return None
    return ROOT / url[len(DOMAIN) + 1:].split("?")[0]


def check_share_images() -> None:
    from _normalize_social_images import image_size

    pages = _share_pages()
    bad = 0
    sized = 0
    for fp in pages:
        rel = fp.relative_to(ROOT).as_posix()
        src = fp.read_text(encoding="utf-8", errors="replace")
        # CODE_REVIEW SEO-5 round 2 — twitter:image used to get the suffix
        # tests but never the does-it-exist test, so pointing it at
        # https://example.com/nope.png passed. Both fields now go through the
        # same resolution, and they must agree: two different share images for
        # one page is a defect whichever one is wrong.
        urls: dict[str, str] = {}
        for prop, attr in (("og:image", "property"), ("twitter:image", "name")):
            found = re.findall(rf'<meta\s+{attr}="{prop}"\s+content="([^"]+)"',
                               src, re.I)
            if not found:
                err(rel, f"no {prop} — the page has no share card")
                bad += 1
                continue
            # CODE_REVIEW SEO-5 round 3 — this used re.search and looked at the
            # first match only, so 44 articles carrying TWO twitter:image tags
            # passed. They agreed at the time, which is precisely why nobody
            # would notice until they stopped agreeing and a crawler took the
            # stale one.
            if len(found) > 1:
                err(rel, f"{len(found)} {prop} tags — a page has one share "
                         f"image, and a crawler may pick either: {sorted(set(found))}")
                bad += 1
            url = found[0]
            urls[prop] = url
            if "/api/og" in url:
                err(rel, f"{prop} points at /api/og, which serves image/svg+xml; "
                         f"no major platform renders an SVG share card")
                bad += 1
            elif not url.lower().endswith(RASTER_SUFFIXES):
                err(rel, f"{prop} is not a raster image: {url}")
                bad += 1
            elif "logo-512" in url:
                err(rel, f"{prop} is the 512x512 site logo, not a card for this "
                         f"page — run: python _gen_og_cards.py")
                bad += 1
            else:
                asset = _local_asset(url)
                if asset is None or not asset.exists():
                    err(rel, f"{prop} does not resolve to a committed file: {url}")
                    bad += 1
        if len(urls) == 2 and urls["og:image"] != urls["twitter:image"]:
            err(rel, f"og:image and twitter:image disagree: "
                     f"{urls['og:image']} vs {urls['twitter:image']}")
            bad += 1

        og_url = urls.get("og:image")
        if not og_url:
            continue
        asset = _local_asset(og_url)
        if asset is None or not asset.exists():
            continue                    # already reported above
        size = image_size(asset)
        if size is None:
            # CODE_REVIEW SEO-5 round 2 — an unparsed file used to fall
            # straight into the success branch: a WebP or a truncated PNG
            # skipped BOTH the dimension match and the minimum-edge test, so a
            # corrupt share image would have been reported as verified.
            err(rel, f"share image cannot be decoded, so its dimensions cannot "
                     f"be verified: {og_url}")
            bad += 1
            continue
        declared = {}
        for key in ("og:image:width", "og:image:height"):
            dm = re.search(rf'<meta\s+property="{key}"\s+content="(\d+)"', src, re.I)
            declared[key] = int(dm.group(1)) if dm else None
        if declared["og:image:width"] is None or declared["og:image:height"] is None:
            err(rel, "og:image:width / og:image:height missing")
            bad += 1
        elif (declared["og:image:width"], declared["og:image:height"]) != size:
            err(rel, f"og:image dimensions declared "
                     f"{declared['og:image:width']}x{declared['og:image:height']} "
                     f"but the file is {size[0]}x{size[1]}")
            bad += 1
        else:
            sized += 1
        if max(size) < MIN_CARD_EDGE:
            err(rel, f"share image is only {size[0]}x{size[1]}; platforms want at "
                     f"least {MIN_CARD_EDGE}px on the long side")
            bad += 1
        # CODE_REVIEW TD-70 — about.html shared an 800x1199 studio portrait.
        # Facebook and X centre-crop a share image to roughly 1.91:1, so a tall
        # portrait loses its subject: on that one it sliced a band across the
        # coat and cut the head off entirely. Landscape is not a preference
        # here, it is what survives the crop.
        if size[0] <= size[1]:
            err(rel, f"share image is {size[0]}x{size[1]} — portrait or square. "
                     f"Platforms crop to landscape, so whatever the picture is "
                     f"OF gets cropped out")
            bad += 1

    if len(pages) < MIN_SHARE_PAGES:
        err("share-images", f"only {len(pages)} page(s) inspected (expected >= "
                            f"{MIN_SHARE_PAGES}) — discovery is broken")
    elif bad == 0:
        print(f"[OK] share images: {len(pages)} pages carry a per-page raster card, "
              f"{sized} with dimensions matching the file on disk")


def check_article_jsonld_image() -> None:
    """The article's structured-data image is its own card, not the site logo."""
    import json

    targets = [p for p in sorted((ROOT / "blog").glob("*.html"))
               if p.name not in {"index.html", "topics.html"}]
    bad = 0
    checked = 0
    # CODE_REVIEW SEO-5 round 2 — a node with no `image` used to be skipped,
    # and the global floor stayed satisfied by the other 61 blocks, so
    # DELETING an article's image passed the gate. Coverage is now per PAGE:
    # every article must carry at least one article node with a good image.
    for fp in targets:
        rel = fp.relative_to(ROOT).as_posix()
        src = fp.read_text(encoding="utf-8", errors="replace")
        good_on_page = 0
        nodes_on_page = 0
        for m in re.finditer(r'<script type="application/ld\+json">([\s\S]*?)</script>',
                             src):
            try:
                doc = json.loads(m.group(1))
            except ValueError:
                continue
            for node in (doc.get("@graph") or [doc]):
                if node.get("@type") not in ("MedicalWebPage", "MedicalScholarlyArticle"):
                    continue
                nodes_on_page += 1
                image = node.get("image")
                if image is None:
                    continue
                checked += 1
                url = image.get("url") if isinstance(image, dict) else image
                if not url or "logo-512" in str(url):
                    err(rel, f"{node.get('@type')} image is the site logo — Search "
                             f"and Discover pick their thumbnail from this field")
                    bad += 1
                elif f"/assets/og/{fp.stem}." not in str(url):
                    err(rel, f"{node.get('@type')} image is not this article's own "
                             f"card: {url}")
                    bad += 1
                else:
                    good_on_page += 1
        if nodes_on_page == 0:
            err(rel, "no MedicalWebPage / MedicalScholarlyArticle block at all")
            bad += 1
        elif good_on_page == 0:
            err(rel, "no article node carries this page's own card as its image — "
                     "Search and Discover have no thumbnail to pick")
            bad += 1
    if checked < MIN_ARTICLE_NODES:
        err("article-jsonld-image",
            f"only {checked} article image field(s) seen (expected >= "
            f"{MIN_ARTICLE_NODES}) — the scan found nothing to check")
    elif bad == 0:
        print(f"[OK] every article's JSON-LD image is its own card "
              f"({len(targets)} pages, {checked} blocks)")


def check_lastmod_matches_datemodified() -> None:
    """One freshness answer per URL, not two.

    CODE_REVIEW SEO-3 — <lastmod> was emitted from DN.ARTICLES' PUBLICATION
    date while the page's own dateModified said something else, so 54 of 57
    URLs carried two contradictory freshness claims.
    """
    sitemap = ROOT / "sitemap.xml"
    if not sitemap.exists():
        err("sitemap.xml", "missing")
        return
    entries = dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>",
                              sitemap.read_text(encoding="utf-8", errors="replace")))
    bad = 0
    compared = 0
    for fp in sorted((ROOT / "blog").glob("*.html")):
        if fp.name in {"index.html", "topics.html"}:
            continue
        src = fp.read_text(encoding="utf-8", errors="replace")
        rel = fp.relative_to(ROOT).as_posix()
        # CODE_REVIEW SEO-5 round 2 — an article missing from sitemap.xml used
        # to be silently skipped, so DELETING URLs from the sitemap — the
        # failure that removes a page from discovery entirely — kept the gate
        # green. An indexable article must be listed; a noindex one must not.
        robots = re.search(r'<meta\s+name="robots"\s+content="([^"]*)"', src, re.I)
        indexable = not (robots and "noindex" in robots.group(1).lower())
        lastmod = entries.get(f"{DOMAIN}/blog/{fp.stem}")
        if indexable and not lastmod:
            err(rel, "indexable article is absent from sitemap.xml")
            bad += 1
            continue
        if not indexable and lastmod:
            err(rel, "noindex article is listed in sitemap.xml")
            bad += 1
            continue
        dm = re.search(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})', src)
        if not lastmod:
            continue                    # noindex, correctly unlisted
        if not dm:
            err(rel, "listed in sitemap.xml but the page has no dateModified")
            bad += 1
            continue
        compared += 1
        if not lastmod.startswith(dm.group(1)):
            err(fp.relative_to(ROOT).as_posix(),
                f"sitemap lastmod {lastmod} disagrees with dateModified "
                f"{dm.group(1)}")
            bad += 1
    # Lower than MIN_ARTICLE_NODES on purpose: a noindex article is correctly
    # absent from the sitemap, so the two counts are not meant to agree.
    if compared < MIN_SITEMAP_ARTICLES:
        err("sitemap-lastmod", f"only {compared} URL(s) compared (expected >= "
                               f"{MIN_SITEMAP_ARTICLES}) — the sitemap or the scan "
                               f"is broken")
    elif bad == 0:
        print(f"[OK] sitemap lastmod agrees with dateModified on all {compared} articles")


PHYSICIAN_ID = f"{DOMAIN}/about#physician"
REVIEW_DATES_FILE = ROOT / "_review_dates.json"


def _review_dates() -> dict[str, str]:
    import json
    try:
        data = json.loads(REVIEW_DATES_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {slug: entry["date"] for slug, entry in data.items()
            if not slug.startswith("_") and isinstance(entry, dict)
            and isinstance(entry.get("date"), str)}


REVIEW_DATES = _review_dates()
# Taipei, not the host clock. CI runs this on ubuntu-latest with no TZ set, so
# date.today() there is UTC — and a review the physician records between 00:00
# and 08:00 Taipei is then "in the future" for up to eight hours, failing the
# gate on a correct date. Fixed +08:00 rather than ZoneInfo: Taiwan has had no
# DST since 1979, so the offset is exact and needs no tzdata. Must stay in step
# with _record_review.taipei_today(), which writes the values this compares.
_TAIPEI = __import__("datetime").timezone(__import__("datetime").timedelta(hours=8))
_TODAY = __import__("datetime").datetime.now(_TAIPEI).date()


def _as_date(value: str):
    """A real calendar date, or None. Never a pattern match."""
    from datetime import date as _date
    try:
        return _date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def check_article_fields_current() -> None:
    """An article node's fields must match the page they are derived from.

    CODE_REVIEW TD-66 — presence was never the problem. _normalize_schema
    rewrites an article block INTO a MedicalWebPage and so never matches its
    own output again; from then on a second, shorter list of fields owned it.
    `headline`, `publisher` and `mainEntityOfPage` were only in the first list,
    so they FROZE at whatever value the block held when it was converted —
    present, well-formed, and silently stale. Three articles were still
    publishing a headline the page had stopped using.

    Checking the value against its source is what makes that visible; checking
    that the key exists would not have.
    """
    import json

    targets = [p for p in sorted((ROOT / "blog").glob("*.html"))
               if p.name not in {"index.html", "topics.html"}]
    bad = 0
    checked = 0
    for fp in targets:
        rel = fp.relative_to(ROOT).as_posix()
        src = fp.read_text(encoding="utf-8", errors="replace")
        tm = re.search(r"<title>([\s\S]*?)</title>", src, re.I)
        cm = re.search(r'<link\s+rel="canonical"\s+href="([^"]*)"', src, re.I)
        if not tm or not cm:
            err(rel, "no <title> or no canonical — cannot verify article fields")
            bad += 1
            continue
        expected_title = re.sub(r"\s+", " ", tm.group(1)).split("|")[0].strip()
        canonical = cm.group(1)
        for m in re.finditer(r'<script type="application/ld\+json">([\s\S]*?)</script>',
                             src):
            try:
                doc = json.loads(m.group(1))
            except ValueError:
                continue
            for node in (doc.get("@graph") or [doc]):
                if node.get("@type") not in ("MedicalWebPage", "MedicalScholarlyArticle"):
                    continue
                # The primary node is the one that claims to BE the page.
                if node.get("mainEntityOfPage") != canonical:
                    continue
                checked += 1
                if node.get("name") != expected_title:
                    err(rel, f"JSON-LD name is stale: {node.get('name')!r} vs the "
                             f"page's own title {expected_title!r}")
                    bad += 1
                if node.get("headline") != expected_title:
                    err(rel, f"JSON-LD headline is stale: {node.get('headline')!r} "
                             f"vs {expected_title!r}")
                    bad += 1
                for field in ("author", "publisher", "reviewedBy"):
                    value = node.get(field)
                    if not isinstance(value, dict) or value.get("@id") != PHYSICIAN_ID:
                        err(rel, f"{field} is not the physician reference: {value!r}")
                        bad += 1
                # CODE_REVIEW TD-74 — lastReviewed is a claim that a physician
                # REVIEWED this page on that date. It must equal what the
                # physician recorded, and must not be derived from anything the
                # pipeline can move on its own.
                #
                # An earlier version of this rule required
                # lastReviewed == dateModified. That was itself the bug: an
                # automated edit to the prose moves dateModified, so the rule
                # was enforcing "editing the text counts as a medical review".
                # The gate has to compare against the declaration.
                reviewed = str(node.get("lastReviewed") or "")[:10]
                declared = REVIEW_DATES.get(fp.stem)
                if declared and reviewed != declared:
                    err(rel, f"lastReviewed {reviewed!r} does not match the "
                             f"recorded review date {declared!r} — nothing in "
                             f"the pipeline may move a medical review claim")
                    bad += 1
                elif not declared:
                    err(rel, f"no review date recorded in "
                             f"{REVIEW_DATES_FILE.name} for this article")
                    bad += 1
                # CODE_REVIEW TD-75 — bound the claim at both ends. A review
                # cannot predate publication (nobody read an article that did
                # not exist) and cannot be in the future. Neither was checkable
                # while the date was derived; now that it is declared by hand,
                # a typo is the realistic failure and these are what catch it.
                #
                # PARSED, not compared as strings: 2026-06-31 matches every
                # date-shaped pattern in this repo and is not a day that
                # exists. String ordering would have let it through both bounds
                # while the page published an invalid dateline.
                published = str(node.get("datePublished") or "")[:10]
                reviewed_d = _as_date(reviewed)
                published_d = _as_date(published)
                if reviewed and reviewed_d is None:
                    err(rel, f"lastReviewed {reviewed!r} is not a real date")
                    bad += 1
                elif reviewed_d:
                    if published_d and reviewed_d < published_d:
                        err(rel, f"lastReviewed {reviewed} predates "
                                 f"datePublished {published}")
                        bad += 1
                    if reviewed_d > _TODAY:
                        err(rel, f"lastReviewed {reviewed} is in the future")
                        bad += 1
    if checked < MIN_ARTICLE_NODES:
        err("article-fields", f"only {checked} primary article node(s) found "
                              f"(expected >= {MIN_ARTICLE_NODES}) — every article "
                              f"should have exactly one")
    elif bad == 0:
        print(f"[OK] article JSON-LD fields match their page ({checked} primary nodes)")


CONTENT_DATES_FILE = ROOT / "_content_dates.json"
_ISO = r"(\d{4}-\d{2}-\d{2})"
VISIBLE_DATES = {
    "zh": re.compile(rf"^內容更新 {_ISO} · 醫師審閱 {_ISO}$"),
    "en": re.compile(rf"^Content updated {_ISO} · Chinese original physician-reviewed {_ISO}$"),
}
DATES_PILL_RE = re.compile(
    r'<span\b[^>]*\bdata-dn-article-dates=""[^>]*>'
    r'(?P<body>(?:<span\b[^>]*>[^<]*</span>|[^<])*)</span>')
# Each half of the pill is its own translated, non-breaking span.
PILL_HALF_RE = re.compile(r'<span\b(?P<attrs>[^>]*)>(?P<text>[^<]*)</span>')
# The retired single-date header text ("更新 2026-05-05", "更新日期 · …",
# "Updated · …") must not survive anywhere in the header next to the pill.
RETIRED_DATE_RE = re.compile(r"(?:更新(?:日期)?|Updated)\s*(?:·\s*)?\d{4}-\d{2}-\d{2}", re.I)


def _content_dates() -> dict[str, str]:
    import json
    try:
        data = json.loads(CONTENT_DATES_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {slug: entry["date"] for slug, entry in data.items()
            if isinstance(entry, dict) and isinstance(entry.get("date"), str)}


def _primary_article_node(src: str) -> dict | None:
    import json
    cm = re.search(r'<link\s+rel="canonical"\s+href="([^"]*)"', src, re.I)
    if not cm:
        return None
    for m in re.finditer(r'<script type="application/ld\+json">([\s\S]*?)</script>', src):
        try:
            doc = json.loads(m.group(1))
        except ValueError:
            continue
        if not isinstance(doc, dict):
            continue
        for node in (doc.get("@graph") or [doc]):
            if (isinstance(node, dict)
                    and node.get("@type") in ("MedicalWebPage", "MedicalScholarlyArticle")
                    and node.get("mainEntityOfPage") == cm.group(1)):
                return node
    return None


def check_visible_article_dates() -> None:
    """The header dates a reader sees must be the dates the page declares.

    Owner's decision 2026-10-17: every article header shows
    "內容更新 <dateModified> · 醫師審閱 <lastReviewed>" (English mirror:
    "Content updated … · Chinese original physician-reviewed …"). The single hand-typed
    "更新 YYYY-MM-DD" it replaces was maintained by nobody: nhi-derm-drugs
    still said 2026-05-05 after its 2026-10 NHI rewrite, and readers took that
    to mean the NHI rules were never updated.

    Each visible date is compared with BOTH its JSON-LD field and its ledger,
    so neither a stale page nor a page normalized from the wrong ledger passes:
      content date == dateModified == _content_dates.json
      review date  == lastReviewed (Chinese page) == _review_dates.json (TD-74: declared by
                      the physician, never derived)
    """
    content_ledger = _content_dates()
    bad = 0
    checked = 0
    for zh_fp in sorted((ROOT / "blog").glob("*.html")):
        if zh_fp.name in {"index.html", "topics.html"}:
            continue
        for lang, fp in (("zh", zh_fp), ("en", ROOT / "en" / "blog" / zh_fp.name)):
            if not fp.exists():
                continue  # mirror coverage is _check_en_internal_links' job
            rel = fp.relative_to(ROOT).as_posix()
            src = fp.read_text(encoding="utf-8", errors="replace")
            h1 = re.search(r"<h1\b", src)
            pills = list(DATES_PILL_RE.finditer(src))
            if not h1 or len(pills) != 1:
                err(rel, f"expected exactly one header dates pill before <h1>, "
                         f"found {len(pills)}")
                bad += 1
                continue
            pill = pills[0]
            eyebrow_start = src.rfind("<div", 0, pill.start())
            if pill.end() > h1.start() or src.find("</div>", pill.end()) > h1.start() \
                    or re.search(r"<div\b", src[pill.end():h1.start()]):
                err(rel, "header dates pill is not in the label directly above <h1>")
                bad += 1
                continue
            eyebrow = src[eyebrow_start:h1.start()]
            if re.match(r'<div\b[^>]*\bdata-en="', eyebrow):
                err(rel, "header label carries data-en on the <div>; data-en "
                         "rendering would replace the dates pill")
                bad += 1
            leftover = RETIRED_DATE_RE.search(eyebrow.replace(pill.group(0), ""))
            if leftover:
                err(rel, f"retired single-date header text {leftover.group(0)!r} "
                         f"is still shown next to the dates pill")
                bad += 1
            if re.match(r'<span\b[^>]*\bdata-(?:zh|en)="', pill.group(0)):
                err(rel, "header dates pill carries its own data-zh/data-en; "
                         "translation belongs on its two non-breaking halves")
                bad += 1
            body = pill.group("body")
            visible = re.sub(r"<[^>]+>", "", body)
            halves = list(PILL_HALF_RE.finditer(body))

            def joined(attr: str) -> str | None:
                values = [re.search(rf'\s{attr}="([^"]*)"', h.group("attrs")) for h in halves]
                if len(values) != 2 or not all(values):
                    return None
                return " · ".join(v.group(1) for v in values)

            zh_attr, en_attr = joined("data-zh"), joined("data-en")
            parsed = {
                "visible": VISIBLE_DATES[lang].match(visible),
                "data-zh": VISIBLE_DATES["zh"].match(zh_attr) if zh_attr else None,
                "data-en": VISIBLE_DATES["en"].match(en_attr) if en_attr else None,
            }
            missing = [name for name, m in parsed.items() if m is None]
            if missing:
                err(rel, f"header dates pill {visible!r} is not the "
                         f"two-date wording ({', '.join(missing)})")
                bad += 1
                continue
            pairs = {name: m.groups() for name, m in parsed.items()}
            if len(set(pairs.values())) != 1:
                err(rel, f"header dates disagree between visible text and "
                         f"data-zh/data-en: {pairs}")
                bad += 1
                continue
            content, reviewed = pairs["visible"]
            node = _primary_article_node(src)
            if node is None:
                err(rel, "no primary article JSON-LD node to compare header dates with")
                bad += 1
                continue
            checked += 1
            modified = str(node.get("dateModified") or "")[:10]
            last_reviewed = str(node.get("lastReviewed") or "")[:10]
            if content != modified:
                err(rel, f"header shows content update {content} but "
                         f"dateModified is {modified!r}")
                bad += 1
            # The English page is a translation nobody medical has reviewed: its
            # JSON-LD carries no review date (D-35), so only the ledger applies.
            if lang == "en" and last_reviewed:
                err(rel, "English page claims a physician review in its JSON-LD")
                bad += 1
            elif lang == "zh" and reviewed != last_reviewed:
                err(rel, f"header shows physician review {reviewed} but "
                         f"lastReviewed is {last_reviewed!r}")
                bad += 1
            ledger_content = content_ledger.get(zh_fp.stem)
            if ledger_content is not None and content != ledger_content:
                err(rel, f"header content update {content} differs from "
                         f"{CONTENT_DATES_FILE.name} ({ledger_content})")
                bad += 1
            declared = REVIEW_DATES.get(zh_fp.stem)
            if reviewed != declared:
                err(rel, f"header physician review {reviewed} differs from "
                         f"{REVIEW_DATES_FILE.name} ({declared!r})")
                bad += 1
    if checked < MIN_ARTICLE_NODES * 2:
        err("article-dates", f"only {checked} header dates pill(s) verified "
                             f"(expected >= {MIN_ARTICLE_NODES * 2}: every article "
                             f"and its English mirror)")
    elif bad == 0:
        print(f"[OK] header dates match dateModified + lastReviewed on {checked} pages")


MIN_EXAM_PAGES = 200
EXAM_PAGE_MAX_BYTES = 300_000     # the 考點 pages were one 1.9 MB page until 2026-10-28


def check_exam_pages() -> None:
    """/exam/**: one freshness answer per URL, a card of its own, Chinese chapter names.

    The exam pages are generated (_gen_exam.py) and were outside every rule
    above: the sitemap reused each URL's first-seen date forever, the JSON-LD
    had no dates, every page shared one generic card and chapter titles were
    English only. Dates come from data/exam/page_dates.json; the sitemap, the
    JSON-LD and the visible 「最後更新」 line must all say the same thing.
    """
    import json

    ledger_path = ROOT / "data" / "exam" / "page_dates.json"
    zh_path = ROOT / "data" / "exam" / "chapter_zh.json"
    if not ledger_path.exists():
        err("exam", "data/exam/page_dates.json is missing")
        return
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    zh = {int(k): v[0] for k, v in json.loads(zh_path.read_text(encoding="utf-8")).items()} \
        if zh_path.exists() else {}
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8", errors="replace")
    lastmods = dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sitemap))
    pages = sorted((ROOT / "exam").glob("*.html"))
    bad = 0
    for fp in pages:
        rel = fp.relative_to(ROOT).as_posix()
        route = "/exam" if fp.name == "index.html" else f"/exam/{fp.stem}"
        src = fp.read_text(encoding="utf-8", errors="replace")
        problems = []
        node = None
        for m in re.finditer(r'<script type="application/ld\+json">([\s\S]*?)</script>', src):
            try:
                doc = json.loads(m.group(1))
            except ValueError:
                continue
            if doc.get("@type") in ("WebPage", "CollectionPage"):
                node = doc
        entry = ledger.get(route)
        if node is None:
            problems.append("no WebPage/CollectionPage JSON-LD")
        elif entry is None:
            problems.append("no entry in data/exam/page_dates.json")
        else:
            if (node.get("datePublished"), node.get("dateModified")) != (entry["published"], entry["modified"]):
                problems.append(f"JSON-LD dates {node.get('datePublished')}/{node.get('dateModified')} differ "
                                f"from page_dates.json {entry['published']}/{entry['modified']}")
            if lastmods.get(DOMAIN + route) != entry["modified"]:
                problems.append(f"sitemap lastmod {lastmods.get(DOMAIN + route)} != dateModified {entry['modified']}")
            shown = re.findall(r'<span class="ex-updated">最後更新：<time datetime="([^"]+)">([^<]+)</time>', src)
            if shown != [(entry["modified"], entry["modified"])]:
                problems.append(f"visible 最後更新 {shown} != dateModified {entry['modified']}")
        og = re.findall(r'<meta\s+property="og:image"\s+content="([^"]+)"', src)
        image = node.get("image", {}) if node else {}
        image = image.get("url") if isinstance(image, dict) else image
        if len(og) != 1 or not og[0].startswith(f"{DOMAIN}/assets/og/exam/"):
            problems.append(f"og:image is not an exam card: {og}")
        elif image != og[0]:
            problems.append(f"JSON-LD image {image} != og:image {og[0]}")
        m = re.fullmatch(r"fitz-(\d+)", fp.stem)
        if m:
            n = int(m.group(1))
            if og and og[0] != f"{DOMAIN}/assets/og/exam/fitz-{n}.png":
                problems.append(f"chapter page does not use its own card: {og[0]}")
            name = zh.get(n)
            title = re.search(r"<title>([^<]*)</title>", src)
            h1 = re.search(r'<h1 class="ex-h1">([\s\S]*?)</h1>', src)
            if name and not (title and name in title.group(1) and h1 and name in h1.group(1)):
                problems.append(f"Chinese chapter name {name} missing from <title> or <h1>")
        if fp.stem.startswith("concepts") and fp.stat().st_size > EXAM_PAGE_MAX_BYTES:
            problems.append(f"{fp.stat().st_size} bytes; 考點 pages stay under {EXAM_PAGE_MAX_BYTES}")
        for problem in problems:
            err(rel, problem)
            bad += 1
    if len(pages) < MIN_EXAM_PAGES:
        err("exam", f"only {len(pages)} exam pages inspected (expected >= {MIN_EXAM_PAGES})")
    elif bad == 0:
        print(f"[OK] exam pages: dates agree across JSON-LD, sitemap and page ({len(pages)} pages), "
              f"each uses an exam share card, chapter titles carry the Chinese name")


def main() -> int:
    print("=== SEO signals audit ===")
    check_robots_serp_directives()
    check_jsonld_enrichment()
    check_og_article_props()
    check_twitter_cards()
    check_homepage_brand_schema()
    check_sitemap_image_encoding()
    check_canonical_coverage()
    check_no_duplicate_medical_webpage()
    check_speakable_selectors_resolve()
    check_llms_full_clean()
    check_hreflang_clusters()
    check_no_mojibake_in_data_attrs()
    check_drug_schema_present()
    check_citations_block_present()
    check_glossary_termset_populated()
    check_tools_schema_present()
    check_article_metadata_fields()
    check_no_ad_placeholder_text()
    check_share_images()
    check_article_jsonld_image()
    check_lastmod_matches_datemodified()
    check_article_fields_current()
    check_visible_article_dates()
    check_exam_pages()

    if warnings:
        print(f"\n[!] Warnings ({len(warnings)}):")
        for w in warnings[:15]:
            print(w)

    if errors:
        print(f"\n[X] Errors ({len(errors)}):")
        for e in errors[:25]:
            print(e)
        if len(errors) > 25:
            print(f"  ... and {len(errors) - 25} more")
        print(f"\n=> SEO signals audit FAILED with {len(errors)} error(s).")
        return 1
    print(f"\n[OK] All SEO signals in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
