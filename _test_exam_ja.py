#!/usr/bin/env python
"""Japanese exam section (D-30): every generator string has Japanese, and the rules that
differ from the Korean build because Japanese is written with Han characters itself."""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path
from unittest import mock

import _gen_exam as g
import _ja_ui
import _ko_ui
from _gen_en_pages import hreflang_cluster

ROOT = Path(__file__).resolve().parent
DOMAIN = "https://chendermatologist.com"
HANGUL = re.compile(r"[가-힯]")
KANA = re.compile(r"[ぁ-ゖァ-ヺ]")
# Traditional forms that never appear in Japanese, seen in the zh UI strings.
CHINESE = re.compile(r"[學醫藥體癢皰黃臉發關經實變應處當區濕腦齒顏讀寫總數單點顯擇錯對讓這們嗎還與為從請說譯錄歷屆擊麼]")


class JaLang:
    """Run a block with the generator in its Japanese build."""

    def __enter__(self):
        g.LANG[0] = "ja"
        g.TR_MISSING.clear()
        return self

    def __exit__(self, *exc):
        g.LANG[0] = "zh"


class StringsTest(unittest.TestCase):
    def test_every_T_and_TR_call_has_japanese(self):
        source = (ROOT / "_gen_exam.py").read_text(encoding="utf-8")
        missing, wrong = [], []
        for node in ast.walk(ast.parse(source)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            need = {"T": 4, "TR": 3}.get(node.func.id)
            if not need or any(isinstance(a, ast.Starred) for a in node.args):
                continue
            if len(node.args) != need:
                missing.append(f"line {node.lineno}: {node.func.id}(...)")
                continue
            text = "".join(n.value for n in ast.walk(node.args[-1])
                           if isinstance(n, ast.Constant) and isinstance(n.value, str))
            if HANGUL.search(text) or re.search("[，；]", text):
                wrong.append(f"line {node.lineno}: {text[:40]}")
        self.assertEqual(missing, [])
        self.assertEqual(wrong, [])

    def test_label_tables_have_japanese(self):
        self.assertTrue(all(len(v) == 4 and KANA.search(v[3]) for v in g.FLAG_LABELS.values()))
        for en, ja in ((g.OTHER_BOOKS_EN, g.OTHER_BOOKS_JA), (g.EN_FREE_NOTE, g.JA_FREE_NOTE),
                       (g.DISPUTE_KINDS_EN, g.DISPUTE_KINDS_JA), (g.CARD_FIELDS_EN, g.CARD_FIELDS_JA),
                       (g.SLIDE_NOTE_EN, g.SLIDE_NOTE_JA), (g.CMP_ROWS_EN, g.CMP_ROWS_JA)):
            self.assertEqual(set(en), set(ja))
            self.assertFalse([v for v in ja.values() if HANGUL.search(v) or re.search("[，；]", v)])
        self.assertEqual(g.NOTES_TOOLS_JA.count("<"), g.NOTES_TOOLS_EN.count("<"))
        self.assertEqual([zh for zh, _ in g.JA_STYLE_TEXT], [zh for zh, _ in g.EN_STYLE_TEXT])

    def test_missing_japanese_is_recorded(self):
        with JaLang():
            self.assertEqual(g.T("考題", "Questions", "기출문제", "過去問"), "過去問")
            self.assertEqual(g.T("考題", "Questions", "기출문제"), "Questions")
            self.assertEqual(g.TR("Questions", "기출문제"), "Questions")
            self.assertEqual(g.TR_MISSING, {"考題", "Questions"})
        self.assertEqual(g.T("考題", "Questions", "기출문제", "過去問"), "考題")

    def test_paths_and_pending_note(self):
        with JaLang():
            self.assertEqual(g.ep("/exam/fitz-1"), "/ja/exam/fitz-1")
            self.assertEqual(g.ep("/blog"), "/blog")
            self.assertEqual(g.site_link("/"), "/")  # no Japanese site pages yet
            self.assertEqual(g.pending_note(), g.JA_PENDING_NOTE)
        self.assertTrue(g.JA_PENDING_NOTE.startswith(g.PENDING_MARK))


class HanTest(unittest.TestCase):
    """Japanese text holds Han, so "has Han" never means "still Chinese" here."""

    TM = {"then": "当時の考え方", "now": "現行の考え方", "changed": "2020年",
          "answer_impact": {"level": g.TM_LEVELS[0], "note": "変わらない"}, "sources": []}

    def test_time_machine_labels_follow_the_pending_flag(self):
        with JaLang():
            self.assertIn("出題当時 vs 現行の考え方", g.timemachine_html(self.TM))
            self.assertIn("考試當年 vs 現行觀念", g.timemachine_html(self.TM, pending=True))

    def test_dispute_label_before_a_full_width_colon_is_bold(self):
        with JaLang():
            self.assertEqual(g.labelled("試験の正答：A"), "<strong>試験の正答</strong>：A")
            self.assertEqual(g.labelled("この文は長い説明の途中にある：A"), "この文は長い説明の途中にある：A")

    def test_outline_drops_the_japanese_gloss(self):
        with JaLang():
            self.assertEqual(g.toc_label("2. Lichen Planus（扁平苔癬）")[0], "2. Lichen Planus")
            self.assertEqual(g.toc_label("3. Scabies（かいせん）")[0], "3. Scabies")
            self.assertIn('aria-label="2. Lichen Planus（扁平苔癬）"', g.toc_item("lp", "2. Lichen Planus（扁平苔癬）"))
            self.assertNotIn("aria-label", g.toc_item("lp", "2. Lichen Planus（扁平苔癬）", pending=True))

    def test_rendered_outline_marks_only_pending_headings_as_chinese(self):
        """Japanese labels hold Han too: only a section that is still Chinese gets lang="zh-Hant"."""
        note = ('<section class="ex-note" id="a"><h2>1. 定義</h2></section>'
                '<section class="ex-note" id="b"><h2>2. 中文標題</h2></section>')
        self.assertEqual(len(g.SECTION.findall(note)), 2)
        with JaLang():
            done = g.toc_html(note, 10, concepts=3)
            part = g.toc_html(note, 10, concepts=3, pending={"b"})
        self.assertNotIn("zh-Hant", done)
        self.assertIn("この章の目次", done)
        self.assertIn("過去問（10問）", done)
        self.assertEqual(part.count('lang="zh-Hant"'), 1)
        self.assertIn('<span lang="zh-Hant">2. 中文標題</span>', part)

    def test_a_pending_record_keeps_japanese_labels_japanese(self):
        with JaLang():
            self.assertEqual(g.zh_spans("<b>ひっかけ2回</b><span>中文原文</span>"),
                             '<b>ひっかけ2回</b><span><span lang="zh-Hant">中文原文</span></span>')

    def test_exam_years_carry_the_western_year(self):
        """D-30: 民国115年（2026年）. The practice form's check boxes, their names and the year links."""
        self.assertEqual(g.ja_year(115), "民国115年（2026年）")
        with JaLang(), mock.patch.object(g, "page", lambda shell, **kw: kw["body"]):
            body = g.practice_page(None, {"mock": [], "chapters": {}}, {114: [], 115: []}, {}, 0, None)
        self.assertIn('value="115" checked aria-label="民国115年（2026年）"> 民国115年（2026年）</label>', body)
        self.assertIn('/ja/exam/year-114">民国114年（2025年）</a>', body)
        self.assertEqual(re.findall(r"民国11\d年(?!（20\d\d年）)", body), [])

    def test_untranslated_runs_get_japanese_punctuation(self):
        self.assertEqual(g.ja_punct({"a": ["Garlic，NSAIDs", "AD；AR"], "n": 3}), {"a": ["Garlic、NSAIDs", "AD、AR"], "n": 3})


class ChromeTest(unittest.TestCase):
    def test_same_strings_as_korean(self):
        self.assertEqual(set(_ja_ui.UI), set(_ko_ui.UI))
        for zh, ja in _ja_ui.UI.items():
            self.assertFalse(HANGUL.search(ja) or CHINESE.search(ja), ja)

    def test_known_chrome_is_translated_and_the_result_may_hold_han(self):
        part = ('<a href="/exam" data-zh="皮膚科專科考試" data-en="Board Exam">皮膚科專科考試</a>'
                '<a href="/blog" aria-label="衛教文章">x</a><option value="zh">中文</option>'
                "<style>.x::after{content:'搜尋'}</style><!-- 註解 -->")
        with JaLang():
            out = g.site_chrome(part)
        self.assertIn('href="/ja/exam"', out)
        self.assertIn(">皮膚科専門医試験</a>", out)
        self.assertIn('aria-label="健康情報の記事"', out)
        self.assertIn("content:'検索'", out)

    def test_untranslated_chrome_fails_the_build(self):
        for part in ('<span title="沒有翻譯的字串">x</span>', "<p>沒有標記的中文</p>",
                     "<p>検索 沒有標記的中文</p>", '<p data-x="沒有翻譯">検索</p>'):
            with self.subTest(part), JaLang(), self.assertRaises(SystemExit):
                g.site_chrome(part)

    def test_the_site_shell_has_japanese(self):
        head, mid, tail = g.split_template()
        with JaLang():
            head, mid, tail = g.tr_shell(g.EXAM_STYLE + head, mid, tail, noindex=False)
        self.assertIn('<html lang="ja"', head)
        self.assertIn("皮膚科専門医試験", mid + tail)


class HreflangTest(unittest.TestCase):
    def test_japanese_link_follows_the_korean_one(self):
        page = '<head><meta name="robots" content="index" /><link rel="canonical" href="x" /></head>'
        files = {"a.html": page}
        tr = {lang: {"a.html": page} for lang in ("en", "ko", "ja")}
        g.add_hreflang(files, tr)
        for html in (files["a.html"], *(tr[lang]["a.html"] for lang in tr)):
            self.assertEqual([lang for lang in re.findall(r'hreflang="([^"]+)" href', html)],
                             ["x-default", "zh-Hant", "zh-Hant-TW", "en", "ko", "ja"])
        self.assertIn(f'hreflang="ja" href="{DOMAIN}/ja/exam/a"', files["a.html"])

    def test_a_noindex_japanese_page_is_left_out(self):
        page = '<head><meta name="robots" content="{}" /><link rel="canonical" href="x" /></head>'
        files = {"a.html": page.format("index")}
        tr = {"en": {"a.html": page.format("index")}, "ja": {"a.html": page.format("noindex")}}
        g.add_hreflang(files, tr)
        self.assertNotIn('hreflang="ja"', files["a.html"])
        self.assertNotIn("hreflang", tr["ja"]["a.html"])

    def test_cluster_without_japanese_is_unchanged(self):
        self.assertEqual(hreflang_cluster("/exam/year-101", "/en/exam/year-101"),
                         hreflang_cluster("/exam/year-101", "/en/exam/year-101", ja_canonical_path=None))


if __name__ == "__main__":
    unittest.main()
