# Project agreements

## 最新使用者定案：所有 review 與第二意見一律 Gemini 4 Neon／high（2026-12-23；2026-12-19 起原為 xhigh，因太花額度改 high）

本節優先於下方所有關於審查模型的敘述（下方 gpt-6.3-astra／gpt-6.2-astra／gpt-6.1-sol、Codex 與 `tools/codex_review.sh` 一律讀成 Gemini 4 Neon／high 與 `tools/gemini_review.py`）；每個 PR 審一次、read-only、逐條驗證 finding、`--resume` 到 APPROVE、一次 `--rebuttal`、quota-pending、補審（`--pr <號碼> --checkout DIR`）、CI 與資料保護等流程不變。
- diff review、PR review、續審、反駁續審、quota-pending 與舊 pending 補審，以及諮詢第二意見，一律 Antigravity CLI（`agy`）的 `gemini-4-neon-high`，經 `tools/pr_review.py` → `tools/gemini_review.py`；第二意見用 `python tools/gemini_review.py ask <問題檔>`。不得 fallback 到其他模型或 effort，不再使用 `codex exec`／`tools/codex_review.sh`（舊 wrapper 與 `tools/codex_review_identity.py` 暫留未用，刪除需使用者同意）。
- commit status 改為 `gemini-review/gemini-4-neon-high`；推 main 的 hook（`_delivery.py`）只認這個 context。`gemini-review/gemini-4-neon-xhigh` 與所有 `codex-review/gpt-*` context 的 APPROVE 只代表切換前已審（已合併／關閉者不再列待審），不再能放行 main，open PR 需以新模型重新首輪審查；它們的 quota-pending 以新模型補審。
- `agy` 沒有唯讀沙箱，wrapper 自己 fail closed：唯讀代理 `ro-reviewer`（只有讀檔與執行指令，無網路搜尋／瀏覽器／子代理／MCP，定義檔逐字比對）、`tools/gemini_review_settings.json`（拒絕寫檔與 URL，只允許純 git 唯讀子指令）、跑完稽核每個工具步驟與 HEAD／工作樹不變，並從本機對話紀錄證明每次生成都是 `gemini-4-neon` + high 代碼；證明不了就不算一輪（exit 6）。
- 本 repo 的差異：wrapper 的狀態檔一律在工具所在 checkout 的 `.codex-review/`（補審另一個 worktree 時也是，`CODEX_REVIEW_TARGET` 指向被審的 worktree）；rebase 或舊版綁定無法接續時的整段續審，改以 PR base 當 `CODEX_REVIEW_PREV_TIP`，請審查者照首輪標準重審 `base..head` 的每個變更；舊 wrapper 會注入的 `tools/review_scope.py` 生成檔抽樣清單，新 wrapper 不注入。
- 只認 Antigravity CLI 1.6.1（winget `Google.AntigravityCLI`，2026-12-19 安裝並登入 Google AI Pro）；升級前須重新核對模型代碼，否則 fail closed。

## 舊定案：所有 review 與第二意見一律 gpt-6.3-astra／medium（2026-12-12，已由上方 2026-12-19 取代）

本節優先於下方所有關於審查模型與 effort 的敘述（下方 2026-11-18 的 gpt-6.2-astra 一節已由本節取代）。
- 所有程式審查（PR review、diff review、`--resume` 續審、反駁續審、quota-pending 與舊 pending 補審）與「諮詢第二意見」的 `codex exec` 一律 `gpt-6.3-astra`、reasoning effort `medium`；仍經 repo wrapper、唯讀、以 session 紀錄證明實際模型與 effort，證明不了就 fail closed，不 fallback 到其他模型或 effort。
- PR commit status 改為 `codex-review/gpt-6.3-astra`；舊 `codex-review/gpt-6.2-astra` 與 `codex-review/gpt-6.1-sol` status、舊 profile 的 session 不再算現行核可，也不能 `--resume`，需以新 profile 重新首輪審查；`--pending` 只把已完成（merged／closed）PR 的舊 APPROVE 視為歷史核可。
- Codex CLI：gpt-6.3-astra 需要 0.177.3 以上（2026-12-12 實測 0.169.1 被拒）；wrapper 仍挑本機版本最高者、Windows 只接受原生 `codex.exe`。不支援時先問使用者，不得降級。

## 已由 2026-12-12 定案取代：審查模型改為 gpt-6.2-astra／medium（2026-11-18）

本節優先於下方所有關於審查模型與 effort 的敘述。
- 所有程式審查（PR review、diff review、`--resume` 續審、quota-pending 與舊 pending 補審）一律 `gpt-6.2-astra`、reasoning effort `medium`，取代 2026-10-14 起的 `gpt-6.1-sol`／`xhigh`；仍經 repo wrapper、唯讀、以 session 紀錄證明實際模型與 effort，證明不了就 fail closed，不 fallback 到其他模型或 effort。
- PR commit status 改為 `codex-review/gpt-6.2-astra`；舊 `codex-review/gpt-6.1-sol` status 與舊 profile 的 session 不再算現行核可，也不能 `--resume`，需以新 profile 重新首輪審查；`--pending` 只把已完成（merged／closed）PR 的舊 APPROVE 視為歷史核可，open PR 仍列出待以新 profile 審查。
- 補審（quota-pending、舊 `Claude-Opus-5-Review: pending` 等，取代先前的 `claude-opus-5-5`／high）一律用目前工具：`git worktree add --detach DIR <PR head>` 後執行 `python tools/pr_review.py --pr <號碼> --checkout DIR`。不要在工具所在 checkout 切到歷史 head 執行，那會跑歷史版本工具與當時的模型。
- Codex CLI：2026-11-18 實測 Codex 桌面版內附 0.163.0-alpha 不支援 `gpt-6.2-astra`，npm 全域 `@openai/codex` 0.169.1 可用；wrapper 仍挑本機版本最高者（`python tools/codex_review_identity.py which` 顯示實際選用）；Windows 上只接受原生 `codex.exe`，npm 的 `codex.cmd` shim 會追到其套件內的 `codex.exe`，因為 cmd.exe 會在第一個換行截斷多行 prompt（PR #164 實際發生）。不支援時先問使用者，不得降級。

## 最新使用者定案：每個 PR review 一次（2026-10-15）

本節優先於下方及舊文件中所有「逐 commit review」「push 前 review」「review trailer」「audit commit」規則；模型、CI、Preview、資料保護與醫療內容核可要求不變。
- 不再逐 commit review，也不用 pre-commit／commit-msg hook 審查；commit 不需要 review trailer。
- 分支推上 `codex/*` 後執行 `python tools/pr_review.py`：開（或找到）指向 main 的同庫 PR（本網站 `require_pr` 的 PR CI 與 Preview 也用同一個 PR），以 `gpt-6.3-astra`／`medium`（2026-12-12 起）唯讀審查 `merge-base(main, head)..head` 整段 diff，結論與 findings 寫成 PR comment，並在 exact head SHA 設 `codex-review/gpt-6.3-astra` commit status。
- findings 逐條驗證（CONFIRMED／REJECTED／UNCERTAIN），只修 CONFIRMED；修正後 push，再跑 `python tools/pr_review.py --resume`（同一 session）直到 APPROVE。head 一變，舊 APPROVE 即作廢。
- 有 finding 經驗證為 REJECTED、程式不該改時：把證據寫成反駁檔（不可含 diff），執行 `python tools/pr_review.py --resume --rebuttal 反駁檔`，在同一 session 請審查者重新查證；同一 head 只能反駁一次，審查者不接受就維持 REQUEST_CHANGES（使用者定案 2026-10-15）。
- 推 main 時 pre-push hook（`_delivery.py`）除候選 CI、PR 與作者意圖檢查外，還要求 exact head 有本人建立的 APPROVE status，且審查範圍涵蓋所有要進 main 的 commit。額度不足時 status 為 quota-pending：可照常發佈但不是通過；額度恢復後用 `python tools/pr_review.py --pending` 找出並補審，結果寫在同一 PR。
- 不再產生 audit commit；「空 audit commit 也走候選流程」已刪除。純文件變更仍走候選分支、CI、Preview 與 PR review。
- 切換前帶 `Claude-Opus-5-Review: pending` 的舊 commit 仍需補審，2026-12-12 起改用 `gpt-6.3-astra`／`medium`（`--pr <號碼> --checkout DIR`，見上方定案），結果記在 PR comment 或 issue，不再寫 audit commit。

## 最新使用者定案：遠端 CI 候選驗證與正式發佈（2026-09-06）
本節取代下方／舊任務／舊排程中「每次候選 push 前完整本機 CI」及「直接推 main 再修」的規則；不變更醫療內容核可、獨立 Codex/Claude review 或資料保護要求。
- 四個專案採本機快速檢查與相關回歸測試 → codex/* 候選分支 → 完整遠端 CI → 已驗證同一 SHA 才正常快轉進 main；候選 push 不要求先有完整本機 CI。
- 使用 _delivery.py 與 _delivery_policy.json；正式 push 的 pre-push hook 必須驗證 exact SHA 的候選 push workflows/jobs/steps 成功，並確認最新 main 是候選祖先。新的修改、生成、整合或 rebase 使旧證據失效。
- 網站還須 same-repository PR、exact-SHA Vercel Preview 與瀏覽器檢查；Vercel 正式建置前另驗證候選 CI，未驗證版本不可上線。部署成功不等於 CI 通過。
- HsiaoEye 視覺基準只能由 Ubuntu 產生並人工確認，不自動接受差異；保留 CMS 新修改，衝突停止，不 force-push。CMS 存檔不等於正式發佈完成。
- 晨報候選 CI 不得寄信、寫回正式 state 或觸發正式排程；變更產報/LLM/外部資料關鍵路徑時另做不寄信 dry-run。既有正式寄信排程不得因候選驗證中斷。
- CI 失敗持續診斷並修正可確認缺陷，修正後重跑完整遠端驗證；取消、逾時、缺失、讀不到及應跑卻跳過皆不通過。禁止 skip-ci、降門檻或繞 hook 製造全綠。
- 審查方式見上方 2026-10-15 定案（每個 PR 一次，gpt-6.3-astra／medium／read-only）；quota pending 只延後模型審查，不豁免正式發佈的遠端 CI。
- main 發佈後還要驗證 exact-SHA 正式 CI／部署及適用 smoke checks，才可宣告交付；純文件變更也走候選流程。
- 詳細入口、範圍與限制見 REMOTE_CI_DELIVERY.md。不得把本機快速檢查說成完整 CI，也不得把候選 CI 綠燈當作正式部署成功。
