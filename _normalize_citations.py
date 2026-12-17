#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Parse visible Vancouver references into a citation JSON-LD graph.

Extract PMID, DOI, journal, publication year, and a heuristic title from each
reference. The graph makes the existing bibliography machine-readable; it does
not verify a study, prove that it supports a clinical claim, assign E-E-A-T,
or guarantee a Google "Sources: N publications" search feature.
See https://developers.google.com/search/docs/appearance/structured-data/search-gallery

Replace dn-citations before the closing head tag. Visible references and their
medical relevance still need editorial checking.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from _json_html import script_json

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent


# --- Parsing helpers --------------------------------------------------------

OL_RE = re.compile(
    r'<ol class="references">(.*?)</ol>', re.DOTALL | re.IGNORECASE,
)
# An <li> that DOES have the category-header marker (list-style:none) is a
# heading like "**Diagnosis and classification**" — skip it.
#
# NOTE: data-zh / data-en attributes can contain UNESCAPED <strong>...</strong>
# (e.g. `data-zh="<strong>診斷</strong>"`). Naïve `<li[^>]*>` matches up to
# the first `>` even inside quoted attrs, breaking attribute parsing. The
# quote-aware alternation `[^>"]|"[^"]*"` skips over `>` characters that
# appear inside quoted attribute values.
LI_RE = re.compile(
    r'<li(?P<attrs>(?:[^>"]|"[^"]*")*)>(?P<body>.*?)</li>',
    re.DOTALL | re.IGNORECASE,
)
PMID_RE = re.compile(r'PMID:?\s*(\d{4,9})', re.IGNORECASE)
DOI_HREF_RE = re.compile(
    r'href="https?://(?:dx\.)?doi\.org/([^"#?\s]+)"', re.IGNORECASE,
)
DOI_TEXT_RE = re.compile(
    r'\b(10\.\d{4,9}/[-._;()/:A-Z0-9]+)\b', re.IGNORECASE,
)
EM_RE = re.compile(r'<em>(.*?)</em>', re.DOTALL | re.IGNORECASE)
TAG_RE = re.compile(r'<[^>]+>')
YEAR_RE = re.compile(r'\b(19[5-9]\d|20\d{2})\b')
# Vancouver journal segment `2016;84:340-345` / `2022;158(2):167-175` gives the
# publication year; prefer it over earlier years in a title ("from 2003 to 2013").
JOURNAL_YEAR_RE = re.compile(r'\b(19[5-9]\d|20\d{2})\s*;\s*\d')


def strip_tags(s: str) -> str:
    """Remove HTML tags and collapse whitespace; decode common entities."""
    s = TAG_RE.sub('', s)
    s = (s.replace('&amp;', '&')
          .replace('&lt;', '<')
          .replace('&gt;', '>')
          .replace('&quot;', '"')
          .replace('&#39;', "'")
          .replace('&nbsp;', ' '))
    return re.sub(r'\s+', ' ', s).strip()


def citation_name(text: str, limit: int = 500) -> str:
    """The citation text; a longer one ends after a complete list item, never inside a word."""
    if len(text) <= limit:
        return text
    depth = 0
    end = 0
    for at, char in enumerate(text[:limit]):
        if char in '（(':
            depth += 1
        elif char in '）)':
            depth = max(0, depth - 1)
        elif not depth and (char in '、；;。' or (char in ',.' and text[at + 1] == ' ')):
            end = at
    return text[:end].rstrip() if end else text[:limit]


def parse_citation(li_html: str) -> dict | None:
    """Parse a single <li>...</li> body into a ScholarlyArticle dict.

    Returns None for category headers (list-style:none rows)."""
    text = strip_tags(li_html)
    if not text or len(text) < 10:
        return None
    # Category header rows are recognised structurally (list-style:none in
    # extract_citations) or by a trailing colon. Not by length: a restored
    # Chinese reference such as 「臺灣皮膚科醫學會。白斑臨床治療共識. 2024.」
    # is a complete citation in about 20 characters.
    if text.endswith((':', '：')):
        return None

    citation: dict = {
        "@type": "ScholarlyArticle",
        "name": citation_name(text),
    }

    em = EM_RE.search(li_html)
    if em:
        journal = strip_tags(em.group(1))
        if journal:
            citation["isPartOf"] = {
                "@type": "Periodical",
                "name": journal,
            }

    pmid = PMID_RE.search(text)
    doi_href = DOI_HREF_RE.search(li_html)
    doi_text = None if doi_href else DOI_TEXT_RE.search(text)

    identifiers: list[dict] = []
    same_as: list[str] = []
    if pmid:
        identifiers.append({
            "@type": "PropertyValue",
            "propertyID": "PMID",
            "value": pmid.group(1),
        })
        same_as.append(f"https://pubmed.ncbi.nlm.nih.gov/{pmid.group(1)}/")
    if doi_href:
        doi_value = doi_href.group(1).rstrip('/')
        identifiers.append({
            "@type": "PropertyValue",
            "propertyID": "DOI",
            "value": doi_value,
        })
        same_as.append(f"https://doi.org/{doi_value}")
    elif doi_text:
        doi_value = doi_text.group(1).rstrip('.').rstrip(',')
        identifiers.append({
            "@type": "PropertyValue",
            "propertyID": "DOI",
            "value": doi_value,
        })
        same_as.append(f"https://doi.org/{doi_value}")
    if identifiers:
        citation["identifier"] = identifiers if len(identifiers) > 1 else identifiers[0]
    if same_as:
        citation["sameAs"] = same_as

    year = JOURNAL_YEAR_RE.search(text) or YEAR_RE.search(text)
    if year:
        citation["datePublished"] = year.group(1)

    return citation


def extract_citations(html: str) -> list[dict]:
    """Find <ol class="references"> and parse each <li> into a citation."""
    out: list[dict] = []
    for ol in OL_RE.finditer(html):
        body = ol.group(1)
        for li in LI_RE.finditer(body):
            attrs = li.group('attrs') or ''
            # Skip category-header rows (have list-style:none in style)
            if 'list-style:none' in attrs:
                continue
            parsed = parse_citation(li.group('body'))
            if parsed:
                out.append(parsed)
    return out


# --- Injection --------------------------------------------------------------

EXISTING_RE = re.compile(
    r'<script type="application/ld\+json" id="dn-citations">.*?</script>\s*',
    re.DOTALL,
)


def serialize_citations(citations: list[dict]) -> str:
    graph = {
        "@context": "https://schema.org",
        "@graph": citations,
    }
    body = script_json(graph)
    return (
        '<script type="application/ld+json" id="dn-citations">'
        f'{body}'
        '</script>\n'
    )


def inject_citations(html: str, citations: list[dict]) -> tuple[str, bool]:
    if not citations:
        # Strip any stale block
        if EXISTING_RE.search(html):
            return EXISTING_RE.sub('', html), True
        return html, False
    new_block = serialize_citations(citations)
    if EXISTING_RE.search(html):
        # CODE_REVIEW Phase 8A — lambda replacement (not the raw string). `new_block`
        # is json.dumps output, so a backslash anywhere in a citation becomes `\\`;
        # as an re.sub REPLACEMENT that collapses to `\` and the emitted JSON-LD
        # stops parsing (crawlers silently lose the citation graph), while `\`+letter
        # raises re.error and kills the build. Same guard as TD-07 / TD-27.
        new_html = EXISTING_RE.sub(lambda _m: new_block, html, count=1)
        return new_html, new_html != html
    head_close = html.find("</head>")
    if head_close == -1:
        return html, False
    new_html = html[:head_close] + new_block + html[head_close:]
    return new_html, True


# --- Main -------------------------------------------------------------------

def process_file(fp: Path) -> tuple[bool, int]:
    src = fp.read_text(encoding="utf-8")
    citations = extract_citations(src)
    new_src, changed = inject_citations(src, citations)
    if changed:
        fp.write_text(new_src, encoding="utf-8")
    return changed, len(citations)


def main() -> int:
    blog = ROOT / "blog"
    en_blog = ROOT / "en" / "blog"
    total_changed = 0
    total_citations = 0
    files_with_citations = 0
    for base in (blog, en_blog):
        if not base.exists():
            continue
        for fp in sorted(base.glob("*.html")):
            changed, n = process_file(fp)
            if changed:
                total_changed += 1
            if n:
                total_citations += n
                files_with_citations += 1
    print(f"[citations] parsed {total_citations} Vancouver refs from "
          f"{files_with_citations} articles; modified {total_changed} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
