#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests of the Korean and Japanese site pages (DECISIONS D-29, D-30): _ko_site.py, _gen_ko_pages.py."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _gen_ko_pages as gen
import _ko_site as ko


def collect(src: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    def fn(kind: str, text: str) -> str:
        found.append((kind, text))
        return text

    out = ko.walk(src, fn)
    assert out == src, 'an identity table must reproduce the page'
    return found


class UnitTests(unittest.TestCase):
    def test_wrapper_is_peeled_and_siblings_split(self):
        src = ('<nav><a href="/blog" class="x">衛教文章</a><a href="/about">關於我</a></nav>'
               '<p><span class="chip">處方用藥</span> · <span class="tag">帶狀疱疹</span>'
               '<time>2026-11-25</time></p>')
        self.assertEqual(collect(src), [('html', '衛教文章'), ('html', '關於我'),
                                        ('html', '處方用藥'), ('html', '帶狀疱疹')])

    def test_sentence_with_inline_markup_is_one_unit(self):
        src = '<p>主要影響<strong>臉部中央</strong>，約佔成人 5%<span class="cite">(Hampton 2021)</span>。</p>'
        self.assertEqual(collect(src), [('html', src[3:-4])])

    def test_attributes_json_and_css(self):
        src = ('<head><title>關於我</title><meta name="description" content="個人簡介" />'
               '<script type="application/ld+json">{"name":"首頁","url":"https://x/a"}</script>'
               "<style>#a::after{content:'搜尋'}</style></head>"
               '<img alt="照片" src="/a.png"><script>var a="不翻";</script>')
        self.assertEqual(collect(src), [('html', '關於我'), ('attr', '個人簡介'), ('json', '首頁'),
                                        ('css', '搜尋'), ('attr', '照片')])

    def test_physician_jsonld_name_stays(self):
        page = ('<script type="application/ld+json">{"author":{"@id":"https://chendermatologist.com/about#physician",'
                '"name":"陳翊嘉 醫師"},"headline":"玫瑰斑"}</script>')
        self.assertEqual([(k, t) for k, t in ko.units(page)], [('json', '玫瑰斑')])

    def test_quoted_markup_inside_attribute_does_not_split_a_tag(self):
        src = '<div class="a" data-x="甲<span class=\'b\'>乙</span>">內容</div>'
        self.assertEqual(collect(src), [('html', '內容')])

    def test_language_menu_keeps_language_names(self):
        src = ('<select id="langToggle" class="lang-select" title="語言切換">'
               '<option value="zh">中文</option><option value="en">EN</option></select>')
        self.assertEqual(collect(src), [('attr', '語言切換')])

    def test_unbalanced_run_translates_text_nodes(self):
        src = '<div>前文<b>粗體</div><div>後文</b>結尾</div>'
        self.assertEqual([t for _, t in collect(src)], ['前文', '粗體', '後文', '結尾'])

    def test_prepare_drops_the_chinese_only_section_but_keeps_the_exam_card(self):
        card = '<a href="/exam" class="dn-pinned-card" data-dn-zh-only="">考試</a>'
        src = '<nav><a href="/cmuh" class="dn-nav-link" data-dn-zh-only="">中國醫便民工具</a></nav>' + card
        self.assertEqual(ko.prepare(src), '<nav></nav>' + card)

    def test_prepare_drops_english_prose_and_language_pairs(self):
        src = ('<div id="proseZh"><p data-zh="中" data-en="En">中</p></div>'
               '<div id="proseEn"><div><p>English</p></div></div>'
               '<button data-zh-aria-label="回到頂端" data-en-aria-label="Back to top">x</button>'
               '<script>var s = \'data-zh="保留"\';</script>')
        out = ko.prepare(src)
        self.assertNotIn('proseEn', out)
        self.assertNotIn('data-en', out)
        self.assertNotIn(' data-zh=', out.split('<script>')[0])
        self.assertIn('data-zh-aria-label="回到頂端"', out)
        self.assertIn('data-zh="保留"', out)
        # data-zh-* values are translated (the runtime copies them into the attribute).
        self.assertIn(('attr', '回到頂端'), collect(out))


class DashboardTests(unittest.TestCase):
    """D-34: /dashboard exists in five languages and lists only what it shows."""

    PAGES = ('dashboard.html', 'en/dashboard.html', 'zh-hans/dashboard.html', 'ko/dashboard.html', 'ja/dashboard.html')
    GONE = ('使用趨勢', '使用趋势', '引用次數', '引用次数', 'citation count', 'use of biologics', '化膿汗')

    def test_every_language_has_the_page_without_the_absent_items(self):
        for rel in self.PAGES:
            text = (ko.ROOT / rel).read_text(encoding='utf-8')
            for phrase in self.GONE:
                self.assertNotIn(phrase, text, rel)

    def test_the_longer_labels_of_chart_1_are_smaller(self):
        rule = 'html:is([lang="en"],[lang="ja"]) svg[aria-labelledby="chart1-title"] text[y="335"]{font-size:10px}'
        for rel in self.PAGES:
            text = (ko.ROOT / rel).read_text(encoding='utf-8')
            self.assertIn(rule, text, rel)
            self.assertEqual(len(re.findall(r'<text[^>]* y="335"', text)), 8, rel)

    def test_the_reading_record_is_described_as_it_works(self):
        tracker = (ko.ROOT / 'blog' / 'blog-article-reading.js').read_text(encoding='utf-8')
        self.assertIn('THRESHOLD_PCT = 0.70;', tracker)
        self.assertIn('MIN_DWELL_MS = 30000;', tracker)
        for rel in self.PAGES:
            text = (ko.ROOT / rel).read_text(encoding='utf-8')
            source = re.findall(r'>([^<>]*ARTICLES catalog[^<>]*localStorage[^<>]*)<', text)[0]
            self.assertRegex(source, r'30(?: seconds| 秒|초|秒)', rel)
            self.assertIn('70%', source, rel)

    def test_english_text_of_the_page_script(self):
        # Every Chinese string the page's own script writes has an English twin.
        src = (ko.ROOT / 'dashboard.html').read_text(encoding='utf-8')
        script = max(ko.INLINE_SCRIPT_RE.findall(src), key=len)
        script = re.sub(r"dashText\('[^']*', '[^']*'\)", '', re.sub(r'(?m)^\s*//.*$', '', script))
        self.assertEqual([line for line in script.splitlines() if ko.has_cjk(line) and 'dashEn ?' not in line], [])


class ReviewClaimTests(unittest.TestCase):
    """D-33: the physician reviewed the Chinese page, not the translation."""

    LD = ('<script type="application/ld+json">{"@type":"MedicalWebPage","mainEntityOfPage":"https://x/a",'
          '"reviewedBy":{"@type":"Physician","@id":"https://x/about#physician","name":"陳翊嘉 醫師"},'
          '"keywords":"k","lastReviewed":"2026-05-04","audience":{"@type":"MedicalAudience"}}</script>')

    def test_prepare_removes_the_claim_and_keeps_valid_json(self):
        out = ko.prepare(self.LD)
        data = json.loads(out[out.index('{'):out.rindex('}') + 1])
        self.assertEqual(sorted(data), ['@type', 'audience', 'keywords', 'mainEntityOfPage'])

    def test_a_claim_in_an_unknown_shape_stops_the_build(self):
        for body in ('{"reviewedBy":[{"name":"x"}]}', '{"lastReviewed":"2026-05-04","a":1}'):
            with self.assertRaises(ValueError):
                ko.prepare(f'<script type="application/ld+json">{body}</script>')

    def test_audit_rejects_the_claim_on_translations_only(self):
        import _audit_jsonld as audit
        nodes = [{'@graph': [{'reviewedBy': {'@id': 'x'}, 'lastReviewed': '2026-05-04'}]}]
        for rel in ('ko/blog/vitiligo.html', 'ja/tools.html', 'en/blog/vitiligo.html'):
            self.assertEqual(len(audit.check_review_claims(rel, nodes)), 2)
        for rel in ('blog/vitiligo.html', 'zh-hans/blog/vitiligo.html'):
            self.assertEqual(audit.check_review_claims(rel, nodes), [])

    def test_visible_label_names_the_chinese_original(self):
        for lang, label in (('ko', '중국어 원문 의사 검토 '), ('ja', '中国語原文の医師校閲 ')):
            seen = 0
            for path in sorted((ko.ROOT / f'data/{lang}/site').glob('*.json')):
                for zh, text in json.loads(path.read_text(encoding='utf-8')).items():
                    if isinstance(text, str) and zh.startswith('醫師審閱 2'):
                        self.assertEqual(text, label + zh.split()[-1], path.name)
                        seen += 1
            self.assertGreater(seen, 0)


class LookupTests(unittest.TestCase):
    def test_page_table_then_common_then_chrome_then_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data/ko/site').mkdir(parents=True)
            (root / 'data/ko/site/about.json').write_text(json.dumps({'經歷': '경력'}), encoding='utf-8')
            (root / 'data/ko/site/common.json').write_text(json.dumps({'經歷': 'X', '結語': '맺음말'}),
                                                           encoding='utf-8')
            lookup = ko.Lookup('/about', root)
            self.assertEqual(lookup('html', '經歷'), '경력')
            self.assertEqual(lookup('html', '結語'), '맺음말')
            self.assertEqual(lookup('attr', '搜尋'), '검색')  # _ko_ui.UI
            self.assertEqual(lookup('json', '陳翊嘉醫師'), 'Dr. Yi-Jia Chen')
            self.assertEqual(lookup('html', '未翻'), '未翻')
            self.assertEqual(lookup.missing, ['未翻'])


class MergeChecks(unittest.TestCase):
    def problems(self, zh: str, ko_text: str, kinds=('html',)) -> list[str]:
        return ko.unit_problems('k', zh, ko_text, set(kinds))

    def test_good_unit_passes(self):
        self.assertEqual(self.problems('約佔成人 <strong>5%</strong>', '성인의 약 <strong>5%</strong>'), [])

    def test_markup_numbers_latin_and_han(self):
        self.assertTrue(any('markup' in p for p in self.problems('<b>甲</b>乙', '갑을')))
        self.assertTrue(any('numbers lost' in p for p in self.problems('約 5%', '약 %')))
        self.assertTrue(any('Latin' in p for p in self.problems('用 adalimumab', '아달리무맙 사용')))
        self.assertTrue(any('Han' in p for p in self.problems('甲乙', '갑乙')))

    def test_attribute_and_html_safety(self):
        self.assertTrue(any('attribute' in p for p in self.problems('標題', '"제목"', ('attr',))))
        self.assertTrue(any('bare' in p for p in self.problems('甲', '갑 < 을')))
        self.assertEqual(self.problems('甲', '갑 &lt; 을'), [])

    def test_name_only_unit_needs_no_hangul(self):
        self.assertEqual(self.problems('Dupilumab（杜避炎）', 'Dupilumab'), [])
        self.assertTrue(self.problems('杜避炎', 'Dupilumab'))


class GeneratorTests(unittest.TestCase):
    PAGE = ('<!doctype html><html lang="zh-Hant-TW"><head>'
            '<link rel="canonical" href="https://chendermatologist.com/blog/a" />'
            '<meta property="og:url" content="https://chendermatologist.com/blog/a" />'
            '<meta property="og:locale" content="zh_TW" />'
            '<meta property="og:locale:alternate" content="en_US" />'
            '<script type="application/ld+json">{"inLanguage":"zh-Hant-TW",'
            '"url":"https://chendermatologist.com/blog/a","author":{"@id":"https://chendermatologist.com/about#physician"},'
            '"isPartOf":"https://chendermatologist.com/blog/b"}</script>'
            '<script defer src="/x.js"></script></head><body>'
            '<a href="/blog/a#faq">a</a><a href="/blog/b">b</a><a href="/exam/fitz-1">e</a>'
            '<a href="https://example.com/">x</a><p lang="zh-Hant">中</p></body></html>')

    def test_finish_page(self):
        published = frozenset({'/blog/a', '/about'})
        with mock.patch.object(gen, 'has_ko_page', lambda r, **kw: ko.clean_route(r) in published):
            out = gen.finish_page(self.PAGE, '/blog/a')
        self.assertIn('<html lang="ko">', out)
        self.assertIn('<link rel="canonical" href="https://chendermatologist.com/ko/blog/a" />', out)
        self.assertIn('content="https://chendermatologist.com/ko/blog/a"', out)
        self.assertIn('og:locale" content="ko_KR"', out)
        self.assertIn('og:locale:alternate" content="zh_TW"', out)
        self.assertIn('"inLanguage":"ko"', out)
        self.assertIn('"url":"https://chendermatologist.com/ko/blog/a"', out)
        self.assertIn('https://chendermatologist.com/about#physician', out)  # shared entity
        self.assertIn('"isPartOf":"https://chendermatologist.com/blog/b"', out)  # not published
        self.assertIn('href="/ko/blog/a#faq"', out)
        self.assertIn('href="/blog/b"', out)
        self.assertIn('href="/ko/exam/fitz-1"', out)
        self.assertIn('lang="ko">中', out)
        self.assertTrue(out.endswith('</html>\n'))
        with mock.patch.object(gen, 'has_ko_page', lambda r, **kw: ko.clean_route(r) in published):
            self.assertTrue(gen.finish_page(self.PAGE + '\n\n\n', '/blog/a').endswith('</html>\n'))

    def test_jsonld_shared_entities_and_language_per_object(self):
        """D-26: glossary terms and calculators keep one @id in every language;
        an entry whose url is still a Chinese page keeps its zh inLanguage."""
        page = ('<script type="application/ld+json">{"@graph":['
                '{"@id":"https://chendermatologist.com/tools#webpage","url":"https://chendermatologist.com/tools",'
                '"inLanguage":"zh-Hant-TW"},'
                '{"@type":"WebApplication","@id":"https://chendermatologist.com/tools#tool-pasi",'
                '"url":"https://chendermatologist.com/blog/b#dn-pasi","inLanguage":"zh-Hant-TW",'
                '"author":{"@id":"https://chendermatologist.com/about#physician"}},'
                '{"@type":"WebApplication","inLanguage":"zh-Hant-TW","@id":"https://chendermatologist.com/tools#tool-scorad",'
                '"url":"https://chendermatologist.com/blog/a#dn-scorad"},'
                '{"@id":"https://chendermatologist.com/glossary#termset","hasDefinedTerm":['
                '{"@id":"https://chendermatologist.com/glossary#term-pasi"}]}]}</script>')
        published = frozenset({'/blog/a', '/tools', '/glossary'})
        with mock.patch.object(gen, 'has_ko_page', lambda r, **kw: ko.clean_route(r) in published):
            out = gen.rewrite_jsonld_urls(page)
        self.assertIn('"@id":"https://chendermatologist.com/ko/tools#webpage"', out)  # the page itself
        for shared in ('/tools#tool-pasi', '/tools#tool-scorad', '/glossary#termset', '/glossary#term-pasi',
                       '/about#physician'):
            self.assertIn('"@id":"https://chendermatologist.com' + shared + '"', out)
        self.assertIn('"url":"https://chendermatologist.com/blog/b#dn-pasi","inLanguage":"zh-Hant-TW"', out)
        self.assertIn('"inLanguage":"ko","@id":"https://chendermatologist.com/tools#tool-scorad",'
                      '"url":"https://chendermatologist.com/ko/blog/a#dn-scorad"', out)
        self.assertIn('"url":"https://chendermatologist.com/ko/tools","inLanguage":"ko"', out)

    def test_punctuation_and_build_notes(self):
        out = gen.normalize_text('<!-- build 拔 CDN --><!-- keep --><p>(a)（Differin）、PA+++：<b>x</b>。</p>'
                                 '<script>var a = "、";</script><img alt="（甲）">')
        self.assertEqual(out, '<!-- keep --><p>(a)(Differin), PA+++: <b>x</b>.</p>'
                              '<script>var a = "、";</script><img alt="（甲）">')

    def test_japanese_pages_use_japanese_fonts(self):
        """A Traditional Chinese font draws 、 and 。 in the middle of the line (D-30)."""
        page = '<html lang="zh-Hant"><head><title>x</title></head><body><p>x</p></body></html>'
        for family in ('Microsoft JhengHei', 'PingFang TC', 'Noto Sans TC', 'Noto Serif TC'):
            self.assertIn(f"@font-face{{font-family:'{family}'", gen.finish_page(page, '/about', 'ja').split('</head>')[0])
        self.assertNotIn('@font-face', gen.finish_page(page, '/about', 'ko'))

    def test_runtime_script_first_and_versioned(self):
        out = gen.add_runtime_script(self.PAGE, gen.runtime_tag('x'))
        self.assertLess(out.index('ko-runtime.js?v='), out.index('/x.js'))

    def test_runtime_data_is_script_safe(self):
        with mock.patch.object(gen, 'runtime_table', lambda root, lang: {'甲': '</script>\u2028'}), \
                mock.patch.object(gen, 'published_routes', lambda root, lang: frozenset({'/'})):
            script = gen.runtime_script()
        self.assertNotIn('</script>', script)
        self.assertIn('<\\/script>', script)
        self.assertNotIn('\u2028', script)
        self.assertIn('"p":["/"]', script)

    def test_runtime_knows_whether_the_exam_section_is_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / gen.RUNTIME_SOURCE).write_text((gen.ROOT / gen.RUNTIME_SOURCE).read_text(encoding='utf-8'), encoding='utf-8')
            with mock.patch.object(gen, 'runtime_table', lambda root, lang: {}), \
                    mock.patch.object(gen, 'published_routes', lambda root, lang: frozenset()):
                self.assertIn('"x":false', gen.runtime_script(root, 'ja'))
                (root / 'ja' / 'exam').mkdir(parents=True)
                (root / 'ja' / 'exam' / 'index.html').write_text('x', encoding='utf-8')
                self.assertIn('"x":true', gen.runtime_script(root, 'ja'))

    def test_runtime_strings_leave_out_the_simplified_labels(self):
        for lang in ko.LANGS:
            table = ko.runtime_table(lang=lang)
            self.assertEqual([s for s in ko.runtime_strings() if s not in table], [], lang)

    def test_exam_pages_are_not_site_pages(self):
        """The zh-Hans mirror covers /exam (D-31); here that section has its own build."""
        self.assertFalse([r for r in ko.source_pages() if r == '/exam' or r.startswith('/exam/')])


def article_list(root: Path) -> None:
    """The article list that site-page discovery reads (no hidden articles)."""
    (root / 'blog').mkdir(exist_ok=True)
    (root / 'blog' / 'blog-shared.js').write_text("DN.ARTICLES = [{ slug: 'x', title: '甲', title_en: 'X' }];\n", encoding='utf-8')


class RuntimeTests(unittest.TestCase):
    def test_strings_from_markup_and_attribute_edges(self):
        js = ("var a = '<a class=\"x\">查看完整 ' + n + ' 使用指南 →</a>';\n"
              "var b = '\" data-kind=\"W\" aria-label=\"第 ' + i + ' 天風團 / Day ' + i;\n"
              "var c = '<input placeholder=\"搜尋文章\" />';\n"
              "var d = '輕度(PASI &lt; 5) — 通常以<strong>外用</strong>';\n"
              "var e = '陳翊嘉醫師 · ';\n"
              "var f = { ja: ['過去問', 'メニューを閉じる', '章の要点'] };\n")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            article_list(root)
            (root / 'x.js').write_text(js, encoding='utf-8')
            with mock.patch.object(ko, 'RUNTIME_SOURCES', ('x.js',)):
                found = ko.runtime_strings(root)
        self.assertEqual(found, ['查看完整', '使用指南 →', '第', '天風團 / Day', '搜尋文章',
                                 '輕度(PASI < 5) — 通常以', '外用'])

    def test_strings_from_page_inline_scripts(self):
        """A page's own script can write Chinese after load (the glossary's
        no-result message); JSON data blocks and external scripts are not read."""
        page = ('<html><head><script type="application/ld+json">{"name": "結構化"}</script>'
                '<script src="/x.js"></script></head><body><p>頁面</p>'
                '<script>var m = ok ? "" : (en ? "No match" : "找不到符合的詞彙。");</script></body></html>')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            article_list(root)
            (root / 'x.js').write_text("var a = '共用';\n", encoding='utf-8')
            (root / 'glossary.html').write_text(page, encoding='utf-8')
            with mock.patch.object(ko, 'RUNTIME_SOURCES', ('x.js',)):
                found = ko.runtime_strings(root)
        self.assertEqual(found, ['共用', '找不到符合的詞彙。'])

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_engine_joins_entries_and_keeps_partial_text(self):
        table = {'字型大小': '글꼴 크기', '小': '작게', '第': '제', '天風團 / Day': '일 팽진 / Day',
                 '篇文章': '개의 글', '陳翊嘉醫師': 'Dr. Yi-Jia Chen', '皮膚科迷思破解': '피부과 속설',
                 '皮膚科常用藥物健保規範完整整理': '피부과 상용 약물 건강보험 규정 총정리'}
        cases = ['字型大小 小', '第 3 天風團 / Day 3 wheals', '5 篇文章', '陳翊嘉醫師 · 皮膚科迷思破解',
                 '皮膚科常用藥物健保規範完整整⋯', '共 5 篇文章', '。', 'abc', 'SPF 30-50、PA+++']
        source = Path(gen.RUNTIME_SOURCE).read_text(encoding='utf-8')
        body = source[source.index('  function has('):source.index('  // The translated path')]
        script = ('var JA = false, T = %s, CJK = /[\u3400-\u9fff]/;\n%s\n'
                  'console.log(JSON.stringify(%s.map(translate)));'
                  % (json.dumps(table, ensure_ascii=False), body, json.dumps(cases, ensure_ascii=False)))
        out = subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8', check=True)
        self.assertEqual(json.loads(out.stdout), [
            '글꼴 크기 작게', '제 3일 팽진 / Day 3 wheals', '5개의 글', 'Dr. Yi-Jia Chen · 피부과 속설',
            '피부과 상용 약물 건강보험 규정⋯', None, '.', None, 'SPF 30-50, PA+++'])


class JapaneseTests(unittest.TestCase):
    """D-30: the same tool and generator with lang='ja'."""

    def test_routes_store_and_chrome(self):
        self.assertEqual(ko.ko_route_for('/', 'ja'), '/ja')
        self.assertEqual(ko.ko_route_for('/blog/a', 'ja'), '/ja/blog/a')
        self.assertEqual(ko.ko_file_for('/blog', Path('r'), 'ja'), Path('r/ja/blog/index.html'))
        self.assertEqual(ko.store_path('common', Path('r'), 'ja'), Path('r/data/ja/site/common.json'))
        self.assertEqual(ko.chrome_table('ja')['衛教文章'], '健康情報の記事')

    def test_unit_checks(self):
        def problems(zh, ja, kinds=('html',)):
            return ko.unit_problems('k', zh, ja, set(kinds), 'ja')
        self.assertEqual(problems('約佔成人 <strong>5%</strong>，不會傳染。', '成人の約<strong>5%</strong>にみられ、うつりません。'), [])
        self.assertTrue(problems('約佔成人 5%，不會傳染。', '成人の約5%，うつりません。'))
        self.assertTrue(problems('每天使用 2 次的藥膏', '1日2回使う藥膏'))
        self.assertTrue(any('markup' in p for p in problems('<b>甲</b>的乙', '甲の乙')))

    def test_finish_page(self):
        published = frozenset({'/blog/a', '/about'})
        with mock.patch.object(gen, 'has_ko_page', lambda r, lang: lang == 'ja' and ko.clean_route(r) in published):
            out = gen.finish_page(GeneratorTests.PAGE, '/blog/a', 'ja')
        self.assertIn('<html lang="ja">', out)
        self.assertIn('<link rel="canonical" href="https://chendermatologist.com/ja/blog/a" />', out)
        self.assertIn('og:locale" content="ja_JP"', out)
        self.assertIn('"inLanguage":"ja"', out)
        self.assertIn('href="/ja/blog/a#faq"', out)
        self.assertIn('href="/blog/b"', out)
        self.assertNotIn('/ko', out)

    def test_punctuation_keeps_japanese_marks(self):
        self.assertEqual(gen.normalize_text('<p>（Differin）、PA+++；<b>x</b>。</p>', 'ja'),
                         '<p>（Differin）、PA+++、<b>x</b>。</p>')

    def test_no_output_without_a_published_page(self):
        with mock.patch.object(gen, 'published_routes', lambda root, lang: frozenset()):
            self.assertEqual(gen.build(lang='ja'), ({}, {}))

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_engine_in_japanese(self):
        table = {'字型大小': '文字サイズ', '小': '小', '篇文章': '件の記事', '關閉': '閉じる'}
        cases = ['字型大小 小', '5 篇文章', 'SPF 30，PA+++；x。', '記事', 'abc']
        source = Path(gen.RUNTIME_SOURCE).read_text(encoding='utf-8')
        body = source[source.index('  function has('):source.index('  // The translated path')]
        script = ('var JA = true, T = %s, CJK = /[\u3400-\u9fff]/;\n%s\n'
                  'console.log(JSON.stringify(%s.map(translate)));'
                  % (json.dumps(table, ensure_ascii=False), body, json.dumps(cases, ensure_ascii=False)))
        out = subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8', check=True)
        self.assertEqual(json.loads(out.stdout), ['文字サイズ 小', '5 件の記事', 'SPF 30、PA+++、x。', None, None])


class PruneTests(unittest.TestCase):
    def test_common_entry_stays_when_one_page_still_uses_it(self):
        used = {ko.COMMON: set(), 'blog__a': {'甲', '乙'}, 'blog__b': {'丙'}}
        self.assertEqual(ko.kept_entries(ko.COMMON, {'甲': '가', '丁': '라'}, used), {'甲': '가'})
        self.assertEqual(ko.kept_entries('blog__b', {'丙': '다', '甲': '가'}, used), {'丙': '다'})


class UnitCheckTests(unittest.TestCase):
    def test_han_only_inside_an_unchanged_source_tag_passes(self):
        zh = '請<a href="mailto:a@b.c?subject=回饋">寫信</a>。'
        ok = '<a href="mailto:a@b.c?subject=回饋">메일</a>로 알려 주십시오.'
        self.assertEqual(ko.unit_problems('k', zh, ok, {'html'}), [])
        changed = '<a href="mailto:a@b.c?subject=回饋意見">메일</a>로 알려 주십시오.'
        self.assertTrue(ko.unit_problems('k', zh, changed, {'html'}))
        self.assertTrue(ko.unit_problems('k', zh, ok.replace('메일', '寫信'), {'html'}))


class ExtractTests(unittest.TestCase):
    def test_limit_holds_across_routes(self):
        units = {'/a': [('html', '甲'), ('html', '乙')], '/b': [('html', '丙')]}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ko, 'page_units', lambda: units), \
                mock.patch.object(ko, 'load_table', lambda name, **kw: {}), \
                mock.patch.object(ko, 'page_status', lambda route, found, common, lang: (None, [t for _, t in found])):
            out = Path(tmp) / 'batch.json'
            args = mock.Mock(routes='/a,/b', out=str(out), limit=1, only_common=False, skip_common=False, lang='ko')
            ko.cmd_extract(args)
            self.assertEqual(len(json.loads(out.read_text(encoding='utf-8'))), 1)


class SiteTests(unittest.TestCase):
    def test_sitemap_reads_the_manifest_not_generated_files(self):
        # _gen_feeds runs before _gen_ko_pages: a newly published page is in
        # the sitemap on the first build, and an unpublished one is not.
        import _gen_feeds
        with mock.patch.object(ko, 'ko_route_if_published',
                               lambda route, lang='ko': f'/{lang}/blog/acne-overview' if route == '/blog/acne-overview' else None):
            self.assertEqual(_gen_feeds.ko_route_for('/blog/acne-overview'), '/ko/blog/acne-overview')
            self.assertEqual(_gen_feeds.ja_route_for('/blog/acne-overview'), '/ja/blog/acne-overview')
            for route_for in (_gen_feeds.ko_route_for, _gen_feeds.ja_route_for):
                self.assertIsNone(route_for('/blog/rosacea-myths'))

    def test_published_pages_are_complete_or_reported(self):
        # Every published page exists as a source page; the manifest is sorted.
        for lang in ko.LANGS:
            path = ko.manifest_path(lang=lang)
            if not path.exists():
                continue
            manifest = json.loads(path.read_text(encoding='utf-8'))['published']
            self.assertEqual(manifest, sorted(manifest))
            self.assertTrue(set(manifest) <= set(ko.source_pages()))


class DatedLabelTests(unittest.TestCase):
    """An edit moves the date of the "content updated" label; the label must not fall back to Chinese."""

    def test_a_date_no_table_lists_is_translated(self):
        for lang, label in (('ko', '내용 업데이트'), ('ja', '内容更新')):
            lookup = ko.Lookup('/about', common={}, lang=lang)
            self.assertEqual(lookup('html', '內容更新 2099-01-31'), f'{label} 2099-01-31')
            self.assertEqual(lookup.missing, [])

    def test_the_review_label_names_the_chinese_original(self):
        # D-33: neither the pattern nor a table may claim that the translation was reviewed.
        for lang, label in (('ko', '중국어 원문 의사 검토'), ('ja', '中国語原文の医師校閲')):
            self.assertEqual(ko.Lookup('/about', common={}, lang=lang)('html', '醫師審閱 2099-01-31'), f'{label} 2099-01-31')
            for path in sorted((ko.ROOT / 'data' / lang / 'site').glob('*.json')):
                for zh, text in ko.load_table(path.stem, lang=lang).items():
                    if ko.DATED_LABEL_RE.fullmatch(zh) and zh.startswith('醫師審閱'):
                        self.assertEqual(text, f'{label} {zh[-10:]}', path.name)

    def test_only_the_whole_label_matches(self):
        lookup = ko.Lookup('/about', common={}, lang='ja')
        for text in ('內容更新 2099-01-31 起', '內容更新'):
            self.assertEqual(lookup('html', text), text)
        self.assertEqual(len(lookup.missing), 2)


if __name__ == '__main__':
    unittest.main()
