/* ============================================================
 * ChenDermatologist - shared runtime (zh / en only)
 *   - simple 2-button language toggle (the existing #langToggle in HTML)
 *   - language selection from the rendered URL
 *   - reading progress bar
 *   - scroll-to-top button
 *   - mobile hamburger drawer
 *   - footer year + service worker registration
 *
 * Usage on every page:
 *   <script src="/blog/blog-shared.js" defer></script>
 *   <script>document.addEventListener('DOMContentLoaded',()=>DN.initBlog({}));</script>
 * ============================================================ */
(function () {
  const DN = (window.DN = window.DN || {});
  // The accessible label changes with the page language. Use the stable nav
  // identity first; keep both labels for older headers without that ID.
  const NAV_SEARCH_SELECTOR = 'button#dn-nav-search,button[aria-label="搜尋"],button[aria-label="Search"]';

  DN.LANGS = [
    { code: 'zh', label: '中文',    htmlLang: 'zh-TW' },
    { code: 'en', label: 'English', htmlLang: 'en'    },
    { code: 'hans', label: '简体中文', htmlLang: 'zh-Hans' }
  ];
  DN.LANG_KEY = { 'zh': 'zh', 'en': 'en', 'hans': 'hans' };

  DN.cookieGet = function (name) {
    try {
      const found = document.cookie.split(';').map(c => c.trim()).find(c => c.startsWith(name + '='));
      return found ? decodeURIComponent(found.slice(name.length + 1)) : null;
    } catch (_) {
      // Invalid or inaccessible cookies must not disable the article runtime.
      return null;
    }
  };
  DN.cookieSet = function (name, val, days) {
    const exp = new Date(Date.now() + (days || 365) * 86400e3).toUTCString();
    document.cookie = name + '=' + encodeURIComponent(val) + '; expires=' + exp + '; path=/; SameSite=Lax';
  };

  // URL is the source of truth for which language the user is currently
  // viewing. /en/* paths serve pre-translated mirrors; everything else
  // is ZH. Saved preferences and browser language must not silently replace
  // already-painted ZH content with a partial EN translation. The language
  // toggle navigates to the complete pre-rendered mirror.
  DN.detectLang = function () {
    if (location.pathname.startsWith('/en/') ||
        location.pathname === '/en') return 'en';
    return 'zh';
  };

  DN.setLang = function (code) {
    if (!DN.LANG_KEY[code]) return;
    try { localStorage.setItem('dn_lang', code); } catch (e) { /* ignore */ }
    DN.cookieSet('dn_lang', code);
  };

  // ── zh-Hans (DECISIONS D-24) ──────────────────────────────────────────
  // /zh-hans/** is a build-time Simplified mirror of the zh-Hant pages. The
  // page language code stays 'zh' there (data-zh carries the converted text),
  // so every existing zh/en branch keeps working; DN.isHans() tells the two
  // scripts apart. Pages without a mirror (the exam section) can show a
  // client-side Simplified view instead (assets/hans/hans.bundle.js).
  DN.HANS_PREFIX = '/zh-hans';
  DN.isHansMirror = function () {
    if (typeof location === 'undefined' || typeof location.pathname !== 'string') return false;
    return location.pathname === DN.HANS_PREFIX || location.pathname.indexOf(DN.HANS_PREFIX + '/') === 0;
  };
  DN.hansClientActive = false;
  DN.isHans = function () { return DN.isHansMirror() || DN.hansClientActive; };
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
  // The page's declared alternate for an hreflang value, as a same-site path.
  DN.alternatePath = function (hreflang) {
    if (typeof document === 'undefined' || typeof document.querySelector !== 'function') return null;
    var link = document.querySelector('link[rel="alternate"][hreflang="' + hreflang + '"]');
    if (!link) return null;
    try {
      var url = new URL(link.href, location.href);
      if (url.host !== location.host && url.host !== 'chendermatologist.com') return null;
      var path = url.pathname;
      if (DN.isLocalStaticHost && DN.isLocalStaticHost() && path !== '/' && !/\.html$/.test(path)) {
        path = /^\/(?:zh-hans|en)$/.test(path) ? path + '/index.html' : path + '.html';
      }
      return path;
    } catch (e) { return null; }
  };
  // zh-Hant routes that have a zh-Hans mirror (_hans_routes.py): the public
  // root pages, /blog and /blog/<slug>.
  DN.hansPathFor = function (path) {
    var clean = String(path || '').replace(/\.html$/, '').replace(/\/index$/, '') || '/';
    if (!/^\/(?:(?:about|glossary|privacy|support|tools)|blog(?:\/[a-z0-9-]+)?)?$/.test(clean)) return null;
    var html = /\.html$/.test(path) ? '.html' : '';
    if (clean === '/') return DN.HANS_PREFIX + (html ? '/index.html' : '');
    if (clean === '/blog' && html) return DN.HANS_PREFIX + '/blog/index.html';
    return DN.HANS_PREFIX + clean + html;
  };
  var hansLoad = null;
  DN.loadHans = function () {
    if (window.DNHans) return Promise.resolve(window.DNHans);
    if (hansLoad) return hansLoad;
    hansLoad = new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = '/assets/hans/hans.bundle.js';
      s.async = true;
      s.onload = function () { window.DNHans ? resolve(window.DNHans) : reject(new Error('DNHans missing')); };
      s.onerror = function () { hansLoad = null; reject(new Error('DNHans failed to load')); };
      document.head.appendChild(s);
    });
    return hansLoad;
  };
  // Client-side Simplified view for pages without a mirror.
  DN.startHansClient = function () {
    if (DN.isHansMirror() || DN.hansClientActive) return;
    DN.hansClientActive = true;
    document.documentElement.lang = 'zh-Hans';
    DN.loadHans().then(function (H) { H.start(document.documentElement); DN.initHansMirror(); }).catch(function () {
      DN.hansClientActive = false;
      document.documentElement.lang = 'zh-Hant-TW';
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
      var cut = href.search(/[?#]/), path = cut < 0 ? href : href.slice(0, cut), tail = cut < 0 ? '' : href.slice(cut);
      if (path.indexOf(DN.HANS_PREFIX) === 0 || a.id === 'dn-hans-notice-hant') return;
      var mapped = DN.hansPathFor(path);
      if (mapped) a.setAttribute('href', mapped + tail);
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
    var idle = window.requestIdleCallback || function (cb) { return setTimeout(cb, 200); };
    idle(function () { DN.loadHans().then(function (H) { H.start(document.body); }).catch(function () {}); });
  };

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
    }
    return null;
  };
  DN.initLangSuggest = function () {
    if (navigator.webdriver) return;
    try {
      if (DN.getLangChoice() || localStorage.getItem('dn_lang_suggest_closed')) return;
    } catch (e) { return; }
    var current = DN.detectLang() === 'en' ? 'en' : (DN.isHans() ? 'hans' : 'zh');
    var want = DN.preferredLangFromBrowser();
    if (!want || want === current) return;
    var target = null, client = false;
    if (want === 'hans') {
      target = DN.alternatePath('zh-Hans');
      client = !target && current === 'zh' && /^\/exam(?:\/|$)/.test(location.pathname);
      if (!target && !client) return;
    } else if (want === 'zh') {
      target = DN.alternatePath('zh-Hant');
      if (!target || current === 'en') return;
    } else {
      // English is offered only where an /en mirror exists (same page set as
      // zh-Hans) and never from the zh-Hans mirror's own notice context.
      if (current !== 'zh' || !DN.alternatePath('zh-Hans')) return;
      var p = location.pathname;
      target = p === '/' ? '/en' : '/en' + p;
    }
    var copy = {
      hans: ['检测到您的浏览器使用简体中文。', '切换到简体中文', '继续使用繁體中文'],
      zh: ['偵測到您的瀏覽器使用繁體中文。', '切換到繁體中文', '继续使用简体中文'],
      en: ['Your browser prefers English. A courtesy English translation of this page is available.', 'Read in English', '繼續閱讀中文']
    }[want];
    var shown = false;
    function show() {
      if (shown) return;
      shown = true;
      ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(function (t) { window.removeEventListener(t, show, true); });
      var bar = document.createElement('div');
      bar.id = 'dn-lang-suggest';
      bar.setAttribute('role', 'region');
      bar.setAttribute('aria-label', want === 'en' ? 'Language suggestion' : (want === 'hans' ? '语言建议' : '語言建議'));
      bar.setAttribute('lang', want === 'en' ? 'en' : (want === 'hans' ? 'zh-Hans' : 'zh-Hant'));
      bar.style.cssText = 'position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:80;max-width:640px;margin:0 auto;display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:12px 14px;border-radius:14px;background:var(--bg,#faf7f2);color:var(--ink,#1f2a24);border:1px solid var(--border,#dcd5c8);box-shadow:0 8px 28px rgba(0,0,0,.14);font-size:14px;line-height:1.5';
      var text = document.createElement('span');
      text.style.cssText = 'flex:1 1 220px';
      text.textContent = copy[0];
      function button(label, primary) {
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = label;
        b.style.cssText = 'min-height:40px;padding:8px 14px;border-radius:9999px;font-weight:600;cursor:pointer;border:1px solid ' + (primary ? '#0e7c86;background:#0e7c86;color:#fff' : 'var(--border,#dcd5c8);background:transparent;color:inherit');
        return b;
      }
      var go = button(copy[1], true), stay = button(copy[2], false), close = button('×', false);
      var tagFor = {hans: 'zh-Hans', zh: 'zh-Hant', en: 'en'};
      go.setAttribute('lang', tagFor[want]);
      stay.setAttribute('lang', want === 'en' ? 'zh-Hant' : tagFor[current]);
      close.setAttribute('aria-label', want === 'en' ? 'Close' : '關閉');
      close.style.minWidth = '40px';
      go.addEventListener('click', function () {
        DN.setLangChoice(want);
        DN.setLang(want);
        bar.remove();
        if (client) DN.startHansClient(); else location.href = target + location.search + location.hash;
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

  DN.translate = function (el, lang) {
    const order = lang === 'en' ? ['en', 'zh'] : ['zh', 'en'];
    for (const k of order) if (el.dataset[k] != null) return el.dataset[k];
    return null;
  };

  DN.applyTextOnly = function (lang, root) {
    root = root || document;
    const meta = DN.LANGS.find(function (l) { return l.code === lang; }) || DN.LANGS[0];
    // Repeated enhancement passes must not invalidate an already-correct page language.
    const htmlLang = (lang === 'zh' && DN.isHans && DN.isHans()) ? 'zh-Hans' : meta.htmlLang;
    if (root === document && document.documentElement.lang !== htmlLang) document.documentElement.lang = htmlLang;
    const otherLang = lang === 'en' ? 'zh' : 'en';
    function plain(s) { return String(s || '').replace(/<[^>]+>/g, ''); }
    // Detached enhancements can be translated before insertion. Include an
    // element root itself, while also supporting document/fragment roots.
    function each(selector, callback) {
      if (root.matches && root.matches(selector)) callback(root);
      root.querySelectorAll(selector).forEach(callback);
    }
    each('[data-zh],[data-en]', function (el) {
      const txt = DN.translate(el, lang);
      if (txt == null) return;
      const textOnly = el.hasAttribute('data-dn-text-only');
      const txtPlain = textOnly ? String(txt) : plain(txt);
      const elText = el.textContent;
      // Case A: visible text already matches target language → already correct,
      // skip (preserves inline edits like <b>/<br> the editor added).
      if (elText === txtPlain) return;
      // Case B: visible text matches the OTHER language → genuine language
      // switch. Run the swap.
      const otherSrc = el.dataset[otherLang];
      if (otherSrc != null && elText === (textOnly ? String(otherSrc) : plain(otherSrc))) {
        if (!textOnly && /[<&]/.test(txt) && /<\/?[a-z]/i.test(txt)) el.innerHTML = txt;
        else el.textContent = txt;
        return;
      }
      // Case C: visible text matches NEITHER stored language → element has
      // been customized in admin.html (text changes the editor saved into
      // visible textContent but didn't push back into data-zh / data-en).
      // Trust the customization and don't overwrite. Without this, every
      // page load would silently revert the editor's wording / formatting
      // changes back to the data-zh boilerplate. Fixes 2026-05-14 incident.
      return;
    });
    // Also swap placeholder / aria-label / title attributes when bilingual
    // variants are provided as data-zh-* / data-en-* attrs.
    ['placeholder', 'aria-label', 'title', 'alt'].forEach(function (attr) {
      const sel = '[data-zh-' + attr + '],[data-en-' + attr + ']';
      each(sel, function (el) {
        const order = lang === 'en' ? ['en', 'zh'] : ['zh', 'en'];
        for (const k of order) {
          const v = el.getAttribute('data-' + k + '-' + attr);
          if (v != null) {
            if (el.getAttribute(attr) !== v) el.setAttribute(attr, v);
            return;
          }
        }
      });
    });
  };

  // Key Fact box styling — runs on EVERY page (article + index + homepage).
  // Was previously inside bindArticleHub which only ran when #dn-hub existed
  // (i.e. NOT on individual article pages where Key Fact actually appears).
  // Key-fact styles ship in the shared stylesheet before the first paint.
  DN.injectKeyFactCSS = function () {};

  // Sticky-scroll table wrapper for tall comparison charts (2026-05-10).
  // Keeps the horizontal scrollbar within the viewport (max-height: 78vh)
  // and pins thead so column names stay visible while scrolling vertically
  // inside the table. Used by psoriasis-systemic + atopic-dermatitis-systemic
  // biologics comparison tables.
  // Comparison-table styles ship in the shared stylesheet before initialization.
  DN.injectChartScrollCSS = function () {};





  // 2026-05-24 — Switched from in-place `applyTextOnly()` swap to full
  // navigation between /<path> and /en/<path>. The in-place swap only
  // translated elements with `data-en` attributes (typically 30-70% of
  // article body) which left H2/H3/FAQ/SVG/related-articles in Chinese
  // when viewing the "EN" version. Navigating to the pre-translated
  // /en/ mirror gives 100% English content (the mirror is built by
  // _gen_en_pages.py from the ZH source with full translation pipeline).
  DN.bindLangToggle = function (onChange) {
    const toggle = document.getElementById('langToggle');
    if (!toggle) return;

    function targetUrlFor(lang) {
      const path = location.pathname;
      const isCurrentlyEn = path.startsWith('/en/') || path === '/en';
      const isMirror = DN.isHansMirror();
      if (lang === 'hans') {
        // Pages with a zh-Hans mirror declare it as an hreflang alternate
        // (the /en copies carry the same cluster). Others get the client view.
        if (isMirror || DN.hansClientActive) return null;
        const alt = DN.alternatePath('zh-Hans');
        return alt ? alt + location.search + location.hash : 'client';
      }
      if (lang === 'zh' && isMirror) {
        const alt = DN.alternatePath('zh-Hant');
        return alt ? alt + location.search + location.hash : null;
      }
      if (lang === 'zh' && DN.hansClientActive) return 'reload';
      if (lang === 'en' && !isCurrentlyEn) {
        // Add /en prefix. Handle root '/' specially (→ '/en').
        const zhPath = isMirror ? (path.slice(DN.HANS_PREFIX.length) || '/') : path;
        const newPath = zhPath === '/' || zhPath === '/index.html' ? '/en' : '/en' + zhPath;
        return newPath + location.search + location.hash;
      }
      if (lang === 'zh' && isCurrentlyEn) {
        // Strip /en prefix. '/en' or '/en/' → '/'.
        let newPath = path.replace(/^\/en(?=\/|$)/, '') || '/';
        if (!newPath.startsWith('/')) newPath = '/' + newPath;
        let fragment = location.hash;
        const banner = document.getElementById('dn-en-banner-zh');
        if (banner && fragment) try {
          const fragments = JSON.parse(banner.getAttribute('data-dn-zh-fragments') || '{}');
          const id = decodeURIComponent(fragment.slice(1));
          if (fragments && Object.prototype.hasOwnProperty.call(fragments, id) && typeof fragments[id] === 'string') {
            fragment = '#' + encodeURIComponent(fragments[id]);
          }
        } catch (_) { /* Keep unknown or malformed fragments unchanged. */ }
        return newPath + location.search + fragment;
      }
      return null;  // already on correct lang, no-op
    }

    function switchTo(lang) {
      if (!DN.LANG_KEY[lang]) return;
      DN.setLang(lang);
      DN.setLangChoice(lang);
      const target = targetUrlFor(lang);
      if (target === 'client') {
        DN.startHansClient();
      } else if (target === 'reload') {
        location.reload();
      } else if (target) {
        location.href = target;
      } else if (typeof onChange === 'function') {
        // Same language — call onChange but skip navigation
        onChange(lang);
      }
    }

    // Dropdown form: <select id="langToggle">
    if (toggle.tagName === 'SELECT') {
      // zh-Hans option (D-24): added here so every header, including the
      // generated exam shell, offers it without per-page markup changes.
      if (typeof toggle.querySelector === 'function' && !toggle.querySelector('option[value="hans"]')) {
        const zhOpt = toggle.querySelector('option[value="zh"]');
        if (zhOpt && zhOpt.textContent === '中文') zhOpt.textContent = '繁體';
        // Keep each label in its own script, also inside the Simplified view.
        if (zhOpt) zhOpt.setAttribute('lang', 'zh-Hant');
        const hansOpt = document.createElement('option');
        hansOpt.value = 'hans';
        hansOpt.textContent = '简体';
        if (zhOpt && zhOpt.nextSibling) toggle.insertBefore(hansOpt, zhOpt.nextSibling); else toggle.appendChild(hansOpt);
      }
      // A reader who chose 简体 sees pages without a mirror converted in place.
      if (DN.getLangChoice() === 'hans' && !DN.isHansMirror() && DN.detectLang() === 'zh' &&
          !DN.alternatePath('zh-Hans')) DN.startHansClient();
      toggle.value = DN.isHans() ? 'hans' : DN.detectLang();
      toggle.addEventListener('change', function () {
        switchTo(toggle.value);
      });
      return;
    }
    // Legacy 2-button form
    const buttons = toggle.querySelectorAll('button[data-lang]');
    function syncActive(curLang) {
      buttons.forEach(function (b) { b.classList.toggle('active', b.dataset.lang === curLang); });
    }
    buttons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        switchTo(btn.dataset.lang);
        syncActive(btn.dataset.lang);
      });
    });
    syncActive(DN.detectLang());
  };

  // ─────────────────────────────────────────────────────────────────────
  // Article image enlarger + a11y / perf attrs
  // - Sizes inline images in .prose to fill content width (80%-100%)
  // - Adds loading="lazy" / decoding="async" if missing
  // - Adds wide max for SVG infographics
  // - Adds light box-shadow + rounded corners for visual polish
  // ─────────────────────────────────────────────────────────────────────
  // ─────────────────────────────────────────────────────────────────────
  // Medical SVG diagram library — reusable, evidence-based mechanism diagrams
  // Each diagram is named, auto-keyed to relevant article slugs, and inserted
  // at strategic h2 boundaries inside the article body.
  // Sources noted in comments — based on AAD / DermNet / 2024 guidelines.
  // ─────────────────────────────────────────────────────────────────────
  // Medical diagrams live in blog-diagrams(.min).js and are loaded on demand.
  // Medical diagram injector lives in blog-article-reading(.min).js and loads SVG diagrams on demand.

  // ─────────────────────────────────────────────────────────────────────
  // Magazine cover/feature illustrations — 400x300 SVGs themed per article tag.
  // Used by index.html randomization script to swap .mag-card-cover content
  // so the cover-story / editor-pick illustrations always match the picked
  // article. Cream + teal palette to match magazine layout.
  // ─────────────────────────────────────────────────────────────────────
  // Article hero covers and image lightbox live in blog-article-visuals(.min).js.
  DN.ensureArticleVisualBundle = function () {
    if (DN.injectArticleHero && DN.enhanceArticleImages) return Promise.resolve();
    if (!DN._articleVisualBundleLoading) {
      DN._articleVisualBundleLoading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = '/blog/blog-article-visuals.min.js?v=202612071200';
        s.defer = true;
        s.onload = resolve;
        s.onerror = reject;
        document.head.appendChild(s);
      }).catch(function (err) {
        // CODE_REVIEW — reset on failure so transient network errors
        // (offline blip, slow DNS) don't permanently block the bundle
        // for the rest of the session. Next caller retries cleanly.
        DN._articleVisualBundleLoading = null;
        throw err;
      });
    }
    return DN._articleVisualBundleLoading;
  };

  DN.addReadingProgress = function () {
    if (document.getElementById('dn-progress')) return;
    const bar = document.createElement('div');
    bar.id = 'dn-progress';
    bar.style.cssText = 'position:fixed;top:0;left:0;height:3px;background:linear-gradient(90deg,#14b8a6,#0c5159);z-index:60;width:0;transition:width .12s linear;pointer-events:none';
    document.body.appendChild(bar);
    function update() {
      const h = document.documentElement;
      const max = h.scrollHeight - h.clientHeight;
      bar.style.width = (max > 0 ? (h.scrollTop / max) * 100 : 0) + '%';
    }
    let scheduled = false;
    function scheduleUpdate() {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(function () { scheduled = false; update(); });
    }
    // Batch geometry reads after initialization and once per animation frame,
    // rather than forcing article layout between other startup DOM changes.
    document.addEventListener('scroll', scheduleUpdate, { passive: true });
    window.addEventListener('resize', scheduleUpdate, { passive: true });
    scheduleUpdate();
  };

  DN.addScrollToTop = function () {
    if (document.getElementById('dn-totop')) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'dn-totop';
    btn.setAttribute('data-zh-aria-label', '回到頂端');
    btn.setAttribute('data-en-aria-label', 'Scroll to top');
    btn.setAttribute('data-zh-title', '回到頂端');
    btn.setAttribute('data-en-title', 'Scroll to top');
    DN.applyTextOnly(DN.detectLang(), btn);
    btn.innerHTML = '↑';
    // Position adapts:
    //   - desktop article: font-sizer at bottom:24px (~130px tall) → totop at 182px above
    //   - mobile article: font-sizer pushed to bottom:88px (above sticky-CTA bar 64px)
    //     → totop sits at bottom:240px to clear the font-sizer (88+130+gap)
    //   - mobile non-article: no font-sizer, sticky-CTA at bottom — totop at bottom:88px
    //   - desktop non-article: nothing in the way → totop at bottom:24px
    var hasFontSizer = !!document.querySelector('.prose, #proseZh, .prose-zh');
    var isMobile = (typeof window !== 'undefined') && window.matchMedia && window.matchMedia('(max-width: 767px)').matches;
    // 2026-05-08 — bumped clearances so 回到頂端 button doesn't visually overlap
    // the font-sizer (S/M/L/XL pill, ~132px tall). Was 182/240; now 196/260
    // to leave a comfortable ~12-16px gap above the font-sizer.
    var bottomPos = hasFontSizer
      ? (isMobile ? '260px' : '200px')
      : (isMobile ? '96px'  : '24px');
    btn.style.cssText = 'position:fixed;right:18px;bottom:' + bottomPos + ';width:42px;height:42px;border-radius:50%;background:linear-gradient(180deg,#a4b5a8,#4d6358);color:#fff;border:1px solid rgba(12,81,89,.5);box-shadow:0 8px 20px -8px rgba(12,81,89,.55);cursor:pointer;display:none;align-items:center;justify-content:center;z-index:50;font-size:18px;line-height:1;transition:transform .2s,opacity .2s';
    btn.addEventListener('click', function () { window.scrollTo({ top: 0, behavior: 'smooth' }); });
    btn.addEventListener('mouseenter', function () { btn.style.transform = 'translateY(-2px) scale(1.05)'; });
    btn.addEventListener('mouseleave', function () { btn.style.transform = ''; });
    document.body.appendChild(btn);
    var threshold = hasFontSizer ? 800 : 600;
    window.addEventListener('scroll', function () {
      btn.style.display = window.scrollY > threshold ? 'flex' : 'none';
    }, { passive: true });
  };

  // -----------------------------------------------------------------------
  // Cmd+K / Ctrl+K full-text search modal
  // Searches DN.ARTICLES (title + tag) and headers (h2) on current page.
  // -----------------------------------------------------------------------
  DN.initCmdK = function () {
    if (document.getElementById('dn-cmdk-style')) return;
    var st = document.createElement('style');
    st.id = 'dn-cmdk-style';
    st.textContent =
      '#dn-cmdk-overlay{position:fixed;inset:0;width:auto;height:auto;max-width:none;max-height:none;margin:0;border:0;color:inherit;background:rgba(42,38,32,.55);z-index:9998;display:none;align-items:flex-start;justify-content:center;padding:88px 18px 18px;backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px)}' +
      '#dn-cmdk-overlay::backdrop{background:transparent}' +
      '#dn-cmdk-overlay.open{display:flex}' +
      '#dn-cmdk-modal{width:100%;max-width:640px;background:var(--surface,#fff);border:1px solid var(--border,#dcd5c8);border-radius:14px;box-shadow:0 30px 80px -20px rgba(0,0,0,.35);overflow:hidden;font-family:Inter,system-ui,sans-serif}' +
      '#dn-cmdk-input{width:100%;padding:18px 20px;border:0;border-bottom:1px solid var(--border,#dcd5c8);font-size:16px;outline:none;background:transparent;color:var(--ink,#2a2620);font-family:inherit}' +
      '#dn-cmdk-results{max-height:60vh;overflow:auto;padding:8px 0}' +
      '#dn-cmdk-results .row{display:flex;flex-direction:column;gap:2px;padding:10px 20px;cursor:pointer;border-left:3px solid transparent;text-decoration:none;color:var(--ink,#2a2620)}' +
      '#dn-cmdk-results .row.active{background:var(--mint-soft,#dcd9d1);border-left-color:var(--teal-deep,#4d6358)}' +
      '#dn-cmdk-results .row .t{font-family:"Noto Serif TC",Georgia,serif;font-size:14.5px;font-weight:600;line-height:1.4}' +
      '#dn-cmdk-results .row .m{font-size:11.5px;color:var(--muted,#8b8378);font-family:Inter,monospace;letter-spacing:.06em}' +
      '#dn-cmdk-empty{padding:24px;text-align:center;font-size:13px;color:var(--muted,#8b8378)}' +
      '#dn-cmdk-foot{padding:10px 20px;border-top:1px solid var(--border,#dcd5c8);font-size:11px;color:var(--muted,#8b8378);font-family:Inter,monospace;letter-spacing:.04em;display:flex;gap:14px;flex-wrap:wrap;background:var(--paper-deep,#ede7da)}' +
      '#dn-cmdk-foot kbd{padding:1px 6px;border:1px solid var(--border,#dcd5c8);border-radius:3px;background:#fff;font-family:inherit;font-size:10.5px}';
    document.head.appendChild(st);

    var overlay = document.createElement('dialog');
    var nativeDialog = typeof overlay.showModal === 'function';
    if (!nativeDialog) overlay = document.createElement('div');
    overlay.id = 'dn-cmdk-overlay';
    var isEn = (DN.detectLang && DN.detectLang() === 'en');
    if (overlay.setAttribute) {
      overlay.setAttribute('role', 'dialog');
      overlay.setAttribute('aria-modal', 'true');
      overlay.setAttribute('aria-label', isEn ? 'Search' : '搜尋');
    }
    var ph = isEn
      ? 'Search articles / topics / calculators… (press Esc to close)'
      : '搜尋文章 / 主題 / 量表⋯ （按 Esc 關閉）';
    overlay.innerHTML =
      '<div id="dn-cmdk-modal">' +
        '<input id="dn-cmdk-input" type="text" aria-label="搜尋 / Search" placeholder="' + ph + '" autocomplete="off" spellcheck="false" data-zh-placeholder="搜尋文章 / 主題 / 量表⋯ （按 Esc 關閉）" data-en-placeholder="Search articles / topics / calculators… (press Esc to close)" />' +
        '<div id="dn-cmdk-results"></div>' +
        '<div id="dn-cmdk-foot">' +
          '<span><kbd>↑</kbd><kbd>↓</kbd> <span data-zh="移動" data-en="navigate">移動</span></span>' +
          '<span><kbd>Enter</kbd> <span data-zh="開啟" data-en="open">開啟</span></span>' +
          '<span><kbd>Esc</kbd> <span data-zh="關閉" data-en="close">關閉</span></span>' +
          '<button id="dn-cmdk-close" type="button">' + (isEn ? 'Close' : '關閉') + '</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(overlay);

    var input = overlay.querySelector('#dn-cmdk-input');
    var results = overlay.querySelector('#dn-cmdk-results');
    var activeIdx = 0;
    var currentMatches = [];

    function escapeHtml(value) {
      return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function safeSiteUrl(value) {
      var url = String(value || '').replace(/[\u0000-\u001f\u007f]/g, '');
      if (url[0] !== '/' || url[1] === '/' || url.includes('\\')) return '/';
      return url;
    }

    function safeSlug(value) {
      var slug = String(value || '');
      return /^[a-z0-9-]+$/.test(slug) ? slug : '';
    }

    function normalizeSearch(value) {
      var text = String(value || '');
      if (text.normalize) text = text.normalize('NFKC');
      return text.toLowerCase().replace(/\s+/g, ' ').trim();
    }

    function buildIndex() {
      var idx = [];
      // From DN.ARTICLES
      (DN.ARTICLES || []).forEach(function (a) {
        if (!a || a.unpublished) return;
        var slug = safeSlug(a.slug);
        if (!slug) return;
        idx.push({
          title: (isEn ? a.title_en : a.title) || a.title || a.slug,
          meta: ((isEn ? a.tag_en : a.tag) || a.tag || '') + ' · ' + (a.date || ''),
          url: (isEn ? '/en/blog/' : DN.isHansMirror && DN.isHansMirror() ? DN.HANS_PREFIX + '/blog/' : '/blog/') + slug,
          search: normalizeSearch((a.title || '') + ' ' + (a.title_en || '') + ' ' + (a.tag || '') + ' ' + (a.tag_en || '') + ' ' + slug)
        });
      });
      // Tools / glossary / about / dashboard quick-jumps
      [
        { title: '量表計算器', meta: 'Tools · 10 個臨床量表', url: '/tools', search: 'tools 量表 計算 scorad pasi dlqi' },
        { title: '醫學詞彙白話字典', meta: 'Glossary', url: '/glossary', search: 'glossary 詞彙 字典 名詞' },
        { title: '主題地圖', meta: 'Topic Map', url: '/blog/topics', search: 'topics 主題 地圖' },
        { title: '關於作者', meta: 'About', url: '/about', search: 'about 作者 陳翊嘉' },
        { title: '衛教文章索引', meta: 'Articles', url: '/blog', search: 'blog articles 文章 索引' },
      ].forEach(function (it, i) {
        if (isEn) {
          it.title = ['Clinical calculators', 'Medical glossary', 'Topic map', 'About the author', 'Patient education articles'][i];
          it.meta = '';
          it.url = '/en' + it.url;
        }
        it.search = normalizeSearch(it.search + ' ' + it.title);
        idx.push(it);
      });
      return idx;
    }
    var INDEX = null;
    var FULLTEXT_LOADED = false;

    // Lazy-load /assets/search-index.json on first open. Merges H2/H3 headings +
    // snippet into existing entries by slug match, so search hits article body content.
    function loadFulltextIndex() {
      if (FULLTEXT_LOADED) return Promise.resolve();
      // CODE_REVIEW 2026-05-26 — latch FULLTEXT_LOADED only on SUCCESS. It was
      // set true synchronously before the fetch, so one transient failure
      // (offline at the first Cmd-K) latched it forever and the full-text index
      // never loaded again that session, permanently degrading search to
      // title/tag-only. A failed attempt now leaves it false so search retries.
      return fetch('/assets/search-index.json', { credentials: 'omit' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!Array.isArray(data) || !INDEX) return;
          FULLTEXT_LOADED = true;
          var bySlug = {};
          data.forEach(function (e) { bySlug[e.slug] = e; });
          INDEX.forEach(function (it) {
            var slug = it.url.replace(/^\/(?:en\/)?blog\//, '').replace(/\/$/, '');
            var e = bySlug[slug];
            if (e) {
              var extra = ' ' + (e.h || []).join(' ') + ' ' + (e.snippet || '');
              it.search = normalizeSearch(it.search + extra);
              if (!isEn && e.snippet && !it.meta.includes('—')) it.meta = it.meta + ' — ' + e.snippet.slice(0, 50);
            }
          });
        })
        .catch(function () { /* offline ok */ });
    }

    // 2026-05-17 — Pagefind integration. Lazy-load /pagefind/pagefind.js on
    // first open() so the substring fallback works immediately while
    // the CJK-aware BM25 index loads in the background. When pagefind
    // resolves, future renders use pagefind.search() instead of the
    // INDEX substring scan.
    var PAGEFIND = null;
    var PAGEFIND_LOADING = false;
    function loadPagefind() {
      if (PAGEFIND || PAGEFIND_LOADING) return;
      PAGEFIND_LOADING = true;
      // Use fetch+import dance because Vite/Pagefind module path is hard-coded.
      import('/pagefind/pagefind.js').then(function (mod) {
        PAGEFIND = mod;
        // Re-render with pagefind if the overlay is still open
        refreshOpenResults();
      }).catch(function () {
        // Index not built locally (dev) — silently fall back to INDEX.
        PAGEFIND_LOADING = false;
      });
    }

    var returnFocus = null;
    function open() {
      // Several header handlers can receive the same click. Preserve the query
      // and count only a real closed-to-open transition.
      if (overlay.classList.contains('open')) return;
      returnFocus = document.activeElement;
      if (!INDEX) INDEX = buildIndex();
      overlay.classList.add('open');
      if (nativeDialog) overlay.showModal();
      input.value = '';
      input.focus();
      render('');
      try {
        if (typeof window.gtag === 'function') window.gtag('event', 'site_search_open');
      } catch (e) { /* Analytics must never prevent searching. */ }
      // Kick off lazy loads — both pagefind (preferred) and the legacy
      // fulltext json (fallback). Whichever responds first wins next render.
      loadPagefind();
      loadFulltextIndex().then(refreshOpenResults);
      // Grouped article + exam results (blog-search.js); the title search below stays the fallback.
      if (!DN.searchRender && !DN._searchBundle) {
        DN._searchBundle = 1;
        var s = document.createElement('script');
        s.src = '/blog/blog-search.min.js?v=202612071200';
        s.onload = SEARCH.rerender;
        s.onerror = function () { DN._searchBundle = 0; };
        document.head.appendChild(s);
      }
    }
    var searchEpoch = 0;
    function close() {
      searchEpoch += 1;
      overlay.classList.remove('open');
      if (nativeDialog && overlay.open) overlay.close();
      var target = [returnFocus, document.getElementById('dn-nav-search'), document.getElementById('dn-nav-burger')].find(function (el) {
        return el && el !== document.body && el.isConnected !== false && typeof el.focus === 'function' && (!el.getClientRects || el.getClientRects().length);
      });
      if (target) target.focus();
      returnFocus = null;
    }

    function renderPagefind(q, epoch) {
      if (!PAGEFIND) return false;  // signal fallback to substring path
      currentMatches = []; activeIdx = 0;
      results.innerHTML = '<div id="dn-cmdk-empty">' + (isEn ? 'Searching…' : '搜尋中…') + '</div>';
      // PAGEFIND.search is async; show "searching" placeholder, then update
      Promise.resolve().then(function () { return PAGEFIND.search(q); }).then(function (res) {
        if (epoch !== searchEpoch || !overlay.classList.contains('open') || normalizeSearch(input.value) !== q) return;
        return Promise.all(res.results.slice(0, 10).map(function (r) { return r.data(); })).then(function (datas) {
          // CODE_REVIEW Phase 5 — re-check freshness AFTER the r.data() batch
          // resolves, not just after PAGEFIND.search(). A slower earlier query
          // could otherwise land its data() here and clobber a newer query's
          // results. (blog/pagefind-search.js already re-checks at both stages.)
          if (epoch !== searchEpoch || !overlay.classList.contains('open') || normalizeSearch(input.value) !== q) return;
          var matches = datas.map(function (d) {
            // Drop the URL query/hash; show title + excerpt as meta
            var clean = d.url.split('?')[0].split('#')[0];
            return { url: clean, title: d.meta.title || clean, meta: d.excerpt || (d.meta.description || '').slice(0, 80) };
          });
          currentMatches = matches; activeIdx = 0;
          if (matches.length === 0) {
            results.innerHTML = '<div id="dn-cmdk-empty">' + (isEn ? 'No matching content found' : '找不到符合的內容') + '</div>';
            return;
          }
          results.innerHTML = matches.map(function (m, i) {
            return '<a class="row' + (i === 0 ? ' active' : '') + '" href="' + escapeHtml(safeSiteUrl(m.url)) + '" data-idx="' + i + '">' +
              '<span class="t">' + escapeHtml(m.title) + '</span>' +
              // CODE_REVIEW Phase 5 — the pagefind excerpt was inserted raw.
              // Strip its <mark> highlight tags, then escape, so the sink is safe
              // AND we don't render literal "<mark>…</mark>" text. Highlight is
              // dropped here (matches the substring path + stays within the
              // shared-runtime size budget, TD-12); the dedicated /search modal
              // (pagefind-search.js) keeps highlights via its own sanitizer.
              '<span class="m">' + escapeHtml(String(m.meta || '').replace(/<\/?mark>/gi, '')) + '</span>' +
              '</a>';
          }).join('');
        });
      }).catch(function () {
        if (epoch === searchEpoch && overlay.classList.contains('open') && normalizeSearch(input.value) === q) render(q, true);
      });
      return true;
    }

    var SEARCH = {
      results: results, isEn: isEn, norm: normalizeSearch,
      index: function () { return INDEX; },
      pagefind: function () { return PAGEFIND; },
      set: function (m, keep) {
        var url = keep && currentMatches[activeIdx] && currentMatches[activeIdx].url;
        currentMatches = m; activeIdx = 0;
        m.forEach(function (x, i) { if (url && x.url === url) activeIdx = i; });
        if (activeIdx) setActive(activeIdx);
      },
      fresh: function (q, epoch) { return epoch === searchEpoch && overlay.classList.contains('open') && normalizeSearch(input.value) === q; },
      rerender: refreshOpenResults,
      // True while a result link has keyboard focus; asynchronous repaints wait.
      focusInside: focusInResults
    };

    // A background load (Pagefind, the search bundle, the exam index) may
    // refine the open results. Never replace them while a result link has
    // keyboard focus: the focused link would be removed and focus would drop
    // to <body>. The next keystroke renders the refined results.
    function focusInResults() {
      var active = document.activeElement;
      return !!(active && results.contains && results.contains(active));
    }
    function refreshOpenResults() {
      if (overlay.classList.contains('open') && !focusInResults()) render(input.value);
    }

    function render(q, fallbackOnly) {
      q = normalizeSearch(q);
      var epoch = ++searchEpoch;
      if (q && !fallbackOnly && DN.searchRender) {
        try { if (DN.searchRender(SEARCH, q, epoch)) return; } catch (e) { /* title search below */ }
      }
      // Prefer pagefind once it's loaded; failures use the local catalog.
      if (q && !fallbackOnly && renderPagefind(q, epoch)) return;
      var matches;
      var words = q.split(' ');
      if (!q) {
        matches = INDEX.slice(0, 8);
      } else {
        matches = INDEX
          .map(function (it) {
            var exact = it.search.indexOf(q);
            var score = exact >= 0 ? (exact === 0 ? 100 : 50) :
              words.every(function (word) { return it.search.indexOf(word) >= 0; }) ? 40 :
              words.length === 1 && q.split('').every(function (c) { return it.search.indexOf(c) >= 0; }) ? 1 : 0;
            return { it: it, s: score };
          })
          .filter(function (x) { return x.s > 0; })
          .sort(function (x, y) { return y.s - x.s; })
          .slice(0, 10)
          .map(function (x) { return x.it; });
      }
      currentMatches = matches;
      activeIdx = 0;
      if (matches.length === 0) {
        results.innerHTML = '<div id="dn-cmdk-empty">' + (isEn ? 'No matching content found' : '找不到符合的內容') + '</div>';
        return;
      }
      results.innerHTML = matches.map(function (m, i) {
        return '<a class="row' + (i === 0 ? ' active' : '') + '" href="' + escapeHtml(safeSiteUrl(m.url)) + '" data-idx="' + i + '">' +
          '<span class="t">' + escapeHtml(m.title) + '</span>' +
          '<span class="m">' + escapeHtml(m.meta || '') + '</span>' +
        '</a>';
      }).join('');
    }
    function setActive(i) {
      activeIdx = Math.max(0, Math.min(currentMatches.length - 1, i));
      var rows = results.querySelectorAll('.row');
      rows.forEach(function (r, j) { r.classList.toggle('active', j === activeIdx); });
      var act = rows[activeIdx];
      if (act) act.scrollIntoView({ block: 'nearest' });
    }
    function go() {
      var m = currentMatches[activeIdx];
      if (m) {
        try {
          if (typeof gtag === 'function') gtag('event', 'search_result_click', {
            result_url: m.url,
            result_position: activeIdx,
          });
        } catch (e) {}
        location.href = safeSiteUrl(m.url);
      }
    }

    // Public API for static nav button to call
    DN.openSearch = open;
    DN.closeSearch = close;

    input.addEventListener('input', function () { render(input.value); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); setActive(activeIdx + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(activeIdx - 1); }
      else if (e.key === 'Enter') { e.preventDefault(); go(); }
    });
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) close();
    });
    overlay.addEventListener('cancel', function (e) { e.preventDefault(); close(); });
    overlay.querySelector('#dn-cmdk-close').onclick = close;

    document.addEventListener('keydown', function (e) {
      if (overlay.classList.contains('open')) {
        if (e.key === 'Escape') { e.preventDefault(); close(); return; }
        if (e.key === 'Tab') {
          var items = overlay.querySelectorAll('input,button,a[href]');
          var edge = items[e.shiftKey ? 0 : items.length - 1];
          if (document.activeElement === edge) {
            e.preventDefault(); items[e.shiftKey ? items.length - 1 : 0].focus();
          }
        }
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (overlay.classList.contains('open')) close(); else open();
      } else if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {
        e.preventDefault();
        open();
      }
    });
    document.addEventListener('focusin', function (e) {
      if (!nativeDialog && overlay.classList.contains('open') && !overlay.contains(e.target)) input.focus();
    });

    // Resolve SVG/text clicks through the same language-independent selector.
    document.addEventListener('click', function (e) {
      var btn = e.target.closest(NAV_SEARCH_SELECTOR);
      if (btn) { e.preventDefault(); open(); }
    });
  };

  // -----------------------------------------------------------------------
  // Dark Mode — prefers-color-scheme auto + manual toggle (☀ ↔ 🌙)
  // Persists choice to localStorage. Overrides --bg/--ink/--surface tokens.
  // -----------------------------------------------------------------------
  DN.initDarkMode = function () {
    if (document.getElementById('dn-dark-style')) return;
    var st = document.createElement('style');
    st.id = 'dn-dark-style';
    st.textContent =
      ':root[data-theme="dark"] { --bg:#1f1c17; --surface:#27231d; --ink:#ede7da; --ink-2:#c9c2b3; --muted:#8b8378; --teal:#a4b5a8; --teal-deep:#c9d6cf; --teal-bright:#7a9285; --mint-soft:#3a352c; --border:#3a352c; --line:#2e2924; }' +
      ':root[data-theme="dark"] body{ background:var(--bg); color:var(--ink); }' +
      ':root[data-theme="dark"] body::before{ background:radial-gradient(800px 500px at 12% -8%, rgba(164,181,168,.08), transparent 60%), linear-gradient(180deg,#1f1c17 0%, #27231d 40%, #1f1c17 100%) !important; }' +
      ':root[data-theme="dark"] .card, :root[data-theme="dark"] .mag-card, :root[data-theme="dark"] .cv-card{ background:var(--surface); }' +
      ':root[data-theme="dark"] header.sticky{ background:rgba(31,28,23,.92) !important; }' +
      ':root[data-theme="dark"] .hover\\:bg-mint-100:hover{ background:#3a352c !important; }' +
      ':root[data-theme="dark"] .text-ink-700, :root[data-theme="dark"] .text-ink-900{ color:var(--ink) !important; }' +
      ':root[data-theme="dark"] .text-ink-500{ color:var(--ink-2) !important; }' +
      ':root[data-theme="dark"] .text-teal-700{ color:var(--teal-deep) !important; }' +
      ':root[data-theme="dark"] .bg-mint-50, :root[data-theme="dark"] .bg-mint-100{ background:var(--surface) !important; }' +
      ':root[data-theme="dark"] .bg-white{ background:var(--surface) !important; }' +
      // Inline white-bg cards — match boundary so #fff7ed / #fff3c7 (warning shades) are NOT caught
      ':root[data-theme="dark"] [style*="background:#fff;"], :root[data-theme="dark"] [style*="background: #fff;"], :root[data-theme="dark"] [style*="background:#fff\""], :root[data-theme="dark"] [style*="background:#FFFFFF;"], :root[data-theme="dark"] [style*="background:white;"], :root[data-theme="dark"] [style*="background: white;"], :root[data-theme="dark"] [style*="background-color:#fff;"], :root[data-theme="dark"] [style*="background-color:#fff\""]{ background:var(--surface) !important; color:var(--ink) !important; }' +
      // Inline color:#0f172a / #1f2937 (slate ink for cards) — flip to light text in dark mode
      ':root[data-theme="dark"] [style*="color:#0f172a"], :root[data-theme="dark"] [style*="color:#1f2937"], :root[data-theme="dark"] [style*="color:#111827"]{ color:var(--ink) !important; }' +
      // Tables with white bg + dark text
      ':root[data-theme="dark"] table[style*="background:#fff"]{ background:var(--surface) !important; color:var(--ink) !important; }' +
      ':root[data-theme="dark"] th[style*="background:#fff"], :root[data-theme="dark"] td[style*="background:#fff"]{ background:var(--surface) !important; color:var(--ink) !important; }' +
      // Warning / info / success tinted boxes — keep tint but darken slightly so contrast works
      ':root[data-theme="dark"] [style*="background:#fff7ed"]{ background:#3a2818 !important; color:#fed7aa !important; border-color:#9a3412 !important; }' +
      ':root[data-theme="dark"] [style*="background:#fef3c7"], :root[data-theme="dark"] [style*="background:#fef9c3"]{ background:#332a14 !important; color:#fde68a !important; }' +
      ':root[data-theme="dark"] [style*="background:#fee2e2"], :root[data-theme="dark"] [style*="background:#fef2f2"]{ background:#3a1a1a !important; color:#fca5a5 !important; }' +
      ':root[data-theme="dark"] [style*="background:#dcfce7"], :root[data-theme="dark"] [style*="background:#ecfdf5"]{ background:#0f2a1a !important; color:#86efac !important; }' +
      ':root[data-theme="dark"] [style*="background:#cffafe"], :root[data-theme="dark"] [style*="background:#ecfeff"]{ background:#0c2a2e !important; color:#a5f3fc !important; }' +
      ':root[data-theme="dark"] [style*="background:#ebe4d8"], :root[data-theme="dark"] [style*="background:#dcd9d1"]{ background:#2e2924 !important; color:var(--ink) !important; }' +
      '#dn-theme-toggle{ background:transparent; border:1px solid var(--border); border-radius:9999px; width:32px;height:32px;padding:0;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;font-size:14px;line-height:1;transition:background .15s,border-color .15s;color:var(--ink) }' +
      '#dn-theme-toggle:hover{ background:var(--mint-soft); border-color:var(--teal-deep); }' +
      '@media (prefers-reduced-motion: no-preference){ html { transition:background-color .25s, color .25s } }';
    document.head.appendChild(st);

    function getPref() {
      try { return localStorage.getItem('dn-theme'); } catch (e) { return null; }
    }
    function setPref(v) {
      try { v ? localStorage.setItem('dn-theme', v) : localStorage.removeItem('dn-theme'); } catch (e) {}
    }
    function detect() {
      var saved = getPref();
      if (saved === 'dark' || saved === 'light') return saved;
      return (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    function apply(theme) {
      document.documentElement.setAttribute('data-theme', theme);
      var btn = document.getElementById('dn-theme-toggle');
      if (btn) {
        btn.textContent = theme === 'dark' ? '☀' : '🌙';
        var isEn = (DN.detectLang && DN.detectLang() === 'en');
        var zhLabel = theme === 'dark' ? '切換到亮色' : '切換到暗色';
        var enLabel = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
        btn.setAttribute('data-zh-aria-label', zhLabel);
        btn.setAttribute('data-en-aria-label', enLabel);
        btn.setAttribute('aria-label', isEn ? enLabel : zhLabel);
      }
    }
    apply(detect());

    // R25: skip injecting a separate toggle — static #dn-nav-theme button handles UX.
    // Just keep the auto-apply + media-query sync logic above.

    // Sync with system theme changes (only if no manual pref)
    if (window.matchMedia) {
      matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
        if (!getPref()) apply(e.matches ? 'dark' : 'light');
      });
    }
  };

  // -----------------------------------------------------------------------
  // Fallback hints follow reader intent, rather than downloading every visible
  // navigation link during startup. Native speculation rules already do this
  // in supported browsers; neither mechanism guarantees a cached navigation.
  // -----------------------------------------------------------------------
  DN.prefetchOnIdle = function () {
    if (DN._articlePrefetchBound) return;
    var connection = navigator.connection;
    if (navigator.onLine === false || (connection &&
        (connection.saveData || /^(slow-)?2g$/.test(connection.effectiveType)))) return;
    if (window.HTMLScriptElement && typeof window.HTMLScriptElement.supports === 'function' &&
        window.HTMLScriptElement.supports('speculationrules') &&
        document.querySelector('script[type="speculationrules"]')) return;
    DN._articlePrefetchBound = true;
    var seen = new Set();
    function hint(event) {
      // Recheck preferences: a connection can change after initialization.
      if (navigator.onLine === false || (connection &&
          (connection.saveData || /^(slow-)?2g$/.test(connection.effectiveType)))) return;
      if (seen.size >= 4) return;
      var target = event.target;
      var a = target && target.closest && target.closest('a[href]');
      if (!a || a.closest('[data-no-prerender],[hidden],[aria-hidden="true"]')) return;
      var url;
      try { url = new URL(a.getAttribute('href'), location.href); } catch (_) { return; }
      if (!/^https?:$/.test(url.protocol) || url.origin !== location.origin ||
          url.username || url.password || url.search) return;
      var path = url.pathname.replace(/\.html$/, '').replace(/\/$/, '');
      var match = path.match(/^\/(?:en\/)?blog\/([a-z0-9-]+)$/);
      if (!match || path === location.pathname.replace(/\.html$/, '').replace(/\/$/, '')) return;
      if (!(DN.ARTICLES || []).some(function (article) {
        return article.slug === match[1] && !article.unpublished;
      })) return;
      url.hash = '';
      if (seen.has(url.href)) return;
      seen.add(url.href);
      var link = document.createElement('link');
      link.rel = 'prefetch';
      link.href = url.href;
      link.as = 'document';
      document.head.appendChild(link);
    }
    document.addEventListener('mouseover', hint);
    document.addEventListener('focusin', hint);
    document.addEventListener('touchstart', hint, { passive: true });
  };

  // -----------------------------------------------------------------------
  // Reveal-on-scroll: add .reveal class to opt-in elements, animate in
  // -----------------------------------------------------------------------
  DN.bindRevealOnScroll = function () {
    if (!('IntersectionObserver' in window)) return;
    const targets = document.querySelectorAll('.reveal, .article-list-item, .myth-card, .scar-card, .home-faq details');
    if (!targets.length) return;
    const io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          e.target.classList.add('visible');
          io.unobserve(e.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });
    targets.forEach(function (el, i) {
      // Only auto-add reveal animation if not already styled, and skip on tiny screens
      el.style.opacity = el.style.opacity || '0';
      el.style.transform = el.style.transform || 'translateY(10px)';
      el.style.transition = 'opacity .35s cubic-bezier(.2,.7,.2,1) ' + Math.min(i * 25, 200) + 'ms, transform .35s cubic-bezier(.2,.7,.2,1) ' + Math.min(i * 25, 200) + 'ms';
      io.observe(el);
    });
    // Helper: when class .visible applied, reset transform/opacity
    const styleEl = document.createElement('style');
    styleEl.textContent = '.reveal.visible, .article-list-item.visible, .myth-card.visible, .scar-card.visible, .home-faq details.visible { opacity:1 !important; transform:translateY(0) !important; }';
    document.head.appendChild(styleEl);
  };

  // -----------------------------------------------------------------------
  // Preserve native document navigation. startViewTransition is intended for
  // updating the current document; assigning location.href inside its callback
  // unloads that document and can reject ready with "Transition was skipped".
  // Keep this initializer compatible with existing callers without intercepting
  // ordinary links, modifier clicks, named targets or browser history.
  // -----------------------------------------------------------------------
  DN.bindViewTransitions = function () {
    // Full-document links remain native in every browser.
  };

  // -----------------------------------------------------------------------
  // Service worker update toast — prompt user to reload when new SW activates
  // -----------------------------------------------------------------------
  DN.bindSWUpdateToast = function (registration) {
    if (!registration) return;
    function showToast() {
      if (document.getElementById('dn-sw-toast')) return;
      const toast = document.createElement('div');
      toast.id = 'dn-sw-toast';
      toast.style.cssText = 'position:fixed;left:50%;bottom:max(24px,env(safe-area-inset-bottom));transform:translateX(-50%);background:#0c5159;color:#fff;padding:10px 16px 10px 18px;border-radius:9999px;display:flex;align-items:center;gap:12px;font-size:13px;font-weight:600;z-index:60;box-shadow:0 12px 28px -8px rgba(12,81,89,.55);max-width:calc(100vw - 24px);';
      toast.innerHTML = '<span data-zh="網站已更新 — " data-en="Website updated — ">網站已更新 — </span><button data-zh="重新載入" data-en="Reload" type="button" style="background:#fff;color:#4d6358;border:none;padding:5px 12px;border-radius:9999px;font-weight:700;font-size:12px;cursor:pointer">重新載入</button>';
      DN.applyTextOnly(DN.detectLang(), toast);
      toast.querySelector('button').addEventListener('click', function () {
        if (registration.waiting) registration.waiting.postMessage({ type: 'SKIP_WAITING' });
        location.reload();
      });
      document.body.appendChild(toast);
    }
    if (registration.waiting) showToast();
    registration.addEventListener('updatefound', function () {
      const sw = registration.installing;
      if (!sw) return;
      sw.addEventListener('statechange', function () {
        if (sw.state === 'installed' && navigator.serviceWorker.controller) showToast();
      });
    });
  };

  DN.injectMobileMenu = function () {
    // R25: skip — static <nav class="dn-nav"> now handles flat + mobile burger
    if (document.querySelector('.dn-nav') || document.getElementById('dn-nav-burger')) return;
    if (document.getElementById('dnMobileMenuBtn')) return;
    const header = document.querySelector('header.sticky') || document.querySelector('header');
    if (!header) return;
    const headerInner = header.querySelector('.h-16') || header.querySelector('div.flex.items-center.justify-between') || header.firstElementChild;
    if (!headerInner) return;
    const right = headerInner.lastElementChild;

    const btn = document.createElement('button');
    btn.id = 'dnMobileMenuBtn';
    btn.type = 'button';
    btn.className = 'sm:hidden inline-flex items-center justify-center w-9 h-9 rounded-lg border border-[var(--border)] bg-white mr-2';
    btn.setAttribute('aria-label', 'Menu');
    btn.setAttribute('aria-expanded', 'false');
    btn.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>';
    right.parentNode.insertBefore(btn, right);

    const drawer = document.createElement('div');
    drawer.id = 'dnMobileDrawer';
    drawer.className = 'hidden sm:hidden border-t border-[var(--border)]';
    drawer.style.cssText = 'background:rgba(245,251,250,.98);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);max-height:calc(100vh - 64px);overflow-y:auto;-webkit-overflow-scrolling:touch';
    drawer.innerHTML =
      '<nav class="max-w-6xl mx-auto px-5 py-4 flex flex-col gap-1">' +
        '<a href="/" class="block px-3 py-2.5 rounded-lg hover:bg-[var(--mint-soft)] text-[14px] font-semibold text-teal-700" data-zh="首頁" data-en="Home">首頁</a>' +
        '<a href="/blog/" class="block px-3 py-2.5 rounded-lg hover:bg-[var(--mint-soft)] text-[14px] font-semibold text-teal-700" data-zh="衛教文章" data-en="Articles">衛教文章</a>' +
        '<a href="/exam" class="block px-3 py-2 rounded-lg hover:bg-[var(--mint-soft)] text-[14px] font-semibold text-teal-700" data-zh="皮膚科專科考試" data-en="Board Exam">皮膚科專科考試</a>' +
        '<a href="/about" class="block px-3 py-2 rounded-lg hover:bg-[var(--mint-soft)] text-[14px] font-semibold text-teal-700" data-zh="關於我" data-en="About">關於我</a>' +
      '</nav>';
    header.appendChild(drawer);

    function open()  { drawer.classList.remove('hidden'); btn.setAttribute('aria-expanded', 'true');  document.body.style.overflow = 'hidden'; }
    function close() { drawer.classList.add('hidden');    btn.setAttribute('aria-expanded', 'false'); document.body.style.overflow = ''; }
    btn.addEventListener('click', function () { drawer.classList.contains('hidden') ? open() : close(); });
    drawer.querySelectorAll('a').forEach(function (a) { a.addEventListener('click', close); });
    window.addEventListener('resize', function () { if (window.innerWidth >= 640) close(); });
  };

  // -----------------------------------------------------------------------
  // Slug allow-lists for the heavy on-demand bundles. Kept in sync (by hand
  // — there's a Python audit) with the keys of DN.MED_DIAGRAM_MAP (in
  // blog-diagrams.js) and DN.CALC_ORDER (in blog-calculators.js). Before
  // these existed, every article paid for the ~100 KB diagrams bundle and
  // the ~57 KB calculators bundle even when its slug had no entry in the
  // respective map — pure overhead on ~21 and ~30 articles respectively.
  //
  // If you add a new article that needs diagrams or a calculator, ALSO add
  // its slug here. Drift is caught by check_diagram_calc_slug_lists() in
  // _check_meta.py.
  // -----------------------------------------------------------------------
  DN.DIAGRAM_SLUGS = ['acne-overview','acne-scar-treatment','alopecia-areata','atopic-dermatitis-overview','biologics-overview','cutaneous-t-cell-lymphoma','epidermoid-cyst','hairloss-myths','hidradenitis-suppurativa','isotretinoin-clinical','laser-dermatology','melasma-myths','mpox-care','prurigo-nodularis','psoriasis-overview','rosacea-myths','sunscreen-myths','targeted-therapy-skin','tinea-myths','topical-acids-clinical','topical-acids-patient','topical-steroids-guide','vitiligo'];
  DN.CALC_SLUGS    = ['acne-overview','acne-scar-treatment','alopecia-areata','atopic-dermatitis-overview','biologics-overview','cutaneous-t-cell-lymphoma','dermatology-faq','epidermoid-cyst','hairloss-myths','herpes-zoster-overview','hidradenitis-suppurativa','isotretinoin-clinical','laser-dermatology','melasma-myths','mpox-care','nhi-derm-drugs','prurigo-nodularis','psoriasis-overview','rosacea-myths','skin-whitening-agents','sunscreen-myths','targeted-therapy-skin','tinea-myths','topical-acids-clinical','topical-acids-patient','topical-steroids-guide','urticaria-overview','vitiligo','warts-overview'];

  // -----------------------------------------------------------------------
  // Article catalog (single source of truth for related-articles / TOC links).
  // -----------------------------------------------------------------------
  DN.ARTICLES = [
    { slug:'sunscreen-myths',     title:'防曬 8 大迷思', title_en:'8 Sunscreen Myths', cat:'myth', tag:'防曬', date:'2026-05-03', emoji:'', tag_en:'Sunscreen' },
    { slug:'melasma-myths',       title:'肝斑 7 大迷思', title_en:'7 Melasma Myths', cat:'myth', tag:'肝斑', date:'2026-05-03', emoji:'', tag_en:'Melasma' },
    { slug:'rosacea-myths',       title:'玫瑰痤瘡 6 大迷思', title_en:'Rosacea myths', cat:'myth', tag:'酒糟肌', date:'2026-05-03', emoji:'', tag_en:'Rosacea' },
    { slug:'perioral-dermatitis-guide', title:'口周皮膚炎完整介紹：成因、症狀、診斷、治療與日常照護', title_en:'Perioral (Periorificial) Dermatitis Explained: Causes, Symptoms, Diagnosis, Treatment and Daily Care', cat:'rx', tag:'口周皮膚炎', date:'2026-05-13', revised:'2026-11-20', emoji:'', tag_en:'Perioral dermatitis' },
    { slug:'toenail-mechanical-disorders', title:'腳趾甲變形 12 種型態完整圖鑑 — 從鞋子、腳型、關節到糖尿病', title_en:'Toenail mechanical disorders: complete patient guide', cat:'rx', tag:'趾甲與足部', date:'2026-05-13', emoji:'', tag_en:'Toenail disorders' },
    { slug:'dermatologic-oral-examination', title:'嘴破、白斑、牙齦剝離 — 什麼時候該找皮膚科？口腔黏膜檢查與切片完整指南', title_en:'Oral mucosa: when to see a dermatologist — exam and biopsy guide', cat:'rx', tag:'口腔黏膜', date:'2026-05-13', emoji:'', tag_en:'Oral mucosa' },
    { slug:'severe-scabies-treatment', title:'嚴重疥瘡為什麼治不好？口服 ivermectin + 外用 permethrin 完整治療指南', title_en:'Severe scabies: complete ivermectin + permethrin treatment guide', cat:'rx', tag:'疥瘡', date:'2026-05-13', emoji:'', tag_en:'Scabies', unpublished:true },
    { slug:'dupilumab-long-term-maintenance', title:'杜避炎要打多久？停藥、減量與維持治療的研究整理', title_en:'Dupilumab: How Long, When to Stop, and Maintenance Treatment', cat:'research', tag:'dupilumab', date:'2026-05-15', emoji:'', tag_en:'Dupilumab' },
    { slug:'psoriasis-biologic-monitoring', title:'打乾癬生物製劑要不要每年抽血？2026 JAAD 證據評級重新看這件事', title_en:'Do you really need annual blood tests on psoriasis biologics? A 2026 JAAD evidence-grade reappraisal', cat:'research', tag:'生物製劑安全', date:'2026-05-16', emoji:'', tag_en:'Biologic safety' },
    { slug:'ai-dermatology-roles', title:'AI 現在能幫皮膚科醫師看病嗎？2026 三篇 JAAD 研究的綜合解答', title_en:'Can AI help dermatologists today? A synthesis of three 2026 JAAD studies', cat:'research', tag:'AI 與皮膚科', date:'2026-05-23', emoji:'', tag_en:'AI in dermatology' },
    { slug:'vitiligo-maintenance-clinical', title:'白斑停藥後會復發嗎？維持治療與復發風險評估', title_en:'Does vitiligo relapse after stopping? Maintenance and risk assessment', cat:'research', tag:'白斑復發', date:'2026-05-23', emoji:'', tag_en:'Vitiligo relapse' },
    { slug:'semaglutide-hair-loss', title:'打瘦瘦針會掉頭髮嗎？2026 兩篇 TriNetX 大型研究的雙向解答', title_en:'Does semaglutide cause hair loss? Bidirectional answer from two 2026 TriNetX studies', cat:'research', tag:'GLP-1 與落髮', date:'2026-05-23', emoji:'', tag_en:'GLP-1 & hair loss' },
    { slug:'spironolactone-dermatology-safety', title:'Spironolactone 在皮膚科安全嗎？2026 JAAD 兩篇研究：≥45 歲女性高血鉀風險與合併 minoxidil 開立指南', title_en:'Is spironolactone safe in dermatology? JAAD 2026: hyperkalemia in women ≥45 and combination LDOM prescribing', cat:'research', tag:'Spironolactone 安全性', date:'2026-05-26', emoji:'', tag_en:'Spironolactone safety' },
    { slug:'jaki-switching-alopecia-areata', title:'第一種 JAK 抑制劑治圓禿失敗，換第二種有用嗎？2026 JAAD 108 人換藥真實數據', title_en:'Does switching JAK inhibitors work for alopecia areata? Real-world data from 108 switches (JAAD 2026)', cat:'research', tag:'圓禿 JAK 換藥', date:'2026-05-26', emoji:'', tag_en:'JAKi switching' },
    { slug:'nail-psoriasis-topical-intralesional', title:'指甲乾癬怎麼治？擦藥、病灶內注射到雷射輔助穿透：2026 JAAD 評論的局部治療整理', title_en:'How is nail psoriasis treated? Topical, intralesional, and laser-assisted delivery — a 2026 JAAD editorial review', cat:'research', tag:'指甲乾癬治療', date:'2026-05-31', emoji:'', tag_en:'Nail psoriasis therapy' },
    { slug:'bimekizumab-hidradenitis-suppurativa', title:'化膿性汗腺炎打 bimekizumab 有效嗎？IL-17A/F 雙抑制與 BE-HEARD I/II 三期試驗的嚴格評讀', title_en:'Does bimekizumab work for hidradenitis suppurativa? A critical appraisal of the BE-HEARD I/II phase III trials', cat:'research', tag:'化膿性汗腺炎生物製劑', date:'2026-06-05', emoji:'', tag_en:'HS biologic (bimekizumab)' },
    { slug:'warts-overview', title:'病毒疣完整介紹：類型、傳染、冷凍與水楊酸、足底疣與雞眼、何時看醫師', title_en:'Viral Warts Explained: Types, Spread, Freezing and Salicylic Acid, Plantar Wart or Corn, When to See a Doctor', cat:'rx', tag:'病毒疣', date:'2026-11-25', emoji:'', tag_en:'Warts' },
    { slug:'herpes-zoster-overview', title:'帶狀疱疹（皮蛇）完整介紹：症狀、急診警訊、抗病毒藥、神經痛與疫苗', title_en:'Shingles (Herpes Zoster) Explained: Symptoms, Red Flags, Antivirals, Nerve Pain and Vaccination', cat:'rx', tag:'帶狀疱疹', date:'2026-11-25', emoji:'', tag_en:'Herpes zoster' },
    { slug:'hand-eczema-overview', title:'手部濕疹與汗皰疹完整介紹：成因、類型、貼膚試驗、護手與治療', title_en:'Hand Eczema and Pompholyx Explained: Causes, Types, Patch Testing, Hand Care and Treatment', cat:'rx', tag:'手部濕疹', date:'2026-11-21', emoji:'', tag_en:'Hand eczema' },
    { slug:'urticaria-overview', title:'蕁麻疹完整介紹：急性與慢性、誘發因素、檢查、抗組織胺與生物製劑、日常照護', title_en:'Urticaria (Hives) Explained: Acute and Chronic Types, Triggers, Tests, Antihistamines, Biologics and Daily Care', cat:'rx', tag:'蕁麻疹', date:'2026-11-21', emoji:'', tag_en:'Urticaria' },
    { slug:'acne-overview', title:'痘痘（痤瘡）完整介紹：成因、分級、擦藥吃藥、A 酸、痘疤與日常照護', title_en:'Acne Explained: Causes, Grading, Creams, Tablets, Isotretinoin, Scars and Daily Care', cat:'rx', tag:'痘痘', date:'2026-11-19', revised:'2026-11-20', emoji:'', tag_en:'Acne' },
    { slug:'bullous-pemphigoid', title:'類天疱瘡完整介紹：長輩全身癢、起水泡的原因、診斷、治療與照護', title_en:'Bullous Pemphigoid Explained: Causes, Diagnosis, Treatment and Care', cat:'rx', tag:'類天疱瘡', date:'2026-11-18', revised:'2026-11-20', emoji:'', tag_en:'Pemphigoid' },
    { slug:'filler-vascular-occlusion', title:'打玻尿酸後皮膚發白、發紫、越來越痛：血管栓塞的警訊與緊急處理', title_en:'Skin Turning Pale or Purple After Filler: Warning Signs and Urgent Care for Vascular Occlusion', cat:'research', tag:'填充物併發症', date:'2026-11-18', emoji:'', tag_en:'Filler complications' },
    { slug:'iud-hair-loss', title:'裝避孕器會掉頭髮嗎？荷爾蒙環和銅環比一比（2026 JAAD 研究）', title_en:'Does an IUD Cause Hair Loss? Hormonal vs Copper IUDs (2026 JAAD Study)', cat:'research', tag:'避孕器與落髮', date:'2026-11-18', emoji:'', tag_en:'IUD and hair loss' },
    { slug:'atopic-dermatitis-child-growth', title:'異位性皮膚炎會影響孩子長高嗎？從 2026 年 dupilumab 兒童研究談生長追蹤', title_en:'Can Atopic Dermatitis Affect a Child\'s Growth? What a 2026 Dupilumab Study Shows', cat:'research', tag:'異位性皮膚炎', date:'2026-11-18', emoji:'', tag_en:'Atopic dermatitis' },
    { slug:'refractory-atopic-dermatitis-workup', title:'異位性皮膚炎一直治不好，會不會根本不是異位性？成人頑固濕疹該做哪些檢查', title_en:'Atopic Dermatitis That Won\'t Improve: Could It Be Something Else? Testing for Adults With Stubborn Eczema', cat:'research', tag:'異位性皮膚炎', date:'2026-11-18', emoji:'', tag_en:'Atopic dermatitis' },
    { slug:'pemphigoid-elderly-eczema', title:'長輩濕疹一直擦不好，會不會是類天疱瘡？不起水泡型的警訊與檢查', title_en:'Elderly “Eczema” That Won\'t Clear: Could It Be Pemphigoid Without Blisters?', cat:'research', tag:'類天疱瘡', date:'2026-11-18', emoji:'', tag_en:'Pemphigoid' },
    { slug:'jaad-monthly-2026-11', title:'皮膚科期刊月報｜JAAD 2026 年 11 月號：13 篇研究深入評讀', title_en:'Dermatology Journal Monthly, JAAD November 2026: 13 studies critically appraised', cat:'research', tag:'期刊月報', date:'2026-11-17', emoji:'', tag_en:'Journal monthly', unpublished:true },
    { slug:'photodynamic-therapy-overview', title:'光動力治療（PDT）皮膚科完整指南 — 從 AK、BCC 到痘痘的 2026 JAAD 雙篇 Review 整合', title_en:'Photodynamic Therapy (PDT) Complete Guide — from AK and BCC to acne, synthesis of two 2026 JAAD Reviews', cat:'research', tag:'光動力治療', date:'2026-05-23', emoji:'', tag_en:'Photodynamic therapy' },
    { slug:'hairloss-myths',      title:'落髮 / 雄性禿 7 大迷思', title_en:'7 Hair Loss & Male Pattern Baldness Myths', cat:'myth', tag:'落髮', date:'2026-05-03', emoji:'', tag_en:'Hair loss' },
    { slug:'tinea-myths',         title:'香港腳 / 灰指甲 7 大迷思', title_en:'7 Athlete\'s Foot / Nail Fungus Myths', cat:'myth', tag:'足癬', date:'2026-05-03', emoji:'', tag_en:'Tinea' },
    { slug:'contact-dermatitis',  title:'接觸性皮膚炎(過敏 vs 刺激)完整衛教', title_en:'Contact dermatitis', cat:'rx', tag:'接觸性皮膚炎', date:'2026-05-08', emoji:'', tag_en:'Contact dermatitis' },
    { slug:'actinic-keratosis-scc', title:'日光性角化症 AK + 鱗狀細胞癌 SCC 完整衛教', title_en:'Actinic keratosis + cutaneous squamous cell carcinoma', cat:'rx', tag:'皮膚癌', date:'2026-05-08', emoji:'', tag_en:'AK / SCC' },
    { slug:'skin-biopsy-excision', title:'皮膚切片與腫瘤切除手術完整衛教 — 為什麼要切？怎麼切？術後怎麼照顧？', title_en:'Skin biopsy & tumor excision: complete guide', cat:'rx', tag:'處置 / 手術', date:'2026-05-09', emoji:'', tag_en:'Skin biopsy & excision' },
    { slug:'psoriasis-overview',  title:'乾癬完整介紹：症狀、類型、共病、治療選擇、日常照護與健保給付', title_en:'Psoriasis Explained: Symptoms, Types, Related Conditions, Treatment, Daily Care and Taiwan NHI Coverage', cat:'rx', tag:'乾癬', date:'2026-05-09', revised:'2026-11-20', emoji:'', tag_en:'Psoriasis' },
    { slug:'topical-acids-patient', title:'A酸、A醇、杜鵑花酸怎麼選？五大酸類差別與搭配', title_en:'Retinoids, Retinol and Azelaic Acid: Differences and Combinations', cat:'product', tag:'酸類', date:'2026-05-07', emoji:'', tag_en:'Topical acids' },
    { slug:'acne-scar-treatment',   title:'痘疤完整治療指引', title_en:'Acne scar treatment', cat:'rx', tag:'痘疤', date:'2026-05-07', emoji:'', tag_en:'Acne scars' },
    { slug:'alopecia-areata',     title:'圓禿（鬼剃頭）完整衛教', title_en:'Alopecia areata', cat:'rx', tag:'圓禿', date:'2026-05-04', emoji:'', tag_en:'Alopecia areata' },
    { slug:'vitiligo', title:'白斑（Vitiligo）完整衛教', title_en:'Vitiligo', cat:'rx', tag:'白斑', date:'2026-05-07', emoji:'', tag_en:'Vitiligo' },
    { slug:'mpox-care', title:'M 痘（猴痘）皮膚照護', title_en:'Mpox (monkeypox) skin-care complete guide', cat:'rx', tag:'猴痘', date:'2026-05-04', emoji:'', tag_en:'Mpox' },
    { slug:'hidradenitis-suppurativa', title:'化膿性汗腺炎（HS）完整衛教', title_en:'Hidradenitis suppurativa (HS)', cat:'rx', tag:'化膿性汗腺炎', date:'2026-05-04', emoji:'', tag_en:'HS' },
    { slug:'targeted-therapy-skin', title:'標靶藥物（TKI）皮膚副作用', title_en:'Targeted-therapy (TKI) cutaneous side effects', cat:'rx', tag:'標靶藥物', date:'2026-05-04', emoji:'', tag_en:'Targeted therapy skin' },
    { slug:'topical-steroids-guide', title:'外用類固醇完整指南', title_en:'Topical steroids: complete guide', cat:'rx', tag:'外用類固醇', date:'2026-05-04', emoji:'', tag_en:'Topical steroids' },
    { slug:'biologics-overview', title:'皮膚科生物製劑與小分子標靶藥物總覽', title_en:'Dermatology biologics and small-molecule targeted drugs', cat:'rx', tag:'生物製劑', date:'2026-05-04', emoji:'', tag_en:'Biologics' },
    { slug:'skin-whitening-agents', title:'美白成分完整解析', title_en:'Brightening ingredients', cat:'product', tag:'美白', date:'2026-05-04', emoji:'', tag_en:'Whitening agents' },
    { slug:'dermatology-faq', title:'皮膚科 25 個最常見問題', title_en:'25 Most-asked Dermatology Questions', cat:'myth', tag:'常見問題', date:'2026-05-05', emoji:'', tag_en:'FAQ' },
    { slug:'epidermoid-cyst', title:'粉瘤完整衛教', title_en:'Epidermoid cyst', cat:'rx', tag:'粉瘤', date:'2026-05-05', emoji:'', tag_en:'Epidermoid cyst' },
    { slug:'nhi-derm-drugs', title:'皮膚科常用藥物健保規範完整整理', title_en:'Taiwan NHI rules for common dermatology drugs', cat:'rx', tag:'健保規範', date:'2026-05-07', emoji:'', tag_en:'NHI rules' },
    { slug:'laser-dermatology', title:'皮膚科雷射完整對照', title_en:'Dermatologic laser comparison', cat:'rx', tag:'雷射 / 光電', date:'2026-05-05', emoji:'', tag_en:'Laser dermatology' },
    { slug:'prurigo-nodularis', title:'結節性癢疹是什麼？Prurigo nodularis 中文、症狀與治療', title_en:'Prurigo Nodularis: Meaning, Symptoms and Treatment', cat:'rx', tag:'結節性癢疹', date:'2026-05-07', emoji:'', tag_en:'Prurigo Nodularis' },
    { slug:'cutaneous-t-cell-lymphoma', title:'皮膚 T 細胞淋巴瘤(CTCL/MF)完整衛教', title_en:'Cutaneous T-cell lymphoma (CTCL / MF)', cat:'rx', tag:'皮膚淋巴瘤', date:'2026-05-07', emoji:'', tag_en:'CTCL / MF' },
    { slug:'atopic-dermatitis-overview', title:'異位性皮膚炎完整介紹：症狀、診斷、治療、日常照護與健保給付', title_en:'Atopic Dermatitis Explained: Symptoms, Diagnosis, Treatment, Daily Care and Taiwan NHI Coverage', cat:'rx', tag:'異位性皮膚炎', date:'2026-05-03', revised:'2026-11-20', emoji:'', tag_en:'Atopic dermatitis' },
  ];

  // -----------------------------------------------------------------------
  // Article numbering — assign #001-#NNN by chronological publish order
  // (date asc, then array order as tiebreaker for same-day publishes)
  // -----------------------------------------------------------------------
  // -----------------------------------------------------------------------
  // Publish state — admin can mark an article {unpublished:true} in the
  // catalog above to hide it from the live site (listings, sitemap, feeds,
  // related-articles, offline precache) without deleting. Admin can still
  // open and edit it normally. Direct URL still resolves but the article
  // gets a banner injected on initBlog().
  // -----------------------------------------------------------------------
  DN.isPublished = function (slug) {
    if (!slug) return true;
    var a = (DN.ARTICLES || []).find(function (x) { return x.slug === slug; });
    return !(a && a.unpublished);
  };
  DN.publishedArticles = function () {
    return (DN.ARTICLES || []).filter(function (a) { return !a.unpublished; });
  };
  DN.unpublishedSlugs = function () {
    return (DN.ARTICLES || []).filter(function (a) { return a.unpublished; }).map(function (a) { return a.slug; });
  };

  // Inject "本文暫時下架" banner at top of article body when the current
  // article is marked unpublished. Banner is visible to anyone who lands
  // on the direct URL (e.g. via bookmark). Unlisting is not access control.
  DN.injectUnpublishedBanner = function () {
    try {
      var slug = DN.currentSlug && DN.currentSlug();
      if (!slug) return;
      if (DN.isPublished(slug)) return;
      if (document.getElementById('dn-unpub-banner')) return;
      var b = document.createElement('div');
      b.id = 'dn-unpub-banner';
      b.style.cssText = 'position:sticky;top:0;z-index:60;background:#fef3c7;border-bottom:2px solid #ca8a04;color:#7c4a03;padding:10px 18px;font-size:13.5px;font-weight:600;text-align:center;font-family:Inter,"Noto Sans TC",sans-serif;line-height:1.6';
      b.setAttribute('data-zh', '⚠️ 本文目前已暫時下架，未列入公開文章目錄。持有直接連結仍可開啟此頁。');
      b.setAttribute('data-en', '⚠️ This article is currently unpublished and excluded from the article directory. A direct link can still open this page.');
      b.textContent = '⚠️ 本文目前已暫時下架，未列入公開文章目錄。持有直接連結仍可開啟此頁。';
      var first = document.body.firstElementChild;
      document.body.insertBefore(b, first);
      // Also add noindex meta if not already there
      if (!document.querySelector('meta[name="robots"][content*="noindex"]')) {
        var m = document.createElement('meta');
        m.name = 'robots';
        m.content = 'noindex,nofollow';
        document.head.appendChild(m);
      }
    } catch (e) { /* ignore */ }
  };

  // -----------------------------------------------------------------------
  // Hide hardcoded homepage / blog-index article cards AND topic chips for
  // unpublished articles. Implemented via <style> injection so the rules
  // carry !important and reliably override per-element inline styles.
  // -----------------------------------------------------------------------
  DN.hideUnpublishedCards = function () {
    try {
      var slugs = DN.unpublishedSlugs();
      if (!slugs.length) return;
      if (document.getElementById('dn-unpub-css')) {
        document.getElementById('dn-unpub-css').remove();
      }
      var css = '';
      slugs.forEach(function (s) {
        // Article cards on homepage / blog index
        css += 'a.article-list-item[href="/blog/' + s + '"]{display:none!important}\n';
        css += 'a.article-list-item[href="/blog/' + s + '.html"]{display:none!important}\n';
        // Topic chips on homepage (chip strip) — direct child of flex
        // container, not inside prose. Hide any link to the unpublished slug
        // EXCEPT inside header/main-prose (so admin-internal links stay).
        css += 'a[href="/blog/' + s + '"]:not(article a):not(.prose a):not(header a):not(blockquote a){display:none!important}\n';
      });
      var styleEl = document.createElement('style');
      styleEl.id = 'dn-unpub-css';
      styleEl.textContent = css;
      (document.head || document.documentElement).appendChild(styleEl);
    } catch (e) { /* ignore */ }
  };

  // Eagerly inject hide-unpublished CSS as soon as blog-shared.js finishes
  // parsing — DN.ARTICLES is already defined by then. This means hidden
  // cards never paint, even before DOMContentLoaded.
  try { DN.hideUnpublishedCards(); } catch (e) { /* ignore */ }

  // -----------------------------------------------------------------------
  // Reading progress tracker (localStorage) — auto-mark on article view
  // Provides DN.markRead, DN.getReadSlugs, DN.getReadCount, DN.resetRead
  // -----------------------------------------------------------------------
  DN.READ_KEY = 'dn-read-articles-v1';

  DN.getReadSlugs = function () {
    try {
      var raw = localStorage.getItem(DN.READ_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      return Array.isArray(arr) ? arr : [];
    } catch (e) { return []; }
  };

  DN.markRead = function (slug) {
    if (!DN.publishedArticles().some(function (article) { return article.slug === slug; })) return;
    var slugs = DN.getReadSlugs();
    if (slugs.indexOf(slug) !== -1) return;
    slugs.push(slug);
    try {
      localStorage.setItem(DN.READ_KEY, JSON.stringify(slugs));
      // Notify any active progress widgets
      window.dispatchEvent(new CustomEvent('dn-read-updated'));
      var totalRead = DN.getReadCount();
      if (typeof gtag === 'function') {
        try {
          gtag('event', 'article_read', {
            slug: slug,
            total_read: totalRead,
            page_path: location.pathname
          });
          // Milestones
          if (totalRead === 5 || totalRead === 10 || totalRead === 20 || totalRead === DN.totalArticles) {
            gtag('event', 'reading_milestone', { milestone: totalRead, total: DN.totalArticles });
          }
        } catch (e) {}
      }
    } catch (e) {}
  };

  DN.getReadCount = function () {
    var published = new Set(DN.publishedArticles().map(function (article) { return article.slug; }));
    return new Set(DN.getReadSlugs().filter(function (slug) { return published.has(slug); })).size;
  };

  DN.resetRead = function () {
    try { localStorage.removeItem(DN.READ_KEY); window.dispatchEvent(new CustomEvent('dn-read-updated')); } catch (e) {}
  };

  // Catalog dates are ISO YYYY-MM-DD strings, so lexical order is chronological.
  // Avoid starting the locale collator while the first screen is rendering.
  DN.compareDates = function (a, b) {
    a = a || '';
    b = b || '';
    return a < b ? -1 : a > b ? 1 : 0;
  };

  DN.numberMap = (function () {
    var sorted = (DN.ARTICLES || []).slice()
      .map(function (a, i) { return { slug: a.slug, date: a.date || '', _orig: i }; })
      .sort(function (a, b) {
        return DN.compareDates(a.date, b.date) || (a._orig - b._orig);
      });
    var map = {};
    sorted.forEach(function (a, i) {
      map[a.slug] = String(i + 1).padStart(3, '0');
    });
    return map;
  })();
  DN.getArticleNumber = function (slug) {
    return DN.numberMap[slug] || null;
  };
  // Stable article identifiers include historical entries; public progress does
  // not require reading an unlisted or removed article to reach completion.
  DN.totalArticles = DN.publishedArticles().length;

  DN.currentSlug = function () {
    const m = location.pathname.match(/\/blog\/([a-z0-9-]+)(?:\.html)?\/?$/i);
    return m ? m[1] : null;
  };

  // -----------------------------------------------------------------------
  // Reading time + last-reviewed badge — injected at top of article hero
  // (right before the disclaimer or right after the H1 lead paragraph)
  // -----------------------------------------------------------------------
  // Article reading UI helpers live in blog-article-reading(.min).js and load on article pages only.
  DN.ensureArticleReadingBundle = function () {
    if (DN.addReadingMeta && DN.addInlineTOC && DN.addFontSizer) return Promise.resolve();
    if (!DN._articleReadingBundleLoading) {
      // CODE_REVIEW — reset promise cache on failure (see ensureArticleVisualBundle).
      DN._articleReadingBundleLoading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = '/blog/blog-article-reading.min.js?v=202612071200';
        s.defer = true;
        s.onload = resolve;
        s.onerror = reject;
        document.head.appendChild(s);
      }).catch(function (err) {
        DN._articleReadingBundleLoading = null;
        throw err;
      });
    }
    return DN._articleReadingBundleLoading;
  };

  // Legacy disabled article controls were removed to keep the shared runtime small.

  // R32: Lazy-load audit - patch any non-eager <img> missing loading attr.
  DN.lazyLoadAudit = function () {
    var imgs = document.querySelectorAll('img:not([loading]):not([data-no-lazy])');
    imgs.forEach(function (img, i) {
      // Skip first image (likely above fold / LCP candidate) unless explicitly fetchpriority="low"
      if (i === 0 && !img.hasAttribute('fetchpriority')) {
        img.setAttribute('fetchpriority', 'high');
      } else {
        img.setAttribute('loading', 'lazy');
        img.setAttribute('decoding', 'async');
      }
    });
  };

  // Article footer helpers live in blog-article-footer(.min).js and load on demand.
  DN.ensureArticleFooterBundle = function () {
    if (DN.addRelatedArticles && DN.addAuthorBio) return Promise.resolve();
    if (!DN._articleFooterBundleLoading) {
      // CODE_REVIEW — reset promise cache on failure.
      DN._articleFooterBundleLoading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = '/blog/blog-article-footer.min.js?v=202612071200';
        s.defer = true;
        s.onload = resolve;
        s.onerror = reject;
        document.head.appendChild(s);
      }).catch(function (err) {
        DN._articleFooterBundleLoading = null;
        throw err;
      });
    }
    return DN._articleFooterBundleLoading;
  };

  // Reads dates from DN.ARTICLES catalog by matching href slug.
  // 2026-05-16 — DN.TDA_GUIDELINE + DN.addTDALink removed (dead code).
  // The TDA-link block was never called from initBlog or any HTML; the
  // 「官方資源」 section is now hand-authored at the end of each article body
  // instead. Saved ~2.4 KB minified from the shared runtime.

  // §86 醫療法保護 — auto-inject medical-disclaimer block at end of article
  // (resident-grade safety wording per agent research)
  // -----------------------------------------------------------------------
  // -----------------------------------------------------------------------
  // Clinical calculators live in blog-calculators(.min).js and are loaded on demand.
  DN.ensureCalculatorBundle = function () {
    if (DN.injectDLQI && DN.injectSCORAD) return Promise.resolve();
    if (!DN._calculatorBundleLoading) {
      // CODE_REVIEW — reset promise cache on failure.
      DN._calculatorBundleLoading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = '/blog/blog-calculators.min.js?v=202612071200';
        s.defer = true;
        s.onload = resolve;
        s.onerror = reject;
        document.head.appendChild(s);
      }).catch(function (err) {
        DN._calculatorBundleLoading = null;
        throw err;
      });
    }
    return DN._calculatorBundleLoading;
  };

  // A calculator may arrive after native fragment navigation has already run.
  // Align only that requested late block, while the reader has not interacted.
  DN.prepareRequestedCalculatorScroll = function () {
    var fragment = location.hash || '';
    var noop = function () {};
    if (!/^#dn-[a-z0-9-]+$/.test(fragment) || (window.scrollY || 0) !== 0 ||
        document.getElementById(fragment.slice(1))) return noop;
    var done = false, mounted = false, framePending = false, observer = null, expiry = null;
    var signals = ['wheel', 'touchmove', 'keydown', 'pointerdown', 'hashchange', 'pagehide'];
    function cancel() {
      if (done) return;
      done = true;
      signals.forEach(function (name) { window.removeEventListener(name, cancel); });
      window.removeEventListener('scroll', schedule);
      if (observer) observer.disconnect();
      if (expiry !== null) window.clearTimeout(expiry);
    }
    function align() {
      framePending = false;
      if (done) return;
      var target = document.getElementById(fragment.slice(1));
      if (location.hash !== fragment || !target || !target.classList.contains('dn-calc') ||
          document.visibilityState === 'hidden') { cancel(); return; }
      var rect = target.getBoundingClientRect();
      if (Math.abs(rect.top - 80) > 1) {
        window.scrollTo({ top: Math.max(0, rect.top + (window.scrollY || 0) - 80), behavior: 'instant' });
      }
    }
    function schedule() {
      if (done || !mounted || framePending) return;
      framePending = true;
      if (typeof window.requestAnimationFrame === 'function') {
        window.requestAnimationFrame(function () { window.requestAnimationFrame(align); });
      } else { align(); }
    }
    signals.forEach(function (name) { window.addEventListener(name, cancel, { passive: true }); });
    return function finish(success) {
      if (done || mounted) return;
      if (!success) { cancel(); return; }
      mounted = true;
      // Native anchor scrolling and deferred layout can both follow insertion.
      // Observe only this initial destination, with a hard lifetime and input
      // cancellation; ordinary reading/history positions never enter here.
      window.addEventListener('scroll', schedule, { passive: true });
      if (typeof window.ResizeObserver === 'function' && document.body) {
        observer = new window.ResizeObserver(schedule);
        observer.observe(document.body);
      }
      expiry = window.setTimeout(cancel, 2000);
      schedule();
    };
  };

  DN.injectCalculatorByName = function (name) {
    var CALC_FN = {
      SCORAD: DN.injectSCORAD, EASI: DN.injectEASI, POEM: DN.injectPOEM,
      PASI: DN.injectPASI, NAPSI: DN.injectNAPSI,
      SALT: DN.injectSALT, HairScale: DN.injectHairScale,
      UAS7: DN.injectUAS7,
      GAGS: DN.injectGAGS, MASI: DN.injectMASI,
      Hurley: DN.injectHurley, IHS4: DN.injectIHS4,
      Fitzpatrick: DN.injectFitzpatrick,
      VAS: DN.injectVASPruritus,
      IGA: DN.injectIGA,
      ASIS: DN.injectASIS,
      VASI: DN.injectVASI,
      DLQI: DN.injectDLQI
    };
    var fn = CALC_FN[name];
    if (typeof fn !== 'function') return;
    DN._forceInject = true;
    try {
      fn();
    } catch (e) {
      // CODE_REVIEW — was silently swallowed. A calculator render
      // error means an article's tool doesn't show up, which the user
      // notices immediately. Surface to console (guarded to prod
      // hosts to avoid noisy local-dev) without crashing the page.
      if (location.hostname.indexOf('chendermatologist.com') !== -1 ||
          location.hostname === 'localhost') {
        try { console.warn('[DN] Calculator ' + name + ' failed to render:', e); } catch (_) {}
      }
    }
    DN._forceInject = false;
  };

  DN.isLocalStaticHost = function () {
    return /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);
  };

  DN.articleUrlForRuntime = function (slug) {
    return (DN.detectLang() === 'en' ? '/en/blog/' : DN.isHansMirror() ? DN.HANS_PREFIX + '/blog/' : '/blog/') + slug + (DN.isLocalStaticHost() ? '.html' : '');
  };

  // I11 — Tell the SW to precache the N most recent published articles when
  // idle. Lets future navigation be instant + works offline. (The curated
  // 熱門推薦 list that used to lead this list was retired 2026-10-17.)
  DN.precacheArticles = function (n) {
    if (!('serviceWorker' in navigator) || !navigator.serviceWorker.controller) return;
    var connection = navigator.connection;
    if (navigator.onLine === false || (connection &&
        (connection.saveData || /^(slow-)?2g$/.test(connection.effectiveType)))) return;
    var limit = Number.isInteger(n) && n > 0 ? Math.min(n, 20) : 10;
    var published = DN.publishedArticles();
    var urls = [];
    var seen = {};
    published.slice()
      .sort(function (a, b) { return DN.compareDates(b.date, a.date); })
      .forEach(function (a) {
        if (!seen[a.slug] && urls.length < limit) {
          seen[a.slug] = 1;
          urls.push(DN.articleUrlForRuntime(a.slug));
        }
      });
    try {
      navigator.serviceWorker.controller.postMessage({ type: 'PRECACHE', urls: urls });
    } catch (e) {}
  };

  // Homepage / article-hub helpers live in blog-hub(.min).js and load on demand.
  DN.ensureHubBundle = function () {
    if (DN.bindArticleHub) return Promise.resolve();
    if (!DN._hubBundleLoading) {
      // CODE_REVIEW — reset promise cache on failure.
      DN._hubBundleLoading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = '/blog/blog-hub.min.js?v=202612071200';
        s.defer = true;
        s.onload = resolve;
        s.onerror = reject;
        document.head.appendChild(s);
      }).catch(function (err) {
        DN._hubBundleLoading = null;
        throw err;
      });
    }
    return DN._hubBundleLoading;
  };

  // Article font-size adjuster lives in blog-article-reading(.min).js.

  // -----------------------------------------------------------------------

  // Content feedback button — replaces "LINE consult" pattern with mailto
  // For residents who don't run a clinic — feedback goes to gmail
  // -----------------------------------------------------------------------
  // Subscribe-to-notifications opt-in card. Only visible when:
  //   1. Browser supports PushManager + Notification API
  // ─────────────────────────────────────────────────────────────────────
  // Visible "Buy Me a Coffee" tip CARD (separate from the floating button).
  // Renders inline at the article footer per user spec.
  // ─────────────────────────────────────────────────────────────────────
  DN.SUPPORT_URL = '/support';
  DN.ensureSupportBundle = function () {
    if (DN.injectSupportUI) return Promise.resolve();
    if (!DN._supportBundleLoading) {
      DN._supportBundleLoading = new Promise(function (resolve, reject) {
        var script = document.createElement('script');
        script.src = '/blog/blog-support.min.js?v=202612071200';
        script.onload = function () {
          if (typeof DN.injectSupportUI === 'function') resolve();
          else reject(new Error('Support bundle unavailable'));
        };
        script.onerror = reject;
        document.head.appendChild(script);
      }).catch(function (error) {
        DN._supportBundleLoading = null;
        throw error;
      });
    }
    return DN._supportBundleLoading;
  };
  DN.injectBMC = function () {
    // Pages that carry data-dn-no-support (the About page, owner request
    // 2026-10-20) skip the support card and never fetch its bundle.
    if (!DN.SUPPORT_URL || document.querySelector('[data-dn-no-support]')) return Promise.resolve();
    return DN.ensureSupportBundle().then(function () { DN.injectSupportUI(); }).catch(function () {
      // Optional footer UI may fail offline; the static support link remains.
    });
  };

  // -----------------------------------------------------------------------
  // Sticky bottom CTA bar — mobile-only fixed bar
  // Compliance: no booking, no clinic, no phone — only educational nav
  // (找衛教文章 / 量表計算器 / 詞彙)
  // -----------------------------------------------------------------------
  DN.addStickyCTA = function () {
    if (document.getElementById('dn-sticky-cta')) return;
    var pagePath = location.pathname.replace(/^\/en(?=\/|$)/, '').replace(/\/$/, '').replace(/\.html$/, '');
    if (pagePath === '/about' || pagePath.startsWith('/admin')) return;
    var isEn = DN.detectLang() === 'en';
    var prefix = isEn ? '/en' : '';
    var isExam = !isEn && /^\/exam(?:\/|$)/.test(pagePath);
    var mobile = window.matchMedia && window.matchMedia('(max-width: 767px)');
    var lastY = null;

    var bar = document.createElement('div');
    bar.id = 'dn-sticky-cta';
    bar.setAttribute('aria-label', isEn ? 'Quick navigation' : '快速操作工具列');
    bar.style.cssText =
      'position:fixed;bottom:0;left:0;right:0;z-index:50;display:grid;grid-template-columns:1fr 1fr 1fr;' +
      'background:var(--dn-cta-bg);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);' +
      'border-top:1px solid var(--border, #dcd5c8);box-shadow:0 -4px 20px -8px rgba(77,99,88,.2);' +
      'padding-bottom:env(safe-area-inset-bottom);' +
      'transform:translateY(0);transition:transform .25s ease';
    // [href, data-cta, zh, en, label zh, label en, icon paths]
    var items = [
      [prefix || '/', 'home', '首頁', 'Home', '首頁', 'Home',
        '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>'],
      // /exam pages: the middle entry leads to the exam hub instead of the article list.
      isExam ? ['/exam', 'exam', '專科考試', '', '專科考試', '',
        '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>']
        : [prefix + '/blog', 'latest', '最新文章', 'Latest', '最新文章', 'Latest articles',
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="15" y2="17"/>'],
      [prefix + '/about', 'about', '關於我', 'About', '關於我', 'About',
        '<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v2"/>']
    ];
    bar.innerHTML = items.map(function (it) {
      return '<a href="' + it[0] + '" data-cta="' + it[1] + '" aria-label="' + (isEn ? it[5] : it[4]) + '">' +
        '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + it[6] + '</svg>' +
        '<span' + (it[3] ? ' data-zh="' + it[2] + '" data-en="' + it[3] + '"' : '') + '>' + (isEn ? it[3] : it[2]) + '</span></a>';
    }).join('');

    var style = document.createElement('style');
    style.id = 'dn-sticky-cta-css';
    style.textContent =
      '#dn-sticky-cta{ --dn-cta-bg:rgba(250,247,242,.96);--dn-cta-ink:#4d6358;--dn-cta-hover:#f5f1eb;--dn-cta-active:#f1ece4 }' +
      ':root[data-theme="dark"] #dn-sticky-cta{ --dn-cta-bg:rgba(31,28,23,.96);--dn-cta-ink:#c9d6cc;--dn-cta-hover:#2b2721;--dn-cta-active:#35302a }' +
      '#dn-sticky-cta a{ display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:9px 4px;text-decoration:none;color:var(--dn-cta-ink);font-size:11px;font-weight:700 }' +
      '#dn-sticky-cta a+a{ border-left:1px solid var(--border, #dcd5c8) }' +
      '#dn-sticky-cta a:hover{ background:var(--dn-cta-hover) }' +
      '#dn-sticky-cta a:active{ background:var(--dn-cta-active) }' +
      '@media (min-width: 768px){ #dn-sticky-cta{ display:none !important } body.dn-has-sticky-cta{ padding-bottom:0 !important } }' +
      '@media (max-width: 767px){ body.dn-has-sticky-cta{ padding-bottom:64px } }';
    document.head.appendChild(style);
    document.body.appendChild(bar);
    document.body.classList.add('dn-has-sticky-cta');

    // Auto-hide on scroll-down, show on scroll-up (mobile reading mode).
    // Always reveal at the very top + when nearly at page bottom.
    var ticking = false;
    function isMobile() { return mobile ? mobile.matches : window.innerWidth < 768; }
    function onScroll() {
      ticking = false;
      if (!isMobile()) {
        lastY = null;
        bar.style.transform = 'translateY(0)';
        return;
      }
      var y = window.scrollY || 0;
      var dy = lastY == null ? 0 : y - lastY;
      var nearBottom = (window.innerHeight + y) >= (document.documentElement.scrollHeight - 80);
      if (y < 120 || nearBottom) {
        bar.style.transform = 'translateY(0)';
      } else if (dy > 6) {
        bar.style.transform = 'translateY(110%)'; // hide
      } else if (dy < -6) {
        bar.style.transform = 'translateY(0)'; // show
      }
      lastY = y;
    }
    function scheduleUpdate() {
      if (!isMobile()) { lastY = null; return; }
      if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
    }
    // Read geometry after startup DOM writes, and only for the visible toolbar.
    window.addEventListener('scroll', scheduleUpdate, { passive: true });
    window.addEventListener('resize', function () {
      lastY = null;
      bar.style.transform = 'translateY(0)';
      scheduleUpdate();
    }, { passive: true });
    scheduleUpdate();

    // Track CTA clicks
    if (typeof gtag === 'function') {
      bar.querySelectorAll('a[data-cta]').forEach(function (a) {
        a.addEventListener('click', function () {
          try { gtag('event', 'sticky_cta_click', { cta: a.dataset.cta, page_path: location.pathname }); } catch (e) {}
        });
      });
    }
  };

  // -----------------------------------------------------------------------
  // 中段內嵌 CTA — auto-injected after 50% of article H2's
  // (research-backed: internal CTA from broad-question content → consult)
  // -----------------------------------------------------------------------
  // Legacy inline CTA injection removed; calculator CTAs now live in the article footer/tool flow.

  DN.bindGAEvents = function () {
    if (DN._gaEventsBound) return;
    DN._gaEventsBound = true;
    function fire(name, params) {
      try { gtag('event', name, params || {}); } catch (e) { /* ignore */ }
    }
    // (Removed for compliance) Booking-related CTA tracking — site no longer
    // includes any booking, appointment, or hospital-affiliation links.
    // Language and article navigation use the loader's single delegated
    // language_toggle / select_content contract, including English mirrors.
    // Outbound links exclude query strings and fragments. Internal article
    // navigation is handled once by the loader's select_content event.
    document.addEventListener('click', function (e) {
      var target = e.target;
      if (!target || !target.closest) return;

      // Outbound link — any <a> pointing off-host.
      var a = target.closest('a[href]');
      if (!a) return;
      var href = a.getAttribute('href') || '';
      // Delegation covers the feedback/subscription links inserted after boot.
      if (href.indexOf('mailto:') === 0) fire('email_click', { page_path: location.pathname });
      if (a.hasAttribute && a.hasAttribute('data-subscribe-link')) {
        fire('newsletter_subscribe_click', { method: 'mailto', page_path: location.pathname });
      }
      if (/\/(feed|atom)\.xml$/.test(href)) {
        fire('rss_subscribe_click', { feed: href, page_path: location.pathname });
      }
      if (!/^https?:\/\//i.test(href)) return;  // relative / mailto / tel
      try {
        var u = new URL(href, location.href);
        if (u.host === location.host) return;
        fire('outbound_click', {
          destination: u.origin + u.pathname,
          host: u.host,
          page_path: location.pathname,
        });
      } catch (err) { /* malformed URL — skip */ }
    }, { passive: true });
    // Track 75% scroll depth on articles (reading completion proxy)
    if (document.querySelector('article.prose, article .prose, article #proseZh')) {
      let fired = false;
      window.addEventListener('scroll', function () {
        if (fired) return;
        const h = document.documentElement;
        const pct = (h.scrollTop + h.clientHeight) / h.scrollHeight;
        if (pct >= 0.75) {
          fired = true;
          fire('article_75pct', { page_path: location.pathname });
        }
      }, { passive: true });
    }
  };

  // DN.markNewArticles moved to blog-hub.js (only fires on card list pages).

  DN.bindWebVitals = function () {
    if (DN._webVitalsBound) return;
    // CODE_REVIEW Tier 1A — official GoogleChrome/web-vitals library
    // (attribution build) loaded via <script defer src="/assets/
    // web-vitals.iife.js">. Replaces ~85 lines of hand-rolled
    // PerformanceObserver code with:
    //   • bfcache restore handling (re-fires with new metric id)
    //   • Cross-browser parity (Chromium / Firefox / Safari)
    //   • `.attribution` timing breakdowns for local diagnostics.
    //     Third-party events omit DOM selectors and resource URLs.
    //   • Standardized algorithm matching the CrUX dataset.
    var lib = window.webVitals;
    if (!lib) {
      // <script defer> hasn't finished loading yet. Retry once.
      setTimeout(function () {
        if (window.webVitals) DN.bindWebVitals();
      }, 800);
      return;
    }
    DN._webVitalsBound = true;
    function send(metric) {
      try {
        var attr = metric.attribution || {};
        var params = {
          event_category: 'Web Vitals',
          event_label: metric.id,
          // CLS is unitless; scale to ms-equivalent for GA4.
          value: Math.round(metric.name === 'CLS' ? metric.value * 1000 : metric.value),
          metric_rating: metric.rating,       // good / needs-improvement / poor
          metric_delta: metric.delta,
          navigation_type: metric.navigationType,
          non_interaction: true,
        };
        // Send timing/count diagnostics only; DOM selectors and resource URLs stay local.
        if (metric.name === 'LCP') {
          params.lcp_ttfb = Math.round(attr.timeToFirstByte || 0);
          params.lcp_render_delay = Math.round(attr.elementRenderDelay || 0);
        } else if (metric.name === 'CLS') {
          params.cls_time = Math.round(attr.largestShiftTime || 0);
        } else if (metric.name === 'INP') {
          if (['pointer','keyboard'].indexOf(attr.interactionType) !== -1) params.inp_type = attr.interactionType;
          params.inp_input_delay = Math.round(attr.inputDelay || 0);
          params.inp_processing = Math.round(attr.processingDuration || 0);
          params.inp_presentation = Math.round(attr.presentationDelay || 0);
        }
        gtag('event', metric.name, params);
      } catch (e) { /* ignore */ }
    }
    try { lib.onLCP(send); } catch (e) {}
    try { lib.onCLS(send); } catch (e) {}
    try { lib.onINP(send); } catch (e) {}
    try { lib.onFCP(send); } catch (e) {}
    try { lib.onTTFB(send); } catch (e) {}
  };


  // -----------------------------------------------------------------------
  // 文章快速查找 — search + disease tag chips, auto-injected to #dn-hub
  // -----------------------------------------------------------------------
  // Disease/topic tag catalog and article-hub binding live in blog-hub(.min).js.

  DN.initBlog = function (opts) {
    DN.injectKeyFactCSS();
    DN.injectChartScrollCSS();
    opts = opts || {};
    let curLang = DN.detectLang();

    function apply(lang) {
      curLang = lang;
      DN.applyTextOnly(lang);
      const isZh = (lang !== 'en');
      const ze = document.getElementById(opts.proseZh || 'proseZh');
      const en = document.getElementById(opts.proseEn || 'proseEn');
      // Two article patterns supported:
      //   (A) Older: proseEn contains a separately-rendered English mirror →
      //       toggle visibility of ze/en.
      //   (B) Newer: proseZh has data-zh + data-en on every block; proseEn is
      //       empty or absent. applyTextOnly() does an in-place swap, so we
      //       must KEEP proseZh visible regardless of language.
      const enHasContent = !!(en && en.children && en.children.length > 0);
      if (enHasContent) {
        if (ze) ze.style.display = isZh ? '' : 'none';
        en.style.display = isZh ? 'none' : '';
      }
      if (typeof opts.onChange === 'function') opts.onChange(lang);
    }

    // F1 INP optimization: split init into critical (immediate) vs deferred (idle)
    // Reduces long-task blocking during first interaction window.
    var idle = window.requestIdleCallback || function (cb) { return setTimeout(cb, 1); };
    // ─── Critical (visual / first-interaction) ───
    DN.injectMobileMenu();
    DN.bindLangToggle(apply);
    apply(curLang);
    DN.initHansMirror();
    DN.initLangSuggest();
    DN.addReadingProgress();

    // CODE_REVIEW — initCmdK builds the entire search index, injects
    // ~30-line <style>, builds the overlay DOM, and attaches global
    // keydown + click listeners. That's the biggest INP contributor
    // during first-paint. Moved to idle queue with a bootstrap so the
    // search button still works instantly on first click.
    //
    // Bootstrap strategy:
    //   - Pre-bind a one-shot capture on document for the search button
    //     and Cmd+K / `/` shortcut.
    //   - On first trigger, synchronously run initCmdK() (idempotent
    //     via its `dn-cmdk-style` early return) then dispatch openSearch.
    //   - Idle queue still runs initCmdK at idle so the second click is
    //     no-bootstrap-cost.
    var cmdkReady = false;
    function ensureCmdK() {
      if (!cmdkReady) {
        DN.initCmdK();
        cmdkReady = true;
      }
    }
    function bootstrapClick(e) {
      var btn = e.target.closest && e.target.closest(NAV_SEARCH_SELECTOR);
      if (btn) {
        e.preventDefault();
        ensureCmdK();
        DN.openSearch && DN.openSearch();
      }
    }
    function bootstrapKey(e) {
      // Once initialized, the modal's own key handler owns the toggle.
      // Otherwise this handler opens it and the next handler closes it again.
      if (cmdkReady) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        ensureCmdK();
        DN.openSearch && DN.openSearch();
      } else if (e.key === '/' &&
                 document.activeElement &&
                 document.activeElement.tagName !== 'INPUT' &&
                 document.activeElement.tagName !== 'TEXTAREA') {
        e.preventDefault();
        ensureCmdK();
        DN.openSearch && DN.openSearch();
      }
    }
    document.addEventListener('click', bootstrapClick, { capture: true });
    document.addEventListener('keydown', bootstrapKey);
    // Schedule the real init for idle — once it runs, the bootstrap
    // handlers above stay attached but each call's `if (!cmdkReady)`
    // gate becomes a no-op. initCmdK is internally idempotent too.
    idle(function () { ensureCmdK(); }, { timeout: 800 });

    // 2026-05-17 — wire up the SearchAction declared in WebSite JSON-LD.
    // Google's sitelinks search box sends users to /?q=keyword. Auto-open
    // Cmd+K and seed the query so the contract is honored.
    try {
      var qp = new URLSearchParams(location.search).get('q');
      if (qp && qp.trim()) {
        // ?q= flow needs cmdk RIGHT NOW (not at idle) so the user sees
        // the search panel open with their query pre-filled on first paint.
        ensureCmdK();
        setTimeout(function () {
          DN.openSearch && DN.openSearch();
          var inp = document.getElementById('dn-cmdk-input');
          if (inp) {
            inp.value = qp;
            inp.dispatchEvent(new Event('input', { bubbles: true }));
          }
        }, 50);
      }
    } catch (e) { /* ignore */ }
    DN.injectUnpublishedBanner();
    DN.hideUnpublishedCards();
    // ─── Deferred (no first-paint impact) ───
    idle(function () { DN.injectBMC(); }, { timeout: 1200 });
    idle(function () { DN.addScrollToTop(); }, { timeout: 1500 });
    idle(function () { DN.bindRevealOnScroll(); }, { timeout: 800 });
    idle(function () { DN.prefetchOnIdle(); }, { timeout: 2500 });
    idle(function () { DN.bindViewTransitions(); }, { timeout: 1500 });
    idle(function () { DN.initDarkMode(); }, { timeout: 1500 });
    // 2026-05-07 — bottom-right floating push-bell ("提醒") removed per user.
    // Push subscription is still wired (sw.js handler stays); users who want
    // it can opt in from a future settings page.
    idle(function () { DN.precacheArticles && DN.precacheArticles(8); }, { timeout: 6000 });

    // Article-only enhancements (auto-detect via .prose presence).
    // Match articles whose <article> root has .prose, OR has a .prose descendant,
    // OR uses #proseZh. NOT matched by homepage (which has article.max-w-3xl
    // without .prose class).
    var hasArticleProse = document.getElementById('proseZh') || document.querySelector('article.prose') || document.querySelector('article .prose');
    if (hasArticleProse) {
      // Reading UI is article-only and split out of the shared runtime.
      DN.ensureArticleReadingBundle().then(function () {
        DN.addReadingMeta && DN.addReadingMeta();
        DN.addInlineTOC && DN.addInlineTOC();
        // 2026-05-08 ? ?? TOC (left-side fixed) disabled per user. The inline
        // collapsible TOC at the top of each article is enough; having both was
        // confusing ("?????????????????????").
        DN.addFloatingTOC && DN.addFloatingTOC();
        DN.addFontSizer && DN.addFontSizer();
        try { DN.applyTextOnly(curLang); } catch (e) {}
        idle(function () { DN.bindScrollMemory && DN.bindScrollMemory(); }, { timeout: 1500 });
      }).catch(function () {});
      idle(function () {
        DN.ensureArticleVisualBundle().then(function () {
          DN.injectArticleHero();
          DN.enhanceArticleImages();
          try { DN.applyTextOnly(curLang); } catch (e) {}
        }).catch(function () {});
      }, { timeout: 1500 });
      // 2026-05-17 perf — gate the 100 KB diagrams bundle on a static
      // slug allow-list (kept in sync with blog-diagrams.js MED_DIAGRAM_MAP)
      // so articles without diagrams don't pay for the bundle. ~21 articles
      // saved ~100 KB each before this change.
      if (DN.DIAGRAM_SLUGS && DN.DIAGRAM_SLUGS.indexOf(DN.currentSlug && DN.currentSlug()) !== -1) {
        idle(function () {
          DN.ensureArticleReadingBundle().then(function () {
            DN.injectMedDiagrams && DN.injectMedDiagrams();
          }).catch(function () {});
        }, { timeout: 2000 });
      }
      // Floating BMC button disabled — replaced by the visible tip CARD
      // (DN.injectTipCard) at article footer with Ko-fi + 街口 side-by-side.
      // Word count is built atomically with reading metadata in the reading bundle.
      // Giscus remains an article-only footer enhancement.
      idle(function () {
        DN.ensureArticleFooterBundle().then(function () {
          DN.injectGiscus && DN.injectGiscus();
          try { DN.applyTextOnly(curLang); } catch (e) {}
        }).catch(function () {});
      }, { timeout: 1800 });
      // 2026-05-08 — PDF / 列印 download button removed per user (overlapped font sizer + back-to-top).
      // idle(function () { DN.injectPdfButton && DN.injectPdfButton(); }, { timeout: 1800 });
      // 2026-05-07 — article-footer email newsletter card disabled per user.
      // The homepage newsletter already covers this surface; prompting again
      // at every article end was noisy.
      // idle(function () { DN.injectNewsletterCard && DN.injectNewsletterCard(); }, { timeout: 4500 });

      // Per-article calculator priority lives in blog-calculators.js
      // (DN.CALC_ORDER + DN.autoInjectCalculators) — keeps the per-slug data
      // table out of the shared first-paint runtime.

      // Article-footer order (top → bottom, per user spec 2026-05-08;
      // share toolbar, feedback link and legal disclaimer removed 2026-10-16):
      //   ↓ Official sources / authoritative guidelines (in article body)
      //   ↓ References (in article body)
      //   1. 計算器(single, injected last so it sits CLOSEST to article)
      //   2. 你可能會想看(RelatedArticles)
      //   3. 關於作者(AuthorBio)
      //   4. 贊助本站(injectBMCFooter — runs at site-footer level)
      //   5. 頁面底部(static <footer>)
      // All inject via article.parentNode.insertBefore(box, article.nextSibling)
      // — which means each call pushes earlier-injected boxes further down. To
      // achieve the desired top-to-bottom order, we call in REVERSE order
      // (AuthorBio first → Calculator last).
      // 2026-05-08 — DN.injectNextReads (繼續閱讀) removed per user; the single
      // RelatedArticles block already covers "what to read next".
      idle(function () {
        DN.ensureArticleFooterBundle().then(function () {
          DN.addAuthorBio();
          DN.addRelatedArticles();
          try { DN.applyTextOnly(curLang); } catch (e) {}
        }).catch(function () {});
      }, { timeout: 1500 });
      // Calculator goes LAST (so it ends up immediately under the article).
      // 2026-05-17 perf — gate the 57 KB calculators bundle on a static
      // slug allow-list (kept in sync with blog-calculators.js CALC_ORDER)
      // so articles without calculators don't pay for the bundle. ~30
      // articles saved ~57 KB each before this change.
      if (DN.CALC_SLUGS && DN.CALC_SLUGS.indexOf(DN.currentSlug && DN.currentSlug()) !== -1) {
        var finishCalculatorScroll = DN.prepareRequestedCalculatorScroll();
        idle(function () {
          DN.ensureCalculatorBundle().then(function () {
            if (typeof DN.autoInjectCalculators === 'function') {
              DN.autoInjectCalculators(DN.currentSlug());
            }
            try { DN.applyTextOnly(curLang); } catch (e) {}
            finishCalculatorScroll(true);
          }).catch(function () { finishCalculatorScroll(false); });
        }, { timeout: 1800 });
      }
      // 2026-05-07 — yellow article-footer tip card disabled per user.
      // The teal-bordered DN.injectBMCFooter card on every page is enough;
      // no need for a second 「請我喝杯咖啡」 inside articles.
      // DN.injectTipCard && DN.injectTipCard();
      // Floating buttons (don't affect DOM order).
      // 2026-05-07 — bookmark + print floating buttons removed per user
      // request: they were stacking on top of the font-size adjuster
      // (bottom:80px / 130px overlapped with the new bottom:24px sizer).
      // Bookmark feature was UI-only (no list page consumed the localStorage
      // key), and print is still reachable via Cmd/Ctrl+P natively.
      // Inline push-subscribe card also removed (same 2026-05-07 cleanup).
    }
    DN.lazyLoadAudit();
    DN.bindWebVitals();
    DN.bindGAEvents();
    if (document.getElementById('dn-hub')) {
      idle(function () {
        DN.ensureHubBundle().then(function () {
          if (typeof DN.bindArticleHub === 'function') DN.bindArticleHub();
          try { DN.applyTextOnly(curLang); } catch (e) {}
        }).catch(function () {});
      }, { timeout: 800 });
    }

    // ── Re-apply language to ALL injected content (related/share/author-bio/etc.)
    // 2026-05-17 — trimmed from 5 timers [100,600,1500,3000,5000] to 2.
    // The SAFE MutationObserver below catches every new [data-zh] node and
    // re-runs applyTextOnly within 80ms of injection, so the late-timer
    // safety net was redundant. Keep only:
    //   100ms — covers any synchronous post-DOMContentLoaded inject
    //           (e.g. CSS-driven layout reads)
    //   1500ms — fallback safety in case the MutationObserver missed an
    //            edge-case insertion (e.g. innerHTML replacement that
    //            doesn't trigger childList mutations for individual
    //            descendants we care about)
    // Net effect: −3 setTimeout invocations per page → ~0.5ms saved on
    // 3G CPU, but more importantly the 5000ms timer was firing well after
    // first-interaction and contributing to TBT in some profiles.
    [100, 1500].forEach(function (ms) {
      setTimeout(function () {
        try { DN.applyTextOnly(curLang); } catch (e) {}
      }, ms);
    });
    // SAFE MutationObserver: debounced + checks for unprocessed [data-zh] only.
    //
    // CODE_REVIEW — scope was `document.body, subtree:true`, which fires on
    // EVERY DOM insertion site-wide (calculator live results, lightbox open,
    // dark-mode toggle, every chart redraw). Calculator-heavy pages were
    // doing `n.querySelector('[data-zh]')` 50+ times per recalc.
    //
    // Narrow to the actual hot spots that legitimately inject data-zh
    // content: the prose container (#proseZh or #proseEn), the page footer,
    // and #dn-hub if present (homepage). All other site UI is hand-coded
    // and never injects new data-zh nodes — the existing fallback
    // applyTextOnly() retries at the bottom of initBlog catch any miss.
    if ('MutationObserver' in window) {
      var pending = false;
      var languageRoots = new Set();
      var languageSelector = '[data-zh],[data-en]';
      ['placeholder', 'aria-label', 'title', 'alt'].forEach(function (attr) {
        languageSelector += ',[data-zh-' + attr + '],[data-en-' + attr + ']';
      });
      var obs = new MutationObserver(function (mutations) {
        // Keep collecting while a batch is pending; a second injection within
        // the debounce window must not lose its translation.
        for (var i = 0; i < mutations.length; i++) {
          var added = mutations[i].addedNodes;
          for (var j = 0; j < added.length; j++) {
            var n = added[j];
            if (n.nodeType !== 1) continue;
            if (n.matches(languageSelector) || n.querySelector(languageSelector)) languageRoots.add(n);
          }
        }
        if (languageRoots.size && !pending) {
          pending = true;
          setTimeout(function () {
            var roots = languageRoots;
            languageRoots = new Set();
            roots.forEach(function (root) {
              if (!root.isConnected) return;
              for (var parent = root.parentElement; parent; parent = parent.parentElement) {
                if (roots.has(parent)) return;
              }
              try { DN.applyTextOnly(curLang, root); } catch (e) {}
            });
            pending = false;
          }, 80);
        }
      });
      // Watch only the containers that legitimately receive data-zh
      // injections. Each target is observed independently with subtree.
      var targets = [
        document.getElementById('proseZh'),
        document.getElementById('proseEn'),
        document.getElementById('dn-hub'),
        document.querySelector('article'),
        document.querySelector('footer'),
      ].filter(Boolean);
      // Fallback: if no specific targets exist (rare pages), keep body
      // scope but bail early on every mutation via the hasNew filter.
      if (targets.length === 0) targets = [document.body];
      targets.forEach(function (t) {
        obs.observe(t, { childList: true, subtree: true });
      });
    }
    // DN.markNewArticles() now runs inside blog-hub.js (only when card lists exist).
    DN.addStickyCTA();

    const yr = document.getElementById('yr');
    if (yr) yr.textContent = new Date().getFullYear();

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').then(function (reg) {
        DN.bindSWUpdateToast(reg);
        // CODE_REVIEW — was setInterval(reg.update, 30 min) which never
        // got cleared and kept firing forever (even after the tab was
        // hidden for hours; the visibility check just skipped the call
        // but the interval kept running). Now schedule a single timeout
        // and reschedule via visibilitychange so a backgrounded tab is
        // truly idle.
        var updateTimer = null;
        function scheduleNextUpdate() {
          if (updateTimer) clearTimeout(updateTimer);
          updateTimer = setTimeout(function () {
            if (document.visibilityState === 'visible') {
              reg.update().catch(function () {});
            }
            scheduleNextUpdate();
          }, 30 * 60 * 1000);
        }
        scheduleNextUpdate();
        // Re-check on tab refocus too — if the user comes back after
        // a day, they get the latest SW within seconds, not 30 min.
        document.addEventListener('visibilitychange', function () {
          if (document.visibilityState === 'visible') {
            reg.update().catch(function () {});
            scheduleNextUpdate();
          }
        });
      }).catch(function (err) {
        // CODE_REVIEW — was silently swallowed. SW registration failure
        // means no offline support, no push, no precache. Warn so it
        // surfaces in DevTools without breaking the page.
        if (location.hostname.indexOf('chendermatologist.com') !== -1 ||
            location.hostname === 'localhost') {
          try { console.warn('[DN] Service Worker register failed:', err); } catch (e) {}
        }
      });
    }
    return { applyLang: apply };
  };

  // Collapsible FAQ answers are article content: open them for printing, then
  // restore each reader's own disclosure state afterwards.
  (function () {
    if (typeof window === 'undefined' || typeof window.addEventListener !== 'function') return;
    var opened = [];
    window.addEventListener('beforeprint', function () {
      opened = Array.prototype.filter.call(document.querySelectorAll('details.dn-faq-item:not([open])'), function (d) {
        d.open = true; return true;
      });
    });
    window.addEventListener('afterprint', function () {
      opened.forEach(function (d) { d.open = false; });
      opened = [];
    });
  })();
})();
