#!/usr/bin/env python
"""English exam section (D-25): overlay staleness rules and the committed en/exam pages."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import _exam_en

ROOT = Path(__file__).resolve().parent
EN = ROOT / "en" / "exam"
DOMAIN = "https://chendermatologist.com"
CJK = re.compile(r"[㐀-鿿]")


class OverlayTest(unittest.TestCase):
    RECORD = {"id": "101-01", "stem": "下列何者正確？", "options": {"A": "乾癬", "B": "PASI 12"}, "answer": ["A"]}

    def entry(self, record):
        zh = _exam_en.leaves(record)
        return {"_src": _exam_en.src_hash(zh), "stem": "Which is correct?", "options.A": "Psoriasis"}

    def test_current_entry_applies_without_touching_the_input(self):
        rec, status = _exam_en.apply(self.RECORD, self.entry(self.RECORD))
        self.assertEqual(status, "en")
        self.assertEqual(rec["stem"], "Which is correct?")
        self.assertEqual(rec["options"], {"A": "Psoriasis", "B": "PASI 12"})
        self.assertEqual(rec["answer"], ["A"])
        self.assertEqual(self.RECORD["stem"], "下列何者正確？")

    def test_changed_chinese_makes_the_entry_stale(self):
        entry = self.entry(self.RECORD)
        edited = json.loads(json.dumps(self.RECORD, ensure_ascii=False))
        edited["options"]["A"] = "異位性皮膚炎"
        rec, status = _exam_en.apply(edited, entry)
        self.assertEqual(status, "stale")
        self.assertEqual(rec["options"]["A"], "異位性皮膚炎")

    def test_missing_and_untranslatable(self):
        self.assertEqual(_exam_en.apply(self.RECORD, None)[1], "missing")
        self.assertEqual(_exam_en.apply({"id": "x", "stem": "PASI"}, None)[1], "none")

    def test_validation_catches_lost_numbers_and_chinese(self):
        zh = {"stem": "PASI 大於 10 者"}
        bad = {"_src": _exam_en.src_hash(zh), "stem": "PASI above 揭"}
        problems = _exam_en.entry_problems("k", zh, bad)
        self.assertTrue(any("numbers lost" in p for p in problems))
        self.assertTrue(any("CJK" in p for p in problems))
        dated = {"stem": "2001 年 4 月起"}
        ok = {"_src": _exam_en.src_hash(dated), "stem": "From April 2001"}
        self.assertEqual(_exam_en.entry_problems("k", dated, ok), [])

    def test_committed_overlays_are_valid(self):
        self.assertEqual(_exam_en.problems(), [])


class PagesTest(unittest.TestCase):
    def test_every_zh_page_except_concepts_has_an_english_page(self):
        zh = {p.name for p in (ROOT / "exam").glob("*.html") if not p.name.startswith("concepts")}
        self.assertEqual(zh, {p.name for p in EN.glob("*.html")})

    def test_english_pages_point_at_the_zh_page(self):
        notes = {int(p.stem.split("-")[1]) for p in (ROOT / "data" / "exam" / "notes").glob("fitz-*.frag")}
        for page in sorted(EN.glob("*.html")):
            html = page.read_text(encoding="utf-8")
            zh_path = "/exam" if page.stem == "index" else f"/exam/{page.stem}"
            with self.subTest(page=page.name):
                self.assertIn('<html lang="en"', html)
                self.assertIn(f'<link rel="canonical" href="{DOMAIN}{zh_path}" />', html)
                self.assertNotIn('hreflang="en"', html)
                self.assertIn(f'id="dn-en-banner-zh" lang="zh-Hant"', html)
                title = re.search(r"<title>(.*?)</title>", html).group(1)
                self.assertFalse(CJK.search(title), title)
                robots = re.search(r'<meta name="robots" content="([^"]*)"', html).group(1)
                m = re.fullmatch(r"fitz-(\d+)", page.stem)
                self.assertEqual("noindex" in robots, bool(m and int(m.group(1)) in notes))
                # Exam links stay inside the English section, except the Chinese-only concepts.
                for href in re.findall(r'href="(/exam[^"#?]*)', html):
                    self.assertTrue(href.startswith("/exam/concepts") or href == zh_path, href)


if __name__ == "__main__":
    unittest.main()
