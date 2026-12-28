#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Verify every blog article loads the blog-shared runtime script.

Without `<script src="/blog/blog-shared.js" defer>` (or the `.min.js`
variant), the article loses everything that hydrates from DN:

- dn-nav-link / 漢堡選單 / 語言切換 / 主題 toggle
- DN.applyTextOnly() — EN visitors stuck on ZH
- DN.bindArticleHub() — relateds don't render
- Site search (Ctrl+K)

This bug bit twice in May 2026 (semaglutide-hair-loss + photodynamic-
therapy-overview). Both manifested as a broken header + frozen language
toggle. This check catches the regression at build time, not after a
user opens the article and sees the broken layout.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from _normalize_css_links import ASSET_VERSION

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
BLOG = ROOT / "blog"
EN_BLOG = ROOT / "en" / "blog"

# Match `<script ... src="/blog/blog-shared.js..." ...>` or `.min.js`
RUNTIME_RE = re.compile(
    r'<script\b[^>]*\bsrc="[^"]*?/blog/blog-shared(?:\.min)?\.js[^"]*"[^>]*>',
    re.IGNORECASE,
)

# Articles that don't need the runtime (e.g., index pages)
# blog/index.html loads it itself elsewhere.
# 2026-05-24 — also skip the /en/ mirror equivalents; they're hub pages
# without proseZh wrapper, not articles.
SKIP_FILES = {
    "blog/index.html",
    "en/blog/index.html",
}

# Legacy articles whose structure pre-dates the proseZh / prose-zh wrapper
# requirement (they have their own bespoke CSS). Skip the prose-wrapper
# check for these. The blog-shared.min.js check still applies.
# Skip both ZH master AND its EN mirror (the mirror inherits structure).
PROSE_WRAPPER_LEGACY_SKIP = {
    "blog/atopic-dermatitis-overview.html",
    "en/blog/atopic-dermatitis-overview.html",
}


ARTICLE_WRAPPER_RE = re.compile(
    r'<article\b[^>]*class="[^"]*\bmax-w-3xl\b[^"]*"', re.IGNORECASE
)
PROSE_WRAPPER_RE = re.compile(
    r'<div\b[^>]*\b(?:id="prose(?:Zh|En)"|class="[^"]*\bprose(?:-zh|-en|\b)[^"]*")',
    re.IGNORECASE,
)
# .prose-zh ul / .prose-en ul rule MUST set list-style (disc / decimal / etc).
# Without it, Tailwind Preflight in tw-mini.css resets ul to list-style:none —
# bullets vanish and lead-in lines like "病灶準備技巧:" / "Phase III RCT 結果:"
# flow visually into the items below as one undifferentiated block of text.
# (2026-05-24 — PDT, semaglutide-hair-loss, vitiligo-maintenance-clinical all
# shipped with this bug. User explicitly complained "段落分行符號都消失了".)
PROSE_UL_RE = re.compile(
    r'\.prose-zh\s+ul[^{]*\{[^}]*\}', re.IGNORECASE
)
PROSE_CLASS_RE = re.compile(r'<(?:div|article)\b[^>]*\bclass="(?:[^"]*\s)?prose(?:\s[^"]*)?"')
PROSE_UL_LIST_STYLE_RE = re.compile(
    r'\.prose-zh\s+ul[^{]*\{[^}]*\blist-style\b', re.IGNORECASE
)


def check_article(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    if rel in SKIP_FILES:
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    errs = []
    header = re.search(r'<header\b[^>]*>(.*?)</header>', text, re.S | re.I)
    if not header or 'class="dn-nav"' not in header[1]:
        errs.append(f"{rel}: missing shared article navigation")
    elif not all(f'id="{control}"' in header[1] for control in
                 ['dn-nav-burger', 'dn-nav-search', 'dn-nav-theme', 'langToggle']):
        errs.append(f"{rel}: missing shared navigation controls")
    if f'/assets/inline/nav-burger.js?v={ASSET_VERSION}' not in text:
        errs.append(f"{rel}: missing versioned navigation controller")
    # Indexability does not exempt an article's visible navigation. Preserve
    # the older noindex exception only for the remaining runtime/prose checks.
    if re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', text, re.I):
        return errs
    if not RUNTIME_RE.search(text):
        errs.append(f"{rel}: missing <script src=\"/blog/blog-shared(.min).js\">")
    # The <article class="max-w-3xl"> is the hook for blog-article-footer.js
    # (7 inject functions all use document.querySelector('article.max-w-3xl')).
    # Without it the related-articles, share toolbar, author bio, etc. all
    # silently fail to render.
    if not ARTICLE_WRAPPER_RE.search(text):
        errs.append(f"{rel}: missing <article class=\"max-w-3xl ...\"> wrapper")
    # The <div id="proseZh" class="prose-zh"> (or proseEn / prose-en for EN
    # mirrors) is the hook for the inline CSS rules `.prose-zh h2 {
    # border-left: ... }` etc. Without it the H2/H3 lose their distinctive
    # styling and look like body text.
    if rel not in PROSE_WRAPPER_LEGACY_SKIP and not PROSE_WRAPPER_RE.search(text):
        errs.append(f"{rel}: missing <div id=\"proseZh\" class=\"prose-zh\"> (or proseEn/prose-en) wrapper")
    # blog-shared.js starts the reading features (phone drawings, text size,
    # outline) only for #proseZh or a "prose" block. 2026-12-28: two English
    # pages had neither, and their drawings stayed small on phones.
    if 'id="proseEn"' in text and 'id="proseZh"' not in text and not PROSE_CLASS_RE.search(text):
        errs.append(f"{rel}: #proseEn needs the class \"prose\", or the reading features never start")
    # If the article defines its own .prose-zh ul rule, it MUST also set
    # list-style (otherwise Tailwind preflight wins and bullets vanish).
    # Articles that don't define any .prose-zh ul rule fall through to the
    # global stylesheet, which IS allowed — only flag the half-defined case.
    # Guard against literal " inside any data-zh / data-en attribute value.
    # The bilingual translation pipeline (_fix_proseen_cjk.py, broad
    # string.replace) can leak EN translations containing `"X"` into a
    # data-zh value, which closes the attribute mid-way and breaks HTML5
    # parsing. Always use &quot; inside attribute values.
    # 2026-05-25 — recurred 3 times; lock it down via build-time check.
    for m in re.finditer(r'data-(zh|en)="([^"]*?)"([^>\s/])', text):
        # m.group(3) being a non-`>` / non-` ` / non-`/` char means the
        # parser-perceived attribute value was broken short. Flag.
        snippet = text[max(0, m.start()):m.end()][:120]
        errs.append(
            f"{rel}: literal `\"` inside data-{m.group(1)} attribute — "
            f"escape to &quot;. Context: ...{snippet}..."
        )
    if PROSE_UL_RE.search(text) and not PROSE_UL_LIST_STYLE_RE.search(text):
        errs.append(
            f"{rel}: .prose-zh ul rule is missing `list-style` — tw-mini.css "
            f"preflight will hide bullets. Add `list-style:disc outside;`."
        )
    # Order check: related-articles <nav> must come BEFORE <footer>, not
    # after. If after, the related-articles section appears at the very
    # bottom of the page (below the dark footer) which looks like a
    # broken layout. 2026-05-23 — PDT article shipped with footer before
    # related-nav until manually reordered.
    a = text.find('</article>')
    nav = text.find('<nav id="dn-related-static"')
    foot = text.find('<footer class="mag-footer"')
    if a > 0 and nav > 0 and foot > 0:
        if foot < nav:
            errs.append(
                f"{rel}: <footer class=\"mag-footer\"> appears BEFORE <nav id=\"dn-related-static\">. "
                f"Correct order is </article> → <nav related> → </main> → <footer>."
            )
    return errs


def main() -> int:
    errors: list[str] = []
    for folder in (BLOG, EN_BLOG):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.html")):
            errors.extend(check_article(path))
    if errors:
        for e in errors:
            print(f"  {e}")
        print(f"\n[FAIL] Article runtime audit: {len(errors)} issue(s) listed above.")
        print("Restore missing runtime/layout contracts; run _sync_article_navigation.py for shared nav controls.")
        return 1
    print("[OK] Article runtime audit passed (runtime, navigation and article structure)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
