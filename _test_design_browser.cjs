// The approved 2026-12-22 design on real generated pages: palette, serif headings whose
// every character is in the page's own font file, the phone home order (cover, articles,
// topics), the desktop two-column opening, and no sideways scrolling in five languages.
// Serves files from disk; nothing leaves the machine.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://design.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

module.exports = async function checkDesign(browser) {
  async function visit(pathname, width, scheme, check) {
    const context = await browser.newContext({ viewport: { width, height: 800 }, colorScheme: scheme, serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.host === 'fonts.googleapis.com') return route.fulfill({ contentType: 'text/css', body: '/* no glyphs needed */' });
        if (url.origin !== ORIGIN) return route.abort();
        let name = url.pathname.endsWith('/') ? url.pathname + 'index.html' : url.pathname;
        if (!path.extname(name)) name += '.html';
        const file = path.join(process.cwd(), name);
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
      });
      const page = await context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(ORIGIN + pathname);
      await page.waitForFunction(() => window.DN && window.DN.langReady);
      await check(page);
      assert.deepEqual(errors, [], pathname);
    } finally { await context.close(); }
  }
  // Text in the serif family with a character the page did not ask for shows two typefaces in one line.
  const uncovered = page => page.evaluate(async () => {
    for (let y = 0; y < document.documentElement.scrollHeight && y < 60000; y += 2000) { scrollTo(0, y); await new Promise(done => setTimeout(done, 30)); }
    const have = new Set(new URL([...document.querySelectorAll('link[data-dn-serif]')].pop().href).searchParams.get('text'));
    return [...document.querySelectorAll('body *')].filter(el => !el.closest('script,style,svg,noscript,template')).map(el => {
      const text = [...el.childNodes].filter(node => node.nodeType === 3).map(node => node.textContent).join('').trim();
      return text && /^["']?Noto Serif/.test(getComputedStyle(el).fontFamily) && [...text].some(char => char.trim() && !have.has(char)) ? el.tagName + ' ' + text.slice(0, 40) : '';
    }).filter(Boolean);
  });
  const fits = page => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  const ARTICLE = '/blog/perioral-dermatitis-guide';
  const jobs = [
    () => visit('/', 390, 'light', async page => {
      const box = selector => page.locator(selector).first().evaluate(el => { const r = el.getBoundingClientRect(); return { top: r.top + scrollY, width: r.width, height: r.height }; });
      const cover = await box('.mag-card-cover:visible'), list = await box('#articles .article-list'), hub = await box('#dn-hub');
      assert.ok(cover.width > 330 && cover.height > 220, 'the cover picture fills the phone width');
      assert.ok(cover.top < list.top && list.top < hub.top, 'cover, then articles, then topics');
      const pinned = await box('#articles [data-dn-pinned]');
      assert.ok(cover.top < pinned.top && pinned.top + pinned.height <= list.top, 'the pinned card stands above the article list');
      const pills = await page.locator('#articles .article-list ~ div a:visible').evaluateAll(links => links.map(link => { const r = link.getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom) }; }));
      assert.ok(pills.length === 5 && pills.every(one => pills.every(two => two.top <= one.top || two.top - one.bottom >= 6)), 'wrapped links keep a gap between rows');
      assert.equal(await page.locator('#dn-article-list > .article-list-item:visible').count(), 5);
      assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), 'rgb(253, 252, 250)');
    }),
    () => visit('/', 1440, 'light', async page => {
      const [title, cover, hub] = await page.evaluate(() => ['.mag-title', '.mag-feature', '#dn-hub'].map(q => { const r = document.querySelector(q).getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top }; }));
      assert.ok(cover.left >= title.right, 'text left, picture right');
      assert.ok(Math.abs(title.left - hub.left) <= 1, 'one left edge');
      const rows = await page.locator('#dn-article-list > .article-list-item:visible').evaluateAll(items => items.map(item => Math.round(item.getBoundingClientRect().left)));
      assert.ok(rows.length === 5 && new Set(rows).size === 1, 'one article a row');
    }),
    // A topic chip adds the other article titles: the heading font must follow.
    ...['', '/en', '/zh-hans', '/ko', '/ja'].map(prefix => () => visit(prefix + '/', 1280, 'light', async page => {
      await page.locator('#dn-hub .dn-tag-card .dn-tag-chip').first().click();
      await page.waitForFunction(() => document.querySelectorAll('link[data-dn-serif]').length === 1 && document.getElementById('dn-hub-list'));
      assert.deepEqual(await uncovered(page), [], prefix + '/ after a topic filter');
    })),
    () => visit(ARTICLE, 390, 'light', async page => {
      const [box, lede] = await page.evaluate(() => ['.key-points', 'main p.tldr'].map(q => getComputedStyle(document.querySelector(q)).backgroundColor));
      assert.equal(box, 'rgb(245, 242, 236)', 'the key points keep the quiet warm box');
      assert.equal(lede, 'rgba(0, 0, 0, 0)', 'the opening paragraph has none');
    }),
    () => visit(ARTICLE, 390, 'dark', async page => {
      // The theme is applied when the page is idle, within 1.5 seconds (DN.initDarkMode).
      await page.waitForFunction(() => document.documentElement.dataset.theme);
      assert.notEqual(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), 'rgb(253, 252, 250)');
    }),
    ...['', '/en', '/zh-hans', '/ko', '/ja'].flatMap(prefix => ['/', '/blog/', ARTICLE, '/blog/acne-overview', '/exam/', '/exam/fitz-28'].map(route =>
      () => visit(prefix + route, prefix === '' || route === '/' ? 390 : 1280, 'light', async page => {
        assert.deepEqual(await uncovered(page), [], prefix + route);
        assert.ok(await fits(page) <= 0, prefix + route + ' scrolls sideways');
      }))),
  ];
  await Promise.all([0, 1, 2, 3].map(async () => { for (let job; (job = jobs.shift());) await job(); }));
};
