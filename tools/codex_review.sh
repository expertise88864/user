#!/usr/bin/env bash
# tools/codex_review.sh — 本 repo 唯一的外部 code-review 入口(Codex CLI, read-only)。
#
# 用法:
#   tools/codex_review.sh <mode> <base-ref> [task-context-file]
#   tools/codex_review.sh resume [session-id]
#
# mode:
#   diff / targeted / deep  相容模式名稱；皆固定 gpt-6.3-astra / medium / read-only
#                           (使用者 2026-12-12 定案,取代 2026-11-18 的 gpt-6.2-astra / medium 與 2026-10-14 的 gpt-6.1-sol / xhigh:
#                           任何 review 一律如此,不降級)。
#                           完整交付差異，沒有檔案、finding 或輪數上限。
#   resume                  修正後沿用同一個已驗證 session 續審至通過。上一輪可信審查
#                           的 HEAD 若仍是目前 HEAD 的祖先，只審「該 HEAD..HEAD + 未提交
#                           變更」並複核先前 finding(使用者 2026-10-15 定案);否則完整重審。
#                           生成物(tools/review_scope.py 清單)首輪與續審都只審產生器、
#                           源頭與少量抽樣頁,一致性由 CI 的生成物一致性 job 把關。
#
# 設計原則(勿改):
#   * 絕不把完整 diff 放進 prompt 或 argv;Codex 在 repo 內自行跑 git。
#   * --ignore-user-config 隔離 ~/.codex/config.toml(不載 plugins/apps/browser/notify/node_repl)。
#   * --sandbox read-only:Codex 不得寫檔、commit、跑 tests/build/lint/probe。
#   * 迭代到 APPROVE 為止,無輪數上限(使用者定案 2026-07-13,取代舊「最多兩輪」);
#     每一輪都必須 resume 同一 session,不得重建。
#   * 結果只讀「最後一則訊息」(-o),不掃整份輸出 —— 否則 prompt 回顯裡的
#     "APPROVE or REQUEST_CHANGES" 會被誤判(舊 gate script 的真實 bug)。
#
# 環境變數(選用):
#   CODEX_REVIEW_VERIFICATION  本機驗證結果摘要(單/多行字串),會填入 prompt。
#   CODEX_REVIEW_HARDEN=0      關閉 web_search/apps 的額外 -c 硬化(若該 CLI 版本不認這些鍵)。
#   CODEX_REVIEW_STRICT=0      關閉 --strict-config。
#   CODEX_REVIEW_CLI           明示要用的 Codex CLI;未設時由 codex_review_identity.py which
#                              挑版本最高者(gpt-6.3-astra 需要 0.177.3 以上,2026-12-12 實測 0.169.1 被拒)。
#                              不論哪一支,實際模型/effort 一律由 session 紀錄驗證。
#   CODEX_REVIEW_TIP / CODEX_REVIEW_BASE
#                              tools/pr_review.py 設定:整個 PR 一次審查(使用者 2026-10-15 定案),
#                              範圍為 merge-base(main, head)..head。TIP 必須是目前 checkout 的 HEAD。
#   CODEX_REVIEW_PREV_TIP      PR 續審時上一次裁決的 head;續審涵蓋 PREV_TIP..TIP 的所有變更。
#   CODEX_REVIEW_FULL_RESUME   PR 續審時上一次裁決無法接續(rebase 使其 head 不在歷史中,或舊版工具記錄、
#                              沒有審查鏈):同一 session 完整重審。
#   CODEX_REVIEW_REBUTTAL_FILE PR 續審時對 REJECTED finding 的證據(不可含 diff),審查者自行查證。
set -uo pipefail

MODEL="gpt-6.3-astra"
HARDEN="${CODEX_REVIEW_HARDEN:-1}"
STRICT="${CODEX_REVIEW_STRICT:-1}"

die() { echo "[codex-review] ERROR: $*" >&2; exit 64; }

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)" \
  || die "必須在 git repository 內執行。"
# PR backfill (tools/pr_review.py --checkout): review another worktree of this same
# repository, checked out at the historical PR head, with THIS (current) tooling and
# profile. The historical checkout's own tools would run an earlier model/effort.
if [ -n "${CODEX_REVIEW_REPO:-}" ]; then
  [ -n "${CODEX_REVIEW_TIP:-}" ] || die "CODEX_REVIEW_REPO 只用於 PR 流程(需 CODEX_REVIEW_TIP)。"
  OWN_COMMON="$(cd "$SCRIPT_DIR" && cd "$(git rev-parse --git-common-dir)" && pwd -P)" \
    || die "無法解析工具所在 repository。"
  TARGET_ROOT="$(git -C "$CODEX_REVIEW_REPO" rev-parse --show-toplevel 2>/dev/null)" \
    || die "CODEX_REVIEW_REPO 不是 git checkout。"
  TARGET_COMMON="$(cd "$TARGET_ROOT" && cd "$(git rev-parse --git-common-dir)" && pwd -P)" \
    || die "無法解析 CODEX_REVIEW_REPO 的 repository。"
  [ "$OWN_COMMON" = "$TARGET_COMMON" ] || die "CODEX_REVIEW_REPO 必須是同一個 repository 的 worktree。"
  REPO_ROOT="$TARGET_ROOT"
fi
REPO_NAME="$(basename "$REPO_ROOT")"
# Python runs the identity verifier and CLI discovery outside the reviewer sandbox,
# so it comes from the tooling checkout, never from a backfilled worktree.
TOOL_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)"   || die "必須在 git repository 內執行。"
# PR flow (tools/pr_review.py): this wrapper reviews the checked-out HEAD, so the
# named PR head must be exactly that commit; never review one head and label another.
TIP=""
if [ -n "${CODEX_REVIEW_TIP:-}" ]; then
  TIP="$(git -C "$REPO_ROOT" rev-parse --verify --quiet "${CODEX_REVIEW_TIP}^{commit}" 2>/dev/null)" \
    || die "CODEX_REVIEW_TIP 無法解析為 commit。"
  [ "$TIP" = "$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null)" ] \
    || die "CODEX_REVIEW_TIP 不是目前的 HEAD;請先 checkout 該 PR head。"
fi
if [ -n "${CODEX_REVIEW_BASE:-}" ]; then
  printf '%s' "$CODEX_REVIEW_BASE" | grep -Eq '^[0-9a-f]{40}$' \
    || die "CODEX_REVIEW_BASE 必須是完整 commit SHA。"
fi
if [ -x "$TOOL_ROOT/.venv/Scripts/python.exe" ]; then
  PYTHON="$TOOL_ROOT/.venv/Scripts/python.exe"
elif [ -x "$TOOL_ROOT/.venv/bin/python" ]; then
  PYTHON="$TOOL_ROOT/.venv/bin/python"
elif command -v python >/dev/null 2>&1; then
  PYTHON="python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
else
  die "Python unavailable: install python3 or create the repository .venv."
fi
STATE_DIR="$REPO_ROOT/.codex-review"
mkdir -p "$STATE_DIR"
USAGE_TSV="$STATE_DIR/usage.tsv"
SESSION_FILE="$STATE_DIR/last_session_id"
PASS_FILE="$STATE_DIR/last_pass"
LAST_MSG="$STATE_DIR/last_message.txt"
# HEAD commit of the last trusted pass of the current session; resume reviews only
# what changed after it.
REVIEWED_HEAD_FILE="$STATE_DIR/last_reviewed_head"
RAW_LOG="$STATE_DIR/last_raw.log"

[ -s "$USAGE_TSV" ] || printf 'timestamp\trepository\tmode\tmodel\teffort\tbase_ref\tsession_id\ttokens_used\tresult\tfindings\tpass\n' > "$USAGE_TSV"

MODE="${1:-}"
[ -n "$MODE" ] || die "缺少 mode。用法: $0 <diff|targeted|deep> <base-ref> [task-context-file] | $0 resume [session-id]"

case "$MODE" in
  diff) EFFORT="medium" ;;
  targeted) EFFORT="medium" ;;
  deep) EFFORT="medium" ;;
  resume) EFFORT="" ;;
  *) die "未知 mode '$MODE'(可用:diff | targeted | deep | resume)" ;;
esac

# ---------- codex 旗標(read-only + 隔離) ----------
build_flags() {   # $1 = effort ; $2 = "resume" to build resume-compatible flags
  # 刻意用不含內層引號的 -c key=value:codex 對 value 先試 TOML,失敗即當字面字串
  # (bare `medium`/`disabled` → 字串;`false` → 布林)。跨 bash/PowerShell quoting 最穩。
  FLAGS=(--ignore-user-config --json --model "$MODEL" -c "model_reasoning_effort=$1" -o "$LAST_MSG")
  # CODE_REVIEW — `codex exec resume` (this CLI, 0.145.0-alpha.2) does NOT accept
  # `--sandbox` or `--cd`; those belong to `codex exec`. For resume, enforce
  # read-only via the `sandbox_mode` config override and run in the current dir
  # (resume already filters sessions by cwd, and we invoke from the repo root).
  if [ "${2:-}" = "resume" ]; then
    FLAGS+=(-c "sandbox_mode=read-only")
  else
    FLAGS+=(--sandbox read-only --cd "$REPO_ROOT")
  fi
  [ "$STRICT" = "1" ] && FLAGS+=(--strict-config)
  if [ "$HARDEN" = "1" ]; then
    FLAGS+=(-c "web_search=disabled" -c "features.apps=false")
  fi
  # --ignore-user-config also drops the user's [windows] sandbox setting; without
  # it the Windows read-only sandbox refuses every command (even git diff), and
  # the reviewer reads nothing.
  case "${OS:-}$(uname -s 2>/dev/null)" in
    *Windows_NT*|*MINGW*|*MSYS*|*CYGWIN*) FLAGS+=(-c "windows.sandbox=unelevated") ;;
  esac
  # 明確不使用:--ask-for-approval(此 CLI 的 exec 無此旗標,非互動預設即 never)、
  #             --skip-git-repo-check、--ephemeral(第二輪要 resume)、--dangerously-*。
}

# The Windows read-only sandbox runs the reviewer under a restricted token, so
# git refuses a repository owned by BUILTIN\Administrators ("dubious
# ownership") and the reviewer cannot read the diff. Mark only this repository
# safe, only for the review child: GIT_CONFIG_PARAMETERS is command-line scope,
# which git honours for safe.directory; the user's global config is untouched.
review_git_scope() {
  local quoted
  quoted="$(printf '%s' "$REPO_ROOT" | sed "s/'/'\\\\''/g")"
  export GIT_CONFIG_PARAMETERS="${GIT_CONFIG_PARAMETERS:+$GIT_CONFIG_PARAMETERS }'safe.directory'='$quoted'"
}

resolve_cli() {
  if [ -n "${CODEX_REVIEW_CLI:-}" ]; then
    CODEX_CLI="$CODEX_REVIEW_CLI"
  else
    # -X utf8: Python writes the (possibly non-ASCII) path as UTF-8 even when piped.
    # From the tooling checkout: discovery executes candidates (--version) unsandboxed.
    CODEX_CLI="$(cd "$TOOL_ROOT" && "$PYTHON" -X utf8 "$SCRIPT_DIR/codex_review_identity.py" which | head -1 | tr -d '\r')" ||
      CODEX_CLI=""
  fi
  [ -n "$CODEX_CLI" ] || die "找不到可用的 Codex CLI;不降級到其他模型。"
  # A batch shim runs through cmd.exe, which cuts the multi-line prompt at its first
  # newline (PR #164); use the native codex.exe instead (codex_review_identity.py which).
  # A bare name (CODEX_REVIEW_CLI=codex) is judged by what it resolves to.
  local resolved="$CODEX_CLI"
  case "$CODEX_CLI" in
    */*|*\\*) ;;
    *) resolved="$(command -v -- "$CODEX_CLI" 2>/dev/null || printf '%s' "$CODEX_CLI")" ;;
  esac
  case "$(printf '%s' "$resolved" | tr 'A-Z' 'a-z')" in
    *.cmd|*.bat|*.ps1) die "CODEX_REVIEW_CLI 不可為 .cmd/.bat/.ps1 shim(多行 prompt 會被截斷);請指定原生 codex.exe。" ;;
  esac
  echo "[codex-review] cli=$CODEX_CLI"
  review_git_scope
}

# Generated output in a committed range (tools/review_scope.py, D-19): the reviewer
# reads generators and sources in full and only a sample of generated files. If the
# classification fails, nothing is sampled: every changed file is read in full.
scope_section() {   # $1 = from commit ; $2 = to commit
  local out
  out="$("$PYTHON" -X utf8 "$SCRIPT_DIR/review_scope.py" "$1" "$2" 2>/dev/null)" && [ -n "$out" ] ||
    out="Generated-output classification unavailable: read every changed file in full."
  printf 'REVIEW SCOPE (committed range %s..%s):\n%s' "$1" "$2" "$out"
}

# ---------- 解析輸出 ----------
# 舊版接受「任意 36 個 hex 或連字號」,那不是 UUID 形狀 —— 例如全連字號也會過,
# 然後被寫進 last_session_id 成為之後每一輪都信任的壞紀錄。改為錨定 8-4-4-4-12。
VERIFIED_SID="unavailable"
VERIFIED_TOKENS="unavailable"
extract_session_id() { printf '%s' "$VERIFIED_SID"; }
extract_tokens() { printf '%s' "$VERIFIED_TOKENS"; }
verify_actual_session() {
  local identity
  local a=("$SCRIPT_DIR/codex_review_identity.py" --raw-log "$RAW_LOG"
           --repo "$REPO_ROOT" --started-at "$REVIEW_STARTED_AT"
           --proof "$STATE_DIR/last_identity.json")
  rm -f "$STATE_DIR/last_identity.json"
  [ -z "${1:-}" ] || a+=(--expected-session "$1")
  identity="$("$PYTHON" "${a[@]}")" || return 1
  IFS=$'\t' read -r VERIFIED_SID VERIFIED_TOKENS <<< "$identity"
  [ -n "$VERIFIED_SID" ] && [ -n "$VERIFIED_TOKENS" ]
}
extract_result() {
  # CODE_REVIEW — the verdict is the LAST non-blank line, matched EXACTLY. A
  # substring grep over the whole message misreads "...I cannot APPROVE." as
  # APPROVE. Codex is instructed to end with exactly APPROVE / REQUEST_CHANGES.
  [ -s "$LAST_MSG" ] || { echo "UNKNOWN"; return; }
  local last
  last="$(grep -vE '^[[:space:]]*$' "$LAST_MSG" | tail -1 | tr -d '[:space:]')"
  case "$last" in
    APPROVE)         echo "APPROVE" ;;
    REQUEST_CHANGES) echo "REQUEST_CHANGES" ;;
    *)               echo "UNKNOWN" ;;
  esac
}
extract_findings() {
  [ -s "$LAST_MSG" ] || { echo "unavailable"; return; }
  local n; n="$(grep -ciE '^[[:space:]]*[-*]?[[:space:]]*severity:' "$LAST_MSG" || true)"
  if grep -q 'NO_ACTIONABLE_FINDINGS' "$LAST_MSG"; then echo 0
  elif [ -n "$n" ] && [ "$n" -gt 0 ] 2>/dev/null; then echo "$n"
  else echo "unavailable"; fi
}
# CODE_REVIEW — trustworthiness is decided by codex's EXIT CODE plus whether a
# clean verdict was produced, NOT by grepping the transcript. The old
# grep-the-raw-log approach false-tripped whenever the reviewed DIFF itself
# contained "rate limit" / "usage limit" / "try again at" — e.g. when reviewing
# THIS wrapper. A genuine rate-limit / crash makes `codex exec` exit non-zero
# and leaves no APPROVE/REQUEST_CHANGES verdict in the (freshly-truncated)
# last-message file.
run_untrusted() {   # $1 = codex exit code ; $2 = extracted verdict
  # Untrusted if EITHER codex exited non-zero OR no clean APPROVE/REQUEST_CHANGES
  # verdict was produced. (An earlier AND let a zero-exit "…I cannot APPROVE."
  # advance pass state and become resume-eligible.)
  [ "$1" -ne 0 ] || [ "$2" = "UNKNOWN" ]
}

log_usage() {  # $1 mode $2 effort $3 base $4 pass $5 optional verdict
  local sid tok res fnd
  sid="$(extract_session_id)"; [ -n "$sid" ] || sid="unavailable"
  tok="$(extract_tokens)";     [ -n "$tok" ] || tok="unavailable"
  res="$(extract_result)"
  [ -z "${5:-}" ] || res="$5"
  fnd="$(extract_findings)"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$REPO_NAME" "$1" "$MODEL" "$2" "$3" "$sid" "$tok" "$res" "$fnd" "$4" >> "$USAGE_TSV"
  echo "$res"
}

# ================= resume(第二輪) =================
if [ "$MODE" = "resume" ]; then
  # CODE_REVIEW — the resume MUST continue the SAME session the successful first
  # pass recorded. Accepting an arbitrary explicit id would resume an unrelated
  # session (e.g. another task's) while recording THIS task as pass 2 without
  # ever reviewing its corrections. So an explicit id must equal the recorded one.
  # UUID 大小寫不敏感,但 shell 字串比較敏感。格式檢查接受 A-F,所以貼上大寫版本
  # 的**同一個** session 會被判成「不同 session」而拒絕 —— 那會把人推去開新
  # session,正是本守衛要防的事。兩邊都正規化成小寫再比(codex 輸出本即小寫)。
  RECORDED_SID="$(cat "$SESSION_FILE" 2>/dev/null | tr 'A-Z' 'a-z' || true)"
  SID="$(printf '%s' "${2:-}" | tr 'A-Z' 'a-z')"
  if [ -z "$SID" ]; then
    [ -n "$RECORDED_SID" ] || die "找不到第一輪 session id($SESSION_FILE 不存在)。請先在同一 repo 完成第一輪。"
    SID="$RECORDED_SID"
  elif [ -n "$RECORDED_SID" ] && [ "$SID" != "$RECORDED_SID" ]; then
    die "提供的 session id($SID)與本 repo 第一輪紀錄的($RECORDED_SID)不符。resume 只能沿用同一 task 的 session,拒絕跨 session/跨 task resume。"
  elif [ -z "$RECORDED_SID" ]; then
    die "本 repo 沒有第一輪 session 紀錄可比對;拒絕以未經驗證的 session id resume。"
  fi
  # 比對相符還不夠:紀錄本身可能是壞的(檔案損毀,或 extract_session_id 的
  # 寬鬆 regex 收到 36 個 hex/連字號的雜訊)。那種值會通過「有紀錄」與「相符」
  # 兩道檢查後直接送進 codex —— 而 `codex exec resume <非UUID>` 不會報錯,
  # 它會**靜默開一個全新 session**,其裁決會被當成本次結果放行 push。
  # 所以必須驗**最終選定**的 SID 形狀,不是只驗來源。
  if ! printf '%s' "$SID" | grep -Eq '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'; then
    die "session id 不是合法 UUID:'$SID'。若 $SESSION_FILE 內容已損毀,請刪除它並重跑第一輪。"
  fi
  PREV_PASS="$(cat "$PASS_FILE" 2>/dev/null || echo 0)"
  # 舊版硬性 `= "1"`,即「每個 task 最多兩輪」——那與 CLAUDE.md 現行「迭代到
  # APPROVE 為止、無輪數上限」(使用者 2026-07-13 定案)衝突。實務上只能靠
  # **開新 session 繞過**,而那會丟掉前一輪上下文、讓審查者重新探索整個 repo
  # (更貴,且會重複回報已修的東西)。改為只要求「至少完成過第一輪」。
  case "$PREV_PASS" in (''|*[!0-9]*) PREV_PASS=0 ;; esac
  [ "${#PREV_PASS}" -le 10 ] && [ "$PREV_PASS" -le 2147483646 ] || die "Invalid pass counter; start a fresh first review."
  [ "$PREV_PASS" -ge 1 ] || die "續審只能在完成第一輪之後執行(目前 pass=$PREV_PASS)。"

  # Keep every failed attempt, but use only a completed verified row for the
  # exact recorded session to select the resume profile.
  VERIFIED_ROW="$(awk -F '\t' -v sid="$SID" '
    { sub(/\r$/, "") }
    tolower($7) == sid && ($9 == "APPROVE" || $9 == "REQUEST_CHANGES") &&
      $11 ~ /^[0-9]+$/ && $11 >= 1 { last=$0 }
    END { print last }' "$USAGE_TSV")"
  [ -n "$VERIFIED_ROW" ] || die "No completed verified row for this session; start a fresh first review."
  [ "$(printf '%s' "$VERIFIED_ROW" | cut -f4)" = "$MODEL" ] &&
    [ "$(printf '%s' "$VERIFIED_ROW" | cut -f5)" = "medium" ] &&
    [ "$(printf '%s' "$VERIFIED_ROW" | cut -f7 | tr 'A-Z' 'a-z')" = "$SID" ] ||
    die "Recorded session profile is not $MODEL/medium; start a fresh first review."
  RESUME_EFFORT="medium"
  RESUME_BASE="$(printf '%s' "$VERIFIED_ROW" | cut -f6)";   [ -n "$RESUME_BASE" ] || RESUME_BASE="unavailable"
  NEXT_PASS=$((PREV_PASS + 1))
  build_flags "$RESUME_EFFORT" resume

  # PR flow (tools/pr_review.py names BASE and TIP) decides the scope itself:
  #   CODEX_REVIEW_PREV_TIP    incremental — every change since the last verdict;
  #   CODEX_REVIEW_FULL_RESUME the last verdict cannot be continued (rebase, legacy) — whole PR again;
  #   neither                  same-head rebuttal — re-examine rejected findings only.
  # Outside the PR flow the wrapper's own last_reviewed_head decides (D-19).
  PREV_TIP="${CODEX_REVIEW_PREV_TIP:-}"
  FULL_FROM="${CODEX_REVIEW_FULL_RESUME:-}"
  REBUTTAL_FILE="${CODEX_REVIEW_REBUTTAL_FILE:-}"
  CUR_HEAD="$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || true)"
  for v in "$PREV_TIP" "$FULL_FROM"; do
    [ -z "$v" ] || printf '%s' "$v" | grep -Eq '^[0-9a-f]{40}$' || die "CODEX_REVIEW_PREV_TIP／CODEX_REVIEW_FULL_RESUME 必須是完整 40 碼 SHA。"
  done
  [ -z "$PREV_TIP" ] || [ -z "$FULL_FROM" ] || die "CODEX_REVIEW_PREV_TIP 與 CODEX_REVIEW_FULL_RESUME 只能擇一。"
  if [ -n "$PREV_TIP$FULL_FROM" ]; then
    [ -n "$TIP" ] && [ -n "${CODEX_REVIEW_BASE:-}" ] || die "CODEX_REVIEW_PREV_TIP／FULL_RESUME 只用於 PR 續審(需同時有 CODEX_REVIEW_BASE 與 CODEX_REVIEW_TIP)。"
  fi
  if [ -n "$TIP" ] && [ -n "${CODEX_REVIEW_BASE:-}" ]; then
    PR_RANGE="${CODEX_REVIEW_BASE}..${TIP}"
    if [ -n "$PREV_TIP" ]; then
      git -C "$REPO_ROOT" merge-base --is-ancestor "$PREV_TIP" "$TIP" 2>/dev/null || die "CODEX_REVIEW_PREV_TIP 不是 CODEX_REVIEW_TIP 的祖先;請重跑第一輪。"
      [ "$PREV_TIP" != "$TIP" ] || die "CODEX_REVIEW_PREV_TIP 等於 TIP:沒有新 commit 可續審。"
      # An APPROVE here covers the whole new head: earlier passes covered BASE..PREV_TIP,
      # this pass covers PREV_TIP..TIP (the pre-push gate verifies that chain).
      read -r -d '' RESUME_PROMPT <<'RP' || true
Follow-up review pass (INCREMENTAL) of pull request {{RANGE}}. Your earlier
passes in this session reviewed this pull request up to commit {{PREV}}.
Review EVERY change in {{PREV}}..{{TIP}} (git log / git diff {{PREV}}..{{TIP}}),
not only corrections: each new commit gets the same full review contract,
severities and limits as the first pass. Verify that every finding of your
previous verdict is resolved at {{TIP}}; one that is still present stays open.
Read each changed source file through END in bounded chunks. Expand only into
the files this delta touches and the directly related callers, contracts and
tests that a concrete concern raised by the delta requires; do not re-read the
rest of the pull request range.
RP
      RESUME_PROMPT="${RESUME_PROMPT//\{\{PREV\}\}/$PREV_TIP}"
      SCOPE_FROM="$PREV_TIP"
      echo "[codex-review] incremental scope: $PREV_TIP..$TIP"
    elif [ -n "$FULL_FROM" ]; then
      read -r -d '' RESUME_PROMPT <<'RP' || true
Follow-up review pass (FULL). Your previous verdict covered {{FULL_FROM}}, but
this pass cannot build on it: that commit left the pull request history (the
branch was rebased or rewritten), or that verdict was recorded by older tooling
without a review chain. Nothing reviewed earlier can be assumed.
Re-review the COMPLETE pull request range {{RANGE}} under the first-pass review
contract, severities and limits, and verify that every finding of your previous
verdict is resolved at {{TIP}}.
RP
      RESUME_PROMPT="${RESUME_PROMPT//\{\{FULL_FROM\}\}/$FULL_FROM}"
      SCOPE_FROM="$CODEX_REVIEW_BASE"
      echo "[codex-review] full scope (cannot continue from $FULL_FROM): $PR_RANGE"
    else
      [ -n "$REBUTTAL_FILE" ] || die "PR 續審需要 CODEX_REVIEW_PREV_TIP、CODEX_REVIEW_FULL_RESUME 或 rebuttal 檔。"
      [ "$(tr -d '[:space:]' < "$REVIEWED_HEAD_FILE" 2>/dev/null)" = "$TIP" ] || die "同一 head 的反駁續審只能接在該 head 的裁決之後。"
      read -r -d '' RESUME_PROMPT <<'RP' || true
Re-examination pass of pull request {{RANGE}}. No commit was added since your
previous verdict on {{TIP}}; do not re-review the range. Re-examine only the
findings the implementer rebutted below. APPROVE only if no finding of your
previous verdict remains open.
RP
      SCOPE_FROM=""
      echo "[codex-review] rebuttal re-examination on unchanged head $TIP"
    fi
    RESUME_PROMPT="${RESUME_PROMPT//\{\{RANGE\}\}/$PR_RANGE}"
    RESUME_PROMPT="${RESUME_PROMPT//\{\{TIP\}\}/$TIP}"
    SCOPE_TO="$TIP"
  else
    # The earlier passes of this session already reviewed the whole delivery scope.
    # When their HEAD is still an ancestor of the current HEAD, review only what
    # changed since then (user decision 2026-10-15: full re-reads took 4-5 hours).
    PREV_HEAD="$(tr -d '[:space:]' < "$REVIEWED_HEAD_FILE" 2>/dev/null || true)"
    if printf '%s' "$PREV_HEAD" | grep -Eq '^[0-9a-f]{40}$' &&
       git -C "$REPO_ROOT" merge-base --is-ancestor "$PREV_HEAD" HEAD 2>/dev/null; then
      read -r -d '' RESUME_PROMPT <<'RP' || true
Follow-up review pass (INCREMENTAL). Earlier passes of this session reviewed the
complete delivery scope up to commit {{PREV_HEAD}}. Review the COMPLETE delta
since then: `git diff {{PREV_HEAD}} HEAD`, plus staged, unstaged and relevant
untracked changes. Verify that every confirmed prior finding is fixed. Read each
changed source file through END in bounded chunks and expand into directly
related callers, contracts and tests the delta affects.
RP
      RESUME_PROMPT="${RESUME_PROMPT//\{\{PREV_HEAD\}\}/$PREV_HEAD}"
      SCOPE_FROM="$PREV_HEAD"
      echo "[codex-review] incremental scope: $PREV_HEAD..HEAD + uncommitted"
    else
      read -r -d '' RESUME_PROMPT <<'RP' || true
Follow-up review pass. Re-read the COMPLETE current delivery scope: staged,
unstaged, committed-but-unpushed, relevant untracked and generated files. Verify
confirmed prior findings and read all changed OLD/NEW content through END in
bounded chunks; do not restrict this pass to corrections only.
RP
      SCOPE_FROM="$(git -C "$REPO_ROOT" merge-base "$RESUME_BASE" HEAD 2>/dev/null || true)"
      echo "[codex-review] full scope (no reviewed ancestor HEAD recorded)"
    fi
    SCOPE_TO="$CUR_HEAD"
  fi
  # Generated output in this pass's committed scope: generator + sources + a sample.
  if [ -n "$SCOPE_FROM" ] && [ -n "$SCOPE_TO" ]; then
    RESUME_PROMPT="$RESUME_PROMPT

$(scope_section "$SCOPE_FROM" "$SCOPE_TO")"
  fi
  # The caller's local verification summary, as in the first pass.
  if [ -n "${CODEX_REVIEW_VERIFICATION:-}" ]; then
    RESUME_PROMPT="$RESUME_PROMPT

LOCAL VERIFICATION (this pass):
${CODEX_REVIEW_VERIFICATION}"
  fi
  # 反駁續審(使用者定案 2026-10-15):實作者以證據 REJECTED 的 finding,可在同一 session
  # 請審查者重新查證一次;審查者必須自己在 repo 裡核實,不能只憑說法撤回。
  if [ -n "$REBUTTAL_FILE" ]; then
    [ -f "$REBUTTAL_FILE" ] || die "rebuttal 檔不存在:$REBUTTAL_FILE"
    # 縮排的 diff 也算(與 tools/pr_review.py 的 DIFF_MARKER 同一套標記)。
    if grep -qE '^[[:blank:]]*(diff --git[[:blank:]]|@@|index [0-9a-f]+\.\.|(---|\+\+\+)[[:blank:]]+[^[:space:]])' "$REBUTTAL_FILE"; then
      die "rebuttal 檔看起來含 diff。只能放對 REJECTED finding 的證據說明。"
    fi
    RESUME_PROMPT="$RESUME_PROMPT

Implementer rebuttal: the implementer validated your previous findings against the code and REJECTED the ones below with evidence; no code was changed for them. Re-examine each rejected finding in the repository yourself (read-only). Withdraw it only if the evidence holds; otherwise keep it and state the concrete reason. Never withdraw a finding on assertion alone. Rebuttal text:
$(cat "$REBUTTAL_FILE")"
  fi
  RESUME_PROMPT="$RESUME_PROMPT

Remain strictly read-only: do not modify files, run tests, builds, linters,
package managers, application code, probes, web search, browser, apps,
connectors, or external MCP tools. End with exactly APPROVE or REQUEST_CHANGES."

  echo "[codex-review] resume session=$SID effort=$RESUME_EFFORT (pass $NEXT_PASS)"
  : > "$LAST_MSG"
  REVIEW_STARTED_AT="$("$PYTHON" -c 'import time; print(time.time())')" || die "Python unavailable"
  resolve_cli
  (cd "$REPO_ROOT" && "$CODEX_CLI" exec resume "$SID" "${FLAGS[@]}" "$RESUME_PROMPT" </dev/null) 2>&1 | tee "$RAW_LOG"
  CODEX_RC="${PIPESTATUS[0]}"
  RESULT="$(extract_result)"
  # Untrusted run: do NOT advance pass state (finding 3) — a failed pass-2 must
  # not be permanently recorded as "done".
  if run_untrusted "$CODEX_RC" "$RESULT" || ! verify_actual_session "$SID"; then
    echo "[codex-review] codex exec resume 未正常完成(rc=$CODEX_RC,無明確結論)—— 結果不可信,勿據此 push。" >&2
    log_usage "resume" "$RESUME_EFFORT" "$RESUME_BASE" "$PREV_PASS" UNKNOWN >/dev/null
    exit 4
  fi
  echo "$NEXT_PASS" > "$PASS_FILE"
  [ -z "$CUR_HEAD" ] || printf '%s\n' "$CUR_HEAD" > "$REVIEWED_HEAD_FILE"
  log_usage "resume" "$RESUME_EFFORT" "$RESUME_BASE" "$NEXT_PASS" >/dev/null
  echo; echo "[codex-review] result=$RESULT (pass $NEXT_PASS)"
  case "$RESULT" in
    APPROVE) exit 0 ;;
    REQUEST_CHANGES) exit 2 ;;
    *) exit 5 ;;
  esac
fi

# ================= 第一輪 =================
BASE="${2:-}"
[ -n "$BASE" ] || die "缺少 base-ref。例:$0 $MODE origin/main [task-context-file]"
git -C "$REPO_ROOT" rev-parse --verify --quiet "${BASE}^{commit}" >/dev/null \
  || die "base-ref '$BASE' 不存在或無法解析為 commit。請提供有效的 base(如 origin/main)。"

CTX_FILE="${3:-}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [ -n "$CTX_FILE" ]; then
  [ -f "$CTX_FILE" ] || die "task-context 檔不存在:$CTX_FILE"
  if grep -qE '^(diff --git |@@ |index [0-9a-f]+\.\.)' "$CTX_FILE"; then
    die "task-context 檔看起來含有 diff。task-context 只能放任務摘要/驗收標準/預期行為/non-goals/本機測試結果/已知限制。"
  fi
  cp "$CTX_FILE" "$TMP/ctx.txt"
else
  printf '(no task context supplied)\n' > "$TMP/ctx.txt"
fi
if [ -n "${CODEX_REVIEW_VERIFICATION:-}" ]; then printf '%s\n' "$CODEX_REVIEW_VERIFICATION" > "$TMP/ver.txt";
else printf '(not supplied by caller)\n' > "$TMP/ver.txt"; fi

# 靜態 prompt(quoted heredoc:反引號/大括號皆為字面值,絕不含 diff)
cat > "$TMP/prompt.txt" <<'PROMPT'
You are an independent senior software engineer performing a read-only code
review of an implementation written by another coding model.

REVIEW MODE:
{{MODE}}

REVIEW BASE:
{{BASE}}

REVIEW RANGE:
{{RANGE}}

TASK CONTEXT:
{{TASK_CONTEXT}}

LOCAL VERIFICATION:
{{VERIFICATION_RESULTS}}

{{SCOPE}}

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
using bounded chunks through END; continue when output is truncated. Do not cap
additional related files/findings. The one exception is the GENERATED output
listed under REVIEW SCOPE: review it through its generator and source data
and read the sampled files. Expand into directly related callers, contracts, and
tests as needed. This diff review is separate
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
PROMPT

if [ -n "$TIP" ]; then
  RANGE="Committed range $(git -C "$REPO_ROOT" merge-base "$BASE" "$TIP")..$TIP (one whole pull request: merge-base of main .. exact PR head)."
else
  RANGE="Merge base of the review base .. HEAD, plus staged, unstaged and relevant untracked changes."
fi
# 以 sed 注入(多行內容用 r/d,避免特殊字元問題)
sed -i -e "s|{{MODE}}|$MODE|" -e "s|{{BASE}}|$BASE|" -e "s|{{RANGE}}|$RANGE|" \
       "$TMP/prompt.txt"
sed -i -e "/{{TASK_CONTEXT}}/r $TMP/ctx.txt" -e "/{{TASK_CONTEXT}}/d" "$TMP/prompt.txt"
sed -i -e "/{{VERIFICATION_RESULTS}}/r $TMP/ver.txt" -e "/{{VERIFICATION_RESULTS}}/d" "$TMP/prompt.txt"
SCOPE_TIP="${TIP:-$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null)}"
scope_section "$(git -C "$REPO_ROOT" merge-base "$BASE" "$SCOPE_TIP")" "$SCOPE_TIP" > "$TMP/scope.txt"
echo >> "$TMP/scope.txt"
sed -i -e "/{{SCOPE}}/r $TMP/scope.txt" -e "/{{SCOPE}}/d" "$TMP/prompt.txt"

build_flags "$EFFORT"
echo "[codex-review] mode=$MODE effort=$EFFORT base=$BASE model=$MODEL (pass 1, read-only, user-config ignored)"
# Reset pass state AND the recorded session id at the START of a first pass, so
# neither a stale pass=1 nor a stale session id from a prior run can leak into
# this task's resume eligibility.
echo 0 > "$PASS_FILE"
rm -f "$SESSION_FILE" "$REVIEWED_HEAD_FILE"
FIRST_HEAD="$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || true)"
: > "$LAST_MSG"
# CODE_REVIEW — read stdin from /dev/null. The prompt is passed as an argv
# argument; without this, running non-interactively (background / no TTY) makes
# the CLI block forever on "Reading additional input from stdin..." waiting for
# a pipe that never closes.
REVIEW_STARTED_AT="$("$PYTHON" -c 'import time; print(time.time())')" || die "Python unavailable"
resolve_cli
"$CODEX_CLI" exec "${FLAGS[@]}" "$(cat "$TMP/prompt.txt")" </dev/null 2>&1 | tee "$RAW_LOG"
CODEX_RC="${PIPESTATUS[0]}"
RESULT="$(extract_result)"

# CODE_REVIEW — decide trust BEFORE recording pass state (finding 3): an
# incomplete/rate-limited first pass must not become eligible for the
# corrections-only resume flow.
if run_untrusted "$CODEX_RC" "$RESULT" || ! verify_actual_session; then
  echo "[codex-review] codex exec 未正常完成(rc=$CODEX_RC,無明確結論)—— 結果不可信,勿據此 push。" >&2
  log_usage "$MODE" "$EFFORT" "$BASE" 0 UNKNOWN >/dev/null
  exit 4
fi
# Only become resume-eligible if THIS pass's session id was actually captured.
# Otherwise resume would have no verified session to continue (or worse, could
# fall back to a stale one). log_usage persists the session id when present.
if [ "$VERIFIED_SID" != "unavailable" ]; then
  printf '%s' "$VERIFIED_SID" > "$SESSION_FILE"
  echo 1 > "$PASS_FILE"
  [ -z "$FIRST_HEAD" ] || printf '%s\n' "$FIRST_HEAD" > "$REVIEWED_HEAD_FILE"
else
  echo 0 > "$PASS_FILE"
  echo "[codex-review] 警告:未擷取到本輪 session id;resume 不可用(如需第二輪請重跑第一輪)。" >&2
fi
log_usage "$MODE" "$EFFORT" "$BASE" 1 >/dev/null
echo; echo "[codex-review] result=$RESULT (pass 1)  usage → $USAGE_TSV"
case "$RESULT" in
  APPROVE) exit 0 ;;
  REQUEST_CHANGES) exit 2 ;;
  *) echo "[codex-review] 未取得明確 APPROVE/REQUEST_CHANGES;請人工檢視 $LAST_MSG" >&2; exit 5 ;;
esac
