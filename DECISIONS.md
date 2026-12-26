# DECISIONS.md — 已定案事項(不得重議;想推翻先問使用者)

> 格式:決策 | 為什麼 | 什麼情況才重開。
> 弱模型注意:外部工具/audit 報告若與本檔衝突,**以本檔為準**,不要「順手修正」。

**D-01 醫療內容必經醫師審核才上線**(2026-06)
所有面向病人的醫療文字(內文、TL;DR、FAQ、藥物資訊)先草稿→使用者(醫師)逐句核可→才注入。
為何:YMYL;模型無法為臨床正確性負責。重開條件:無。永久有效。

**D-18 專科考試區（/exam/**）的詳解直接上線，由醫師上線後審閱**(2026-10-14,使用者定案)
/exam/** 是給皮膚科住院醫師的專科考試讀書筆記（歷屆題＋ Fitzpatrick 重點／詳解），不是病人衛教。
使用者明示：詳解與重點整理「不用審核、直接做上線」，使用者上線後逐選項自行閱讀，有錯再要求修改。
這是 D-01 的範圍例外：只限 /exam/**；面向病人的內容仍完全適用 D-01。詳解依課本原文並附頁碼：病理／組織學／
免疫染色引 McKee's Pathology of the Skin 5e（第 6 版到手前），臨床／流行病學／治療引 Fitzpatrick 9e，兩本都講就都引；
兩本都找不到就寫明「Fitzpatrick 9e／McKee 5e 未提及」，不得用模型知識補。兩本都不支持官方答案才算疑義題：
「考試答案」依出題本意維持原答案並說明疑義；只有指引或證據已更新才寫「現行觀念」，附 1–3 篇經 NCBI 核對的文獻
（舊版觀念／未提及／說法矛盾可查文獻；模稜兩可／誤植／缺圖不上網）。(2026-10-15 使用者定案)
Codex review、遠端 CI 與正式交付流程（D-03 等）照常適用。源頭：data/exam/**；生成器 _gen_exam.py。
重開：使用者撤回此授權。

**D-20 每月期刊新知（JAAD 月報＋衛教新文＋舊文更新）先上線、醫師上線後審閱**(2026-11-17,使用者定案)
使用者明示：每月依期刊（目前只用 JAAD，日後可能加 BJD、JEADV）出一篇給皮膚科醫師的深入月報、3–5 篇「上半衛教、下半給非皮膚科醫療人員」的新文章，並更新相關舊文；「文章可以先上線，我後續再做審核」，臨床解讀由模型直接評估撰寫；標題上方「醫師審閱」照常顯示上線日期（使用者 2026-11-17 指定）。
這是 D-01 的範圍例外，只限這個系列。前提：每個數字回原文核對、每篇引用以 DOI／PubMed 確認存在、台灣核准與健保狀態只寫查得到的，查不到就不寫；草稿經獨立事實查核後才上線。不得翻譯摘要或原文、不轉貼原圖表（著作權）。2026-11 期月報先上線，5 篇新文章隨後一次全部上線（使用者同日改為一次上線）。
2026-11-18 更新：使用者認為月報效果不佳，決定先隱藏 `blog/jaad-monthly-2026-11`（DN.ARTICLES `unpublished:true`＋noindex，網址仍可開但不列出、不進 sitemap）；各文章指向月報的「詳見」連結一併移除。衛教新文與舊文更新照常保留。
Codex review、遠端 CI 與正式交付流程照常適用。重開：使用者撤回此授權。

**D-21「疾病總覽」系列（由淺到深的完整疾病介紹）先上線、醫師上線後審閱**(2026-11-18,使用者定案)
使用者提供每個疾病的資料（指引、UpToDate、近期綜論的 PDF，放在 repo 外的本機資料夾），文章以這些資料為主軸，Fitzpatrick 筆記只作延伸連結；上半給民眾，下半給非皮膚科醫療人員；參考資料列出 UpToDate 篇名；首頁「快速查找」加「疾病總覽」標籤。使用者明示「直接先上線再審」，並確認 UpToDate 授權允許交給 AI 閱讀。
與 D-20 同樣是 D-01 的範圍例外，只限這個系列，前提相同：數字與劑量逐項回原文核對並經獨立查核、外部文獻以 DOI／PubMed 確認、台灣仿單與健保只寫查得到的（健保以 115/9/22 版給付規定為準）；不翻譯 UpToDate 段落或病人衛教、不轉貼原圖表。第一篇：類天疱瘡（bullous-pemphigoid）。
標題上方「醫師審閱」照常顯示上線日期（`_review_dates.json` source "published"），與 D-20 相同；使用者 2026-11-18 針對本系列明示「照 JAAD 系列顯示」，不使用「待審」狀態。
Codex review、遠端 CI 與正式交付流程照常適用。重開：使用者撤回此授權。

**D-40 深色模式一開始就是深色;猴痘頁拿掉帶狀疱疹的皮節圖**(2026-12-26,使用者定案)
- 深色或亮色由 `<head>` 的 `#dn-theme` 小程式在畫面出現前決定(`_normalize_css_links.py` 放進每個會執行 `DN.initBlog` 的讀者頁面),深色的顏色寫在 `assets/tw-mini.css` 結尾,不再由 `blog-shared.js` 等頁面閒下來才加。為何:用深色的讀者每次開頁都先閃一下亮色,慢的手機約 0.1–0.3 秒。`_test_dark_palette_browser.cjs` 會擋。
- 猴痘頁(`mpox-care`)原本放的是帶狀疱疹的皮節圖,已拿掉;改放「病灶 5 階段」自繪圖(2026-12-26 經醫師核可,之後改圖內文字仍需醫師核可,D-01)。
- 猴痘與表皮囊腫頁的「臨床照片 尚未收錄」空白框拿掉。沒有圖就不放,不放未完成的框。

**D-39 開啟速度的把關、內文用裝置內建字型、六張新圖解、停用的 Clarity 不留在瀏覽器安全規則**(2026-12-25,使用者定案)
- 開啟頁面時只排第一個畫面附近的內容,其餘分段處理(`DN.layoutInSteps`;區塊清單在 `blog/blog-shared.js` 的 `LAZY_BLOCKS` 與 `assets/dn-below-fold.css`,兩邊必須相同)。需要所有區塊都排好才能量的程式用 `DN.afterLayout`,跳到頁內位置前先 `DN.layoutNow`。
- 每次上線前由 CI 把關:`_test_opening_work_browser.cjs` 限制開啟時在第一個畫面以下排了多少字(字數在每台電腦都一樣,不受機器快慢影響);`.lighthouserc.json` 另限制模擬手機的卡住時間(total-blocking-time)300 ms。超過時先找多排了什麼,不直接調高上限。
- 內文、按鈕、圖解文字一律用讀者裝置內建的字型(`assets/tw-mini.css` 的 `--sans`),不再下載 Inter;頁面標題仍用 Noto Serif,每頁只下載標題用到的字。為何:第一次來的讀者看不到 Inter 卻要下載約 67 KB,第二頁起字型又會改變。使用者看過對照圖後同意。`_test_heading_font.py` 看到其他網路字型就擋。
- 接觸性皮膚炎(兩張)、香港腳、玫瑰痤瘡、圓禿、白斑的新圖解於 2026-12-25 經醫師核可;之後改圖內文字仍需醫師核可(D-01)。
- Clarity 已停用,`vercel.json` 的安全規則不再允許它;`_check_deployment.py` 看到就擋。重開:使用者決定再用 Clarity。

**D-38 手機圖解、症狀搜尋、兩種版面寬度、主題地圖併入文章頁**(2026-12-25,使用者定案)
- 圖解:原稿 `<svg data-cut="上 下 分割x…;…">` 標出互相獨立的格子,手機上由 `blog-article-reading.js` 拆開直排,跨整張圖的標題與註記改成會換行的文字;字若跨到隔壁格就保持整張。每張圖都可點開放大。表格、座標圖、流程圖不拆。`fitWords` 只縮小超出框或互相重疊的字,不改字。
- 症狀搜尋:口語對照表在 `blog/blog-search.js` 的 `SYMPTOMS`(對到文章)與 `UNCOVERED`(站上還沒有專文,直接告訴讀者並建議看診)。目前版本 2026-12-25 經使用者核可,**之後改動仍需醫師核可**(D-01);症狀結果上方一律註明不能代替看診。發表新文章後要把該主題移出 `UNCOVERED`(`_test_search_results.cjs` 會擋)。
- 版面:目錄頁(首頁、文章、考試首頁、量表、字典、Dashboard、關於)72rem,標題與頁首對齊;閱讀頁(文章、隱私權、筆記、支持、考試章節)45rem 含邊距,文字欄 41rem。寬度只在 `assets/tw-mini.css` 結尾定義(考試章節在 `_gen_exam.py`)。`/cmuh` 有自己的寬度。
- `/blog/topics` 移除,五種語言都 301 到各自的 `/blog`;`topics` 仍是保留 slug,不得拿來當文章網址。
- 使用者同日暫不採用:文章頂部就醫卡片、首頁改版、病人/醫療人員切換、字級調整、編輯政策頁、量表獨立頁、列印版。

**D-37 考試章節頁：內文置中、連結框在重點整理之後**(2026-12-25,使用者定案)
電腦寬度夠時（80em 以上）內文在視窗正中央，本章目錄放在左側空白；較窄時目錄與內文一起置中。「圖片與延伸閱讀」在重點整理之後、本章考點之前，並列入本章目錄。
為何：原本目錄＋內文整組置中，內文偏右約 150px；連結框佔滿第一個畫面，看不到重點。重開：使用者要求。

**D-36 「中國醫便民工具」專區（/cmuh，2026-12-25 前叫「中國醫院區服務」），D-02 的範圍例外**(2026-12-24,使用者定案)
使用者明示同意在頁首「皮膚科專科考試」右邊新增「中國醫院區服務」：總覽、醫師門診、門診動態、接駁車、院內位置、掛號與取消、診斷碼。D-02 的「不掛醫院、不得出現掛號」在 `/cmuh` 與全站選單的這一個連結不適用，其他頁面、schema 與頁尾照舊。
界線：(1) 收錄總院所有科別，不推薦、不排名、不為任何醫師招攬，該頁不放廣告；(2) 掛號與取消只連到院方頁面，不收身分證、生日、病歷號；(3) 使用者加入的醫師、診間、號碼只存在自己的瀏覽器；(4) 門診人數與看診進度由 `api/cmuh.js` 在使用者查詢時才向院方公開頁面查，有快取與排隊上限，不逐一掃描代號，不繞過驗證碼；查不到就說查不到，不放推測或示範資料。
院方主機只回應台灣來的連線（2026-12-25 實測），所以經過使用者自己的 Google Cloud 專案在台灣的轉接站（`_cmuh_relay.yaml`，使用者定案）：只轉三種公開頁面、最多一台、不存不記錄。院方要求停止時，刪除該服務即可；頁面會改為只連到院方網頁。
醫師門診用月曆選日期：格子裡寫掛號人數，點一天列出那天的門診（2026-12-25 使用者選定）。

總覽最下方提供「中國醫常用程式與院內小工具」的安裝檔，並列出功能（不列打卡與會診）（2026-12-25 使用者定案）：`assets/cmuh/setup.zip` 只有一個「第一次執行先點我.bat」，由 `_export_cmuh.py` 從程式的正式版本產生，不手改。
接駁車只看星期幾：國定假日照常開診，也照平常的班次，不加「請先確認」（2026-12-25 使用者定案）。
只有繁體中文，不產生英、韓、日、簡體鏡像（`data-dn-zh-only` 的選單連結在英、韓、日頁移除）。重開：院方要求調整或使用者撤回。

**D-35 英文頁的「醫師審閱」標示比照韓文、日文**(2026-12-17,使用者定案)
使用者說明英文譯文「沒審過」：醫師審閱的是中文原文。英文文章標示改為「Chinese original physician-reviewed 日期」；`/en/**` 的 JSON-LD（含 tools、dashboard）不放 `reviewedBy`、`lastReviewed`（`_gen_en_pages.py` 移除，`_normalize_schema.py`、`_normalize_article_metadata.py` 不再寫入，`_audit_jsonld.py`、`_check_seo_signals.py` 擋下再次出現）。llms.txt 同步說明。簡體頁是已審中文的自動轉換，標示不變。
重開：醫師審過英文譯文。

**D-34 `/dashboard` 五種語言都有獨立頁面**(2026-12-17,使用者定案)
英文稿經醫師核可（D-01），`/en`、`/zh-hans`、`/ko`、`/ja` 各有 `/dashboard`，各自收錄；韓、日版依 D-27 先上線、醫師事後核對。
頁面沒有的兩項內容（健保生物製劑使用趨勢、TDA 共識引用次數）已從五種語言的敘述與資料移除，不要再寫回 meta 或 JSON-LD。
英文長標籤在圖上放不下時用縮寫（HS）或只留數字；中文與英文文字都寫在 `dashboard.html` 的 `data-zh`／`data-en` 與頁內 `dashText()`。

**D-33 韓文、日文頁的「醫師審閱」標示**(2026-12-17,使用者定案)
韓文、日文譯文是先上線、之後審（D-27），醫師審閱的是中文原文。頁面標示改為「중국어 원문 의사 검토 日期」「中国語原文の医師校閲 日期」；韓、日頁的 JSON-LD 不放 `reviewedBy`、`lastReviewed`（`_ko_site.prepare` 移除，`_audit_jsonld.py` 擋下再次出現）。簡體頁的標示不變；英文頁見 D-35。
重開：醫師審過該語言的譯文。

**D-32 翻譯重讀、dashboard 給付表、簡體用詞、FAQ 資料**(2026-12-16,使用者定案)
(1) 日文考試區、韓文文章與網站頁:由非原譯者逐句對照中文重讀並留下紀錄;日文考試區(/ja/exam)全部重讀完才上線。韓文考試區不在這次範圍。
(2) /dashboard 的健保表以站內文章為準更正後直接上線:不再寫成所有疾病都需要「嚴重度 + DLQI + 傳統治療失敗」,未給付的疾病列為未給付。新的英文醫療文字仍依 D-01 先審。
(3) 簡體術語表新增 15 組考試區用詞(`data/zh-hans/terms.json`);**未核可**:追蹤、水泡、透過。「標靶」只在藥/治療/照光等複合詞換成「靶向」,單獨當名詞(作用目標)時不換;「角質細胞（corneocyte）」不換。
(4) psoriasis-biologic-monitoring 的 FAQPage 資料改為與頁面可見答案相同的文字(原本混入頁面標記,且停在舊版答案);稽核會擋下再次混入標記。使用者原先只核可格式修正;得知資料中的舊數字與頁面不同後,同日答覆「改成一致」(bimekizumab 口腔念珠菌:21.8% → 頁面現行的暴露校正發生率約 10.1/100 人年)。

**D-31 五種語言都要有完整網站（含考試區與文章）並各自獨立收錄**(2026-12-16,使用者定案；取代 D-24(1)「考試區不產生鏡像」與(2)「考試區不收錄」)
使用者：「韓文 日文 英文 簡體中文 都需要有全站翻譯包括考試區及衛教文章 也需要獨立收錄（才能被google搜尋到）」。
(1) 簡體考試區：`exam/**` 全部頁面由 `_gen_hans_pages.py` 在建置時轉成 `/zh-hans/exam/**`，與其他簡體頁同一條流程、同一份術語表（沒有新增或更動詞條；D-24(4) 的用語、頁首說明與核可規則照舊）。canonical 指自己、五種語言互標 hreflang、進 sitemap；頁首搜尋讀簡體索引 `zh-hans/exam/nav-search.json`，原本轉回繁中的兩條 vercel.json 轉址移除。
考試頁「參考文獻」清單（`ul.ex-sources`）是文件正式名稱，與 `ol.references` 相同只轉字形；腳本後來產生的清單標 `data-hans-script="late"`，由瀏覽器端同樣只轉字形。表格篩選用、不顯示的 `data-s` 同時放繁、簡兩種寫法。
瀏覽器端整頁轉換（`startHansClient`）保留給沒有簡體鏡像的頁面。
(2) 日文補齊網站頁與全部文章（D-30），`/dashboard` 補英、簡、韓、日版；英文新增的醫療文字仍依 D-01 先經醫師核可。
(3) 完成的定義：五種語言在 sitemap 的頁面集合相同，刻意排除的頁面另外列出。重開：使用者改變範圍。

**D-30 全站日文（/ja/**）翻譯規範與語言自動選擇**(2026-12-15,依 D-26(2)、D-27 與使用者「繼續做翻譯」)
翻譯以繁中原文為準（不從英文、韓文版轉譯），忠於原文、不改正內容、不補模型知識；原文疑似錯誤列清單給醫師事後核對（D-27「先上線、之後審」）。
術語：原文已有的英文術語、縮寫、藥名（英文學名，不改片假名）、拉丁學名、數值（半形數字）與單位一律原樣保留；中文醫學名詞譯為日本標準醫學用語（日本皮膚科学会用語），一律新字體（学、医、薬、痒、疱、湿…，不用學、醫、藥、癢、皰、濕），必要時後附英文，例如 `尋常性天疱瘡（pemphigus vulgaris）`。「白斑」依原意分別：指尋常性白斑（vitiligo）這個病時譯為 `尋常性白斑`（日本皮膚科學會指引用語）；分節型白斑、化學性白斑、職業性白斑、伊藤白斑等複合詞照用；泛指白色斑塊或白斑病變時才用單獨的 `白斑`；口腔白斑症（leukoplakia）譯 `白板症`。
統一用語（2026-12-16，網站頁與文章也適用）：遺傳用 `顕性`／`潜性`（不用 優性／劣性；`優性阻害` 照用）；皮膚鱗狀細胞癌譯 `有棘細胞癌`、黏膜的譯 `扁平上皮癌`；systemic sclerosis `全身性強皮症`；drug-induced pemphigus `薬剤性天疱瘡`；搔癢 `そう痒`（病名 `皮膚瘙痒症` 例外）；acne `痤瘡`；frostbite `凍傷`、perniosis `凍瘡`；`びらん`、`頬`、`嚢`；易錯 `間違えやすい点`。
年份：民國年保留並附西元，例如 `民国115年（2026年）`；萬／億譯為 万／億，數字照原文。台灣寫「台湾」；台灣健保譯為 `台湾の全民健康保険（NHI）`，給付規定照原文翻譯、不改成日本制度。含不含邊界照原文：以下＝以下、未滿＝未満、以上＝以上、超過＝超／を超える。
文體：考試區題目用日本國家考試文體（例如 `正しいのはどれか。`、`誤っているのはどれか。`），詳解、重點整理與考點用常體（である調或體言止め）的簡潔讀書筆記；病人衛教頁用です・ます調。標點用 、。（）「」，不用中文的 ，；。HTML 標記、段落與錨點完全照原文結構。作者名比照韓文（D-29）。
檢查：`python _exam_en.py --lang ja check`：不得有中文專用字（繁體舊字形、簡體字、中文虛詞）與中文標點、中文句子的譯文必須有假名、含不含邊界不得改變、數字與英文術語不得遺失、標記相同。日文本來就有漢字，不能用「有漢字＝未翻譯」判斷；翻譯狀態只看覆蓋檔的中文原文雜湊（`_src`，同 D-28）。
語言選擇：日文比照韓文加入語言選單與瀏覽器語言自動選擇（D-26(2)、D-28）；英文維持只做底部建議、不自動切換（D-24）。網站頁的產生與上線單位比照 D-29。
上線順序（2026-12-16）：先上線網站頁與全部文章；考試區 `/ja/exam/**` 譯文已完成但暫不公開（`_gen_exam.py` 的 `TRANSLATIONS` 不含 `"ja"`），由使用者決定是否先重讀一遍。公開前，日文頁的考試區連結指向繁中頁，日文搜尋不列考試重點。使用者同日決定先全部重讀(D-32);170 批已於 2026-12-17 由非原譯者逐句重讀完成並修正,`TRANSLATIONS` 加入 `"ja"`,`/ja/exam/**` 公開並獨立收錄。
重開：使用者改規範。

**D-29 韓文網站頁（/ko、/ko/about、/ko/blog/<slug> …）的產生方式與上線單位**(2026-12-15,依 D-26(2)、D-27、D-28 與使用者「繼續做3階」)
(1) 範圍：首頁、關於、工具、詞彙表、隱私、贊助、文章總覽與全部已發布文章，與 /en、/zh-hans 同一批（`_hans_routes.source_files`）；考試區另依 D-28。
(2) 產生：`_gen_ko_pages.py` 以繁中頁為源頭（生成物不手改），去掉英文段落（`#proseEn`）與 zh/en 屬性對，將每個翻譯單位換成韓文；翻譯單位是區塊內的一段文字連同行內標記（HTML 片段）、人看得到的屬性值、JSON-LD 字串與 CSS 標籤。
翻譯存在 `data/ko/site/<頁>.json` 與兩頁以上共用的 `common.json`，以繁中原文為鍵；網站外框沿用 `_ko_ui.UI`，作者名一律 `Dr. Yi-Jia Chen`。
繁中改字後該單位的鍵對不上，頁面在重譯前顯示新的中文（`python _ko_site.py report` 列出），不會顯示舊譯文；這不擋建置，以免後台存檔讓 CI 失敗。
(3) 上線單位：頁面全部單位都翻完才能登記到 `data/ko/site/pages.json`（`python _ko_site.py publish`），登記後才產生 /ko 頁、列入 hreflang、sitemap 與 Pagefind；沒有韓文版的文章，連結仍指向繁中頁。韓文考試區的首頁、關於與文章連結在對應韓文頁上線後改指韓文頁。
(4) 瀏覽器端文字（文章卡片、閱讀工具、圖表文字、量表計算器）：韓文頁先載入 `assets/ko/ko-runtime.js`（由 `_ko_runtime.js` 與 `data/ko/site/runtime.json` 產生），只把整段文字或屬性正好對得上表的內容換成韓文，並把站內連結指向已上線的韓文頁；語言名稱與標成其他語言的區塊（語言選單、瀏覽器語言建議列）保持原文。
(5) 檢查：`_ko_site.py merge` 收譯文前逐條檢查（不得殘留漢字、要有韓文字、數字與英文術語不得遺失、標記完全相同、屬性與 HTML 安全字元）；`_test_ko_site.py`；`_gen_ko_pages.py --check`。翻譯規範同 D-28，病人頁用 합니다체。
重開：使用者改規範。

**D-28 全站韓文（/ko/**）翻譯規範與語言自動選擇**(2026-12-14,依 D-26(2)、D-27 與使用者「可以開始做翻譯」)
翻譯以繁中原文為準（不從英文版轉譯），忠於原文、不改正內容、不補模型知識；原文疑似錯誤列清單給醫師事後核對（D-27「先上線、之後審」）。
術語：原文已有的英文術語、縮寫、藥名（學名）、拉丁學名、數值與單位一律原樣保留；中文醫學名詞譯為韓國標準醫學用語，必要時後附原文英文，例如 `심상성 천포창(pemphigus vulgaris)`。不使用漢字（Hanja）。
年份：民國年保留並附西元，例如 `민국 115년(2026년)`；萬／億譯為 만／억，數字照原文。台灣健保譯為 `대만 건강보험(NHI)`，給付規定照原文翻譯、不改成韓國制度。
文體：考試區題目用韓國考題文體（例如 `다음 중 옳은 것은?`），詳解、重點整理與考點用韓文讀書筆記的簡潔體（名詞或 -함／-임 結尾）；病人衛教頁用 합니다체。HTML 標記、段落與錨點完全照原文結構。
檢查：`python _exam_en.py --lang ko check`（無殘留漢字、要有韓文字、數字與英文術語不得遺失、標記相同）；翻譯狀態只看覆蓋檔的中文原文雜湊（`_src`），不看文字是哪種字（日文含漢字，不能沿用「有漢字＝未翻譯」）。
語言選擇：韓文、日文比照簡體加入語言選單與瀏覽器語言自動選擇（D-26(2)）；英文維持只做底部建議、不自動切換（D-24）。
重開：使用者改規範。

**D-27 全站英文的病人頁字串照草稿上線；韓文／日文翻譯版先上線、醫師上線後審閱**(2026-12-13,使用者定案)
(1) 全站英文（D-26 第二階段）盤點後剩下約 25 段病人頁英文草稿（12 個圖表 aria-label、玫瑰痤瘡「點火」誘因圖卡 8 格、詞彙字典說明與搜尋框、贊助頁介面字），使用者選「照草稿上線」。已寫入繁中源頭的 `data-en` 與 `_gen_en_pages.ARIA_LABEL_TRANSLATIONS`（生成物不手改）。
(2) 第三、四階段的韓文（/ko/**）與日文（/ja/**）衛教文章，使用者選「先上線、之後審」：比照考試區（D-18／D-25），翻完照正常流程上線；翻譯時發現的疑似原文或翻譯問題列清單給醫師事後核對。
這是 D-01 的範圍例外，只限韓文／日文翻譯版；繁中原文（以及英文以外新寫的醫療文字）仍照 D-01 先經醫師核可才上線。翻譯忠於繁中原文、不改正內容、不補模型知識；藥名用學名，台灣健保內容照原文忠實翻譯；不加「翻譯僅供參考」聲明橫幅（使用者 2026-12-09 定案）。
Codex review、遠端 CI 與正式交付流程照常適用。重開：使用者撤回此授權。

**D-26 英文（/en）與簡體（/zh-hans）改為獨立收錄；多語言路線：全站英文 → 全站韓文 → 全站日文**(2026-12-13,使用者定案；取代 D-17)
使用者原話：「下一步做支援日文及韓文」；範圍「先做完全站英文 做完之後 改作全韓文 之後做全站日文」；日韓「獨立收錄」；並且「英文/簡體中文也要改獨立收錄 (先做獨立收錄)」。
(1) 先做獨立收錄：每個有英文或簡體版本的頁面（首頁、關於、工具、詞彙表等根目錄頁、全部文章、考試區 /exam/** 的英文頁），各語言版本 canonical／og:url／JSON-LD 頁面網址都指向自己；
所有版本帶同一組互指的 hreflang（zh-Hant、zh-Hant-TW、x-default 指繁中頁；en；有簡體鏡像的再加 zh-Hans），noindex 的版本不列入；可索引的 /en 頁進 sitemap（與 /zh-hans 相同：lastmod 跟繁中頁、priority 低一級、同一組 alternate）。
只有真的還沒翻譯完的頁面（例如考試區某章重點仍待譯）維持 noindex。實作在產生器：`_gen_en_pages.hreflang_cluster`（共用）、`_gen_en_pages.transform`、`_gen_exam.add_hreflang`、`_gen_feeds.en_route_for`；
檢查：`_check_seo_signals.check_hreflang_clusters`（自指 canonical、互指且完全相同的 cluster、x-default=繁中）、`_check_sitemap`（可索引的 en／zh-hans 頁都要在 sitemap）、`_check_metadata_uniqueness`（不再放行共用 canonical）。
全站／跨站的實體 @id（/about#physician、/#website、/glossary#term-…、/tools#tool-…）仍各語言共用，只有頁面本身的網址改為各自語言。英文只做底部提示、不自動切換（D-24 不變）。
(2) 之後依序：全站英文（文章、疾病總覽、期刊月報、about／glossary／tools 等全部翻成英文）→ 全站韓文 /ko/**（含考試區）→ 全站日文 /ja/**（含考試區），每一階段上線後才做下一階段，都獨立收錄、加入語言選單與瀏覽器語言自動選擇。
翻譯頁不加「翻譯僅供參考／以中文版為準」之類的聲明橫幅（使用者 2026-12-09 定案）。Codex review、遠端 CI 與正式交付流程照常適用。重開：使用者撤回此授權。

**D-24 簡體中文版（/zh-hans/）與語言自動選擇**(2026-12-07,使用者定案)
使用者要求全站支援簡體中文，並依使用者語言自動選取。四項選擇皆採建議案：
(1) 範圍：首頁、關於、工具、詞彙表、隱私、贊助與全部已發布文章（與 /en 同一批）在建置時產生 `/zh-hans/` 鏡像（`_gen_hans_pages.py`，生成物不手改）；
（當時考試區 /exam/** 不產生鏡像、只在瀏覽器端即時轉換；2026-12-16 起也產生鏡像並獨立收錄，見 D-31。）
(2) 搜尋收錄：簡體頁**獨立收錄**——canonical 指自己、hreflang 標 zh-Hant／zh-Hant-TW／zh-Hans／x-default（x-default 仍指繁中）、進 sitemap。
當時英文仍依 D-17 不獨立收錄；2026-12-13 起英文也改為獨立收錄（D-26）。
(3) 自動選語言：第一次來依瀏覽器語言（navigator.languages）在底部顯示不擋內容的提示，且要使用者互動後才出現；
按「切換」或「維持」、或用語言選單，才記成明確選擇（localStorage `dn_lang_choice`）；之後從站外進入時，`<head>` 內聯腳本才在繁↔簡之間自動切換，站內連結一律照網址。
英文只提示、不自動轉。不依 UA／Accept-Language 轉址，爬蟲沒有選擇記錄，所以永遠不會被轉址（Google 多語網站指南不建議依推測語言自動轉址）。
(4) 用語：底層只做 OpenCC 字形轉換（不用其台灣→大陸詞彙字典，那份字典會把停用→禁用、程序→进程、核心→内核等改錯）；
用詞替換**只**依 `data/zh-hans/terms.json`，這份表屬於醫療文字，須醫師核可才可上線，之後每次修改也一樣。健保、台灣核准與給付敘述的內容不改寫成大陸規定，但用詞與全頁一致、同樣照術語表替換（醫師 2026-12-07 定案：「照表換，全頁用語一致」；例：類固醇→糖皮质激素也套用在給付段落與其 FAQ 結構化資料）；
藥品商品名不換成大陸商品名；每個簡體頁頂端註明「本页由繁体中文版自动转换，内容依台湾医疗环境与健保规定撰写；药品核准、给付与商品名以当地规定为准」。
核可後繁中改了就自動重轉，不逐頁再審（D-01 的範圍規則：術語表本身逐條審）。醫師 2026-12-07 核可術語表 148 條（`terms.json` 的 `approved` 欄記日期），同時決定：「A 酸」（有空格的寫法）保留不換；參考文獻區（`<ol class="references">` 與 JSON-LD 的 ScholarlyArticle）是文件正式名稱，只轉字形、不套用術語表。瀏覽器端只轉換「頁面腳本後來產生的文字」：簡體頁的靜態 HTML 已在建置時轉好，`assets/hans/hans-watch.js` 在任何頁面腳本執行前記下整頁，之後 `hans.bundle.js` 只轉換記錄後新增或改動的節點，不重轉靜態文字（OpenCC 對已簡化文字不是完全冪等，例：一坏）。重開：使用者撤回或改變任一項。

**D-23 文章上方只留封面；封面文字依文章類型**(2026-11-20,使用者定案)
文章標題下方不再顯示「封面與閱讀資訊」那一排（文章編號 №、閱讀時間、作者連結、字數），只保留封面圖；已讀記錄（捲動 70%＋停留 30 秒）照舊在背景運作。封面上的「皮膚科衛教」依文章類型改寫：疾病總覽「皮膚科疾病完整介紹」、研究「皮膚科最新研究」、迷思「皮膚科迷思破解」、治療「皮膚科治療解析」，其他維持「皮膚科衛教筆記」；痘痘封面的大標題非總覽時寫「痘痘 / 痤瘡」。頁首與頁尾的網站名稱「皮膚科衛教筆記」不變。重開：使用者要求恢復閱讀資訊。

**D-25 專科考試區英文版（/en/exam/**）先上線、醫師上線後審閱**(2026-12-07,使用者定案)
考試區英文版由同一支 `_gen_exam.py` 產生到 `en/exam/`，翻譯以覆蓋檔 `data/exam/en/*.json` 保存（只存英文字串與中文原文雜湊 `_src`；答案、頁碼、結構仍以中文資料為準）。與 D-18 相同：讀者是住院醫師，譯文直接上線、醫師上線後審閱；翻譯忠於中文原文，不得改正內容、不補模型知識，原文疑似錯誤只列報告給醫師。術語用英文標準名詞、藥名用學名；民國年保留並附西元。中文改了而譯文未更新（雜湊不符）或尚未翻譯的題目，英文頁暫顯示中文並標「English translation pending」，不擋 CI；`python _exam_en.py report --list` 列出待譯。原依 D-17：英文頁 canonical／og:url 指中文頁、不發 hreflang="en"、不進 sitemap（2026-12-13 起改依 D-26 獨立收錄：canonical 自指、與中文頁互指 hreflang、進 sitemap）；章節重點已全部譯完（217 章）；某章重點或其考點仍有待譯時，該英文章節頁 noindex。考點總覽（/exam/concepts*，2,167 個考點與統計方式說明）2026-12-13 起也有英文頁（覆蓋檔 `data/exam/en/concepts.json`），原本把英文網址轉到中文頁的 vercel.json 302 已移除；顯示待譯考點的英文頁 noindex。其他英文頁連到考試區時一律連英文頁。英文考試區的搜尋（2026-12-14 起，使用者「先補搜尋 並繼續做3階」）：考試首頁的重點搜尋與頁首站內搜尋讀英文索引 `en/exam/search-index.json`、`en/exam/nav-search.json`（由英文章節頁實際顯示的譯文產生，不含中文章名；待譯段落不列入），Pagefind 全文搜尋也收錄可索引的英文考試頁（與中文相同：章節、考點、McKee、Kantor、首頁；年份卷、練習、錯題本不收）。之後韓文／日文考試區沿用同一套：各語言一份索引、`blog-search.js` 的 EXAM_LANG 各加一列。第一批：介面、考古題 750 題與詳解、模擬題 500 題、實物測驗重點卡／型態索引／比較表、時光機；Fitzpatrick 各章重點依考古題出題數由多到少、每批約 30 章（使用者 2026-12-07 定案）。英文考試頁不放「English translation of the Chinese study notes…」翻譯說明橫幅（使用者 2026-12-09 定案；回中文頁用頁首語言選單）。Codex review、遠端 CI 與正式交付流程照常適用。重開：使用者撤回此授權。

**D-22 一個疾病一篇總覽：同疾病的舊衛教文章併入總覽、舊網址 301 到段落**(2026-11-18,使用者定案)
使用者希望每個疾病只有一篇完整的長文總覽（大綱導覽、圖文並茂、只用自繪圖解不放照片），讓讀者不必開多個網頁；研究類文章（最新研究）保持獨立並從總覽連過去。舊文章從 DN.ARTICLES 與首頁標籤移除、刪除頁面，zh／en 舊網址（含 .html）在 vercel.json 永久轉址到總覽對應段落，站內連結改指新段落。第一批：異位性皮膚炎（atopic-dermatitis-overview 沿用網址；併入 atopic-dermatitis-topical→#topical、atopic-dermatitis-systemic→#systemic、atopic-dermatitis-special-populations→#comorbidities、pediatric-eczema→#children）。第二批：乾癬（psoriasis-overview 沿用網址；併入 psoriasis-topical→#topical、psoriasis-systemic→#treatment（原文涵蓋照光、口服、生物製劑，故轉到治療階梯）、psoriasis-special-populations→#comorbidities、psoriasis-myths→#myths；PASI／NAPSI 計算器移到總覽，站內連結依原段落對到 #biologics、#dn-pasi 等）。第三批：痤瘡（新網址 acne-overview；只併入 acne-myths→#myths、isotretinoin-patient→#isotretinoin；acne-scar-treatment、isotretinoin-clinical、topical-acids 兩篇、spironolactone 研究保留獨立；GAGS／ASIS 計算器移到總覽；原本以 acne-myths 為範例頁的檢查與測試改用 acne-overview）。改寫的既有總覽保留首次發布日，另以 revised 欄位排序。第四批：口周皮膚炎（沿用 perioral-dermatitis-guide 網址改寫為總覽，無退役頁；首次發布日 2026-05-13 不變，revised 2026-11-20；中英頁改用相同段落錨點，原 en-* 錨點不再存在）。第五批：蕁麻疹（新網址 urticaria-overview；只併入 urticaria-myths→#myths；UAS7 計算器移到總覽，站內連結 #dn-uas7 保留、#uct 對到 #activity；舊頁的肥大細胞示意圖不搬，總覽用自繪圖；原本以 urticaria-myths 為範例頁的計算器測試改用 urticaria-overview）。第六批：手部濕疹（新網址 hand-eczema-overview；純新增、無退役頁，contact-dermatitis 保留獨立並連到總覽）。第七批：帶狀疱疹（新網址 herpes-zoster-overview；只併入 shingles-myths→#myths；DLQI 計算器移到總覽；舊頁的 dermatome-map 示意圖不搬，總覽用自繪圖，dermatome-map 仍供 mpox-care 使用，原本以 shingles-myths 為範例頁的圖解檢視測試改用 mpox-care）。第八批：病毒疣（新網址 warts-overview；只併入 warts-myths→#myths，舊錨點 m1–m6、m1-en–m6-en、tx、tx-en、longtail、end、end-en、refs 在新頁保留；DLQI 計算器移到總覽；舊頁的錯誤敘述〔Bleomycin 健保給付、清除率 50–70%、廠牌名稱等〕隨舊頁退役，不再出現在 ai/faq.json、llms-full.txt、搜尋索引與翻譯檔；舊頁在 blog-diagrams 的空對應移除）。轉址一律 statusCode 301。內容規則同 D-21。重開：使用者改回多篇架構。

**D-19 Codex 續審只審上一輪之後的差異**(2026-10-15,使用者定案)
`tools/codex_review.sh resume`:同一 session 上一輪可信審查的 HEAD(`.codex-review/last_reviewed_head`)
若仍是目前 HEAD 的祖先，只審「該 HEAD..HEAD + 未提交變更」並複核先前 finding；否則照舊完整重審。
可由追蹤中的源頭重新生成、且有 `--check` 步驟驗證的生成物（如 exam/** ← _gen_exam.py），
首輪與續審都改審生成器與源頭資料，生成頁只抽查。模型／effort（當時 gpt-6.1-sol / xhigh；2026-11-18 起改為 gpt-6.2-astra / medium；2026-12-12 起改為 gpt-6.3-astra / medium）與「APPROVE 才能 push」不變。
為何：完整重讀 386 檔（含 228 個生成頁）讓每次續審要 4–5 小時，即使只修幾行。
`tools/codex_review.ps1` 仍是完整重審（較嚴格），本 repo 一律用 .sh。重開：使用者要求恢復完整重審。
PR 流程（2026-10-21 實作）：`tools/pr_review.py --resume` 只審上次裁決 head..目前 head；舊 head 因 rebase
不在歷史中、或該 session 由舊版工具開始（binding 無 base），同一 session 整段重審。status 記 `base=`、`prev=`、`s=`，`_delivery.py` 的 pre-push gate 沿 `prev=`
回溯（每一環須為同 session、同 base、祖先 commit 的完成裁決），直到一個沒有 `prev=` 的整段審查，base 仍須是 main 的祖先。
生成物清單與抽樣在 `tools/review_scope.py`（不在清單上的檔案一律全讀；分類失敗也全讀）。

**D-02 合規紅線:不掛醫院、不招攬**(2026-06)
作者為住院醫師:schema 與內文不得有 worksFor/affiliation(曾誤掛中國醫藥大學,已全面移除,
生成器已加防護 `obj.pop("affiliation")`)。全站不得出現掛號/預約/價格/診所名(醫療法 §9)。
hasCredential 僅「醫師」執照、不放號碼。重開:使用者升主治/受聘且明確指示。
例外(使用者 2026-12-24 明確指示):關於我頁「經歷」的現職一列寫「中國醫藥大學附設醫院皮膚科住院醫師(R3)」
(各語言同)。只限這一列可見文字;schema 仍不放 worksFor/affiliation,文章、頁尾、其他頁面仍不提現職醫院。

**D-03 push 前必過 Codex GPT-5.5 review**(2026-06)
實績:已攔 robots 三檔不一致 ×2、TL;DR 跳脫缺失、isotretinoin「根治」措辭、redirect 檢查等。
重開:使用者明示。codex 掛掉時:CLI fallback;再不行就不 push。

**D-04 `MedicalWebPage.mainEntity → {@id: …#article}` 是刻意契約**(2026-05)
`_audit_jsonld.py` 強制要求;外部工具會報 dangling reference — **不是 bug**。
曾試「修正」→ 自家 auditor 立刻紅燈,已回退。重開:使用者要改 auditor 契約時一起改。

**D-05 severe-scabies-treatment 雙語 noindex = 刻意未發布草稿**(2026-05)
`_check_meta.py:542` 白名單背書。不是錯誤,不要「順手 index」。發布時走正常發佈流程。

**D-06 AI 爬蟲政策:引用型允許、訓練型封鎖**(2026-06-23 現行版)
允許(可爬全站):ChatGPT-User, OAI-SearchBot, PerplexityBot, Claude-User, Claude-SearchBot,
ClaudeBot, Claude-Web, Google-Extended, Perplexity-User, DuckAssistBot, AI2Bot, Applebot。
封鎖(僅可抓 llms*.txt+sitemap):GPTBot, anthropic-ai, CCBot, Applebot-Extended, cohere-*,
Diffbot, FacebookBot, Amazonbot, Bytespider, omgili*, AhrefsBot, SemrushBot, MJ12bot, DotBot,
BLEXBot, PetalBot。歷史:曾短暫全放(2026-06-15),隨後收斂為此分流並加 REQUIRED_BLOCKED 測試防回歸。
改動必同步三檔(robots.txt / .well-known/ai.txt / llms.txt,見 PIPELINE.md)。重開:使用者指示。

**D-07 URL 形式:trailingSlash:false,一律無尾斜線**(2026-06;EN canonical 部分見 D-26)
所有內部 URL(sitemap/canonical/og/hreflang/內部連結)一律用無尾斜線形式(`/blog` 非 `/blog/`、`/en` 非 `/en/`)。曾因 `/en/`、`/blog/` 造成 GSC「頁面會重新導向」,已修。
**註**:本則原說「EN 首頁 canonical=/en」——D-17 期間 EN 全站 canonical 曾改指向 zh;**2026-12-13 起依 D-26 恢復各語言自指 canonical**(EN 首頁 canonical=/en)。無尾斜線原則本身仍有效(適用於所有語言)。

**D-08 導覽列 URL 一律無尾斜線(`/blog`、`/en`);~~刻意不修~~ → 已於 2026-07-01 修正**
原判斷「純美觀、風險>收益」。**推翻理由**:使用者連續多次在 GSC 見「頁面會重新導向」含 `/en/`、
`/blog/`,且 Google 持續沿內部連結重爬會 308 的網址。實作:改 `_gen_en_pages` 的 `en_mirror_exists`
+ `to_en_path` 支援無斜線目錄形式 → zh 導覽 `/blog/`→`/blog`、`/en/`→`/en` → `build` 重生 EN 鏡像。
低風險已驗證(`_check_internal_links`/`_check_en_internal_links`/`_check_links` 全綠、live 皆 200)。
**新規則**:內部連結一律用無尾斜線的 canonical 形式(與 D-07 一致)。舊 slug 301(D-09)仍會在
GSC redirect 報告中、仍不要按驗證。

**D-09 舊 slug 301(demodex-rosacea / eczema-myths / atopic-dermatitis-comorbidity)永久保留**(2026-05)
改名遺留,vercel.json 刻意設 permanent。GSC 顯示「頁面會重新導向」是預期行為,驗證永遠會失敗,別再送。

**D-10 zh 文章 title 品牌後綴統一 `| 陳翊嘉醫師`**(2026-06)
取代四種混用(含 37 寬度的英文長品牌)。新文章沿用;副標題型 `｜`(全形)不是品牌後綴、勿動。

**D-11 數據量測單一入口:`/assets/inline/analytics-loader.js`**(2026-06)
GA4(G-XFF3L5QD10)+Clarity 只經這支載入(bot 過濾+idle);全站 129 內容頁一致;
admin/reset-sw/offline 不裝。**絕不**另加 gtag-bootstrap / 直掛 gtag.js / inline config(曾造成 34 頁重複計數)。

**D-12 衛教文用 MedicalWebPage、研究文才用 MedicalScholarlyArticle**(2026-05)
刻意降級,防 Google 把衛教文誤判為 peer-reviewed 出版品而降權。

**D-13 zh 為權威源;EN 鏡像=courtesy translation**(2026-05)
EN 不進 llms-full 語料;llms.txt 明示 EN 非醫療決策依據。內容一律先改 zh、由管線鏡像。

**D-14 FTU 用量表唯一正規位置 = topical-steroids-guide**(2026-06 路線圖定案)
異膚等其他文章只放連結指過來,不重複表格(防 duplicate content 與版本漂移)。

**D-17 /en 鏡像收斂指向 zh(不獨立索引)**(2026-07-04,使用者定案)——**已由 D-26(2026-12-13)取代,以下僅留作歷史紀錄**
GSC 證據:Google 一直爬 /en 但**不收錄**(thin machine-translation);且 en 頁 JSON-LD 早就指
zh /blog、與其 canonical=/en 不一致(Codex 抓到)。決策:把 /en 當純翻譯,權重全部收斂到 zh。
實作(改源頭):`_gen_en_pages` en 頁 canonical+og:url→zh、hreflang_cluster **不再發 hreflang="en"**(2026-07-07 併移除 scaffold `new-article.ps1`/`admin.html` 的 hreflang="en",杜絕新文章重新引入);
`_gen_feeds` `en_route_for` 一律回 None → **sitemap 變 zh-only**(無 /en URL、無 en 替代);
`_check_metadata_uniqueness` 放行 en 與 zh 共用 canonical(刻意,非重複錯誤);dashboard.html 移除殘留 hreflang=en。
**誠實註記**:跨語言 canonical 是 Google 可能忽略的**軟訊號**;真正硬去索引可再對 en 加 noindex。
**⚠ 更正(2026-07-26 code review 實測)**:本則原寫「目前 en 內容頁**多數本就靠 CJK>500 規則
noindex**」——**這句話在寫下當時就不成立**。實測 `en/**/*.html` 共 64 頁,`noindex` 只有 **2 頁**
(2026-07-04 定案當天的 commit 量測結果同為 2/64,不是後來漂移的);其餘 **62 頁都是
`index,follow`**。原因是 `_gen_en_pages` 的 CJK>500 門檻在翻譯品質提升後幾乎不再觸發。
也就是說目前收斂**只靠** canonical→zh(軟訊號)+ 退出 sitemap + 不發 hreflang="en",
**沒有任何硬去索引**。這是事實更正,不是政策變更;要不要對 en 全面加 noindex 仍是使用者決定
(代價:GSC 會把 62 頁列為「已被 noindex 排除」,且日後想開 en 獨立索引要整批回退)。
**要重開 en 獨立索引**:改回 `en_route_for` 與 canonical、恢復 hreflang="en" — 一併回退本則。
內部連結仍指 `/en/...`(D-08,使用者仍可瀏覽英文;只是不餵 Google 獨立索引)。

**D-15 GSC 判讀準則**(2026-06)
「已找到/已檢索-尚未索引」= 新站常態,等權重;feed.xml/atom.xml 未索引=正常;robots 擋 /admin=正確。
真正要動手的訊號:sitemap 內頁面 404、canonical 指向轉址、或收錄數長期下降。
