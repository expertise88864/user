"""Offline regression tests for publication evidence. No real push/network."""
import unittest
import re
import io
import json
import subprocess
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch
import _delivery as d

SHA = "a" * 40


class DeliveryTests(unittest.TestCase):
    def test_hyperlink_failures_are_not_masked(self):
        source = (d.ROOT / '.github/workflows/hyperlink.yml').read_text(encoding='utf-8')
        self.assertNotIn('||', source)
        self.assertNotIn('continue-on-error:', source)
        self.assertIn('run: python _check_hyperlink.py', source)
        import _check_hyperlink as h
        from types import SimpleNamespace
        with patch.object(h, 'stage'), patch.object(h.subprocess, 'run', return_value=SimpleNamespace(returncode=2)):
            self.assertEqual(h.main(), 2)

    def test_hyperlink_routes_keep_unknown_targets_and_fragments(self):
        import _check_hyperlink as h
        text = '<a href="/tools#absent-fixture">x</a><a href="/nonexistent-fixture#bad">y</a>'
        rendered = h.routed_html(text, d.ROOT / 'index.html')
        self.assertIn('/tools.html#absent-fixture', rendered)
        self.assertIn('/nonexistent-fixture#bad', rendered)
        script = '<script>const s = \'<a href="/tools">\';</script>'
        self.assertEqual(h.routed_html(script, d.ROOT / 'index.html'), script)

    def test_hyperlink_redirect_destinations_resolve_to_files_with_fragments(self):
        import _check_hyperlink as h
        self.assertEqual(h.routed_target('/tools#absent-fixture'), '/tools.html#absent-fixture')
        self.assertEqual(h.routed_target('/nonexistent-fixture#bad'), '/nonexistent-fixture#bad')
        self.assertEqual(h.routed_target('https://example.com/x#y'), 'https://example.com/x#y')

    def test_hosted_smoke_is_required_on_main_but_not_candidate(self):
        entry = next(w for w in d.policy()['workflows'] if w['path'] == '.github/workflows/delivery.yml')
        def jobs(phase):
            return [{'name': name, 'status': 'completed',
                     'conclusion': 'skipped' if name in entry[phase + '_skips'] else 'success',
                     'steps': [{'name': step, 'status': 'completed', 'conclusion': 'success'}
                               for step in entry['steps'][name]['required']]}
                    for name in entry['jobs']]
        for phase in ('candidate', 'main'):
            d.assess_jobs(jobs(phase), entry['jobs'], entry[phase + '_skips'], entry['steps'], phase)
        main_jobs = jobs('main')
        smoke = next(j for j in main_jobs if j['name'] == 'Production smoke')
        for outcome in ('skipped', 'failure', 'cancelled', 'timed_out', None):
            smoke['conclusion'] = outcome
            with self.subTest(outcome=outcome), self.assertRaises(d.Blocked):
                d.assess_jobs(main_jobs, entry['jobs'], entry['main_skips'], entry['steps'], 'main')
        smoke['conclusion'] = 'success'
        smoke['steps'][0]['conclusion'] = 'skipped'
        with self.assertRaises(d.Blocked):
            d.assess_jobs(main_jobs, entry['jobs'], entry['main_skips'], entry['steps'], 'main')
        with self.assertRaises(d.Blocked):
            d.assess_jobs([j for j in main_jobs if j is not smoke], entry['jobs'], entry['main_skips'], entry['steps'], 'main')

    def test_production_smoke_rejects_stale_assets_and_checks_all_routes(self):
        from types import SimpleNamespace
        cfg = {**d.policy(), 'preview_paths': ['/']}
        class Response(io.BytesIO):
            status = 200
            headers = {'Content-Type': 'application/javascript'}
        def response(request, **kwargs):
            data = b'<title>Site</title><main>Content</main>' if request.full_url.endswith('/') else b'current'
            result = Response(data)
            result.url = request.full_url
            return result
        api = SimpleNamespace(get=lambda _: {'commit': {'sha': SHA}})
        with patch.object(d, 'deployment_url', return_value='https://exact.vercel.app'), \
                patch.object(d.urllib.request, 'urlopen', side_effect=response), \
                patch.object(d.subprocess, 'check_output', return_value=b'current') as expected:
            self.assertEqual(len(d.production_smoke(api, SHA, cfg)['smoke_routes']), 5)
            expected.return_value = b'previous'
            with self.assertRaises(d.Blocked):
                d.production_smoke(api, SHA, cfg)

    def test_cli_preserves_claude_gate_failure_and_stdin(self):
        cfg = {**d.policy(), "claude_hook": True}
        updates = f"HEAD {SHA} refs/heads/codex/test {'0'*40}\n"
        with patch.object(d, "policy", return_value=cfg), \
             patch.object(d.sys, "argv", ["_delivery.py", "pre-push"]), \
             patch.object(d.sys, "stdin", io.StringIO(updates)), \
             patch.object(d, "pre_push") as gate, \
             patch.object(d.subprocess, "run", return_value=subprocess.CompletedProcess([], 4)) as review:
            self.assertEqual(d.main(), 4)
            gate.assert_called_once_with([updates], "origin", cfg)
            self.assertEqual(review.call_args.args[0][1:4], ["tools/claude_diff_review.py", "push", "--remote-name"])
            self.assertEqual(review.call_args.kwargs["input"], updates)

    def test_failed_delivery_gate_never_reaches_claude_or_success(self):
        with patch.object(d, "policy", return_value={**d.policy(), "claude_hook": True}), \
             patch.object(d.sys, "argv", ["_delivery.py", "pre-push"]), \
             patch.object(d.sys, "stdin", io.StringIO("")), \
             patch.object(d, "pre_push", side_effect=d.Blocked("missing CI")), \
             patch.object(d.subprocess, "run") as review:
            self.assertEqual(d.main(), 1)
            review.assert_not_called()

    def test_author_intent_is_rechecked_after_a_successful_model_review(self):
        import _cms_delivery as cms
        import _site_settings_delivery as settings
        cfg = {**d.policy(), "claude_hook": True}
        lines = f"HEAD {SHA} refs/heads/main {'b'*40}\n"
        order = []
        with patch.object(d, "policy", return_value=cfg), \
             patch.object(d.sys, "argv", ["_delivery.py", "pre-push"]), \
             patch.object(d.sys, "stdin", io.StringIO(lines)), \
             patch.object(d, "pre_push", side_effect=lambda *args: order.append("CI")), \
             patch.object(d.subprocess, "run", side_effect=lambda *args, **kwargs: (order.append("review") or subprocess.CompletedProcess([], 0))), \
             patch.object(d, "API"), patch.object(d, "clean"), \
             patch.object(cms, "verify", side_effect=lambda *args: order.append("intent")), \
             patch.object(settings, "verify", side_effect=lambda *args: order.append("settings")):
            self.assertEqual(d.main(), 0)
        self.assertEqual(order, ["CI", "review", "intent", "settings"])

    def test_green_ci_does_not_replace_current_author_intent(self):
        from types import SimpleNamespace
        import _cms_delivery as cms
        cfg = {"repository": "expertise88864/user", "cms_author_intent": True, "site_settings_author_intent": True,
               "workflows": [{"path": ".github/workflows/ci.yml", "jobs": ["test"], "steps": {"test": {"required": ["check"]}}}]}
        run = {"id": 1, "path": ".github/workflows/ci.yml", "event": "push", "head_branch": "codex/test",
               "head_sha": SHA, "status": "completed", "conclusion": "success", "html_url": "https://github.com/example/run"}
        jobs = [{"id": 2, "name": "test", "status": "completed", "conclusion": "success",
                 "steps": [{"name": "check", "status": "completed", "conclusion": "success"}]}]
        api = SimpleNamespace(pages=lambda path, key: [run] if key == "workflow_runs" else jobs)
        with patch.object(cms, "verify", side_effect=ValueError("author cancelled")) as live:
            with self.assertRaisesRegex(d.Blocked, "author intent"):
                d.verify(SHA, "candidate", cfg, api)
            live.assert_called_once_with(SHA, api)

    def test_green_ci_does_not_replace_current_settings_approval(self):
        from types import SimpleNamespace
        import _cms_delivery as cms
        import _site_settings_delivery as settings
        cfg={"repository":"expertise88864/user","cms_author_intent":True,"site_settings_author_intent":True,
             "workflows":[{"path":".github/workflows/ci.yml","jobs":["test"],"steps":{"test":{"required":["check"]}}}]}
        run={"id":1,"path":".github/workflows/ci.yml","event":"push","head_branch":"codex/test","head_sha":SHA,
             "status":"completed","conclusion":"success","html_url":"https://github.com/example/run"}
        jobs=[{"id":2,"name":"test","status":"completed","conclusion":"success","steps":[{"name":"check","status":"completed","conclusion":"success"}]}]
        api=SimpleNamespace(pages=lambda path,key:[run] if key=="workflow_runs" else jobs)
        with patch.object(cms,"verify",return_value={}),patch.object(settings,"verify",side_effect=ValueError("request cancelled")) as live:
            with self.assertRaisesRegex(d.Blocked,"Site settings author intent"):d.verify(SHA,"candidate",cfg,api)
            live.assert_called_once_with(SHA,api)

    def test_settings_cancelled_during_model_review_blocks_main_hook(self):
        import _cms_delivery as cms
        import _site_settings_delivery as settings
        cfg={**d.policy(),"claude_hook":True};lines=f"HEAD {SHA} refs/heads/main {'b'*40}\n";order=[]
        def cancelled(*args):order.append('settings');raise ValueError('author withdrew settings')
        with patch.object(d,"policy",return_value=cfg),patch.object(d.sys,"argv",["_delivery.py","pre-push"]), \
             patch.object(d.sys,"stdin",io.StringIO(lines)),patch.object(d,"pre_push",side_effect=lambda *a:order.append('CI')), \
             patch.object(d.subprocess,"run",side_effect=lambda *a,**k:(order.append('review') or subprocess.CompletedProcess([],0))), \
             patch.object(d,"API"),patch.object(d,"clean"),patch.object(cms,"verify",side_effect=lambda *a:order.append('cms')), \
             patch.object(settings,"verify",side_effect=cancelled):self.assertEqual(d.main(),1)
        self.assertEqual(order,['CI','review','cms','settings'])

    def test_api_does_not_use_cached_intent_or_unbounded_response_bytes(self):
        import json
        api = object.__new__(d.API)
        api.base = "https://api.github.com/repos/expertise88864/user"
        api.auth = "isolated-fixture"
        class Response(io.BytesIO):
            def read(self, size=-1):
                self.limit = size
                return super().read(size)
        response = Response(json.dumps({"verified": True}).encode())
        opener = unittest.mock.MagicMock()
        opener.open.return_value = response
        with patch.object(d.urllib.request, "build_opener", return_value=opener):
            self.assertEqual(api.get("/git/ref/heads/drafts/article"), {"verified": True})
        self.assertEqual(response.limit, 10_000_001)
        self.assertEqual(opener.open.call_args.args[0].get_header("Cache-control"), "no-cache")
        response = Response(b'{}')
        opener.open.return_value = response
        with patch.object(d.urllib.request, "build_opener", return_value=opener):
            api.get("/contents/blog/article.html?ref=" + SHA)
        self.assertEqual(opener.open.call_args.args[0].get_header("Accept"), "application/vnd.github.object+json")
        response = Response(b"x" * 10_000_001)
        opener.open.return_value = response
        with patch.object(d.urllib.request, "build_opener", return_value=opener), self.assertRaises(d.Blocked):
            api.get("/git/ref/heads/drafts/article")

    def test_sha(self):
        for value in ("a", "0" * 40, "g" * 40, "a" * 40 + "\n"):
            with self.assertRaises(d.Blocked):
                d.check_sha(value)
        self.assertEqual(d.check_sha(SHA), SHA)

    def test_jobs_require_presence(self):
        with self.assertRaises(d.Blocked):
            d.assess_jobs([], ["test"], [])

    def test_required_step_must_be_present_unique_complete_and_successful(self):
        step = {"name": "Full tests", "status": "completed", "conclusion": "success"}
        job = {"name": "test", "status": "completed", "conclusion": "success", "steps": [step]}
        contract = {"test": {"required": ["Full tests"]}}
        d.assess_jobs([job], ["test"], [], contract)
        for steps in (None, [], [step, step], [{**step, "name": "Partial tests"}],
                      [{**step, "status": "in_progress"}],
                      *[[{**step, "conclusion": c}] for c in (None, "skipped", "neutral", "failure")]):
            with self.subTest(steps=steps), self.assertRaises(d.Blocked):
                d.assess_jobs([{**job, "steps": steps}], ["test"], [], contract)

    def test_candidate_non_fast_forward_blocks_before_tests(self):
        with patch.object(d, "git", side_effect=["https://github.com/owner/repo.git", "b"*40]), \
             patch.object(d, "clean"), \
             patch.object(d.subprocess, "run", side_effect=[None, subprocess.CalledProcessError(1, "merge-base")]) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                d.pre_push([f"HEAD {SHA} refs/heads/codex/test {'b'*40}"], "origin", {"repository": "owner/repo"})
            self.assertEqual(run.call_count, 2)
            self.assertIn("--is-ancestor", run.call_args.args[0])

    def test_git_really_invokes_the_tracked_hook_and_blocks_unexpected_destination(self):
        # Entire remote is a new temporary bare repo: never contacts GitHub.
        # Git hooks export GIT_DIR etc. Those MUST NOT reach a foreign repo,
        # or even `git init <temp>` can reconfigure the calling repository.
        local_vars = subprocess.check_output(["git", "rev-parse", "--local-env-vars"],
                                             text=True, encoding="utf-8").splitlines()
        foreign_env = {key: value for key, value in os.environ.items() if key not in local_vars}
        with tempfile.TemporaryDirectory(prefix="delivery-hook-") as directory:
            root = Path(directory)
            work = root / "work"
            remote = root / "remote.git"
            def run(*args):
                return subprocess.run(["git", *args], cwd=work if work.exists() else root,
                                      capture_output=True, text=True, encoding="utf-8", check=True, env=foreign_env)
            run("init", "--bare", str(remote))
            run("init", str(work))
            run("config", "user.name", "Delivery test")
            run("config", "user.email", "delivery-test@example.invalid")
            (work / ".githooks").mkdir()
            for name in ("_delivery.py", "_delivery_policy.json", ".githooks/pre-push"):
                shutil.copyfile(d.ROOT / name, work / name)
            os.chmod(work / ".githooks/pre-push", 0o755)
            run("add", ".")
            run("commit", "-m", "isolated hook test")
            run("remote", "add", "origin", str(remote))
            run("config", "core.hooksPath", ".githooks")
            with self.assertRaises(subprocess.CalledProcessError) as blocked:
                run("push", "origin", "HEAD:refs/heads/codex/test")
            self.assertIn("Unexpected push destination", blocked.exception.stderr)
            self.assertEqual(run("ls-remote", "origin").stdout.strip(), "")

    def test_policy_cannot_omit_all_checks(self):
        for cfg in ({}, {"workflows": []}, {"workflows": [{"path": ".github/workflows/ci.yml", "jobs": []}]}):
            with self.assertRaises(d.Blocked):
                d.validate_policy(cfg)
        d.validate_policy(d.policy())
        for flag in (None, False, 1, "true"):
            with self.subTest(flag=flag), self.assertRaises(d.Blocked):
                d.validate_policy({**d.policy(), "cms_author_intent": flag})
            with self.subTest(settings_flag=flag), self.assertRaises(d.Blocked):
                d.validate_policy({**d.policy(), "site_settings_author_intent": flag})

    def test_dispatch_requires_explicit_project_support(self):
        run = {"id": 1, "path": "ci.yml", "event": "workflow_dispatch", "head_branch": "codex/scheduled-test",
               "actor": {"login": "github-actions[bot]"},
               "head_sha": SHA, "status": "completed", "conclusion": "success"}
        with self.assertRaises(d.Blocked):
            d.select_run([run], "ci.yml", SHA, "candidate")
        self.assertEqual(d.select_run([run], "ci.yml", SHA, "candidate", True), run)
        for changed in ({"head_branch": "codex/manual"}, {"actor": {"login": "expertise88864"}}):
            with self.assertRaises(d.Blocked):
                d.select_run([{**run, **changed}], "ci.yml", SHA, "candidate", True)
        failed_push = {**run, "event": "push", "conclusion": "failure", "id": 0}
        with self.assertRaises(d.Blocked):
            d.select_run([failed_push, run], "ci.yml", SHA, "candidate", True)

    def test_every_non_success_blocks(self):
        for state in (None, "failure", "cancelled", "timed_out", "neutral", "skipped"):
            with self.subTest(state=state), self.assertRaises(d.Blocked):
                d.assess_jobs([{"name": "test", "status": "completed", "conclusion": state}], ["test"], [])

    def test_only_declared_inapplicable_job_may_skip(self):
        d.assess_jobs([{"name": "test", "status": "completed", "conclusion": "success"},
                       {"name": "production-only", "status": "completed", "conclusion": "skipped"}],
                      ["test"], ["production-only"])

    def test_hidden_failure_blocks(self):
        with self.assertRaises(d.Blocked):
            d.assess_jobs([{"name": "test", "status": "completed", "conclusion": "success",
                            "steps": [{"name": "masked", "conclusion": "failure"}]}], ["test"], [])

    def test_running_job_blocks(self):
        with self.assertRaises(d.Blocked):
            d.assess_jobs([{"name": "test", "status": "in_progress", "conclusion": None}], ["test"], [])

    def test_select_only_exact_candidate_push(self):
        good = {"id": 1, "path": "ci.yml", "event": "push", "head_branch": "codex/test",
                "head_sha": SHA, "status": "completed", "conclusion": "success"}
        self.assertEqual(d.select_run([good], "ci.yml", SHA, "candidate"), good)
        for key, value in (("head_sha", "b"*40), ("head_branch", "main"),
                           ("path", "fake.yml"), ("event", "pull_request")):
            with self.subTest(key=key), self.assertRaises(d.Blocked):
                d.select_run([{**good, key: value}], "ci.yml", SHA, "candidate")

    def test_new_failed_run_does_not_reuse_old_green(self):
        good = {"id": 1, "path": "ci.yml", "event": "push", "head_branch": "codex/test",
                "head_sha": SHA, "status": "completed", "conclusion": "success"}
        with self.assertRaises(d.Blocked):
            d.select_run([good, {**good, "id": 2, "conclusion": "failure"}], "ci.yml", SHA, "candidate")

    def test_latest_full_successful_retry_is_evidence_not_a_permanent_historical_failure(self):
        failed = {"id": 1, "run_attempt": 1, "path": "ci.yml", "event": "push", "head_branch": "codex/test",
                  "head_sha": SHA, "status": "completed", "conclusion": "failure"}
        latest = {**failed, "run_attempt": 2, "conclusion": "success"}
        self.assertEqual(d.select_run([failed, latest], "ci.yml", SHA, "candidate"), latest)
        for changes in ({"status": "in_progress", "conclusion": None}, {"conclusion": "cancelled"}, {"conclusion": "timed_out"}):
            with self.subTest(changes=changes), self.assertRaises(d.Blocked):
                d.select_run([{**failed, "conclusion": "success"}, {**latest, **changes}], "ci.yml", SHA, "candidate")

    def test_latest_attempt_still_needs_every_job_and_step(self):
        # A retry of only one failed job does not prove the complete required
        # matrix on that attempt. Never fill gaps with earlier attempt evidence.
        contract = {"a": {"required": ["check-a"]}, "b": {"required": ["check-b"]}}
        latest_jobs = [{"name": "a", "status": "completed", "conclusion": "success",
                        "steps": [{"name": "check-a", "status": "completed", "conclusion": "success"}]}]
        with self.assertRaises(d.Blocked):
            d.assess_jobs(latest_jobs, ["a", "b"], [], contract)

    def test_reject_other_ref_and_deletion(self):
        cfg = {"repository": "owner/repo"}
        with patch.object(d, "git", return_value="https://github.com/owner/repo.git"), patch.object(d, "clean"):
            for sha, target in (("0"*40, "refs/heads/main"), (SHA, "refs/tags/v1")):
                with self.assertRaises(d.Blocked):
                    d.pre_push([f"HEAD {sha} {target} {'b'*40}"], "origin", cfg)

    def test_main_advanced_blocks_before_api(self):
        with patch.object(d, "git", side_effect=["https://github.com/owner/repo.git", "c"*40]), \
             patch.object(d, "clean"), patch.object(d.subprocess, "run"), patch.object(d, "API") as api:
            with self.assertRaises(d.Blocked):
                d.pre_push([f"HEAD {SHA} refs/heads/main {'b'*40}"], "origin", {"repository": "owner/repo"})
            api.assert_not_called()

    def test_preview_exact_sha_not_production(self):
        class Fake:
            def pages(self, path):
                if path.startswith("/deployments?"):
                    return [{"id": 1, "sha": SHA, "environment": "Preview", "production_environment": False, "creator": {"login": "vercel[bot]"}}]
                return [{"state": "success", "environment_url": "https://candidate-unique.vercel.app"}]
        self.assertEqual(d.preview_url(Fake(), SHA), "https://candidate-unique.vercel.app")

    def test_preview_missing_blocks(self):
        class Fake:
            def pages(self, path):
                return []
        with self.assertRaises(d.Blocked):
            d.preview_url(Fake(), SHA)

    def _review_api(self, *statuses):
        class Fake:
            def pages(self, path):
                assert path == f"/commits/{SHA}/statuses"
                return list(statuses)
        return Fake()

    def _status(self, state="success", description=None, login="owner", context=None, ident=1):
        return {"id": ident, "state": state, "context": context or d.REVIEW_CONTEXT,
                "description": description or f"APPROVE base={'b'*40}",
                "creator": {"login": login}, "target_url": "https://github.com/owner/repo/pull/1"}

    def test_pr_review_approve_covering_main_passes(self):
        cfg = {"repository": "owner/repo"}
        with patch.object(d.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            result = d.pr_review(self._review_api(self._status()), cfg, SHA, "c"*40)
        self.assertEqual(result["pr_review"], "APPROVE")
        self.assertEqual(run.call_args.args[0][-2:], ["b"*40, "c"*40])

    def test_pr_review_blocks_missing_failed_foreign_or_malformed(self):
        cfg = {"repository": "owner/repo"}
        cases = ([], [self._status("failure", f"REQUEST_CHANGES base={'b'*40}")],
                 [self._status(login="someone-else")], [self._status(context="other")],
                 # Retired reviewers (user decisions 2026-11-18, 2026-12-12, 2026-12-19) never approve.
                 [self._status(context="codex-review/gpt-6.1-sol")],
                 [self._status(context="codex-review/gpt-6.2-astra")],
                 [self._status(context="codex-review/gpt-6.3-astra")],
                 [self._status("pending", f"APPROVE base={'b'*40}")],
                 [self._status(description="APPROVE")],
                 [self._status(ident=1), self._status("failure", f"REQUEST_CHANGES base={'b'*40}", ident=2)])
        for statuses in cases:
            with self.subTest(statuses=statuses), \
                 patch.object(d.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                 self.assertRaises(d.Blocked):
                d.pr_review(self._review_api(*statuses), cfg, SHA, "c"*40)

    def test_pr_review_range_must_cover_promoted_commits(self):
        with patch.object(d.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)), \
             self.assertRaises(d.Blocked):
            d.pr_review(self._review_api(self._status()), {"repository": "owner/repo"}, SHA, "c"*40)

    def test_pr_review_quota_pending_publishes_but_is_reported(self):
        status = self._status("pending", f"quota-pending base={'b'*40}")
        with patch.object(d.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
             patch.object(d.sys, "stderr", io.StringIO()) as err:
            result = d.pr_review(self._review_api(status), {"repository": "owner/repo"}, SHA, "c"*40)
        self.assertEqual(result["pr_review"], "quota-pending")
        self.assertIn("not approved", err.getvalue())

    def test_candidate_cannot_drop_base_pr_review(self):
        self.assertTrue(d.requires_pr_review({"pr_review": False}, {"pr_review": True}))
        self.assertTrue(d.requires_pr_review({"pr_review": True}, {}))
        self.assertFalse(d.requires_pr_review({}, {}))
        self.assertTrue(d.policy()["pr_review"])
        with self.assertRaises(d.Blocked):
            d.validate_policy({**d.policy(), "pr_review": "yes"})

    def test_main_promotion_checks_pr_review_required_by_production_policy(self):
        previous = "b"*40
        for production, candidate, expected in (({"pr_review": True}, {}, True),
                                                ({}, {"pr_review": True}, True),
                                                ({}, {}, False)):
            def fake_git(*args):
                if args[:2] == ("remote", "get-url"):
                    return "https://github.com/owner/repo.git"
                if args == ("rev-parse", "FETCH_HEAD"):
                    return previous
                if args == ("show", f"{previous}:_delivery_policy.json"):
                    return json.dumps(production)
                raise AssertionError(args)
            with self.subTest(production=production, candidate=candidate), \
                 patch.object(d, "git", side_effect=fake_git), patch.object(d, "clean"), \
                 patch.object(d.subprocess, "run"), patch.object(d, "API"), \
                 patch.object(d, "verify", return_value=[]), \
                 patch.object(d, "pr_review", return_value={"pr_review": "APPROVE"}) as review, \
                 patch.object(d.sys, "stdout", io.StringIO()):
                d.pre_push([f"HEAD {SHA} refs/heads/main {previous}"], "origin",
                           {"repository": "owner/repo", **candidate})
            self.assertEqual(review.called, expected)
            if expected:
                self.assertEqual(review.call_args.args[2:], (SHA, previous))

    def test_main_promotion_blocks_when_production_policy_is_unreadable(self):
        previous = "b"*40
        def fake_git(*args):
            if args[:2] == ("remote", "get-url"):
                return "https://github.com/owner/repo.git"
            if args == ("rev-parse", "FETCH_HEAD"):
                return previous
            return "not json"
        with patch.object(d, "git", side_effect=fake_git), patch.object(d, "clean"), \
             patch.object(d.subprocess, "run"), patch.object(d, "API"), \
             patch.object(d, "verify", return_value=[]), patch.object(d, "pr_review") as review, \
             self.assertRaises(d.Blocked):
            d.pre_push([f"HEAD {SHA} refs/heads/main {previous}"], "origin", {"repository": "owner/repo"})
        review.assert_not_called()

    def test_morning_dry_run_routing(self):
        self.assertFalse(d.needs_morning_preview(["AGENTS.md", "_delivery.py", "tests/test_email.py"]))
        for path in ("morning_report.py", "news_rules.py", "requirements.lock", ".github/workflows/morning-report-b.yml"):
            self.assertTrue(d.needs_morning_preview([path]))


class PullRequestDeliveryTests(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        self.entry = {"path": ".github/workflows/ci.yml", "jobs": ["test"],
                      "steps": {"test": {"required": ["check"]}}, "pull_request": {}}
        self.cfg = {"repository": "owner/repo", "require_pr": True, "workflows": [self.entry]}
        self.pr = {"number": 48, "state": "open", "changed_files": 1,
                   "head": {"sha": SHA, "ref": "codex/test", "repo": {"full_name": "owner/repo"}},
                   "base": {"sha": "b" * 40, "ref": "main", "repo": {"full_name": "owner/repo"}}}
        self.run = {"id": 1, "run_attempt": 1, "path": self.entry["path"], "event": "push",
                    "head_branch": "codex/test", "head_sha": SHA, "status": "completed",
                    "conclusion": "success", "html_url": "https://github.com/owner/repo/actions/runs/1"}
        self.runs = [self.run, {**self.run, "id": 2, "event": "pull_request"}]
        self.jobs = [{"id": 3, "name": "test", "status": "completed", "conclusion": "success",
                      "steps": [{"name": "check", "status": "completed", "conclusion": "success"}]}]
        self.pr_jobs = self.jobs
        self.files = [{"filename": "blog/example.html"}]
        self.reads = []
        def pages(path, key=None):
            self.reads.append(path)
            if path.startswith('/actions/runs?'): return self.runs
            if path.startswith('/commits/'): return [self.pr]
            if path.startswith('/pulls/48/files'): return self.files
            if '/runs/2/' in path: return self.pr_jobs
            if '/runs/1/' in path: return self.jobs
            self.fail('Unexpected fixture API read: ' + path)
        self.api = SimpleNamespace(pages=pages, get=lambda path: self.pr)

    def verify(self):
        return d.verify(SHA, "candidate", self.cfg, self.api)

    def test_failed_pr_cannot_be_hidden_by_green_push(self):
        self.runs[1] = {**self.runs[1], "conclusion": "failure"}
        with self.assertRaises(d.Blocked): self.verify()

    def test_pr_requires_exact_sha_branch_event_and_complete_latest_run(self):
        for change in ({"head_sha": "c" * 40}, {"head_branch": "main"}, {"event": "workflow_dispatch"},
                       {"status": "in_progress", "conclusion": None}, {"conclusion": "cancelled"},
                       {"conclusion": "skipped"}, {"conclusion": "timed_out"}):
            with self.subTest(change=change):
                self.runs[1] = {**self.run, "id": 2, "event": "pull_request", **change}
                with self.assertRaises(d.Blocked): self.verify()

    def test_missing_pr_workflow_is_not_push_approval(self):
        self.runs.pop()
        with self.assertRaises(d.Blocked): self.verify()

    def test_failed_pr_job_or_hidden_step_is_not_a_green_workflow(self):
        for jobs in ([], [{**self.jobs[0], "conclusion": "failure"}],
                     [{**self.jobs[0], "steps": [{"name": "check", "status": "completed", "conclusion": "skipped"}]}],
                     [{**self.jobs[0], "steps": self.jobs[0]['steps'] + [{"name": "hidden", "conclusion": "failure"}]}]):
            with self.subTest(jobs=jobs):
                self.pr_jobs = jobs
                with self.assertRaises(d.Blocked): self.verify()

    def test_green_push_and_pr_record_distinct_evidence(self):
        evidence = self.verify()
        self.assertEqual({row.get('event') for row in evidence}, {'push', 'pull_request'})
        self.assertIn('/actions/runs/2/attempts/1/jobs', self.reads)

    def test_latest_pr_attempt_cannot_reuse_old_green(self):
        self.runs.append({**self.runs[1], "run_attempt": 2, "conclusion": "failure"})
        with self.assertRaises(d.Blocked): self.verify()

    def test_filtered_absence_requires_complete_pr_file_evidence(self):
        self.entry['pull_request'] = {'paths': ['blog/**.html']}
        self.runs.pop()
        self.files = [{'filename': '_delivery.py'}]
        self.verify()  # The existing workflow path filter makes this PR run inapplicable.
        self.pr['changed_files'] = 2
        with self.assertRaises(d.Blocked): self.verify()

    def test_matching_filtered_file_or_existing_failed_run_still_blocks(self):
        self.entry['pull_request'] = {'paths': ['blog/**.html']}
        self.runs.pop()
        with self.assertRaises(d.Blocked): self.verify()
        self.files = [{'filename': '_delivery.py'}]
        self.runs.append({**self.run, 'id': 2, 'event': 'pull_request', 'conclusion': 'failure'})
        with self.assertRaises(d.Blocked): self.verify()

    def test_renamed_article_also_matches_the_original_path(self):
        self.entry['pull_request'] = {'paths': ['blog/**.html']}
        self.files = [{'filename': 'notes.txt', 'previous_filename': 'blog/old.html'}]
        self.runs.pop()
        with self.assertRaises(d.Blocked): self.verify()

    def test_changed_pr_identity_during_verification_blocks(self):
        reads = 0
        def detail(path):
            nonlocal reads
            reads += 1
            return self.pr if reads == 1 else {**self.pr, 'base': {**self.pr['base'], 'sha': 'c' * 40}}
        self.api.get = detail
        with self.assertRaises(d.Blocked): self.verify()


class _VercelAPI:
    """Offline GitHub API double for deployment waits (no network)."""

    def __init__(self, deployments=(), deployment_statuses=None, commit_statuses=(),
                 main=None, compare=None, broken=()):
        self.deployments = list(deployments)
        self.deployment_statuses = deployment_statuses or {}
        self.commit_statuses = list(commit_statuses)
        self.main = main or SHA
        self.compare = compare
        self.broken = set(broken)

    def pages(self, path, key=None):
        if path.startswith("/deployments?"):
            return list(self.deployments)
        if path.startswith("/deployments/"):
            return list(self.deployment_statuses.get(int(path.split("/")[2]), []))
        if path == f"/commits/{SHA}/statuses":
            if "statuses" in self.broken:
                raise OSError("statuses unavailable")
            return list(reversed(self.commit_statuses))  # GitHub lists newest first
        raise AssertionError(path)

    def get(self, path):
        if path == "/branches/main":
            return {"commit": {"sha": self.main}}
        if path.startswith("/compare/"):
            if self.compare is None:
                raise OSError("compare unavailable")
            return self.compare
        raise AssertionError(path)


def _deployment(ident, environment="Preview", production=False):
    return {"id": ident, "sha": SHA, "environment": environment,
            "production_environment": production, "creator": {"login": "vercel[bot]"}}


def _build(ident, state, description="", login="vercel[bot]", context="Vercel"):
    return {"id": ident, "state": state, "context": context, "description": description,
            "created_at": f"2026-10-15T14:{ident:02d}:00Z", "creator": {"login": login}}


PENDING = "Vercel is deploying your app"
DONE = "Deployment has completed"
IGNORED = "Canceled by Ignored Build Step"
FAILED = "Deployment has failed"


class DeploymentWaitFailFastTests(unittest.TestCase):
    def assertFinal(self, api, environment="preview"):
        with self.assertRaises(d.Final) as caught:
            d.deployment_url(api, SHA, environment)
        self.assertIn("No successful Vercel", str(caught.exception))

    def assertKeepsWaiting(self, api, environment="preview"):
        with self.assertRaises(d.Blocked) as caught:
            d.deployment_url(api, SHA, environment)
        self.assertNotIsInstance(caught.exception, d.Final)

    def test_failed_exact_sha_deployment_is_final(self):
        self.assertFinal(_VercelAPI([_deployment(7)], {7: [{"state": "failure"}]},
                                    [_build(1, "pending", PENDING), _build(2, "failure", FAILED)]))
        self.assertFinal(_VercelAPI([_deployment(7)], {7: [{"state": "error"}]},
                                    [_build(1, "pending", PENDING), _build(2, "error", FAILED)]))

    def test_failure_not_bound_to_the_environment_keeps_waiting(self):
        # Commit statuses carry no environment: without a failed deployment of
        # the requested environment, a failure proves nothing about it.
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING),
                                                            _build(2, "failure", FAILED)]))
        # Review finding (PR #72): Preview succeeded, a Preview rebuild failed,
        # and the Production build has not reported yet.
        api = _VercelAPI([_deployment(8), _deployment(7)],
                         {7: [{"state": "success", "environment_url": "https://exact.vercel.app"}], 8: [{"state": "failure"}]},
                         [_build(1, "pending", PENDING), _build(2, "success", DONE),
                          _build(3, "pending", PENDING), _build(4, "failure", FAILED)])
        self.assertKeepsWaiting(api, "production")
        self.assertEqual(d.preview_url(api, SHA), "https://exact.vercel.app")

    def test_ignored_build_step_only_ends_a_production_wait(self):
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING),
                                                            _build(2, "success", IGNORED)]))
        self.assertFinal(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING),
                                                     _build(2, "success", IGNORED)]), "production")

    def test_only_the_newest_deployment_of_the_environment_counts(self):
        self.assertKeepsWaiting(_VercelAPI([_deployment(8), _deployment(7)],
                                           {7: [{"state": "failure"}], 8: [{"state": "inactive"}]},
                                           [_build(1, "pending", PENDING), _build(2, "failure", FAILED),
                                            _build(3, "pending", PENDING), _build(4, "failure", FAILED)]))

    def test_ignored_build_step_is_final_for_production(self):
        api = _VercelAPI([_deployment(7)], {7: [{"state": "success", "environment_url": "https://exact.vercel.app"}]},
                         [_build(1, "pending", PENDING), _build(2, "success", DONE),
                          _build(3, "pending", PENDING), _build(4, "success", IGNORED)])
        self.assertFinal(api, "production")
        self.assertEqual(d.preview_url(api, SHA), "https://exact.vercel.app")

    def test_a_successful_deployment_still_wins(self):
        api = _VercelAPI([_deployment(7)], {7: [{"state": "success", "environment_url": "https://exact.vercel.app"}]},
                         [_build(1, "pending", PENDING), _build(2, "failure", FAILED)])
        self.assertEqual(d.preview_url(api, SHA), "https://exact.vercel.app")

    def test_a_newer_successful_build_outweighs_an_older_failed_deployment(self):
        # Review finding (2026-10-16): the rebuild's deployment record may still
        # be unpublished when its success status is already visible.
        self.assertKeepsWaiting(_VercelAPI([_deployment(7)], {7: [{"state": "failure"}]},
                                           [_build(1, "pending", PENDING), _build(2, "failure", FAILED),
                                            _build(3, "pending", PENDING), _build(4, "success", DONE)]))

    def test_out_of_order_overlapping_builds_wait_for_the_successful_record(self):
        # Review finding (2026-10-16): pending A, pending B, success B, failure A
        # while B's successful deployment record is not yet published.
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[
            _build(1, "pending", PENDING), _build(2, "pending", PENDING),
            _build(3, "success", DONE), _build(4, "failure", FAILED)]))
        # Once B's record is published, A's failed Preview deployment is final.
        self.assertFinal(_VercelAPI([_deployment(8), _deployment(7, "Production")],
                                    {7: [{"state": "success", "environment_url": "https://p.vercel.app"}], 8: [{"state": "failure"}]},
                                    [_build(1, "pending", PENDING), _build(2, "pending", PENDING),
                                     _build(3, "success", DONE), _build(4, "failure", FAILED)]))

    def test_still_pending_keeps_waiting(self):
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING)]))

    def test_a_rebuild_after_a_failure_keeps_waiting(self):
        self.assertKeepsWaiting(_VercelAPI([_deployment(7)], {7: [{"state": "failure"}]},
                                           [_build(1, "pending", PENDING), _build(2, "failure", FAILED),
                                            _build(3, "pending", PENDING)]))

    def test_overlapping_builds_keep_waiting_until_all_end(self):
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[
            _build(1, "pending", PENDING), _build(2, "pending", PENDING), _build(3, "failure", FAILED)]))

    def test_production_not_reported_yet_keeps_waiting(self):
        api = _VercelAPI([_deployment(7)], {7: [{"state": "success", "environment_url": "https://exact.vercel.app"}]},
                         [_build(1, "pending", PENDING), _build(2, "success", DONE)])
        self.assertKeepsWaiting(api, "production")

    def test_a_running_matching_deployment_keeps_waiting(self):
        for state in ("queued", "pending", "in_progress"):
            with self.subTest(state=state):
                self.assertKeepsWaiting(_VercelAPI(
                    [_deployment(8), _deployment(7)], {7: [{"state": "failure"}], 8: [{"state": state}]},
                    [_build(1, "pending", PENDING), _build(2, "failure", FAILED)]))

    def test_missing_or_unreadable_evidence_keeps_waiting(self):
        self.assertKeepsWaiting(_VercelAPI())
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(2, "failure", FAILED)]))
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING), _build(2, "failure", FAILED)],
                                           broken={"statuses"}))
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[_build(1, "pending", PENDING),
                                                            {"id": 2, "state": "failure", "context": "Vercel"}]))

    def test_statuses_from_others_are_ignored(self):
        self.assertKeepsWaiting(_VercelAPI(commit_statuses=[
            _build(1, "pending", PENDING), _build(2, "success", DONE),
            _build(3, "failure", FAILED, login="someone"), _build(4, "failure", FAILED, context="ci/other")]))

    def _run_main(self, outcomes, wait="600"):
        calls, sleeps, clock = [], [], [0.0]

        def deployment(api, sha, environment):
            calls.append(environment)
            outcome = outcomes[len(calls) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        def monotonic():
            clock[0] += 1
            return clock[0]

        with patch.object(d, "policy", return_value={"repository": "owner/repo"}), \
             patch.object(d, "API"), patch.object(d, "deployment_url", side_effect=deployment), \
             patch.object(d.time, "monotonic", side_effect=monotonic), \
             patch.object(d.time, "sleep", side_effect=sleeps.append), \
             patch.object(d.sys, "argv", ["_delivery.py", "preview", SHA, "--wait", wait]), \
             patch("sys.stdout", new_callable=io.StringIO), patch("sys.stderr", new_callable=io.StringIO) as err:
            code = d.main()
        return code, len(calls), err.getvalue()

    def test_wait_ends_early_only_after_two_consecutive_final_observations(self):
        code, calls, err = self._run_main([d.Final("gone"), d.Final("gone")])
        self.assertEqual((code, calls), (1, 2))
        self.assertIn("Stopped waiting early", err)

    def test_a_final_observation_that_recovers_still_passes(self):
        self.assertEqual(self._run_main([d.Final("gone"), "https://exact.vercel.app"])[:2], (0, 2))
        self.assertEqual(self._run_main([d.Final("gone"), d.Blocked("pending"), d.Final("gone"),
                                         "https://exact.vercel.app"])[:2], (0, 4))

    def test_ordinary_blocks_keep_waiting(self):
        outcomes = [d.Blocked("No successful Vercel preview deployment bound to this SHA")] * 8
        self.assertEqual(self._run_main(outcomes + ["https://exact.vercel.app"])[:2], (0, 9))

    def test_no_wait_still_reports_once(self):
        self.assertEqual(self._run_main([d.Final("gone")], wait="0")[:2], (1, 1))
        self.assertEqual(self._run_main([d.Blocked("pending")], wait="0")[:2], (1, 1))


class ProductionSmokeFailFastTests(unittest.TestCase):
    CFG = {"preview_paths": []}
    AHEAD = {"status": "ahead", "ahead_by": 2, "behind_by": 0}

    def test_main_advanced_past_the_revision_is_final(self):
        for deployments in ([], [_deployment(7, "Production")]):
            with self.subTest(deployed=bool(deployments)):
                api = _VercelAPI(deployments, {7: [{"state": "success", "environment_url": "https://prod.vercel.app"}]},
                                 [_build(1, "pending", PENDING)], main="b" * 40, compare=self.AHEAD)
                with self.assertRaisesRegex(d.Final, "advanced past"):
                    d.production_smoke(api, SHA, self.CFG)

    def test_main_behind_diverged_or_unknown_keeps_waiting(self):
        for compare in ({"status": "behind", "ahead_by": 0, "behind_by": 1},
                        {"status": "diverged", "ahead_by": 1, "behind_by": 1},
                        {"status": "ahead", "ahead_by": 1, "behind_by": 1}, None):
            for deployments in ([], [_deployment(7, "Production")]):
                with self.subTest(compare=compare, deployed=bool(deployments)):
                    api = _VercelAPI(deployments, {7: [{"state": "success", "environment_url": "https://prod.vercel.app"}]},
                                     [_build(1, "pending", PENDING)], main="b" * 40, compare=compare)
                    with self.assertRaises(d.Blocked) as caught:
                        d.production_smoke(api, SHA, self.CFG)
                    self.assertNotIsInstance(caught.exception, d.Final)

    def test_unchanged_main_without_deployment_keeps_waiting(self):
        api = _VercelAPI(commit_statuses=[_build(1, "pending", PENDING)], compare=self.AHEAD)
        with self.assertRaises(d.Blocked) as caught:
            d.production_smoke(api, SHA, self.CFG)
        self.assertNotIsInstance(caught.exception, d.Final)



def _workflow_jobs(path: str) -> dict:
    """Job id -> its YAML block text (stdlib only: the contract job installs no YAML parser)."""
    lines = (d.ROOT / path).read_text(encoding="utf-8").splitlines()
    start = lines.index("jobs:") + 1
    jobs, current = {}, None
    for line in lines[start:]:
        if line.startswith("  ") and not line.startswith("   ") and line.strip().endswith(":"):
            current = line.strip()[:-1]
            jobs[current] = []
        elif current:
            jobs[current].append(line)
    return {job: "\n".join(body) for job, body in jobs.items()}


class DeliveryWorkflowSplitTests(unittest.TestCase):
    """Browser fixtures run without Preview; the Preview job keeps only deployment checks."""

    def setUp(self):
        self.entry = next(w for w in d.policy()["workflows"] if w["path"] == ".github/workflows/delivery.yml")
        self.jobs = _workflow_jobs(".github/workflows/delivery.yml")

    def _job(self, name):
        found = [body for body in self.jobs.values() if f"\n    name: {name}\n" in "\n" + body + "\n"]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def _jobs(self, phase, **override):
        return [{"name": name, "status": "completed",
                 "conclusion": override.get(name, "skipped" if name in self.entry.get(phase + "_skips", []) else "success"),
                 "steps": [{"name": step, "status": "completed", "conclusion": "success"}
                           for step in self.entry["steps"][name]["required"]]}
                for name in self.entry["jobs"]]

    def test_browser_fixtures_is_a_required_candidate_job_with_required_steps(self):
        self.assertIn("Browser fixtures", self.entry["jobs"])
        self.assertEqual(self.entry["steps"]["Browser fixtures"]["required"],
                         ["Install browser", "Run browser fixture tests"])
        self.assertNotIn("Browser fixtures", self.entry["candidate_skips"])
        # Same applicability as the Preview job it was split from.
        self.assertIn("Browser fixtures", self.entry["main_skips"])
        self.assertIn("Browser fixtures", self.entry["pull_request"]["skips"])
        d.assess_jobs(self._jobs("candidate"), self.entry["jobs"], self.entry["candidate_skips"],
                      self.entry["steps"], "candidate")
        for outcome in ("skipped", "failure", "cancelled", "timed_out", None):
            with self.subTest(outcome=outcome), self.assertRaises(d.Blocked):
                d.assess_jobs(self._jobs("candidate", **{"Browser fixtures": outcome}), self.entry["jobs"],
                              self.entry["candidate_skips"], self.entry["steps"], "candidate")
        missing = [j for j in self._jobs("candidate") if j["name"] != "Browser fixtures"]
        with self.assertRaises(d.Blocked):
            d.assess_jobs(missing, self.entry["jobs"], self.entry["candidate_skips"], self.entry["steps"], "candidate")
        jobs = self._jobs("candidate")
        fixtures = next(j for j in jobs if j["name"] == "Browser fixtures")
        fixtures["steps"] = [s for s in fixtures["steps"] if s["name"] != "Run browser fixture tests"]
        with self.assertRaises(d.Blocked):
            d.assess_jobs(jobs, self.entry["jobs"], self.entry["candidate_skips"], self.entry["steps"], "candidate")

    def test_exact_sha_verify_requires_the_fixture_job(self):
        cfg = {**d.policy(), "repository": "owner/repo", "require_pr": False, "cms_author_intent": False,
               "site_settings_author_intent": False, "workflows": [self.entry]}
        run = {"id": 7, "run_attempt": 1, "path": self.entry["path"], "event": "push", "head_branch": "codex/x",
               "head_sha": SHA, "status": "completed", "conclusion": "success", "html_url": "u"}
        for override, passes in (({}, True), ({"Browser fixtures": "failure"}, False),
                                 ({"Browser fixtures": "skipped"}, False), ({"Browser fixtures": "cancelled"}, False)):
            jobs = [{**j, "id": i} for i, j in enumerate(self._jobs("candidate", **override))]

            class Api:
                def pages(self, path, key=None, jobs=jobs):
                    return [run] if path.startswith("/actions/runs?") else jobs

            with self.subTest(override=override):
                if passes:
                    self.assertEqual(len(d.verify(SHA, "candidate", cfg, Api())), 1)
                else:
                    with self.assertRaises(d.Blocked):
                        d.verify(SHA, "candidate", cfg, Api())

    def test_workflow_steps_match_the_policy(self):
        for name in self.entry["jobs"]:
            body = self._job(name)
            for step in self.entry["steps"][name]["required"]:
                self.assertEqual(body.count(f"- name: {step}\n"), 1, (name, step))

    def test_fixture_job_needs_no_preview_or_credentials(self):
        body = self._job("Browser fixtures")
        self.assertIn("run: node _browser_fixtures.cjs", body)
        self.assertIn("startsWith(github.ref, 'refs/heads/codex/')", body)
        for forbidden in ("secrets.", "PW_BASE_URL", "_delivery.py preview", "deployments:", "continue-on-error"):
            self.assertNotIn(forbidden, body)
        preview = (d.ROOT / "_delivery_preview.cjs").read_text(encoding="utf-8")
        fixtures = (d.ROOT / "_browser_fixtures.cjs").read_text(encoding="utf-8")
        # _test_language_enhancement_browser.cjs is run by the English-locale suite.
        browser_tests = sorted(p.name for p in d.ROOT.glob("_test_*_browser.cjs")
                               if p.name != "_test_language_enhancement_browser.cjs")
        listed = re.findall(r"'(_test_[a-z_]+_browser\.cjs)'", fixtures.split("const FIXTURES = [")[1].split("];")[0])
        self.assertEqual(sorted(listed), browser_tests, "every fixture suite runs exactly once")
        self.assertEqual(len(set(listed)), len(listed))
        self.assertNotIn("_test_", preview.split("if (require.main === module)")[1],
                         "fixture suites no longer spend Preview time")

    def test_preview_concurrency_cancels_superseded_candidates_only(self):
        preview = self._job("Preview browser")
        self.assertIn("    concurrency:\n      group: delivery-preview-${{ github.ref }}\n"
                      "      cancel-in-progress: ${{ startsWith(github.ref, 'refs/heads/codex/') }}\n", preview + "\n")
        self.assertIn("startsWith(github.ref, 'refs/heads/codex/')", preview.split("concurrency:")[0])
        self.assertIn("VERCEL_FILES_TOKEN: ${{ secrets.VERCEL_FILES_TOKEN }}", preview)
        # No other job and not the workflow itself may cancel: main runs are never superseded.
        source = (d.ROOT / ".github/workflows/delivery.yml").read_text(encoding="utf-8")
        self.assertEqual(source.count("cancel-in-progress"), 1)
        self.assertEqual(source.count("concurrency:"), 1)
        for name in ("Delivery contract", "Browser fixtures", "Production smoke"):
            self.assertNotIn("concurrency", self._job(name))

    def test_cancelled_superseded_preview_is_never_evidence(self):
        jobs = self._jobs("candidate", **{"Preview browser": "cancelled"})
        with self.assertRaises(d.Blocked):
            d.assess_jobs(jobs, self.entry["jobs"], self.entry["candidate_skips"], self.entry["steps"], "candidate")
        run = {"id": 1, "path": self.entry["path"], "event": "push", "head_branch": "codex/x", "head_sha": SHA,
               "status": "completed", "conclusion": "cancelled"}
        with self.assertRaises(d.Blocked):
            d.select_run([run], self.entry["path"], SHA, "candidate")

if __name__ == "__main__":
    unittest.main()
