// English runtime text: source of assets/en/en-runtime.js, which _gen_en_pages.py
// writes with the table of data/en/runtime.json filled in. Do not edit the output.
//
// English articles are done at build time, but page scripts add more after load
// (diagrams, calculators, author card, reading tools) from Chinese string
// literals. This script gives those the English text of a fixed table: a text or
// attribute whose whole value has an entry, or is joined from entries and
// non-Chinese values. Text it cannot fully cover stays as rendered. Chinese that
// is part of the article itself (a Chinese disease name) is never touched.
(function () {
  'use strict';
  var T = /*EN_RUNTIME_DATA*/{};
  var root = document.documentElement;
  if (root.lang.slice(0, 2) !== 'en') return;
  var CJK = /[\u3400-\u9fff]/;
  var WIDE = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/;
  var ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
  var PUNCT = { '\uff08': ' (', '\uff09': ')', '\uff1a': ': ', '\uff1b': '; ', '\u3001': ', ',
                '\uff0c': ', ', '\u3002': '. ', '\u300c': '\u201c', '\u300d': '\u201d' };

  function has(key) { return Object.prototype.hasOwnProperty.call(T, key); }

  var byFirst = {};
  Object.keys(T).forEach(function (zh) {
    (byFirst[zh.charAt(0)] = byFirst[zh.charAt(0)] || []).push(zh);
  });
  Object.keys(byFirst).forEach(function (c) {
    byFirst[c].sort(function (a, b) { return b.length - a.length; });
  });

  function joined(text) {
    var out = '', i = 0;
    while (i < text.length) {
      var c = text.charAt(i), list = byFirst[c] || [], found = null;
      for (var j = 0; j < list.length && !found; j++) {
        if (text.substr(i, list[j].length) === list[j]) found = list[j];
      }
      if (found) {
        if (/[A-Za-z0-9)]$/.test(out) && /^[A-Za-z0-9(]/.test(T[found])) out += ' ';
        out += T[found];
        i += found.length;
      } else if (CJK.test(c)) {
        return null;
      } else {
        out += PUNCT[c] || c;
        i += 1;
      }
    }
    return out.replace(/ {2,}/g, ' ').trim();
  }

  function translate(value) {
    if (!value || !WIDE.test(value)) return null;
    var key = value.trim();
    return has(key) ? T[key] : key.length <= 400 ? joined(key) : null;
  }

  // The article's own Chinese, present before any script ran.
  var own = new WeakSet();
  (function () {
    var walker = document.createTreeWalker(document.body, 4), n;
    while ((n = walker.nextNode())) if (WIDE.test(n.nodeValue)) own.add(n);
  })();

  function inline(node) { return node && node.nodeType === 1 && /^(strong|em|b|i|tspan|a|code)$/i.test(node.tagName); }

  function fixText(node) {
    if (own.has(node) || !node.parentElement || node.parentElement.closest('[lang]') !== root) return;
    var next = translate(node.nodeValue);
    if (next === null) return;
    // Chinese needs no space beside inline markup; English words do.
    if (inline(node.previousSibling) && /^[A-Za-z0-9(+\u2014\u00b1]/.test(next)) next = ' ' + next;
    if (inline(node.nextSibling) && next && !/[\s(]$/.test(next)) next += ' ';
    // Writing the same text back would notify the observer again, without end.
    if (next !== node.nodeValue) node.nodeValue = next;
  }

  function fixElement(el) {
    for (var i = 0; i < ATTRS.length; i++) {
      var value = el.getAttribute(ATTRS[i]), next = translate(value);
      if (next && next !== value) el.setAttribute(ATTRS[i], next);
    }
    // A calculator's guide link opens the English guide.
    if (el.classList.contains('dn-calc-tools-link')) {
      var href = el.getAttribute('href') || '';
      if (href.indexOf('/tools#') === 0) el.setAttribute('href', '/en' + href);
    }
  }

  // The drawings were laid out for the Chinese labels: a longer English label is
  // set smaller, then narrower, to stay in its box (the smallest shape behind it).
  function fit(figure) {
    var svg = figure.querySelector('svg');
    if (!svg) return;
    var view = svg.getBoundingClientRect();
    if (!view.width) return;
    var boxes = Array.prototype.map.call(svg.querySelectorAll('rect,circle'), function (r) { return r.getBoundingClientRect(); })
      .filter(function (r) { return r.width > 20; });
    // Chinese label over its English term: translated, the pair says the same twice.
    svg.querySelectorAll('text + text').forEach(function (text) {
      var words = text.textContent.trim().toLowerCase();
      if (words && text.previousElementSibling.textContent.trim().toLowerCase() === words) text.style.display = 'none';
    });
    svg.querySelectorAll('text:not([data-fit])').forEach(function (text) {
      if (text.closest('[transform*="rotate"]')) return;
      var r = text.getBoundingClientRect(), x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2, box = view;
      if (!r.width) return;
      boxes.forEach(function (b) {
        if (b.left <= x && b.right >= x && b.top <= y && b.bottom >= y && b.width * b.height < box.width * box.height) box = b;
      });
      text.setAttribute('data-fit', '');
      if (r.left >= box.left + 1 && r.right <= box.right - 1) return;
      var anchor = getComputedStyle(text).textAnchor, pad = box.width * 0.03;
      var room = anchor === 'middle' ? 2 * Math.min(x - box.left, box.right - x) - 2 * pad
        : anchor === 'end' ? r.right - box.left - pad : box.right - r.left - pad;
      var scale = Math.max(0.7, room / r.width), font = Math.max(scale, 0.82);
      text.style.fontSize = (parseFloat(getComputedStyle(text).fontSize) * font).toFixed(2) + 'px';
      if (scale < font) {
        text.setAttribute('textLength', (text.getComputedTextLength() * scale / font).toFixed(1));
        text.setAttribute('lengthAdjust', 'spacingAndGlyphs');
      }
    });
  }

  function sweep(node) {
    if (node.nodeType === 3) { fixText(node); return; }
    if (node.nodeType !== 1 || /^(script|style)$/i.test(node.tagName)) return;
    fixElement(node);
    var walker = document.createTreeWalker(node, 5, {
      acceptNode: function (n) { return /^(script|style)$/i.test(n.nodeName) ? 2 : 1; }
    }), n, texts = [];
    while ((n = walker.nextNode())) {
      if (n.nodeType === 3) texts.push(n); else fixElement(n);
    }
    texts.forEach(fixText);
    if (node.classList.contains('dn-med-fig')) fit(node);
  }

  new MutationObserver(function (records) {
    records.forEach(function (r) {
      if (r.type === 'childList') r.addedNodes.forEach(sweep);
      else if (r.type === 'characterData') fixText(r.target);
      else fixElement(r.target);
    });
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
})();
