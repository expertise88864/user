"""Regression tests for raw-HTML article discovery and draft boundaries."""
import tempfile
import json
import re
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from _sync_hub_catalog import (ROOT, CardList, article_pictures, category_chips_by_slug, load_catalog, load_overrides,
                               load_topics, public_catalog, render_topic_index,
                               render_card, set_article_picture, sync_card, sync_source)


class HubCatalogTests(unittest.TestCase):
    def setUp(self):
        self.first = dict(slug="first", title="原有文章", title_en="Reader's guide", cat="rx", date="2026-05-01")
        self.second = dict(slug="second", title="新增文章", title_en='A & B "guide"', cat="myth", date="2026-05-02")

    def test_catalog_reader_does_not_run_inherited_node_preloads(self):
        with tempfile.TemporaryDirectory(prefix='catalog-node-boundary-') as temporary:
            root = Path(temporary)
            (root / 'blog').mkdir()
            (root / 'blog/blog-shared.js').write_text(
                'DN.ARTICLES = ' + json.dumps([self.first]) + ';', encoding='utf8')
            marker = root / 'preload-executed.txt'
            preload = root / 'preload.cjs'
            preload.write_text("require('node:fs').writeFileSync(" + json.dumps(str(marker)) +
                               ", 'Harmless test marker');", encoding='utf8')
            options = '--require ' + json.dumps(str(preload))
            with patch.dict(os.environ, {'NODE_OPTIONS': options, 'NODE_PATH': str(root)}):
                self.assertEqual(load_catalog(root), [self.first])
                self.assertEqual(os.environ['NODE_OPTIONS'], options)
                self.assertEqual(os.environ['NODE_PATH'], str(root))
            self.assertFalse(marker.exists())

    def test_catalogue_plain_text_stays_marked_for_language_switches(self):
        from html.parser import HTMLParser
        payload = '<img src="x" onerror="window.__cardInjected=1"> & "quoted"'
        item = dict(self.first, title_en=payload, tag='Fixture tag', tag_en=payload)
        class Fields(HTMLParser):
            def __init__(self, source):
                super().__init__(); self.fields = []; self.images = 0; self.feed(source)
            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == 'img': self.images += 1
                if tag == 'h2' or attributes.get('class') == 'chip tag':
                    self.fields.append(attributes)
        for language in ('zh', 'en'):
            original = render_card(item)
            card = sync_card(original, item, {}, language)
            parsed = Fields(card)
            self.assertEqual(parsed.images, 0)
            self.assertEqual(len(parsed.fields), 2)
            self.assertTrue(all('data-dn-text-only' in field and field['data-en'] == payload for field in parsed.fields))
            self.assertEqual(sync_card(card, item, {}, language), card)
        self.assertIn('data-dn-text-only=""', render_card(item))

    def test_missing_card_is_static_and_existing_markup_is_preserved(self):
        card = render_card(self.first).replace('<div class="al-body">', '<div class="al-body"><span>Artwork</span>')
        source = '<header>Keep</header>\r\n<div id="list">\r\n' + card + '\r\n<!--keep-->\r\n</div><footer>Keep</footer>'
        result = sync_source(source, "list", [self.first, self.second])
        parsed = CardList(result, "list")
        self.assertEqual([c[0] for c in parsed.cards], ["first", "second"])
        self.assertIn(card, result)
        self.assertEqual(source.count("\r\n"), result.count("\r\n"))
        self.assertIn('<!--keep-->', result)
        self.assertEqual(result, sync_source(result, "list", [self.first, self.second]))

    def test_duplicates_and_drafts_are_removed_without_touching_other_links(self):
        first = render_card(self.first)
        draft = render_card(dict(self.second, slug="draft"))
        source = '<a href="/blog/draft">Outside</a><div id="list">' + first + first + draft + '</div>'
        result = sync_source(source, "list", [self.first])
        self.assertEqual([c[0] for c in CardList(result, "list").cards], ["first"])
        self.assertTrue(result.startswith('<a href="/blog/draft">Outside</a>'))

    def test_homepage_emits_newest_first_without_changing_card_markup(self):
        third = dict(self.second, slug='third')
        cards = [render_card(item) for item in (self.first, self.second, third)]
        source = '<div id="dn-article-list">' + '\r\n'.join(cards) + '</div>'
        articles = [self.first, self.second, third]
        result = sync_source(source, 'dn-article-list', articles)
        self.assertEqual([c[0] for c in CardList(result, 'dn-article-list').cards],
                         ['third', 'second', 'first'])
        for card in cards:
            self.assertIn(card, result)
        self.assertEqual(result.count('\r\n'), source.count('\r\n'))
        self.assertEqual(sync_source(result, 'dn-article-list', articles), result)

    def test_homepage_sorts_visible_dates_before_catalog_or_datetime(self):
        first = render_card(self.first).replace(">2026-05-01</time>", "> <span>2026-05-03</span> </time>")
        second = render_card(self.second)
        source = '<div id="dn-article-list">' + second + first + '</div>'
        result = sync_source(source, 'dn-article-list', [self.first, self.second])
        self.assertEqual([card[0] for card in CardList(result, 'dn-article-list').cards],
                         ['first', 'second'])
        self.assertIn(first, result)
        self.assertIn(second, result)
        self.assertEqual(result, sync_source(result, 'dn-article-list', [self.first, self.second]))

    def test_homepage_uses_catalog_when_visible_date_is_missing(self):
        first = render_card(self.first)
        second = render_card(self.second).replace(
            '<time datetime="2026-05-02">2026-05-02</time>', '')
        source = '<div id="dn-article-list">' + first + second + '</div>'
        result = sync_source(source, 'dn-article-list', [self.first, self.second])
        self.assertEqual([card[0] for card in CardList(result, 'dn-article-list').cards],
                         ['second', 'first'])
        self.assertIn(second, result)

    def test_homepage_initial_limit_follows_config_and_keeps_all_cards(self):
        articles = [dict(self.first, slug=f'card-{i}') for i in range(8)]
        source = ('<html><head><title>Home</title></head><body>'
                  '<section id="dn-hub" data-hub-mode="homepage" data-show-count="5"></section>'
                  '<div id="dn-article-list">' + ''.join(map(render_card, articles)) +
                  '</div><a href="/blog">All articles</a></body></html>')
        result = sync_source(source, 'dn-article-list', articles)
        rule = ('<style data-home-card-limit>#dn-article-list>.article-list-item:nth-of-type(n+6){display:none}'
                'main>section:not(.mag-hero){content-visibility:auto;contain-intrinsic-size:auto 1000px}</style>')
        self.assertIn(rule, result[:result.index('</head>')])
        self.assertEqual(len(CardList(result, 'dn-article-list').cards), 8)
        rest = result.split('<template id="dn-home-card-rest">')[1].split('</template>')[0]
        self.assertEqual(rest.count('class="article-list-item"'), 3)
        self.assertIn('<a href="/blog">All articles</a>', result)
        self.assertEqual(result, sync_source(result, 'dn-article-list', articles))
        changed = result.replace('data-show-count="5"', 'data-show-count="3"')
        changed = sync_source(changed, 'dn-article-list', articles)
        self.assertEqual(changed.count('data-home-card-limit'), 1)
        self.assertIn('nth-of-type(n+4)', changed)
        self.assertNotIn('nth-of-type(n+6)', changed)
        rest = changed.split('<template id="dn-home-card-rest">')[1].split('</template>')[0]
        self.assertEqual(rest.count('class="article-list-item"'), 5)
        # A later author limit above six must not inherit the legacy CSS cap.
        changed = changed.replace('data-show-count="3"', 'data-show-count="7"').replace(
            '</head>', '<style>#dn-article-list > .article-list-item:nth-child(n+7){ display:none; }</style></head>')
        changed = sync_source(changed, 'dn-article-list', articles)
        self.assertNotIn('nth-child(n+7)', changed)
        rest = changed.split('<template id="dn-home-card-rest">')[1].split('</template>')[0]
        self.assertEqual(rest.count('class="article-list-item"'), 1)

    def test_article_index_lists_every_article_once_under_a_topic(self):
        articles = public_catalog(load_catalog(), ROOT)
        topics = load_topics()
        markup = render_topic_index(articles, topics, {})
        self.assertEqual(sorted(re.findall(r'href="/blog/([a-z0-9-]+)"', markup)), sorted(a['slug'] for a in articles))
        first = re.findall(r'<ul><li><a href="/blog/([a-z0-9-]+)">(<small)?', markup)
        self.assertTrue(first[0][1], 'overviews come first')
        nails = markup.split('頭髮指甲</h3>')[1].split('</section>')[0]
        self.assertIn('/blog/toenail-mechanical-disorders', nails, 'nails deformed by shoes are not an infection (D-49)')
        drawn = set(re.findall(r'<symbol id="(\w+)"', (ROOT / 'assets/tiles.svg').read_text(encoding='utf-8')))
        used = set(re.findall(r'#(\w+)"/>', markup)) | set(article_pictures(topics).values())
        self.assertLessEqual(used, drawn)

    def test_english_mirror_drops_chinese_only_blocks_and_refuses_unclear_ones(self):
        from _gen_en_pages import strip_zh_only
        band = '<section class="b" data-dn-zh-only=""><h2>給醫師</h2><a href="/exam">看</a></section>'
        self.assertEqual(strip_zh_only('<p>1</p>' + band + '<section>2</section>'), '<p>1</p><section>2</section>')
        for bad in ('<section data-dn-zh-only=""><section></section></section>', '<div data-dn-zh-only=""></div>'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                strip_zh_only(bad)

    def test_exam_band_states_the_real_counts(self):
        questions = json.loads((ROOT / 'data/exam/questions.json').read_text(encoding='utf-8'))
        years, notes = {q['year'] for q in questions}, len(list((ROOT / 'data/exam/notes').glob('*.frag')))
        text = f'{min(years)}–{max(years)} 年考古題 {len(questions)} 題 · {notes} 章重點整理'
        for page in ('index.html', 'blog/index.html'):
            self.assertIn(text, (ROOT / page).read_text(encoding='utf-8'), page)

    def test_initial_limit_never_applies_to_full_index_or_invalid_home_config(self):
        card = render_card(self.first)
        index = '<head></head><div id="articleList">' + card + '</div>'
        self.assertNotIn('data-home-card-limit', sync_source(index, 'articleList', [self.first]))
        for count in ('0', '-1', '5oops', '5;display:none', ''):
            source = ('<head></head><section id="dn-hub" data-hub-mode="homepage" '
                      f'data-show-count="{count}"></section><div id="dn-article-list">' + card + '</div>')
            with self.subTest(count=count), self.assertRaises(ValueError):
                sync_source(source, 'dn-article-list', [self.first])

    def test_home_rendering_excludes_hero_even_when_main_starts_with_styles(self):
        card = render_card(self.first)
        source = ('<head></head><main><style>.keep{color:red}</style><section class="mag-hero">Hero</section>'
                  '<section id="dn-hub" data-hub-mode="homepage" data-show-count="5">'
                  '<div id="dn-article-list">' + card + '</div></section></main>')
        result = sync_source(source, 'dn-article-list', [self.first])
        rule = 'main>section:not(.mag-hero){content-visibility:auto;contain-intrinsic-size:auto 1000px}'
        self.assertIn(rule, result)
        self.assertNotIn('section:not(:first-child)', result)
        self.assertIn('<section class="mag-hero">Hero</section>', result)
        self.assertIn(card, result)
        self.assertEqual(result, sync_source(result, 'dn-article-list', [self.first]))
        full = sync_source(result.replace('data-hub-mode="homepage"', 'data-hub-mode="full"'),
                           'dn-article-list', [self.first])
        self.assertNotIn(rule, full)
        self.assertNotIn('data-home-card-limit', full)

    def test_home_template_survives_catalog_changes_and_can_be_removed(self):
        articles = [dict(self.first, slug=f'card-{i}') for i in range(8)]
        cards = [render_card(item).replace('<div class="al-body">',
                 f'<div class="al-body"><svg id="art-{i}"><path d="M0 1"/></svg>')
                 for i, item in enumerate(articles)]
        source = ('<head></head><section id="dn-hub" data-hub-mode="homepage" data-show-count="5"></section>'
                  '<div id="dn-article-list">' + '\r\n'.join(cards) + '</div>')
        first = sync_source(source, 'dn-article-list', articles)
        newest = dict(self.second, slug='newest', date='2026-09-30')
        changed = sync_source(first, 'dn-article-list', articles + [newest])
        self.assertEqual(CardList(changed, 'dn-article-list').cards[0][0], 'newest')
        for card in cards:
            self.assertIn(card, changed)
        self.assertEqual(changed.count('\r\n'), source.count('\r\n'))
        self.assertEqual(changed, sync_source(changed, 'dn-article-list', articles + [newest]))
        full = sync_source(changed.replace('data-hub-mode="homepage"', 'data-hub-mode="full"'),
                           'dn-article-list', articles + [newest])
        self.assertNotIn('dn-home-card-rest', full)
        self.assertNotIn('data-home-card-limit', full)
        self.assertEqual(len(CardList(full, 'dn-article-list').cards), 9)

    def test_missing_or_duplicate_list_fails_closed(self):
        for source in ('<div></div>', '<div id="list">', '<div id="list"></div><div id="list"></div>'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                sync_source(source, "list", [self.first])

    def test_catalog_keeps_js_escaping_and_filters_late_noindex(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "blog").mkdir()
            (root / "blog/blog-shared.js").write_text(
                "DN.ARTICLES = [{slug:'first',title:'原有文章',title_en:'Reader\\'s guide'},"
                "{slug:'second',title:'新增文章',title_en:'New'},"
                "{slug:'draft',title:'草稿',title_en:'Draft',unpublished:true}];", encoding="utf-8")
            (root / "blog/first.html").write_text('<meta name="robots" content="index,follow">', encoding="utf-8")
            (root / "blog/second.html").write_text(' ' * 6000 + "<meta content='NOINDEX,follow' name='robots'>", encoding="utf-8")
            articles = load_catalog(root)
            self.assertEqual(articles[0]["title_en"], "Reader's guide")
            self.assertEqual([a["slug"] for a in public_catalog(articles, root)], ["first"])

    def test_text_is_escaped_and_decodes_without_losing_the_title(self):
        result = '<div id="list">' + render_card(self.second) + '</div>'
        self.assertIn('data-en="A &amp; B &quot;guide&quot;"', result)
        self.assertEqual(CardList(result, "list").cards[0][0], 'second')

    def test_metadata_drift_repairs_category_language_and_topic_preserving_artwork(self):
        item = {**self.first, 'tag': '處置 / 手術', 'tag_en': 'Biopsy'}
        card = render_card(item).replace('data-cat="rx"', 'data-cat="myth"')
        card = re.sub(r'<span class="chip tag"[^>]*>[^<]*</span>', '<span class="chip tag" data-en="Psoriasis">乾癬</span>', card)
        card = card.replace('<h2', '<svg id="artwork"><path d="M0 1"/></svg><h2')
        card = card.replace('>原有文章</h2>', '>English residue</h2>')
        source = '<div id="list">' + card + '</div>'
        result = sync_source(source, 'list', [item])
        self.assertIn('data-cat="rx"', result)
        self.assertIn('data-tag-en="Biopsy"', result)
        self.assertIn('>原有文章</h2>', result)
        self.assertIn('data-en="Biopsy" data-dn-text-only="">處置 / 手術</span>', result)
        self.assertIn('<svg id="artwork"><path d="M0 1"/></svg>', result)
        self.assertNotIn('乾癬', result)
        self.assertEqual(sync_source(result, 'list', [item]), result)

    def test_editorial_overrides_apply_to_existing_and_new_cards_idempotently(self):
        overrides = {'first': {'title': '醫師選擇的標題', 'title_en': 'Editorial title'},
                     'second': {'title': '另一個入口', 'title_en': 'Another entry'}}
        source = '<div id="list">' + render_card(self.first) + '</div>'
        result = sync_source(source, 'list', [self.first, self.second], overrides)
        self.assertIn('>醫師選擇的標題</h2>', result)
        self.assertIn('>另一個入口</h2>', result)
        self.assertEqual(sync_source(result, 'list', [self.first, self.second], overrides), result)

    def test_every_card_gets_category_and_topic_chips(self):
        item = dict(self.first, cat='research', tag='生物製劑安全', tag_en='Biologic safety')
        rendered = render_card(item)
        self.assertIn('<span class="chip cat-rx" data-zh="最新研究" data-en="Latest Research">最新研究</span>'
                      '<span class="chip tag" data-zh="生物製劑安全" data-en="Biologic safety" data-dn-text-only="">'
                      '生物製劑安全</span><time', rendered)
        # A legacy minimal card (date only) gains both chips, chips first.
        minimal = re.sub(r'<span class="chip[^"]*"[^>]*>[^<]*</span>', '', rendered)
        self.assertNotIn('class="chip', minimal)
        source = '<div id="list">' + minimal + '</div>'
        result = sync_source(source, 'list', [item])
        self.assertIn(rendered, result)
        self.assertEqual(sync_source(result, 'list', [item]), result)
        for cat, label in (('myth', '迷思澄清'), ('rx', '處方用藥'), ('product', '產品介紹')):
            self.assertIn(f'>{label}</span>', render_card(dict(item, cat=cat)))
        english = sync_card(minimal, item, {}, 'en')
        self.assertIn('data-en="Latest Research">Latest Research</span>', english)
        self.assertIn('data-dn-text-only="">Biologic safety</span>', english)

    def test_editorial_category_is_kept_and_reused_by_the_other_hub(self):
        item = dict(self.first, tag='乾癬', tag_en='Psoriasis')
        editorial = render_card(item).replace(
            '<span class="chip cat-rx" data-zh="處方用藥" data-en="Prescription">處方用藥</span>',
            '<span class="chip cat-rx" data-zh="完整衛教" data-en="Complete guide">完整衛教</span>')
        bare = re.sub(r'<span class="chip[^"]*"[^>]*>[^<]*</span>', '', editorial)
        home = '<div id="home">' + editorial + '</div>'
        index = '<div id="list">' + bare + '</div>'
        shared = category_chips_by_slug([(home, 'home'), (index, 'list')])
        self.assertEqual(shared['first'], ('cat-rx', '完整衛教', 'Complete guide'))
        self.assertIn(editorial, sync_source(home, 'home', [item], shared_chips=shared))
        result = sync_source(index, 'list', [item], shared_chips=shared)
        self.assertIn('>完整衛教</span><span class="chip tag"', result)
        self.assertEqual(sync_source(result, 'list', [item], shared_chips=shared), result)
        # Existing category chip without a topic: the topic goes right after it.
        only_category = re.sub(r'<span class="chip tag"[^>]*>[^<]*</span>', '', editorial)
        self.assertIn('>完整衛教</span><span class="chip tag" data-zh="乾癬"',
                      sync_card(only_category, item, {}))

    def test_override_contract_rejects_unknown_slugs_and_category_changes(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / '_hub_card_overrides.json'
            for invalid in [{'index.html': {'missing': {'title': '錯誤'}}},
                            {'index.html': {'first': {'cat': 'myth'}}},
                            {'index.html': {'first': {'title': ''}}}]:
                path.write_text(json.dumps(invalid), encoding='utf-8')
                with self.assertRaises(ValueError):
                    load_overrides([self.first], root)

    def test_article_header_gets_one_drawing_or_none(self):
        page = ('<main id="main-content">\n<section class="pt-12">\n <div class="max-w-3xl mx-auto px-5 sm:px-8">\n'
                ' <h1>Title</h1></div></section><div class="al-pic">other</div></main>')
        once = set_article_picture(page, 'zoster')
        self.assertIn('<div class="dn-art-head max-w-3xl mx-auto px-5 sm:px-8">\n <div class="al-pic"><svg', once)
        self.assertEqual(set_article_picture(once, 'zoster'), once)
        self.assertEqual(set_article_picture(once, 'hand').count('<use '), 1)
        self.assertEqual(set_article_picture(once, None), page)
        self.assertEqual(set_article_picture(once, 'plain'), page)
        with self.assertRaises(ValueError):
            set_article_picture('<main><article></article></main>', 'zoster')

    def test_public_dermatitis_cards_never_inherit_psoriasis_topic_labels(self):
        catalog = load_catalog()
        overrides = load_overrides(catalog)
        for hub, cards in overrides.items():
            for item in catalog:
                if item['slug'].startswith('atopic-dermatitis-'):
                    effective = {**item, **cards.get(item['slug'], {})}
                    self.assertEqual(effective['tag'], '異位性皮膚炎', (hub, item['slug']))
                    self.assertNotIn('psoriasis', effective['tag_en'].lower(), (hub, item['slug']))


def browser_fixture():
    """Exercise the real generator's plain-field contract in native browsers."""
    import json
    import sys
    from _gen_en_pages import DataEnRenderer
    root = Path(__file__).resolve().parent
    item = dict(load_catalog(root)[0])
    payload = '<img src="x" onerror="window.__staticCardInjected=1"> & "quoted"'
    item.update(title='Fixture title', title_en=payload, tag='Fixture tag', tag_en=payload)
    source = (root / 'blog/index.html').read_text(encoding='utf-8')
    _, start, stop = CardList(source, 'articleList').cards[0]
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps({'payload': payload, 'cards': [render_card(item),
        sync_card(source[start:stop], item, {}, 'zh'),
        sync_card(source[start:stop], item, {}, 'en'),
        DataEnRenderer().render(render_card(item))]}, ensure_ascii=False))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ['--browser-fixture']:
        browser_fixture()
    else:
        unittest.main()
