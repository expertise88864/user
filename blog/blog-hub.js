/* ChenDermatologist blog hub helpers: homepage/topic filtering. */
(function () {
  'use strict';
  var DN = window.DN = window.DN || {};

  function escapeHtml(value) {
    return String(value || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // Keep query preparation and scoring independent of the DOM. All matching
  // uses the catalog plus its generated descriptions, not a second keyword list.
  DN.normalizeSearchText = function (value) {
    return String(value || '').normalize('NFKC').toLowerCase().trim();
  };
  DN.searchArticleCatalog = function (articles, query, descriptions) {
    var normalized = DN.normalizeSearchText(query).slice(0, 120);
    var terms = normalized.split(/[\s,，、;；]+/).filter(Boolean);
    var compact = normalized.replace(/\s+/g, '');
    if (!terms.length) return articles.filter(function (a) { return !a.unpublished; });
    // zh-Hans pages show the catalog converted (乾癬 -> 银屑病) and Korean
    // pages translated (ko-runtime.js, D-29); match the reader's query against
    // the shown fields as well.
    var hans = DN.isHans && DN.isHans() && window.DNHans;
    var ko = !hans && typeof DN.koText === 'function' && DN.koText;
    function withHans(value) {
      var shown = value && (hans ? hans.convert(value) : ko ? ko(value) : null);
      return shown ? value + ' ' + shown : value;
    }
    return articles.filter(function (a) { return !a.unpublished; }).map(function (a, i) {
      var title = DN.normalizeSearchText(withHans(a.title) + ' ' + (a.title_en || ''));
      var desc = (descriptions || {})[a.slug] || {};
      var text = DN.normalizeSearchText([title, withHans(a.tag), withHans(desc.desc), a.tag_en, a.slug, desc.desc_en].filter(Boolean).join(' '));
      var tight = text.replace(/\s+/g, '');
      var match = terms.every(function (term) { return tight.includes(term); });
      return {article:a, index:i, score:match ? (title.replace(/\s+/g, '').includes(compact) ? 3 : terms.every(function (term) { return title.includes(term); }) ? 2 : 1) : 0};
    }).filter(function (entry) { return entry.score; }).sort(function (a, b) {
      return b.score - a.score || a.index - b.index;
    }).map(function (entry) { return entry.article; });
  };

  // Tag the newest articles with a yellow "NEW" pulse badge on any card list.
  // Moved here 2026-05-16 from blog-shared.js — only useful where article cards
  // are rendered, so it does not need to run as part of the first-paint runtime.
  DN.markNewArticles = function () {
    var NOW = Date.now();
    var SEVEN_DAYS = 7 * 86400 * 1000;
    var cards = document.querySelectorAll('a.article-list-item[href*="/blog/"]');
    if (!cards.length) return;
    if (!document.getElementById('dn-new-pulse-css')) {
      var styleEl = document.createElement('style');
      styleEl.id = 'dn-new-pulse-css';
      styleEl.textContent = '.dn-new-pulse{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:9999px;background:linear-gradient(135deg,#fbbf24,#f59e0b);color:#fff;font-size:12px;font-weight:800;letter-spacing:.04em;line-height:1.5;animation:dnPulse 1.6s ease-in-out infinite;}@keyframes dnPulse{0%,100%{box-shadow:0 0 0 0 rgba(251,191,36,.55)}50%{box-shadow:0 0 0 6px rgba(251,191,36,0)}}';
      document.head.appendChild(styleEl);
    }
    cards.forEach(function (a) {
      var href = a.getAttribute('href') || '';
      var m = href.match(/\/blog\/([a-z0-9-]+)/i);
      if (!m) return;
      var slug = m[1];
      var meta = (DN.ARTICLES || []).find(function (x) { return x.slug === slug; });
      if (!meta) return;
      var pub = Date.parse(meta.date);
      if (!pub || NOW - pub > SEVEN_DAYS) return;
      var heading = a.querySelector('h2, h3');
      if (!heading || heading.querySelector('.dn-new-pulse')) return;
      var tag = document.createElement('span');
      tag.className = 'dn-new-pulse';
      tag.textContent = 'NEW';
      heading.appendChild(tag);
    });
  };

  // Bilingual labels for tag chips. Maps ZH tag → EN tag. Keep in sync with
  // tag keys in DN.TAG_CATEGORIES below.
  DN.TAG_EN = {
    '痘痘 / 痘疤': 'Acne / scars',
    '異位性皮膚炎 / 濕疹': 'Atopic dermatitis / eczema',
    '乾癬': 'Psoriasis',
    '蕁麻疹': 'Urticaria',
    '接觸性皮膚炎': 'Contact dermatitis',
    '玫瑰斑 / 酒糟': 'Rosacea',
    '病毒疣 / HPV': 'Warts / HPV',
    '病毒性皮膚感染': 'Viral skin infections',
    '帶狀疱疹 / 皮蛇': 'Shingles',
    '香港腳 / 灰指甲': 'Tinea / onychomycosis',
    '落髮 / 圓禿': 'Hair loss / alopecia areata',
    '白斑': 'Vitiligo',
    '皮膚癌 / AK': 'Skin cancer / AK',
    '肝斑 / 美白': 'Melasma / whitening',
    '化膿性汗腺炎': 'Hidradenitis suppurativa',
    '兒童 / 嬰幼兒': 'Children / infants',
    '猴痘 Mpox': 'Mpox',
    '口周皮膚炎': 'Perioral dermatitis',
    '類天疱瘡': 'Bullous pemphigoid',
    '手部濕疹': 'Hand eczema',
    '疾病總覽': 'Disease overviews',
    '指甲': 'Nails',
    '口腔黏膜': 'Oral mucosa',
    '處置 / 手術': 'Procedures / surgery',
    '雷射 / 光電': 'Laser / energy devices',
    '類固醇藥膏': 'Topical steroids',
    '生物製劑': 'Biologics',
    '酸類 / A 酸': 'Topical acids / isotretinoin',
    '防曬': 'Sunscreen',
    '標靶藥物副作用': 'Targeted therapy AE',
    '粉瘤 / 表皮囊腫': 'Epidermoid cyst',
    '健保 / 自費': 'NHI / self-pay',
    '常見問題 FAQ': 'FAQ',
    '學習筆記': 'Study notes',
    '皮膚科 AI / 數位工具': 'Dermatology AI / digital tools',
    '最新研究': 'Latest research',
    '全部主題': 'All topics'
  };

  DN.TAG_CATEGORIES = [
    {
      // Quick row above the cards: [全部主題] + content types.
      label: '快速查找',
      label_en: 'Quick find',
      tags: {
        '最新研究':         { _from_cat: 'research' },
        '疾病總覽':         ['bullous-pemphigoid', 'atopic-dermatitis-overview', 'psoriasis-overview', 'acne-overview', 'perioral-dermatitis-guide', 'urticaria-overview', 'hand-eczema-overview', 'herpes-zoster-overview', 'warts-overview'],
        '常見問題 FAQ':      ['dermatology-faq'],
        '皮膚科 AI / 數位工具': ['ai-dermatology-roles']
      }
    },
    {
      // ─── Six topic cards (2026-10-16, user choice: option 2) ───────────
      label: '皮膚炎與過敏',
      label_en: 'Dermatitis & allergy',
      card: true,
      tags: {
        '異位性皮膚炎 / 濕疹': ['atopic-dermatitis-overview', 'hand-eczema-overview', 'topical-steroids-guide', 'biologics-overview', 'prurigo-nodularis', 'dupilumab-long-term-maintenance', 'refractory-atopic-dermatitis-workup', 'atopic-dermatitis-child-growth'],
        '乾癬':              ['psoriasis-overview', 'biologics-overview', 'psoriasis-biologic-monitoring', 'nail-psoriasis-topical-intralesional'],
        '蕁麻疹':            ['urticaria-overview'],
        '接觸性皮膚炎':      ['contact-dermatitis'],
        '口周皮膚炎':        ['perioral-dermatitis-guide'],
        '類天疱瘡':          ['bullous-pemphigoid', 'pemphigoid-elderly-eczema'],
        '手部濕疹':          ['hand-eczema-overview', 'contact-dermatitis']
      }
    },
    {
      label: '痘痘與毛囊',
      label_en: 'Acne & follicles',
      card: true,
      tags: {
        '痘痘 / 痘疤':       ['acne-overview', 'acne-scar-treatment', 'topical-acids-patient', 'spironolactone-dermatology-safety'],
        '玫瑰斑 / 酒糟':     ['rosacea-myths'],
        '化膿性汗腺炎':      ['hidradenitis-suppurativa', 'bimekizumab-hidradenitis-suppurativa']
      }
    },
    {
      label: '感染',
      label_en: 'Infections',
      card: true,
      tags: {
        '病毒疣 / HPV':      ['warts-overview'],
        '帶狀疱疹 / 皮蛇':   ['herpes-zoster-overview'],
        '香港腳 / 灰指甲':   ['tinea-myths', 'toenail-mechanical-disorders'],
        '猴痘 Mpox':         ['mpox-care']
      }
    },
    {
      label: '頭髮指甲',
      label_en: 'Hair & nails',
      card: true,
      tags: {
        '落髮 / 圓禿':       ['hairloss-myths', 'alopecia-areata', 'semaglutide-hair-loss', 'jaki-switching-alopecia-areata', 'iud-hair-loss'],
        '指甲':              ['toenail-mechanical-disorders', 'nail-psoriasis-topical-intralesional', 'tinea-myths']
      }
    },
    {
      label: '色素與腫瘤',
      label_en: 'Pigment & tumours',
      card: true,
      tags: {
        '肝斑 / 美白':       ['melasma-myths', 'skin-whitening-agents'],
        '白斑':              ['vitiligo', 'vitiligo-maintenance-clinical'],
        '皮膚癌 / AK':       ['actinic-keratosis-scc', 'cutaneous-t-cell-lymphoma', 'targeted-therapy-skin', 'photodynamic-therapy-overview'],
        '粉瘤 / 表皮囊腫':   ['epidermoid-cyst'],
        '口腔黏膜':          ['dermatologic-oral-examination']
      }
    },
    {
      label: '治療與用藥',
      label_en: 'Treatments & medicines',
      card: true,
      tags: {
        '生物製劑':          ['biologics-overview', 'atopic-dermatitis-overview', 'psoriasis-overview', 'prurigo-nodularis', 'dupilumab-long-term-maintenance', 'psoriasis-biologic-monitoring', 'hidradenitis-suppurativa', 'bimekizumab-hidradenitis-suppurativa', 'jaki-switching-alopecia-areata', 'urticaria-overview'],
        '類固醇藥膏':        ['topical-steroids-guide', 'atopic-dermatitis-overview'],
        '酸類 / A 酸':       ['acne-overview', 'topical-acids-patient', 'skin-whitening-agents'],
        '雷射 / 光電':       ['laser-dermatology', 'acne-scar-treatment', 'rosacea-myths', 'photodynamic-therapy-overview'],
        '處置 / 手術':       ['skin-biopsy-excision', 'epidermoid-cyst', 'actinic-keratosis-scc', 'dermatologic-oral-examination'],
        '防曬':              ['sunscreen-myths'],
        '標靶藥物副作用':    ['targeted-therapy-skin'],
        '健保 / 自費':       ['acne-overview', 'nhi-derm-drugs', 'biologics-overview']
      }
    }
  ];

  // Backward-compat flat alias — flatten TAG_CATEGORIES into the original TAG_GROUPS shape.
  // Tags whose value is `{ _from_cat: 'note' }` get dynamically resolved to a list of
  // slugs by scanning DN.ARTICLES for matching cat. This lets us drive 學習筆記 / 最新研究
  // entirely from the article's own `cat` field instead of maintaining a separate slug list.
  DN.TAG_GROUPS = (function () {
    var flat = {};
    DN.TAG_CATEGORIES.forEach(function (cat) {
      Object.keys(cat.tags).forEach(function (k) {
        var v = cat.tags[k];
        if (v && typeof v === 'object' && !Array.isArray(v) && v._from_cat) {
          flat[k] = (DN.ARTICLES || []).filter(function (a) {
            return a.cat === v._from_cat;
          }).map(function (a) { return a.slug; });
        } else {
          flat[k] = v;
        }
      });
    });
    return flat;
  })();

  DN.bindArticleHub = function () {
    var hub = document.getElementById('dn-hub');
    if (!hub) return;
    // Exclude unpublished articles from hub topic filters.
    var articles = (DN.ARTICLES || []).filter(function (a) { return !a.unpublished; });
    var mode = hub.dataset.hubMode || 'full';

      if (!document.getElementById('dn-hub-css')) {
      var st = document.createElement('style');
      st.id = 'dn-hub-css';
      st.textContent =
        '#dn-hub{ margin:18px 0 22px; }' +
        '.dn-hub-title{ font-family:inherit; font-size:22px; font-weight:700; color:var(--ink); margin:0 0 12px; }' +
        '.dn-search-row{ display:flex; align-items:center; gap:10px; margin:0 0 12px; flex-wrap:wrap; }' +
        '#dn-search-input{ flex:1; min-width:200px; min-height:48px; padding:10px 14px 10px 42px; font-size:16px; color:var(--ink); border:1px solid var(--border); border-radius:12px; background:var(--surface,#fff) url("data:image/svg+xml;utf8,<svg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27 fill=%27none%27 stroke=%27%2346607a%27 stroke-width=%272.2%27 stroke-linecap=%27round%27><circle cx=%2711%27 cy=%2711%27 r=%277%27/><line x1=%2721%27 y1=%2721%27 x2=%2716.5%27 y2=%2716.5%27/></svg>") no-repeat 14px center; background-size:18px; }' +
        '#dn-search-input::placeholder{ color:var(--muted); opacity:1; }' +
        '#dn-search-input:focus{ border-color:var(--ac); outline:2px solid var(--ac); outline-offset:1px; }' +
        '#dn-search-status{ font-size:14px; color:var(--muted); }' +
        '.dn-hub-head{ display:flex; align-items:center; justify-content:space-between; gap:12px; margin-top:16px; }' +
        '.dn-hub-on .dn-hub-head{ min-height:44px; margin-top:20px; }' +
        '.dn-hub-on #dn-search-status{ font-size:18px; font-weight:700; color:var(--ink); }' +
        '.dn-hub-clear{ flex:none; min-height:44px; padding:0 4px; border:0; background:none; color:var(--ac); font-size:14px; font-weight:600; cursor:pointer; }' +
        '#dn-hub-results>.article-list{ margin-top:4px; }' +
        '.dn-hub-clear[hidden],#dn-hub-list[hidden]{ display:none; }' +
        '.dn-tag-chips-row{ display:flex; flex-wrap:wrap; gap:8px; }' +
        '.dn-tag-chip{ min-height:32px; padding:4px 12px; border-radius:9999px; font-size:14px; line-height:1.4; color:var(--ink-2); background:none; border:1px solid var(--border); cursor:pointer; }' +
        '.dn-tag-chip:hover{ color:var(--ac); border-color:var(--ac); }' +
        '.dn-tag-chip.active{ background:var(--ac-fill); color:var(--on-ac); border-color:transparent; }' +
        '.dn-chip-n{ margin-left:6px; font-size:12px; color:var(--muted); }' +
        '.dn-tag-chip.active .dn-chip-n{ color:inherit; }' +
        '.dn-tag-more{ margin-top:16px; border-top:1px solid var(--border); }' +
        '.dn-tag-more>summary{ display:none; min-height:44px; align-items:center; border-bottom:1px solid var(--border); font-size:16px; font-weight:600; color:var(--ac); cursor:pointer; }' +
        '@media (max-width:767px){ .dn-tag-more>summary{ display:flex; } }' +
        '.dn-tag-cards{ display:grid; grid-template-columns:repeat(auto-fit,minmax(max(220px,30%),1fr)); gap:0 40px; }' +
        '.dn-tag-card{ border-bottom:1px solid var(--border); padding:16px 0; }' +
        '.dn-tag-card-title{ margin:0 0 6px; font-size:16px; font-weight:700; color:var(--ink); }' +
        '.dn-tag-card .dn-tag-chips-row{ gap:2px 16px; }' +
        '.dn-tag-card .dn-tag-chip{ padding:4px 0; border:0; border-radius:4px; text-align:left; }' +
        '.dn-tag-card .dn-tag-chip:hover,.dn-tag-card .dn-tag-chip.active{ background:none; color:var(--ac); text-decoration:underline; text-underline-offset:4px; }' +
        '.dn-tag-card .dn-tag-chip.active{ font-weight:700; }' +
        '.dn-show-more{ display:flex; align-items:center; justify-content:center; min-height:44px; margin:16px 0 0; border:1px solid var(--border); border-radius:10px; font-size:14px; font-weight:600; color:var(--ac); }' +
        '.dn-show-more:hover{ border-color:var(--ac); }';
      document.head.appendChild(st);
    }

    hub.innerHTML =
      '<div class="dn-hub-title"><span data-zh="快速查找皮膚科主題" data-en="Quick find by topic">快速查找皮膚科主題</span></div>' +
      '<div class="dn-search-row">' +
        '<input id="dn-search-input" type="search" maxlength="120" placeholder="搜尋症狀、疾病或藥名..." aria-label="搜尋文章" aria-describedby="dn-search-status" />' +
      '</div>' +
      '<p id="dn-search-help" hidden></p>' +
      '<div class="dn-tag-chips-group" id="dn-tag-chips"></div>' +
      // The chosen articles open here, next to the chip or the search box that was used.
      '<div id="dn-hub-results"><div class="dn-hub-head"><div id="dn-search-status" role="status" aria-live="polite" tabindex="-1"></div>' +
        '<button type="button" class="dn-hub-clear" data-zh="清除篩選" data-en="Clear filter" hidden>清除篩選</button></div></div>';

    var tagsDiv = document.getElementById('dn-tag-chips');
    var results = document.getElementById('dn-hub-results');
    var clearBtn = hub.querySelector('.dn-hub-clear');
    if (document.documentElement.lang.startsWith('en')) clearBtn.textContent = 'Clear filter';
    clearBtn.addEventListener('click', function () {
      reset();
      tagsDiv.querySelector('.dn-tag-all').focus({ preventScroll: true });
      showHub(hub);
    });

    var categories = DN.TAG_CATEGORIES;
    if (categories && categories.length) {
      // 2026-10-16 — quick row ([全部主題] + content types) above six topic
      // cards; every topic chip shows how many published articles it holds.
      var published = {};
      articles.forEach(function (a) { published[a.slug] = true; });
      var isEn = document.documentElement.lang.startsWith('en');
      var makeChip = function (tag) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'dn-tag-chip';
        btn.dataset.tag = tag;
        btn.setAttribute('data-zh', tag);
        btn.setAttribute('data-en', (DN.TAG_EN && DN.TAG_EN[tag]) || tag);
        var name = document.createElement('span');
        name.textContent = isEn ? btn.getAttribute('data-en') : tag;
        name.setAttribute('data-zh', tag);
        name.setAttribute('data-en', btn.getAttribute('data-en'));
        btn.appendChild(name);
        var n = (DN.TAG_GROUPS[tag] || []).filter(function (s) { return published[s]; }).length;
        var count = document.createElement('span');
        count.className = 'dn-chip-n';
        count.setAttribute('aria-hidden', 'true');
        count.textContent = String(n);
        btn.appendChild(count);
        btn.addEventListener('click', function () {
          applyFilter(tag);
          reveal();
          try { if (typeof gtag === 'function') gtag('event', 'tag_chip_click', { tag: tag, page_path: location.pathname }); } catch (e) {}
        });
        return btn;
      };
      var cardGrid = null;
      // The topic list is folded on phones only: there the articles come first.
      var topicFold = function (grid) {
        var fold = document.createElement('details'), summary = document.createElement('summary');
        fold.className = 'dn-tag-more';
        summary.setAttribute('data-zh', '依疾病分類找文章');
        summary.setAttribute('data-en', 'Browse by condition');
        summary.textContent = isEn ? 'Browse by condition' : '依疾病分類找文章';
        fold.appendChild(summary);
        fold.appendChild(grid);
        var wide = window.matchMedia('(min-width: 768px)');
        fold.open = wide.matches;
        if (wide.addEventListener) wide.addEventListener('change', function () { fold.open = wide.matches; });
        return fold;
      };
      categories.forEach(function (cat, ci) {
        if (!cat.card) {
          var rowWrap = document.createElement('div');
          rowWrap.className = 'dn-tag-chips-row dn-tag-chips-row-primary';
          if (ci === 0) {
            var allBtn = document.createElement('button');
            allBtn.type = 'button';
            allBtn.className = 'dn-tag-chip dn-tag-all active';
            allBtn.dataset.tag = '__all__';
            allBtn.textContent = isEn ? 'All topics' : '全部主題';
            allBtn.setAttribute('data-zh', '全部主題');
            allBtn.setAttribute('data-en', 'All topics');
            allBtn.addEventListener('click', function () {
              // Explicit 全部主題 click on homepage unconditionally shows ALL
              // visible cards (initial 5-curation only applies on first paint).
              showingAll = true;
              applyFilter('__all__');
              reveal();
            });
            rowWrap.appendChild(allBtn);
          }
          Object.keys(cat.tags).forEach(function (tag) { rowWrap.appendChild(makeChip(tag)); });
          tagsDiv.appendChild(rowWrap);
          return;
        }
        if (!cardGrid) {
          cardGrid = document.createElement('div');
          cardGrid.className = 'dn-tag-cards';
          tagsDiv.appendChild(topicFold(cardGrid));
        }
        var card = document.createElement('section');
        card.className = 'dn-tag-card';
        var head = document.createElement('h3');
        head.className = 'dn-tag-card-title';
        head.setAttribute('data-zh', cat.label);
        head.setAttribute('data-en', cat.label_en || cat.label);
        head.textContent = isEn ? (cat.label_en || cat.label) : cat.label;
        card.appendChild(head);
        var chips = document.createElement('div');
        chips.className = 'dn-tag-chips-row';
        Object.keys(cat.tags).forEach(function (tag) { chips.appendChild(makeChip(tag)); });
        card.appendChild(chips);
        cardGrid.appendChild(card);
      });
    } else {
      // Fallback (single-row, original behavior)
      var allBtn = document.createElement('button');
      allBtn.type = 'button';
      allBtn.className = 'dn-tag-chip dn-tag-all active';
      allBtn.dataset.tag = '__all__';
      allBtn.textContent = '全部主題';
      allBtn.addEventListener('click', function () {
        // Explicit 全部主題 click on homepage unconditionally shows ALL
        // visible cards (initial 5-curation only applies on first paint).
        showingAll = true;
        applyFilter('__all__');
        reveal();
      });
      tagsDiv.appendChild(allBtn);

      Object.keys(DN.TAG_GROUPS).forEach(function (tag) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'dn-tag-chip';
        btn.dataset.tag = tag;
        btn.textContent = tag;
        btn.setAttribute('data-zh', tag);
        btn.setAttribute('data-en', (DN.TAG_EN && DN.TAG_EN[tag]) || tag);
        btn.addEventListener('click', function () { applyFilter(tag); reveal(); });
        tagsDiv.appendChild(btn);
      });
    }

    var showingAll = (mode === 'full');
    var showMoreBtn = null;
    // A pinned card (data-dn-pinned, e.g. the board-exam entry) sits outside the
    // article list: it is never filtered, searched, ranked or counted.
    var HUB_CARD_SELECTOR = '.article-list-item:not([data-dn-pinned])';
    var allCards = Array.prototype.slice.call(document.querySelectorAll(HUB_CARD_SELECTOR));
    var searchTimer = null;
    var lastTrackedQuery = '';

    // The page's heading font holds only the characters of its first headings
    // (_inject_heading_font.py): ask for the same file plus the added titles.
    function coverHeadings(list) {
      var link = document.querySelector('link[data-dn-serif]');
      if (!link) return;
      var url = new URL(link.href), text = url.searchParams.get('text') || '', more = '';
      list.querySelectorAll('h2').forEach(function (h) {
        Array.from(h.textContent).forEach(function (c) { if (c.trim() && (text + more).indexOf(c) === -1) more += c; });
      });
      if (!more) return;
      url.searchParams.set('text', text + more);
      var next = link.cloneNode();
      next.media = 'all';
      next.onload = function () { link.remove(); };
      next.href = url.href;
      link.after(next);
    }

    // The list that filters and searches change. The homepage keeps its latest articles where
    // they are and gets a second list, made on first use from copies of those cards plus the
    // remaining authored ones. The article index moves its only list here and back.
    var pageList = document.getElementById('dn-article-list') || document.querySelector('.article-list');
    var pageSpot = document.createComment('article list');
    var hubList = null;
    function openResults(searching) {
      if (!pageList) return;
      if (!hubList) {
        hubList = pageList;
        var rest = mode === 'homepage' && document.getElementById('dn-home-card-rest');
        if (rest) {
          hubList = pageList.cloneNode(false);
          hubList.id = 'dn-hub-list';
          pageList.querySelectorAll(HUB_CARD_SELECTOR).forEach(function (card) { hubList.appendChild(card.cloneNode(true)); });
          hubList.appendChild(document.importNode(rest.content, true));
          results.appendChild(hubList);
          coverHeadings(hubList);
          allCards = Array.prototype.slice.call(hubList.querySelectorAll(HUB_CARD_SELECTOR));
          try { DN.markNewArticles(); } catch (e) { /* ignore */ }
        }
      }
      if (hubList === pageList && !pageSpot.parentNode) {
        pageList.before(pageSpot);
        results.appendChild(pageList);
      }
      hubList.hidden = false;
      // Search results follow the search box, a topic's articles follow the topics.
      var spot = searching ? tagsDiv : (showMoreBtn || null);
      if (results.nextSibling !== spot) hub.insertBefore(results, spot);
      hub.classList.add('dn-hub-on');
      clearBtn.hidden = false;
      if (showMoreBtn) showMoreBtn.style.display = 'none';
    }
    function closeResults() {
      if (hubList === pageList && pageSpot.parentNode) pageSpot.replaceWith(pageList);
      else if (hubList) hubList.hidden = true;
      if (results.nextSibling !== showMoreBtn) hub.insertBefore(results, showMoreBtn);
      hub.classList.remove('dn-hub-on');
      clearBtn.hidden = true;
      if (showMoreBtn) showMoreBtn.style.display = '';
    }
    function reset() {
      showingAll = mode === 'full';
      applyFilter('__all__');
    }

    function showHub(el, at) {
      var top = el.getBoundingClientRect().top + window.pageYOffset - (at || 72);  // 72: below the sticky header
      window.scrollTo({ top: top, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    }
    // After a topic is chosen its articles must be on screen, right under the topics.
    function reveal() {
      var fold = tagsDiv.querySelector('.dn-tag-more');
      var head = results.firstChild;
      if (fold && fold.open && !window.matchMedia('(min-width: 768px)').matches) {
        var inside = fold.contains(document.activeElement);
        fold.open = false;
        if (inside) document.getElementById('dn-search-status').focus({ preventScroll: true });
      }
      var top = head.getBoundingClientRect().top;
      if (top >= 72 && top <= window.innerHeight * .6) return;
      // The topics stay in view above the articles when both fit.
      if (top - hub.getBoundingClientRect().top + 72 <= window.innerHeight * .75) showHub(hub);
      else {
        var at = window.innerHeight * .4, chip = document.activeElement;
        // A topic chosen with the keyboard scrolls away: go on from the results, not from there.
        if (tagsDiv.contains(chip) && chip.matches(':focus-visible') && chip.getBoundingClientRect().top - (top - at) < 72) {
          document.getElementById('dn-search-status').focus({ preventScroll: true });
        }
        showHub(head, at);
      }
    }

    function setActive(tag) {
      var chips = tagsDiv.querySelectorAll('.dn-tag-chip');
      for (var i = 0; i < chips.length; i++) {
        chips[i].classList.toggle('active', chips[i].dataset.tag === tag);
      }
    }
    function setStatus(zh, en) {
      var status = document.getElementById('dn-search-status');
      status.setAttribute('data-zh', zh);
      status.setAttribute('data-en', en);
      status.textContent = document.documentElement.lang.startsWith('en') ? en : zh;
    }

    function showBySlugs(slugs) {
      var focused = document.activeElement;
      var focusedCard = focused && focused.closest && focused.closest('.article-list-item');
      // Keep visual, keyboard and screen-reader order identical. Restore the
      // original catalog order when a topic filter replaces a ranked search.
      var order = slugs || [];
      var parents = new Set(allCards.map(function (card) { return card.parentNode; }));
      parents.forEach(function (parent) {
        allCards.filter(function (card) { return card.parentNode === parent; }).sort(function (a, b) {
          function rank(card) {
            var match = (card.getAttribute('href') || '').match(/\/blog\/([a-z0-9-]+)/);
            var index = match ? order.indexOf(match[1]) : -1;
            return slugs && index !== -1 ? index : order.length + allCards.indexOf(card);
          }
          return rank(a) - rank(b);
        }).forEach(function (card) { parent.appendChild(card); });
      });
      var shown = 0;
      for (var i = 0; i < allCards.length; i++) {
        var href = allCards[i].getAttribute('href') || '';
        var m = href.match(/\/blog\/([a-z0-9-]+)/);
        var slug = m ? m[1] : '';
        var match = slugs === null ? true : slugs.indexOf(slug) !== -1;
        allCards[i].style.display = match ? 'flex' : 'none';
        if (match) shown++;
      }
      // Reparenting cards drops native focus; retain it only on a still-visible card.
      if (focusedCard && allCards.indexOf(focusedCard) !== -1 && focused.isConnected && document.activeElement === document.body && focused.getClientRects().length) focused.focus({ preventScroll: true });
      return shown;
    }

    // Topic lists read newest first (author request 2026-11-18). Same-day
    // articles keep the later catalog entry first, i.e. the most recently added.
    function newestFirst(slugs) {
      var meta = {};
      (DN.ARTICLES || []).forEach(function (a, i) { meta[a.slug] = { d: a.revised || a.date || '', i: i }; });
      return slugs.slice().sort(function (a, b) {
        var ma = meta[a] || { d: '', i: -1 }, mb = meta[b] || { d: '', i: -1 };
        if (ma.d !== mb.d) return ma.d < mb.d ? 1 : -1;
        return mb.i - ma.i;
      });
    }

    function applyFilter(tag) {
      clearTimeout(searchTimer);
      document.getElementById('dn-search-help').hidden = true;
      setActive(tag);
      var inp = document.getElementById('dn-search-input');
      if (tag !== '__search__') inp.value = '';

      if (tag === '__all__') {
        if (mode === 'homepage' && !showingAll) {
          // Nothing chosen: the page's own latest articles are left as they are.
          closeResults();
          setStatus('', '');
        } else {
          if (mode === 'homepage') openResults(); else closeResults();
          showBySlugs(null);
          // Count visible cards (skipping unpublished, which CSS hides)
          var unpubAll = (DN.unpublishedSlugs && DN.unpublishedSlugs()) || [];
          var totalShown = 0;
          for (var ai = 0; ai < allCards.length; ai++) {
            var hrefA = allCards[ai].getAttribute('href') || '';
            var mSlugA = hrefA.match(/\/blog\/([a-z0-9-]+)/);
            var sA = mSlugA ? mSlugA[1] : '';
            if (sA && unpubAll.indexOf(sA) === -1) totalShown++;
          }
          setStatus(totalShown + ' 篇文章', totalShown + ' article' + (totalShown === 1 ? '' : 's'));
        }
      } else if (tag !== '__search__') {
        openResults();
        showBySlugs(newestFirst(DN.TAG_GROUPS[tag] || []));
        var tagEn = DN.TAG_EN && DN.TAG_EN[tag];
        setStatus(tag + ' 相關文章', tagEn ? 'Articles about ' + tagEn : 'Related articles');
      }
    }

    function search(query) {
      var q = DN.normalizeSearchText(query).slice(0, 120);
      clearTimeout(searchTimer);
      if (!q) { reset(); return; }
      setActive('__search__');
      function again() {
        if (DN.normalizeSearchText(searchInput.value).slice(0, 120) === q) search(searchInput.value);
      }
      if (DN.isHans && DN.isHans() && !window.DNHans && DN.ensureLangBundle) {
        // Search again once the converter is here (see searchArticleCatalog);
        // the language bundle that loads it may still be on its way.
        DN.ensureLangBundle().then(function () { return DN.loadHans(); }).then(function () { if (window.DNHans) again(); }).catch(function () {});
      }
      var matched = DN.searchArticleCatalog(articles, DN.traditionalQuery ? DN.traditionalQuery(q) : q, DN.ARTICLES_DESC).map(function (a) { return a.slug; });
      if (DN.articleWordScore) {
        // Everyday words (羅可坦, 白癜風) put their article first, as in the header search.
        var scores = {}, named = articles.filter(function (a) {
          return !a.unpublished && (scores[a.slug] = DN.articleWordScore(a.slug, q)) > 0;
        }).map(function (a) { return a.slug; }).sort(function (a, b) { return scores[b] - scores[a]; });
        matched = named.concat(matched.filter(function (slug) { return named.indexOf(slug) < 0; }));
      } else if (DN.loadSearch) {
        // Only once the words are there: an older bundle without them would search for ever.
        DN.loadSearch().then(function () { if (DN.articleWordScore) again(); }, function () {});
      }
      openResults(true);
      var shown = showBySlugs(matched);
      setStatus('找到 ' + shown + ' 篇文章', shown + ' result' + (shown === 1 ? '' : 's'));
      // A symptom query says what it found; an empty result says what to try (the topics stand right below).
      var help = document.getElementById('dn-search-help'), note = DN.searchNote ? DN.searchNote(q) : '';
      var hint = shown ? '' : document.documentElement.lang.startsWith('en') ? 'Try fewer words, or pick a topic below.' : '試試較短的詞，或從下面的主題挑選。';
      help.textContent = note || (DN.koText && DN.koText(hint)) || hint;
      help.hidden = !help.textContent;
      // Record one settled query, without sending free-form health information.
      searchTimer = setTimeout(function () {
        if (q === lastTrackedQuery || typeof gtag !== 'function') return;
        lastTrackedQuery = q;
        try { gtag('event', 'site_search', { results_count: shown, search_surface: 'article_hub' }); } catch (err) {}
      }, 700);
    }
    var searchInput = document.getElementById('dn-search-input');
    if (document.documentElement.lang.startsWith('en')) {
      searchInput.placeholder = 'Search symptoms, conditions or medicines…';
      searchInput.setAttribute('aria-label', 'Search articles');
    }
    // The everyday words arrive while the reader is still typing.
    searchInput.addEventListener('focus', function () { if (DN.loadSearch) DN.loadSearch().catch(function () {}); }, { once: true });
    searchInput.addEventListener('input', function (e) {
      if (!e.isComposing) search(e.target.value);
    });
    searchInput.addEventListener('compositionstart', function () { clearTimeout(searchTimer); });
    searchInput.addEventListener('compositionend', function () { search(searchInput.value); });

    if (mode === 'homepage') {
      showMoreBtn = document.createElement('a');
      showMoreBtn.href = document.documentElement.lang.startsWith('en') ? '/en/blog' : '/blog';
      showMoreBtn.className = 'dn-show-more';
      showMoreBtn.textContent = '瀏覽全部文章 →';
      hub.appendChild(showMoreMakeAccessibility(showMoreBtn));
    }

    // 2026-05-17 — On /blog/ (mode='full'), sort existing cards by
    // DN.ARTICLES date desc AND inject minimal cards for any published
    // article that isn't in the static HTML yet. Fixes:
    //   (a) Random order ("文章排序依據要用更新日期")
    //   (b) /blog/ static HTML missed psoriasis-biologic-monitoring,
    //       dupilumab-long-term-maintenance, perioral-dermatitis-guide,
    //       toenail-mechanical-disorders, dermatologic-oral-examination
    //       (newest 5 were written after this listing was last hand-edited)
    if (mode === 'full') {
      try { sortAndCompleteFullList(); } catch (e) { /* ignore */ }
      allCards = Array.prototype.slice.call(document.querySelectorAll(HUB_CARD_SELECTOR));
    }

    applyFilter('__all__');
    try { DN.markNewArticles(); } catch (e) { /* ignore */ }
  };

  // Accessibility passthrough — kept inline so the click handler binding
  // above stays a one-liner. Returns the same element.
  function showMoreMakeAccessibility(btn) {
    btn.setAttribute('data-zh', '瀏覽全部文章 →');
    btn.setAttribute('data-en', 'Browse all articles →');
    btn.setAttribute('data-zh-aria-label', '瀏覽全部文章');
    btn.setAttribute('data-en-aria-label', 'Browse all articles');
    btn.setAttribute('aria-label', document.documentElement.lang.startsWith('en') ? 'Browse all articles' : '瀏覽全部文章');
    return btn;
  }

  // For /blog/ index: reorder existing .article-list-item cards by date
  // (newest first) and inject minimal cards for slugs in DN.ARTICLES that
  // have no static markup yet.
  function sortAndCompleteFullList() {
    var listEl = document.getElementById('dn-article-list')
      || document.querySelector('.article-list');
    if (!listEl) return;
    // Trusted SSG already emitted the complete approved order, including cards
    // in the homepage template. Do not replace it with a runtime date sort.
    if (listEl.getAttribute('data-dn-settings-order') === 'custom') return;
    var articles = (DN.ARTICLES || []).slice().filter(function (a) {
      return !a.unpublished;
    });
    if (articles.length === 0) return;
    var dateBySlug = {};
    // A rewritten article keeps its first-publication date (feeds, JSON-LD) and lists by its
    // revision date, so a substantially rewritten overview sorts with new work (author request 2026-11-19).
    articles.forEach(function (a) { dateBySlug[a.slug] = a.revised || a.date || '1970-01-01'; });

    // Gather existing cards by slug
    var existing = {};
    var cards = Array.prototype.slice.call(listEl.querySelectorAll('a.article-list-item'));
    cards.forEach(function (c) {
      var m = (c.getAttribute('href') || '').match(/\/blog\/([a-z0-9-]+)/);
      if (m) existing[m[1]] = c;
    });

    // Build minimal card for any article missing from DOM
    var generic_svg = '<svg viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" width="40" height="40" fill="none">'
      + '<rect x="6" y="6" width="28" height="28" rx="6" fill="#f5f2ec" stroke="#46607a" stroke-width="1.4"/>'
      + '<line x1="11" y1="14" x2="29" y2="14" stroke="#46607a" stroke-width="1.4" stroke-linecap="round"/>'
      + '<line x1="11" y1="20" x2="29" y2="20" stroke="#46607a" stroke-width="1.4" stroke-linecap="round"/>'
      + '<line x1="11" y1="26" x2="22" y2="26" stroke="#46607a" stroke-width="1.4" stroke-linecap="round"/>'
      + '</svg>';
    // Same names and chip classes as _sync_hub_catalog.py CATEGORY_CHIPS.
    var catLabelZh = { rx: '處方用藥', myth: '迷思澄清', product: '產品介紹', research: '最新研究', note: '學習筆記' };
    var catLabelEn = { rx: 'Prescription', myth: 'Myth-busting', product: 'Products', research: 'Latest Research', note: 'Study notes' };
    var catChipClass = { rx: 'cat-rx', myth: 'cat-myth', product: 'cat-product', research: 'cat-rx', note: 'cat-rx' };
    articles.forEach(function (a) {
      if (existing[a.slug]) return;
      var card = document.createElement('a');
      card.href = '/blog/' + a.slug;
      card.className = 'article-list-item';
      card.dataset.cat = a.cat || 'note';
      if (a.tag_en) card.dataset.tagEn = a.tag_en;
      var clz = catLabelZh[a.cat || 'note'] || '文章';
      var cle = catLabelEn[a.cat || 'note'] || 'Article';
      // CODE_REVIEW — descriptions live in DN.ARTICLES_DESC (defined at
      // the bottom of THIS file via build-side _normalize_articles_desc.py)
      // instead of DN.ARTICLES to avoid bloating the shared runtime.
      // Cards on /blog/ + homepage need desc; article pages don't.
      var descRec = (DN.ARTICLES_DESC && DN.ARTICLES_DESC[a.slug]) || {};
      var descZh = descRec.desc || '';
      var descEn = descRec.desc_en || descRec.desc || '';
      var cat = escapeHtml(a.cat || 'note');
      var tagZh = escapeHtml(a.tag || '');
      var tagEn = escapeHtml(a.tag_en || a.tag || '');
      var titleZh = escapeHtml(a.title || '');
      var titleEn = escapeHtml(a.title_en || a.title || '');
      var date = escapeHtml(a.revised || a.date || '');
      var catZh = escapeHtml(clz);
      var catEn = escapeHtml(cle);
      descZh = escapeHtml(descZh);
      descEn = escapeHtml(descEn);
      card.innerHTML =
        '<div class="al-icon cat-' + cat + '">' + generic_svg + '</div>' +
        '<div class="al-body"><div class="al-meta">' +
          '<span class="chip ' + (catChipClass[a.cat || 'note'] || 'cat-rx') + '" data-dn-text-only data-zh="' + catZh + '" data-en="' + catEn + '">' + catZh + '</span>' +
          (tagZh ? '<span class="chip tag" data-dn-text-only data-zh="' + tagZh + '" data-en="' + tagEn + '">' + tagZh + '</span>' : '') +
          '<time>' + date + '</time>' +
        '</div>' +
        '<h2 data-dn-text-only data-zh="' + titleZh + '" data-en="' + titleEn + '">' + titleZh + '</h2>' +
        (descZh ? '<p data-dn-text-only data-zh="' + descZh + '" data-en="' + descEn + '">' + descZh + '</p>' : '') +
        '</div><div class="al-arrow">→</div>';
      listEl.appendChild(card);
      existing[a.slug] = card;
    });

    // Sort: descending by date (newest first), tie-break by slug for stability
    var ordered = Array.prototype.slice.call(listEl.querySelectorAll('a.article-list-item'))
      .sort(function (a, b) {
        var sa = (a.getAttribute('href') || '').match(/\/blog\/([a-z0-9-]+)/);
        var sb = (b.getAttribute('href') || '').match(/\/blog\/([a-z0-9-]+)/);
        var da = sa ? (dateBySlug[sa[1]] || '0000-00-00') : '0000-00-00';
        var db = sb ? (dateBySlug[sb[1]] || '0000-00-00') : '0000-00-00';
        if (da !== db) return db < da ? -1 : 1;
        return (sa ? sa[1] : '') < (sb ? sb[1] : '') ? -1 : 1;
      });
    var focused = document.activeElement;
    var preserveFocus = focused && listEl.contains(focused);
    ordered.forEach(function (c) { listEl.appendChild(c); }); // re-append = move to end in new order
    // The bundle may arrive after a keyboard reader has already focused a card.
    if (preserveFocus && focused.isConnected && document.activeElement === document.body && focused.getClientRects().length) focused.focus({ preventScroll: true });
  }

// dn-articles-desc:start
  DN.ARTICLES_DESC = {
    'acne-overview': {desc:'痘痘（痤瘡）為什麼會長、怎麼分級、該擦什麼藥、什麼時候需要口服藥或口服 A 酸？依臺灣皮膚科醫學會 2024 痤瘡治療共識與 AAD 2024 指引，整理外用藥、抗生素、荷爾蒙治療、口服 A 酸注意事項、痘疤、飲食迷思與健保規定。',desc_en:'Causes, grading, creams and tablets, isotretinoin safety, scars and dark marks, diet myths and daily care for acne in one guide.'},
    'acne-scar-treatment': {desc:'痘疤完整治療指引：冰鑿 / 廂車 / 滾動凹疤怎麼分？紅疤、黑色素沉著、肥厚疤、蟹足腫如何處理？4 種凹疤治療對照表 + 飛梭雷射 / TCA CROSS / 皮下分離選擇邏輯。',desc_en:'Acne can be treated, but acne scars are the trickiest. The key is to identify the scar type first — ice-pick, boxcar, rolling, hypertrophic, post-inflammatory...'},
    'actinic-keratosis-scc': {desc:'Actinic keratosis（AK）中文是日光性角化症，屬皮膚癌前病變；波文氏症（Bowen disease）則是原位鱗狀細胞癌。整理兩者怎麼診斷、什麼時候要切片、治療選擇與術後追蹤。',desc_en:'Actinic keratosis (AK) is caused by long-term UV damage; precancerous skin lesion Bowen disease is cutaneous SCC in situ cutaneous squamous cell carcinoma (cSCC) is a...'},
    'ai-dermatology-roles': {desc:'2026 三篇 JAAD 研究綜合：Kremer 眼動追蹤（DEXI 熱圖 r=0.540、5/20 顆黑色素瘤誤判）、Mahajan 多模態 LLM 看 12 種發炎性皮膚病（GPT-5 46.2%、深膚色準確率掉 13 個百分點）、Cao 數位轉錄秘書。AI 在皮膚科的三條前線與限制。',desc_en:'Resident-level research review integrating 2026 JAAD Reviews and the JAAD eye-tracking study comparing dermatologist gaze maps with DEXI dermoscopy AI heat maps...'},
    'alopecia-areata': {desc:'圓禿是免疫系統錯誤攻擊毛囊造成的圓形禿斑，俗稱鬼剃頭。整理分類、SALT 嚴重度評估、病灶內注射與外用治療、重度圓禿的 JAK 抑制劑，以及共病風險。',desc_en:'Alopecia areata (AA) is an autoimmune-driven hair loss. Lifetime risk in Taiwan is ~1.7-2.1%, and 85.5% of patients develop disease before age 40. Mild cases can...'},
    'atopic-dermatitis-child-growth': {desc:'嚴重異位性皮膚炎的孩子身高會落後嗎？2026 年 JAAD 一篇 dupilumab 兒童試驗事後分析發現，病情控制後，部分身高偏矮的孩子生長有往上追的跡象。本文說明研究數字與限制，以及家長如何記錄身高、顧好睡眠、避免不必要的忌口。',desc_en:'Can severe eczema slow a child’s growth? A 2026 JAAD post hoc dupilumab analysis: what it shows, its limits, and how to monitor height and sleep.'},
    'atopic-dermatitis-overview': {desc:'異位性皮膚炎是皮膚屏障受損加上免疫發炎造成的慢性、反覆發作的癢疹。依臺灣皮膚科醫學會共識與最新國際指引，整理各年齡症狀、診斷與過敏檢查、外用類固醇與非類固醇藥膏、生物製劑與 JAK 抑制劑、洗澡保濕、飲食、兒童與孕期用藥，以及健保給付條件。',desc_en:'Atopic dermatitis explained: symptoms, diagnosis, topical and systemic treatment, daily care, food, children, pregnancy and Taiwan NHI rules in one guide.'},
    'bimekizumab-hidradenitis-suppurativa': {desc:'化膿性汗腺炎（HS）新生物製劑 bimekizumab 同時抑制 IL-17A 與 IL-17F。2026 BJD 評讀 BE-HEARD I/II 三期試驗：第 16 週約半數達 HiSCR 50、DLQI 與疼痛改善；但安慰劑反應高達 31%、candida 感染常見、長期續用率下降。含台灣定位。',desc_en:'Bimekizumab is a newer biologic that inhibits both IL-17A and IL-17F. A 2026 British Journal of Dermatology critically appraised topic (McCarthy & Ring) reviews its...'},
    'biologics-overview': {desc:'皮膚科生物製劑 + 小分子標靶藥完整總覽：Dupilumab、Secukinumab、Guselkumab、Risankizumab、Adalimumab、JAK 抑制劑等 — 機轉、適應症、施打頻率、健保給付條件、副作用、必要篩檢一次看完。',desc_en:'Over the past decade, the biggest revolution in dermatology has been the arrival of biologics and small-molecule targeted therapies. From psoriasis, atopic...'},
    'bullous-pemphigoid': {desc:'類天疱瘡是長輩常見的自體免疫水疱病：先癢、再起紅疹，最後長出緊繃的大水泡，也有人一開始不起水泡。從原因、哪些藥物可能誘發、切片與抽血怎麼確診，到外用與口服類固醇、doxycycline、生物製劑的治療與居家傷口照顧，由淺到深完整整理。',desc_en:'Bullous pemphigoid is a common autoimmune blistering disease of older adults. Causes, drug triggers, diagnosis, treatment options and blister care, from basics to...'},
    'contact-dermatitis': {desc:'接觸性皮膚炎分過敏型(ACD)與刺激型(ICD)兩大類：常見過敏原(鎳、香料、防腐劑、染髮劑)、Patch Test 判讀、避開過敏原、外用類固醇 / TCI、光療。整理 BAD 2017 指引。',desc_en:'Contact dermatitis is redness, itching, and scaling caused by skin contact with an external substance. It has two major types: allergic contact dermatitis (ACD), in...'},
    'cutaneous-t-cell-lymphoma': {desc:'Mycosis fungoides（MF）中文是蕈狀肉芽腫，約占皮膚 T 細胞淋巴瘤（CTCL）的 60%，早期常被誤認為治不好的濕疹。整理分期、診斷流程、早期與進展期治療。',desc_en:'Cutaneous T-cell lymphoma (CTCL) is a rare non-Hodgkin lymphoma arising from malignant T cells in the skin. About 60% are mycosis fungoides (MF); the remainder are...'},
    'dermatologic-oral-examination': {desc:'嘴破超過兩週沒好、嘴唇白色蕾絲狀紋路、牙齦反覆剝離流血，可能是皮膚科問題。整理口腔扁平苔癬、口腔白斑、類天疱瘡等 6 大病灶，以及口腔切片怎麼做、會不會痛。',desc_en:'An ulcer not healing in 2 weeks, white lacy oral patches, or peeling gums often belong to dermatology, not dentistry. Patient-friendly guide to 6 oral mucosal...'},
    'dermatology-faq': {desc:'皮膚科 25 個民眾最常見問題一次解答：A 酸為什麼晚上擦？類固醇能擦多久？保養品順序？痘痘可以擠嗎？防曬要卸妝嗎？孕婦可以擦什麼？健保 vs 自費？陳翊嘉醫師整理。',desc_en:'A curated collection of the 25 most-searched dermatology questions on PTT, Dcard, and Google. Grouped into 5 categories: medication use, skincare combinations, acne...'},
    'dupilumab-long-term-maintenance': {desc:'杜避炎要打多久沒有單一答案。一項 79 人、追蹤 52 週的研究中，持續每兩週施打者平均無復發天數最長；想停藥或減量前請先和醫師討論。整理研究數字、限制與健保規定。',desc_en:'When is reducing or stopping dupilumab discussed? Review maintenance and relapse research, its limitations, and questions to discuss with your doctor.'},
    'epidermoid-cyst': {desc:'粉瘤英文是 epidermoid cyst（表皮囊腫），是有完整囊袋的皮下腫塊；只擠出內容物、囊袋還在就會復發。整理和痘痘的分別、發炎時的處置、手術切除與健保給付。',desc_en:'An epidermoid cyst is a round, mobile subcutaneous mass often mistaken for a pimple — but the two are fundamentally different. The cyst has a complete wall; without...'},
    'filler-vascular-occlusion': {desc:'打玻尿酸或其他填充物後，皮膚突然發白、出現紫色網狀斑、疼痛加劇，或視力模糊，可能是血管栓塞。本文整理國際共識的警訊時間表、該怎麼立刻行動、玻尿酸酶與超音波導引治療的證據，以及台灣玻尿酸酶專案進口現況。',desc_en:'Sudden blanching, a purple net-like pattern, escalating pain or blurred vision after a filler injection can signal vascular occlusion. Warning signs, what to do at...'},
    'hairloss-myths': {desc:'一天掉幾根算正常？染髮會掉髮？戴帽悶了會禿？雄性禿吃中藥就好？Minoxidil 副作用很多？圓禿是壓力造成的？植髮一次解決？7 個民眾最常誤會的落髮觀念，陳翊嘉醫師（皮膚科）整理，附口服+外用治療階梯與植髮指南。',desc_en:'Hair loss is a worry shared by both men and women. New ”hair tonics”, ”follicle serums” appear every month — but only a handful are evidence-based . This article...'},
    'hand-eczema-overview': {desc:'手部濕疹（富貴手、主婦濕疹）與汗皰疹是什麼？為什麼一直復發？依 2022 歐洲手部濕疹指引與國內外文獻，整理成因與職業風險、臺灣過敏原資料、何時做貼膚試驗、洗手與手套怎麼用、外用類固醇到新藥，以及臺灣藥證與健保現況。',desc_en:'Hand eczema and pompholyx: causes, job risks, Taiwanese data, patch testing, washing and gloves, treatments and new drugs, and Taiwan licence and NHI status.'},
    'herpes-zoster-overview': {desc:'帶狀疱疹（皮蛇）是什麼？會不會傳染、繞一圈會怎樣？依德國 S2k 指引、臺灣學會疫苗建議與臺灣健保資料，整理症狀時間軸、急診警訊、72 小時抗病毒藥與健保條件、疱疹後神經痛、照護、懷孕與長輩、Shingrix 疫苗和常見迷思。',desc_en:'Symptoms, red flags, antivirals and NHI rules, nerve pain, contagion, vaccination and myths about shingles in one page.'},
    'hidradenitis-suppurativa': {desc:'Hidradenitis suppurativa（HS）中文是化膿性汗腺炎：腋下、鼠蹊、臀部反覆長膿瘡的慢性毛囊發炎，和衛生習慣無關。整理 Hurley 分期、常見誤診、治療階梯、手術與健保給付。',desc_en:'Hidradenitis suppurativa (HS, also called acne inversa) is a chronic, relapsing inflammatory follicular disease occurring in friction-prone fold areas (axillae...'},
    'iud-hair-loss': {desc:'擔心裝荷爾蒙避孕器會掉頭髮？2026 年 JAAD 一項約 2.9 萬對配對病人的病歷資料庫研究發現，荷爾蒙環使用者被診斷落髮的比例沒有比銅環高（0.9% 對 1.1%），但差距很小。本文說明研究限制、其他常見掉髮原因，以及發現掉髮時該怎麼做。',desc_en:'A 2026 JAAD study of about 29,000 matched pairs found no excess hair loss diagnoses with hormonal vs copper IUDs. What it means, its limits, other causes.'},
    'jaki-switching-alopecia-areata': {desc:'重度圓禿第一種 JAK 抑制劑沒效，換第二種值得嗎？2026 JAAD 6 中心 108 人回溯研究：換第二種 48.8% 達 SALT≤20、換第三種 52.4%。第一種有反應是最強預測因子（OR 3.33）。整理換藥路徑、安全性與台灣品名。',desc_en:'When the first JAK inhibitor fails in severe alopecia areata, does switching help? June-2026 JAAD multicenter retrospective (Martin et al., 6 US clinics, n=108)...'},
    'laser-dermatology': {desc:'不同雷射波長對應不同目標：黑色素、血紅素或水。用表格整理 532、595、755、1064、1550、2940、10600 nm 等 12 種波長對斑、痘疤、刺青、血管病灶的建議等級，依 2022 德國 S2k 指引。',desc_en:'Lasers are not the more expensive or newer the better — different wavelengths target different chromophores (pigment, hemoglobin, water), and picking the wrong one...'},
    'melasma-myths': {desc:'肝斑(melasma)是亞洲女性最常見的色素困擾。雷射打一次就消？三合一藥膏越濃越好？停藥反黑？男生不會長？懷孕生完會自己消？7 個最常誤會的肝斑觀念 + 治療階梯。',desc_en:'Melasma is the most common pigmentary concern in Asian women. The questions most often heard in clinic are — ”Is this melasma?”, ”Will one laser session clear it?”...'},
    'mpox-care': {desc:'M 痘（猴痘，Mpox）皮膚照護衛教：整理傳染途徑、皮疹變化、居家傷口照護、何時就醫、隔離注意事項、疫苗與皮膚科常見問題，協助患者與照護者降低傳播、搔抓感染與併發症風險，並掌握需要醫療評估的警訊與追蹤重點流程。',desc_en:'Mpox virus infection causes lymphadenopathy, fever, headache, myalgia, and a skin rash. Most patients recover within weeks on their own. While there is no specific...'},
    'nail-psoriasis-topical-intralesional': {desc:'指甲乾癬擦藥沒效要打針嗎？2026 JAAD 編輯評論整理指甲乾癬的局部與病灶內治療：維生素 D 藥膏、局部 methotrexate + CO2 雷射輔助穿透、病灶內 MTX/類固醇注射，含甲基質麻醉技巧與台灣健保自費實況。',desc_en:'Nail psoriasis is hard to treat because creams cannot cross the thick nail plate and the matrix sits deep. A June-2026 JAAD Letter from the Editor (Elston) reviews...'},
    'nhi-derm-drugs': {desc:'台灣健保皮膚科常用藥物完整規範 — 口服 A 酸、Dupilumab、Adalimumab、Omalizumab、JAK 抑制劑、IL-17 / IL-23 生物製劑、Tacrolimus、MTX、Cyclosporine 給付條件、PASS 流程一次查清楚。',desc_en:'A complete reference of Taiwan NHI rules for commonly prescribed dermatology drugs. Each entry lists: indication, ICD-10 code, NHI coverage criteria, dose, course...'},
    'pemphigoid-elderly-eczema': {desc:'長輩全身癢、紅疹擦藥好幾個月都不好，不一定只是濕疹。類天疱瘡是老年人常見的自體免疫皮膚病，有些人完全不起水泡。整理 2026 年 JAAD 研究找出的警訊：病程長、範圍大、合併神經疾病，以及切片、免疫螢光與抽血如何確診。',desc_en:'An older adult’s itchy rash that lasts for months is not always eczema. Pemphigoid can occur without blisters; a 2026 JAAD study shows the warning signs.'},
    'perioral-dermatitis-guide': {desc:'口周皮膚炎是嘴巴、鼻翼、眼睛周圍成群的小紅疹，常刺痛、灼熱，沒有粉刺；擦類固醇常先好後壞。整理成因、和痘痘酒糟的分別、停用類固醇的反彈、外用與口服治療、兒童注意事項。',desc_en:'Small red bumps around the mouth, nose or eyes that flare after steroid creams? Triggers, look-alikes, steroid withdrawal, treatment, children and skin care.'},
    'photodynamic-therapy-overview': {desc:'Photodynamic therapy（PDT）中文是光動力治療：先塗光敏劑，再用紅光或藍光照射，破壞異常細胞。整理 ALA 與 MAL 差別、和雷射的不同、12 個適應症的證據、疼痛處理與術後照顧。',desc_en:'In June 2026, the Journal of the American Academy of Dermatology published two CME Reviews on photodynamic therapy (PDT): Part I covers mechanism and photosensitizers...'},
    'prurigo-nodularis': {desc:'Prurigo nodularis（PN）中文是結節性癢疹：慢性、非常癢的硬結節，多因反覆「癢、抓」而成。整理診斷標準、嚴重度評估、共病篩檢與治療階梯，包含 dupilumab、nemolizumab。',desc_en:'Prurigo nodularis (PN) is called 結節性癢疹 in Chinese. Read about its definition, itch and nodules, diagnostic assessment, treatment options and references.'},
    'psoriasis-biologic-monitoring': {desc:'打乾癬生物製劑要不要每年抽血？2026 JAAD 系統性回顧用 USPSTF 評級重新看：TNF-α 仍需結核 + B 肝；IL-17 問口腔念珠菌 + 腸道症狀；IL-23 大多不必。整合台灣健保落差。',desc_en:'This systematic review (Duong JQ et al, JAAD 2026;94:1438-46; published online January 2026, in print May 2026) applies USPSTF A/B/C/D/I evidence grades to the...'},
    'psoriasis-overview': {desc:'乾癬是免疫引起的慢性發炎性皮膚病，不是黴菌、也不會傳染。依臺灣皮膚科醫學會 2024 共識與最新國際指引，整理各型乾癬的樣子、嚴重度與治療目標、外用藥、照光、口服藥與生物製劑、關節炎與心血管共病、懷孕與兒童用藥、生活照護，以及健保給付條件。',desc_en:'Psoriasis is an immune skin disease, not a fungus and not contagious: types, severity, creams to biologics, arthritis, pregnancy and Taiwan NHI rules.'},
    'refractory-atopic-dermatitis-workup': {desc:'成人「異位性皮膚炎」照規矩治療仍不見好轉，可能是診斷不對，或合併了接觸過敏（包括對藥膏成分過敏）、疥瘡、黴菌感染，少數甚至是皮膚 T 細胞淋巴瘤。整理 2026 年美國皮膚科醫學會指引：貼膚試驗、刮屑與切片各查什麼。',desc_en:'Adult eczema not improving despite proper treatment? It may be contact allergy, scabies, tinea or, rarely, lymphoma. What the 2026 AAD guideline advises.'},
    'rosacea-myths': {desc:'玫瑰痤瘡（酒糟）會自己好嗎？要用類固醇嗎？整理 BAD 2021 + TDA 2022 共識：表現型分類、Demodex 角色、外用 Ivermectin / Metronidazole / Azelaic acid、口服低劑量 doxycycline、雷射 6 大迷思。',desc_en:'Rosacea myth-busting: subtype identification, ETR vs PPR vs phymatous vs ocular, treatment ladder (topical metronidazole / ivermectin / brimonidine, oral doxycycline...'},
    'semaglutide-hair-loss': {desc:'2026 JAAD 兩篇 TriNetX 研究：semaglutide / tirzepatide 1 年新發掉髮風險 1.77–1.98 倍、雄性禿 anytime 2.41 倍；但對已有疤痕性禿髮患者反而降低治療需求 30–47%。患者 7 題 FAQ + 機轉雙路徑解析。',desc_en:'In June 2026 the Journal of the American Academy of Dermatology published two large TriNetX cohort studies whose conclusions look contradictory but are in fact...'},
    'skin-biopsy-excision': {desc:'Biopsy 是切片，目的是取組織送病理；excision 是切除，把整顆病灶連同邊緣拿掉。整理 punch、shave、excisional 等切片方式、ABCDE 警訊、術後照顧、拆線時間與健保自費。',desc_en:'Patient-friendly dermatology guide to skin biopsy and tumor excision: indications, technique, post-op wound care, scar care, and follow-up. Integrates AAD biopsy...'},
    'skin-whitening-agents': {desc:'美白淡斑成分大解析：氫醌、傳明酸、杜鵑花酸、維他命 C、菸鹼醯胺、A 酸、麴酸、熊果素 — 每個成分機轉、有效濃度、副作用、孕期能否使用、混搭禁忌、藥用 vs 醫美 vs 保養品差別、痘疤與肝斑適用一次看完。',desc_en:'For brightening, fading post-inflammatory marks, melasma, and sun spots — which ingredients actually work, and which are marketing fluff? This article reviews the...'},
    'spironolactone-dermatology-safety': {desc:'2026 JAAD 兩篇研究：≥45 歲女性吃 spironolactone 整體高血鉀 10.1%、≥65 歲 + 共病 28.1%；但 97.5% 屬輕度、62.5% 不影響處置。合併低劑量 minoxidil 同時起始反而少 64.8% 多毛。含分層監測與台灣自費實況。',desc_en:'Two June-2026 JAAD studies from Mass General Brigham synthesized: Gregoire et al. (n=398) — in women ≥45 on spironolactone for dermatologic indications, overall...'},
    'sunscreen-myths': {desc:'防曬 8 大迷思完整整理：室內陰天要不要擦、防曬係數 SPF 怎麼選、物理與化學防曬差異、補擦時機、敏感肌選擇與常見錯誤觀念，協助建立更穩定的日常防曬習慣，降低曬傷、曬黑與光老化風險，提升防曬執行度。',desc_en:'A dermatologist explains sunscreen myths about indoor light, cloudy days, SPF numbers, UVA and PA ratings, mineral versus chemical filters, acne-prone skin, and melasma.'},
    'targeted-therapy-skin': {desc:'TKI 是酪胺酸激酶抑制劑，肺癌常用的標靶藥，容易引起痘痘樣皮疹、乾皮、甲溝炎與手足皮膚反應。這些副作用可預期、可處理，整理預防方法、分級處置與就醫時機。',desc_en:'Targeted therapy (TKIs, EGFR inhibitors) is mainstay treatment for non-small-cell lung cancer (NSCLC) in Taiwan but commonly causes skin side effects — papulopustular...'},
    'tinea-myths': {desc:'香港腳是穿不透氣鞋造成的？灰指甲塗藥膏就好？會傳染給家人？熱水泡腳能殺菌？口服抗黴菌藥傷肝？7 個最常誤會的香港腳 / 灰指甲觀念 + 口服外用治療階梯。',desc_en:'Athletes foot (tinea pedis) and nail fungus (onychomycosis) are the most common fungal skin infections in Taiwan, yet many people fail treatment — not because the...'},
    'toenail-mechanical-disorders': {desc:'腳趾甲變黃變厚不一定是灰指甲——9 成趾甲變形其實來自鞋子壓迫與腳型。整理 12 種常見趾甲變形（剝離、嵌甲、Beau’s line、夾擊甲等）、4 種足部結構異常與糖尿病趾甲照護，含台灣健保藥品與商品名。整合 2026 JAAD review。',desc_en:'Over 90% of toenail dystrophy is mechanical, not fungal. Patient-friendly guide to the 12 most common types (onycholysis, subungual heloma, Beau lines, retronychia...'},
    'topical-acids-patient': {desc:'A酸、A醇、杜鵑花酸、果酸與水楊酸有什麼差別？從五大酸類比較、入門方式、搭配問題到使用時的不適，依照你的問題找到對應段落。',desc_en:'Compare retinoids, retinol, azelaic acid, AHA and salicylic acid. Find sections on their differences, getting started, combining products and irritation.'},
    'topical-steroids-guide': {desc:'類固醇藥膏怎麼分強弱？臉 / 身體 / 手腳該用哪一級？指尖單位(FTU)怎麼算？可以擦多久？懷孕能用嗎？7 級類固醇藥膏分類 + 台灣常見品名 + 停藥反彈 + 類固醇恐懼症解析。',desc_en:'Topical corticosteroids are among the most prescribed drugs in dermatology, but topical steroid phobia (TCS phobia) drives many patients to stop early or seek folk...'},
    'urticaria-overview': {desc:'蕁麻疹（風疹塊）和血管性水腫是什麼？急性與慢性怎麼分、會不會是食物過敏、需要抽血驗過敏原嗎？依 2026 國際蕁麻疹指引與臺灣皮膚科醫學會共識，整理抗組織胺怎麼吃、omalizumab 等生物製劑與新藥、誘發性蕁麻疹、急診警訊與健保現況。',desc_en:'Types, triggers and myths, useful and useless tests, antihistamine updosing, biologics and new drugs, inducible urticaria, red flags and daily care.'},
    'vitiligo': {desc:'白斑(Vitiligo)是自體免疫色素脫失疾病、全球盛行率 1-2%。依臺灣皮膚科醫學會 2024 共識整理：分節 vs 非分節型、外用 Ruxolitinib / Tacrolimus、NB-UVB / 308nm Excimer。',desc_en:'Vitiligo is autoimmune-driven depigmentation of the skin. Global prevalence is 1-2%, affecting all ages, sexes, and ethnicities. While not painful or...'},
    'vitiligo-maintenance-clinical': {desc:'非分節型白斑治療成功後仍約三分之一會復發。整理 Shih HY、Ng CY 2026 Br J Dermatol 長庚 809 人世代：手腳病灶、甲狀腺、其他自體免疫是三大預測因子；手腳合併甲狀腺 2.5 倍。',desc_en:'After 6 months of stability following successful repigmentation, about one-third (32.9%) of patients with non-segmental vitiligo experience recurrence/relapse within...'},
    'warts-overview': {desc:'病毒疣會自己好嗎？會不會傳染？依英國與中國指引、考科藍回顧與臺灣學童調查、健保與藥證資料，整理疣的類型、自然病程、水楊酸與冷凍的真實效果、足底疣與雞眼的分辨、警訊、孩童與懷孕、HPV 疫苗和常見迷思。',desc_en:'Types, spread, natural course, what salicylic acid and freezing really achieve, red flags, NHI rules and myths about viral warts.'},
  };
  // dn-articles-desc:end

})();
