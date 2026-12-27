#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""DECISIONS D-26: _check_seo_signals.check_hreflang_clusters on small fixture sites."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _check_seo_signals as seo  # noqa: E402

D = "https://chendermatologist.com"


def page(canonical: str, cluster: dict[str, str], noindex: bool = False) -> str:
    links = "".join(f'<link rel="alternate" hreflang="{k}" href="{D}{v}" />' for k, v in cluster.items())
    robots = '<meta name="robots" content="noindex" />' if noindex else ""
    return f'<html><head>{robots}<link rel="canonical" href="{D}{canonical}" />{links}</head><body></body></html>'


FULL = {"x-default": "/blog/a", "zh-Hant": "/blog/a", "zh-Hant-TW": "/blog/a", "en": "/en/blog/a"}


class ClusterTests(unittest.TestCase):
    def run_check(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            with patch.object(seo, "ROOT", root), patch.object(seo, "errors", []) as errs, redirect_stdout(io.StringIO()):
                seo.check_hreflang_clusters()
                return list(errs)

    def test_reciprocal_cluster_passes(self):
        self.assertEqual(self.run_check({"blog/a.html": page("/blog/a", FULL),
                                         "en/blog/a.html": page("/en/blog/a", FULL)}), [])

    def test_isolated_english_page_with_only_a_self_reference_fails(self):
        errs = self.run_check({"blog/a.html": page("/blog/a", {k: v for k, v in FULL.items() if k != "en"}),
                               "en/blog/a.html": page("/en/blog/a", {"en": "/en/blog/a"})})
        self.assertTrue(any("must name the zh-Hant page" in e for e in errs), errs)
        self.assertTrue(any("not in its original's hreflang cluster" in e for e in errs), errs)

    def test_english_page_sharing_the_zh_canonical_fails(self):
        errs = self.run_check({"blog/a.html": page("/blog/a", FULL), "en/blog/a.html": page("/blog/a", FULL)})
        self.assertTrue(any("must canonical to itself" in e for e in errs), errs)

    def test_search_lists_the_zh_exam_pages_and_no_translation_of_them(self):
        # D-44
        zh = {k: v for k, v in FULL.items() if k != "en"}
        zh = {k: "/exam/fitz-1" for k in zh}
        good = {"exam/fitz-1.html": page("/exam/fitz-1", zh), "ko/exam/fitz-1.html": page("/ko/exam/fitz-1", {}, noindex=True)}
        self.assertEqual(self.run_check(good), [])
        for name, text in (("exam/fitz-1.html", page("/exam/fitz-1", {}, noindex=True)),
                           ("ko/exam/fitz-1.html", page("/ko/exam/fitz-1", {}))):
            errs = self.run_check({**good, name: text})
            self.assertTrue(any("D-44" in e for e in errs), errs)

    def test_one_way_cluster_fails(self):
        errs = self.run_check({"blog/a.html": page("/blog/a", FULL),
                               "en/blog/a.html": page("/en/blog/a", {k: v for k, v in FULL.items() if k != "zh-Hant"})})
        self.assertTrue(any("not reciprocal" in e for e in errs), errs)

    def test_noindex_alternate_fails(self):
        errs = self.run_check({"blog/a.html": page("/blog/a", FULL),
                               "en/blog/a.html": page("/en/blog/a", FULL, noindex=True)})
        self.assertTrue(any("advertises noindex page" in e for e in errs), errs)

    def test_x_default_must_be_the_zh_page_itself(self):
        wrong = dict(FULL, **{"x-default": "/en/blog/a"})
        errs = self.run_check({"blog/a.html": page("/blog/a", wrong), "en/blog/a.html": page("/en/blog/a", wrong)})
        self.assertTrue(any("must name the zh-Hant page" in e for e in errs), errs)



class EnglishShareMetadataTests(unittest.TestCase):
    """English mirrors are indexed on their own (D-26): their share metadata is English."""

    def test_english_title_with_escaped_apostrophe(self):
        import _normalize_og_article_meta as og

        catalog = og.parse_articles()
        self.assertEqual(catalog["tinea-myths"]["title_en"], "7 Athlete's Foot / Nail Fungus Myths")
        src = '<meta property="og:image" content="https://chendermatologist.com/x.png" />'
        block = og.build_meta_block("tinea-myths", catalog["tinea-myths"], src, en=True)
        self.assertIn('og:image:alt" content="7 Athlete\'s Foot / Nail Fungus Myths"', block)
        self.assertIn('twitter:data2" content="Dr. Yi-Jia Chen"', block)
        self.assertNotIn('article:tag" content="足癬"', block)
        zh = og.build_meta_block("tinea-myths", catalog["tinea-myths"], src)
        self.assertIn('article:tag" content="足癬"', zh)

if __name__ == "__main__":
    unittest.main()
