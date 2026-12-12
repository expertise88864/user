<#
tools/codex_review.ps1 — 本 repo 唯一的外部 code-review 入口(Codex CLI, read-only)。
與 tools/codex_review.sh 功能等價。

用法:
  .\tools\codex_review.ps1 <mode> <base-ref> [task-context-file]
  .\tools\codex_review.ps1 resume [session-id]

mode:
  diff / targeted / deep  相容模式名稱；皆固定 gpt-6.3-astra / medium / read-only
                          (使用者 2026-12-12 定案,取代 2026-11-18 的 gpt-6.2-astra / medium 與 2026-10-14 的 gpt-6.1-sol / xhigh:
                          任何 review 一律如此,不降級)。
                          完整交付差異，沒有檔案、finding 或輪數上限。
  resume                  修正後沿用同一個已驗證 session，完整重審至通過。

設計原則(勿改):
  * 絕不把完整 diff 放進 prompt 或 argv;Codex 在 repo 內自行跑 git。
  * --ignore-user-config 隔離 ~/.codex/config.toml(不載 plugins/apps/browser/notify/node_repl)。
  * --sandbox read-only:Codex 不得寫檔、commit、跑 tests/build/lint/probe。
  * 持續修正至通過;後續各輪必須 resume 同一 session。
  * 結果只讀「最後一則訊息」(-o),不掃整份輸出(prompt 回顯會誤判)。

環境變數(選用):
  CODEX_REVIEW_VERIFICATION  本機驗證結果摘要,填入 prompt。
  CODEX_REVIEW_HARDEN=0      關閉 web_search/apps 的額外 -c 硬化。
  CODEX_REVIEW_STRICT=0      關閉 --strict-config。
  CODEX_REVIEW_CLI           明示要用的 Codex CLI;未設時由 codex_review_identity.py which
                             挑版本最高者(gpt-6.3-astra 需要 0.177.3 以上,2026-12-12 實測 0.169.1 被拒)。
                             不論哪一支,實際模型/effort 一律由 session 紀錄驗證。
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Mode,
    [Parameter(Mandatory = $false)][string]$BaseRef,
    [Parameter(Mandatory = $false)][string]$TaskContextFile
)

# 刻意用 Continue 而非 Stop:PS 5.1 對 native exe 做 2>&1 會把每行 stderr 包成 NativeCommandError,
# 在 Stop 模式下被誤判為終止錯誤。本腳本改以 $LASTEXITCODE 與明確 Die() 控制流程。
$ErrorActionPreference = 'Continue'
$Model = 'gpt-6.3-astra'
$Harden = if ($env:CODEX_REVIEW_HARDEN) { $env:CODEX_REVIEW_HARDEN } else { '1' }
$Strict = if ($env:CODEX_REVIEW_STRICT) { $env:CODEX_REVIEW_STRICT } else { '1' }

function Die([string]$Msg) { [Console]::Error.WriteLine("[codex-review] ERROR: $Msg"); exit 64 }

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
# Windows PowerShell 5.1 decodes native output with [Console]::OutputEncoding (the
# ANSI/OEM code page by default), which garbles this checkout's non-ASCII path
# (程式). Every later step - state files, Push-Location, the identity check and the
# safe.directory entry - depends on this value, so read git's UTF-8 output as UTF-8.
$PrevOutputEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    $RepoRoot = & git -C $ScriptDir rev-parse --show-toplevel 2>$null
} finally { [Console]::OutputEncoding = $PrevOutputEncoding }
if ($LASTEXITCODE -ne 0 -or -not $RepoRoot) { Die '必須在 git repository 內執行。' }
$RepoRoot = $RepoRoot.Trim()
# The PR flow, including a backfill of another worktree (CODEX_REVIEW_REPO), runs
# only through tools/codex_review.sh (tools/pr_review.py); never review this checkout instead.
if ($env:CODEX_REVIEW_REPO -or $env:CODEX_REVIEW_TIP) { Die 'PR 流程(CODEX_REVIEW_REPO/TIP)只經 tools/pr_review.py 與 codex_review.sh。' }
$RepoName = Split-Path -Leaf $RepoRoot
$Python = if (Test-Path -LiteralPath (Join-Path $RepoRoot '.venv/Scripts/python.exe') -PathType Leaf) {
    Join-Path $RepoRoot '.venv/Scripts/python.exe'
} elseif (Test-Path -LiteralPath (Join-Path $RepoRoot '.venv/bin/python') -PathType Leaf) {
    Join-Path $RepoRoot '.venv/bin/python'
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    'python'
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
    'python3'
} else { Die 'Python unavailable: install python3 or create the repository .venv.' }
$StateDir = Join-Path $RepoRoot '.codex-review'
if (-not (Test-Path $StateDir)) { New-Item -ItemType Directory -Path $StateDir | Out-Null }
$UsageTsv    = Join-Path $StateDir 'usage.tsv'
$SessionFile = Join-Path $StateDir 'last_session_id'
$PassFile    = Join-Path $StateDir 'last_pass'
$LastMsg     = Join-Path $StateDir 'last_message.txt'
$RawLog      = Join-Path $StateDir 'last_raw.log'

if (-not (Test-Path $UsageTsv)) {
    "timestamp`trepository`tmode`tmodel`teffort`tbase_ref`tsession_id`ttokens_used`tresult`tfindings`tpass" |
        Out-File -FilePath $UsageTsv -Encoding utf8
}

switch ($Mode) {
    'diff'     { $Effort = 'medium' }
    'targeted' { $Effort = 'medium' }
    'deep'     { $Effort = 'medium' }
    'resume'   { $Effort = '' }
    default    { Die "未知 mode '$Mode'(可用:diff | targeted | deep | resume)" }
}

function Build-Flags([string]$EffortValue, [string]$ForMode = '') {
    # 不含內層引號的 -c key=value:codex 對 value 先試 TOML,失敗即當字面字串。
    # 明確不使用:--ask-for-approval(exec 無此旗標)、--skip-git-repo-check、--ephemeral、--dangerously-*。
    $f = @('--ignore-user-config', '--json', '--model', $Model,
           '-c', "model_reasoning_effort=$EffortValue", '-o', $LastMsg)
    # CODE_REVIEW — `codex exec resume` does NOT accept --sandbox/--cd (they are
    # `codex exec` flags). For resume, enforce read-only via the sandbox_mode
    # config override and run in the current dir (resume filters by cwd).
    if ($ForMode -eq 'resume') {
        $f += @('-c', 'sandbox_mode=read-only')
    } else {
        $f += @('--sandbox', 'read-only', '--cd', $RepoRoot)
    }
    if ($Strict -eq '1') { $f += '--strict-config' }
    if ($Harden -eq '1') { $f += @('-c', 'web_search=disabled', '-c', 'features.apps=false') }
    # --ignore-user-config also drops the user's [windows] sandbox setting; without
    # it the Windows read-only sandbox refuses every command (even git diff), and
    # the reviewer reads nothing.
    if ($env:OS -eq 'Windows_NT') { $f += @('-c', 'windows.sandbox=unelevated') }
    return $f
}

# The Windows read-only sandbox runs the reviewer under a restricted token, so
# git refuses a repository owned by BUILTIN\Administrators ("dubious
# ownership") and the reviewer cannot read the diff. Mark only this repository
# safe, only for the review child: GIT_CONFIG_PARAMETERS is command-line scope,
# which git honours for safe.directory; the user's global config is untouched.
function Invoke-ReviewCli([string]$Cli, [string[]]$CliArgs) {
    $saved = $env:GIT_CONFIG_PARAMETERS
    $entry = "'safe.directory'='" + $RepoRoot.Replace("'", "'\''") + "'"
    $env:GIT_CONFIG_PARAMETERS = if ($saved) { "$saved $entry" } else { $entry }
    try {
        # $null | ... closes the CLI's stdin immediately (the prompt is an argv
        # arg); without it the CLI blocks on "Reading additional input from stdin...".
        # Out-Host keeps the transcript out of this function's return value.
        $null | & $Cli @CliArgs 2>&1 | Tee-Object -FilePath $RawLog | Out-Host
        $code = $LASTEXITCODE
    } finally { $env:GIT_CONFIG_PARAMETERS = $saved }
    return $code
}

function Resolve-Cli {
    if ($env:CODEX_REVIEW_CLI) { $cli = $env:CODEX_REVIEW_CLI }
    else {
        # Both ends UTF-8, or a non-ASCII CLI path (e.g. under a Chinese user name)
        # comes back garbled: `-X utf8` makes Python write UTF-8 even when redirected
        # (otherwise the Windows locale code page), and PowerShell 5.1 decodes native
        # output with [Console]::OutputEncoding (otherwise the console code page).
        $prevEncoding = [Console]::OutputEncoding
        try {
            [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
            $found = @(& $Python -X utf8 (Join-Path $ScriptDir 'codex_review_identity.py') which)
            $whichCode = $LASTEXITCODE
        } finally { [Console]::OutputEncoding = $prevEncoding }
        $cli = if ($whichCode -eq 0 -and $found.Count -ge 1) { $found[0].Trim() } else { '' }
    }
    if (-not $cli) { Die '找不到可用的 Codex CLI;不降級到其他模型。' }
    # A batch shim runs through cmd.exe, which cuts the multi-line prompt at its first
    # newline (PR #164); use the native codex.exe instead (codex_review_identity.py which).
    # A bare name (CODEX_REVIEW_CLI=codex) is judged by the command it resolves to:
    # PATHEXT can pick npm's codex.cmd (or codex.ps1) shim.
    $resolved = $cli
    $command = Get-Command -Name $cli -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.CommandType -in @('Application', 'ExternalScript')) { $resolved = $command.Source }
    if ($resolved -match '\.(cmd|bat|ps1)$') { Die 'CODEX_REVIEW_CLI 不可為 .cmd/.bat/.ps1 shim(多行 prompt 會被截斷);請指定原生 codex.exe。' }
    Write-Host "[codex-review] cli=$cli"
    return $cli
}

function Test-SessionId([string]$Value) {
    return $Value -match '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
}
function Get-ReviewEvents {
    if (Test-Path $RawLog) {
        foreach ($line in Get-Content $RawLog) {
            try { $line | ConvertFrom-Json -ErrorAction Stop } catch { }
        }
    }
}
$VerifiedSid = 'unavailable'
$VerifiedTokens = 'unavailable'
function Get-SessionId { return $script:VerifiedSid }
function Get-TokensUsed { return $script:VerifiedTokens }
function Verify-ActualSession([string]$ExpectedSid = '') {
    $proof = Join-Path $StateDir 'last_identity.json'
    if (Test-Path $proof) { Remove-Item -LiteralPath $proof -ErrorAction Stop }
    $a = @((Join-Path $ScriptDir 'codex_review_identity.py'), '--raw-log', $RawLog,
           '--repo', $RepoRoot, '--started-at', [string]$ReviewStartedAt, '--proof', $proof)
    if ($ExpectedSid) { $a += @('--expected-session', $ExpectedSid) }
    $identity = @(& $Python @a)
    if ($LASTEXITCODE -ne 0 -or $identity.Count -ne 1) { return $false }
    $fields = $identity[0] -split "`t"
    if ($fields.Count -ne 2 -or -not (Test-SessionId $fields[0])) { return $false }
    $script:VerifiedSid = $fields[0]
    $script:VerifiedTokens = $fields[1]
    return $true
}
function Get-Result {
    # CODE_REVIEW — the verdict is the LAST non-blank line, matched EXACTLY. A
    # substring match over the whole message reads "...I cannot APPROVE." as
    # APPROVE. Codex is instructed to end with exactly APPROVE / REQUEST_CHANGES.
    if (-not (Test-Path $LastMsg)) { return 'UNKNOWN' }
    $lines = @(Get-Content $LastMsg | Where-Object { $_.Trim() -ne '' })
    if ($lines.Count -eq 0) { return 'UNKNOWN' }
    $last = $lines[-1].Trim()
    if ($last -eq 'APPROVE') { return 'APPROVE' }
    if ($last -eq 'REQUEST_CHANGES') { return 'REQUEST_CHANGES' }
    return 'UNKNOWN'
}
function Get-FindingCount {
    if (-not (Test-Path $LastMsg)) { return 'unavailable' }
    $t = Get-Content $LastMsg -Raw
    if ($t -match 'NO_ACTIONABLE_FINDINGS') { return 0 }
    $n = ([regex]::Matches($t, '(?im)^\s*[-*]?\s*severity:')).Count
    if ($n -gt 0) { return $n }
    return 'unavailable'
}
function Test-Untrusted([int]$Rc, [string]$Result) {
    # CODE_REVIEW — trustworthiness is decided by codex's EXIT CODE plus whether
    # a clean verdict was produced, NOT by grepping the transcript. The old
    # grep-the-raw-log approach false-tripped whenever the reviewed DIFF itself
    # contained "rate limit" / "usage limit" / "try again at" (e.g. reviewing
    # this wrapper). A genuine rate-limit / crash makes codex exit non-zero and
    # leaves no verdict in the freshly-truncated last-message file. Use OR, not
    # AND: a zero-exit run that still produced no clean verdict (e.g. a final
    # line of "…I cannot APPROVE.") must also be treated as untrusted.
    return ($Rc -ne 0 -or $Result -eq 'UNKNOWN')
}
function Write-Usage([string]$M, [string]$E, [string]$B, [int]$Pass, [string]$Verdict = '') {
    $sid = Get-SessionId; $tok = Get-TokensUsed; $res = Get-Result; $fnd = Get-FindingCount
    if ($Verdict) { $res = $Verdict }
    $ts = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    "$ts`t$RepoName`t$M`t$Model`t$E`t$B`t$sid`t$tok`t$res`t$fnd`t$Pass" |
        Out-File -FilePath $UsageTsv -Append -Encoding utf8
    return $res
}

# ================= resume(第二輪) =================
if ($Mode -eq 'resume') {
    # CODE_REVIEW — resume MUST continue the SAME session the successful first
    # pass recorded; an explicit id must equal the recorded one, else we'd resume
    # an unrelated session while recording THIS task as pass 2 unreviewed.
    $RecordedSid = if (Test-Path $SessionFile) { (Get-Content $SessionFile -Raw).Trim() } else { '' }
    $Sid = $BaseRef   # 第二個位置參數在 resume 模式下即 session-id
    if (-not $Sid) {
        if (-not $RecordedSid) { Die "找不到第一輪 session id($SessionFile 不存在)。請先在同一 repo 完成第一輪。" }
        $Sid = $RecordedSid
    }
    elseif ($RecordedSid -and $Sid -ne $RecordedSid) {
        Die "提供的 session id($Sid)與本 repo 第一輪紀錄的($RecordedSid)不符。resume 只能沿用同一 task 的 session,拒絕跨 session/跨 task resume。"
    }
    elseif (-not $RecordedSid) {
        Die "本 repo 沒有第一輪 session 紀錄可比對;拒絕以未經驗證的 session id resume。"
    }
    if (-not (Test-SessionId $Sid)) { Die "session id 不是合法 UUID: '$Sid'。" }
    $Sid = $Sid.ToLowerInvariant()
    $PrevPass = if (Test-Path $PassFile) { (Get-Content $PassFile -Raw).Trim() } else { '0' }
    $PassNumber = 0
    if (-not [int]::TryParse($PrevPass, [ref]$PassNumber) -or $PassNumber -lt 1 -or $PassNumber -eq [int]::MaxValue) {
        Die "後續審查必須先有成功的第一輪(目前 pass=$PrevPass)。"
    }
    $NextPass = $PassNumber + 1

    # Failed attempts remain in the usage history but cannot replace the last
    # completed, identity-verified profile for this exact recorded session.
    $verifiedRows = @(Get-Content $UsageTsv | Where-Object {
        $row = $_ -split "`t"
        $pass = 0
        $row.Count -ge 11 -and $row[6] -eq $Sid -and
            $row[8] -in @('APPROVE', 'REQUEST_CHANGES') -and
            [int]::TryParse($row[10], [ref]$pass) -and $pass -ge 1
    })
    if (-not $verifiedRows.Count) { Die 'No completed verified row for this session; start a fresh first review.' }
    $last = $verifiedRows[-1] -split "`t"
    if ($last.Count -lt 7 -or $last[3] -ne $Model -or $last[4] -ne 'medium' -or $last[6] -ne $Sid) {
        Die "Recorded session profile is not $Model/medium; start a fresh first review."
    }
    $ResumeEffort = 'medium'
    $ResumeBase   = if ($last.Count -ge 6 -and $last[5]) { $last[5] } else { 'unavailable' }

    $ResumePrompt = @'
Follow-up review pass. Re-read the COMPLETE current delivery scope: staged,
unstaged, committed-but-unpushed, relevant untracked and generated files. Verify
confirmed prior findings and read all changed OLD/NEW content through END in
bounded chunks; do not sample or restrict this pass to corrections only.
Remain strictly read-only: do not modify files, run tests, builds, linters,
package managers, application code, probes, web search, browser, apps,
connectors, or external MCP tools. End with exactly APPROVE or REQUEST_CHANGES.
'@

    $flags = Build-Flags $ResumeEffort 'resume'
    Write-Host "[codex-review] resume session=$Sid effort=$ResumeEffort (pass $NextPass)"
    '' | Out-File -FilePath $LastMsg -Encoding utf8
    $args2 = @('exec', 'resume', $Sid) + $flags + @($ResumePrompt)
    # $null | ... closes codex's stdin immediately; the prompt is passed as an
    # argv arg, so without this the CLI blocks on "Reading additional input from
    # stdin..." when run non-interactively.
    $CodexCli = Resolve-Cli
    $ReviewStartedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    Push-Location -LiteralPath $RepoRoot -ErrorAction Stop
    try {
        $rc = Invoke-ReviewCli $CodexCli $args2
    } finally { Pop-Location }
    $result = Get-Result
    # Untrusted run: do NOT advance pass state (finding 3) — a failed pass-2 must
    # not be permanently recorded as done.
    if ((Test-Untrusted $rc $result) -or -not (Verify-ActualSession $Sid)) {
        [Console]::Error.WriteLine("[codex-review] codex exec resume 未正常完成(rc=$rc,無明確結論)—— 結果不可信,勿據此 push。")
        [void](Write-Usage 'resume' $ResumeEffort $ResumeBase $PassNumber 'UNKNOWN')
        exit 4
    }
    [string]$NextPass | Out-File -FilePath $PassFile -Encoding ascii -NoNewline
    [void](Write-Usage 'resume' $ResumeEffort $ResumeBase $NextPass)
    Write-Host "`n[codex-review] result=$result (pass $NextPass)"
    if ($result -eq 'APPROVE') { exit 0 } elseif ($result -eq 'REQUEST_CHANGES') { exit 2 } else { exit 5 }
}

# ================= 第一輪 =================
if (-not $BaseRef) { Die "缺少 base-ref。例:.\tools\codex_review.ps1 $Mode origin/main [task-context-file]" }
& git -C $RepoRoot rev-parse --verify --quiet "$BaseRef^{commit}" | Out-Null
if ($LASTEXITCODE -ne 0) { Die "base-ref '$BaseRef' 不存在或無法解析為 commit。請提供有效的 base(如 origin/main)。" }

if ($TaskContextFile) {
    if (-not (Test-Path $TaskContextFile)) { Die "task-context 檔不存在:$TaskContextFile" }
    $ctx = Get-Content $TaskContextFile -Raw
    if ($ctx -match '(?m)^(diff --git |@@ |index [0-9a-f]+\.\.)') {
        Die 'task-context 檔看起來含有 diff。task-context 只能放任務摘要/驗收標準/預期行為/non-goals/本機測試結果/已知限制。'
    }
} else { $ctx = '(no task context supplied)' }
$ver = if ($env:CODEX_REVIEW_VERIFICATION) { $env:CODEX_REVIEW_VERIFICATION } else { '(not supplied by caller)' }

$PromptTemplate = @'
You are an independent senior software engineer performing a read-only code
review of an implementation written by another coding model.

REVIEW MODE:
{{MODE}}

REVIEW BASE:
{{BASE}}

TASK CONTEXT:
{{TASK_CONTEXT}}

LOCAL VERIFICATION:
{{VERIFICATION_RESULTS}}

Operate strictly in read-only mode.

Do not modify, create, delete, rename, format, stage, commit, revert, or patch
any file.

Do not install dependencies.

Do not run tests, builds, linters, formatters, package managers, migrations,
application code, or ad hoc Python/Node probes.

Do not use web search, browser, computer use, apps, connectors, plugins, or
external MCP tools.

Start from the repository's actual Git state:

1. Inspect `git status --short`.
2. Inspect staged and unstaged changes.
3. When a valid base ref is supplied, calculate the merge base and inspect the
   branch diff against it.
4. Include relevant untracked source files explicitly.
5. Identify the exact runtime behavior changed by the implementation.

Start from the diff, but do not limit the review to changed lines when directly
related repository context is required.

Repository exploration must be driven by a concrete concern raised by the
diff.

Prioritize:

1. Direct callers and downstream consumers.
2. Referenced interfaces, schemas, shared types, and contracts.
3. Tests directly related to the changed behavior.
4. One analogous implementation when required.

Review the COMPLETE delivery scope: staged, unstaged, committed-but-unpushed,
relevant untracked files, and generated output. Read every changed file in full,
including old/new generated bundles, using bounded chunks through END; continue
when output is truncated. Do not sample, cap additional related files/findings,
or omit generated output merely because it is repetitive. Expand into directly
related callers, contracts, and tests as needed. This diff review is separate
from the project's module-by-module audit and medical/user acceptance.

Report only concrete defects involving:

- incorrect behavior
- regression
- security or authorization
- data integrity
- compatibility
- concurrency or idempotency
- resource leaks
- material error-handling failures
- realistic performance pathologies

Do not report:

- style preferences
- naming preferences
- formatting
- optional refactors
- generic best practices
- speculative concerns
- pre-existing unrelated problems
- missing comments
- duplicated findings
- issues already prevented by existing validation or contracts

Every finding must include:

- severity: P0, P1, P2, or P3
- confidence: high, medium, or low
- exact file and smallest useful line range
- concrete trigger
- observable failure
- repository evidence
- why existing tests do not detect it
- minimal correction direction

If no qualifying defect is found, output:

NO_ACTIONABLE_FINDINGS

End with exactly one of:

APPROVE
REQUEST_CHANGES
'@

$prompt = $PromptTemplate.
    Replace('{{MODE}}', $Mode).
    Replace('{{BASE}}', $BaseRef).
    Replace('{{TASK_CONTEXT}}', $ctx).
    Replace('{{VERIFICATION_RESULTS}}', $ver)

$flags = Build-Flags $Effort
Write-Host "[codex-review] mode=$Mode effort=$Effort base=$BaseRef model=$Model (pass 1, read-only, user-config ignored)"
# Reset pass state AND the recorded session id at the START of a first pass, so
# neither a stale pass=1 nor a stale session id from a prior run can leak into
# this task's resume eligibility.
'0' | Out-File -FilePath $PassFile -Encoding ascii -NoNewline
if (Test-Path $SessionFile) { Remove-Item $SessionFile -Force -ErrorAction SilentlyContinue }
'' | Out-File -FilePath $LastMsg -Encoding utf8
$args1 = @('exec') + $flags + @($prompt)
# $null | ... closes codex's stdin immediately (prompt is an argv arg); without
# it the CLI blocks on "Reading additional input from stdin..." non-interactively.
$CodexCli = Resolve-Cli
$ReviewStartedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
$rc = Invoke-ReviewCli $CodexCli $args1
$result = Get-Result

# Decide trust BEFORE recording pass state (finding 3): an incomplete /
# rate-limited first pass must not become eligible for the resume flow.
if ((Test-Untrusted $rc $result) -or -not (Verify-ActualSession)) {
    [Console]::Error.WriteLine("[codex-review] codex exec 未正常完成(rc=$rc,無明確結論)—— 結果不可信,勿據此 push。")
    [void](Write-Usage $Mode $Effort $BaseRef 0 'UNKNOWN')
    exit 4
}
# Only become resume-eligible if THIS pass's session id was actually captured.
$sidNow = Get-SessionId
$sidNow | Out-File -FilePath $SessionFile -Encoding ascii -NoNewline
if ($sidNow -and $sidNow -ne 'unavailable') {
    '1' | Out-File -FilePath $PassFile -Encoding ascii -NoNewline
} else {
    '0' | Out-File -FilePath $PassFile -Encoding ascii -NoNewline
    [Console]::Error.WriteLine('[codex-review] 警告:未擷取到本輪 session id;resume 不可用(如需第二輪請重跑第一輪)。')
}
[void](Write-Usage $Mode $Effort $BaseRef 1)
Write-Host "`n[codex-review] result=$result (pass 1)  usage -> $UsageTsv"
if ($result -eq 'APPROVE') { exit 0 }
elseif ($result -eq 'REQUEST_CHANGES') { exit 2 }
else { [Console]::Error.WriteLine("[codex-review] 未取得明確 APPROVE/REQUEST_CHANGES;請人工檢視 $LastMsg"); exit 5 }
