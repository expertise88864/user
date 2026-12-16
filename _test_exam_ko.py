#!/usr/bin/env python
"""Korean exam section (D-28): every generator string has Korean, pending pages stay out of
the index and out of the hreflang cluster, and the committed ko/exam pages."""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

import _gen_exam as g
from _gen_en_pages import hreflang_cluster

ROOT = Path(__file__).resolve().parent
KO = ROOT / "ko" / "exam"
EN = ROOT / "en" / "exam"
ZH = ROOT / "exam"
DOMAIN = "https://chendermatologist.com"
HAN = re.compile(r"[㐀-鿿豈-﫿]")
HANGUL = re.compile(r"[가-힯]")
ROBOTS = re.compile(r'<meta name="robots" content="([^"]*)"')
HREFLANG = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" />')


def route(name: str) -> str:
    return "/exam" if name == "index.html" else "/exam/" + name[:-len(".html")]


def noindex(html: str) -> bool:
    m = ROBOTS.search(html)
    return bool(m and "noindex" in m.group(1))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class KoLang:
    """Run a block with the generator in its Korean build."""

    def __enter__(self):
        g.LANG[0] = "ko"
        g.TR_MISSING.clear()
        return self

    def __exit__(self, *exc):
        g.LANG[0] = "zh"


class StringsTest(unittest.TestCase):
    def test_every_T_and_TR_call_has_korean(self):
        # T(zh, en, ko, ja) and TR(en, ko, ja): a call without the Korean text falls back to English
        # and fails the build (TR_MISSING); catch it here before a build is run.
        tree = ast.parse((ROOT / "_gen_exam.py").read_text(encoding="utf-8"))
        missing = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                need = {"T": 3, "TR": 2}.get(node.func.id)
                if any(isinstance(a, ast.Starred) for a in node.args):
                    continue  # T(*FLAG_LABELS[f]): the table test below covers it
                if need and len(node.args) + len(node.keywords) < need:
                    missing.append(f"line {node.lineno}: {node.func.id}(...)")
        self.assertEqual(missing, [])

    def test_label_tables_have_korean(self):
        self.assertTrue(all(len(v) == 4 and v[2] for v in g.FLAG_LABELS.values()))

    def test_lookup_tables_have_the_same_keys_as_english(self):
        # These tables fall back to the source text on a miss instead of failing the build.
        for en, ko in ((g.OTHER_BOOKS_EN, g.OTHER_BOOKS_KO), (g.EN_FREE_NOTE, g.KO_FREE_NOTE),
                       (g.DISPUTE_KINDS_EN, g.DISPUTE_KINDS_KO), (g.CARD_FIELDS_EN, g.CARD_FIELDS_KO),
                       (g.SLIDE_NOTE_EN, g.SLIDE_NOTE_KO), (g.CMP_ROWS_EN, g.CMP_ROWS_KO)):
            self.assertEqual(set(en), set(ko))
            self.assertTrue(all(HANGUL.search(v) or v.isascii() for v in ko.values()), ko)
        self.assertEqual(set(g.CMP_ROWS), set(g.CMP_ROWS_KO))
        self.assertEqual({k for k, _ in g.CARD_FIELDS}, set(g.CARD_FIELDS_KO))
        self.assertEqual(g.NOTES_TOOLS_KO.count("<"), g.NOTES_TOOLS_EN.count("<"))

    def test_missing_korean_is_recorded(self):
        with KoLang():
            self.assertEqual(g.T("考題", "Questions", "기출문제"), "기출문제")
            self.assertEqual(g.T("考題", "Questions"), "Questions")
            self.assertEqual(g.TR("Questions"), "Questions")
            self.assertEqual(g.TR_MISSING, {"考題", "Questions"})
        self.assertEqual(g.T("考題", "Questions", "기출문제"), "考題")

    def test_paths_and_pending_note(self):
        with KoLang():
            self.assertEqual(g.ep("/exam/fitz-1"), "/ko/exam/fitz-1")
            self.assertEqual(g.ep("/exam"), "/ko/exam")
            self.assertEqual(g.ep("/blog"), "/blog")
            self.assertEqual(g.ep("/examples"), "/examples")
            self.assertEqual(g.pending_note(), g.KO_PENDING_NOTE)
        self.assertEqual(g.ep("/exam/fitz-1"), "/exam/fitz-1")
        self.assertTrue(g.KO_PENDING_NOTE.startswith(g.PENDING_MARK))
        self.assertIn("한국어 번역 준비 중입니다. 중국어 원문을 표시합니다.", g.KO_PENDING_NOTE)


class ChromeTest(unittest.TestCase):
    def test_known_chrome_is_translated_and_exam_links_stay_korean(self):
        part = ('<a href="/exam" data-zh="皮膚科專科考試" data-en="Board Exam">皮膚科專科考試</a>'
                '<a href="/blog" aria-label="衛教文章">x</a><option value="zh">中文</option>'
                "<style>.x::after{content:'搜尋'}</style><!-- 註解 -->")
        with KoLang():
            out = g.site_chrome(part)
        self.assertIn('href="/ko/exam"', out)
        self.assertIn(">피부과 전문의 시험</a>", out)
        self.assertIn('aria-label="건강 정보 글"', out)
        self.assertIn('href="/blog"', out)
        self.assertIn("content:'검색'", out)

    def test_untranslated_chrome_fails_the_build(self):
        with KoLang(), self.assertRaises(SystemExit):
            g.site_chrome('<span title="沒有翻譯的字串">x</span>')
        with KoLang(), self.assertRaises(SystemExit):
            g.site_chrome("<p>沒有標記的中文</p>")


class HreflangTest(unittest.TestCase):
    def test_cluster_without_korean_is_unchanged(self):
        en = hreflang_cluster("/exam/year-999", "/en/exam/year-999")
        self.assertEqual(en, hreflang_cluster("/exam/year-999", "/en/exam/year-999", ko_canonical_path=None))
        self.assertNotIn('hreflang="ko"', en)
        self.assertEqual([m[0] for m in HREFLANG.findall(en)], ["x-default", "zh-Hant", "zh-Hant-TW", "en"])

    def test_exam_pages_list_their_simplified_mirror(self):
        # D-31: /zh-hans/exam mirrors every exam page (year-999 above does not exist, so it has none).
        out = hreflang_cluster("/exam/year-101", "/en/exam/year-101", ko_canonical_path="/ko/exam/year-101")
        self.assertEqual([m[0] for m in HREFLANG.findall(out)],
                         ["x-default", "zh-Hant", "zh-Hant-TW", "en", "ko", "zh-Hans"])
        self.assertIn(f'href="{DOMAIN}/zh-hans/exam/year-101"', out)
        self.assertEqual(out.count("dn-lang-pref"), 1)

    def test_korean_link_follows_the_english_one(self):
        ko = hreflang_cluster("/exam/year-999", "/en/exam/year-999", ko_canonical_path="/ko/exam/year-999")
        en = hreflang_cluster("/exam/year-999", "/en/exam/year-999")
        line = f'<link rel="alternate" hreflang="ko" href="{DOMAIN}/ko/exam/year-999" />'
        en_line = f'<link rel="alternate" hreflang="en" href="{DOMAIN}/en/exam/year-999" />'
        # A cluster with a Korean version also carries the remembered-choice redirect
        # (D-28: Korean is an automatic target like zh-Hans).
        from _gen_en_pages import LANG_PREF_SCRIPT
        self.assertEqual(ko, en.replace(en_line, en_line + "\n" + line) + "\n" + LANG_PREF_SCRIPT)
        self.assertNotIn("dn-lang-pref", en)

    def test_add_hreflang_leaves_noindex_korean_pages_out(self):
        def page(robots: str) -> str:
            return (f'<head><meta name="robots" content="{robots}" />'
                    '<link rel="canonical" href="x" /></head>')
        files = {"a.html": page("index,follow"), "b.html": page("index,follow")}
        en = {"a.html": page("index,follow"), "b.html": page("index,follow")}
        ko = {"a.html": page("index,follow"), "b.html": page("noindex,follow")}
        g.add_hreflang(files, {"en": en, "ko": ko})
        self.assertIn(f'hreflang="ko" href="{DOMAIN}/ko/exam/a"', files["a.html"])
        self.assertIn(f'hreflang="ko" href="{DOMAIN}/ko/exam/a"', en["a.html"])
        self.assertIn(f'hreflang="ko" href="{DOMAIN}/ko/exam/a"', ko["a.html"])
        self.assertNotIn('hreflang="ko"', files["b.html"])
        self.assertNotIn('hreflang="ko"', en["b.html"])
        self.assertIn('hreflang="en"', files["b.html"])
        self.assertNotIn("hreflang", ko["b.html"])

    def test_without_korean_files_add_hreflang_is_unchanged(self):
        html = '<head><meta name="robots" content="index" /><link rel="canonical" href="x" /></head>'
        one, two = {"a.html": html}, {"a.html": html}
        g.add_hreflang(one, {"en": {"a.html": html}})
        g.add_hreflang(two, {"en": {"a.html": html}, "ko": {}})
        self.assertEqual(one, two)
        self.assertNotIn('hreflang="ko"', one["a.html"])


@unittest.skipUnless(KO.is_dir(), "ko/exam not generated")
class PagesTest(unittest.TestCase):
    def pages(self):
        return sorted(KO.glob("*.html"))

    def test_same_pages_as_english(self):
        self.assertEqual({p.name for p in KO.iterdir()}, {p.name for p in EN.iterdir()})

    def test_korean_head(self):
        for path in self.pages():
            html = read(path)
            self.assertIn('<html lang="ko"', html, path.name)
            self.assertIn('og:locale" content="ko_KR"', html, path.name)
            self.assertIn(f'<link rel="canonical" href="{DOMAIN}/ko{route(path.name)}"', html, path.name)
            self.assertIn('"inLanguage":"ko"', html, path.name)
            self.assertIn('"name":"Dr. Yi-Jia Chen"', html, path.name)
            self.assertIn('"audienceType":"피부과 전공의"', html, path.name)

    def test_pending_pages_are_noindex_without_a_cluster(self):
        for path in self.pages():
            html = read(path)
            if g.PENDING_MARK in html:
                self.assertTrue(noindex(html), path.name)
            if noindex(html):
                self.assertNotIn("hreflang", html, path.name)
                for twin in (ZH / path.name, EN / path.name):
                    self.assertNotIn('hreflang="ko"', read(twin), twin)

    def test_indexable_pages_carry_the_full_cluster_and_their_twins_list_them(self):
        indexable = [p for p in self.pages() if not noindex(read(p))]
        self.assertTrue(indexable)
        for path in indexable:
            r = route(path.name)
            want = [("x-default", DOMAIN + r), ("zh-Hant", DOMAIN + r), ("zh-Hant-TW", DOMAIN + r),
                    ("en", DOMAIN + "/en" + r), ("ko", DOMAIN + "/ko" + r)]
            if (ZH.parent / "ja/exam" / path.name).exists():      # published Japanese twin (D-30)
                want.append(("ja", DOMAIN + "/ja" + r))
            for page in (path, ZH / path.name, EN / path.name):
                got = [(lang, href) for lang, href in HREFLANG.findall(read(page)) if lang != "zh-Hans"]
                self.assertEqual(got, want, page)

    def test_indexable_pages_show_no_chinese(self):
        keep = re.compile(r'\sdata-(?:zh|en)(?:-[a-z-]+)?="[^"]*"|<!--.*?-->|<option value="zh">中文</option>'
                          r"|<span lang=\"zh-Hant\">[^<]*</span>|'Noto (?:Serif|Sans) TC'", re.S)
        for path in self.pages():
            html = read(path)
            if noindex(html):
                continue
            body = keep.sub("", html)
            self.assertEqual(HAN.findall(body)[:20], [], path.name)
            self.assertTrue(HANGUL.search(body), path.name)

    def test_exam_links_stay_in_the_korean_section(self):
        for path in self.pages():
            html = read(path)
            self.assertEqual(re.findall(r'href="/(?:en/)?exam\b[^"]*"', html), [], path.name)


class SitemapTest(unittest.TestCase):
    """_gen_feeds lists a Korean URL (and the ko alternate) only for an indexable ko page."""

    def test_ko_route_for_follows_the_korean_page_robots(self):
        import tempfile
        from unittest.mock import patch
        import _gen_feeds as feeds
        with tempfile.TemporaryDirectory(prefix="ko-sitemap-") as folder:
            root = Path(folder)
            (root / "ko/exam").mkdir(parents=True)
            (root / "ko/exam/index.html").write_text(
                '<meta name="robots" content="index,follow" />', encoding="utf-8")
            (root / "ko/exam/fitz-1.html").write_text(
                '<meta name="robots" content="noindex,follow" />', encoding="utf-8")
            (root / "ko/exam/year-101.html").write_text("<title>x</title>", encoding="utf-8")
            with patch.object(feeds, "ROOT", root):
                self.assertEqual(feeds.ko_route_for("/exam"), "/ko/exam")
                self.assertEqual(feeds.ko_route_for("/exam/year-101"), "/ko/exam/year-101")
                self.assertIsNone(feeds.ko_route_for("/exam/fitz-1"))
                self.assertIsNone(feeds.ko_route_for("/exam/fitz-2"))
                self.assertIsNone(feeds.ko_route_for("/blog/acne-overview"))
                self.assertIsNone(feeds.ko_route_for("/"))


if __name__ == "__main__":
    unittest.main()
