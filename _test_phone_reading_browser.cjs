// Phone reading aids on real generated pages: the toolbar's outline sheet and
// question link, the folded text-size control, wide exam tables and the image
// links that fold on phones only. Serves files from disk; nothing leaves the machine.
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
      assert.deepEqual(await labels(page), ['首頁', '文章', '考試', '目錄', '字級']);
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

      // Text size opens from the toolbar and closes outside.
      const sizer = page.locator('#dn-font-sizer'), size = page.locator('#dn-sticky-cta [data-cta="size"]');
      await sizer.waitFor({ state: 'attached' });
      // The toolbar hides while reading down and returns on the way up. Wait for the
      // hiding first: until the jump's scroll event runs, it still has its shown style.
      const moved = y => page.waitForFunction(value => document.getElementById('dn-sticky-cta').style.transform === value, 'translateY(' + y + ')');
      await moved('110%');
      await page.evaluate(() => window.scrollBy({ top: -40, behavior: 'instant' }));
      await moved('0px');
      assert.equal(await sizer.locator('button[data-size="L"]').isVisible(), false);
      await size.click();
      await sizer.locator('button[data-size="L"]').focus();
      await page.keyboard.press('Escape');
      assert.equal(await sizer.locator('button[data-size="L"]').isVisible(), false);
      assert.equal(await size.evaluate(el => el === document.activeElement), true, 'Escape returns to the toolbar button');
      await size.click();
      await sizer.locator('button[data-size="L"]').click();
      assert.equal(await page.evaluate(() => localStorage.getItem('dn-font-size')), 'L');
      await page.mouse.click(100, 300);
      assert.equal(await sizer.locator('button[data-size="L"]').isVisible(), false);
    }),
    visit(ARTICLE, 1280, async page => {
      assert.equal(await page.locator('#dn-fs-toggle').isVisible(), false, 'desktop keeps the full control');
      assert.equal(await page.locator('#dn-sticky-cta').isVisible(), false);
    }),
    visit('/en' + ARTICLE, 375, async page => assert.deepEqual(await labels(page), ['Home', 'Articles', 'Exam', 'Contents', 'Text size'])),
    visit('/zh-hans' + ARTICLE, 375, async page => {
      await page.waitForFunction(() => document.querySelector('#dn-sticky-cta [data-cta="toc"]').textContent.trim() === '目录');
    }),
    visit('/ja' + ARTICLE, 375, async page => assert.equal((await labels(page))[3], '目次')),
    visit(CHAPTER, 375, async page => {
      assert.deepEqual(await labels(page), ['首頁', '文章', '考試', '目錄', '考題']);
      assert.equal(await page.locator('.ex-links ul').first().isVisible(), false, 'image links fold on phones');
      await page.locator('.ex-links summary').click();
      assert.equal(await page.locator('.ex-links ul').first().isVisible(), true);
      const wide = page.locator('.ex-notes .ex-table-wrap.ex-wide');
      // Tables are measured once the page is laid out in steps (DN.afterLayout).
      await wide.first().waitFor();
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
      // A browser that cannot show a closed list by CSS keeps its summary a control until a script opens the list.
      const stuck = await page.evaluate(() => {
        const found = [], walk = (rules, guarded) => [...rules].forEach(rule => {
          if (rule.style && rule.style.pointerEvents === 'none' && /\.ex-links/.test(rule.selectorText) && !guarded && !/\[open\]/.test(rule.selectorText)) found.push(rule.selectorText);
          if (rule.cssRules) walk(rule.cssRules, guarded || (rule instanceof CSSSupportsRule && /details-content/.test(rule.conditionText)));
        });
        [...document.styleSheets].forEach(sheet => { try { walk(sheet.cssRules, false); } catch { /* another origin */ } });
        return found;
      });
      assert.deepEqual(stuck, [], 'no closed list without a way to open it');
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
    // The home page has no outline: search takes its place.
    visit('/index.html', 375, async page => assert.deepEqual(await labels(page), ['首頁', '文章', '考試', '搜尋'])),
  ]);
};
