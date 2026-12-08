// zh-Hans mirror pages (DECISIONS D-24): record the page as the generator
// wrote it, before any page script runs. Bundled by _build_hans.mjs into
// assets/hans/hans-watch.js, which _gen_hans_pages.py loads as the first
// deferred script, so it runs after parsing and before blog-shared.js.
//
// Every node present now is already Simplified. What page scripts change
// afterwards comes from zh-Hant JavaScript and is queued for
// hans.bundle.js (loaded later, when the browser is idle), whose watch()
// converts the queued changes and only those.
import {WATCH_ATTRS} from './_hans_core.mjs';

const root = document.documentElement;
const done = new WeakSet([root]);
const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
for (let node = walker.nextNode(); node; node = walker.nextNode()) done.add(node);
const q = [];
const mo = new MutationObserver((records) => { for (const record of records) q.push(record); });
mo.observe(root, {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: WATCH_ATTRS});
// stop(): release the recorder and its queued records (and the nodes they
// reference) when the scripts that would drain it fail to load.
const watch = {done, q, mo, stop() {
  if (watch.mo) { watch.mo.disconnect(); watch.mo = null; q.length = 0; }
}};
window.DNHansWatch = watch;
