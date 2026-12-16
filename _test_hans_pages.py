"""Tests for the zh-Hans mirror generator and routes (DECISIONS D-24)."""
from __future__ import annotations

import json
import re
import unittest

import _gen_hans_pages as gen
from _hans_routes import (HANS_DIR, ROOT, has_hans_mirror, hans_file_for, hans_route_for,
                          mirrored_routes, source_files, unpublished_slugs, zh_route_for_file)


class RouteTests(unittest.TestCase):
    def test_route_mapping(self) -> None:
        self.assertEqual(hans_route_for('/'), '/zh-hans')
        self.assertEqual(hans_route_for('/blog/psoriasis-overview'), '/zh-hans/blog/psoriasis-overview')
        self.assertEqual(hans_file_for('/'), ROOT / HANS_DIR / 'index.html')
        self.assertEqual(hans_file_for('/blog'), ROOT / HANS_DIR / 'blog' / 'index.html')
        self.assertEqual(hans_file_for('/exam'), ROOT / HANS_DIR / 'exam' / 'index.html')
        self.assertEqual(hans_file_for('/exam/fitz-28'), ROOT / HANS_DIR / 'exam' / 'fitz-28.html')

    def test_mirror_excludes_private_and_unpublished_pages(self) -> None:
        routes = mirrored_routes()
        for private in ('/admin', '/dashboard', '/notes', '/404', '/offline', '/reset-sw'):
            self.assertNotIn(private, routes)
        for slug in unpublished_slugs():
            self.assertNotIn('/blog/' + slug, routes)
        self.assertFalse(any(route.startswith(('/en', '/ko', '/ja')) for route in routes))
        # The whole board-exam section is mirrored (D-31).
        for route in ('/exam', '/exam/practice', '/exam/fitz-28', '/exam/concepts'):
            self.assertIn(route, routes)
        self.assertTrue(has_hans_mirror('/'))

    def test_every_source_has_a_generated_page(self) -> None:
        for path in source_files():
            route = zh_route_for_file(path)
            self.assertTrue(hans_file_for(route).is_file(), route)


class FinishPageTests(unittest.TestCase):
    PAGE = (
        '<!DOCTYPE html><html lang="zh-Hant-TW"><head>'
        '<script id="dn-lang-pref">(function(){})();</script>'
        '<script defer src="/assets/inline/font-loader.js"></script>'
        '<link rel="canonical" href="https://chendermatologist.com/blog/psoriasis-overview" />'
        '<meta property="og:url" content="https://chendermatologist.com/blog/psoriasis-overview">'
        '<meta property="og:locale" content="zh_TW">'
        '<link rel="alternate" hreflang="zh-Hant" href="https://chendermatologist.com/blog/psoriasis-overview" />'
        '<script type="application/ld+json">{"@id":"https://chendermatologist.com/blog/psoriasis-overview#article",'
        '"author":{"@id":"https://chendermatologist.com/about#physician"},'
        '"isPartOf":{"@id":"https://chendermatologist.com/#website"},"inLanguage":"zh-Hant-TW"}</script>'
        '</head><body><select id="langToggle" class="lang-select"><option value="zh">中文</option><option value="en">EN</option></select>'
        '<main id="main-content"><a href="/blog/psoriasis-overview#faq">a</a>'
        '<a href="/exam/ch1">exam</a><a href="https://example.com/">ext</a></main>'
        '<script src="/blog/blog-shared.min.js?v=202601010000" defer></script>'
        '<script src="/assets/inline/dn-init.js?v=202601010000" defer></script></body></html>'
    )

    def setUp(self) -> None:
        self.out = gen.finish_page(self.PAGE, '/blog/psoriasis-overview')

    def test_language_and_canonical(self) -> None:
        self.assertIn('<html lang="zh-Hans"', self.out)
        self.assertIn('<link rel="canonical" href="https://chendermatologist.com/zh-hans/blog/psoriasis-overview" />', self.out)
        self.assertIn('content="https://chendermatologist.com/zh-hans/blog/psoriasis-overview"', self.out)
        self.assertIn('content="zh_CN"', self.out)
        # hreflang declarations keep pointing at the zh-Hant original.
        self.assertIn('hreflang="zh-Hant" href="https://chendermatologist.com/blog/psoriasis-overview"', self.out)

    def test_jsonld_keeps_global_entities_shared(self) -> None:
        self.assertIn('"https://chendermatologist.com/zh-hans/blog/psoriasis-overview#article"', self.out)
        self.assertIn('"https://chendermatologist.com/about#physician"', self.out)
        self.assertIn('"https://chendermatologist.com/#website"', self.out)
        self.assertIn('"inLanguage":"zh-Hans"', self.out)

    def test_links_notice_and_toggle(self) -> None:
        self.assertIn('href="/zh-hans/blog/psoriasis-overview#faq"', self.out)
        self.assertIn('href="/exam/ch1"', self.out)
        self.assertIn('href="https://example.com/"', self.out)
        self.assertIn('<option value="hans" selected>简体</option>', self.out)
        self.assertIn('id="dn-hans-notice-hant" href="/blog/psoriasis-overview" lang="zh-Hant"', self.out)
        self.assertEqual(self.out.count('id="dn-hans-notice"'), 1)

    def test_language_bundle_follows_the_shared_runtime(self) -> None:
        # blog-lang.js runs before DN.initBlog (dn-init.js), with the same
        # asset version; the menu waits for it, disabled.
        self.assertIn('<script src="/blog/blog-shared.min.js?v=202601010000" defer></script>'
                      '<script src="/blog/blog-lang.min.js?v=202601010000" defer></script>'
                      '<script src="/assets/inline/dn-init.js', self.out)
        self.assertIn('<select id="langToggle" disabled class="lang-select">', self.out)
        bare = gen.finish_page(self.PAGE.replace('/blog/blog-shared.min.js', '/blog/other.js'), '/blog/psoriasis-overview')
        self.assertNotIn('blog-lang', bare)
        self.assertNotIn('disabled', bare)

    def test_watch_script_runs_before_every_page_script(self) -> None:
        first = re.search(r'<script\b[^>]*\bsrc="([^"]+)"', self.out)
        self.assertEqual(first.group(1), '/assets/hans/hans-watch.js')
        self.assertEqual(self.out.count('hans-watch.js'), 1)
        with self.assertRaises(SystemExit):
            gen.finish_page(self.PAGE.replace('id="dn-lang-pref"', 'id="other"'), '/blog/psoriasis-overview')


class ConvertDocumentTests(unittest.TestCase):
    def test_scripts_urls_and_comments_are_untouched(self) -> None:
        conv = gen.Collector()
        src = ('<!-- 乾癬 --><p title="乾癬">乾癬</p><a href="/乾癬">x</a>'
               '<script>var a="乾癬";</script><script type="application/ld+json">{"name":"乾癬"}</script>')
        gen.convert_document(src, conv)
        self.assertEqual(conv.pending, {'full': {'乾癬'}, 'script': set()})
        conv.table = {'full': {'乾癬': '银屑病'}, 'script': {}}
        out = gen.convert_document(src, conv)
        self.assertEqual(out, '<!-- 乾癬 --><p title="银屑病">银屑病</p><a href="/乾癬">x</a>'
                              '<script>var a="乾癬";</script><script type="application/ld+json">{"name":"银屑病"}</script>')


class RuntimeRouteTests(unittest.TestCase):
    """blog-lang.js hansPathFor() must agree with the generated mirror."""

    def setUp(self) -> None:
        js = (ROOT / 'blog' / 'blog-lang.js').read_text(encoding='utf-8')
        m = re.search(r'DN.hansPathFor = function[\s\S]*?if \(!/(.+?)/\.test\(clean\)\)', js)
        self.assertIsNotNone(m, 'hansPathFor route pattern not found')
        self.pattern = re.compile(m.group(1).replace(r'\/', '/'))

    def test_every_mirrored_route_is_recognized(self) -> None:
        for route in mirrored_routes():
            self.assertTrue(self.pattern.match(route), route)

    def test_unmirrored_sections_are_not_rewritten(self) -> None:
        for route in ('/exam/exam-data.json', '/notes', '/dashboard', '/admin', '/en', '/en/blog/acne-overview', '/404'):
            self.assertIsNone(self.pattern.match(route), route)


class CitationScriptOnlyTests(unittest.TestCase):
    def test_reference_list_and_citation_jsonld_skip_the_term_table(self) -> None:
        conv = gen.Collector()
        src = ('<p>乾癬</p><ol class="references"><li>乾癬共識<ol><li>乾癬</li></ol></li></ol><p>乾癬治療</p>'
               '<script type="application/ld+json">{"@graph":[{"@type":"ScholarlyArticle","name":"乾癬共識"},'
               '{"@type":"MedicalCondition","name":"乾癬治療"}]}</script>')
        gen.convert_document(src, conv)
        self.assertEqual(conv.pending, {'full': {'乾癬', '乾癬治療'}, 'script': {'乾癬共識', '乾癬'}})
        conv.table = {'full': {'乾癬': 'F1', '乾癬治療': 'F2'}, 'script': {'乾癬共識': 'S1', '乾癬': 'S2'}}
        out = gen.convert_document(src, conv)
        self.assertEqual(out, '<p>F1</p><ol data-hans-script class="references"><li>S1<ol><li>S2</li></ol></li></ol><p>F2</p>'
                              '<script type="application/ld+json">{"@graph":[{"@type":"ScholarlyArticle","name":"S1"},'
                              '{"@type":"MedicalCondition","name":"F2"}]}</script>')


    def test_exam_sources_are_cited_titles_and_row_filters_hold_both_scripts(self) -> None:
        conv = gen.Collector()
        src = '<ul class="ex-sources"><li>乾癬</li></ul><ul><li>乾癬</li></ul><table><tr data-s="psoriasis 乾癬"></tr></table>'
        gen.convert_document(src, conv)
        self.assertEqual(conv.pending, {'full': {'乾癬', 'psoriasis 乾癬'}, 'script': {'乾癬'}})
        conv.table = {'full': {'乾癬': 'F', 'psoriasis 乾癬': 'psoriasis 银屑病'}, 'script': {'乾癬': 'S'}}
        self.assertEqual(gen.convert_document(src, conv),
                         '<ul data-hans-script class="ex-sources"><li>S</li></ul><ul><li>F</li></ul>'
                         '<table><tr data-s="psoriasis 乾癬 psoriasis 银屑病"></tr></table>')


class ExamMirrorTests(unittest.TestCase):
    def test_header_search_index_is_simplified(self) -> None:
        source = json.loads((ROOT / 'exam' / 'nav-search.json').read_text(encoding='utf-8'))
        mirror = json.loads((ROOT / HANS_DIR / 'exam' / 'nav-search.json').read_text(encoding='utf-8'))
        self.assertEqual([row[0] for row in mirror], [row[0] for row in source])
        text = json.dumps([[*row[:3], *row[4:]] for row in mirror], ensure_ascii=False)
        self.assertIn('银屑病', text)
        self.assertNotIn('乾癬', text)
        # Aliases are matched, never shown: both scripts, so a Traditional query still finds the chapter.
        for old, new in zip(source, mirror):
            self.assertLessEqual(set(old[3]) | set(filter(None, old[4:5])), set(new[3]), old[0])
        psoriasis = next(row for row in mirror if row[0] == 28)
        self.assertLessEqual({'乾癬', '牛皮癬', '银屑病'}, set(psoriasis[3]))

    def test_search_labels_match_the_converted_hub(self) -> None:
        script = (ROOT / 'blog' / 'blog-search.js').read_text(encoding='utf-8')
        hub = re.search(r"hans: \{ base: '/zh-hans/exam', hub: '([^']+)'", script).group(1)
        self.assertIn(hub, (ROOT / HANS_DIR / 'exam' / 'index.html').read_text(encoding='utf-8'))


class SharedEntityTests(unittest.TestCase):
    def test_person_and_site_entities_keep_their_zh_hant_strings(self) -> None:
        conv = gen.Collector()
        src = ('<script type="application/ld+json">{"@graph":['
               '{"@type":"Physician","@id":"https://chendermatologist.com/about#physician","name":"陳翊嘉 醫師"},'
               '{"@type":"WebSite","@id":"https://chendermatologist.com/#website","name":"皮膚科衛教筆記"},'
               '{"@type":"MedicalWebPage","name":"乾癬"}]}</script>')
        gen.convert_document(src, conv)
        self.assertEqual(conv.pending, {'full': {'乾癬'}, 'script': set()})
        conv.table = {'full': {'乾癬': '银屑病'}, 'script': {}}
        out = gen.convert_document(src, conv)
        self.assertIn('"name":"陳翊嘉 醫師"', out)
        self.assertIn('"name":"皮膚科衛教筆記"', out)
        self.assertIn('"name":"银屑病"', out)


class ClientNoticeTests(unittest.TestCase):
    def test_client_view_notice_matches_generated_notice(self):
        # The in-place Simplified view of a page without a mirror inserts the same notice (D-24).
        text = re.search(r'">([^<]+)<a id="dn-hans-notice-hant"', gen.NOTICE).group(1)
        source = (ROOT / 'blog' / 'blog-lang.js').read_text(encoding='utf-8')
        self.assertIn("var HANS_NOTICE = '" + text + "';", source)


class GeneratedOutputTests(unittest.TestCase):
    def test_generated_pages_are_marked_simplified(self) -> None:
        pages = sorted((ROOT / HANS_DIR).rglob('*.html'))
        self.assertTrue(pages)
        for page in pages:
            text = page.read_text(encoding='utf-8')
            self.assertRegex(text, r'<html lang="zh-Hans"', page.name)
            self.assertEqual(len(re.findall(r'<link rel="canonical"', text)), 1, page.name)
            self.assertIn('id="dn-hans-notice"', text, page.name)
            first = re.search(r'<script\b[^>]*\bsrc="([^"]+)"', text)
            self.assertEqual(first.group(1), '/assets/hans/hans-watch.js', page.name)
            shared = re.search(r'<script src="/blog/blog-shared\.min\.js\?v=(\d+)" defer></script>', text)
            if shared:
                lang = f'<script src="/blog/blog-lang.min.js?v={shared.group(1)}" defer></script>'
                self.assertTrue(text.startswith(lang, shared.end()), page.name)


if __name__ == '__main__':
    unittest.main()
