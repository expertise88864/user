// Phone reading aids on real generated pages: the toolbar's outline sheet and
// question link, the folded text-size control, wide exam tables and the image
// links that fold on phones only; plus article cover titles that must stay
// inside the artwork. Serves files from disk; nothing leaves the machine.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://phone-reading.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

module.exports = async function checkPhoneReading(browser) {
  const csp = JSON.parse(fs.readFileSync('vercel.json', 'utf8')).headers.find(entry => entry.source === '/(.*)')
    .headers.find(header => header.key === 'Content-Security-Policy').value;
  async function visit(pathname, width, check) {
    const context = await browser.newContext({ viewport: { width, height: 760 }, serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const file = path.join(process.cwd(), path.extname(url.pathname) ? url.pathname : url.pathname + '.html');
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', headers: { 'Content-Security-Policy': csp }, body: fs.readFileSync(file) });
      });
      const page = await context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(ORIGIN + pathname);
      await page.waitForFunction(() => window.DN && window.DN.langReady && document.getElementById('dn-sticky-cta'));
      await check(page);
      assert.deepEqual(errors, [], pathname);
    } finally { await context.close(); }
  }
  const labels = page => page.locator('#dn-sticky-cta > *').evaluateAll(items => items.map(item => item.textContent.trim()));
  const top = (page, id) => page.waitForFunction(key => {
    const y = document.getElementById(key).getBoundingClientRect().top;
    return y >= 64 && y < 200; // below the 64px sticky header, not under it
  }, id);

  const ARTICLE = '/blog/perioral-dermatitis-guide', CHAPTER = '/exam/fitz-28';
  await Promise.all([
    visit(ARTICLE, 375, async page => {
      assert.deepEqual(await labels(page), ['首頁', '最新文章', '目錄', '關於我']);
      const button = page.locator('#dn-sticky-cta [data-cta="toc"]');
      await button.click();
      const sheet = page.locator('#dn-outline');
      assert.equal(await sheet.evaluate(el => el.matches(':modal')), true, 'the sheet keeps focus inside');
      assert.equal(await sheet.getAttribute('aria-label'), '目錄');
      assert.equal(await sheet.locator('a').count(), await page.locator('#dn-inline-toc a').count());
      await page.keyboard.press('Escape');
      assert.equal(await sheet.evaluate(el => el.open), false);
      assert.equal(await button.evaluate(el => el === document.activeElement), true, 'focus returns to the button');
      await button.click();
      await sheet.locator('a[href="#symptoms"]').click();
      assert.equal(await sheet.evaluate(el => el.open), false);
      await top(page, 'symptoms');

      // Text size: one 44px-wide button until it is opened, and it closes outside.
      const sizer = page.locator('#dn-font-sizer'), toggle = page.locator('#dn-fs-toggle');
      await page.waitForFunction(() => getComputedStyle(document.getElementById('dn-font-sizer')).pointerEvents === 'auto');
      assert.ok((await sizer.boundingBox()).width <= 48);
      assert.equal(await sizer.locator('button[data-size="L"]').isVisible(), false);
      await toggle.click();
      assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
      await sizer.locator('button[data-size="L"]').click();
      assert.equal(await page.evaluate(() => localStorage.getItem('dn-font-size')), 'L');
      await page.mouse.click(100, 300);
      assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
      const [low, high] = await Promise.all([sizer.boundingBox(), page.locator('#dn-totop').boundingBox()]);
      if (high) assert.ok(high.y + high.height <= low.y, 'back-to-top sits above the text-size button');
    }),
    visit(ARTICLE, 1280, async page => {
      assert.equal(await page.locator('#dn-fs-toggle').isVisible(), false, 'desktop keeps the full control');
      assert.equal(await page.locator('#dn-sticky-cta').isVisible(), false);
    }),
    visit('/en' + ARTICLE, 375, async page => assert.deepEqual(await labels(page), ['Home', 'Latest', 'Contents', 'About'])),
    visit('/zh-hans' + ARTICLE, 375, async page => {
      await page.waitForFunction(() => document.querySelector('#dn-sticky-cta [data-cta="toc"]').textContent.trim() === '目录');
    }),
    visit('/ja' + ARTICLE, 375, async page => assert.equal((await labels(page))[2], '目次')),
    visit(CHAPTER, 375, async page => {
      assert.deepEqual(await labels(page), ['首頁', '專科考試', '目錄', '考題', '關於我']);
      assert.equal(await page.locator('.ex-links ul').first().isVisible(), false, 'image links fold on phones');
      await page.locator('.ex-links summary').click();
      assert.equal(await page.locator('.ex-links ul').first().isVisible(), true);
      const wide = page.locator('.ex-notes .ex-table-wrap.ex-wide');
      const count = await wide.count();
      assert.ok(count > 0);
      await page.evaluate(() => window.dispatchEvent(new Event('resize')));
      assert.equal(await wide.count(), count, 'measuring again gives the same tables');
      const [before, after, atEnd] = await wide.first().evaluate(async wrap => {
        const cell = wrap.querySelector('tr > :first-child'), left = () => Math.round(cell.getBoundingClientRect().left);
        const start = left();
        wrap.scrollLeft = wrap.scrollWidth;
        await new Promise(done => setTimeout(done, 100));
        return [start, left(), wrap.classList.contains('ex-end')];
      });
      assert.ok(Math.abs(before - after) <= 1, 'the first column stays in view');
      assert.equal(atEnd, true, 'the fade ends with the table');
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.locator('#dn-sticky-cta [data-cta="questions"]').click();
      await top(page, 'qs-h');
    }),
    visit(CHAPTER, 1280, async page => {
      const list = page.locator('.ex-links ul').first(), details = page.locator('.ex-links details'), open = () => details.evaluate(el => el.open);
      assert.equal(await list.isVisible(), true, 'desktop shows the image links');
      const summary = page.locator('.ex-links summary');
      assert.equal(await summary.evaluate(el => el.tabIndex), -1, 'no keyboard stop on desktop');
      await summary.evaluate(el => el.click());
      assert.equal(await open(), true, 'desktop cannot fold the list');
      await page.setViewportSize({ width: 375, height: 760 });
      await page.waitForFunction(() => !document.querySelector('.ex-links details').open);
      await page.evaluate(() => window.dispatchEvent(new Event('beforeprint')));
      assert.equal(await open(), true, 'print shows the list');
      await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
      assert.equal(await open(), false, 'printing keeps the reader\'s own state');
      await page.setViewportSize({ width: 1280, height: 760 });
      await page.waitForFunction(() => document.querySelector('.ex-links details').open);
    }),
    // The home page has no outline, so its toolbar stays as it was.
    visit('/index.html', 375, async page => assert.deepEqual(await labels(page), ['首頁', '最新文章', '關於我'])),
    // Long titles, with and without CJK, in each language.
    ...['/blog/perioral-dermatitis-guide', '/blog/spironolactone-dermatology-safety', '/blog/biologics-overview'].flatMap(route =>
      ['', '/en', '/ko', '/ja'].map(prefix => visit(prefix + route, 1280, async page => {
        await page.locator('#dn-article-hero svg').waitFor({ state: 'attached' });
        const outside = await page.evaluate(() => {
          const svg = document.querySelector('#dn-article-hero svg'), box = svg.getBoundingClientRect();
          return [...svg.querySelectorAll('text')].filter(t => { const b = t.getBoundingClientRect(); return b.right > box.right || b.top < box.top; }).map(t => t.textContent);
        });
        assert.deepEqual(outside, [], prefix + route + ': cover text runs off the artwork');
      }))),
  ]);
};
