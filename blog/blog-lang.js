// Language extras (DECISIONS D-24), loaded by blog-shared.js at page init
// (DN.ensureLangBundle -> DN.langInit): the 简体 option of the language menu,
// the reader's explicit language choice, zh-Hans mirror link rewriting, the
// client-side Simplified view for pages without a mirror (the exam section)
// and the first-visit language suggestion. Kept out of the shared runtime to
// hold it under its 75KB budget (_check_performance_budget.py).
(function () {
  'use strict';
  var DN = window.DN;
  if (!DN) return;
  // zh-Hans mirror pages load this bundle with a plain deferred script right
  // after blog-shared.js (_gen_hans_pages.py): DN.ensureLangBundle() must not
  // add a second copy.
  DN._langLoad = DN._langLoad || Promise.resolve();

  DN.HANS_PREFIX = '/zh-hans';
  // The top notice of every Simplified page (D-24); same text as
  // _gen_hans_pages.py NOTICE (_test_hans_pages.py keeps them equal).
  var HANS_NOTICE = '本页由繁体中文版自动转换，内容依台湾医疗环境与健保规定撰写；药品核准、给付与商品名以当地规定为准。';

  // An explicit choice the reader made with the language menu or the
  // suggestion bar. Only this value drives the automatic zh-Hant <-> zh-Hans
  // switch (the inline #dn-lang-pref script in <head> reads it). Visiting an
  // /en page never writes it.
  DN.LANG_CHOICE_KEY = 'dn_lang_choice';
  DN.getLangChoice = function () {
    try { var v = localStorage.getItem(DN.LANG_CHOICE_KEY); return DN.LANG_KEY[v] ? v : null; } catch (e) { return null; }
  };
  DN.setLangChoice = function (code) {
    if (!DN.LANG_KEY[code]) return;
    try { localStorage.setItem(DN.LANG_CHOICE_KEY, code); } catch (e) { /* ignore */ }
  };
  // The page's declared version for an hreflang value, as a same-site path: rel="alternate", or
  // rel="dn-version" on exam pages, whose translations search engines do not list (D-44).
  DN.alternatePath = function (hreflang) {
    var link = document.querySelector('link[hreflang="' + hreflang + '"]');
    if (!link) return null;
    try {
      var url = new URL(link.href, location.href);
      if (url.host !== location.host && url.host !== 'chendermatologist.com') return null;
      var path = url.pathname;
      if (DN.isLocalStaticHost && DN.isLocalStaticHost() && path !== '/' && !/\.html$/.test(path)) {
        // Directory indexes (/zh-hans, /en/blog, /blog ...) are index.html files.
        path = /^(?:\/(?:zh-hans|en|ko|ja))?(?:\/blog|\/exam)?$/.test(path) ? path + '/index.html' : path + '.html';
      }
      return path;
    } catch (e) { return null; }
  };
  // zh-Hant routes that have a zh-Hans mirror (_hans_routes.py): the public
  // root pages, /blog and /blog/<slug> except unpublished articles, and the
  // board-exam section.
  DN.hansPathFor = function (path) {
    var clean = String(path || '').replace(/\.html$/, '').replace(/\/index$/, '') || '/';
    if (!/^\/(?:(?:about|dashboard|glossary|privacy|support|tools)|(?:blog|exam)(?:\/[a-z0-9-]+)?)?$/.test(clean)) return null;
    var slug = clean.indexOf('/blog/') === 0 ? clean.slice(6) : '';
    if (slug && (DN.ARTICLES || []).some(function (a) { return a.slug === slug && a.unpublished; })) return null;
    var html = /\.html$/.test(path) ? '.html' : '';
    if (clean === '/') return DN.HANS_PREFIX + (html ? '/index.html' : '');
    if ((clean === '/blog' || clean === '/exam') && html) return DN.HANS_PREFIX + clean + '/index.html';
    return DN.HANS_PREFIX + clean + html;
  };
  // A same-site href ("/path?query#hash") on the mirror, or the href itself.
  DN.hansHref = function (href) {
    var cut = href.search(/[?#]/), mapped = DN.hansPathFor(cut < 0 ? href : href.slice(0, cut));
    return mapped ? mapped + (cut < 0 ? '' : href.slice(cut)) : href;
  };
  var hansLoad = null;
  DN.loadHans = function () {
    if (window.DNHans) return Promise.resolve(window.DNHans);
    if (hansLoad) return hansLoad;
    hansLoad = new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = '/assets/hans/hans.bundle.js';
      s.async = true;
      s.onload = function () {
        if (!window.DNHans) { s.onerror(); return; }
        // Mirror pages: convert what page scripts rendered (hans-watch.js) and
        // keep watching, whichever caller loaded the converter first.
        if (DN.isHansMirror()) window.DNHans.watch();
        resolve(window.DNHans);
      };
      s.onerror = function () {
        hansLoad = null;
        s.remove();
        // Without the converter the early recorder would keep every mutation
        // record (and the nodes they reference) for the life of the page.
        // Release it; a later successful load (another caller) still watches
        // from then on.
        if (window.DNHansWatch) window.DNHansWatch.stop();
        reject(new Error('DNHans failed to load'));
      };
      document.head.appendChild(s);
    });
    return hansLoad;
  };
  // Client-side Simplified view for pages without a mirror.
  DN.startHansClient = function () {
    if (DN.isHansMirror() || DN.hansClientActive) return;
    DN.hansClientActive = true;
    document.documentElement.lang = 'zh-Hans';
    syncSelect();
    DN.loadHans().then(function (H) {
      H.start(document.documentElement);
      // Every Simplified page names its source (D-24); the mirrors carry the
      // same notice in their HTML (_gen_hans_pages.py NOTICE).
      if (!document.getElementById('dn-hans-notice')) {
        var notice = document.createElement('div');
        notice.id = 'dn-hans-notice';
        notice.setAttribute('role', 'note');
        notice.setAttribute('translate', 'no');
        notice.style.cssText = 'background:linear-gradient(180deg,#fffbeb,#fef3c7);border-bottom:1px solid #fcd34d;padding:9px 18px;text-align:center;font-size:12px;color:#713f12;line-height:1.6;font-weight:600';
        notice.textContent = HANS_NOTICE;
        var back = document.createElement('a');
        back.id = 'dn-hans-notice-hant';
        back.href = location.pathname + location.search + location.hash;
        back.lang = 'zh-Hant';
        back.textContent = '閱讀繁體中文原文';
        back.style.cssText = 'margin-left:6px;color:#46607a;text-decoration:underline';
        // The same page in zh-Hant: reload it (a link to the current URL
        // would only move to its fragment and keep the converted text).
        // A modified click (new tab or window) keeps its native navigation.
        back.addEventListener('click', function (event) {
          DN.setLangChoice('zh');
          DN.setLang('zh');
          back.href = location.pathname + location.search + location.hash;
          if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          location.reload();
        });
        notice.appendChild(back);
        var main = document.getElementById('main-content') || document.body;
        main.insertBefore(notice, main.firstChild);
      }
      DN.initHansMirror();
      // Page scripts that searched before the converter arrived search again.
      window.dispatchEvent(new Event('dn-hans-ready'));
    }).catch(function () {
      DN.hansClientActive = false;
      document.documentElement.lang = 'zh-Hant-TW';
      syncSelect();
    });
  };
  // On mirror pages: keep runtime-rendered links on the mirror and convert
  // strings that page scripts render from zh-Hant sources.
  var hansLinksBound = false;
  DN.initHansMirror = function () {
    if (!DN.isHans() || hansLinksBound || !document.body) return;
    hansLinksBound = true;
    function fix(a) {
      var href = a.getAttribute('href');
      if (!href || href.charAt(0) !== '/' || href.charAt(1) === '/') return;
      if (href.indexOf(DN.HANS_PREFIX) === 0 || a.id === 'dn-hans-notice-hant') return;
      var mapped = DN.hansHref(href);
      if (mapped !== href) a.setAttribute('href', mapped);
    }
    function scan(root) {
      if (!root || root.nodeType !== 1) return;
      if (root.tagName === 'A') fix(root);
      root.querySelectorAll('a[href^="/"]').forEach(fix);
    }
    scan(document.body);
    new MutationObserver(function (records) {
      records.forEach(function (r) {
        if (r.type === 'attributes') fix(r.target); else r.addedNodes.forEach(scan);
      });
    }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['href']});
    if (!DN.isHansMirror()) return;  // the client view already converts everything
    // The notice's link to the zh-Hant original keeps the reader's place.
    var back = document.getElementById('dn-hans-notice-hant');
    if (back) back.addEventListener('click', function () {
      DN.setLangChoice('zh');
      DN.setLang('zh');
      back.setAttribute('href', back.getAttribute('href').replace(/[?#].*/, '') + location.search + location.hash);
    });
    var idle = window.requestIdleCallback || function (cb) { return setTimeout(cb, 200); };
    // The mirror's own HTML is converted already; loading the converter
    // converts only what page scripts render (DN.loadHans -> watch()).
    idle(function () {
      DN.loadHans().then(function () {
        // Page scripts that searched before the converter arrived search again.
        window.dispatchEvent(new Event('dn-hans-ready'));
      }, function () {});
    });
  };

  // Languages reached only through a page's declared alternates (no page-for-page
  // mirror rule), with their own name for the language menu.
  var OWN_LANG = { ko: '한국어', ja: '日本語' };

  // First-visit language suggestion (DECISIONS D-24). Never redirects: it
  // only offers a switch, and only after the reader interacts with the page,
  // so crawlers rendering the page do not see it. Answering it (switch or
  // stay) records an explicit choice; closing it only hides it.
  DN.preferredLangFromBrowser = function () {
    var list = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ''];
    for (var i = 0; i < list.length; i++) {
      var tag = String(list[i] || '').toLowerCase();
      if (/^zh-(?:hans|cn|sg|my)\b/.test(tag)) return 'hans';
      if (/^zh(?:$|-)/.test(tag)) return 'zh';
      if (/^en(?:$|-)/.test(tag)) return 'en';
      if (/^ko(?:$|-)/.test(tag)) return 'ko';
      if (/^ja(?:$|-)/.test(tag)) return 'ja';
    }
    return null;
  };
  DN.initLangSuggest = function () {
    if (navigator.webdriver) return;
    try {
      if (DN.getLangChoice() || localStorage.getItem('dn_lang_suggest_closed')) return;
    } catch (e) { return; }
    var current = DN.detectLang() !== 'zh' ? DN.detectLang() : (DN.isHans() ? 'hans' : 'zh');
    var want = DN.preferredLangFromBrowser();
    if (!want || want === current) return;
    // Offered whenever the page in the preferred language exists; /en/exam
    // mirrors every exam page.
    var target = null, exam = isExam();
    if (OWN_LANG[want]) {
      // Korean (D-28) and Japanese (D-30) only where this page declares an
      // indexable version in that language.
      target = DN.alternatePath(want);
    } else if (OWN_LANG[current]) {
      // From a Korean or Japanese page: its declared alternates, else the same route.
      target = want === 'en' ? (DN.alternatePath('en') || enPath())
        : (want === 'hans' ? DN.alternatePath('zh-Hans') : null) || zhPath();
    } else if (want === 'hans') {
      target = DN.alternatePath('zh-Hans');
    } else if (want === 'zh') {
      target = DN.alternatePath('zh-Hant') || (exam && current === 'en' ? zhPath() : null);
    } else if (DN.isHansMirror() || DN.alternatePath('zh-Hans') || exam) {
      // The /en mirror covers the same pages as the zh-Hans mirror.
      target = enPath();
    }
    if (!target) return;
    var copy = {
      hans: ['检测到您的浏览器使用简体中文。', '切换到简体中文'],
      zh: ['偵測到您的瀏覽器使用繁體中文。', '切換到繁體中文'],
      en: ['Your browser prefers English. A courtesy English translation of this page is available.', 'Read in English'],
      ko: ['브라우저 언어가 한국어입니다. 이 페이지의 한국어판이 있습니다.', '한국어로 보기'],
      ja: ['ブラウザの言語が日本語に設定されています。このページには日本語版があります。', '日本語で読む']
    }[want];
    // "Stay" keeps the current page language, so it is labelled in it.
    var stayLabel = {zh: '繼續使用繁體中文', hans: '继续使用简体中文', en: 'Stay in English', ko: '한국어로 계속 보기', ja: '日本語のまま読む'}[current];
    var tagFor = {hans: 'zh-Hans', zh: 'zh-Hant', en: 'en', ko: 'ko', ja: 'ja'};
    var shown = false;
    function show() {
      if (shown) return;
      shown = true;
      ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(function (t) { window.removeEventListener(t, show, true); });
      var bar = document.createElement('div');
      bar.id = 'dn-lang-suggest';
      bar.setAttribute('role', 'region');
      bar.setAttribute('aria-label', {en: 'Language suggestion', hans: '语言建议', zh: '語言建議', ko: '언어 제안', ja: '言語の提案'}[want]);
      bar.setAttribute('lang', tagFor[want]);
      // Each label is already in its own script: the zh-Hans converter must
      // not touch it.
      bar.setAttribute('translate', 'no');
      bar.style.cssText = 'position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:80;max-width:640px;margin:0 auto;display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:12px 14px;border-radius:14px;background:var(--bg,#fdfcfa);color:var(--ink,#2d333a);border:1px solid var(--border,#e0dbd1);box-shadow:0 8px 28px rgba(0,0,0,.14);font-size:14px;line-height:1.5';
      var text = document.createElement('span');
      text.style.cssText = 'flex:1 1 220px';
      text.textContent = copy[0];
      function button(label, primary) {
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = label;
        b.style.cssText = 'min-height:40px;padding:8px 14px;border-radius:9999px;font-weight:600;cursor:pointer;border:1px solid ' + (primary ? '#46607a;background:#46607a;color:#fff' : 'var(--border,#e0dbd1);background:transparent;color:inherit');
        return b;
      }
      var go = button(copy[1], true), stay = button(stayLabel, false), close = button('×', false);
      go.setAttribute('lang', tagFor[want]);
      stay.setAttribute('lang', tagFor[current]);
      close.setAttribute('aria-label', {zh: '關閉', hans: '关闭', en: 'Close', ko: '닫기', ja: '閉じる'}[current]);
      close.style.minWidth = '40px';
      go.addEventListener('click', function () {
        DN.setLangChoice(want);
        DN.setLang(want);
        bar.remove();
        location.href = target + location.search + hashFor(want);
      });
      stay.addEventListener('click', function () { DN.setLangChoice(current); bar.remove(); });
      close.addEventListener('click', function () {
        try { localStorage.setItem('dn_lang_suggest_closed', '1'); } catch (e) {}
        bar.remove();
      });
      bar.appendChild(text); bar.appendChild(go); bar.appendChild(stay); bar.appendChild(close);
      document.body.appendChild(bar);
    }
    ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(function (t) { window.addEventListener(t, show, {capture: true, passive: true}); });
  };

  // The 简体 option and the choice-aware part of the language menu. Runs
  // before the menu's own change handler (capture at target) and handles every
  // switch that involves zh-Hans; plain zh <-> en switches fall through to it.
  function select() {
    var toggle = document.getElementById('langToggle');
    return toggle && toggle.tagName === 'SELECT' ? toggle : null;
  }
  function syncSelect() {
    var toggle = select();
    if (toggle) toggle.value = DN.isHans() ? 'hans' : DN.detectLang();
  }
  // The fragment to carry to the page in language `to`. English pages hide
  // the Chinese prose and give their sections -en ids; the banner's map
  // (_gen_en_pages.py) names the matching Chinese id, which the zh-Hant
  // page and its zh-Hans mirror share.
  function hashFor(to) {
    var hash = location.hash, banner = document.getElementById('dn-en-banner-zh');
    if (!hash || to === 'en' || !banner) return hash;
    try {
      var map = JSON.parse(banner.getAttribute('data-dn-zh-fragments') || '{}');
      var id = decodeURIComponent(hash.slice(1));
      if (map && Object.prototype.hasOwnProperty.call(map, id) && typeof map[id] === 'string') return '#' + encodeURIComponent(map[id]);
    } catch (e) { /* keep the fragment */ }
    return hash;
  }
  // The /en page for the current zh-Hant, zh-Hans, Korean or Japanese page.
  function enPath() {
    var p = DN.isHansMirror() ? location.pathname.slice(DN.HANS_PREFIX.length) || '/'
      : location.pathname.replace(/^\/(?:ko|ja)(?=\/|$)/, '') || '/';
    return p === '/' || p === '/index.html' ? '/en' : '/en' + p;
  }
  // The zh-Hant page for an /en, /ko or /ja page; the reader's choice of 简体 then
  // opens it in the Simplified view when it has no mirror (DN.langInit).
  function zhPath() {
    return DN.alternatePath('zh-Hant') || location.pathname.replace(/^\/(?:en|ko|ja)(?=\/|$)/, '') || '/';
  }
  function isExam() { return /^(?:\/(?:en|ko|ja))?\/exam(?:\/|$)/.test(location.pathname); }
  function go(path, lang) { if (path) location.href = path + location.search + hashFor(lang); }
  DN.enhanceLangSelect = function () {
    var toggle = select();
    if (!toggle || toggle.dataset.dnHans) return;
    toggle.dataset.dnHans = '1';
    // Mirror pages ship the menu disabled until this handler is bound.
    toggle.disabled = false;
    // 한국어 (D-28) and 日本語 (D-30): on pages in that language and on pages that
    // declare an indexable version in it; the label is in its own script and language.
    Object.keys(OWN_LANG).forEach(function (code) {
      if ((DN.detectLang() !== code && !DN.alternatePath(code)) || toggle.querySelector('option[value="' + code + '"]')) return;
      var opt = document.createElement('option');
      opt.value = code;
      opt.textContent = OWN_LANG[code];
      opt.setAttribute('lang', code);
      opt.setAttribute('translate', 'no');  // a language's own name is not converted to Simplified
      toggle.appendChild(opt);
    });
    // zh-Hans mirror pages already carry the option (_gen_hans_pages.py).
    if (!toggle.querySelector('option[value="hans"]')) {
      var zhOpt = toggle.querySelector('option[value="zh"]');
      if (zhOpt && zhOpt.textContent === '中文') zhOpt.textContent = '繁體';
      // Keep each label in its own script, also inside the Simplified view.
      if (zhOpt) zhOpt.setAttribute('lang', 'zh-Hant');
      var hansOpt = document.createElement('option');
      hansOpt.value = 'hans';
      hansOpt.textContent = '简体';
      if (zhOpt && zhOpt.nextSibling) toggle.insertBefore(hansOpt, zhOpt.nextSibling); else toggle.appendChild(hansOpt);
    }
    toggle.addEventListener('change', function (event) {
      var lang = toggle.value, mirror = DN.isHansMirror();
      DN.setLangChoice(lang);
      var handled = true;
      if (OWN_LANG[lang]) {
        go(DN.alternatePath(lang), lang);
      } else if (OWN_LANG[DN.detectLang()]) {
        // Leaving a Korean or Japanese page: its declared alternates, else the same route.
        go(lang === 'en' ? DN.alternatePath('en') || enPath()
          : (lang === 'hans' && DN.alternatePath('zh-Hans')) || zhPath(), lang);
      } else if (lang === 'hans') {
        if (!mirror && !DN.hansClientActive) {
          var alt = DN.alternatePath('zh-Hans');
          if (alt) go(alt, 'hans');
          else if (DN.detectLang() !== 'zh') go(zhPath(), 'hans');
          else DN.startHansClient();
        }
      } else if (lang === 'zh' && mirror) {
        go(DN.alternatePath('zh-Hant'), 'zh');
      } else if (lang === 'zh' && DN.hansClientActive) {
        location.reload();
      } else if (lang === 'en' && mirror) {
        go(enPath(), 'en');
      } else {
        handled = false;
      }
      if (handled) { DN.setLang(lang); event.stopImmediatePropagation(); }
    }, true);
    syncSelect();
  };

  // Korean and Japanese labels for the search dialog and the mobile toolbar (D-28, D-30).
  // blog-shared.js builds both in zh/en only to stay within its 75KB budget;
  // this bundle loads on every page, so those pages relabel them here,
  // whichever of the two scripts runs first.
  var PAGE_UI = {
    ko: {
      '搜尋': '검색', '移動': '이동', '開啟': '열기', '關閉': '닫기',
      '搜尋中…': '검색 중…', '找不到符合的內容': '일치하는 내용이 없습니다',
      '首頁': '홈', '關於我': '소개', '快速操作工具列': '빠른 메뉴', '文章': '글', '考試': '시험',
      '回到頂端': '맨 위로', search: '글 · 주제 · 계산기 검색… (Esc로 닫기)'
    },
    ja: {
      '搜尋': '検索', '移動': '移動', '開啟': '開く', '關閉': '閉じる',
      '搜尋中…': '検索中…', '找不到符合的內容': '一致する内容が見つかりません',
      '首頁': 'ホーム', '關於我': 'プロフィール', '快速操作工具列': 'クイックメニュー', '文章': '記事', '考試': '試験',
      '回到頂端': 'ページの先頭へ', search: '記事・テーマ・計算ツールを検索…（Esc で閉じる）'
    }
  };
  var UI = null;
  // The page language's text for an element; dropping data-zh/data-en keeps a later
  // zh/en text pass from writing Chinese back.
  function label(el, text) {
    if (!el || !text) return;
    el.textContent = text;
    el.removeAttribute('data-zh');
    el.removeAttribute('data-en');
  }
  function labelSearch() {
    var dialog = document.getElementById('dn-cmdk-overlay');
    if (!dialog || dialog.getAttribute('data-dn-ui')) return;
    dialog.setAttribute('data-dn-ui', '1');
    dialog.setAttribute('aria-label', UI['搜尋']);
    var input = dialog.querySelector('#dn-cmdk-input');
    if (input) {
      input.setAttribute('aria-label', UI['搜尋']);
      input.setAttribute('placeholder', UI.search);
      input.removeAttribute('data-zh-placeholder');
      input.removeAttribute('data-en-placeholder');
    }
    [].forEach.call(dialog.querySelectorAll('#dn-cmdk-foot span[data-zh], #dn-cmdk-close'), function (el) {
      label(el, UI[el.textContent]);
    });
    // Loading and no-result messages the shared runtime writes in Chinese.
    var results = dialog.querySelector('#dn-cmdk-results');
    function relabelEmpty() {
      var empty = results.querySelector('#dn-cmdk-empty');
      if (empty) label(empty, UI[empty.textContent]);
    }
    if (results && window.MutationObserver) {
      new MutationObserver(relabelEmpty).observe(results, { childList: true });
      relabelEmpty();
    }
  }
  // A site page in the page's language once published, else the Chinese one: exam pages
  // list those routes, site pages ask their runtime (ko-runtime.js / ja-runtime.js).
  function sitePath(route) {
    var main = document.querySelector('main[data-exam-page]');
    if (!main) return (DN.koPath && DN.koPath(route)) || route;
    var base = '/' + DN.detectLang();
    return (' ' + (main.getAttribute('data-site-routes') || '') + ' ').indexOf(' ' + route + ' ') < 0 ? route :
      route === '/' ? base : base + route;
  }
  function labelToolbar() {
    var bar = document.getElementById('dn-sticky-cta');
    if (!bar || bar.getAttribute('data-dn-ui')) return;
    bar.setAttribute('data-dn-ui', '1');
    bar.setAttribute('aria-label', UI['快速操作工具列']);
    // Each entry leads to the page in this language where it is published (D-29, D-30).
    [].forEach.call(bar.querySelectorAll('a[data-cta]'), function (a) {
      var span = a.querySelector('span'), cta = a.getAttribute('data-cta');
      if (cta === 'exam') a.setAttribute('href', '/' + DN.detectLang() + '/exam');
      else if (cta === 'home' || cta === 'latest') a.setAttribute('href', sitePath(cta === 'home' ? '/' : '/blog'));
      label(span, span && UI[span.textContent]);
    });
  }
  // The back-to-top button: its label also goes into data-zh-*, so a
  // later zh/en label pass keeps it.
  function labelTotop() {
    var btn = document.getElementById('dn-totop');
    if (!btn) return;
    ['aria-label', 'title'].forEach(function (attr) {
      btn.setAttribute('data-zh-' + attr, UI['回到頂端']);
      btn.setAttribute(attr, UI['回到頂端']);
    });
  }
  // Runs fn after DN[name] each time it is called (the builders are idempotent).
  function after(name, fn) {
    var original = DN[name];
    if (typeof original !== 'function' || original.dnUI) return;
    var wrapped = function () {
      var result = original.apply(this, arguments);
      fn();
      return result;
    };
    wrapped.dnUI = true;
    DN[name] = wrapped;
  }
  // Phone outline: long articles and exam chapters list their sections once, near
  // the top. The toolbar gets a button that opens the same links in a sheet, and
  // exam chapters a link straight to the questions. It lives in this bundle, which
  // every page loads, because blog-shared.js is at its budget.
  var OUTLINE_UI = {
    zh: ['目錄', '考題', '關閉', '字級', '搜尋'], en: ['Contents', 'Questions', 'Close', 'Text size', 'Search'],
    ko: ['목차', '기출', '닫기', '글자 크기', '검색'], ja: ['目次', '過去問', '閉じる', '文字サイズ', '検索']
  };
  function outlineList() {
    return document.querySelector('#dn-inline-toc ol, .ex-toc-mobile ol');
  }
  function openOutline(words) {
    var sheet = document.getElementById('dn-outline'), source = outlineList();
    if (!source) return;
    if (!sheet) {
      sheet = document.createElement('dialog');
      sheet.id = 'dn-outline';
      sheet.setAttribute('aria-label', words[0]);
      sheet.innerHTML = '<div class="dn-outline-head"><strong></strong><button type="button"></button></div><nav></nav>';
      sheet.querySelector('strong').textContent = words[0];
      sheet.querySelector('button').textContent = words[2];
      sheet.addEventListener('click', function (event) {
        var link = event.target.closest('a[href]');
        if (link || event.target === sheet || event.target.closest('button')) sheet.close();
        if (link && typeof window.gtag === 'function') {
          try { window.gtag('event', 'toc_click', { section_id: link.getAttribute('href').slice(1) }); } catch (e) { /* collector unavailable */ }
        }
      });
      document.body.appendChild(sheet);
    }
    // Copied on every opening: the exam page marks the section being read.
    var nav = sheet.querySelector('nav');
    nav.textContent = '';
    nav.appendChild(source.cloneNode(true));
    sheet.showModal();
    var current = nav.querySelector('[aria-current]');
    if (current) current.scrollIntoView({ block: 'center' });
  }
  // One more entry at the end of the toolbar: a link for a hash, else a button.
  function addToolbarItem(cta, icon, text, action) {
    var bar = document.getElementById('dn-sticky-cta');
    if (!bar || bar.querySelector('[data-cta="' + cta + '"]')) return null;
    var item = document.createElement(typeof action === 'string' ? 'a' : 'button');
    if (typeof action === 'string') item.href = action;
    else { item.type = 'button'; item.addEventListener('click', action); }
    item.setAttribute('data-cta', cta);
    item.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icon + '</svg><span></span>';
    item.lastChild.textContent = text;
    bar.appendChild(item);
    bar.style.gridTemplateColumns = 'repeat(' + bar.children.length + ',minmax(0,1fr))';
    return item;
  }
  function addPageButtons() {
    if (!document.getElementById('dn-sticky-cta')) return;
    var words = OUTLINE_UI[DN.detectLang()] || OUTLINE_UI.zh, source = outlineList();
    var search = document.getElementById('dn-nav-search');
    if (source && source.children.length && typeof HTMLDialogElement === 'function') {
      var button = addToolbarItem('toc', '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>', words[0], function () { openOutline(words); });
      if (button) button.setAttribute('aria-haspopup', 'dialog');
      if (document.getElementById('qs-h')) addToolbarItem('questions', '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 1-1 1.7M12 17h.01"/>', words[1], '#qs-h');
    } else if (search) {
      addToolbarItem('search', '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', words[4], function () { search.click(); });
    }
    DN.addSizeButton();
  }
  // Text size on phones: the reading bundle calls this once its control exists.
  DN.addSizeButton = function () {
    var sizer = document.getElementById('dn-font-sizer');
    if (!sizer || !DN.foldFontSizer) return;
    var words = OUTLINE_UI[DN.detectLang()] || OUTLINE_UI.zh;
    var button = addToolbarItem('size', '<path d="M3 18l5-12 5 12M5 14h6M15 18l3-7 3 7M16 16h4"/>', words[3], function (event) {
      event.stopPropagation();
      DN.foldFontSizer(!sizer.classList.contains('dn-fs-open'));
    });
    if (button) button.setAttribute('aria-expanded', 'false');
  };
  function finishToolbar() {
    if (UI) labelToolbar();
    addPageButtons();
  }
  DN.initPageUI = function () {
    UI = PAGE_UI[DN.detectLang()];
    after('addStickyCTA', finishToolbar);
    finishToolbar();
    if (!UI) return;
    after('initCmdK', labelSearch);
    after('addScrollToTop', labelTotop);
    labelSearch();
    labelTotop();
  };

  DN.langInit = function () {
    DN.initPageUI();
    DN.enhanceLangSelect();
    // A reader who chose 简体 sees pages without a mirror converted in place.
    if (DN.getLangChoice() === 'hans' && !DN.isHansMirror() && DN.detectLang() === 'zh' &&
        !DN.alternatePath('zh-Hans')) DN.startHansClient();
    DN.initHansMirror();
    DN.initLangSuggest();
    DN.langReady = true;
  };
})();
