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

    def test_validation_flags_markup_added_to_plain_text(self):
        zh = {"t": "真皮乳頭水腫"}
        en = {"_src": _exam_en.src_hash(zh), "t": "<b>Papillary dermal edema</b>"}
        self.assertTrue(any("markup differs" in p for p in _exam_en.entry_problems("k", zh, en)))

    def test_merge_refuses_text_changed_since_extraction(self):
        recs = {"101-01": self.RECORD}
        old = _exam_en.leaves(self.RECORD)
        translated = {"_src": _exam_en.src_hash(old), "stem": "Which is correct?", "options.A": "Psoriasis"}
        edited = json.loads(json.dumps(self.RECORD, ensure_ascii=False))
        edited["stem"] = "下列何者錯誤？"
        ov = {}
        n, bad = _exam_en.merge_into({"101-01": edited}, ov, {"101-01": translated})
        self.assertEqual((n, ov), (0, {}))
        self.assertTrue(any("changed since extraction" in b for b in bad), bad)
        n, bad = _exam_en.merge_into(recs, ov, {"101-01": {k: v for k, v in translated.items() if k != "_src"}})
        self.assertEqual((n, ov), (0, {}))
        self.assertTrue(any("no _src" in b for b in bad), bad)
        n, bad = _exam_en.merge_into(recs, ov, {"101-01": translated})
        self.assertEqual((n, bad), (1, []))
        self.assertEqual(_exam_en.apply(self.RECORD, ov["101-01"])[1], "en")

    def test_committed_overlays_are_valid(self):
        self.assertEqual(_exam_en.problems(), [])


def assert_zh_marked(test, html):
    """Only spans carry lang="zh-Hant", each holds Chinese, and no Chinese text is left outside one."""
    test.assertEqual(set(re.findall(r'<(\w+)[^>]*lang="zh-Hant"', html)), {"span"})
    for run in re.findall(r'<span lang="zh-Hant">([^<]*)</span>', html):
        test.assertTrue(CJK.search(run), run)
    rest = re.sub(r'<span lang="zh-Hant">[^<]*</span>', "", html)
    test.assertFalse(re.search(r">[^<]*[㐀-鿿][^<]*<", rest), rest[:300])


class PendingRenderTest(unittest.TestCase):
    """A record without a current translation renders in Chinese with the pending note."""

    def setUp(self):
        import _gen_exam
        self.g = _gen_exam
        self.lang = list(_gen_exam.LANG)
        _gen_exam.LANG[0] = "en"
        _gen_exam.EN_PENDING.clear()
        self.cards = _exam_en.units()["slide_cards"]

    def tearDown(self):
        self.g.LANG[:] = self.lang
        self.g.EN_PENDING.clear()

    def test_slide_card_quiz_and_pattern_tables(self):
        g = self.g
        # A card with MCQ topics, which are Chinese too.
        name = next(n for n in sorted(self.cards) if self.cards[n].get("mcq"))
        self.assertNotIn("ex-en-pending", g.slide_card_html(self.cards[name]))
        g.EN_PENDING["slide_cards"].add(name)
        html = g.slide_card_html(self.cards[name])
        self.assertIn("ex-en-pending", html)
        assert_zh_marked(self, html)
        topic = self.cards[name]["mcq"][0]["topic"]
        if CJK.search(topic):
            self.assertRegex(html, rf'<span lang="zh-Hant">\s*{re.escape(g.esc(topic))}')
        quiz = {e["name"]: e for e in g.slide_quiz(self.cards, {n: ("g", 0) for n in self.cards})}
        self.assertTrue(quiz[name].get("pending"))
        self.assertFalse(any(e.get("pending") for n, e in quiz.items() if n != name))
        pats = g.load_slide_patterns(self.cards)
        pid, tid = pats["patterns"][0]["id"], pats["tables"][0]["id"]
        g.EN_PENDING["slide_patterns"].update({"pattern:" + pid, "table:" + tid})
        for html, anchor in ((g.slide_patterns_section(pats["patterns"], self.cards), f'id="pat-{pid}"'),
                             (g.slide_compare_section(pats["tables"]), f'id="cmp-{tid}"')):
            block = html.split(anchor, 1)[1].split('class="sl-pat-h3"', 1)[0]
            self.assertIn("ex-en-pending", block)
            self.assertEqual(html.count("ex-en-pending"), 1)
            assert_zh_marked(self, block)

    def test_zh_spans_leaves_english_text_alone(self):
        html = ('<li><span class="ex-stmt-id">A</span>purpura and nail change</li>'
                '<li><span class="ex-stmt-id">B</span>尿崩症（<i>diabetes insipidus</i>）</li>'
                '<td><span class="sl-none">Not mentioned in the textbook</span></td>')
        # Punctuation alone is not a Chinese run.
        self.assertEqual(self.g.zh_spans(html), html.replace("尿崩症（", '<span lang="zh-Hant">尿崩症（</span>'))

    def test_time_machine_entry(self):
        g = self.g
        units = _exam_en.units()
        qid = sorted(units["timemachine"])[0]
        q = next(r for r in units["questions"].values() if r["id"] == qid)
        data = {"questions": [q], "tags": {qid: {"fitz": []}}, "explanations": {},
                "timemachine": {qid: units["timemachine"][qid]}}
        row = g.client_data(data)["questions"][0]
        self.assertFalse({"pending", "expl_pending", "tm_pending"} & set(row))
        g.EN_PENDING["timemachine"].add(qid)
        row = g.client_data(data)["questions"][0]
        # Only the time-machine block is Chinese: the question itself is not marked.
        self.assertEqual({"pending", "expl_pending", "tm_pending"} & set(row), {"tm_pending"})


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
