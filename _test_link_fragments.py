import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import _check_internal_links as links
import _normalize_tools_schema as tools_schema
import _check_en_internal_links as en_links
import _check_supply_chain as supply
import _normalize_mentions as mentions
from _normalize_css_links import normalize_font_loading, normalize_file as normalize_css_file
from _gen_search_index import extract as search_extract
from _normalize_heading_structure import normalize_content_headings
from _gen_en_pages import extract_faqs, transform as transform_english
from _normalize_reading_shell import normalize as reading_shell, BLOCK as reading_shell_block
import _normalize_glossary_schema as glossary_schema
import _check_bilingual_attrs as bilingual


class FragmentTests(unittest.TestCase):
    def test_english_audit_resolves_clean_directory_and_explicit_html_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for rel in ('index.html', 'blog/index.html', 'blog/example.html', 'about.html',
                        'en/index.html', 'en/blog/index.html', 'en/blog/example.html', 'en/about.html',
                        'admin.html', 'private/index.html'):
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text('<h1 id="article">Fixture</h1>', encoding='utf8')
            with patch.object(en_links, 'ROOT', root), patch.object(en_links, 'EN_ROOT', root / 'en'):
                for route, expected in [('/blog', 'blog/index.html'),
                                        ('/blog?x=1#article', 'blog/index.html'),
                                        ('/blog/', 'blog/index.html'),
                                        ('/blog/index.html', 'blog/index.html'),
                                        ('/blog/example.html', 'blog/example.html'),
                                        ('/about', 'about.html')]:
                    with self.subTest(route=route):
                        self.assertEqual(en_links.local_html_for_path(route), root / expected)
                        self.assertTrue(en_links.en_mirror_expected(route))
                self.assertFalse(en_links.en_mirror_expected('/admin'))
                self.assertFalse(en_links.en_mirror_expected('/private'))
                self.assertIsNone(en_links.local_html_for_path('/missing.html'))

                with patch.object(links, 'ROOT', root), \
                        patch.object(links, 'calculator_anchors', return_value={}):
                    for href, expected in [('/blog', 1), ('/blog?x=1#article', 1),
                                           ('/blog/index.html', 1), ('/blog/example.html', 1),
                                           ('/en/blog', 0), ('/en/blog/example', 0), ('/admin', 0)]:
                        with self.subTest(href=href), contextlib.redirect_stdout(io.StringIO()):
                            (root / 'en/about.html').write_text(f'<a href="{href}">Fixture</a>', encoding='utf8')
                            self.assertEqual(en_links.main(), expected)

    def test_chinese_return_control_is_bound_to_its_source_page(self):
        for rel, href in [('en/index.html', '/'), ('en/blog/index.html', '/blog'),
                          ('en/blog/example.html', '/blog/example'), ('en/tools.html', '/tools')]:
            with self.subTest(rel=rel):
                parser = en_links.PageLinks()
                parser.feed(f'<a id="dn-en-banner-zh" href="{href}">Chinese</a>')
                self.assertEqual(en_links.chinese_return_errors(parser, rel), [])

    def test_chinese_return_control_rejects_other_pages_queries_and_schemes(self):
        for href in ['/tools', '/blog/example?x=1', '/blog/example#x',
                     'https://other.test/blog/example', '//other.test', 'javascript:alert(1)', '#', '']:
            with self.subTest(href=href):
                parser = en_links.PageLinks()
                parser.feed(f'<a id="dn-en-banner-zh" href="{href}">Chinese</a>')
                self.assertTrue(en_links.chinese_return_errors(parser, 'en/blog/example.html'))

    def test_chinese_return_control_is_unique_and_other_links_remain_audited(self):
        parser = en_links.PageLinks()
        parser.feed('<a id="dn-en-banner-zh" href="/tools">Chinese</a>' * 2)
        self.assertTrue(en_links.chinese_return_errors(parser, 'en/tools.html'))
        self.assertTrue(en_links.should_check('/blog/example'))
        self.assertFalse(en_links.should_check('/en/blog/example'))

    def test_glossary_mirror_keeps_canonical_identity_after_translation(self):
        zh = '<div class="gloss-card" id="term-old" data-note="id=keep"><div class="gloss-term">蕈狀肉芽腫</div><div class="gloss-en">蕈狀肉芽腫</div></div>'
        en = zh.replace('蕈狀肉芽腫', 'Mycosis fungoides')
        cards = glossary_schema.find_cards(zh)
        slugs = glossary_schema.card_slugs(cards)
        en_cards = glossary_schema.find_cards(en)
        terms = glossary_schema.build_terms(en_cards, 'en', slugs)
        result = glossary_schema.inject_card_ids(en, en_cards, 'en', slugs)
        self.assertEqual(terms[0]['@id'], 'https://chendermatologist.com/glossary#term-蕈狀肉芽腫')
        self.assertIn('id="term-蕈狀肉芽腫"', result)
        self.assertIn('data-note="id=keep"', result)
        self.assertEqual(glossary_schema.inject_card_ids(result, en_cards, 'en', slugs), result)
        with self.assertRaises(ValueError):
            glossary_schema.build_terms(en_cards, 'en', [])

    def test_glossary_identity_audit_catches_same_count_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'en').mkdir()
            for rel in ('glossary.html', 'en/glossary.html'):
                src = (Path(__file__).parent / rel).read_text(encoding='utf-8')
                (root / rel).write_text(src, encoding='utf-8')
            with patch.object(bilingual, 'ROOT', root):
                self.assertEqual(bilingual.check_glossary_parity(), [])
                page = root / 'en/glossary.html'
                src = page.read_text(encoding='utf-8')
                term = mentions.load_glossary_terms(page)[0]['@id']
                page.write_text(src.replace(term, term + '-broken'), encoding='utf-8')
                self.assertTrue(bilingual.check_glossary_parity())

    def test_reading_shell_preserves_content_and_is_idempotent(self):
        source = '<main><h1>Title</h1><article><div id="proseZh"><h2 id="one">First &amp; second</h2><p>Approved clinical text.</p><h2 id="two">Two</h2><h2 id="three">Three</h2></div></article></main>'
        result = reading_shell(source)
        self.assertEqual(reading_shell_block.sub('', result), source)
        self.assertEqual(reading_shell(result), result)
        self.assertEqual(result.count('id="dn-inline-toc"'), 1)
        self.assertIn('href="#one"', result)
        self.assertIn('First &amp; second</a>', result)
        self.assertEqual(extract_faqs(result), [])
        english = reading_shell(result, True)
        self.assertNotIn('Cover and reading information', english)
        self.assertIn('id="dn-secondary-meta"', english)
        self.assertIn('In this article', english)

    def test_reading_shell_keeps_existing_patient_metadata_and_article_h1(self):
        source = '<details id="dn-secondary-meta">Existing</details><article><h1>Title</h1><div id="proseZh">' + ''.join(f'<h2 id="h{i}">Heading {i}</h2>' for i in range(3)) + '</div></article>'
        result = reading_shell(source)
        self.assertEqual(result.count('id="dn-secondary-meta"'), 1)
        self.assertLess(result.index('</h1>'), result.index('id="dn-inline-toc"'))
        self.assertEqual(reading_shell_block.sub('', result), source)

    def test_reading_shell_uses_only_the_active_language_prose(self):
        zh = '<div id="proseZh">' + ''.join(f'<h2 id="zh{i}">中文 {i}</h2>' for i in range(3)) + '</div>'
        en = '<div id="proseEn">' + ''.join(f'<h2 id="en{i}">English {i}</h2>' for i in range(3)) + '</div>'
        source = '<article>' + zh + en + '</article>'
        result = reading_shell(source)
        self.assertIn('href="#zh0"', result)
        self.assertNotIn('href="#en0"', result)
        english = reading_shell('<article>' + en + '</article>', True)
        self.assertIn('href="#en0"', english)
        self.assertEqual(reading_shell(english, True), english)

    def test_standalone_english_transform_rebuilds_copied_navigation(self):
        # These published templates use separately authored EN prose with
        # different IDs; standalone mirror generation must not retain ZH TOCs.
        for slug in ('psoriasis-overview', 'rosacea-myths', 'epidermoid-cyst'):
            with self.subTest(slug=slug):
                source = (Path(__file__).parent / 'blog' / (slug + '.html')).read_text(encoding='utf-8')
                result = transform_english(source, '/blog/' + slug, '/en/blog/' + slug, 'blog/' + slug + '.html')
                parser = links.LinkParser()
                parser.feed(result)
                ids = {value for _, value in links.ID_RE.findall(result)}
                for href in parser.links:
                    if href.startswith('#') and len(href) > 1:
                        self.assertIn(href[1:], ids)

    def test_english_faq_ignores_reading_disclosures_but_keeps_real_questions(self):
        source = '''<details class="dn-article-details"><summary>Article background</summary>
            <p>Background, cover and reading information.</p></details>
            <details id='dn-reading-settings'><summary>Reading settings</summary>
            <p>Choose a comfortable text size.</p></details>
            <details class="faq"><summary>Where can I find references?</summary>
            <p>References are listed at the end of this article.</p></details>'''
        faqs = extract_faqs(source)
        self.assertEqual(len(faqs), 1)
        self.assertEqual(faqs[0]['name'], 'Where can I find references?')
        self.assertEqual(faqs[0]['acceptedAnswer']['text'],
                         'References are listed at the end of this article.')

    def test_article_missing_shared_stylesheet_is_repaired_once(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'article.html'
            p.write_text('<head></head><body><h1>Title</h1><article>Body</article></body>', encoding='utf-8')
            self.assertTrue(normalize_css_file(str(p)))
            result = p.read_text(encoding='utf-8')
            self.assertEqual(result.count('id="dn-below-fold-css"'), 1)
            self.assertFalse(normalize_css_file(str(p)))

    def test_article_title_has_stable_shared_style(self):
        source = '<main><h1 class="text-[28px]">Title</h1><article><p>Body</p></article></main>'
        result = normalize_content_headings(source)
        self.assertIn('text-[28px] dn-article-title', result)
        self.assertEqual(normalize_content_headings(result), result)
        non_article = '<h1>Home</h1><script>const example = "<article>";</script>'
        self.assertEqual(normalize_content_headings(non_article), non_article)

    def test_search_extraction_recovers_after_hidden_void_elements(self):
        source = ('<head><noscript><link rel="stylesheet" href="/fonts.css"></noscript></head>'
                  '<body><h1>Visible title</h1><div hidden><img src="hidden.png"><p>Hidden text</p></div>'
                  '<p>This visible paragraph must still be available to the search index.</p></body>')
        result = search_extract(source)
        self.assertEqual(result['title'], 'Visible title')
        self.assertEqual(result['snippet'], 'This visible paragraph must still be available to the search index.')

    def test_font_loading_is_nonblocking_and_idempotent(self):
        source = '<head><link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono&amp;display=optional" rel="stylesheet"></head><body>Text</body>'
        result = normalize_font_loading(source)
        self.assertEqual(normalize_font_loading(result), result)
        self.assertIn('media="print"', result)
        self.assertIn('<noscript><link rel="stylesheet"', result)
        self.assertEqual(result.count('font-loader.js?'), 1)
        self.assertNotIn('onload=', result)
        self.assertTrue(result.endswith('<body>Text</body>'))

    def test_text_uses_the_fonts_already_on_the_device(self):
        source = '<head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&amp;family=Noto+Sans+TC:wght@400;500&amp;family=Noto+Serif+TC:wght@600;700&amp;display=optional"></head>'
        result = normalize_font_loading(source)
        self.assertNotIn('fonts.googleapis.com', result)
        self.assertEqual(result.count('font-loader.js?'), 1)
        self.assertEqual(normalize_font_loading(result), result)

    def test_font_loader_stays_stable_when_other_generators_append_head_entries(self):
        source = '<head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter"></head>'
        result = normalize_font_loading(source)
        appended = result.replace('</head>', '<script defer src="/assets/web-vitals.iife.js"></script><style id="dn-nav-critical">nav{display:flex}</style></head>')
        self.assertEqual(normalize_font_loading(appended), appended)

    def test_a_removed_stylesheet_leaves_only_the_place_for_the_heading_font(self):
        source = '<head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC"></head>'
        result = normalize_font_loading(source)
        self.assertRegex(result, r'^<head><script defer src="/assets/inline/font-loader\.js\?v=\d+"></script></head>$')
        self.assertEqual(normalize_font_loading(result), result)
        self.assertEqual(normalize_font_loading('<head></head>'), '<head></head>')

    def test_language_links_with_markup_in_attributes(self):
        parser = en_links.PageLinks()
        parser.feed('<a data-en="<strong>Open</strong>" href="/tools?a=1&amp;b=2">Open</a>')
        self.assertEqual(parser.hrefs, ['/tools?a=1&b=2'])

    def test_supply_chain_urls_survive_comment_stripping(self):
        floating = '@' + 'latest'
        for suffix, marker in (('.py', '#'), ('.mjs', '//'), ('.ps1', '#')):
            source = f'{marker} pkg{floating}\nurl = "https://esm.sh/pkg{floating}#fragment" {marker} note\n'
            scrubbed = supply.strip_line_comments(source, suffix)
            self.assertEqual(len(supply.LATEST_SPEC_RE.findall(scrubbed)), 1)
            self.assertEqual(len(source), len(scrubbed))
            self.assertEqual(source.count('\n'), scrubbed.count('\n'))

    def test_mention_ties_follow_first_body_occurrence(self):
        index = [{'@id': '#term-later', 'name': 'Later', 'tokens': [('後', 'literal')]},
                 {'@id': '#term-earlier', 'name': 'Earlier', 'tokens': [('先', 'literal')]}]
        result = mentions.derive_mentions('先，後', index, '', max_mentions=1)
        self.assertEqual(result[0]['@id'], '#term-earlier')

    def test_english_tool_schema_keeps_calculator_fragment_on_english_url(self):
        # DECISIONS D-26: /en is indexed on its own, so the English tool's url stays
        # on the English article (with its calculator fragment); the @id is shared.
        source = '<article class="tool-block" id="scorad"><h2>SCORAD</h2><a href="/en/blog/atopic-dermatitis-overview#dn-scorad">Open</a></article>'
        tool = tools_schema.parse_tools(source)[0]
        app = tools_schema.build_app(tool, 'en')
        self.assertEqual(app['url'], 'https://chendermatologist.com/en/blog/atopic-dermatitis-overview#dn-scorad')
        self.assertEqual(app['@id'], 'https://chendermatologist.com/tools#tool-scorad')
        self.assertEqual(app['inLanguage'], 'en')

    def check(self, href):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'index.html').write_text(f'<main id="real"><a href="{href}">link</a></main>', encoding='utf-8')
            (root / 'target.html').write_text('<h2 id="段落">Title</h2>', encoding='utf-8')
            with patch.object(links, 'ROOT', root), patch.object(links, 'MIN_LINKS_RESOLVED', 0), \
                    patch.object(links, 'calculator_anchors', return_value={}), contextlib.redirect_stdout(io.StringIO()):
                return links.main()

    def test_same_page_missing_fragment_is_rejected(self):
        self.assertEqual(self.check('#missing'), 1)
        self.assertEqual(self.check('#real'), 0)

    def test_cross_page_fragment_including_query_and_encoding(self):
        self.assertEqual(self.check('/target?mode=read#missing'), 1)
        self.assertEqual(self.check('/target?mode=read#%E6%AE%B5%E8%90%BD'), 0)

    def test_attribute_payload_is_not_a_real_anchor(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'target.html'
            target.write_text('<div data-en=\'<span id="phantom">text</span>\'></div><meta name="fake">', encoding='utf-8')
            self.assertNotIn('phantom', links.anchors_for(target, {}))
            self.assertNotIn('fake', links.anchors_for(target, {}))

    def test_courtesy_mirror_fallback_requires_real_source_section(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'en').mkdir()
            (root / 'target.html').write_text('<h2 id="detail">Detail</h2>', encoding='utf-8')
            (root / 'en/target.html').write_text('<h2 id="overview">Overview</h2>', encoding='utf-8')
            with patch.object(links, 'ROOT', root):
                self.assertTrue(links.needs_zh_fragment('/target#detail', {}, {}))
                self.assertFalse(links.needs_zh_fragment('/target#missing', {}, {}))
                (root / 'en/target.html').write_text('<h2 id="detail">Detail</h2>', encoding='utf-8')
                self.assertFalse(links.needs_zh_fragment('/target#detail', {}, {}))


if __name__ == '__main__':
    unittest.main()
