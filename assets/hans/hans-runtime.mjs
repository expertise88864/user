// Browser-side zh-Hant -> zh-Hans view (DECISIONS D-24).
// Bundled by _build_hans.mjs into assets/hans/hans.bundle.js (window.DNHans).
//
// Two uses, both started by blog-shared.js:
//   * /exam/** has no zh-Hans mirror; a reader who chose 简体 sees the exam
//     pages converted in place. Not indexed: the URL and the served HTML stay
//     zh-Hant.
//   * /zh-hans/** pages are converted at build time, but strings that page
//     scripts render later (search results, calculators, menus) come from
//     zh-Hant JavaScript; the observer converts those as they appear.
// Only the dictionaries the script-level conversion needs (Taiwan variants
// -> OpenCC standard -> mainland simplified), not the full t2cn preset.
import {ConverterFactory} from 'opencc-js/core';
import fromTw from 'opencc-js/from/tw';
import toCn from 'opencc-js/to/cn';
import table from '../../data/zh-hans/terms.json';
import {makeConverter} from './hans-core.mjs';

const OpenCC = {ConverterFactory, Locale: {from: {tw: fromTw}, to: {cn: toCn}}};
const convert = makeConverter(OpenCC, table.terms);
const CJK = /[\u3400-\u9fff\uf900-\ufaff]/;
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'TEXTAREA', 'CODE', 'PRE', 'KBD', 'SAMP']);
const ATTRS = ['alt', 'title', 'aria-label', 'placeholder'];

function skipped(el) {
  for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
    if (SKIP_TAGS.has(node.tagName) || node.isContentEditable) return true;
    if (node.getAttribute('translate') === 'no') return true;
    // Cited titles: the generator already converted them script-only (D-24).
    if (node.hasAttribute('data-hans-script')) return true;
    // Text marked as Traditional on purpose (e.g. the "read the original" link).
    const lang = node !== document.documentElement && node.getAttribute('lang');
    if (lang && /^zh-(?:Hant|TW|HK|MO)/i.test(lang)) return true;
  }
  return false;
}

function convertText(node) {
  const value = node.nodeValue;
  if (!value || !CJK.test(value) || skipped(node.parentElement)) return;
  const next = convert(value);
  if (next !== value) node.nodeValue = next;
}

function convertAttrs(el) {
  if (skipped(el)) return;
  for (const name of ATTRS) {
    const value = el.getAttribute(name);
    if (value && CJK.test(value)) {
      const next = convert(value);
      if (next !== value) el.setAttribute(name, next);
    }
  }
  if (el.tagName === 'INPUT' && /^(?:button|submit|reset)$/i.test(el.type) && CJK.test(el.value)) {
    const next = convert(el.value);
    if (next !== el.value) el.value = next;
  }
}

function convertTree(root) {
  if (!root) return;
  if (root.nodeType === 3) { convertText(root); return; }
  if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
  if (root.nodeType === 1) convertAttrs(root);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.nodeType === 3) convertText(node); else convertAttrs(node);
  }
}

let observer = null;
function observe(root) {
  if (observer) return;
  observer = new MutationObserver((records) => {
    for (const record of records) {
      if (record.type === 'characterData') convertText(record.target);
      else if (record.type === 'attributes') convertAttrs(record.target);
      else record.addedNodes.forEach(convertTree);
    }
  });
  observer.observe(root, {subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ATTRS});
}

function start(root) {
  root = root || document.documentElement;
  convertTree(root);
  if (document.title && CJK.test(document.title)) document.title = convert(document.title);
  observe(root);
}

window.DNHans = {convert, convertTree, start};
document.dispatchEvent(new CustomEvent('dn:hans-ready'));
