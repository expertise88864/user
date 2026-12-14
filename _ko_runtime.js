// Korean runtime text (DECISIONS D-29): source of assets/ko/ko-runtime.js,
// which _gen_ko_pages.py writes with DATA filled in. Do not edit the output.
//
// Korean pages (/ko, /ko/about, /ko/blog/<slug> …) are translated at build time,
// but page scripts render more text after load (article cards, reading tools,
// diagrams, calculators) from Chinese string literals. This script replaces a
// text node or attribute whose whole (trimmed) value has a Korean entry, or is
// joined from entries and non-Chinese values, and points internal links at the
// Korean page when there is one. It only reads a fixed table: text it cannot
// fully cover stays as rendered.
//
// DATA.t  {zh: ko}   runtime strings (data/ko/site/runtime.json + page tables)
// DATA.p  [route]    zh routes with a published Korean page
(function () {
  'use strict';
  var DATA = /*KO_RUNTIME_DATA*/{ t: {}, p: [] };
  var root = document.documentElement;
  if (root.lang !== 'ko') return;
  var T = DATA.t;
  var CJK = /[㐀-鿿]/;
  var ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
  var published = {};
  DATA.p.forEach(function (route) { published[route] = true; });

  function has(key) { return Object.prototype.hasOwnProperty.call(T, key); }

  var COUNTER = /^[개편건번회분년세주일]/;

  // Full-width punctuation Korean writes in ASCII: alone between translated
  // fragments ('…</strong>。') or in text without Chinese ('30-50、PA+++').
  var PUNCT = { '\uff08': '(', '\uff09': ')', '\uff1a': ':', '\uff1b': ';', '\u3001': ',',
                '\uff0c': ',', '\u3002': '.', '\uff01': '!', '\uff1f': '?' };
  var PUNCT_RE = /[\uff08\uff09\uff1a\uff1b\u3001\uff0c\u3002\uff01\uff1f]/;

  function ascii(text) {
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
        if (COUNTER.test(ko) && /\d $/.test(out)) out = out.slice(0, -1);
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

  // The Korean path for an internal zh link, or null to keep it.
  function koPath(href) {
    if (!href || href.charAt(0) !== '/' || href.charAt(1) === '/') return null;
    var cut = href.search(/[?#]/);
    var path = cut < 0 ? href : href.slice(0, cut);
    var tail = cut < 0 ? '' : href.slice(cut);
    var clean = path.replace(/\.html$/, '').replace(/\/index$/, '').replace(/(.)\/$/, '$1') || '/';
    if (/^\/(?:ko|en|zh-hans)(?:\/|$)/.test(clean)) return null;
    if (clean === '/exam' || clean.indexOf('/exam/') === 0) return '/ko' + clean + tail;
    if (!published[clean]) return null;
    return (clean === '/' ? '/ko' : '/ko' + clean) + tail;
  }

  // Text marked as another language stays (the language menu's 繁體 / 简体,
  // the bar suggesting the reader's browser language).
  function foreign(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    var tagged = el && el.closest('[lang]');
    return !!tagged && tagged !== root && !/^ko\b/i.test(tagged.getAttribute('lang'));
  }

  function fixText(node) {
    if (foreign(node)) return;
    var next = translate(node.nodeValue);
    if (next === null || next === node.nodeValue) return;
    // Chinese needs no space before inline markup ('通常以<strong>…'); Korean
    // does when a word or a clause mark meets the next word (which may still
    // be Chinese here: it is translated after this node).
    var after = node.nextSibling;
    if (after && after.nodeType === 1 && /[\uac00-\ud7a3;:,)]$/.test(next) &&
        /^[\uac00-\ud7a3\u3400-\u9fffA-Za-z0-9]/.test(after.textContent)) next += ' ';
    node.nodeValue = next;
  }

  function fixElement(el) {
    if (foreign(el)) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var value = el.getAttribute(ATTRS[i]);
      var next = value && translate(value);
      if (next) el.setAttribute(ATTRS[i], next);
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
  // URL, not the rendered link, so it would leave a published Korean page for
  // the Chinese one. Open the rewritten link instead, like a click (the shared
  // runtime has no room left in its size budget for this).
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || !e.target || e.target.id !== 'dn-cmdk-input') return;
    // Enter that confirms a Hangul composition: let the IME finish it, but
    // keep the shared handler from opening a result.
    if (e.isComposing || e.keyCode === 229) { e.stopImmediatePropagation(); return; }
    var row = document.querySelector('#dn-cmdk-results .row.active');
    var link = row && (row.tagName === 'A' ? row : row.querySelector('a[href]'));
    var href = link && link.getAttribute('href');
    if (!href || !/^\/ko(?:\/|$)/.test(href)) return;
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

  sweep(document.body || root);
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
