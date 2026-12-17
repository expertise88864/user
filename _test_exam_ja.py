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
            self.assertEqual(g.site_link("/"), "/ja")
            self.assertEqual(g.site_link("/dashboard"), "/ja/dashboard")
            self.assertEqual(g.site_link("/notes"), "/notes")  # no Japanese page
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

    def assert_only_source_marked(self, html, labels, source):
        marked = re.findall(r'<span lang="zh-Hant">([^<]*)</span>', html)
        for text in source:
            self.assertTrue(any(text in run for run in marked), text)
        for label in labels:
            self.assertIn(label, html)
            self.assertFalse([run for run in marked if label in run], label)

    def test_a_pending_question_card_marks_its_fields_not_the_labels(self):
        """Labels written with kanji only (選択肢, 公式解答) look like Chinese to a regex."""
        q = {"id": "115-1", "year": 115, "number": 1, "stem": "下列何者正確", "answer": ["A"],
             "options": {"A": "甲選項", "B": "乙選項"}, "statements": [{"id": "①", "text": "敘述一"}]}
        expl = {"summary": "詳解重點", "flags": ["附帶說明"], "dispute": {"kind": "x", "exam": "考試答案：甲", "sources": []},
                "items": [{"ok": True, "key": "A", "label": "正確", "text": "理由說明", "refs": []}]}
        tm = {"then": "當年觀念", "now": "目前觀念", "changed": "改變時間", "sources": [],
              "answer_impact": {"level": g.TM_LEVELS[0], "note": "影響說明"}}
        data = {"chapters": {}, "tags": {"115-1": {"fitz": []}}, "explanations": {"115-1": expl},
                "timemachine": {"115-1": tm}}
        labels = ["選択肢", "公式解答：", "民国115年 第1問", "注記"]
        stem, why, then = ["下列何者正確", "甲選項", "敘述一"], ["詳解重點", "附帶說明", "理由說明"], ["當年觀念", "考試當年"]
        for kind, source, other in (("questions", stem, why), ("explanations", why, stem), ("timemachine", then, stem + why)):
            with self.subTest(kind), JaLang(), mock.patch.dict(g.EN_PENDING, {kind: {"115-1"}}):
                html = g.question_html(q, data)
                self.assert_only_source_marked(html, labels, source)
                self.assertFalse([t for t in other if f'<span lang="zh-Hant">{t}' in html])
                self.assertEqual(html.count(g.pending_note()), 1)

    def test_a_pending_slide_card_and_pattern_mark_their_fields_not_the_labels(self):
        refs = [["M", "10"]]
        card = {"name": "Psoriasis", "zh": "乾癬", "links": [], "low": [{"t": "表皮增生", "refs": refs}],
                "mcq": [{"id": "115-1", "topic": "考題主題"}]}
        field, label = g.CARD_FIELDS[0]
        card[field] = [{"t": "表皮增生", "refs": refs}]
        with JaLang(), mock.patch.dict(g.EN_PENDING, {"slide_cards": {"Psoriasis"}, "slide_patterns": {"pattern:p1", "table:t1"}}):
            self.assert_only_source_marked(g.slide_card_html(card), [g.CARD_FIELDS_JA[field]], ["表皮增生", "考題主題"])
            patterns = [{"id": "p1", "name": "型態名稱", "def": {"t": "型態定義", "refs": refs},
                         "members": [{"name": "Psoriasis", "why": {"t": "符合理由", "refs": refs}, "tell": {"t": "區分方法", "refs": refs}}]}]
            self.assert_only_source_marked(g.slide_patterns_section(patterns, {"Psoriasis": card}), ["1件", "診断"],
                                           ["型態名稱", "型態定義", "符合理由", "區分方法"])
            row = next(iter(g.CMP_ROWS_JA))
            tables = [{"id": "t1", "title": "表格標題", "cols": ["Psoriasis"],
                       "rows": [{"label": row, "cells": [{"t": "格子內容", "refs": refs}]}]}]
            self.assert_only_source_marked(g.slide_compare_section(tables), [g.CMP_ROWS_JA[row], "比較項目"], ["表格標題", "格子內容"])

    def test_a_pending_note_section_marks_its_text_not_the_hit_label(self):
        """The label {{hit:…}} expands to is Japanese, also in the middle of a Chinese sentence."""
        note = ('<section class="ex-note" id="a"><h2>1. 中文標題</h2><p>前文{{hit:101-01, 102-02}}後文 <mark data-q="101-01">重點句</mark></p>'
                '<table><tr><td>表格內容</td></tr></table></section>'
                '<section class="ex-note" id="b"><h2>2. 概要</h2><p>翻訳済み{{hit:101-01}}</p></section>')
        with JaLang():
            marked = g.mark_pending_sections(note, {"a"})
            html = g.add_note_weights(g.wrap_tables(g.expand_marks(g.expand_hits(marked, 1, {"101-01"}), {"101-01"})), {"a": 1, "b": 1})
        self.assert_only_source_marked(html, ["2問に出題：", "1問に出題：", "2. 概要", "翻訳済み"],
                                       ["1. 中文標題", "前文", "後文", "重點句", "表格內容"])
        self.assertEqual(html.count(g.JA_PENDING_NOTE), 1)
        self.assertIn('data-w="1"', html)

    def test_a_pending_concept_marks_its_fields_not_the_labels(self):
        c = {"id": "x1", "zh": "考點名稱", "en": "", "ch": 1, "chs": [1], "years": [115],
             "how": [{"q": "115-1", "k": ["A"], "t": "考法說明", "trap": True}], "traps": [{"desc": "錯誤觀念", "n": 2, "nq": 1}]}
        data = {"qmap": {"115-1": {"year": 115, "number": 1}}, "chapters": {1: {"title": "Skin"}}}
        with JaLang(), mock.patch.object(g, "concept_pending", lambda c: True):
            html = g.concept_item(c, data, on_page=set(), current_chapter=1, overview=False)
        self.assert_only_source_marked(html, ["誤答肢", "民国115年 第1問", "2回（1問）"], ["考點名稱", "考法說明", "錯誤觀念"])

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

    def test_chinese_font_families_show_japanese_glyphs_on_japanese_pages_only(self):
        template = g.split_template()[0]
        with JaLang():
            head = g.tr_shell(g.EXAM_STYLE + template, "", "", noindex=False)[0]
        for family in ("Microsoft JhengHei", "PingFang TC", "Noto Sans TC", "Noto Serif TC"):
            for weight in (400, 700):
                self.assertIn(f"@font-face{{font-family:'{family}';font-weight:{weight};src:local(", head)
        g.LANG[0] = "ko"
        try:
            self.assertNotIn("@font-face{font-family:'Noto Sans TC'", g.tr_shell(g.EXAM_STYLE + template, "", "", noindex=False)[0])
        finally:
            g.LANG[0] = "zh"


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
