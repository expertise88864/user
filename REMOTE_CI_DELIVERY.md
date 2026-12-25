# Remote-first delivery — 2026-09-06

The user explicitly replaced mandatory full local CI before candidate pushes.
Production remains fail-closed. This is a delivery workflow, not permission to
change medical content, visual baselines, credentials, recipients or scoring.

## Candidate
1. Fetch main. Preserve other work. Use an isolated codex/* branch based on current main.
2. Make task-owned changes; run relevant local regression tests, syntax/lint and
   required generators. Commit the exact source and generated artifacts together.
3. Commit freely; there is no per-commit review and no review trailer (user decision
   2026-10-15). Pre-switch pending backfill also uses Gemini 4 Neon/high (2026-12-19; gpt-6.3-astra
   from 2026-12-12, gpt-6.2-astra from 2026-11-18, formerly Claude Opus 5.5/high).
4. Install the tracked pre-push hook with the documented existing hook mechanism.
5. Push the exact SHA to codex/* normally. The hook runs the offline delivery tests.
   Full tests, types, coverage, browsers and generation drift run on GitHub.
6. Websites: create a same-repository PR to main and wait for exact-SHA Preview.
   Do not use production screenshots as proof of candidate correctness.
7. Run: python _delivery.py verify FULL_SHA --phase candidate --wait 1800
8. Review the whole PR once: python tools/pr_review.py (opens the PR if needed; the
   same PR serves require_pr, PR CI and Preview).
   Gemini 4 Neon/high (user decision 2026-12-23, xhigh from 2026-12-19; previously gpt-6.3-astra) read-only reviews
   merge-base(main, head)..head through tools/gemini_review.py, which audits the run as
   read-only and proves the actual model from the local conversation record. The verdict
   goes to a PR comment and to the owner's `gemini-review/gemini-4-neon-high` status on the exact head.
   Validate findings, fix only CONFIRMED ones, push, then python tools/pr_review.py --resume
   until APPROVE. A new head needs a new verdict (and new CI/Preview evidence). A finding
   REJECTED with evidence may be rebutted once per head: python tools/pr_review.py --resume
   --rebuttal FILE (evidence, never a diff); the reviewer re-checks it and keeps or
   withdraws it. Confirmed
   quota exhaustion records quota-pending (publishable, not approval); backfill via --pending, then
   `git worktree add --detach DIR <PR head>` and `python tools/pr_review.py --pr N --checkout DIR`
   (current tooling and profile; the historical head's own tools would run an older model).
   A --resume reviews only the commits after the last verdict (prev..head, same session),
   plus whether the previous findings are fixed; after a rebase that removed the last
   reviewed head, or for a session started by older tooling, it re-reviews the whole range. Each status records base=, prev= and the
   session prefix s=; the pre-push gate follows prev= links (completed verdicts of the same
   session and base, each an ancestor) back to a whole-range review whose base is in main.
   Generated output listed in tools/review_scope.py is reviewed through its generator and
   sources plus a few sampled files; the required "Canonical generated file consistency"
   job enforces the rest. --verification FILE passes the local test summary to the prompt.

Protected Vercel previews require the project automation bypass credential stored
as the encrypted repository Actions secret VERCEL_AUTOMATION_BYPASS_SECRET.
Configure that access explicitly; do not disable Preview protection. The browser
runner sends the credential only once to the exact verified deployment origin,
never in a URL, artifact or log. It does not follow the authentication redirect;
it checks the destination and accepts only secure, HttpOnly, exact-host cookies.
Subsequent browser and service-worker requests use this isolated native session,
without a global credential header or request interception. Session cookies are
never exported and are discarded when the browser context closes.

The Preview browser job verifies the deployed file set through the Vercel API
(2026-10-18): the encrypted Actions secret VERCEL_FILES_TOKEN (project-scoped)
reads the exact-SHA deployment (same URL as the GitHub deployment, same project,
meta.githubCommitSha = the candidate, READY, not production) and that deployment's
build events. The Vercel API lists no output files for Git deployments (List
Deployment Files answers 404), so the build's last step (`_site_publish.py --stage`)
prints one `[site-census]` line for dist/, the only static output Vercel serves:
file count plus sha256 of the sorted non-generated file list, and the generated
search bundle. It must equal the checkout's public selection exactly, so a missing,
extra or internal file fails. A missing token, a missing/duplicated census line or
an unavailable/malformed API answer fails the job; there is no fallback to skipping.
The token is sent only in the Authorization header and never logged. The CDN then
answers a small sample (first/last file of each type, internal 404 probes, /api/og).
The isolated browser fixtures (_browser_fixtures.cjs: pages served by context.route
on fixture origins) need no Preview and run in the separate required
**Browser fixtures** job. A newer push to the same codex/* branch cancels the older
Preview browser job (concurrency group delivery-preview-<ref>); a cancelled run is
never evidence, and main is never cancelled.

## Promotion
Fetch main again. It must be an ancestor of the exact successful candidate;
otherwise integrate without overwriting CMS/user changes and revalidate.
Integrate by rebasing the candidate onto main (or re-creating it from main), never
by merging main into it: every promoted commit must have exactly one parent.
`_cms_retirement.baseline` walks single parents back to the previous main revision
with a delivery.yml run; a merge commit on main fails the Delivery contract job and
gates off the Vercel production build (2026-10-15, 0fe013a3). If one ever lands,
promote a single-parent commit on top of it through the normal candidate flow.
With the clean candidate checked out:
    git push origin FULL_SHA:refs/heads/main
The pre-push hook independently retrieves GitHub evidence (candidate CI, PR checks,
author intent plus the PR review status covering every promoted commit); no cached approval flag,
environment override, skip token or --no-verify is accepted.
Then run:
    python _delivery.py verify FULL_SHA --phase main --wait 1800
Record all applicable CI and actual deployment/smoke evidence separately.
`deploy.ps1` also resolves the exact-SHA Production deployment before reporting delivery.
Main CI includes the required **Production smoke** job, which runs
`python _delivery.py smoke "$GITHUB_SHA" --wait 1200` on GitHub Actions and saves its
JSON evidence. Candidate runs explicitly skip this production-only job. Main
verification requires its successful exact-SHA validation step; failed, missing or
skipped production checks block delivery. The same command can still be run
locally for diagnosis, but local connectivity is not the authoritative hosted gate.
The smoke checks verify public pages, the built search bundle and exact committed
runtime/search/SW assets on the production domain.

The hyperlink job uses a temporary filesystem mirror because hyperlink does not
implement Vercel clean URLs or JavaScript-mounted calculators. The mirror maps
existing HTML targets while preserving fragments, adds only the actual primary
calculator ID from production dispatch and models the single Vercel-managed Speed
Insights endpoint. Unknown routes/anchors remain errors. Hyperlink exits are
blocking; its failures are never converted into successful required evidence.

## Project boundaries
- CMUH: full Windows CI, existing Security workflow, version/manifest consistency.
  The updater still reads main; no release source/medical/punch behavior changes.
- Morning report: ordinary candidate tests use fakes and do not send mail. Relevant
  production pipeline changes also require the existing manual dry-run-preview on
  the candidate (DRY_RUN=1, isolated runner, read-only repository permission).
  Read-only previews must not persist state or modify production concurrency.
  Operational state-writing schedules are not automatically redesigned by this tool.
- DermNotes/HsiaoEye: PR and Preview browser must pass before main. Production
  deployment's ignored-build gate allows only exact candidate-CI-green commits.
  Direct CMS saves remain saved in Git but are not automatically published without
  candidate validation. This does not change medical approval requirements.
  A candidate keeps a linear history: rebase it when main moves. A merge commit passes
  candidate CI, but after the push to main the gate cannot name the previous main
  revision and Vercel cancels the build (2026-12-25). The next linear candidate deploys it.
- HsiaoEye: visual regression uses candidate Preview. Baseline changes require human
  confirmation and Ubuntu-generated artifacts; never auto-update to get a green run.

## Evidence and limits
_delivery_policy.json names required workflows/jobs and successful validation steps.
Missing, duplicated, incomplete or skipped required steps block publication even
when the containing job says success. Conditional phase-only steps are documented.
Only documented conditional
jobs may skip (for example production-only checks on a candidate). A required job
that is missing, unsuccessful or has a failed executed step blocks publication.
New workflows must be classified and added as appropriate, not silently ignored.
All candidate core workflows use push events to bind tests to the exact head SHA;
PR test-merge checks are additional evidence, not substituted SHAs.
DermNotes scheduled drafts are prepared as a downloadable candidate bundle only.
The remote queue, draft branches and main remain unchanged until independent
PR review and the normal candidate publication gates finish. The workflow never
manufactures review statuses, pending/quota trailers or pushes new unreviewed commits. Download
and inspect the bundle, integrate it on a codex branch, then follow this document.
This preserves draft storage while preventing unreviewed automatic publication.
A local Git hook protects this checkout, not other machines or server-side writes.
The website Vercel gate protects Git-triggered production builds independently of
local hooks. It does not prevent an administrator from manually disabling the
ignored-build check or promoting a prebuilt deployment; those bypasses are forbidden.
No branch protection settings, CMS saving API or production schedules are silently
changed. Review results live on the PR; no audit commits are created.
GitHub/Vercel outages are blockers, not code bugs to paper over. Keep results compact;
ordinary bounded polling does not need model reasoning on every interval.
