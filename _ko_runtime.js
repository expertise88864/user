// Korean and Japanese runtime text (DECISIONS D-29, D-30): source of
// assets/ko/ko-runtime.js and assets/ja/ja-runtime.js, which _gen_ko_pages.py
// writes with LANG and DATA filled in. Do not edit the output.
//
// Translated pages (/ko, /ko/about, /ja/blog/<slug> …) are done at build time,
// but page scripts render more text after load (article cards, reading tools,
// diagrams, calculators) from Chinese string literals. This script replaces a
// text node or attribute whose whole (trimmed) value has an entry, or is
// joined from entries and non-Chinese values, and points internal links at the
// translated page when there is one. It only reads a fixed table: text it cannot
// fully cover stays as rendered.
//
// DATA.t  {zh: text}  runtime strings (data/<lang>/site/runtime.json + page tables)
// DATA.p  [route]     zh routes with a published page in LANG
// DATA.x  boolean     the exam section (/<lang>/exam) is published
(function () {
  'use strict';
  var LANG = /*RUNTIME_LANG*/'ko';
  var DATA = /*KO_RUNTIME_DATA*/{ t: {}, p: [], x: false };
  var root = document.documentElement;
  if (root.lang !== LANG) return;
  var JA = LANG === 'ja', PREFIX = '/' + LANG;
  var T = DATA.t;
  var CJK = /[㐀-鿿]/;
  var ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
  var published = {};
  // Header search (blog-search.js) has no exam notes to list in this language yet.
  if (!DATA.x) (window.DN = window.DN || {}).noExamNotes = true;
  DATA.p.forEach(function (route) { published[route] = true; });

  function has(key) { return Object.prototype.hasOwnProperty.call(T, key); }

  var COUNTER = /^[개편건번회분년세주일]/;

  // Full-width punctuation Korean writes in ASCII: alone between translated
  // fragments ('…</strong>。') or in text without Chinese ('30-50、PA+++').
  var PUNCT = { '\uff08': '(', '\uff09': ')', '\uff1a': ':', '\uff1b': ';', '\u3001': ',',
                '\uff0c': ',', '\u3002': '.', '\uff01': '!', '\uff1f': '?' };
  var PUNCT_RE = JA ? /[\uff0c\uff1b]/ : /[\uff08\uff09\uff1a\uff1b\u3001\uff0c\u3002\uff01\uff1f]/;

  function ascii(text) {
    // Japanese keeps the full-width marks except the Chinese comma and semicolon.
    if (JA) return text.replace(/[\uff0c\uff1b]/g, '\u3001');
    var out = '';
    for (var i = 0; i < text.length; i++) {
      var c = text.charAt(i), mark = PUNCT[c];
      if (!mark) { out += c; continue; }
      out += mark;
      var nextChar = text.charAt(i + 1);
      if (/[:;,.!?]/.test(mark) && nextChar && !/[\s)\]}]/.test(nextChar) && !PUNCT[nextChar]) out += ' ';
    }
    return out;
  }

  function translate(value) {
    if (!value) return null;
    if (!CJK.test(value)) return PUNCT_RE.test(value) ? ascii(value) : null;
    var key = value.trim();
    var start = value.indexOf(key);
    if (has(key)) return value.slice(0, start) + T[key] + value.slice(start + key.length);
    var joined = key.length <= 400 ? segments(key) : null;
    if (joined === null && /\u22ef$/.test(key)) joined = shortened(key);
    return joined === null ? null : value.slice(0, start) + joined + value.slice(start + key.length);
  }

  // Text a script joins from several literals and values ('字型大小 ' + '小',
  // '第 ' + n + ' 天風團 / Day ' + n): each Chinese run must be an entry,
  // matched longest first; anything else stays. Without full cover the text
  // stays as rendered.
  var byFirst = null;
  function index() {
    byFirst = {};
    Object.keys(T).forEach(function (zh) {
      if (zh.length > 60) return;
      (byFirst[zh.charAt(0)] = byFirst[zh.charAt(0)] || []).push(zh);
    });
    Object.keys(byFirst).forEach(function (c) {
      byFirst[c].sort(function (x, y) { return y.length - x.length; });
    });
  }

  function segments(text) {
    if (!byFirst) index();
    var out = '', i = 0, used = false;
    while (i < text.length) {
      var c = text.charAt(i), found = null, list = byFirst[c] || [];
      for (var j = 0; j < list.length; j++) {
        if (text.substr(i, list[j].length) === list[j]) { found = list[j]; break; }
      }
      if (found) {
        var ko = T[found];
        // A Korean counter follows its number without a space (5개, 3일).
        if (!JA && COUNTER.test(ko) && /\d $/.test(out)) out = out.slice(0, -1);
        out += ko;
        i += found.length;
        used = true;
      } else if (CJK.test(c)) {
        return null;
      } else {
        out += ascii(c);
        i += 1;
      }
    }
    return used ? out : null;
  }

  // A title a script cut short ('…' + '⋯'): the Korean title, cut the same way.
  function shortened(text) {
    var head = text.slice(0, -1), hit = null;
    for (var zh in T) {
      if (zh.length > head.length && zh.indexOf(head) === 0) {
        if (hit !== null) return null;
        hit = zh;
      }
    }
    if (hit === null) return null;
    var ko = T[hit];
    return ko.length > head.length + 4 ? ko.slice(0, head.length + 4).replace(/\s+$/, '') + '\u22ef' : ko;
  }

  // The translated path for an internal zh link, or null to keep it.
  function koPath(href) {
    if (!href || href.charAt(0) !== '/' || href.charAt(1) === '/') return null;
    var cut = href.search(/[?#]/);
    var path = cut < 0 ? href : href.slice(0, cut);
    var tail = cut < 0 ? '' : href.slice(cut);
    var clean = path.replace(/\.html$/, '').replace(/\/index$/, '').replace(/(.)\/$/, '$1') || '/';
    if (/^\/(?:ko|ja|en|zh-hans)(?:\/|$)/.test(clean)) return null;
    if (clean === '/exam' || clean.indexOf('/exam/') === 0) return DATA.x ? PREFIX + clean + tail : null;
    if (!published[clean]) return null;
    return (clean === '/' ? PREFIX : PREFIX + clean) + tail;
  }

  // Text marked as another language stays (the language menu's 繁體 / 简体,
  // the bar suggesting the reader's browser language).
  function foreign(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    var tagged = el && el.closest('[lang]');
    return !!tagged && tagged !== root && tagged.getAttribute('lang').toLowerCase().split('-')[0] !== LANG;
  }

  // Japanese is written with Han too, so a translated text can look like an
  // entry again: what this script wrote is remembered and left alone.
  var written = new WeakMap();

  function fixText(node) {
    if (foreign(node) || written.get(node) === node.nodeValue) return;
    var next = translate(node.nodeValue);
    if (next === null || next === node.nodeValue) return;
    // Chinese needs no space before inline markup ('通常以<strong>…'); Korean
    // does when a word or a clause mark meets the next word (which may still
    // be Chinese here: it is translated after this node).
    var after = node.nextSibling;
    if (!JA && after && after.nodeType === 1 && /[\uac00-\ud7a3;:,)]$/.test(next) &&
        /^[\uac00-\ud7a3\u3400-\u9fffA-Za-z0-9]/.test(after.textContent)) next += ' ';
    written.set(node, next);
    node.nodeValue = next;
  }

  function fixElement(el) {
    if (foreign(el)) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var value = el.getAttribute(ATTRS[i]), done = written.get(el) || {};
      if (!value || done[ATTRS[i]] === value) continue;
      var next = translate(value);
      if (!next || next === value) continue;
      done[ATTRS[i]] = next;
      written.set(el, done);
      el.setAttribute(ATTRS[i], next);
    }
    if (el.tagName === 'A') {
      var href = koPath(el.getAttribute('href'));
      if (href) el.setAttribute('href', href);
    }
  }

  function sweep(node) {
    if (node.nodeType === 3) { fixText(node); return; }
    if (node.nodeType !== 1 || node.tagName === 'SCRIPT' || node.tagName === 'STYLE') return;
    fixElement(node);
    var walker = document.createTreeWalker(node, 5, {
      acceptNode: function (n) {
        if (n.nodeType === 1 && (n.tagName === 'SCRIPT' || n.tagName === 'STYLE')) return 2;
        return 1;
      }
    });
    var n;
    while ((n = walker.nextNode())) {
      if (n.nodeType === 3) fixText(n);
      else fixElement(n);
    }
  }

  // Search dialog (blog-shared.js): Enter opens the active result by its own
  // URL, not the rendered link, so it would leave a published translated page for
  // the Chinese one. Open the rewritten link instead, like a click (the shared
  // runtime has no room left in its size budget for this).
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || !e.target || e.target.id !== 'dn-cmdk-input') return;
    // Enter that confirms an IME composition (Hangul, kana): let the IME finish it, but
    // keep the shared handler from opening a result.
    if (e.isComposing || e.keyCode === 229) { e.stopImmediatePropagation(); return; }
    var row = document.querySelector('#dn-cmdk-results .row.active');
    var link = row && (row.tagName === 'A' ? row : row.querySelector('a[href]'));
    var href = link && link.getAttribute('href');
    if (!href || (href !== PREFIX && href.indexOf(PREFIX + '/') !== 0)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    try {
      if (typeof window.gtag === 'function') window.gtag('event', 'search_result_click', {
        result_url: href, result_position: Number(row.getAttribute('data-idx')) || 0
      });
    } catch (err) {}
    location.href = href;
  }, true);

  window.DN = window.DN || {};
  window.DN.koPath = koPath;
  window.DN.koText = translate;

  // Diagrams are drawn for the Chinese labels. A longer translation is set smaller so that it
  // stays inside its box (the smallest <rect> behind it) or inside the picture: down to 80% of
  // the font size, then narrower glyphs. What does not fit in 70% needs a shorter translation.
  function fitLabels() {
    var jobs = [];
    document.querySelectorAll('main svg').forEach(function (svg) {
      var view = svg.getBoundingClientRect();
      if (view.width < 120) return;  // an icon, or not shown yet (closed <details>)
      var boxes = Array.prototype.map.call(svg.querySelectorAll('rect'), function (r) { return r.getBoundingClientRect(); })
        .filter(function (r) { return r.width > 20 && r.width < view.width * 0.97; });
      svg.querySelectorAll('text').forEach(function (text) {
        if (text.hasAttribute('data-fit') || text.closest('[transform*="rotate"]')) return;
        var spans = text.querySelectorAll('tspan');
        Array.prototype.forEach.call(spans.length ? spans : [text], function (line) {
          var r = line.getBoundingClientRect(), x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2, box = view;
          if (!r.width) return;
          boxes.forEach(function (b) {
            if (b.left <= x && b.right >= x && b.top <= y && b.bottom >= y && b.width * b.height < box.width * box.height) box = b;
          });
          if (r.left >= box.left - 1 && r.right <= box.right + 1) return;
          var style = getComputedStyle(line), anchor = style.textAnchor, pad = box.width * 0.02;
          var room = anchor === 'middle' ? 2 * Math.min(x - box.left, box.right - x) - 2 * pad
            : anchor === 'end' ? r.right - box.left - pad : box.right - r.left - pad;
          jobs.push([text, line, Math.max(0.7, room / r.width), parseFloat(style.fontSize)]);
        });
      });
    });
    jobs.forEach(function (job) {
      var text = job[0], line = job[1], scale = job[2], font = Math.max(scale, 0.8);
      text.setAttribute('data-fit', '');
      line.style.fontSize = (job[3] * font).toFixed(2) + 'px';
      if (scale < font) {
        line.setAttribute('textLength', (line.getComputedTextLength() * scale / font).toFixed(1));
        line.setAttribute('lengthAdjust', 'spacingAndGlyphs');
      }
    });
  }

  sweep(document.body || root);
  fitLabels();
  window.addEventListener('load', fitLabels);
  document.addEventListener('toggle', fitLabels, true);
  new MutationObserver(function (records) {
    for (var i = 0; i < records.length; i++) {
      var r = records[i];
      if (r.type === 'childList') {
        for (var j = 0; j < r.addedNodes.length; j++) sweep(r.addedNodes[j]);
      } else if (r.type === 'characterData') {
        fixText(r.target);
      } else if (r.target.nodeType === 1) {
        fixElement(r.target);
      }
    }
  }).observe(root, {
    subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ATTRS.concat(['href'])
  });
})();
