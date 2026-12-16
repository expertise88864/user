// Browser-side zh-Hant -> zh-Hans view (DECISIONS D-24).
// Bundled by _build_hans.mjs into assets/hans/hans.bundle.js (window.DNHans).
//
// Two uses, both started by blog-shared.js:
//   * a page without a zh-Hans mirror: a reader who chose 简体 sees it
//     converted in place. Not indexed: the URL and the served HTML stay
//     zh-Hant.
//   * /zh-hans/** pages are converted at build time, but strings that page
//     scripts render later (search results, calculators, menus) come from
//     zh-Hant JavaScript; watch() converts those, and only those.
// Only the dictionaries the script-level conversion needs (Taiwan variants
// -> OpenCC standard -> mainland simplified), not the full t2cn preset.
import {ConverterFactory} from 'opencc-js/core';
import fromTw from 'opencc-js/from/tw';
import toCn from 'opencc-js/to/cn';
import table from './data/zh-hans/terms.json';
import {makeConverter, makeScriptConverter, WATCH_ATTRS as ATTRS} from './_hans_core.mjs';

const OpenCC = {ConverterFactory, Locale: {from: {tw: fromTw}, to: {cn: toCn}}};
const convert = makeConverter(OpenCC, table.terms);
const convertScript = makeScriptConverter(OpenCC);
const CJK = /[\u3400-\u9fff\uf900-\ufaff]/;
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'TEXTAREA', 'CODE', 'PRE', 'KBD', 'SAMP']);

function skipped(el) {
  for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
    if (SKIP_TAGS.has(node.tagName) || node.isContentEditable) return true;
    if (node.getAttribute('translate') === 'no') return true;
    // Cited titles: the generator already converted them script-only (D-24).
    // A list a page script renders says 'late': converted here, script only.
    if (node.hasAttribute('data-hans-script') && node.getAttribute('data-hans-script') !== 'late') return true;
    // Text marked as Traditional on purpose (e.g. the "read the original" link).
    const lang = node !== document.documentElement && node.getAttribute('lang');
    if (lang && /^zh-(?:Hant|TW|HK|MO)/i.test(lang)) return true;
  }
  return false;
}

const converterFor = (el) => (el && el.closest('[data-hans-script="late"]') ? convertScript : convert);

// Nodes whose text and attributes are already Simplified: the static nodes of
// a zh-Hans mirror page (recorded by assets/hans/hans-watch.js before any page
// script ran) and every node converted here. Converting Simplified text again
// is not always a no-op (_hans_core.mjs), so these are converted again only
// when a page script changes their text or a watched attribute.
const done = (window.DNHansWatch && window.DNHansWatch.done) || new WeakSet();

// One batch of mutation records describes the final DOM state, and a node can
// appear in several records of a batch (inserted, then its text changed in the
// same task). Within a batch each text node and each attribute is converted
// once, from its final value.
let batchText = null;
let batchAttrs = null;

function convertText(node, changed) {
  // An already converted node that is only moved keeps its text, and must not
  // claim the batch: a later edit of it in the same batch is converted once.
  if (!changed && done.has(node)) return;
  if (batchText) {
    if (batchText.has(node)) return;
    batchText.add(node);
  }
  done.add(node);
  const value = node.nodeValue;
  if (!value || !CJK.test(value) || skipped(node.parentElement)) return;
  const next = converterFor(node.parentElement)(value);
  if (next !== value) node.nodeValue = next;
}

function convertAttr(el, name) {
  if (batchAttrs) {
    let names = batchAttrs.get(el);
    if (!names) batchAttrs.set(el, names = new Set());
    if (names.has(name)) return;
    names.add(name);
  }
  const value = el.getAttribute(name);
  if (value && CJK.test(value)) {
    const next = converterFor(el)(value);
    if (next !== value) el.setAttribute(name, next);
  }
}

function convertAttrs(el) {
  if (done.has(el)) return;
  done.add(el);
  if (skipped(el)) return;
  for (const name of ATTRS) convertAttr(el, name);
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

function handle(records) {
  batchText = new Set();
  batchAttrs = new Map();
  try {
    for (const record of records) {
      if (record.type === 'characterData') convertText(record.target, true);
      else if (record.type === 'attributes') {
        if (record.target.nodeType === 1 && !skipped(record.target)) convertAttr(record.target, record.attributeName);
      } else record.addedNodes.forEach(convertTree);
    }
  } finally {
    batchText = null;
    batchAttrs = null;
  }
}

let observer = null;
function observe(root) {
  if (observer) return;
  observer = new MutationObserver((records) => {
    handle(records);
    // Drop the records of this callback's own rewrites: they are converted
    // already, and handling them would convert them again.
    observer.takeRecords();
  });
  observer.observe(root, {subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ATTRS});
}

// zh-Hant page (the exam section): convert everything, then keep converting
// what page scripts render.
function start(root) {
  root = root || document.documentElement;
  convertTree(root);
  if (document.title && CJK.test(document.title)) document.title = convert(document.title);
  observe(root);
}

// zh-Hans mirror page: its HTML is converted already. Convert only what page
// scripts changed since hans-watch.js recorded the page, then keep watching.
function watch() {
  const pending = window.DNHansWatch;
  if (pending && pending.mo) {
    pending.mo.disconnect();
    const records = pending.q.concat(pending.mo.takeRecords());
    pending.q.length = 0;
    pending.mo = null;
    handle(records);
  }
  observe(document.documentElement);
}

window.DNHans = {convert, convertTree, start, watch};
document.dispatchEvent(new CustomEvent('dn:hans-ready'));
