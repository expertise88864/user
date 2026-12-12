"""Regression tests for translation integrity and review/session trust."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import _check_runtime_smoke as smoke
from _gen_en_pages import DataEnRenderer
import _translate_ui as translate

ROOT = Path(__file__).resolve().parent


class TranslationTests(unittest.TestCase):
    def test_plain_fields_escape_markup_and_preserve_literal_entities(self):
        from html import escape
        from html.parser import HTMLParser
        class Text(HTMLParser):
            def __init__(self, source):
                super().__init__(); self.parts = []; self.images = 0; self.feed(source)
            def handle_data(self, data): self.parts.append(data)
            def handle_starttag(self, tag, attrs):
                if tag == 'img': self.images += 1
        for marker in ('data-dn-text-only', 'data-dn-text-only=""'):
            for value in ('<img src="x" onerror="window.__injected=1"> & "quoted"',
                          '&lt;literal&gt; &copy; < 2', '</span><script>alert(1)</script>'):
                with self.subTest(marker=marker, value=value):
                    source = f'<span {marker} data-en="{escape(value, quote=True)}"><span>原文</span></span>'
                    rendered = DataEnRenderer().render(source)
                    parsed = Text(rendered)
                    self.assertEqual(''.join(parsed.parts), value)
                    self.assertEqual(parsed.images, 0)
                    self.assertNotIn('<script>', rendered)

    def test_rich_translation_without_plain_marker_preserves_links(self):
        source = '<p data-en="See &lt;a href=&quot;/en/tools&quot;&gt;tools&lt;/a&gt; &amp; notes">原文</p>'
        self.assertIn('See <a href="/en/tools">tools</a> & notes', DataEnRenderer().render(source))

    def test_localized_jsonld_plain_metadata_cannot_close_script(self):
        from _gen_en_pages import localize_jsonld
        title = '</script><img src="x" onerror="window.__injected=1">'
        source = '<script type="application/ld+json" id="keep">{"@type":"Article","headline":"Original"}</script>'
        rendered = localize_jsonld(source, title, 'Notes & examples')
        self.assertEqual(rendered.count('</script>'), 1)
        self.assertNotIn('<img', rendered)
        self.assertEqual(json.loads(rendered.split('>', 1)[1].rsplit('</script>', 1)[0])['headline'], title)

    def test_late_article_jsonld_passes_keep_two_blocks_safe_and_idempotent(self):
        import _normalize_article_metadata as metadata
        import _normalize_mentions as mentions
        import _normalize_is_based_on as based_on
        from _normalize_citations import serialize_citations
        from _json_html import script_json
        from html.parser import HTMLParser
        payload = '</script><img src="x" onerror="window.__injected=1"> <!-- <script>'
        citations = serialize_citations([{'@type':'ScholarlyArticle','name':payload}])
        blocks = ''.join('<script type="application/ld+json" id="block-'+str(i)+'">'+script_json({
            '@type':'MedicalWebPage','name':payload,'description':'Preserve block '+str(i),
            'keywords':'Existing','audience':{'@type':'MedicalAudience','audienceType':'Patient'}})+'</script>' for i in range(2))
        class Scripts(HTMLParser):
            def __init__(self, source):
                super().__init__();self.images=0;self.scripts=[];self.current=None;self.feed(source)
            def handle_starttag(self, tag, attrs):
                if tag=='img':self.images+=1
                if tag=='script':self.current=''
            def handle_data(self, data):
                if self.current is not None:self.current+=data
            def handle_endtag(self, tag):
                if tag=='script' and self.current is not None:
                    self.scripts.append(json.loads(self.current));self.current=None
        with tempfile.TemporaryDirectory() as directory:
            page=Path(directory)/'fixture.html'
            source='<html><head>'+citations+blocks+'</head><body><p>Fixture prose</p></body></html>'
            page.write_text(source,encoding='utf8')
            def run():
                with patch.object(metadata,'git_last_modified',return_value=None):
                    metadata.process_article(page,{},is_en=False)
                mentions.update_article(page,[])
                based_on.update_article(page)
            run();first=page.read_text(encoding='utf8');run()
            self.assertEqual(page.read_text(encoding='utf8'),first)
            parsed=Scripts(first);self.assertEqual(parsed.images,0)
            self.assertEqual(len(parsed.scripts),3)
            self.assertEqual(parsed.scripts[0]['@graph'][0]['name'],payload)
            for i,obj in enumerate(parsed.scripts[1:]):
                self.assertEqual(obj['name'],payload)
                self.assertEqual(obj['description'],'Preserve block '+str(i))

    def test_tools_and_medical_about_preserve_literal_values_without_script_breakout(self):
        import _normalize_tools_schema as tools
        import _normalize_medical_codes as codes
        from _json_html import script_json
        payload='</script><img src="x" onerror="window.__injected=1">'
        template='<html><head><script type="application/ld+json">'+script_json({
            '@type':'MedicalWebPage','about':{'@type':'MedicalCondition','name':'Old'}})+'</script></head></html>'
        source,_=tools.inject(template,{'@context':'https://schema.org','@graph':[{'@type':'WebApplication','name':payload}]})
        source,_=codes.update_article_about(source,[{'@type':'MedicalCondition','name':payload}],[])
        self.assertNotIn('<img',source)
        bodies=re.findall(r'<script\b[^>]*>(.*?)</script>',source,re.S)
        objects=[json.loads(body) for body in bodies]
        self.assertEqual(objects[0]['about']['name'],payload)
        self.assertEqual(objects[1]['@graph'][0]['name'],payload)

    def test_generated_qa_jsonld_is_safe_and_repeated_build_preserves_prose(self):
        import _gen_faq_from_qa as faq
        from html import escape
        payload='</script><img src="x" onerror="window.__injected=1">'
        with tempfile.TemporaryDirectory() as directory:
            page=Path(directory)/'fixture.html'
            body='<body><h2 id="faq">FAQ</h2><div class="qa"><h3>'+escape(payload)+'</h3><p>Fixture answer long enough.</p></div></body>'
            page.write_text('<html><head></head>'+body+'</html>',encoding='utf8')
            self.assertEqual(faq.process(page),1)
            first=page.read_text(encoding='utf8');self.assertIn(body,first)
            self.assertNotIn('<img',first)
            raw=re.search(r'<script\b[^>]*>(.*?)</script>',first,re.S)[1]
            self.assertEqual(json.loads(raw)['mainEntity'][0]['name'],payload)
            self.assertEqual(faq.process(page),0)
            self.assertEqual(page.read_text(encoding='utf8'),first)

    def test_collapsible_overview_faq_items_are_extracted(self):
        import _gen_faq_from_qa as faq
        src=('<h2 id="faq">FAQ</h2><div class="dn-faq">'
             '<details class="dn-faq-item"><summary><h3 id="q1">Will it go away?</h3></summary>'
             '<p>It is chronic but can be well controlled.</p></details>'
             '<details class="dn-faq-item"><summary><h3>Diet?</h3></summary><p>Most people need no diet.</p></details>'
             '</div><h2 id="refs">Refs</h2><div class="qa"><h3>Out of scope</h3><p>Not part of the FAQ section.</p></div>')
        self.assertEqual(faq.extract(src),[
            {'q':'Will it go away?','a':'It is chronic but can be well controlled.'},
            {'q':'Diet?','a':'Most people need no diet.'}])

    def test_authoring_details_faq_uses_safe_json_without_changing_values(self):
        # This older authoring helper replaces stdout at import. Run its real
        # extractor/injector in a child so it cannot close the test runner's IO.
        code = '''import json
import _gen_faqpage_jsonld as faq
source='<html><head></head><body><article><details><summary>&lt;/script&gt;&lt;img src=x&gt;</summary><p>A literal answer long enough.</p></details></article></body></html>'
items=faq.extract_faqs(source)
first,_=faq.inject(source,items)
second,_=faq.inject(first,items)
print(json.dumps({'html':first,'stable':first==second,'question':items[0]['q']}))
'''
        result=subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,
                              text=True,encoding='utf8',timeout=15,check=True)
        fixture=json.loads(result.stdout)
        self.assertTrue(fixture['stable'])
        self.assertNotIn('<img',fixture['html'])
        body=re.search(r'<script\b[^>]*>(.*?)</script>',fixture['html'],re.S)[1]
        self.assertEqual(json.loads(body)['mainEntity'][0]['name'],fixture['question'])

    def test_python312_read_text_interface_and_crlf(self):
        # Exercise the production path with the read_text API available in CI.
        original = Path.read_text

        def read_text_312(path, encoding=None, errors=None):
            return original(path, encoding=encoding, errors=errors)

        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / 'probe.html'
            page.write_bytes('<p>中文</p>\r\n'.encode())
            with patch.object(Path, 'read_text', read_text_312):
                raw, units = translate.units(page)
            self.assertTrue(raw.endswith('\r\n'))
            self.assertEqual(len(units), 1)

    def test_functional_markup_survives(self):
        cases = [
            ('<a href="/tools">工具</a>', 'Tools', False),
            ('<a href="/tools">工具</a>', '<a href="/elsewhere">Tools</a>', False),
            ('<a href="/tools">工具</a>', '<a href="/en/tools">Tools</a>', True),
            ('<span id="dose">說明</span>', '<span>Notes</span>', False),
            ('<span id="dose">說明</span>', '<em id="dose">Notes</em>', False),
            ('<label for="score">分數</label>', '<label>Score</label>', False),
            ('<button type="button">按下</button>', 'Click', False),
            ('<a href="/tools">工具</a>', '<!-- <a href="/tools">Tools</a> -->', False),
            ('<a href="/tools">一</a><a href="/tools">二</a>',
             '<a href="/tools">One</a>', False),
            ('<a href="mailto:a@example.com?subject=回饋&amp;cc=b@example.com">回饋</a>',
             '<a href="mailto:a@example.com?cc=b@example.com&amp;subject=Feedback">Feedback</a>', True),
            ('<a href="mailto:a@example.com?subject=回饋">回饋</a>',
             '<a href="mailto:other@example.com?subject=Feedback">Feedback</a>', False),
        ]
        for zh, en, accepted in cases:
            with self.subTest(en=en):
                self.assertEqual(not translate.refuse_reason(zh, en), accepted)

    def test_cli_injection_and_mirror(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'data'
            data.mkdir()
            source = '<p >說明<a href="/tools">工具</a></p>\r\n<p>中文</p>'
            page = root / 'probe.html'
            page.write_bytes(source.encode())
            table = {'strings': [
                {'zh': '說明<a href="/tools">工具</a>', 'en': 'See tools'},
                {'zh': '中文', 'en': 'still 中文'},
            ]}
            dest = data / 'ui-probe.json'
            dest.write_text(json.dumps(table), encoding='utf-8')
            with patch.object(translate, 'ROOT', root), patch.object(translate, 'DATA', data):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(translate.cmd_inject(['probe.html']), 1)
                self.assertEqual(page.read_bytes(), source.encode())
                table['strings'][0]['en'] = 'See <a href="/tools">tools</a>'
                dest.write_text(json.dumps(table), encoding='utf-8')
                with contextlib.redirect_stdout(io.StringIO()):
                    # Valid entries can apply, but any refusal still fails.
                    self.assertEqual(translate.cmd_inject(['probe.html']), 1)
                mirror = DataEnRenderer().render(page.read_text(encoding='utf-8'))
                self.assertIn('See <a href="/tools">tools</a>', mirror)
                self.assertEqual(page.read_bytes().count(b'\r\n'), 1)
                # Intentionally empty work is not an invalid translation.
                table['strings'][1]['en'] = ''
                dest.write_text(json.dumps(table), encoding='utf-8')
                before = page.read_bytes()
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(translate.cmd_inject(['probe.html']), 0)
                self.assertEqual(page.read_bytes(), before)

    def test_existing_translations(self):
        # The glossary closing note intentionally contains nine cards and must
        # still be refused. All other filled production entries remain valid.
        for name in ('tools', 'glossary'):
            entries = json.loads((ROOT / f'data/translations/ui-{name}.json').read_text(encoding='utf-8'))['strings']
            for entry in entries:
                if not entry['en'].strip():
                    continue
                with self.subTest(page=name, zh=entry['zh'][:45]):
                    reason = translate.refuse_reason(entry['zh'], entry['en'])
                    if 'gloss-card' in entry['zh']:
                        self.assertTrue(reason)
                    else:
                        self.assertEqual(reason, '')


class SmokeTransportTests(unittest.TestCase):
    def response(self, content=b'page',status=200):
        response = io.BytesIO(content)
        response.status = status
        response.headers = {'content-type': 'text/html'}
        return response

    def connection(self,response=None,failure=None):
        connection=Mock()
        connection.getresponse.side_effect=failure
        connection.getresponse.return_value=response
        return connection

    def test_transient_failure_then_fresh_response(self):
        for failure in (ConnectionResetError(), TimeoutError(), http.client.IncompleteRead(b'half')):
            with self.subTest(failure=type(failure).__name__):
                connections=[self.connection(failure=failure),self.connection(self.response())]
                with patch.object(smoke.http.client, 'HTTPConnection', side_effect=connections) as request:
                    with patch.object(smoke.time, 'sleep'):
                        self.assertEqual(smoke.fetch('http://127.0.0.1:1', '/'), ('page', 'text/html'))
                    self.assertEqual(request.call_count, 2)
                    for connection in connections:
                        connection.close.assert_called_once()
                        connection.request.assert_called_once_with('GET','/',headers={'Connection':'keep-alive'})

    def test_persistent_failure_stops(self):
        connections=[self.connection(failure=ConnectionResetError()) for _ in range(3)]
        with patch.object(smoke.http.client, 'HTTPConnection', side_effect=connections) as request:
            with patch.object(smoke.time, 'sleep'), self.assertRaises(AssertionError):
                smoke.fetch('http://127.0.0.1:1', '/')
            self.assertEqual(request.call_count, 3)
        for connection in connections:connection.close.assert_called_once()

    def test_http_error_is_not_retried(self):
        for code in (301,404,500):
            connection=self.connection(self.response(status=code))
            with patch.object(smoke.http.client, 'HTTPConnection', return_value=connection) as request:
                with self.assertRaisesRegex(AssertionError, f'HTTP {code}'):
                    smoke.fetch('http://127.0.0.1:1', '/')
                self.assertEqual(request.call_count, 1)
                connection.close.assert_called_once()

    def test_external_target_is_rejected_before_connection(self):
        with patch.object(smoke.http.client,'HTTPConnection') as request:
            for base in ('https://127.0.0.1','http://example.invalid','http://user@127.0.0.1'):
                with self.assertRaises(AssertionError):smoke.fetch(base,'/')
            request.assert_not_called()

    def test_content_contract_still_rejects_missing_runtime(self):
        connection=self.connection(self.response(b'wrong page'))
        with patch.object(smoke.http.client,'HTTPConnection',return_value=connection) as request:
            body,_=smoke.fetch('http://127.0.0.1:1','/')
            self.assertEqual(smoke.assert_contains('probe',body,['required runtime']),['probe: missing required runtime'])
            self.assertEqual(request.call_count,1)


@unittest.skipUnless(os.name == 'nt', 'PowerShell wrapper runs on Windows')
class ReviewSessionTests(unittest.TestCase):
    sid = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
    other = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

    def run_wrapper(self, recorded=None, returned=None, mode='resume', explicit=None, count=1, rc=0, actual_model='gpt-6.3-astra', actual_effort='medium', actual_sandbox='read-only', legacy_profile=False, retry_after_failure=False, from_subdir=False):
        shell = shutil.which('pwsh') or shutil.which('powershell')
        self.assertIsNotNone(shell)
        with tempfile.TemporaryDirectory() as directory:
            # Non-ASCII like the real checkout (...\程式\user-main): Windows PowerShell 5.1
            # decodes native output with the console code page, so path bugs only show here.
            root = Path(directory) / '程式'
            root.mkdir()
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            subprocess.run(['git', '-C', str(root), '-c', 'user.name=Fixture', '-c',
                            'user.email=fixture@example.invalid', 'commit', '--allow-empty', '-qm', 'fixture'], check=True)
            tools = root / 'tools'
            tools.mkdir()
            wrapper = tools / 'codex_review.ps1'
            wrapper.write_text((ROOT / 'tools/codex_review.ps1').read_text(encoding='utf-8-sig'), encoding='utf-8-sig')
            shutil.copyfile(ROOT / 'tools/codex_review_identity.py', tools / 'codex_review_identity.py')
            state = root / '.codex-review'
            state.mkdir()
            if recorded is not None:
                (state / 'last_session_id').write_text(recorded)
            (state / 'last_pass').write_text(str(count))
            (state / 'usage.tsv').write_text(
                'timestamp\trepository\tmode\tmodel\teffort\tbase_ref\tsession_id\ttokens_used\tresult\tfindings\tpass\n'
                f"now\tfixture\tdeep\t{'gpt-6.1-sol' if legacy_profile else 'gpt-6.3-astra'}\t{'xhigh' if legacy_profile else 'medium'}\tHEAD\t{recorded}\t0\tREQUEST_CHANGES\t1\t{count}\n")
            events = [{'type': 'turn.completed', 'usage': {'input_tokens': 3, 'output_tokens': 2}}]
            if returned is not None:
                events.insert(0, {'type': 'thread.started', 'thread_id': returned})
            (root / 'events.txt').write_text('\n'.join(json.dumps(e) for e in events))
            sessions = root / 'sessions'
            sessions.mkdir()
            fixture_sid = returned if returned and len(returned) == 36 else self.sid
            fixture_records = [
                {'type': 'session_meta', 'payload': {'id': fixture_sid, 'cwd': str(root)}},
                {'type': 'turn_context', 'timestamp': '2026-01-01T00:00:00Z', 'payload': {
                    'cwd': str(root), 'model': actual_model, 'effort': actual_effort,
                    'sandbox_policy': {'type': actual_sandbox}, 'turn_id': 'fixture-turn'}}]
            (root / 'session-template.json').write_text(json.dumps(fixture_records))
            session_path = sessions / f'rollout-{fixture_sid}.jsonl'
            driver = root / 'driver.ps1'
            driver.write_text('''
function python {
    $all = @($args) + @('--session-directory', (Join-Path $env:REVIEW_TEST_ROOT 'sessions'))
    & $env:REVIEW_TEST_PYTHON @all
}
function codex {
    'called' | Set-Content (Join-Path $env:REVIEW_TEST_ROOT 'called.txt')
    $args | ConvertTo-Json -Compress | Set-Content (Join-Path $env:REVIEW_TEST_ROOT 'called-args.json') -Encoding utf8
    [string]$env:GIT_CONFIG_PARAMETERS | Set-Content (Join-Path $env:REVIEW_TEST_ROOT 'called-env.txt') -Encoding utf8
    # Windows PowerShell 5.1 emits a JSON array as one object; PowerShell 7
    # enumerates it. Unroll explicitly so both shells see two records.
    $parsed = Get-Content (Join-Path $env:REVIEW_TEST_ROOT 'session-template.json') -Raw | ConvertFrom-Json
    $records = @($parsed | ForEach-Object { $_ })
    $records[1].timestamp = [DateTimeOffset]::UtcNow.ToString('o')
    $records[1].payload.cwd = [string](Get-Location)
    $records | ForEach-Object { $_ | ConvertTo-Json -Depth 10 -Compress } |
        Set-Content -LiteralPath $env:REVIEW_TEST_SESSION -Encoding utf8
    $index = [array]::IndexOf($args, '-o')
    'APPROVE' | Set-Content -LiteralPath $args[$index + 1]
    Get-Content (Join-Path $env:REVIEW_TEST_ROOT 'events.txt')
    $global:LASTEXITCODE = [int]$env:REVIEW_TEST_RC
}
& (Join-Path $env:REVIEW_TEST_ROOT 'tools/codex_review.ps1') $env:REVIEW_TEST_MODE $env:REVIEW_TEST_ARG
$code = $LASTEXITCODE
# The wrapper runs in this session: its safe.directory entry must not leak out.
if ($env:GIT_CONFIG_PARAMETERS) { exit 97 }
exit $code
''', encoding='utf-8-sig')
            env = dict(os.environ, REVIEW_TEST_ROOT=str(root), REVIEW_TEST_MODE=mode, REVIEW_TEST_ARG=explicit or ('HEAD' if mode != 'resume' else ''), REVIEW_TEST_RC=str(rc), REVIEW_TEST_PYTHON=sys.executable, REVIEW_TEST_SESSION=str(session_path),
                       # Route the wrapper to the fake `codex` function above
                       # instead of the highest-version CLI on this machine.
                       CODEX_REVIEW_CLI='codex')
            cwd = root / 'nested' if from_subdir else root
            cwd.mkdir(exist_ok=True)
            result = subprocess.run([shell, '-NoProfile', '-File', str(driver)], cwd=cwd,
                                    env=env, capture_output=True, text=True, errors='replace')
            if retry_after_failure:
                self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
                self.assertEqual((state / 'last_session_id').read_text(), self.sid)
                self.assertEqual((state / 'last_pass').read_text().strip(), str(count))
                env['REVIEW_TEST_RC'] = '0'
                result = subprocess.run([shell, '-NoProfile', '-File', str(driver)], cwd=cwd,
                                        env=env, capture_output=True, text=True, errors='replace')
            if (root / 'called-args.json').exists():
                args = json.loads((root / 'called-args.json').read_text(encoding='utf-8-sig'))
                self.assertEqual(args[args.index('--model') + 1], 'gpt-6.3-astra')
                self.assertIn('model_reasoning_effort=medium', args)
                if os.name == 'nt':
                    self.assertIn('windows.sandbox=unelevated', args)
                top = subprocess.run(['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
                                     capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()
                self.assertEqual((root / 'called-env.txt').read_text(encoding='utf-8-sig').strip(),
                                 f"'safe.directory'='{top}'")
                self.assertIn('--json', args)
                self.assertIn('COMPLETE', args[-1])
            session_file = state / 'last_session_id'
            return (result.returncode, (root / 'called.txt').exists(),
                    session_file.read_text() if session_file.exists() else None,
                    (state / 'last_pass').read_text(), result.stdout + result.stderr)

    def test_resume_from_subdirectory_keeps_repository_context(self):
        result = self.run_wrapper(recorded=self.sid, returned=self.sid, from_subdir=True)
        self.assertEqual(result[0], 0, result[-1])
        self.assertEqual(result[2:4], (self.sid, '2'))

    def test_failed_resume_then_successful_retry_keeps_same_session(self):
        result = self.run_wrapper(recorded=self.sid, returned=self.sid, rc=1, count=3,
                                  retry_after_failure=True)
        self.assertEqual(result[0], 0, result[-1])
        self.assertEqual(result[2:4], (self.sid, '4'))

    def test_wrong_actual_model_effort_or_sandbox_never_approves(self):
        for changes in ({'actual_model': 'gpt-5.5'}, {'actual_effort': 'high'},
                        {'actual_sandbox': 'workspace-write'}):
            with self.subTest(changes=changes):
                result = self.run_wrapper(recorded=self.sid, returned=self.sid, **changes)
                self.assertEqual(result[0], 4, result[-1])
                self.assertEqual(result[2:4], (self.sid, '1'))

    def test_old_profile_never_resumes_or_upgrades_old_approval(self):
        result = self.run_wrapper(recorded=self.sid, returned=self.sid, legacy_profile=True)
        self.assertEqual(result[0], 64, result[-1])
        self.assertFalse(result[1])
        self.assertEqual(result[2:4], (self.sid, '1'))

    def test_invalid_record_never_launches_cli(self):
        result = self.run_wrapper(recorded='-' * 36, returned=self.sid)
        self.assertEqual(result[0], 64, result[-1])
        self.assertFalse(result[1])

    def test_wrong_or_missing_returned_identity_preserves_state(self):
        for returned in (self.other, None, '-' * 36, self.sid + 'x'):
            with self.subTest(returned=returned):
                result = self.run_wrapper(recorded=self.sid, returned=returned)
                self.assertEqual(result[0], 4, result[-1])
                self.assertEqual(result[2:4], (self.sid, '1'))

    def test_same_identity_case_insensitive_and_more_than_two_rounds(self):
        result = self.run_wrapper(recorded=self.sid, returned=self.sid, explicit=self.sid.upper(), count=2)
        self.assertEqual(result[0], 0, result[-1])
        self.assertEqual(result[2:4], (self.sid, '3'))

    def test_failed_cli_does_not_advance_or_overwrite(self):
        result = self.run_wrapper(recorded=self.sid, returned=self.other, rc=1)
        self.assertEqual(result[0], 4, result[-1])
        self.assertEqual(result[2:4], (self.sid, '1'))

    def test_first_pass_requires_valid_metadata(self):
        for returned in (None, '-' * 36):
            result = self.run_wrapper(mode='deep', returned=returned)
            self.assertEqual(result[0], 4, result[-1])
            self.assertEqual(result[2:4], (None, '0'))
        result = self.run_wrapper(mode='deep', returned=self.sid)
        self.assertEqual(result[0], 0, result[-1])
        self.assertEqual(result[2:4], (self.sid, '1'))


class ReviewCliUnicodePathTests(unittest.TestCase):
    """Automatic CLI selection must return a non-ASCII path intact.

    The wrapper suites pin CODEX_REVIEW_CLI and so never run this branch. Here
    the real Resolve-Cli from tools/codex_review.ps1 runs against a stand-in
    `which` helper that prints with Python's default (locale) encoding, under
    a console code page that differs from UTF-8.
    """
    CLI = 'C:/Users/\u9673\u7fca\u5609/AppData/Local/OpenAI/Codex/bin/x/codex.exe'

    @unittest.skipUnless(os.name == 'nt', 'Windows PowerShell 5.1 code-page behaviour')
    def test_resolve_cli_keeps_unicode_path(self):
        shell = shutil.which('powershell')
        self.assertIsNotNone(shell)
        source = (ROOT / 'tools/codex_review.ps1').read_text(encoding='utf-8-sig')
        start = source.index('function Resolve-Cli {')
        end = source.index('function Test-SessionId', start)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'codex_review_identity.py').write_text(
                'import sys\nassert sys.argv[1:] == ["which"], sys.argv\n'
                f'print({self.CLI!r})\nprint("codex-cli 0.0.0")\n', encoding='utf-8')
            out = root / 'cli.txt'
            script = root / 'probe.ps1'
            script.write_text(
                "function Die([string]$Msg) { [Console]::Error.WriteLine($Msg); exit 64 }\n"
                f"$Python = '{sys.executable}'\n$ScriptDir = '{root}'\n"
                + source[start:end]
                + f"\n$cli = Resolve-Cli\n[IO.File]::WriteAllText('{out}', $cli, (New-Object System.Text.UTF8Encoding $false))\n",
                encoding='utf-8-sig')
            env = {k: v for k, v in os.environ.items()
                   if k not in ('PYTHONUTF8', 'PYTHONIOENCODING', 'CODEX_REVIEW_CLI')}
            result = subprocess.run([shell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)],
                                    env=env, capture_output=True, text=True, errors='replace')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(out.read_text(encoding='utf-8'), self.CLI)


class ReviewCliShimTests(unittest.TestCase):
    """PR #164 round 3 (P2): a bare CODEX_REVIEW_CLI=codex resolving to npm's codex.cmd."""

    @unittest.skipUnless(os.name == 'nt', 'PowerShell PATHEXT resolution')
    def test_bare_name_resolving_to_a_batch_shim_is_rejected(self):
        shell = shutil.which('powershell')
        self.assertIsNotNone(shell)
        source = (ROOT / 'tools/codex_review.ps1').read_text(encoding='utf-8-sig')
        start = source.index('function Resolve-Cli {')
        end = source.index('function Test-SessionId', start)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'zzcodexshim.cmd').write_text('@echo off\n', encoding='utf-8')
            (root / 'zzcodexnative.exe').write_bytes(b'')
            script = root / 'probe.ps1'
            script.write_text(
                "function Die([string]$Msg) { [Console]::Error.WriteLine($Msg); exit 64 }\n"
                + source[start:end] + "\n$null = Resolve-Cli\nexit 0\n", encoding='utf-8-sig')
            for cli, code in (('zzcodexshim', 64), ('zzcodexnative', 0)):
                with self.subTest(cli=cli):
                    env = {**os.environ, 'CODEX_REVIEW_CLI': cli,
                           'PATH': str(root) + os.pathsep + os.environ.get('PATH', '')}
                    result = subprocess.run([shell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)],
                                            env=env, capture_output=True, text=True, errors='replace')
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)


class ReviewCliSelectionTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        self.addCleanup(sys.path.remove, str(ROOT / 'tools'))
        import codex_review_identity
        self.identity = codex_review_identity

    def test_version_order_prefers_newer_cli_over_older_release(self):
        key = self.identity.version_key
        self.assertGreater(key('codex-cli 0.162.0-alpha.17.2'), key('codex-cli 0.155.1'))
        self.assertGreater(key('codex-cli 0.162.0'), key('codex-cli 0.162.0-alpha.17.2'))
        self.assertGreater(key('codex-cli 0.162.0-alpha.17.10'), key('codex-cli 0.162.0-alpha.17.2'))
        self.assertLess(key('not a version'), key('codex-cli 0.0.1'))
        # 2026-11: npm 0.169.1 ran gpt-6.2-astra; the bundled 0.163.0-alpha did not.
        self.assertGreater(key('codex-cli 0.169.1'), key('codex-cli 0.163.0-alpha.10.2'))
        # 2026-12-12: gpt-6.3-astra needs 0.177.3; 0.169.1 is rejected.
        self.assertGreater(key('codex-cli 0.177.3'), key('codex-cli 0.169.1'))

    def test_discovery_never_runs_a_cli_from_the_current_directory(self):
        """PR #164 round 5 (P1): shutil.which on Windows searches the current directory,
        which during a backfill is the reviewed worktree."""
        name = 'codex.exe' if os.name == 'nt' else 'codex'
        with tempfile.TemporaryDirectory() as directory:
            cwd, bin_dir = Path(directory) / 'reviewed', Path(directory) / 'bin'
            cwd.mkdir()
            bin_dir.mkdir()
            reviewed_bin = cwd / 'bin'
            reviewed_bin.mkdir()
            for path in (cwd / name, reviewed_bin / name, bin_dir / name):
                path.write_bytes(b'')
                path.chmod(0o755)
            previous = os.getcwd()
            os.chdir(cwd)
            try:
                # PR #164 round 6 (P1): an absolute PATH entry inside the reviewed
                # worktree (CODEX_REVIEW_REPO) is skipped as well.
                with patch.dict(os.environ, {'PATH': os.pathsep.join(['.', '', str(reviewed_bin), str(bin_dir)]),
                                             'LOCALAPPDATA': str(Path(directory) / 'none'),
                                             'CODEX_REVIEW_REPO': str(cwd)}):
                    found = self.identity.codex_candidates()
                    self.assertEqual(self.identity.path_lookup(name), str(bin_dir / name))
            finally:
                os.chdir(previous)
        self.assertEqual([os.path.normcase(p) for p in found], [os.path.normcase(str(bin_dir / name))])

    @unittest.skipIf(os.name == 'nt', 'POSIX execute permission')
    def test_discovery_skips_a_non_executable_file(self):
        """PR #164 round 6 (P2): like shutil.which, keep searching past a non-executable codex."""
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory) / 'a', Path(directory) / 'b'
            for folder, mode in ((first, 0o644), (second, 0o755)):
                folder.mkdir()
                (folder / 'codex').write_bytes(b'')
                (folder / 'codex').chmod(mode)
            with patch.dict(os.environ, {'PATH': os.pathsep.join([str(first), str(second)])}):
                self.assertEqual(self.identity.path_lookup('codex'), str(second / 'codex'))

    @unittest.skipUnless(os.name == 'nt', 'Windows npm shim layout')
    def test_npm_shim_is_followed_to_its_native_binary(self):
        """PR #164: cmd.exe cut the multi-line prompt passed through npm's codex.cmd."""
        with tempfile.TemporaryDirectory() as directory:
            npm = Path(directory) / 'npm'
            native = (npm / 'node_modules/@openai/codex/node_modules/@openai/codex-win32-x64'
                      / 'vendor/x86_64-pc-windows-msvc/bin/codex.exe')
            native.parent.mkdir(parents=True)
            native.write_bytes(b'')
            shim = npm / 'codex.cmd'
            shim.write_text('@echo off\n', encoding='utf-8')
            hits = {'codex.cmd': str(shim), 'codex.exe': None, 'codex': None}
            with patch.dict(os.environ, {'LOCALAPPDATA': str(Path(directory) / 'none')}), \
                    patch.object(self.identity, 'path_lookup', side_effect=hits.get):
                found = self.identity.codex_candidates()
        self.assertEqual([os.path.normcase(p) for p in found], [os.path.normcase(str(native))])

    def test_highest_runnable_version_wins_and_none_fails_closed(self):
        versions = {'old': 'codex-cli 0.155.1', 'new': 'codex-cli 0.162.0-alpha.17.2', 'broken': ''}
        with patch.object(self.identity, 'codex_candidates', return_value=['old', 'new', 'broken']), \
                patch.object(self.identity, 'cli_version', side_effect=versions.get):
            self.assertEqual(self.identity.find_codex(), ('new', versions['new']))
        with patch.object(self.identity, 'codex_candidates', return_value=['broken']), \
                patch.object(self.identity, 'cli_version', side_effect=versions.get):
            with self.assertRaises(ValueError):
                self.identity.find_codex()


class EnglishReturnLinkTests(unittest.TestCase):
    def test_static_return_link_targets_original_page(self):
        from _gen_en_pages import transform
        from html.parser import HTMLParser
        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag == 'a' and dict(attrs).get('id') == 'dn-en-banner-zh':
                    self.link = dict(attrs)
        source = '<html lang="zh-Hant"><head><title>Example</title></head><body><main id="main-content"><h1 data-en="Example">範例</h1></main><script src="/blog/blog-shared.min.js" defer></script></body></html>'
        for zh, en in [('/', '/en'), ('/blog', '/en/blog'), ('/tools', '/en/tools'), ('/glossary', '/en/glossary'), ('/blog/example', '/en/blog/example')]:
            with self.subTest(zh=zh):
                parser = Links(); parser.feed(transform(source, zh, en))
                self.assertEqual(parser.link['href'], zh)

    def test_return_map_uses_existing_primary_anchors(self):
        from _gen_en_pages import chinese_fragment_map
        source = '<div id="proseZh"><h2 id="dx">診斷</h2><h2 id="care">照顧</h2></div><div id="proseEn" style="display:none"><h2 id="en-dx">Diagnosis</h2><h2 id="en-foreign">Other</h2></div><script>"<h2 id=\"foreign\">fake</h2>"</script>'
        english = '<h2 id="en-dx">Diagnosis</h2><h2 id="care-en">Care</h2><h2 id="en-foreign">Other</h2><h2 id="care">Shared</h2>'
        self.assertEqual(chinese_fragment_map(source, english), {'en-dx': 'dx', 'care-en': 'care'})

    def test_ambiguous_fragment_names_are_not_guessed(self):
        from _gen_en_pages import chinese_fragment_map
        self.assertEqual(chinese_fragment_map('<h2 id="x-en">A</h2><h2 id="en-x">B</h2>', '<h2 id="en-x-en">C</h2>'), {})

    def test_english_bootstrap_uses_the_maintained_locale_asset(self):
        from _gen_en_pages import EN_LANG_BOOTSTRAP
        self.assertIn('/assets/inline/en-locale-banner.js', EN_LANG_BOOTSTRAP)
        self.assertNotIn('location.pathname', EN_LANG_BOOTSTRAP)


class MedicalEntityConsistencyTests(unittest.TestCase):
    def test_about_replacement_handles_quoted_delimiters_and_escaped_quotes(self):
        from _normalize_medical_codes import update_article_about
        from _json_html import script_json
        replacement = {'@type': 'Thing', 'name': 'Nonmedical fixture'}
        for value in ('Example } value', 'Example { value', 'Example ] value',
                      'Example [ value', 'Quote " then } and ]',
                      'Backslash \\ then " [ and {', 'Final backslash \\',
                      'Nested-looking [{"key": "]}"}]'):
            for about in ({'name': value}, [{'name': value}],
                          [{'name': value, 'nested': {'items': [1, 2]}}]):
                with self.subTest(value=value, about=about):
                    original = {'@type': 'MedicalWebPage', 'about': about,
                                'description': 'Keep all other values'}
                    source = '<script type="application/ld+json">' + script_json(original) + '</script>'
                    actual, changed = update_article_about(source, [replacement], [])
                    self.assertTrue(changed)
                    decoded = json.loads(actual.split('>', 1)[1].rsplit('<', 1)[0])
                    self.assertEqual(decoded, {**original, 'about': replacement})
                    self.assertEqual(update_article_about(actual, [replacement], []), (actual, False))

    def test_about_replacement_preserves_surrounding_blocks_and_literal_values(self):
        from _normalize_medical_codes import update_article_about
        from _json_html import script_json
        first = {'@type': 'MedicalWebPage', 'about': {'name': 'Original } text'},
                 'description': 'Literal "about":{ and quoted ] } stay intact'}
        second = {'@type': 'Article', 'about': [{'name': 'Original ] text'}],
                  'headline': 'Unchanged headline'}
        prefix = '<html><head><!-- unchanged -->'
        divider = '</script><meta name="fixture" content="keep"><script type="application/ld+json">'
        suffix = '</script></head><body><p>Unchanged visible prose &amp; markup.</p></body></html>'
        source = prefix + '<script type="application/ld+json">' + script_json(first) + divider + script_json(second) + suffix
        things = [{'@type': 'Thing', 'name': '</script> ] } literal'},
                  {'@type': 'Thing', 'name': 'Second nonmedical fixture'}]
        actual, changed = update_article_about(source, things, [])
        self.assertTrue(changed)
        expected = prefix + '<script type="application/ld+json">' + script_json({**first, 'about': things}) + divider + script_json({**second, 'about': things}) + suffix
        self.assertEqual(actual, expected)
        self.assertEqual(actual.count('</script>'), 2)
        self.assertEqual(update_article_about(actual, things, []), (actual, False))

    def test_condition_identity_links_use_verified_matching_entities(self):
        # Primary Wikidata identity audit, 2026-10-02: e.g. Q864350 is a
        # ropeway, Q188601 a bird, Q83320 nitric acid. A syntactically valid
        # URL must not claim these are the article's diagnosis. Unknown links
        # are omitted until the condition identity is independently verified.
        from _normalize_medical_codes import SLUG_CONDITIONS
        verified = {'Actinic keratosis': ['https://www.wikidata.org/wiki/Q422225']}
        for slug, conditions in SLUG_CONDITIONS.items():
            for condition in conditions:
                with self.subTest(slug=slug, condition=condition['name']):
                    self.assertEqual(condition.get('sameAs', []), verified.get(condition['name'], []))

    def test_same_named_conditions_use_one_entity_across_articles(self):
        from _normalize_medical_codes import SLUG_CONDITIONS
        names = {}
        for conditions in SLUG_CONDITIONS.values():
            for condition in conditions:
                names.setdefault(condition['name'].casefold(), set()).update(condition.get('sameAs', []))
        for name, entities in names.items():
            with self.subTest(name=name):
                self.assertLessEqual(len(entities), 1)

    def test_actinic_keratosis_points_to_the_verified_condition_entity(self):
        # Primary entity: https://www.wikidata.org/wiki/Q422225 (2026-10-02).
        # Q934820 is David Douglas Duncan; Q576550 is Xiph.Org Foundation.
        from _normalize_medical_codes import SLUG_CONDITIONS
        found = [condition for conditions in SLUG_CONDITIONS.values() for condition in conditions
                 if condition['name'] == 'Actinic keratosis']
        self.assertEqual(len(found), 2)
        for condition in found:
            self.assertEqual(condition['sameAs'], ['https://www.wikidata.org/wiki/Q422225'])

    def test_articles_do_not_advertise_unimplemented_mathml(self):
        from _normalize_schema import ACCESSIBILITY_FEATURES
        self.assertNotIn('MathML', ACCESSIBILITY_FEATURES)


class LegacyRemoteCIVerifierTests(unittest.TestCase):
    def test_default_old_invocation_requires_formal_main_policy(self):
        import _verify_remote_ci as entry
        with patch.object(entry.subprocess, 'run', return_value=Mock(returncode=0)) as run:
            self.assertEqual(entry.main(['a' * 40]), 0)
        self.assertEqual(run.call_args.args[0], [sys.executable, str(ROOT / '_delivery.py'),
                         'verify', 'a' * 40, '--phase', 'main', '--wait', '1800'])
        self.assertEqual(run.call_args.kwargs['cwd'], ROOT)

    def test_candidate_requires_explicit_scope_and_preserves_bounded_wait(self):
        import _verify_remote_ci as entry
        with patch.object(entry.subprocess, 'run', return_value=Mock(returncode=0)) as run:
            self.assertEqual(entry.main(['a' * 40, '--phase', 'candidate', '--wait', '0']), 0)
        self.assertEqual(run.call_args.args[0][-4:], ['--phase', 'candidate', '--wait', '0'])

    def test_missing_failed_or_cancelled_policy_result_is_not_changed_to_success(self):
        import _verify_remote_ci as entry
        for code in (1, 2, 7, 130):
            with self.subTest(code=code), patch.object(entry.subprocess, 'run', return_value=Mock(returncode=code)):
                self.assertEqual(entry.main(['a' * 40]), code)

    def test_invalid_sha_never_starts_verification(self):
        import _verify_remote_ci as entry
        for sha in ('a' * 39, 'A' * 40, 'HEAD', 'a' * 40 + ';echo unsafe'):
            with self.subTest(sha=sha), patch.object(entry.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    entry.main([sha])
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()

    def test_unknown_scope_and_negative_wait_never_start_verification(self):
        import _verify_remote_ci as entry
        for args in (['--phase', 'preview'], ['--wait', '-1']):
            with self.subTest(args=args), patch.object(entry.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    entry.main(['a' * 40, *args])
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()

    def test_unavailable_shared_verifier_blocks_instead_of_reporting_green(self):
        import _verify_remote_ci as entry
        with patch.object(entry.subprocess, 'run', side_effect=OSError('isolated unavailable child')), contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(entry.main(['a' * 40]), 1)
        self.assertIn('DELIVERY BLOCKED', output.getvalue())


if __name__ == '__main__':
    unittest.main()
