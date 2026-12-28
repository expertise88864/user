/* ChenDermatologist calculator bundle. Loaded on demand by blog-shared.js. */
(function () {
  var DN = (window.DN = window.DN || {});

  // Area estimates (SCORAD A, SALT regions) use step="any": validity.valid
  // includes stepMismatch, so step="1"/"5" rejected the rule-of-nines values
  // the tools guide itself teaches (13.5% infant lower limb) and SALT regions
  // the guide only *recommends* rounding to 5%. Ordinal 0-6 area grades stay integer.
  // Input validity belongs to the shared UI, before any clinical calculation.
  // Preserve entered values so a reader can correct them rather than silently
  // substituting zero or a boundary value for an incomplete assessment.
  // Nothing is filled in for the reader: a sample value would show a severity and a treatment
  // that are not theirs. Until every field is answered the result says so, without an error;
  // a field counts as wrong only after the reader has changed it.
  DN.calcBlank = function (box) {
    box.querySelectorAll('select').forEach(function (select) { DN.calcChoose(select); });
    function changed(event) { event.target.setAttribute('data-touched', ''); }
    box.addEventListener('input', changed, true);
    box.addEventListener('change', changed, true);
  };
  DN.calcChoose = function (select) {
    var english = document.documentElement.lang === 'en';
    if (!select.options.length || select.options[0].value) select.insertAdjacentHTML('afterbegin', '<option value="" data-zh="請選擇" data-en="Choose">' + (english ? 'Choose' : '請選擇') + '</option>');
    select.selectedIndex = 0;
    select.removeAttribute('data-touched');
  };

  DN.calcInputsReady = function (box) {
    var calculator = box.querySelector('.dn-calc');
    var noticeId = calculator.id + '-input-notice';
    var result = box.querySelector('.dn-calc-result');
    var summary = result.firstElementChild;
    summary.setAttribute('role', 'status');
    summary.setAttribute('aria-live', 'polite');
    summary.setAttribute('aria-atomic', 'true');
    var valid = true, wrong = false, filled = 0;
    var fields = box.querySelectorAll('input[type="number"], select');
    fields.forEach(function (input) {
      var ready = input.value !== '' && (input.tagName === 'SELECT'
        ? Array.from(input.options).some(function (option) { return option.value === input.value; })
        : Number.isFinite(input.valueAsNumber) && input.validity.valid);
      var error = !ready && input.hasAttribute('data-touched');
      input.setAttribute('aria-invalid', error ? 'true' : 'false');
      var described = (input.getAttribute('aria-describedby') || '').split(/\s+/).filter(function (id) { return id && id !== noticeId; });
      if (ready) filled++; else valid = false;
      if (error) { wrong = true; described.push(noticeId); }
      if (described.length) input.setAttribute('aria-describedby', described.join(' '));
      else input.removeAttribute('aria-describedby');
    });
    var notice = box.querySelector('.dn-calc-input-notice');
    if (valid) {
      if (notice) { notice.hidden = true; notice.textContent = ''; notice.removeAttribute('data-zh'); notice.removeAttribute('data-en'); }
      return true;
    }
    box.querySelector('.dn-calc-score').textContent = '—';
    var band = box.querySelector('.dn-calc-band');
    band.textContent = ''; band.style.background = ''; band.style.color = '';
    box.querySelector('.dn-calc-interp').textContent = '';
    if (!notice) {
      notice = document.createElement('p'); notice.className = 'dn-calc-input-notice'; notice.id = noticeId;
      notice.setAttribute('role', 'status'); notice.setAttribute('aria-live', 'polite');
      result.appendChild(notice);
    }
    var zh = wrong ? '請檢查標示的欄位與可輸入範圍；有效資料填齊後才會顯示結果。' : '填完所有欄位後，這裡會顯示結果。';
    var en = wrong ? 'Check the highlighted fields and allowed values. Complete all fields before viewing the result.' : 'Fill in every field to see the result here.';
    notice.classList.toggle('dn-calc-waiting', !wrong);
    notice.hidden = false; notice.setAttribute('data-zh', zh); notice.setAttribute('data-en', en);
    var message = document.documentElement.lang === 'en' ? en : zh;
    if (notice.textContent !== message) notice.textContent = message;
    band.textContent = !wrong && filled && fields.length > 3 ? filled + ' / ' + fields.length : '';
    return false;
  };

  // Interactive clinical calculators — SCORAD / SALT / UAS7
  // Auto-injected into specific articles by slug match.
  // Pure-JS, no backend, results live-update.
  // -----------------------------------------------------------------------
  DN.calcStyles = function () {
    if (document.getElementById('dn-calc-css')) return;
    var st = document.createElement('style');
    st.id = 'dn-calc-css';
    st.textContent =
      '.dn-calc{ background:#fff;border:1px solid var(--border, #e0dbd1);border-radius:4px;padding:0;margin:32px 0;overflow:hidden }' +
      '.dn-calc h3.dn-calc-title{ font-family:inherit;font-size:18px;font-weight:700;color:#0f172a;margin:0;padding:22px 28px 8px;background:#fff;line-height:1.4 }' +
      '.dn-calc .dn-calc-sub{ font-size:14px;color:#4d4a45;margin:0;padding:0 28px 18px;line-height:1.75;background:#fff;border-bottom:1px solid #e8e4dc }' +
      '.dn-calc-row{ background:#fff;color:#0f172a;display:grid;grid-template-columns:1fr auto;align-items:center;gap:14px;padding:14px 28px;border-top:1px solid #f5f2ec }' +
      '.dn-calc-row:first-of-type{ padding-top:20px;border-top:0 }' +
      '.dn-calc-row:last-of-type{ padding-bottom:20px }' +
      '.dn-calc .dn-calc-result{ margin:0;padding:20px 28px 22px;background:#eef1f4;border-top:1px solid #b9cbdb;border-radius:0 }' +
      '.dn-calc .dn-calc-tools-link{ margin:14px 28px 4px;display:inline-flex }' +
      '.dn-calc .dn-calc-disclaimer{ margin:0;padding:14px 28px 22px;background:#fafaf6;color:#6b675f;border-top:1px solid #e8e4dc }' +
      '.dn-calc-row label{ font-size:14px;color:#262523;font-weight:600 }' +
      '.dn-calc-row .dn-calc-hint{ display:block;font-size:12px;color:#6b675f;font-weight:400;margin-top:2px;line-height:1.4 }' +
      '.dn-calc-input{ width:90px;padding:6px 10px;border:1px solid var(--border, #e0dbd1);border-radius:8px;font-size:14px;text-align:center;color:#0f172a;font-weight:700 }' +
      '.dn-calc-input:focus{ outline:none;border-color:rgba(124,147,168,.6);box-shadow:0 0 0 3px rgba(169,188,205,.20) }' +
      '.dn-calc-input[aria-invalid="true"]{border-color:#b91c1c;outline:2px solid #b91c1c;outline-offset:2px}' +
      '.dn-calc-input-notice{margin:10px 0 0;font-size:14px;line-height:1.7;color:#991b1b}' +
      '.dn-calc-input-notice.dn-calc-waiting{color:#4d4a45}' +
      '.dn-calc-result{ margin-top:14px;padding:14px 16px;background:#eef1f4;border:1px solid #b9cbdb;border-radius:4px }' +
      '.dn-calc-score{ font-family:inherit;font-size:34px;font-weight:800;color:#46607a;line-height:1;margin:0 }' +
      '.dn-calc-band{ display:inline-block;margin-left:10px;padding:4px 12px;border-radius:9999px;font-size:12px;font-weight:700;letter-spacing:.04em;vertical-align:middle }' +
      '.dn-calc-interp{ font-size:14px;color:#0f172a;line-height:1.7;margin-top:6px }' +
      '.dn-calc-disclaimer{ font-size:12px;color:#6b675f;margin-top:10px;line-height:1.6;font-style:italic }' +
      '.dn-calc-tools-link{ display:inline-flex;align-items:center;gap:5px;margin-top:10px;padding:6px 12px;border-radius:9999px;background:#f5f2ec;color:#46607a;font-size:12px;font-weight:700;text-decoration:none;border:1px solid #b9cbdb }' +
      '.dn-calc-tools-link:hover{ background:#d8d2c5 }' +
      '.dn-radio-group{ display:flex;gap:6px;flex-wrap:wrap }' +
      '.dn-radio-group button{ padding:5px 10px;border-radius:8px;border:1px solid var(--border, #e0dbd1);background:#fff;font-size:12px;font-weight:600;color:#4d4a45;cursor:pointer;min-width:34px }' +
      '.dn-radio-group button.active{ background:var(--ac-fill);color:var(--on-ac);border-color:transparent }';
    document.head.appendChild(st);
  };

  // SCORAD (Atopic Dermatitis Severity)
  DN.injectSCORAD = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && (slug !== 'atopic-dermatitis-overview')) return;
    var anchor = document.querySelector('article.max-w-3xl');
    if (!anchor || document.getElementById('dn-scorad')) return;
    DN.calcStyles();

    var box = document.createElement('section');
    box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
    box.innerHTML =
      '<div class="dn-calc" id="dn-scorad">' +
        '<h3 class="dn-calc-title" data-zh="SCORAD 計算器 — 異膚嚴重度自評" data-en="SCORAD Calculator — AD severity self-assessment">SCORAD 計算器 — 異膚嚴重度自評</h3>' +
        '<div class="dn-calc-sub" data-zh="SCORAD = A/5 + 7B/2 + C。A：受影響面積(0-100%)、B:6 項客觀症狀總分、C:2 項主觀症狀總分。完整版需臨床評估，本工具為簡易自評。" data-en="SCORAD = A/5 + 7B/2 + C. A: BSA, B: 6 objective signs, C: 2 subjective. Self-assessment only.">SCORAD = A/5 + 7B/2 + C。A：受影響面積(0-100%)、B:6 項客觀症狀總分、C:2 項主觀症狀總分。完整版需臨床評估，本工具為簡易自評。</div>' +
        '<div class="dn-calc-row">' +
          '<label for="dn-scorad-A" data-zh="A · 受影響體表面積(%)" data-en="A · Affected BSA (%)">A · 受影響體表面積(%)<span class="dn-calc-hint" data-zh="0-100，可用九分法估算" data-en="0-100, use rule of nines">0-100，可用九分法估算</span></label>' +
          '<input type="number" min="0" max="100" step="any" class="dn-calc-input" id="dn-scorad-A" />' +
        '</div>' +
        '<div class="dn-calc-row">' +
          '<label for="dn-scorad-B" data-zh="B · 6 項客觀症狀總分(0-18)" data-en="B · Objective signs (0-18)">B · 6 項客觀症狀總分<span class="dn-calc-hint" data-zh="紅斑、水腫/丘疹、滲出/結痂、抓痕、苔癬化、乾燥；每項 0-3" data-en="Erythema, edema, oozing, excoriation, lichenification, dryness; each 0-3">紅斑、水腫/丘疹、滲出/結痂、抓痕、苔癬化、乾燥；每項 0-3</span></label>' +
          '<input type="number" min="0" max="18" step="1" class="dn-calc-input" id="dn-scorad-B" />' +
        '</div>' +
        '<div class="dn-calc-row">' +
          '<label for="dn-scorad-C" data-zh="C · 主觀症狀總分(0-20)" data-en="C · Subjective (0-20)">C · 主觀症狀總分<span class="dn-calc-hint" data-zh="癢感(0-10)+ 失眠(0-10)，取過去 3 天平均" data-en="Itch (0-10) + sleep loss (0-10), past 3 days">癢感(0-10)+ 失眠(0-10)，過去 3 天平均</span></label>' +
          '<input type="number" min="0" max="20" step="1" class="dn-calc-input" id="dn-scorad-C" />' +
        '</div>' +
        '<div class="dn-calc-result">' +
          '<div><span class="dn-calc-score" id="dn-scorad-score">—</span><span class="dn-calc-band" id="dn-scorad-band"></span></div>' +
          '<div class="dn-calc-interp" id="dn-scorad-interp"></div>' +
        '</div>' +
        '<a href="/tools#scorad" class="dn-calc-tools-link" data-zh="📖 查看完整 SCORAD 使用指南 →" data-en="View full SCORAD guide →">查看完整 SCORAD 使用指南 →</a>' +
        '<div class="dn-calc-disclaimer" data-zh="* 本工具僅作衛教自評用途。客觀分數需由皮膚科醫師判讀；治療決策應由主治醫師面對面評估。SCORAD: Stalder JF et al, Dermatology 1993." data-en="* For self-education only. Treatment decisions require an in-person dermatology evaluation.">* 本工具僅作衛教自評用途。客觀分數需由皮膚科醫師判讀；治療決策應由主治醫師面對面評估。SCORAD: Stalder JF et al, Dermatology 1993.</div>' +
      '</div>';
    anchor.parentNode.insertBefore(box, anchor.nextSibling);

    function calc() {
      if (!DN.calcInputsReady(box)) return;
      var A = Math.max(0, Math.min(100, parseFloat(document.getElementById('dn-scorad-A').value) || 0));
      var B = Math.max(0, Math.min(18, parseFloat(document.getElementById('dn-scorad-B').value) || 0));
      var C = Math.max(0, Math.min(20, parseFloat(document.getElementById('dn-scorad-C').value) || 0));
      var score = A / 5 + 7 * B / 2 + C;
      var band, bg, fg, interp;
      if (score < 25) { band = '輕度'; bg = '#dcfce7'; fg = '#14532d'; interp = '輕度異膚 — 多數可用<strong>外用類固醇 + 保濕 + TCI</strong>控制。'; }
      else if (score < 50) { band = '中度'; bg = '#fef9c3'; fg = '#854d0e'; interp = '中度異膚 — 建議搭配 <strong>NB-UVB 光療或主動式類固醇/TCI proactive therapy</strong>。'; }
      else { band = '重度'; bg = '#fee2e2'; fg = '#991b1b'; interp = '重度異膚 — 應與皮膚科討論 <strong>Dupilumab、JAK 抑制劑、Tralokinumab 或 Lebrikizumab</strong>(Werfel 2024 S3)。'; }
      var sEl = document.getElementById('dn-scorad-score');
      var bEl = document.getElementById('dn-scorad-band');
      var iEl = document.getElementById('dn-scorad-interp');
      sEl.textContent = score.toFixed(1);
      bEl.textContent = band;
      bEl.style.background = bg;
      bEl.style.color = fg;
      iEl.innerHTML = interp;
    }
    box.querySelectorAll('input').forEach(function (i) { i.addEventListener('input', calc); });
    DN.calcBlank(box);
    calc();
    if (typeof gtag === 'function') {
      try { gtag('event', 'calculator_view', { tool: 'SCORAD', page_path: location.pathname }); } catch (e) {}
    }
  };

  // SALT (Severity of Alopecia Tool)
  DN.injectSALT = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && (slug !== 'alopecia-areata' && slug !== 'hairloss-myths')) return;
    var anchor = document.querySelector('article.max-w-3xl');
    if (!anchor || document.getElementById('dn-salt')) return;
    DN.calcStyles();

    var box = document.createElement('section');
    box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
    box.innerHTML =
      '<div class="dn-calc" id="dn-salt">' +
        '<h3 class="dn-calc-title" data-zh="SALT 計算器 — 圓禿頭皮禿髮面積" data-en="SALT Calculator — alopecia areata scalp">SALT 計算器 — 圓禿頭皮禿髮面積</h3>' +
        '<div class="dn-calc-sub" data-zh="頭皮分 4 區：頂(40%)、後(24%)、左(18%)、右(18%)。SALT = Σ（各區禿髮 % × 該區權重）。" data-en="Scalp divided into 4 zones: vertex (40%), back (24%), left (18%), right (18%). SALT = sum of each zone hair-loss % × weight.">頭皮分 4 區：頂(40%)、後(24%)、左(18%)、右(18%)。SALT = Σ（各區禿髮 % × 該區權重）。</div>' +
        '<div class="dn-calc-row"><label for="dn-salt-V" data-zh="頂部禿髮 %（權重 40)" data-en="Vertex (weight 40)">頂部禿髮 %<span class="dn-calc-hint">權重 0.40</span></label><input type="number" min="0" max="100" step="any" class="dn-calc-input" id="dn-salt-V" /></div>' +
        '<div class="dn-calc-row"><label for="dn-salt-B" data-zh="後部禿髮 %（權重 24)" data-en="Back (weight 24)">後部禿髮 %<span class="dn-calc-hint">權重 0.24</span></label><input type="number" min="0" max="100" step="any" class="dn-calc-input" id="dn-salt-B" /></div>' +
        '<div class="dn-calc-row"><label for="dn-salt-L" data-zh="左側禿髮 %（權重 18)" data-en="Left (weight 18)">左側禿髮 %<span class="dn-calc-hint">權重 0.18</span></label><input type="number" min="0" max="100" step="any" class="dn-calc-input" id="dn-salt-L" /></div>' +
        '<div class="dn-calc-row"><label for="dn-salt-R" data-zh="右側禿髮 %（權重 18)" data-en="Right (weight 18)">右側禿髮 %<span class="dn-calc-hint">權重 0.18</span></label><input type="number" min="0" max="100" step="any" class="dn-calc-input" id="dn-salt-R" /></div>' +
        '<div class="dn-calc-result">' +
          '<div><span class="dn-calc-score" id="dn-salt-score">—</span><span class="dn-calc-band" id="dn-salt-band"></span></div>' +
          '<div class="dn-calc-interp" id="dn-salt-interp"></div>' +
        '</div>' +
        '<a href="/tools#salt" class="dn-calc-tools-link" data-zh="查看完整 SALT 使用指南 →" data-en="View full SALT guide →">查看完整 SALT 使用指南 →</a>' +
        '<div class="dn-calc-disclaimer" data-zh="* SALT: Olsen EA et al, JAAD 2004. 治療決策應由皮膚科專科醫師評估。" data-en="* SALT: Olsen EA et al, JAAD 2004. Treatment decisions require dermatology evaluation.">* SALT: Olsen EA et al, JAAD 2004. 治療決策應由皮膚科專科醫師評估。</div>' +
      '</div>';
    anchor.parentNode.insertBefore(box, anchor.nextSibling);

    function calc() {
      if (!DN.calcInputsReady(box)) return;
      var V = Math.max(0, Math.min(100, parseFloat(document.getElementById('dn-salt-V').value) || 0));
      var B = Math.max(0, Math.min(100, parseFloat(document.getElementById('dn-salt-B').value) || 0));
      var L = Math.max(0, Math.min(100, parseFloat(document.getElementById('dn-salt-L').value) || 0));
      var R = Math.max(0, Math.min(100, parseFloat(document.getElementById('dn-salt-R').value) || 0));
      // Bands follow the shown one-decimal score: mild up to 20, moderate 21-49, severe from 50 (Asia-Pacific consensus 2026).
      var score = Math.round((V * 0.40 + B * 0.24 + L * 0.18 + R * 0.18) * 10) / 10;
      var band, bg, fg, interp;
      if (score <= 20) { band = '輕度'; bg = '#dcfce7'; fg = '#14532d'; interp = '輕度圓禿(SALT ≤ 20) — 多數可用<strong>病灶內類固醇注射 ± 外用 5% Minoxidil ± DPCP</strong>。'; }
      else if (score < 50) { band = '中度'; bg = '#fef9c3'; fg = '#854d0e'; interp = '中度圓禿(SALT 超過 20、未滿 50)— 可考慮口服類固醇橋接、Methotrexate 或<strong>低劑量 oral Minoxidil 輔助</strong>。'; }
      else { band = '重度'; bg = '#fee2e2'; fg = '#991b1b'; interp = '重度圓禿(SALT ≥ 50)— Rudnicka 2024 EU 共識：<strong>Baricitinib 或 Ritlecitinib（都是 ≥12 歲）</strong>為首選 JAK 抑制劑。'; }
      document.getElementById('dn-salt-score').textContent = score.toFixed(1);
      var bEl = document.getElementById('dn-salt-band');
      bEl.textContent = band; bEl.style.background = bg; bEl.style.color = fg;
      document.getElementById('dn-salt-interp').innerHTML = interp;
    }
    box.querySelectorAll('input').forEach(function (i) { i.addEventListener('input', calc); });
    DN.calcBlank(box);
    calc();
    if (typeof gtag === 'function') {
      try { gtag('event', 'calculator_view', { tool: 'SALT', page_path: location.pathname }); } catch (e) {}
    }
  };

  // UAS7 (Urticaria Activity Score over 7 days)
  DN.injectUAS7 = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && (slug !== 'urticaria-overview')) return;
    var anchor = document.querySelector('article.max-w-3xl');
    if (!anchor || document.getElementById('dn-uas7')) return;
    DN.calcStyles();

    var box = document.createElement('section');
    box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
    var html =
      '<div class="dn-calc" id="dn-uas7">' +
        '<h3 class="dn-calc-title" data-zh="UAS7 計算器 — 蕁麻疹活動度（過去 7 天）" data-en="UAS7 — Urticaria Activity (7 days)">UAS7 計算器 — 蕁麻疹活動度（過去 7 天）</h3>' +
        '<div class="dn-calc-sub" data-zh="每天評估「風團數」與「癢感」各 0-3 分，連續 7 天加總。最高 42 分。" data-en="Daily wheals (0-3) + itch (0-3), summed over 7 days. Max 42.">每天評估「風團數(0-3)」+「癢感(0-3)」，連續 7 天加總。最高 42 分。</div>';
    for (var i = 1; i <= 7; i++) {
      html +=
        '<div class="dn-calc-row" style="grid-template-columns:1fr auto auto;gap:12px"><label>第 ' + i + ' 天<span class="dn-calc-hint" data-zh="風團 + 癢感" data-en="Wheal + Itch">風團 + 癢感</span></label>' +
        '<input type="number" min="0" max="3" step="1" class="dn-calc-input" data-day="' + i + '" data-kind="W" aria-label="第 ' + i + ' 天風團 / Day ' + i + ' wheals" placeholder="風團" />' +
        '<input type="number" min="0" max="3" step="1" class="dn-calc-input" data-day="' + i + '" data-kind="I" aria-label="第 ' + i + ' 天癢感 / Day ' + i + ' itch" placeholder="癢感" /></div>';
    }
    html +=
        '<div class="dn-calc-result">' +
          '<div><span class="dn-calc-score" id="dn-uas7-score">—</span><span class="dn-calc-band" id="dn-uas7-band"></span></div>' +
          '<div class="dn-calc-interp" id="dn-uas7-interp"></div>' +
        '</div>' +
        '<a href="/tools#uas7" class="dn-calc-tools-link" data-zh="查看完整 UAS7 使用指南 →" data-en="View full UAS7 guide →">查看完整 UAS7 使用指南 →</a>' +
        '<div class="dn-calc-disclaimer" data-zh="* UAS7: EAACI/GA²LEN 2022 蕁麻疹指引；Kolkhir 2024 JAMA. 控制目標 UAS7 ≤ 6，理想 0。" data-en="* UAS7: EAACI/GA²LEN 2022 guideline. Target UAS7 ≤ 6, ideal 0.">* UAS7: EAACI/GA²LEN 2022 蕁麻疹指引；Kolkhir 2024 JAMA. 控制目標 UAS7 ≤ 6，理想 0。</div>' +
      '</div>';
    box.innerHTML = html;
    anchor.parentNode.insertBefore(box, anchor.nextSibling);

    function calc() {
      if (!DN.calcInputsReady(box)) return;
      var total = 0;
      box.querySelectorAll('input').forEach(function (i) {
        var v = Math.max(0, Math.min(3, parseFloat(i.value) || 0));
        total += v;
      });
      var band, bg, fg, interp;
      if (total === 0) { band = '完全控制'; bg = '#dcfce7'; fg = '#14532d'; interp = '完全控制(UAS7 = 0)— <strong>理想治療目標</strong>已達成，維持當前治療。'; }
      else if (total <= 6) { band = '良好控制'; bg = '#dcfce7'; fg = '#14532d'; interp = '良好控制(UAS7 ≤ 6)— 維持當前治療，定期回診評估。'; }
      else if (total <= 15) { band = '輕度活動'; bg = '#fef9c3'; fg = '#854d0e'; interp = '輕度活動(UAS7 7-15)— 評估抗組織胺<strong>加量至 4 倍標準劑量</strong>。'; }
      else if (total <= 27) { band = '中度活動'; bg = '#fed7aa'; fg = '#9a3412'; interp = '中度活動(UAS7 16-27)— 高劑量抗組織胺仍無效，考慮加用 <strong>Omalizumab 300mg q4w</strong>。'; }
      else { band = '重度活動'; bg = '#fee2e2'; fg = '#991b1b'; interp = '重度活動(UAS7 ≥ 28)— 應盡快加用 <strong>Omalizumab 或 cyclosporine</strong>(EAACI 2022)。'; }
      document.getElementById('dn-uas7-score').textContent = total + ' / 42';
      var bEl = document.getElementById('dn-uas7-band');
      bEl.textContent = band; bEl.style.background = bg; bEl.style.color = fg;
      document.getElementById('dn-uas7-interp').innerHTML = interp;
    }
    box.querySelectorAll('input').forEach(function (i) { i.addEventListener('input', calc); });
    DN.calcBlank(box);
    calc();
    if (typeof gtag === 'function') {
      try { gtag('event', 'calculator_view', { tool: 'UAS7', page_path: location.pathname }); } catch (e) {}
    }
  };

  // -----------------------------------------------------------------------
  // Helper: build a generic calculator with title/sub/inputs/result band
  // -----------------------------------------------------------------------
  DN._buildCalc = function (cfg) {
    DN.calcStyles();
    var anchor = document.querySelector('article.max-w-3xl');
    if (!anchor || document.getElementById(cfg.id)) return null;
    var box = document.createElement('section');
    box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
    var rowsHTML = cfg.rows.map(function (r) {
      var hint = r.hint ? '<span class="dn-calc-hint">' + r.hint + '</span>' : '';
      if (r.type === 'number') {
        return '<div class="dn-calc-row"><label for="' + cfg.id + '-' + r.key + '">' + r.label + hint + '</label>' +
          '<input type="number" min="' + (r.min||0) + '" max="' + (r.max||100) + '" step="' + (r.step||1) + '" class="dn-calc-input" id="' + cfg.id + '-' + r.key + '" data-key="' + r.key + '" /></div>';
      } else if (r.type === 'select') {
        var opts = r.options.map(function (o) { return '<option value="' + o.v + '">' + o.label + '</option>'; }).join('');
        return '<div class="dn-calc-row"><label for="' + cfg.id + '-' + r.key + '">' + r.label + hint + '</label>' +
          '<select class="dn-calc-input" id="' + cfg.id + '-' + r.key + '" data-key="' + r.key + '" style="width:auto;min-width:140px">' + opts + '</select></div>';
      }
      return '';
    }).join('');
    box.innerHTML =
      '<div class="dn-calc" id="' + cfg.id + '">' +
        '<h3 class="dn-calc-title">' + cfg.title + '</h3>' +
        '<div class="dn-calc-sub">' + cfg.sub + '</div>' +
        rowsHTML +
        '<div class="dn-calc-result">' +
          '<div><span class="dn-calc-score" data-result="score">—</span><span class="dn-calc-band" data-result="band"></span></div>' +
          '<div class="dn-calc-interp" data-result="interp"></div>' +
        '</div>' +
        (cfg.toolsAnchor ? '<a href="/tools#' + cfg.toolsAnchor + '" class="dn-calc-tools-link">查看完整 ' + cfg.tool + ' 使用指南 →</a>' : '') +
        '<div class="dn-calc-disclaimer">' + cfg.disclaimer + '</div>' +
      '</div>';
    anchor.parentNode.insertBefore(box, anchor.nextSibling);
    function readVals() {
      var v = {};
      box.querySelectorAll('[data-key]').forEach(function (el) {
        if (el.tagName === 'SELECT') { v[el.dataset.key] = el.value; return; }
        var num = parseFloat(el.value) || 0;
        var mn = el.hasAttribute('min') ? parseFloat(el.getAttribute('min')) : -Infinity;
        var mx = el.hasAttribute('max') ? parseFloat(el.getAttribute('max')) : Infinity;
        v[el.dataset.key] = Math.max(mn, Math.min(mx, num));
      });
      return v;
    }
    function update() {
      if (!DN.calcInputsReady(box)) return;
      var r = cfg.calc(readVals());
      box.querySelector('[data-result="score"]').textContent = r.score;
      var bEl = box.querySelector('[data-result="band"]');
      bEl.textContent = r.band;
      bEl.style.background = r.bg;
      bEl.style.color = r.fg;
      box.querySelector('[data-result="interp"]').innerHTML = r.interp;
    }
    box.querySelectorAll('[data-key]').forEach(function (el) { el.addEventListener('input', update); el.addEventListener('change', update); });
    DN.calcBlank(box);
    update();
    if (typeof gtag === 'function') {
      try { gtag('event', 'calculator_view', { tool: cfg.tool, page_path: location.pathname }); } catch (e) {}
    }
    return box;
  };

  // PASI (Psoriasis Area Severity Index, 0-72) — psoriasis-overview
  DN.injectPASI = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'psoriasis-overview')) return;
    var rows = [];
    [['頭頸 (×0.1)','head'],['上肢 (×0.2)','arm'],['軀幹 (×0.3)','trunk'],['下肢 (×0.4)','leg']].forEach(function (r) {
      rows.push({ type:'number', label: r[0]+' · 紅斑 E (0-4)',  hint:'erythema',     key:r[1]+'_E', min:0, max:4 });
      rows.push({ type:'number', label: r[0]+' · 浸潤 I (0-4)',  hint:'infiltration', key:r[1]+'_I', min:0, max:4 });
      rows.push({ type:'number', label: r[0]+' · 鱗屑 D (0-4)',  hint:'desquamation', key:r[1]+'_D', min:0, max:4 });
      rows.push({ type:'number', label: r[0]+' · 面積 A (0-6)',  hint:'0=0% / 6=90-100%', key:r[1]+'_A', min:0, max:6 });
    });
    DN._buildCalc({
      id: 'dn-pasi', tool: 'PASI', toolsAnchor: 'pasi',
      title: 'PASI 計算器 — 乾癬嚴重度',
      sub: 'PASI = 0.1×(Eh+Ih+Dh)×Ah + 0.2×(Ea+Ia+Da)×Aa + 0.3×(Et+It+Dt)×At + 0.4×(El+Il+Dl)×Al。最高 72 分。',
      rows: rows,
      calc: function (v) {
        var head = (v.head_E + v.head_I + v.head_D) * v.head_A * 0.1;
        var arm  = (v.arm_E + v.arm_I + v.arm_D) * v.arm_A * 0.2;
        var trunk= (v.trunk_E + v.trunk_I + v.trunk_D) * v.trunk_A * 0.3;
        var leg  = (v.leg_E + v.leg_I + v.leg_D) * v.leg_A * 0.4;
        var s = head + arm + trunk + leg;
        var band, bg, fg, interp;
        if (s < 5) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度乾癬(PASI &lt; 5) — 通常以<strong>外用治療</strong>(Daivobet、Calcipotriol、外用類固醇）即可。'; }
        else if (s < 10) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度乾癬(PASI 5-10) — 加 <strong>NB-UVB 光療 / Acitretin / Methotrexate</strong>；準備生物製劑申請條件。'; }
        else if (s < 20) { band='中重度'; bg='#fed7aa'; fg='#9a3412'; interp='中重度(PASI 10-20) — <strong>健保生物製劑可申請</strong>(IL-17/23 inhibitor)，需 PASI ≥ 10 + 兩線傳統治療失敗。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='重度(PASI ≥ 20) — 生物製劑優先；<strong>Bimekizumab / Risankizumab / Guselkumab</strong> 三線最強；考慮乾癬性關節炎共病評估。'; }
        return { score: s.toFixed(1), band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* PASI: Fredriksson &amp; Pettersson 1978；台灣健保生物製劑申請門檻：PASI ≥ 10（不適用 PASI 者改用 BSA ≥ 10%），且照光與至少兩種傳統全身性治療失敗。'
    });
  };

  // DLQI (Dermatology Life Quality Index, 0-30) — multi-article
  DN.injectDLQI = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && !['atopic-dermatitis-overview','psoriasis-overview','urticaria-overview','alopecia-areata','vitiligo','hidradenitis-suppurativa','prurigo-nodularis'].includes(slug)) return;
    var rows = [];
    var qs = [
      '過去 1 週，皮膚<strong>癢、痠痛、刺痛</strong>的程度？',
      '過去 1 週，因皮膚問題<strong>感到困窘、自卑、難為情</strong>的程度？',
      '過去 1 週，皮膚問題影響<strong>購物、家務、整理花園</strong>?',
      '過去 1 週，皮膚問題影響<strong>穿著選擇</strong>?',
      '過去 1 週，皮膚問題影響<strong>社交活動或休閒</strong>?',
      '過去 1 週，皮膚問題影響<strong>運動</strong>?',
      '過去 1 週，皮膚問題使您<strong>無法工作或念書</strong>?',
      '過去 1 週，皮膚問題對您與<strong>伴侶 / 親近的朋友 / 家人</strong>關係的影響？',
      '過去 1 週，皮膚問題對您<strong>性生活</strong>的影響？',
      '過去 1 週，皮膚<strong>治療</strong>對日常生活造成困擾（如花時間、弄髒衣物）?'
    ];
    qs.forEach(function (q, i) {
      rows.push({ type:'select', label: 'Q'+(i+1)+': '+q, key:'q'+(i+1), options:[
        {v:0,label:'0 完全沒有'},{v:1,label:'1 一點點'},{v:2,label:'2 中等'},{v:3,label:'3 非常'}
      ] });
    });
    DN._buildCalc({
      id: 'dn-dlqi', tool: 'DLQI', toolsAnchor: 'dlqi',
      title: 'DLQI 計算器 — 皮膚病生活品質量表（過去 7 天）',
      sub: '10 題自評，每題 0-3 分，總分 0-30。分數越高，生活受影響越大。',
      rows: rows,
      calc: function (v) {
        var s = 0;
        for (var i = 1; i <= 10; i++) s += parseFloat(v['q'+i]) || 0;
        var band, bg, fg, interp;
        if (s <= 1) { band='無影響'; bg='#dcfce7'; fg='#14532d'; interp='皮膚病對生活品質<strong>無影響</strong>(DLQI 0-1)。'; }
        else if (s <= 5) { band='輕度影響'; bg='#dcfce7'; fg='#14532d'; interp='輕度影響(DLQI 2-5)— 一般治療即可。'; }
        else if (s <= 10) { band='中度影響'; bg='#fef9c3'; fg='#854d0e'; interp='中度影響(DLQI 6-10) — 應與醫師討論升階治療。'; }
        else if (s <= 20) { band='重度影響'; bg='#fed7aa'; fg='#9a3412'; interp='重度影響(DLQI 11-20) — <strong>應與醫師討論升階治療</strong>（配合疾病活動度）。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度影響(DLQI ≥ 21) — 生物製劑優先；同時建議<strong>心理共病評估</strong>(PHQ-9/GAD-7)。'; }
        return { score: s + ' / 30', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* DLQI: Finlay &amp; Khan 1994；DLQI 不是台灣健保生物製劑的給付門檻。本工具僅作病人自評，不取代專科診斷。'
    });
  };

  // Hurley Stage (HS) — hidradenitis-suppurativa
  DN.injectHurley = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'hidradenitis-suppurativa')) return;
    DN._buildCalc({
      id: 'dn-hurley', tool: 'Hurley', toolsAnchor: 'hurley',
      title: 'Hurley 分期 — 化膿性汗腺炎(HS)嚴重度',
      sub: '化膿性汗腺炎臨床上最常用的分期。請選擇最符合您病情的描述。',
      rows: [{ type:'select', label:'目前狀態', key:'stage', options:[
        {v:1,label:'Stage I — 單一或多個獨立膿瘍/結節，無通道、無疤痕'},
        {v:2,label:'Stage II — 反覆膿瘍，形成通道與疤痕，但病灶獨立分隔'},
        {v:3,label:'Stage III — 多個互相連結的通道與膿瘍，大面積疤痕'}
      ] }],
      calc: function (v) {
        var s = parseInt(v.stage) || 1;
        var band, bg, fg, interp;
        if (s === 1) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='Stage I — <strong>外用 Clindamycin + 短期口服抗生素</strong>(Doxycycline 50-100 mg BID × 12 週）；生活調整（減重、戒菸、寬鬆衣物）；切開引流。'; }
        else if (s === 2) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='Stage II — <strong>長期口服 Clindamycin + Rifampicin</strong>;Acitretin / 抗雄激素藥；<strong>生物製劑 Adalimumab（已健保條件給付）</strong>；局部 deroofing 手術。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='Stage III — <strong>Adalimumab</strong> + 廣泛切除手術 + 皮瓣重建；<strong>Secukinumab(2023 FDA 核准）</strong>為新選項。'; }
        return { score: 'Stage ' + s, band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* Hurley 1989;TDA HS 共識；Adalimumab 自 115/12/1 起健保有條件給付化膿性汗腺炎，詳細條件以健保署公告為準。'
    });
  };

  // Norwood-Hamilton (Male, I-VII) + Ludwig (Female, I-III) — hairloss-myths
  // Sex-dependent stage list: Ludwig only has I-III (fixed 2026-07-08, TD-20).
  DN.injectHairScale = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'hairloss-myths')) return;
    DN.calcStyles();
    var anchor = document.querySelector('article.max-w-3xl');
    if (!anchor || document.getElementById('dn-hair-scale')) return;

    var NORWOOD = [
      'I — 正常，無明顯禿髮',
      'II — 輕度髮際線後退(M 型微微）',
      'III — 明顯 M 型禿 / 頭頂稍稀',
      'IV — 髮際線顯著後退 + 頭頂禿髮',
      'V — 大面積頭頂禿，僅後方環狀剩餘',
      'VI — 頭頂與前方禿髮融合',
      'VII — 僅後枕部 / 兩側馬蹄形剩餘'
    ];
    var LUDWIG = [
      'I — 頭頂/頂冠部輕度稀疏，額前髮際線通常保留',
      'II — 頂冠區稀疏明顯加重、密度顯著下降，頭皮可見度增加',
      'III — 頂冠區近乎全禿/完全裸露，但額前髮緣通常仍保留'
    ];
    var roman = ['I','II','III','IV','V','VI','VII'];

    var box = document.createElement('section');
    box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
    box.innerHTML =
      '<div class="dn-calc" id="dn-hair-scale">' +
        '<h3 class="dn-calc-title" data-zh="Norwood-Hamilton（男性）/ Ludwig（女性）雄性禿分級" data-en="Norwood-Hamilton (male) / Ludwig (female) AGA staging">Norwood-Hamilton（男性）/ Ludwig（女性）雄性禿分級</h3>' +
        '<div class="dn-calc-sub" data-zh="雄性禿臨床分級。男性使用 Norwood-Hamilton（I–VII），女性使用 Ludwig（I–III）。" data-en="Male: Norwood-Hamilton I–VII. Female: Ludwig I–III.">雄性禿臨床分級。男性使用 Norwood-Hamilton（I–VII），女性使用 Ludwig（I–III）。</div>' +
        '<div class="dn-calc-row"><label for="dn-hair-sex" data-zh="性別" data-en="Sex">性別</label>' +
          '<select class="dn-calc-input" id="dn-hair-sex" style="width:auto;min-width:190px">' +
            '<option value="M" data-zh="男性 → Norwood-Hamilton" data-en="Male → Norwood-Hamilton">男性 → Norwood-Hamilton</option>' +
            '<option value="F" data-zh="女性 → Ludwig" data-en="Female → Ludwig">女性 → Ludwig</option>' +
          '</select></div>' +
        '<div class="dn-calc-row"><label for="dn-hair-stage" data-zh="目前髮量狀態" data-en="Current stage">目前髮量狀態</label>' +
          '<select class="dn-calc-input" id="dn-hair-stage" style="width:auto;min-width:190px"></select></div>' +
        '<div class="dn-calc-result">' +
          '<div><span class="dn-calc-score" id="dn-hair-score">—</span><span class="dn-calc-band" id="dn-hair-band"></span></div>' +
          '<div class="dn-calc-interp" id="dn-hair-interp"></div>' +
        '</div>' +
        '<a href="/tools#norwood" class="dn-calc-tools-link" data-zh="查看完整 Norwood-Ludwig 使用指南 →" data-en="View full guide →">查看完整 Norwood-Ludwig 使用指南 →</a>' +
        '<div class="dn-calc-disclaimer" data-zh="* Norwood 1975 / Ludwig 1977;Olsen 2025 JAAD LDOM 共識；治療需專科醫師個別評估。" data-en="* Norwood 1975 / Ludwig 1977. Treatment requires specialist evaluation.">* Norwood 1975 / Ludwig 1977;Olsen 2025 JAAD LDOM 共識；治療需專科醫師個別評估。</div>' +
      '</div>';
    anchor.parentNode.insertBefore(box, anchor.nextSibling);

    var sexEl = document.getElementById('dn-hair-sex');
    var stageEl = document.getElementById('dn-hair-stage');

    function populateStages() {
      var list = sexEl.value === 'F' ? LUDWIG : sexEl.value === 'M' ? NORWOOD : [];
      stageEl.innerHTML = list.map(function (label, idx) {
        return '<option value="' + (idx + 1) + '">' + label + '</option>';
      }).join('');
      DN.calcChoose(stageEl);
    }

    function calc() {
      if (!DN.calcInputsReady(box)) return;
      var sex = sexEl.value || 'M';
      var maxStage = sex === 'F' ? 3 : 7;
      var s = Math.max(1, Math.min(maxStage, parseInt(stageEl.value, 10) || 1));
      var scaleName = sex === 'M' ? 'Norwood ' : 'Ludwig ';
      // Severity tiers — Male: I-II mild / III-IV moderate / V-VII severe.
      // Female Ludwig: I mild / II moderate / III severe.
      var tier = sex === 'F' ? s : (s <= 2 ? 1 : (s <= 4 ? 2 : 3));
      var band, bg, fg, interp;
      if (tier === 1) { band='輕度'; bg='#dcfce7'; fg='#14532d';
        interp = sex === 'M'
          ? '輕度雄性禿 — <strong>外用 Minoxidil 5%</strong>（每日 2 次）± <strong>口服 Finasteride 1 mg/day</strong>（需專科處方）；生活型態調整。'
          : '輕度女性禿 — <strong>外用 Minoxidil 2-5%</strong>（每日 1-2 次）;<strong>低劑量口服 Minoxidil 0.5-1.25 mg/day</strong>(Olsen 2025);Spironolactone 100 mg。';
      }
      else if (tier === 2) { band='中度'; bg='#fef9c3'; fg='#854d0e';
        interp = sex === 'M'
          ? '中度 — <strong>Finasteride 1 mg/day + Minoxidil 5%</strong> 雙標準；考慮 PRP 注射；規劃植髮諮詢。'
          : '中度 — Minoxidil + Spironolactone 為主軸；考慮 <strong>低劑量 oral Minoxidil</strong> 與 PRP。';
      }
      else { band='重度'; bg='#fee2e2'; fg='#991b1b';
        interp = '重度 — <strong>需植髮搭配藥物維持</strong>(FUE / FUT);Finasteride / Minoxidil 必須持續以避免後方續發禿髮。';
      }
      document.getElementById('dn-hair-score').textContent = scaleName + roman[s - 1];
      var bEl = document.getElementById('dn-hair-band');
      bEl.textContent = band; bEl.style.background = bg; bEl.style.color = fg;
      document.getElementById('dn-hair-interp').innerHTML = interp;
    }

    sexEl.addEventListener('change', function () { populateStages(); calc(); });
    stageEl.addEventListener('change', calc);
    DN.calcBlank(box);
    populateStages();
    calc();
    if (typeof gtag === 'function') {
      try { gtag('event', 'calculator_view', { tool: 'Norwood-Ludwig', page_path: location.pathname }); } catch (e) {}
    }
  };

  // Fitzpatrick Skin Type (I-VI) — sunscreen-myths
  DN.injectFitzpatrick = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'sunscreen-myths' && DN.currentSlug() !== 'melasma-myths')) return;
    DN._buildCalc({
      id: 'dn-fitzpatrick', tool: 'Fitzpatrick', toolsAnchor: 'fitzpatrick',
      title: 'Fitzpatrick 膚色分型 — 防曬 / 雷射安全參考',
      sub: '依您未曬太陽的皮膚顏色 + 曬太陽 1 小時（初夏中午）後的反應分類。',
      rows: [
        { type:'select', label:'未曬太陽時皮膚', key:'base', options:[
          {v:1,label:'極白（蒼白、雀斑多）'},
          {v:2,label:'白（輕度雀斑）'},
          {v:3,label:'白偏黃 / 米白'},
          {v:4,label:'淺褐 / 偏深'},
          {v:5,label:'褐色（東南亞、拉丁）'},
          {v:6,label:'深褐 / 黑色（非裔）'}
        ]},
        { type:'select', label:'曬太陽 1 小時後反應', key:'sun', options:[
          {v:1,label:'總是曬傷，從不曬黑'},
          {v:2,label:'容易曬傷，輕微曬黑'},
          {v:3,label:'有時曬傷，逐漸曬黑'},
          {v:4,label:'很少曬傷，容易曬黑'},
          {v:5,label:'幾乎不曬傷，深度曬黑'},
          {v:6,label:'從不曬傷'}
        ]}
      ],
      calc: function (v) {
        var b = parseInt(v.base) || 1;
        var s = parseInt(v.sun) || 1;
        var t = Math.round((b + s) / 2);
        var roman = ['I','II','III','IV','V','VI'];
        var band, bg, fg, interp;
        if (t <= 2) { band='I-II 型'; bg='#fee2e2'; fg='#991b1b'; interp='淺膚色 — <strong>每天 SPF 50+、PA++++ 強烈建議</strong>；高風險皮膚癌族群，建議定期皮膚科自我檢查 ABCDE。'; }
        else if (t <= 4) { band='III-IV 型'; bg='#fef9c3'; fg='#854d0e'; interp='中等膚色（亞洲多數人）— <strong>SPF 30-50、PA+++</strong>；雷射 / 化學換膚後容易反黑，需嚴格防曬 4 週以上。'; }
        else { band='V-VI 型'; bg='#dcfce7'; fg='#14532d'; interp='深膚色 — <strong>仍需 SPF 30+ 防曬</strong>（避免 PIH 反黑）;1064 nm Nd:YAG 為較安全雷射選擇；532/694/755 nm 易引起色素沉著。'; }
        return { score: 'Type ' + roman[t-1], band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* Fitzpatrick 1975；本工具為簡易自評(依膚色與曬後反應估算)、非正式分型；確切分型與雷射參數請由皮膚科醫師判定。膚色分型主要用於評估光療 / 雷射 / 防曬需求，不代表絕對皮膚癌風險。'
    });
  };

  // GAGS (Global Acne Grading System, 0-44) — acne-overview
  DN.injectGAGS = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'acne-overview')) return;
    var sites = [
      ['前額(×2)','forehead'], ['右臉頰(×2)','rcheek'], ['左臉頰(×2)','lcheek'],
      ['鼻部(×1)','nose'], ['下巴(×1)','chin'], ['胸 / 上背(×3)','chest']
    ];
    var rows = sites.map(function (sit) {
      return { type:'select', label: sit[0], key: sit[1], options:[
        {v:0,label:'0 無病灶'},
        {v:1,label:'1 ≥1 個粉刺'},
        {v:2,label:'2 ≥1 個丘疹'},
        {v:3,label:'3 ≥1 個膿皰'},
        {v:4,label:'4 ≥1 個結節'}
      ]};
    });
    DN._buildCalc({
      id: 'dn-gags', tool: 'GAGS', toolsAnchor: 'gags',
      title: 'GAGS 計算器 — 痘痘嚴重度',
      sub: 'GAGS = Σ（部位最嚴重病灶 × 部位權重）。前額 / 兩頰 ×2，鼻 / 下巴 ×1，胸背 ×3。最高 44。',
      rows: rows,
      calc: function (v) {
        var s = (parseInt(v.forehead)||0)*2 + (parseInt(v.rcheek)||0)*2 + (parseInt(v.lcheek)||0)*2 +
                (parseInt(v.nose)||0)*1 + (parseInt(v.chin)||0)*1 + (parseInt(v.chest)||0)*3;
        var band, bg, fg, interp;
        if (s === 0) { band='無'; bg='#dcfce7'; fg='#14532d'; interp='目前無痘痘 — 維持規律保養與防曬。'; }
        else if (s <= 18) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度(GAGS 1-18) — 外用 BPO + retinoid 為主(2024 AAD 強建議）；可選用 Adapalene + BPO 固定複方。'; }
        else if (s <= 30) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(GAGS 19-30) — 加口服 Doxycycline 100 mg BID × 8-12 週；考慮 oral 避孕藥 / Spironolactone（女性）;Clascoterone 外用為新選項。'; }
        else if (s <= 38) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='重度(GAGS 31-38) — <strong>口服 Isotretinoin 為首選</strong>（健保條件：重度發炎或標準治療失敗）。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度(GAGS ≥ 39) — Isotretinoin 必要 + 病灶內類固醇 + 早期介入避免疤痕。'; }
        return { score: s + ' / 44', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* Doshi-Zaheer-Stiller 1997 GAGS。AAD 2024 (Reynolds) 痘痘指引。'
    });
  };

  // MASI (Melasma Area Severity Index, 0-48) — melasma-myths
  DN.injectMASI = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'melasma-myths')) return;
    var sites = [
      ['前額(×0.3)','forehead'],
      ['右臉頰(×0.3)','rcheek'],
      ['左臉頰(×0.3)','lcheek'],
      ['下巴(×0.1)','chin']
    ];
    var rows = [];
    sites.forEach(function (sit) {
      rows.push({ type:'number', label: sit[0]+' · 面積 A (0-6)', hint:'0=0% / 6=90-100%', key:sit[1]+'_A', min:0, max:6 });
      rows.push({ type:'number', label: sit[0]+' · 深淺 D (0-4)', hint:'darkness',           key:sit[1]+'_D', min:0, max:4 });
      rows.push({ type:'number', label: sit[0]+' · 同質性 H (0-4)', hint:'homogeneity',     key:sit[1]+'_H', min:0, max:4 });
    });
    DN._buildCalc({
      id: 'dn-masi', tool: 'MASI', toolsAnchor: 'masi',
      title: 'MASI 計算器 — 肝斑嚴重度',
      sub: 'MASI = 0.3×Af×(Df+Hf) + 0.3×Ar×(Dr+Hr) + 0.3×Al×(Dl+Hl) + 0.1×Ac×(Dc+Hc)。最高 48。',
      rows: rows,
      calc: function (v) {
        var fh = 0.3 * v.forehead_A * (v.forehead_D + v.forehead_H);
        var rc = 0.3 * v.rcheek_A * (v.rcheek_D + v.rcheek_H);
        var lc = 0.3 * v.lcheek_A * (v.lcheek_D + v.lcheek_H);
        var ch = 0.1 * v.chin_A * (v.chin_D + v.chin_H);
        var s = fh + rc + lc + ch;
        var band, bg, fg, interp;
        if (s < 8) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度肝斑 — <strong>嚴格防曬(SPF 50+ 含氧化鐵）+ Azelaic acid 15-20% / Niacinamide</strong>。'; }
        else if (s < 24) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度肝斑 — <strong>Tri-Luma（對苯二酚 4% + Tretinoin + Fluocinolone)8-12 週</strong> + 維持治療；考慮口服 Tranexamic acid。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='重度肝斑 — 多管道治療：Tri-Luma + 口服 TXA + 低能量 Q-switched 1064 nm toning;<strong>Cysteamine 5% (Lima 2020)</strong>為新選項。'; }
        return { score: s.toFixed(1), band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* Kimbrough-Green 1994;Cysteamine: Lima IJD 2020。Tri-Luma 連續使用 ≤ 12 週後改維持治療。'
    });
  };

  // POEM (Patient-Oriented Eczema Measure, 0-28) — atopic-dermatitis-overview
  DN.injectPOEM = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && (slug !== 'atopic-dermatitis-overview')) return;
    var qs = [
      'Q1 · 過去 1 週，皮膚<strong>癢</strong>幾天？',
      'Q2 · 過去 1 週，皮膚<strong>讓您睡不好</strong>幾天？',
      'Q3 · 過去 1 週，皮膚有<strong>滲血</strong>幾天？',
      'Q4 · 過去 1 週，皮膚<strong>滲出組織液</strong>幾天？',
      'Q5 · 過去 1 週，皮膚<strong>裂開</strong>幾天？',
      'Q6 · 過去 1 週，皮膚<strong>剝落</strong>幾天？',
      'Q7 · 過去 1 週，皮膚<strong>感覺乾燥或粗糙</strong>幾天？'
    ];
    var rows = qs.map(function (q, i) {
      return { type:'select', label: q, key:'q'+(i+1), options:[
        {v:0,label:'0 天'},{v:1,label:'1-2 天'},{v:2,label:'3-4 天'},{v:3,label:'5-6 天'},{v:4,label:'每天'}
      ] };
    });
    DN._buildCalc({
      id: 'dn-poem', tool: 'POEM',
      title: 'POEM 計算器 — 異位性皮膚炎病人主觀評估（過去 7 天）',
      sub: 'POEM 是 7 題病人自評（每題 0-4)，總分 0-28。最常用於異膚生活影響追蹤，優於 SCORAD 之處在於完全由病人自評。',
      rows: rows,
      calc: function (v) {
        var s = 0;
        for (var i = 1; i <= 7; i++) s += parseFloat(v['q'+i]) || 0;
        var band, bg, fg, interp;
        if (s <= 2) { band='清除 / 接近清除'; bg='#dcfce7'; fg='#14532d'; interp='疾病幾乎完全控制(POEM 0-2)— 維持目前保濕 + 主動式治療即可。'; }
        else if (s <= 7) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度異膚(POEM 3-7)— 外用類固醇 + TCI 即可控制。'; }
        else if (s <= 16) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(POEM 8-16)— 加 NB-UVB 光療、Proactive therapy 主動式維持。'; }
        else if (s <= 24) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='重度(POEM 17-24)— 評估生物製劑(Dupilumab、JAK 抑制劑）健保申請。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度(POEM 25-28)— Dupilumab / JAK 抑制劑優先，可考慮短期 cyclosporine 橋接。'; }
        return { score: s + ' / 28', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* POEM: Charman CR et al, Arch Dermatol 2004. POEM-50 / POEM-90 = 治療後降幅，代表臨床顯著反應。'
    });
  };

  // IHS4 (International Hidradenitis Suppurativa Severity Score System) — HS
  DN.injectIHS4 = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'hidradenitis-suppurativa')) return;
    DN._buildCalc({
      id: 'dn-ihs4', tool: 'IHS4',
      title: 'IHS4 計算器 — 化膿性汗腺炎活動度評估',
      sub: 'IHS4 = 結節數 + （膿瘍數 × 2) + （引流通道 × 4)。優於 Hurley 之處在於追蹤活動度而非結構性損傷。',
      rows: [
        { type:'number', label:'結節(nodule)總數', hint:'未感染之硬結節', key:'nodule', min:0, max:50 },
        { type:'number', label:'膿瘍(abscess)總數', hint:'紅腫熱痛的化膿病灶', key:'abscess', min:0, max:50 },
        { type:'number', label:'引流通道(draining tunnel)總數', hint:'有膿水滲出的瘺管', key:'tunnel', min:0, max:30 }
      ],
      calc: function (v) {
        var s = (v.nodule || 0) + (v.abscess || 0) * 2 + (v.tunnel || 0) * 4;
        var band, bg, fg, interp;
        if (s <= 3) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度活動(IHS4 ≤ 3)— 外用 Clindamycin + 短期口服抗生素。'; }
        else if (s <= 10) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(IHS4 4-10)— 長期口服 Clindamycin + Rifampicin；考慮 Adalimumab（健保條件）。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='重度(IHS4 ≥ 11)— Adalimumab + 廣泛切除手術；<strong>Secukinumab(2023 FDA)</strong>為新選項。'; }
        return { score: s + ' 分', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* IHS4: Zouboulis CC et al, Br J Dermatol 2017. HiSCR（降幅 ≥ 50% 且通道未增加）是試驗反應指標。'
    });
  };

  // NAPSI (Nail Psoriasis Severity Index, 0-32) — psoriasis-overview
  DN.injectNAPSI = function () {
    if (!DN._forceInject && (DN.currentSlug() !== 'psoriasis-overview')) return;
    var rows = [
      { type:'number', label:'指甲基質(matrix)病灶象限數', hint:'點狀凹陷 / 縱向溝紋 / 紅斑 / 白斑；0-4 象限', key:'matrix', min:0, max:4 },
      { type:'number', label:'指甲床(bed)病灶象限數', hint:'油滴徵 / 甲下角化 / 甲剝離 / 線狀出血；0-4 象限', key:'bed', min:0, max:4 }
    ];
    DN._buildCalc({
      id: 'dn-napsi', tool: 'NAPSI',
      title: 'NAPSI 計算器 — 指甲乾癬嚴重度（單一手指評估）',
      sub: '單一指甲分基質 + 甲床各 4 象限，總分 0-8。十指 / 十趾累計可達 0-160（常用單指或代表指）。',
      rows: rows,
      calc: function (v) {
        var s = (parseInt(v.matrix) || 0) + (parseInt(v.bed) || 0);
        var band, bg, fg, interp;
        if (s === 0) { band='無病灶'; bg='#dcfce7'; fg='#14532d'; interp='本指甲無乾癬病灶。'; }
        else if (s <= 3) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度指甲乾癬(NAPSI 1-3)— 外用 Calcipotriol / Clobetasol 6 個月以上。'; }
        else if (s <= 5) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(NAPSI 4-5)— 加病灶內類固醇注射 0.5-1 ml；考慮口服 Methotrexate / Acitretin。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='重度(NAPSI 6-8)— 全身性治療(Methotrexate、Apremilast)或<strong>生物製劑</strong>對指甲乾癬效果最好(IL-17、IL-23 系列）。'; }
        return { score: s + ' / 8', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* NAPSI: Rich P, Scher RK, JAAD 2003. 指甲乾癬常合併乾癬性關節炎，應評估關節症狀。'
    });
  };

  // ─────────────────────────────────────────────────────────────────────
  // VAS-Pruritus (Visual Analog Scale for Itch) — eczema/urticaria/CSU/PN
  // 0-10 single-item subjective itch intensity. Reizner 2012 standard.
  // ─────────────────────────────────────────────────────────────────────
  DN.injectVASPruritus = function () {
    if (!DN._forceInject && !['atopic-dermatitis-overview','urticaria-overview','prurigo-nodularis','cutaneous-t-cell-lymphoma'].includes(DN.currentSlug())) return;
    DN._buildCalc({
      id: 'dn-vas-itch', tool: 'VAS-Pruritus',
      title: 'VAS 搔癢評分 — 主觀癢度（過去 24 小時最劇烈）',
      sub: '0 = 完全不癢、10 = 想像中最嚴重的癢。VAS 是國際通用癢度評估，常用於異膚、蕁麻疹、結節性癢疹、CSU 治療反應評估。',
      rows: [
        { type:'number', label:'過去 24 小時最劇烈癢度(0-10)', hint:'0：完全不癢 / 5：中等 / 10：無法忍受', key:'vas', min:0, max:10, step:0.5 }
      ],
      calc: function (v) {
        var s = parseFloat(v.vas) || 0;
        var band, bg, fg, interp;
        if (s < 3) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度搔癢(<3)— 保濕 + 避免熱水熱風 + 環境抗過敏原。多數可由非藥物 / 單一抗組織胺處理。'; }
        else if (s < 7) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度搔癢(3-7)— 影響生活、可能影響睡眠。<strong>外用類固醇或 TCI 短期</strong>；考慮第二代抗組織胺 + 冷敷；原發疾病（異膚 / 蕁麻疹）需積極控制。'; }
        else if (s < 9) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='重度搔癢(7-8)— 顯著影響睡眠 / 抓傷。應全身治療（口服 / 注射）；若異膚考慮 <strong>Dupilumab</strong>、若 CSU 考慮 <strong>Omalizumab</strong>。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度搔癢(≥9)— <strong>建議盡快就醫</strong>。皮膚已可能因抓傷續發感染、苔癬化。需積極系統治療。'; }
        return { score: s.toFixed(1) + ' / 10', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* VAS-Pruritus: Reich A, Heisig M, Phan NQ, et al. Acta Derm Venereol 2012;92(5):497-501. 為主觀工具，需配合臨床表徵綜合判斷。'
    });
  };

  // ─────────────────────────────────────────────────────────────────────
  // IGA (Investigator Global Assessment) — 5-point physician global
  // Used in clinical trials (Dupilumab, biologic) — patient-friendly 5-grade
  // ─────────────────────────────────────────────────────────────────────
  DN.injectIGA = function () {
    if (!DN._forceInject && !['atopic-dermatitis-overview','psoriasis-overview','vitiligo','rosacea-myths','acne-overview','prurigo-nodularis','urticaria-overview'].includes(DN.currentSlug())) return;
    DN._buildCalc({
      id: 'dn-iga', tool: 'IGA',
      title: 'IGA 醫師整體評估 — 0-4 分皮膚病嚴重度',
      sub: 'IGA(Investigator Global Assessment)為皮膚科臨床試驗最標準的整體評分。0-4 五級，治療目標通常是 IGA 0/1（完全 / 幾乎完全清除）。',
      rows: [
        { type:'select', label:'整體皮膚病嚴重度', key:'iga', options:[
          { v:0, label:'0 — Clear：完全清除，皮膚乾淨無病灶' },
          { v:1, label:'1 — Almost clear：幾乎清除，僅輕微紅斑 / 輕微脫屑' },
          { v:2, label:'2 — Mild：輕度，清楚可見紅斑 + 輕度浸潤 / 丘疹 / 鱗屑' },
          { v:3, label:'3 — Moderate：中度，明顯紅斑 + 中度浸潤 + 痂皮 / 滲出' },
          { v:4, label:'4 — Severe：重度，嚴重紅斑 + 嚴重浸潤 + 滲出 / 苔癬化 / 大面積'}
        ]}
      ],
      calc: function (v) {
        var s = parseInt(v.iga);
        var band, bg, fg, interp;
        var labels = ['Clear','Almost clear','Mild','Moderate','Severe'];
        if (s === 0) { band='完全清除'; bg='#dcfce7'; fg='#14532d'; interp='IGA 0 — 治療成功。維持期保養；可考慮減量或拉長間隔。'; }
        else if (s === 1) { band='幾乎清除'; bg='#dcfce7'; fg='#14532d'; interp='IGA 1 — <strong>治療目標已達</strong>（臨床試驗以 IGA 0/1 為主要終點）。維持治療，逐步進入 proactive maintenance。'; }
        else if (s === 2) { band='輕度'; bg='#fef9c3'; fg='#854d0e'; interp='IGA 2 — 輕度。一線治療（外用類固醇 + TCI / Crisaborole)持續使用。'; }
        else if (s === 3) { band='中度'; bg='#fed7aa'; fg='#9a3412'; interp='IGA 3 — 中度。考慮全身治療：光療、Methotrexate、CsA、或<strong>生物製劑</strong>（乾癬 / 異膚 / CSU 各有適應症）。'; }
        else { band='重度'; bg='#fee2e2'; fg='#991b1b'; interp='IGA 4 — 重度。<strong>建議盡快全身治療</strong> 或 <strong>生物製劑</strong>(Dupilumab、IL-17、IL-23、JAK 抑制劑）；需專科醫師評估。'; }
        return { score: 'IGA ' + s + ' (' + labels[s] + ')', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* IGA 為醫師臨床評估工具，本自評僅供參考。各疾病（乾癬 / 異膚 / 玫瑰斑）IGA 定義略不同，請以主治醫師為準。'
    });
  };

  // ─────────────────────────────────────────────────────────────────────
  // ASIS (Acne Symptom and Impact Scale) — patient-reported acne outcomes
  // 17 items: 9 symptom + 8 impact. Simplified 12-item version here.
  // Alexis 2014. Patient-reported outcome for acne trials.
  // ─────────────────────────────────────────────────────────────────────
  DN.injectASIS = function () {
    if (!DN._forceInject && !['acne-overview','acne-scar-treatment','topical-acids-patient'].includes(DN.currentSlug())) return;
    var qs = [
      '臉上痘痘的紅 / 腫 / 痛',
      '痘痘留下的疤 / 黑印',
      '痘痘出油 / 油光感',
      '長痘痘讓我感到尷尬',
      '長痘痘讓我自卑',
      '長痘痘讓我擔心別人怎麼看我',
      '我會盡量避免拍照 / 鏡子',
      '長痘痘影響我約會 / 社交',
      '長痘痘影響我的工作 / 上學',
      '我會花較多時間 / 錢 在保養與遮瑕',
      '我擔心痘痘會留下永久的疤',
      '整體而言，痘痘對我的生活品質造成困擾'
    ];
    var rows = qs.map(function (q, i) {
      return { type:'select', label:(i+1) + '. ' + q, key:'q'+(i+1), options:[
        { v:0, label:'0 — 完全沒有 / 完全不困擾' },
        { v:1, label:'1 — 很少 / 輕微' },
        { v:2, label:'2 — 偶爾 / 中度' },
        { v:3, label:'3 — 經常 / 顯著' },
        { v:4, label:'4 — 一直如此 / 嚴重困擾' }
      ]};
    });
    DN._buildCalc({
      id: 'dn-asis', tool: 'ASIS',
      title: 'ASIS 痤瘡症狀與生活影響量表（精簡 12 題）',
      sub: '患者自評痤瘡的「症狀」+「心理 / 社交衝擊」。原版 17 題(Alexis 2014)，本版精簡為 12 題，評估口服 A 酸 / 雷射前後變化最常用。0-48 分。',
      rows: rows,
      calc: function (v) {
        var s = 0;
        for (var i = 1; i <= 12; i++) s += parseInt(v['q'+i]) || 0;
        var band, bg, fg, interp;
        if (s <= 8) { band='極輕度'; bg='#dcfce7'; fg='#14532d'; interp='整體影響極輕(0-8)。OTC 保養 + 規律生活作息即可。'; }
        else if (s <= 18) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度影響(9-18)。一線外用治療(BPO / Adapalene / Azelaic acid)即可。'; }
        else if (s <= 30) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(19-30)— 影響日常與社交。建議升級治療：加上口服抗生素 / 口服 A 酸評估。'; }
        else if (s <= 42) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='重度(31-42)— <strong>顯著影響生活品質</strong>。應考慮 <strong>口服 isotretinoin</strong>；同時評估心理狀況。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度(43-48)— 痤瘡嚴重影響身心。<strong>建議皮膚科 + 心理 / 精神科</strong>同步評估。'; }
        return { score: s + ' / 48', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* ASIS: Alexis A, et al. J Drugs Dermatol 2014. 本為精簡版(12/17 題），完整版另含「家庭關係」「治療負擔」5 題。分級為相對嚴重度參考、主要用於追蹤治療前後變化，非原量表之正式分級。'
    });
  };

  // ─────────────────────────────────────────────────────────────────────
  // VASI (Vitiligo Area Scoring Index) — body region BSA × depigmentation %
  // Hand units: 1 hand = 1% BSA. Each region gets its hand units × depigmentation %
  // VASI = Σ (Hand units × Depigmentation%); max ~100 (whole body fully depigmented)
  // ─────────────────────────────────────────────────────────────────────
  DN.injectVASI = function () {
    if (!DN._forceInject && DN.currentSlug() !== 'vitiligo') return;
    var regions = [
      { key:'face',  label:'臉、脖子' },
      { key:'hands', label:'雙手 / 雙臂' },
      { key:'trunk', label:'軀幹' },
      { key:'legs',  label:'雙腿' },
      { key:'feet',  label:'雙腳' }
    ];
    var rows = [];
    regions.forEach(function (r) {
      rows.push({ type:'number', label:r.label + ' · 「手單位」面積', hint:'1 個手掌（含五指）約占全身體表 1%', key:r.key+'_hu', min:0, max:30, step:0.5 });
      rows.push({ type:'select', label:r.label + ' · 該區去色素化程度', key:r.key+'_dp', options:[
        { v:0, label:'0 — 無病灶' },
        { v:0.1, label:'10%（輕微）' },
        { v:0.25, label:'25%' },
        { v:0.5, label:'50%' },
        { v:0.75, label:'75%' },
        { v:0.9, label:'90%' },
        { v:1, label:'100%（完全脫色）' }
      ]});
    });
    DN._buildCalc({
      id: 'dn-vasi', tool: 'VASI',
      title: 'VASI 白斑面積評分 — 全身白斑嚴重度',
      sub: 'VASI = Σ （各區手單位 × 該區去色素化%)。1 個「手單位」（整個手掌 + 五指）≈ 全身體表 1%。Ruxolitinib cream（外用 JAK 抑制劑）試驗的主要終點是第 24 週臉部 F-VASI 改善 ≥75%。',
      rows: rows,
      calc: function (v) {
        var total = 0;
        regions.forEach(function (r) {
          var hu = parseFloat(v[r.key+'_hu']) || 0;
          var dp = parseFloat(v[r.key+'_dp']) || 0;
          total += hu * dp;
        });
        var band, bg, fg, interp;
        if (total < 1) { band='極輕度'; bg='#dcfce7'; fg='#14532d'; interp='VASI < 1 — 病灶極輕。外用類固醇 / TCI(Tacrolimus 0.1%)+ 嚴格防曬即可。'; }
        else if (total < 5) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='VASI 1-5 — 輕度。一線治療（外用 + Excimer 308 nm 光療）;<strong>新藥 Ruxolitinib cream(2022 FDA)</strong>對非節段型有效。'; }
        else if (total < 10) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='VASI 5-10 — 中度。考慮全身光療(NB-UVB)+ 外用治療；若快速進展可加口服 mini-pulse Dexamethasone。'; }
        else if (total < 25) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='VASI 10-25 — 重度。需<strong>系統治療</strong>(NB-UVB + Methotrexate / 口服 JAK 抑制劑）。穩定 1 年以上可考慮表皮移植 / 自體黑色素細胞移植。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='VASI > 25 — 全身大範圍白斑。除全身治療外可考慮 <strong>反向去色素治療</strong>(MBEH 4-Hydroquinone monobenzyl ether)；需專科醫師深入評估生活品質與治療目標。'; }
        return { score: total.toFixed(1) + ' / ~100', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* VASI: Hamzavi I, et al. Arch Dermatol 2004;140(6):677-83. Ruxolitinib cream 試驗(TRuE-V)主要終點：第 24 週 F-VASI75(Rosmarin D, et al. N Engl J Med 2022)。'
    });
  };

  // EASI (Eczema Area & Severity Index, 0-72) — alternative to SCORAD
  DN.injectEASI = function () {
    var slug = DN.currentSlug();
    if (!DN._forceInject && (slug !== 'atopic-dermatitis-overview')) return;
    var sites = [
      ['頭頸 (×0.1 成人 / ×0.2 兒童）','head', 0.1],
      ['上肢 (×0.2)','arm', 0.2],
      ['軀幹 (×0.3)','trunk', 0.3],
      ['下肢 (×0.4 成人 / ×0.4 兒童）','leg', 0.4]
    ];
    var rows = [];
    sites.forEach(function (sit) {
      rows.push({ type:'number', label: sit[0]+' · 紅斑 E (0-3)',  hint:'erythema',     key:sit[1]+'_E', min:0, max:3 });
      rows.push({ type:'number', label: sit[0]+' · 浸潤 I (0-3)',  hint:'infiltration', key:sit[1]+'_I', min:0, max:3 });
      rows.push({ type:'number', label: sit[0]+' · 抓痕 X (0-3)',  hint:'excoriation',  key:sit[1]+'_X', min:0, max:3 });
      rows.push({ type:'number', label: sit[0]+' · 苔癬化 L (0-3)',hint:'lichenification', key:sit[1]+'_L', min:0, max:3 });
      rows.push({ type:'number', label: sit[0]+' · 面積 A (0-6)', hint:'0=0% / 6=90-100%', key:sit[1]+'_A', min:0, max:6 });
    });
    DN._buildCalc({
      id: 'dn-easi', tool: 'EASI',
      title: 'EASI 計算器 — 異膚另一標準量表（成人）',
      sub: 'EASI = Σ（部位症狀總分 × 面積 × 部位權重）。最高 72 分。試驗常用 EASI 75 / 90 為反應指標。',
      rows: rows,
      calc: function (v) {
        var head  = (v.head_E + v.head_I + v.head_X + v.head_L) * v.head_A * 0.1;
        var arm   = (v.arm_E + v.arm_I + v.arm_X + v.arm_L) * v.arm_A * 0.2;
        var trunk = (v.trunk_E + v.trunk_I + v.trunk_X + v.trunk_L) * v.trunk_A * 0.3;
        var leg   = (v.leg_E + v.leg_I + v.leg_X + v.leg_L) * v.leg_A * 0.4;
        var s = head + arm + trunk + leg;
        var band, bg, fg, interp;
        if (s < 1.1) { band='清除'; bg='#dcfce7'; fg='#14532d'; interp='幾乎清除(EASI &lt; 1.1)— 維持治療。'; }
        else if (s <= 7) { band='輕度'; bg='#dcfce7'; fg='#14532d'; interp='輕度(EASI 1.1-7)— 外用類固醇 + TCI。'; }
        else if (s <= 21) { band='中度'; bg='#fef9c3'; fg='#854d0e'; interp='中度(EASI 7.1-21)— 加 NB-UVB / Proactive therapy。'; }
        else if (s <= 50) { band='重度'; bg='#fed7aa'; fg='#9a3412'; interp='重度(EASI 21.1-50)— <strong>達健保的 EASI 門檻</strong>(EASI ≥ 16)；另須符合紅腫面積、IGA 與先前治療條件。'; }
        else { band='極重度'; bg='#fee2e2'; fg='#991b1b'; interp='極重度(EASI &gt; 50)— Dupilumab / JAK 抑制劑優先。'; }
        return { score: s.toFixed(1), band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* EASI: Hanifin JM et al, Exp Dermatol 2001. 試驗常用 EASI-75（降幅 ≥ 75%)為療效指標。'
    });
  };

  // -----------------------------------------------------------------------
  // Per-article calculator priority — pick the most-relevant tool(s).
  // Moved here 2026-05-16 from blog-shared.js so this 1.5 KB data table
  // does not load on non-article paths or before user interaction.
  // Order matters: first item is shown highest in the article. DLQI is
  // intentionally NOT auto-included on every page anymore — only when it
  // is actually one of the best-fit tools for that disease.
  DN.CALC_ORDER = {
    // Eczema family — SCORAD covers area+intensity+itch+sleep (most patient-relevant)
    'atopic-dermatitis-overview': ['SCORAD', 'EASI'],
    'topical-steroids-guide':     ['EASI', 'IGA'],
    // Psoriasis — PASI is gold standard; NAPSI for nail involvement
    'psoriasis-overview':         ['PASI', 'NAPSI'],
    // Hair
    'alopecia-areata':            ['SALT', 'DLQI'],
    'hairloss-myths':             ['HairScale', 'DLQI'],
    // Urticaria — UAS7 + DLQI is the EAACI gold standard pair
    'urticaria-overview':         ['UAS7', 'DLQI'],
    // Acne — GAGS for severity, ASIS for patient-reported impact
    'acne-overview':              ['GAGS', 'ASIS'],
    'acne-scar-treatment':        ['GAGS', 'DLQI'],
    'isotretinoin-clinical':      ['GAGS', 'IGA'],
    'topical-acids-patient':      ['GAGS', 'DLQI'],
    'topical-acids-clinical':     ['GAGS', 'IGA'],
    // Pigmentation
    'melasma-myths':              ['MASI', 'Fitzpatrick'],
    'skin-whitening-agents':      ['MASI', 'Fitzpatrick'],
    // Vitiligo
    'vitiligo':                   ['VASI', 'Fitzpatrick'],
    // Rosacea
    'rosacea-myths':              ['IGA', 'DLQI'],
    // HS
    'hidradenitis-suppurativa':   ['IHS4', 'Hurley'],
    // Sun / Photo
    'sunscreen-myths':            ['Fitzpatrick', 'DLQI'],
    'laser-dermatology':          ['Fitzpatrick', 'DLQI'],
    // Biologics / NHI — broad coverage; PASI + EASI most cited
    'biologics-overview':         ['PASI', 'EASI'],
    'nhi-derm-drugs':             ['PASI', 'EASI'],
    'targeted-therapy-skin':      ['DLQI'],
    // Prurigo — itch dominant
    'prurigo-nodularis':          ['VAS', 'DLQI'],
    // Others
    'dermatology-faq':            ['DLQI'],
    'tinea-myths':                ['DLQI'],
    'warts-overview':             ['DLQI'],
    'herpes-zoster-overview':      ['DLQI'],
    'mpox-care':                  ['DLQI'],
    'epidermoid-cyst':            ['DLQI'],
    'cutaneous-t-cell-lymphoma':  ['VAS', 'DLQI']
  };

  // 2026-05-08 — Hard cap of 1 calculator per article. The single most-
  // relevant calculator stays in-article; readers needing more are routed
  // to /tools via the calc footer link inside the injected card.
  DN.autoInjectCalculators = function (slug) {
    if (!slug) return;
    var picks = (DN.CALC_ORDER[slug] || ['DLQI']).slice(0, 1);
    for (var i = 0; i < picks.length; i++) {
      try { DN.injectCalculatorByName(picks[i]); } catch (e) { /* ignore */ }
    }
  };

})();
