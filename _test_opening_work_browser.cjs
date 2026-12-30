// What a phone has to lay out before a long page can be used, counted in characters, not in
// milliseconds: the count is the same on every computer, so a slower opening fails here even
// on a fast CI runner. A limit is about one and a half times the count of 2026-12-25. When a
// page fails, find what is laid out below the first screen (LAZY_BLOCKS in blog/blog-shared.js
// and assets/dn-below-fold.css); raise a limit only for text a reader sees at once.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://opening.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
// /tools: since D-58 a list of the scales comes first and the long explanations are folded, so two
// short sections (not one long one) lie within the margin the browser prepares ahead of scrolling.
const LIMITS = {
  '/': 700, '/blog/index': 1300, '/glossary': 1100, '/tools': 1300, '/exam/index': 4000, '/exam/fitz-28': 1200,
  '/blog/psoriasis-overview': 1400, '/blog/acne-overview': 1400, '/blog/photodynamic-therapy-overview': 2000, '/blog/topical-acids-patient': 1200,
};

module.exports = async function checkOpeningWork(browser) {
  const results = await Promise.all(Object.entries(LIMITS).map(async ([address, limit]) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const name = url.pathname === '/' ? '/index.html' : path.extname(url.pathname) ? url.pathname : url.pathname + '.html', file = path.join(process.cwd(), name);
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
      });
      const page = await context.newPage();
      // Hold the idle work back: what is laid out now is what the reader waited for.
      await page.addInitScript(() => { window.requestIdleCallback = () => 1; });
      await page.goto(ORIGIN + address, { waitUntil: 'load' });
      return await page.evaluate(address => {
        // A skipped block counts as visible itself; only what is inside it is not. Ask a child.
        const skipped = new Set();
        for (const el of document.querySelectorAll('body *')) {
          if (getComputedStyle(el).contentVisibility !== 'auto') continue;
          const probe = el.appendChild(document.createElement('i'));
          if (!probe.checkVisibility({ contentVisibilityAuto: true })) skipped.add(el);
          probe.remove();
        }
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        let below = 0, all = 0;
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          const el = node.parentElement, length = node.data.trim().length;
          if (!length || el.closest('script,style,noscript,template')) continue;
          all += length;
          if (!skipped.has(el) && el.checkVisibility({ contentVisibilityAuto: true }) && el.getBoundingClientRect().top >= innerHeight) below += length;
        }
        return { address, below, all };
      }, address).then(row => ({ ...row, limit }));
    } finally { await context.close(); }
  }));
  for (const row of results) console.log(`${row.address}: ${row.below} of ${row.all} characters below the first screen (limit ${row.limit})`);
  for (const row of results) {
    assert.ok(row.below <= row.limit, `${row.address}: ${row.below} characters below the first screen are laid out while the page opens, limit ${row.limit}`);
  }
};
