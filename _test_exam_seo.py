"""Exam section SEO (2026-10-28): page date ledger, sitemap lastmod, Chinese
chapter names, the split 考點 pages and per-page share cards.

Runs against the committed generator output and against in-memory rebuilds
(_gen_exam.build() writes nothing); temporary files only for --check.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import _gen_exam as gen
import _gen_exam_og as og

ROOT = Path(__file__).resolve().parent
DOMAIN = "https://chendermatologist.com"


def committed_ledger() -> dict:
    return json.loads((ROOT / "data" / "exam" / "page_dates.json").read_text(encoding="utf-8"))


class LedgerTests(unittest.TestCase):
    def dates(self, ledger: dict, path: str, body: str, today: str) -> tuple[str, str]:
        with patch.dict(gen.LEDGER, ledger, clear=True), patch.dict(gen.NEW_LEDGER, {}, clear=True), \
                patch.object(gen, "CONTENT_DATE", [today]):
            got = gen.page_dates(path, body)
            self.assertEqual(gen.NEW_LEDGER[path]["published"], got[0])
            return got

    def test_unchanged_content_keeps_dates_on_any_day(self):
        body = "<h1>Ch.1</h1><p>重點</p>"
        entry = {"hash": gen.content_hash(body), "published": "2026-10-15", "modified": "2026-10-21"}
        self.assertEqual(self.dates({"/exam/x": entry}, "/exam/x", body, "2099-01-01"),
                         ("2026-10-15", "2026-10-21"))

    def test_changed_content_takes_the_content_date_and_keeps_published(self):
        entry = {"hash": gen.content_hash("<p>舊</p>"), "published": "2026-10-15", "modified": "2026-10-21"}
        self.assertEqual(self.dates({"/exam/x": entry}, "/exam/x", "<h1>a</h1><p>新</p>", "2026-11-02"),
                         ("2026-10-15", "2026-11-02"))

    def test_new_page_is_published_and_modified_on_the_content_date(self):
        self.assertEqual(self.dates({}, "/exam/new", "<h1>a</h1>", "2026-11-02"), ("2026-11-02", "2026-11-02"))

    def test_hash_ignores_markup_outline_and_breadcrumbs_but_not_text(self):
        base = gen.content_hash('<h1>Ch.1</h1><p class="a">重點 一</p>')
        self.assertEqual(base, gen.content_hash('<h1 class="x">Ch.1</h1>\n<p><b>重點</b>一</p>'))
        self.assertEqual(base, gen.content_hash(
            '<nav class="crumbs"><a href="/">首頁</a></nav><h1>Ch.1</h1>'
            '<details class="ex-toc ex-toc-mobile"><summary>本章目錄</summary><nav><ol><li>x</li></ol></nav></details>'
            '<p>重點一</p>'))
        self.assertNotEqual(base, gen.content_hash("<h1>Ch.1</h1><p>重點二</p>"))

    def test_visible_date_joins_the_meta_line_or_gets_its_own(self):
        stamp = '<span class="ex-updated">最後更新：<time datetime="2026-10-28">2026-10-28</time></span>'
        self.assertEqual(gen.with_updated('<h1>a</h1><p class="ex-meta">原書 p.1</p><p>x</p>', "2026-10-28"),
                         f'<h1>a</h1><p class="ex-meta">原書 p.1<span class="ex-dot"> · </span>{stamp}</p><p>x</p>')
        self.assertEqual(gen.with_updated('<h1>a</h1><p class="ex-lead">x</p>', "2026-10-28"),
                         f'<h1>a</h1><p class="ex-meta">{stamp}</p><p class="ex-lead">x</p>')

    def test_invalid_ledger_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "page_dates.json"
            for bad in ({"/exam": {"hash": "x", "published": "2026-10-28", "modified": "2026-10-01"}},
                        {"/exam": {"hash": "x", "published": "2026-1-1", "modified": "2026-10-01"}},
                        {"/exam": {"hash": "x", "published": "2026-10-01"}}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with patch.object(gen, "PAGE_DATES", path), self.assertRaises(SystemExit):
                    gen.load_ledger()


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = gen.build("2099-01-01")
        cls.ledger = dict(gen.NEW_LEDGER)
        cls.cards = dict(gen.OG_CARDS)
        cls.data = gen.load()

    def test_rebuild_on_another_day_reproduces_the_committed_dates(self):
        # No wall clock: an unchanged tree rebuilds byte-identical dates in 2099.
        self.assertEqual(self.ledger, committed_ledger())
        self.assertEqual(set(self.ledger), {"/exam" if n == "index.html" else "/exam/" + n[:-5]
                                            for n in self.files if n.endswith(".html")})

    def test_a_content_change_moves_only_that_pages_date(self):
        real_load = gen.load

        def edited():
            data = real_load()
            data["notes"][52] = data["notes"][52] + "<p>測試用新增段落</p>"
            return data

        with patch.object(gen, "load", edited):
            files = gen.build("2099-01-01")
            ledger = dict(gen.NEW_LEDGER)
        gen.build("2099-01-01")  # restore module state for other tests
        moved = {p: e for p, e in ledger.items() if e != self.ledger[p]}
        self.assertEqual(list(moved), ["/exam/fitz-52"])
        self.assertEqual(moved["/exam/fitz-52"]["modified"], "2099-01-01")
        self.assertEqual(moved["/exam/fitz-52"]["published"], self.ledger["/exam/fitz-52"]["published"])
        self.assertIn('"dateModified":"2099-01-01"', files["fitz-52.html"])
        self.assertIn('<time datetime="2099-01-01">2099-01-01</time>', files["fitz-52.html"])

    def test_check_mode_fails_when_the_ledger_is_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            stale = committed_ledger()
            stale["/exam/fitz-52"]["hash"] = "0" * 16
            path = Path(folder) / "page_dates.json"
            path.write_text(gen.ledger_text(stale), encoding="utf-8")
            with patch.object(gen, "PAGE_DATES", path), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(gen.main(["--check"]), 1)
            self.assertIn("page_dates.json", out.getvalue())

    def test_jsonld_and_visible_dates_and_image(self):
        for name, html in self.files.items():
            if not name.endswith(".html"):
                continue
            route = "/exam" if name == "index.html" else "/exam/" + name[:-5]
            entry = self.ledger[route]
            node = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1))
            self.assertEqual((node["datePublished"], node["dateModified"]), (entry["published"], entry["modified"]), name)
            self.assertEqual(html.count('<span class="ex-updated">'), 1, name)
            og_image = re.search(r'<meta property="og:image" content="([^"]+)" />', html).group(1)
            self.assertEqual(node["image"]["url"], og_image, name)
            self.assertIn(f'<meta name="twitter:image" content="{og_image}" />', html)
            self.assertTrue(og_image.startswith(DOMAIN + "/assets/og/exam/"), name)
            self.assertIn(og_image.rsplit("/", 1)[1][:-4], self.cards, name)

    def test_chapter_pages_carry_the_chinese_name(self):
        html = self.files["fitz-52.html"]
        self.assertIn("<title>Fitzpatrick Ch.52 天疱瘡 Pemphigus 重點與考題 | 陳翊嘉醫師 · ChenDermatologist</title>", html)
        self.assertIn('<meta property="og:title" content="Fitzpatrick Ch.52 天疱瘡 Pemphigus 重點與考題" />', html)
        self.assertIn('<h1 class="ex-h1">Ch.52 Pemphigus <span class="ex-h1-zh">天疱瘡</span></h1>', html)
        self.assertIn("第 52 章 天疱瘡（Pemphigus）", html)
        self.assertIn('"name":"Ch.52 天疱瘡"', html)  # breadcrumb
        self.assertEqual(self.cards["fitz-52"], {"kicker": "Fitzpatrick 9e · 專科考試", "title": "Ch.52 天疱瘡",
                                                 "subtitle": "Pemphigus", "foot": "考題 17 題 · 重點整理"})
        from _check_meta_descriptions import cjk_width
        for name, html in self.files.items():
            m = re.fullmatch(r"fitz-(\d+)\.html", name)
            if m:
                zh = self.data["zh_titles"][int(m.group(1))][0]
                title = re.search(r"<title>([^<]*)</title>", html).group(1)
                self.assertIn(zh, title, name)
                if cjk_width(f"Ch.{m.group(1)} {zh} {self.data['chapters'][int(m.group(1))]['title']} 重點與考題") <= 100:
                    self.assertLessEqual(cjk_width(title), 100, name)

    def test_a_chapter_without_a_chinese_name_keeps_the_english_form(self):
        real_load = gen.load

        def no_zh():
            data = real_load()
            data["zh_titles"].pop(52)
            return data

        with patch.object(gen, "load", no_zh):
            html = gen.build("2099-01-01")["fitz-52.html"]
            card = gen.OG_CARDS["fitz-52"]
        gen.build("2099-01-01")
        self.assertIn("<title>Fitzpatrick Ch.52 Pemphigus 重點與考題 | 陳翊嘉醫師 · ChenDermatologist</title>", html)
        self.assertIn('<h1 class="ex-h1">Ch.52 Pemphigus</h1>', html)
        self.assertEqual(card["title"], "Ch.52")

    def test_fit_title_drops_the_prefix_before_the_site_name(self):
        from _check_meta_descriptions import cjk_width
        long = "Fitzpatrick Ch.1 " + "字" * 24 + " 重點與考題"
        got = gen.fit_title(long)
        self.assertLessEqual(cjk_width(got), 100)
        self.assertTrue(got.startswith("Ch.1 "))
        self.assertEqual(gen.fit_title("Fitzpatrick Ch.2 短 重點與考題"),
                         "Fitzpatrick Ch.2 短 重點與考題 | 陳翊嘉醫師 · ChenDermatologist")

    def test_every_concept_is_on_exactly_one_part_page(self):
        parts = {n: html for n, html in self.files.items() if re.fullmatch(r"concepts-p\d+\.html", n)}
        self.assertEqual(len(parts), 31)
        seen: dict[str, str] = {}
        for name, html in parts.items():
            for cid in re.findall(r'<li id="c-([^"]+)"', html):
                self.assertNotIn(cid, seen, f"{cid} on {name} and {seen.get(cid)}")
                seen[cid] = name
        concepts = self.data["concepts"]
        self.assertEqual(set(seen), {c["id"] for c in concepts})
        for c in concepts:
            self.assertEqual(seen[c["id"]], f"concepts-p{gen.part_of(self.data, c['ch'])}.html")
        self.assertNotIn('<li id="c-', self.files["concepts.html"])
        index = json.loads(self.files["concepts-index.json"])
        self.assertEqual([r[0] for r in index["concepts"]], [c["id"] for c in concepts])
        self.assertTrue(all(seen[r[0]] == f"concepts-p{r[6]}.html" for r in index["concepts"]))
        self.assertIn(f'data-cx-hub="/exam/concepts-index.json?v=', self.files["concepts.html"])

    def test_concept_pages_are_small(self):
        for name, html in self.files.items():
            if name.startswith("concepts") and name.endswith(".html"):
                self.assertLess(len(html.encode("utf-8")), 300_000, name)

    def test_every_concept_link_resolves_and_none_use_the_old_overview_anchor(self):
        ids = {n[:-5]: set(re.findall(r'\bid="([^"]+)"', h)) for n, h in self.files.items() if n.endswith(".html")}
        checked = 0
        for name, text in self.files.items():
            self.assertNotRegex(text, r"/exam/concepts(?:\.html)?[#?]", name)
            for page, frag in re.findall(r'href="/exam/(concepts-p\d+)(?:\?ch=\d+)?(?:#([^"]+))?"', text):
                self.assertIn(page, ids, name)
                if frag:
                    self.assertIn(frag, ids[page], f"{name} -> {page}#{frag}")
                    checked += 1
        self.assertGreater(checked, 2000)
        self.assertIn('href="/exam/concepts-p9?ch=52"', self.files["fitz-52.html"])

    def test_cards_cover_every_page(self):
        self.assertEqual(set(self.cards), {n[:-5] for n in self.files if re.fullmatch(r"(fitz|year)-\d+\.html", n)}
                         | {"hub", "concepts", "mckee", "kantor"})


    def test_slides_page_lists_every_item_once_and_counts_slide_hits(self):
        html = self.files["slides.html"]
        slides = self.data["slides"]
        names = re.findall(r'<table class="ex-table sl-table sl-list">.*?</table>', html, re.S)
        rows = [r for t in names for r in re.findall(r'<tr data-s=', t)]
        self.assertEqual(len(rows), 626)
        self.assertEqual(len(re.findall(r'<details class="ex-part sl-ch"', html)),
                         len({it["ch"] for it in slides["list"]}))
        # 109-3 (leprosy, slide block) marks the leprosy row; 115-17 (measles) is a photo question.
        leprosy = re.search(r'data-state="slide"><th scope="row">Leprosy<.*?</tr>', html, re.S).group(0)
        self.assertIn('>109-3<', leprosy)
        self.assertIn('Measles', html.split('id="sl-photo-h"')[1])
        self.assertNotIn('Measles', html.split('id="sl-photo-h"')[0].split('id="sl-slide-h"')[1])
        self.assertIn('href="/exam/slides"', self.files["index.html"])

    def test_slides_rows_keep_each_answer_form_with_its_question(self):
        html = self.files["slides.html"]
        photo = html.split('id="sl-photo-h"')[1]
        hfsr = re.search(r'<th scope="row">Hand-foot skin reaction.*?</tr>', photo, re.S).group(0)
        self.assertIn("也給滿分：hand-foot syndrome（104-24、113-31）；acquired palmoplantar keratoderma（106-32）", hfsr)
        # A hit on one chapter's row names every chapter listing the same entity.
        slide = html.split('id="sl-slide-h"')[1].split('id="sl-list-h"')[0]
        pg = re.search(r'<th scope="row">Pyogenic granuloma.*?</tr>', slide, re.S).group(0)
        self.assertIn("Ch.11 Pyogenic granuloma", pg)
        self.assertIn("Ch.35 Lobular capillary hemangioma", pg)
        culture = html.split('id="sl-culture-h"')[1].split('id="sl-photo-h"')[0]
        self.assertIn("Trichophyton interdigitale<span class=\"sl-sub\">也給滿分：Trichophyton mentagrophytes", culture)
        # Context notes are labelled 附註, never shown as the answer's wording.
        # Questions whose full-credit answer is not the lesion's diagnosis count nowhere:
        # 101-15 (differential list) and 114-28 (etiology).
        self.assertNotIn(">101-15<", html)
        self.assertNotIn(">114-28<", html)
        self.assertRegex(html, r'data-state="(none|photo)"><th scope="row">Pemphigus foliaceus<')
        # 115-33 asks for the syndrome; the lesion's list item is not credited.
        self.assertIn('<th scope="row">Reed syndrome', html.split('id="sl-photo-h"')[1])
        self.assertRegex(html, r'<tr data-s="reed syndrome [^"]*hlrcc[^"]*"[^>]*><th scope="row">Reed syndrome')
        # Scoring rules stay unpublished: no partial-credit wording anywhere.
        tables = html.split('id="sl-slide-h"')[1]
        self.assertNotIn("部分分數", tables)
        self.assertNotIn("給分", tables)
        leio = re.search(r'<th scope="row">Pilar leiomyoma<.*?</tr>', html, re.S).group(0)
        self.assertNotIn("115-33", leio)
        self.assertIn("皮膚鏡（103-19、106-31）", html)
        self.assertNotIn("答案寫法：differential", html)
        self.assertNotIn("答案寫法：dermoscopy", html)

    def test_slides_validation_rejects_a_photo_question_in_the_slide_block(self):
        data = json.loads(gen.SLIDES_PATH.read_text(encoding="utf-8"))
        data["questions"][1]["type"] = "photo"   # 101-2, inside 101's slide block
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "slides.json"
            bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with patch.object(gen, "SLIDES_PATH", bad), self.assertRaises(SystemExit) as caught:
                gen.load_slides()
        self.assertIn("101-2: photo question inside the year's slide block", str(caught.exception))

    def test_slide_diagnoses_are_grouped_by_626_chapter(self):
        page = self.files["slides.html"]
        items = {it["id"]: it for it in self.data["slides"]["list"]}
        for caption in ("sl-slide-h", "sl-photo-h"):
            table = page.split(f'id="{caption}-t"', 1)[1].split("</table>", 1)[0]
            self.assertIn(f'data-sl-sort="{caption}"', page)
            # Document order: a chapter heading, then that chapter's rows; off-list last.
            seq = re.findall(r'<tr (?:class="sl-grp" data-g="([^"]+)"|(?:id="dx-[a-z0-9-]+" )?data-s="[^"]*" data-g="([^"]+)" '
                             r'data-l="(\d+)" data-y="(\d+)")', table)
            heads = [h for h, *_ in seq if h]
            self.assertEqual(len(heads), len(set(heads)))
            chapters = [int(h) for h in heads if h != "off"]
            self.assertEqual(chapters, sorted(chapters))
            if "off" in heads:
                self.assertEqual(heads[-1], "off")
            current, ranks, years = None, [], []
            for head, g, rank, year in seq:
                if head:
                    current = head
                    continue
                self.assertEqual(g, current)
                ranks.append(int(rank))
                years.append(int(year))
            self.assertEqual(ranks, list(range(len(ranks))))
            self.assertEqual(sorted(years), list(range(len(years))))
        # Photo rows show the card's Chinese name too (no card button there) and are searchable by it.
        photo = page.split('id="sl-photo-h-t"', 1)[1].split("</table>", 1)[0]
        cards = self.data["slide_cards"]
        checked = 0
        for name, card in cards.items():
            row = re.search(rf'<tr data-s="([^"]*)"[^>]*><th scope="row">{re.escape(gen.esc(name))}'
                            r'(?=<)(<span class="sl-zh">[^<]*</span>)?', photo)
            if row:
                checked += 1
                self.assertEqual(row.group(2), f'<span class="sl-zh">{gen.esc(card["zh"])}</span>')
                self.assertIn(gen.esc(card["zh"].lower()), row.group(1))
        self.assertGreater(checked, 10)
        self.assertNotIn("sl-card-btn", photo)
        # Leprosy sits under the infections chapter of the 626 list.
        slide = page.split('id="sl-slide-h-t"', 1)[1].split("</table>", 1)[0]
        lep = re.search(r'data-s="leprosy[^"]*" data-g="(\d+)"', slide)
        self.assertEqual(items[next(i for i in items if items[i]["name"].lower().startswith("leprosy"))]["ch"],
                         int(lep.group(1)))

    def test_slide_cards_open_from_their_diagnosis_row(self):
        cards = self.data["slide_cards"]
        self.assertGreaterEqual(len(cards), 10)
        page = self.files["slides.html"]
        served = json.loads(self.files["slide-cards.json"])
        buttons = re.findall(r'class="sl-card-btn" data-card="([^"]+)"', page)
        self.assertEqual(sorted(buttons), sorted(served))
        self.assertEqual(len(buttons), len(cards))
        # Buttons sit only in the slide-diagnosis table, whose data-cards URL carries the file's hash.
        slide_table = page.split('id="sl-slide-h"', 1)[1].split("</table>", 1)[0]
        self.assertEqual(len(re.findall(r"sl-card-btn", slide_table)), len(cards))
        digest = hashlib.sha256(self.files["slide-cards.json"].encode("utf-8")).hexdigest()[:10]
        self.assertIn(f'data-cards="/exam/slide-cards.json?v={digest}"', slide_table)
        leprosy = served["leprosy"]
        self.assertIn("<h4>低倍</h4>", leprosy)
        self.assertIn("McKee 5e p.", leprosy)
        self.assertIn('href="/exam/year-110#q-110-37"', leprosy)
        self.assertIn("pathologyoutlines.com/topic/skinnontumorleprosy.html", leprosy)
        # PathPresenter (Dermatopathology for Residents) needs a free sign-in; the card says so.
        self.assertRegex(leprosy, r'href="https://publications\.pathpresenter\.net/#/book-diagnosis/51/[^"]+"[^>]*>'
                                  r'PathPresenter</a>（需登入）')
        self.assertIn("<em>Mycobacterium leprae</em>", leprosy)
        # The intro counts the cards and the slide diagnoses that have none.
        slide_names = {dx["name"] for q in self.data["slides"]["questions"] if q["type"] == "slide"
                       for dx in q["dx"]}
        missing = len(slide_names - set(cards))
        self.assertIn(f"目前 {len(cards)} 張", page)
        if missing:
            self.assertIn(f"McKee 沒有專節的 {missing} 個診斷沒有重點卡", page)
        for html_ in served.values():
            self.assertNotRegex(re.sub(r"</?(em|b|h4|ul|li|div|p|span|a)\b[^>]*>", "", html_), r"[<>]")

    def test_slide_card_ddx_names_link_to_their_own_cards(self):
        served = json.loads(self.files["slide-cards.json"])
        linked = 0
        for slug, html_ in served.items():
            for target in re.findall(r'class="sl-xref" href="#card-([^"]+)" data-card="\1"', html_):
                self.assertIn(target, served)
                self.assertNotEqual(target, slug)
                linked += 1
        self.assertGreater(linked, 80)
        # Exact names and the listed other names link; subtypes and umbrella terms do not.
        darier = served["darier-disease"]
        self.assertIn('data-card="transient-acantholytic-dermatosis-grover-disease">Grover disease</a>', darier)
        ga = served["granuloma-annulare"]
        self.assertIn('data-card="necrobiosis-lipoidica">Necrobiosis lipoidica</a>', ga)
        self.assertNotIn('sl-xref" href="#card-granuloma-annulare"',
                         served["palisaded-neutrophilic-and-granulomatous-dermatitis"].split("sl-backref")[0])
        # A card lists the other cards that name it as a differential.
        self.assertRegex(ga, r'<p class="sl-backref">也把本病列為鑑別的重點卡：.*data-card="actinic-granuloma"')

    def test_slide_quiz_hides_the_diagnosis_and_matches_the_table(self):
        page = self.files["slides.html"]
        quiz = json.loads(self.files["slide-quiz.json"])
        cards = self.data["slide_cards"]
        self.assertEqual(sorted(e["name"] for e in quiz), sorted(cards))
        digest = hashlib.sha256(self.files["slide-quiz.json"].encode("utf-8")).hexdigest()[:10]
        self.assertIn(f'data-sl-quiz="/exam/slide-quiz.json?v={digest}" hidden>', page)
        self.assertIn('data-tab="sl-quiz-h" data-notools>自我測驗', page)
        slide = page.split('id="sl-slide-h-t"', 1)[1].split("</table>", 1)[0]
        for e in quiz:
            text = " ".join(e["low"] + e["high"] + e["stains"])
            plain = gen.html.unescape(re.sub(r"<[^>]+>", "", text)).lower()
            name = e["name"].lower()
            for term in [name, name.replace("'s", ""), *gen.quiz_zh_parts(e["zh"]),
                         *(t.lower() for t in gen.QUIZ_EXTRA.get(e["name"], []))]:
                # Latin terms count only as whole words ("AL" must not hit "alopecia").
                self.assertNotRegex(plain, rf"(?<![a-z]){re.escape(term.lower())}(?![a-z])"
                                    if re.fullmatch(r"[A-Za-z0-9 .\-]+", term) else re.escape(term.lower()), e["name"])
            self.assertTrue(e["low"] and e["high"], e["name"])
            # Same chapter group and years as the diagnosis row in the slide table.
            row = re.search(rf'data-g="([^"]+)" data-l="\d+" data-y="\d+" data-n="(\d+)"><th scope="row">'
                            rf'{re.escape(gen.esc(e["name"]))}(?=<)', slide)
            self.assertEqual((row.group(1), int(row.group(2))), (e["g"], e["n"]), e["name"])
        # Initials ignore a possessive (KS, not KSS); a synonym in the Chinese name is masked too.
        ks = next(e for e in quiz if e["name"] == "Kaposi's sarcoma")
        self.assertNotRegex(" ".join(ks["low"] + ks["high"] + ks["stains"]), r"(?<![A-Za-z])KS(?![A-Za-z])")
        clonal = next(e for e in quiz if e["name"] == "Clonal nevus")
        self.assertNotIn("inverted type a nevus", " ".join(clonal["high"]).lower())
        al = " ".join(next(e for e in quiz if e["name"].startswith("Primary and myeloma"))["high"]
                      + next(e for e in quiz if e["name"].startswith("Primary and myeloma"))["low"])
        self.assertNotIn(gen.QUIZ_MASK + "opecia", al)
        self.assertNotIn("superfici" + gen.QUIZ_MASK, al)
        leprosy = next(e for e in quiz if e["name"] == "Leprosy")
        self.assertIn(gen.QUIZ_MASK, " ".join(leprosy["high"]))
        self.assertIn("110-37", leprosy["mcq"])

    def test_slide_card_validation_rejects_unsourced_or_unknown_cards(self):
        data = json.loads(gen.SLIDE_CARDS_PATH.read_text(encoding="utf-8"))
        good = data["cards"][0]
        bad_cards = [
            (dict(good, name="Not a slide diagnosis"), "not a slide diagnosis"),
            (dict(good, low=[{"t": "沒有頁碼的敘述", "refs": []}]), "has no McKee page"),
            (dict(good, high=[{"t": "<script>x</script>", "refs": [["M", "1"]]}]), "markup other than"),
            (dict(good, links=[{"site": "DermNet", "url": "https://example.com/x"}]), "link must be"),
            (dict(good, mcq=[{"id": "999-01", "topic": "x"}]), "unknown MCQ"),
            (dict(good, stains=[{"t": gen.CARD_NONE, "refs": []}, *good["stains"]]), "only bullet"),
            (dict(good, stains=[{"t": gen.CARD_NONE, "refs": [["M", "1"]]}]), "only bullet"),
        ]
        slides = gen.load_slides()
        qids = {q["id"] for q in self.data["questions"]}
        for card, message in bad_cards:
            with tempfile.TemporaryDirectory() as tmp:
                bad = Path(tmp) / "slide_cards.json"
                bad.write_text(json.dumps({"cards": [card]}, ensure_ascii=False), encoding="utf-8")
                with patch.object(gen, "SLIDE_CARDS_PATH", bad), self.assertRaises(SystemExit) as caught:
                    gen.load_slide_cards(slides, qids)
            self.assertIn(message, str(caught.exception))

    def test_slide_patterns_and_tables_link_every_name_to_its_card(self):
        page = self.files["slides.html"]
        served = json.loads(self.files["slide-cards.json"])
        data = json.loads(gen.SLIDE_PATTERNS_PATH.read_text(encoding="utf-8"))
        cards = self.data["slide_cards"]
        self.assertTrue(data["patterns"] and data["tables"])
        self.assertIn('data-tab="sl-pat-h" data-notools>型態索引', page)
        self.assertIn('data-tab="sl-cmp-h" data-notools>比較表', page)
        pat = page.split('<section aria-labelledby="sl-pat-h"', 1)[1].split("</section>", 1)[0]
        cmp_ = page.split('<section aria-labelledby="sl-cmp-h"', 1)[1].split("</section>", 1)[0]
        for p in data["patterns"]:
            block = pat.split(f'id="pat-{p["id"]}"', 1)[1].split("</table>", 1)[0]
            linked = re.findall(r'class="sl-xref" href="#dx-([^"]+)" data-card="\1"', block)
            self.assertEqual(linked, [gen.card_slug(m["name"]) for m in p["members"]], p["id"])
            self.assertIn(f'<a href="#pat-{p["id"]}">', pat)
        for t in data["tables"]:
            block = cmp_.split(f'id="cmp-{t["id"]}"', 1)[1].split("</table>", 1)[0]
            linked = re.findall(r'class="sl-xref" href="#dx-([^"]+)" data-card="\1"', block)
            self.assertEqual(linked, [gen.card_slug(c) for c in t["cols"]], t["id"])
            self.assertEqual(block.count("<td>"), len(t["cols"]) * len(t["rows"]), t["id"])
        for slug in re.findall(r'data-card="([^"]+)"', pat + cmp_):
            self.assertIn(slug, served)
            # The static link's anchor is the diagnosis row in the slide table.
            self.assertIn(f'<tr id="dx-{slug}" data-s=', page)
        # A statement copied from a card still reads as that card bullet (or a strict trim of it).
        copied = [s for p in data["patterns"] for s in [p["def"], *(m[f] for m in p["members"] for f in ("why", "tell"))]
                  if "from" in s]
        copied += [c for t in data["tables"] for r in t["rows"] for c in r["cells"] if "from" in c]
        self.assertGreater(len(copied), 20)
        for s in copied:
            name, field, i = s["from"]
            self.assertTrue(set(map(tuple, s["refs"])) <= set(map(tuple, cards[name][field][i]["refs"])), s["from"])
        # Only <em>/<b> survive from the data; every statement shows its McKee page.
        self.assertNotRegex(pat + cmp_, r"&lt;/?(?:em|b)&gt;")
        self.assertEqual(pat.count('<span class="sl-ref">McKee 5e p.'),
                         len(data["patterns"]) + 2 * sum(len(p["members"]) for p in data["patterns"]))

    def test_slide_pattern_validation_rejects_unsourced_or_stale_statements(self):
        data = json.loads(gen.SLIDE_PATTERNS_PATH.read_text(encoding="utf-8"))
        cards = self.data["slide_cards"]
        good_p, good_t = data["patterns"][0], data["tables"][0]
        member = good_p["members"][0]
        name = next(iter(cards))
        stale = {"t": "改過的句子", "refs": cards[name]["low"][0]["refs"], "from": [name, "low", 0]}
        # A shortened copy whose card bullet was edited after the check (here: the digest of an
        # older wording) fails even though every copied word is still in the bullet. A fixed
        # two-clause bullet keeps this independent of the real cards' order and wording.
        bullet = {"t": "第一句，第二句", "refs": [["M", "1"]]}
        cards = dict(cards, **{name: dict(cards[name], low=[bullet, *cards[name]["low"][1:]])})
        piece = "第一句"
        trimmed = {"t": piece, "refs": bullet["refs"], "from": [name, "low", 0]}
        edited = dict(trimmed, src=gen.bullet_digest("不" + bullet["t"]))
        bad = [
            ({"patterns": [dict(good_p, members=[dict(member, name="No such card"), *good_p["members"][1:]])]}, "has no card"),
            ({"patterns": [dict(good_p, members=[dict(member, why=stale), *good_p["members"][1:]])]}, "no longer matches"),
            ({"patterns": [dict(good_p, members=[dict(member, why=trimmed), *good_p["members"][1:]])]}, "no longer matches"),
            ({"patterns": [dict(good_p, members=[dict(member, why=edited), *good_p["members"][1:]])]}, "no longer matches"),
            ({"patterns": [dict(good_p, members=[dict(member, why={"t": "沒有頁碼", "refs": []}), *good_p["members"][1:]])]},
             "not empty"),
            ({"patterns": [dict(good_p, members=[dict(member, why={"t": gen.CARD_NONE, "refs": []}), *good_p["members"][1:]])]},
             "only in a comparison cell"),
            ({"patterns": [dict(good_p, id="Bad Id")]}, "bad or duplicate id"),
            ({"patterns": [good_p, good_p]}, "bad or duplicate id"),
            ({"patterns": [dict(good_p, members=good_p["members"][:1])]}, "at least two"),
            ({"tables": [dict(good_t, rows=[dict(good_t["rows"][0], label="別的列")])]}, "unknown row"),
            ({"tables": [dict(good_t, rows=[dict(good_t["rows"][0], cells=good_t["rows"][0]["cells"][:-1])])]},
             "cells expected"),
            ({"tables": [dict(good_t, rows=good_t["rows"][::-1])]}, "out of order"),
            ({"tables": [dict(good_t, cols=[*good_t["cols"][:-1], "No such card"])]}, "has no card"),
        ]
        # The same shortened copy with the digest of the current bullet is accepted.
        ok = {"patterns": [dict(good_p, members=[dict(member, why=dict(trimmed, src=gen.bullet_digest(bullet["t"]))),
                                                *good_p["members"][1:]])]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "slide_patterns.json"
            path.write_text(json.dumps(ok, ensure_ascii=False), encoding="utf-8")
            with patch.object(gen, "SLIDE_PATTERNS_PATH", path):
                gen.load_slide_patterns(cards)
        for doc, message in bad:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "slide_patterns.json"
                path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                with patch.object(gen, "SLIDE_PATTERNS_PATH", path), self.assertRaises(SystemExit) as caught:
                    gen.load_slide_patterns(cards)
            self.assertIn(message, str(caught.exception), message)


class CommittedOutputTests(unittest.TestCase):
    def test_sitemap_lastmod_is_each_pages_date_modified(self):
        sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
        lastmods = dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sitemap))
        ledger = committed_ledger()
        for route, entry in ledger.items():
            self.assertEqual(lastmods.get(DOMAIN + route), entry["modified"], route)
        self.assertGreater(len({e["modified"] for e in ledger.values()}), 3, "dates are per page, not one day")

    def test_committed_cards_match_their_text(self):
        specs = og.load_json(og.SPECS)
        self.assertEqual(og.check(specs, og.load_json(og.RECORD)), [])
        edited = dict(specs, **{"fitz-52": dict(specs["fitz-52"], foot="考題 18 題 · 重點整理")})
        self.assertEqual(og.stale_cards(edited, og.load_json(og.RECORD)), ["fitz-52"])

    def test_card_check_reports_missing_and_stray_files(self):
        specs = og.load_json(og.SPECS)
        record = og.load_json(og.RECORD)
        errors = og.check(dict(specs, **{"fitz-9999": dict(specs["fitz-52"], title="Ch.9999")}), record)
        self.assertTrue(any("fitz-9999.png is missing" in e for e in errors))
        errors = og.check({k: v for k, v in specs.items() if k != "fitz-52"}, record)
        self.assertTrue(any("fitz-52" in e and "no exam page uses" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
