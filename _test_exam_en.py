#!/usr/bin/env python
"""English exam section (D-25): overlay staleness rules and the committed en/exam pages."""
from __future__ import annotations

import json
import re
import time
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

    def test_korean_validation(self):
        # D-28: Hangul, no Han left, digits and Latin terms kept (萬 -> 만 keeps the digits).
        zh = {"stem": "PASI 大於 10 者，約 1,200 萬人"}
        ok = {"_src": _exam_en.src_hash(zh), "stem": "PASI 10 초과, 약 1,200만 명"}
        self.assertEqual(_exam_en.entry_problems("k", zh, ok, lang="ko"), [])
        bad = {"_src": _exam_en.src_hash(zh), "stem": "점수 초과 者, 약 만 명"}
        problems = _exam_en.entry_problems("k", zh, bad, lang="ko")
        self.assertTrue(any("Han characters left" in p for p in problems), problems)
        self.assertTrue(any("numbers lost" in p for p in problems), problems)
        self.assertTrue(any("Latin terms lost" in p for p in problems), problems)
        english = {"_src": _exam_en.src_hash(zh), "stem": "PASI above 10, about 1,200 10k people"}
        self.assertTrue(any("no Hangul" in p for p in _exam_en.entry_problems("k", zh, english, lang="ko")))
        self.assertEqual(_exam_en.lang_dir("ko"), _exam_en.DATA / "ko")
        with self.assertRaises(ValueError):
            _exam_en.lang_dir("xx")

    def test_japanese_validation(self):
        # D-30: Japanese has kanji, so the checks look for Chinese-only characters,
        # Chinese punctuation, missing kana in a translated sentence and changed cutoffs.
        zh = {"stem": "下列何者是 PASI 大於 10 者的治療？50 歲以下的病人，約 1,200 萬人"}
        ok = {"_src": _exam_en.src_hash(zh),
              "stem": "PASI 10 超の治療として正しいのはどれか。50歳以下の患者、約1,200万人"}
        self.assertEqual(_exam_en.entry_problems("k", zh, ok, lang="ja"), [])
        term = {"t": "生物學的製劑"}
        self.assertEqual(_exam_en.entry_problems(
            "k", term, {"_src": _exam_en.src_hash(term), "t": "生物学的製剤"}, lang="ja"), [])
        untranslated = {"_src": _exam_en.src_hash(zh), "stem": zh["stem"]}
        problems = _exam_en.entry_problems("k", zh, untranslated, lang="ja")
        self.assertTrue(any("Chinese-only characters" in p for p in problems), problems)
        self.assertTrue(any("no kana" in p for p in problems), problems)
        cut = {"_src": _exam_en.src_hash(zh),
               "stem": "PASI 10 超の治療として正しいのはどれか。50歳未満の患者、約1,200万人"}
        self.assertTrue(any("cutoff 50 is 以下" in p for p in _exam_en.entry_problems("k", zh, cut, lang="ja")))
        punct = {"_src": _exam_en.src_hash(zh),
                 "stem": "PASI 10 超の治療として正しいのはどれか，50歳以下の患者、約1,200万人"}
        self.assertTrue(any("punctuation" in p for p in _exam_en.entry_problems("k", zh, punct, lang="ja")))
        def found(z, j):
            return _exam_en.entry_problems("k", {"t": z}, {"_src": _exam_en.src_hash({"t": z}), "t": j}, lang="ja")
        # (Chinese, faithful Japanese, [unfaithful Japanese]) per check.
        for z, good, bads, what in (
            ("年紀大於40歲的病人", "40歳を超える患者", ["40歳以上の患者", "40歳の患者"], "cutoff 40"),
            ("體重小於 50 公斤的病人", "体重50kg未満の患者", ["体重50kg以下の患者", "体重50kgの患者"], "cutoff 50"),
            ("50 歲以下的病人", "50歳以下の患者", ["50歳の患者", "50歳未満の患者"], "cutoff 50"),
            ("不宜超過 15–20 分鐘的止血", "15–20分を超えない止血", ["15–20分以上の止血", "15–20分の止血"], "cutoff 15"),
            ("水溫大於或等於 20 的地方", "水温が20以上の場所", ["水温が20を超える場所"], "cutoff 20"),
            ("長寬比可大於 4:1 的皮瓣", "長さと幅の比が4:1を超えうる皮弁", ["長さと幅の比が4:1の皮弁"], "cutoff 4"),
            ("約 1,200 萬人的資料", "約1,200万人のデータ", ["約1,200人のデータ", "約1,200億人のデータ"], "quantity"),
            ("7 萬至 7 萬元的費用", "7万から7万元の費用", ["7万から7元の費用"], "quantity"),
            ("每年每百萬人 1–5 例的發生率", "年間100万人あたり1–5例の発生率", ["年間1–5例の発生率"], "quantity"),
            ("每年每 百萬人 1–5 例的發生率", "年間100万人あたり1–5例の発生率", ["年間1–5例の発生率"], "quantity"),
            ("每萬人有 5 例的發生率", "1万人あたり5例の発生率", ["5例の発生率"], "quantity"),
            ("約 5 百萬人的資料", "約5百万人のデータ", ["約5万人のデータ"], "quantity"),
            ("面積超過 10% 要住院，用量不超過 10%", "面積が10%を超えれば入院し、用量は10%を超えてはならない",
             ["面積は10%を超えてはならず、用量は10%を超えてはならない", "面積が10%を超えれば入院し、用量は10%を超える"], "cutoff 10"),
            ("超過 2 週的病人不使用", "2週を超える患者には使用しない", ["2週以下の患者には使用しない"], "cutoff 2"),
            ("如超過4週未癒合", "4週間を超えて治癒しない場合", ["4週間以下で治癒しない場合"], "cutoff 4"),
            ("療程不超過2週", "治療は2週間以下", ["治療は2週間を超える", "治療は2週間"], "cutoff 2"),
            ("療程不應超過2週", "治療は2週間を超えて行わない", ["治療は2週間を超えて行う"], "cutoff 2"),
            ("未治療可持續超過 3 年", "未治療では3年を超えて持続しうる", ["未治療では3年持続しうる"], "cutoff 3"),
            ("50 歲的病人", "50歳の患者", ["50歳以上の患者", "50歳未満の患者"], "cutoff only"),
            ("皮質醇為 5 µg/dL 或更低", "コルチゾールが 5 µg/dL 以下", ["コルチゾールが 5 µg/dL 以上", "コルチゾールが 5 µg/dL"], "cutoff 5"),
            ("比例不超過 3–4:1 的皮瓣", "比が 3–4:1 以下の皮弁", ["比が 3–4:1 以上の皮弁"], "cutoff 3"),
            ("見 p.417 以下把本章的重點列出", "p.417 次のとおり本章の要点を示す", [], "cutoff"),
            ("2 週內的病灶", "2週以内の病変", [], "cutoff"),
            ("至少 3 次的治療", "少なくとも3回の治療", ["3回の治療"], "cutoff 3"),
            ("最多 20% 的病人", "最大20%の患者", ["20%の患者", "20%以上の患者"], "cutoff 20"),
            ("頭髮每個月約生長1 cm", "毛髪は毎月約1 cm伸びる", ["毛髪は毎月約1 mm伸びる", "毛髪は毎月約1伸びる"], "unit"),
            ("每日 5 mg/kg 的劑量", "1日5 mg/kgの用量", ["1日5 g/kgの用量", "1日5 mgの用量"], "unit"),
            ("劑量是 20 mg/kg/天的藥", "用量は20 mg/kg/日の薬", ["用量は20 mg/kgの薬", "用量は20 mg/日の薬"], "unit"),
            ("每日口服 35 mg/kg 的藥", "35 mg/kg/日を内服する薬", ["35 mg/日を内服する薬"], "unit"),
        ):
            self.assertEqual(found(z, good), [], z)
            for bad in bads:
                self.assertTrue(any(what in p for p in found(z, bad)), (z, bad, found(z, bad)))
        # A long medical word after a number must not make the cutoff search backtrack.
        start = time.perf_counter()
        for num in ("5", "40"):
            _exam_en.ja_cutoffs(f"{num} {'methylchloroisothiazolinone' * 40}", num)
        self.assertLess(time.perf_counter() - start, 1)
        # 多於 before a period is 多 + 於 (mostly within), not "more than".
        self.assertEqual(found("多於 2 年內自行消退", "多くは2年以内に自然消退する"), [])
        # 面皰 (comedo) is the Japanese term; 皰 anywhere else is the Chinese form of 疱.
        for zh_t, ja_t, good in (("面皰", "面皰", True), ("水皰", "水皰", False), ("水皰", "水疱", True)):
            got = _exam_en.entry_problems("k", {"t": zh_t}, {"_src": _exam_en.src_hash({"t": zh_t}), "t": ja_t},
                                          lang="ja")
            self.assertEqual(got == [], good, got)
        self.assertEqual(_exam_en.lang_dir("ja"), _exam_en.DATA / "ja")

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


class NotesTest(unittest.TestCase):
    """Chapter notes: text runs between block tags are the translation unit."""

    def setUp(self):
        import _gen_exam
        self.g = _gen_exam
        self.lang = list(_gen_exam.LANG)
        self.overlay = list(_gen_exam.EN_OVERLAY)
        _gen_exam.LANG[0] = "en"
        _gen_exam.EN_PENDING.clear()

    def tearDown(self):
        self.g.LANG[:] = self.lang
        self.g.EN_OVERLAY[:] = self.overlay
        self.g.EN_PENDING.clear()

    def test_runs_put_every_chapter_back_together_exactly(self):
        chapters = _exam_en.note_chapters()
        self.assertGreater(len(chapters), 200)
        for n, frag in chapters.items():
            self.assertEqual(_exam_en.render_notes(frag, lambda sid, runs: runs), frag, n)
            runs = [r for rs in _exam_en.note_sections(frag).values() for r in rs]
            # Runs never hold a block tag: translators cannot touch the structure.
            self.assertFalse(any(_exam_en.NOTE_BLOCK.search(r) for r in runs), n)

    def test_partly_translated_chapter(self):
        g = self.g
        n, frag = min(_exam_en.note_chapters().items(), key=lambda kv: len(kv[1]))
        sections = _exam_en.note_sections(frag)
        done, todo = list(sections)[:2]
        zh = _exam_en.leaves(sections[done])
        ov = _exam_en.Overlay()
        ov._cache[f"notes/fitz-{n}"] = {done: {"_src": _exam_en.src_hash(zh), **{p: f"English run {p}" for p in zh}}}
        g.EN_OVERLAY[0] = ov
        html, pending, count = g.en_notes(n, frag)
        self.assertEqual((count, done in pending, todo in pending), (1, False, True))
        self.assertEqual(g.EN_PENDING[f"notes/fitz-{n}"], pending)
        marked = g.mark_pending_sections(g.add_note_weights(html), pending)
        sec = dict(re.findall(r'<section class="ex-note" id="([a-z0-9-]+)"[^>]*>(.*?)</section>', marked, re.S))
        self.assertFalse(CJK.search(sec[done]), sec[done][:200])
        self.assertNotIn("ex-en-pending", sec[done])
        self.assertRegex(sec[todo], r"^\s*<h2>.*?</h2>" + re.escape(g.EN_PENDING_NOTE))
        assert_zh_marked(self, sec[todo])
        self.assertEqual(marked.count("ex-en-pending"), len(pending))

    def test_notes_values_must_be_html_text(self):
        zh = {"0": "年齡 &lt;40 歲"}
        en = {"_src": _exam_en.src_hash(zh), "0": "age <40 years"}
        self.assertEqual(_exam_en.entry_problems("s", zh, en), [])
        self.assertTrue(_exam_en.entry_problems("s", zh, en, html_text=True))
        en["0"] = "age &lt;40 years"
        self.assertEqual(_exam_en.entry_problems("s", zh, en, html_text=True), [])

    def test_numbers_with_chinese_magnitudes(self):
        zh = {"0": "約 7 億人，2004 年 920 萬人次"}
        ok = {"_src": _exam_en.src_hash(zh), "0": "about 700 million people, 9.2 million visits in 2004"}
        self.assertEqual(_exam_en.entry_problems("s", zh, ok), [])
        bad = dict(ok, **{"0": "about 70 million people, 9.2 million visits in 2004"})
        self.assertIn("numbers lost ['7']", _exam_en.entry_problems("s", zh, bad)[0])
        for wrong in ("about 700 people", "about 700 billion people", "about 7 people"):
            bad = dict(ok, **{"0": wrong + ", 9.2 million visits in 2004"})
            self.assertIn("numbers lost ['7']", _exam_en.entry_problems("s", zh, bad)[0], wrong)
        for right in ("about 0.7 billion people", "about 700,000,000 people"):
            good = dict(ok, **{"0": right + ", 9.2 million visits in 2004"})
            self.assertEqual(_exam_en.entry_problems("s", zh, good), [], right)

    def test_every_magnitude_is_checked_on_its_own(self):
        def problems(zh_text, en_text):
            zh = {"0": zh_text}
            return _exam_en.entry_problems("s", zh, {"_src": _exam_en.src_hash(zh), "0": en_text})
        self.assertTrue(problems("7 月有 7 億人", "July had 700 people"))
        self.assertEqual(problems("7 月有 7 億人", "July had 700 million people"), [])
        self.assertTrue(problems("7 萬至 7 億", "70 thousand to 700 people"))
        self.assertEqual(problems("7 萬至 7 億", "70 thousand to 700 million"), [])
        self.assertEqual(problems("總數為 7 億。", "The total was 700,000,000."), [])
        self.assertTrue(problems("總數為 7 億。", "The total was 700,000,000.5"))
        self.assertEqual(problems("1,200 萬人參與 1 項研究", "12 million people took part in 1 study"), [])
        self.assertTrue(problems("1,200 萬人參與 1 項研究", "2 million people took part in 1 study"))
        for zh_text in ("研究顯示,7 億人受影響", "研究顯示，7 億人受影響", "研究顯示:7億人受影響"):
            self.assertEqual(problems(zh_text, "The study found that 700 million people were affected"), [], zh_text)
            self.assertTrue(problems(zh_text, "The study found that 7 people were affected"), zh_text)

    def test_question_hits_are_english(self):
        self.assertEqual(self.g.expand_hits("{{hit:101-01}}", 1, {"101-01"}),
                         '<span class="ex-hit">Tested in 1 question: <a href="#q-101-01">101-01</a></span>')
        self.assertIn('<a href="/en/exam/year-101#q-101-01">',
                      self.g.expand_hits("{{hit:101-01}}", 1, set()))

    def test_pending_outline_names_are_the_visible_english(self):
        g = self.g
        item = g.toc_item("def", "1. Definition &amp; Overview（定義與總覽）", pending=True)
        self.assertNotIn("aria-label", item)
        self.assertNotIn("定義", item)
        self.assertIn(">1. Definition &amp; Overview</a>", item)

    def test_untranslated_chapter_keeps_every_section(self):
        g = self.g
        n, frag = min(_exam_en.note_chapters().items(), key=lambda kv: len(kv[1]))
        g.EN_OVERLAY[0] = _exam_en.Overlay()
        g.EN_OVERLAY[0]._cache[f"notes/fitz-{n}"] = {}
        html, pending, count = g.en_notes(n, frag)
        self.assertEqual((count, pending), (0, set(_exam_en.note_sections(frag))))
        marked = g.mark_pending_sections(g.add_note_weights(html), pending)
        self.assertEqual(marked.count("ex-en-pending"), len(pending))
        self.assertEqual(set(re.findall(r'<section class="ex-note" id="([a-z0-9-]+)"', marked)), pending)


def notes_noindex(units, n: int) -> bool:
    """An English chapter page with notes is noindex until every section is translated."""
    unit = f"notes/fitz-{n}"
    ov = _exam_en.load_overlay(unit)
    status = [_exam_en.apply(r, ov.get(k))[1] for k, r in units[unit].items()]
    return any(s in ("stale", "missing") for s in status)


def concepts_pending(units) -> set[str]:
    """Concept ids (and "_rule") whose English is missing or stale."""
    ov = _exam_en.load_overlay("concepts")
    return {k for k, r in units["concepts"].items()
            if _exam_en.apply(r, ov.get(k))[1] in ("stale", "missing")}


CONCEPT_ITEM = re.compile(r'<li id="c-([A-Za-z0-9-]+)"')
CONCEPT_LINK = re.compile(r'href="/en/exam/concepts-p\d+#c-([A-Za-z0-9-]+)"')


def concept_noindex(html: str, page: str, pending: set[str]) -> bool:
    """English pages showing a concept (in full, or by name on the hub) whose English is
    missing or stale are noindex; so is any page showing the counting rule while it is."""
    shown = set(CONCEPT_LINK.findall(html))  # hub list; a chapter's concepts of other chapters
    if page != "concepts":
        shown |= set(CONCEPT_ITEM.findall(html))
    if not shown:
        return False
    return "_rule" in pending or bool(shown & pending)


class PagesTest(unittest.TestCase):
    def test_english_accessible_names_have_no_chinese(self):
        attr = re.compile(r'(?:aria-label|title)="([^"]*)"')
        for page in sorted(EN.glob("*.html")):
            names = [v for v in attr.findall(page.read_text(encoding="utf-8")) if CJK.search(v)]
            with self.subTest(page=page.name):
                self.assertEqual(names, [])

    def test_english_notes_share_the_zh_reading_weights(self):
        weight = re.compile(r'<section class="ex-note" id="([a-z0-9-]+)" data-w="(\d+)"')
        for n in sorted(_exam_en.note_chapters()):
            zh = (ROOT / "exam" / f"fitz-{n}.html").read_text(encoding="utf-8")
            en = (EN / f"fitz-{n}.html").read_text(encoding="utf-8")
            with self.subTest(chapter=n):
                self.assertEqual(dict(weight.findall(en)), dict(weight.findall(zh)))

    def test_every_zh_page_has_an_english_page(self):
        zh = {p.name for p in (ROOT / "exam").glob("*.html")}
        self.assertEqual(zh, {p.name for p in EN.glob("*.html")})
        for name in ("concepts-index.json", "search-index.json", "nav-search.json"):
            self.assertTrue((EN / name).exists(), name)

    def test_english_notes_search_indexes_what_the_english_pages_show(self):
        # The hub notes search and the site search read en/exam/*.json: the sections of the
        # English chapter pages, under their English headings. A section still pending
        # translation shows the Chinese, so it is left out of the English index.
        import hashlib
        import html as html_lib
        zh = json.loads((ROOT / "exam" / "search-index.json").read_text(encoding="utf-8"))
        raw = (EN / "search-index.json").read_text(encoding="utf-8")
        en = json.loads(raw)
        self.assertEqual(en["chapters"].keys(), zh["chapters"].keys())
        section = re.compile(r'<section class="ex-note" id="([a-z0-9-]+)"[^>]*>(.*?)</section>', re.S)

        def text(fragment):
            return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()

        shown, pending = {}, set()
        for n in {e[0] for e in zh["entries"]}:
            page = (EN / f"fitz-{n}.html").read_text(encoding="utf-8")
            for sid, body in section.findall(page):
                if "ex-en-pending" in body:
                    pending.add((n, sid))
                else:
                    head = re.search(r"<h2[^>]*>(.*?)</h2>", body, re.S).group(1)
                    shown[(n, sid)] = re.sub(r"^\s*\d+[.)、]\s*", "", text(head))
        keys = [(e[0], e[1]) for e in zh["entries"]]
        self.assertEqual([(e[0], e[1]) for e in en["entries"]], [k for k in keys if k not in pending])
        for n, sid, heading, *_ in en["entries"]:
            if sid:
                self.assertEqual(heading, shown[(n, sid)], (n, sid))
        version = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]
        self.assertIn(f'data-exam-search="/en/exam/search-index.json?v={version}"',
                      (EN / "index.html").read_text(encoding="utf-8"))
        nav = json.loads((EN / "nav-search.json").read_text(encoding="utf-8"))
        zh_nav = json.loads((ROOT / "exam" / "nav-search.json").read_text(encoding="utf-8"))
        self.assertEqual([r[0] for r in nav], [r[0] for r in zh_nav])
        for n, title, heads, _names, local in nav:
            self.assertEqual(title, en["chapters"][str(n)])
            self.assertEqual(local, "")  # no Chinese chapter name beside the English title
            for sid, head in heads:
                if (n, sid) not in pending:
                    self.assertEqual(re.sub(r"^\s*\d+[.)、]\s*", "", head), shown[(n, sid)], (n, sid))

    def test_english_pages_are_indexed_on_their_own(self):
        # D-26 (supersedes D-17): self canonical, and the zh and English pages
        # carry the same reciprocal hreflang cluster (no cluster while noindex).
        units = _exam_en.units()
        notes = {int(u.split("-")[1]) for u in units if u.startswith("notes/")}
        pending = concepts_pending(units)
        alt = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" />')
        for page in sorted(EN.glob("*.html")):
            html = page.read_text(encoding="utf-8")
            zh_path = "/exam" if page.stem == "index" else f"/exam/{page.stem}"
            zh_html = (ROOT / "exam" / page.name).read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                self.assertIn('<html lang="en"', html)
                self.assertIn(f'<link rel="canonical" href="{DOMAIN}/en{zh_path}" />', html)
                self.assertIn(f'<meta property="og:url" content="{DOMAIN}/en{zh_path}" />', html)
                self.assertIn(f'<link rel="canonical" href="{DOMAIN}{zh_path}" />', zh_html)
                cluster = {"x-default": DOMAIN + zh_path, "zh-Hant": DOMAIN + zh_path,
                           "zh-Hant-TW": DOMAIN + zh_path, "en": f"{DOMAIN}/en{zh_path}"}
                # D-28: an indexable Korean page joins the cluster (_test_exam_ko.py checks it).
                ko_page = ROOT / "ko" / "exam" / page.name
                if ko_page.exists() and 'content="noindex' not in ko_page.read_text(encoding="utf-8"):
                    cluster["ko"] = f"{DOMAIN}/ko{zh_path}"
                # D-31: every exam page has a Simplified mirror (_test_hans_pages.py checks the mirror itself).
                cluster["zh-Hans"] = f"{DOMAIN}/zh-hans{zh_path}"
                # D-30: so does an indexable Japanese page (_test_exam_ja.py checks it).
                ja_page = ROOT / "ja" / "exam" / page.name
                if ja_page.exists() and 'content="noindex' not in ja_page.read_text(encoding="utf-8"):
                    cluster["ja"] = f"{DOMAIN}/ja{zh_path}"
                if 'content="noindex' in html:
                    self.assertEqual(alt.findall(html), [])
                    self.assertNotIn('hreflang="en"', zh_html)
                else:
                    self.assertEqual(dict(alt.findall(html)), cluster)
                    self.assertEqual(dict(alt.findall(zh_html)), cluster)
                # No translation-notice banner on the English exam pages (user 2026-12-09).
                self.assertNotIn('id="dn-en-banner', html)
                self.assertNotIn('not yet reviewed by the author', html)
                title = re.search(r"<title>(.*?)</title>", html).group(1)
                self.assertFalse(CJK.search(title), title)
                robots = re.search(r'<meta name="robots" content="([^"]*)"', html).group(1)
                m = re.fullmatch(r"fitz-(\d+)", page.stem)
                self.assertEqual("noindex" in robots,
                                 bool(m and int(m.group(1)) in notes and notes_noindex(units, int(m.group(1))))
                                 or concept_noindex(html, page.stem, pending))
                # Exam links stay inside the English section (the language switch names the zh page).
                for href in re.findall(r'href="(/exam[^"#?]*)', html):
                    self.assertEqual(href, zh_path)


if __name__ == "__main__":
    unittest.main()
