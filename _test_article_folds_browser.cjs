// Reading aids of 2026-12-30 (D-57) on real generated pages: folded parts, sources beside a
// citation number, tables as blocks on phones, the outline's mark, the drawing viewer, the
// search field on the phone home page and a tap that only closes the menu.
// Serves files from disk; nothing leaves the machine.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://article-folds.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

module.exports = async function checkArticleFolds(browser) {
  const csp = JSON.parse(fs.readFileSync('vercel.json', 'utf8')).headers.find(entry => entry.source === '/(.*)')
    .headers.find(header => header.key === 'Content-Security-Policy').value;
  async function visit(pathname, width, check, { oldSafari, ...options } = {}) {
    const context = await browser.newContext({ viewport: { width, height: 800 }, serviceWorkers: 'block', ...options });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const name = url.pathname === '/' ? '/index.html' : path.extname(url.pathname) ? url.pathname : url.pathname + '.html';
        const file = path.join(process.cwd(), name);
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', headers: { 'Content-Security-Policy': csp }, body: fs.readFileSync(file) });
      });
      const page = await context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      if (oldSafari) await page.addInitScript(() => {
        const sheet = new CSSStyleSheet();
        sheet.replaceSync('details:not([open])>:not(summary){display:none!important}');
        document.adoptedStyleSheets = [sheet];
      });
      await page.goto(ORIGIN + pathname);
      if (options.javaScriptEnabled !== false) await page.waitForFunction(() => window.DN && window.DN.langReady);
      await check(page);
      assert.deepEqual(errors, [], pathname);
    } finally { await context.close(); }
  }
  const phone = { isMobile: true, hasTouch: true };
  const folds = page => page.locator('.dn-fold').evaluateAll(all => all.map(fold => fold.open));
  const ARTICLE = '/blog/urticaria-overview';

  await Promise.all([
    // Older addresses before a heading open that heading's part, on arrival and from the page itself.
    ...[['/blog/perioral-dermatitis-guide', 'en-refs', 'refs'], ['/blog/perioral-dermatitis-guide', 'en-advanced', 'advanced'],
      ['/en/blog/sunscreen-myths', 'refs', 'refs-en']].map(([address, old]) => visit(address, 1280, async page => {
      await page.waitForSelector('.dn-fold', { state: 'attached' });
      const own = page.locator('#' + old);
      assert.equal(await own.evaluate(anchor => anchor.parentElement.tagName + anchor.parentElement.parentElement.className), 'SUMMARYdn-fold', address + '#' + old);
      await page.evaluate(id => { document.querySelectorAll('.dn-fold').forEach(fold => { fold.open = false; }); location.hash = id; }, old);
      await page.waitForFunction(id => document.getElementById(id).closest('.dn-fold').open, old);
      assert.equal((await folds(page)).filter(Boolean).length, 1, 'only that part opens');
    })),
    // Older Safari lays out nothing inside a closed fold: the drawing there still gets its phone form.
    visit(ARTICLE, 390, async page => {
      await page.waitForSelector('.dn-fold', { state: 'attached' });
      await page.waitForTimeout(1500);
      assert.equal(await page.locator('.dn-fold .dn-cut').count(), 0);
      await page.locator('.dn-fold summary').first().click();
      await page.waitForSelector('.dn-fold .dn-cut');
      assert.ok(await page.locator('.dn-fold .dn-cut svg').first().evaluate(part => part.getBoundingClientRect().width > 200));
    }, { ...phone, oldSafari: true }),
    visit(ARTICLE, 390, async page => {
      await page.waitForSelector('.dn-fold', { state: 'attached' });
      assert.deepEqual(await folds(page), [false, false], 'the professional part and the references start folded');
      assert.equal(await page.locator('.dn-fold h2#pro').count(), 1);
      // The outline opens the part it leads to.
      await page.evaluate(() => {
        const link = document.createElement('a');
        link.href = '#pro'; link.id = 'test-link'; link.textContent = 'x';
        document.querySelector('#proseZh').prepend(link);
        link.click();
      });
      assert.deepEqual(await folds(page), [true, false]);

      // A citation number: every number resolves, the card shows that source and gives focus back.
      await page.waitForSelector('.dn-cite-a', { state: 'attached' });
      const cite = page.locator('#activity ~ ul .dn-cite-a').first();
      await cite.scrollIntoViewIfNeeded();
      const number = Number((await cite.textContent()).match(/\d+/)[0]);
      const y = await page.evaluate(() => scrollY);
      await cite.click();
      const card = page.locator('#dn-cite-card');
      assert.equal(await card.isVisible(), true);
      assert.equal(await card.locator('li').first().textContent(),
        await page.locator('ol.references').first().locator('li').nth(number - 1).textContent());
      assert.equal(Math.abs(await page.evaluate(() => scrollY) - y) < 2, true, 'the reader keeps the place');
      await page.keyboard.press('Escape');
      assert.equal(await card.isVisible(), false);
      assert.equal(await cite.evaluate(link => link === document.activeElement), true);
      await cite.click();
      await card.locator('a').first().click();
      assert.equal((await folds(page))[1], true, 'the full list opens');

      // Printing gets everything.
      await page.evaluate(() => { document.querySelectorAll('.dn-fold').forEach(fold => { fold.open = false; }); window.dispatchEvent(new Event('beforeprint')); });
      assert.deepEqual(await folds(page), [true, true]);
      await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
      assert.deepEqual(await folds(page), [false, false]);

      // The viewer shows the whole drawing first, and a tap makes it large.
      const enlarge = page.locator('.dn-med-enlarge').first();
      await enlarge.scrollIntoViewIfNeeded();
      await enlarge.click();
      const view = page.locator('.dn-med-viewer-scroll');
      const spare = () => view.evaluate(box => box.scrollWidth - box.clientWidth);
      assert.equal(await spare() <= 1, true, 'the whole drawing fits');
      await view.locator('svg').click();
      assert.equal(await spare() > 300, true, 'large after a tap');
    }, phone),

    // A tall drawing on a desktop is shrunk to the window's height: a click still makes it large.
    visit('/blog/sunscreen-myths', 1440, async page => {
      const tall = page.locator('.dn-fig-zoom:has(svg[viewBox="0 0 400 560"])');
      await tall.locator('.dn-med-enlarge').click();
      const view = page.locator('.dn-med-viewer-scroll'), below = () => view.evaluate(box => box.scrollHeight - box.clientHeight);
      assert.equal(await below() <= 1, true, 'the whole drawing fits');
      await view.locator('svg').click();
      assert.equal(await below() > 300, true, 'large after a click');
      await view.locator('svg').click();
      assert.equal(await below() <= 1, true, 'whole again');
    }),
    // The search fills every window narrower than 768px.
    visit('/', 740, async page => {
      await page.locator('.mag-find').click();
      const box = await page.locator('#dn-cmdk-modal').boundingBox();
      assert.ok(box.width >= 739 && box.height >= 799, 'the search fills a phone held sideways');
    }, phone),

    // A link to the part, and a page without scripts.
    visit(ARTICLE + '#pro', 390, async page => {
      await page.waitForSelector('.dn-fold', { state: 'attached' });
      assert.deepEqual(await folds(page), [true, false]);
    }, phone),
    visit(ARTICLE, 390, async page => {
      assert.equal(await page.locator('ol.references li').first().isVisible(), true);
      assert.equal(await page.locator('h2#pro').isVisible(), true);
    }, { javaScriptEnabled: false }),

    // Tables: every value under the name of its own column; the numeric table keeps its first column.
    visit('/blog/biologics-overview', 390, async page => {
      await page.waitForSelector('.dn-stack', { state: 'attached' });
      const wrong = await page.locator('.dn-stack').evaluateAll(all => all.flatMap(table => {
        const names = [...table.tHead.rows[0].cells].map(cell => cell.textContent.trim());
        return [...table.tBodies].flatMap(body => [...body.rows]).filter(row => !row.classList.contains('dn-group'))
          .flatMap(row => [...row.cells].filter((cell, i) => i && cell.dataset.label !== names[i]).map(cell => cell.textContent));
      }));
      assert.deepEqual(wrong, []);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    }, phone),
    visit('/blog/photodynamic-therapy-overview', 390, async page => {
      await page.waitForSelector('table.dn', { state: 'attached' });
      const moved = await page.evaluate(() => {
        const frame = [...document.querySelectorAll('.dn-table-scroll')].find(box => box.scrollWidth > box.clientWidth + 60);
        frame.scrollLeft = 60;
        const row = [...frame.querySelectorAll('tbody tr')].find(item => item.cells.length > 2);
        return [frame.scrollLeft, Math.round(row.cells[0].getBoundingClientRect().left - frame.getBoundingClientRect().left)];
      });
      assert.deepEqual(moved, [60, 0]);
    }, phone),
    // A table of short words slides sideways; its words never stand on end. Numbers get no extra room.
    visit('/blog/topical-acids-patient', 390, async page => {
      await page.waitForFunction(() => document.querySelector('.dn-table-scroll th[style*="min-width"]'));
      await page.addStyleTag({ content: '*{content-visibility:visible!important}' });
      const narrow = await page.locator('.dn-table-scroll>table.dn:not(.dn-stack) tbody td').evaluateAll(cells => cells.filter(cell => {
        const box = getComputedStyle(cell), room = cell.clientWidth - parseFloat(box.paddingLeft) - parseFloat(box.paddingRight);
        return cell.getClientRects().length && cell.textContent.trim().length >= 5 && room < 4.5 * parseFloat(box.fontSize);
      }).map(cell => cell.textContent.trim()));
      assert.deepEqual(narrow, []);
    }, phone),
    visit('/blog/bimekizumab-hidradenitis-suppurativa', 390, async page => {
      await page.waitForFunction(() => document.querySelector('.dn-table-scroll th[style*="min-width"]'));
      assert.equal(await page.locator('.dn-table-scroll').first().evaluate(box => box.scrollWidth - box.clientWidth), 0);
    }, phone),
    // Nothing wider than the screen on the smallest phones, with every fold open.
    ...['/index', '/en/index', '/ja/index', '/ko/blog/urticaria-overview', '/en/blog/psoriasis-overview', '/blog/alopecia-areata', '/exam/fitz-28', '/exam/fitz-161', '/ja/exam/fitz-3', '/blog/vitiligo', '/ja/tools', '/about']
      .flatMap(pathname => [280, 320].map(width => visit(pathname, width, async page => {
        await page.evaluate(() => document.querySelectorAll('main details').forEach(el => { el.open = true; }));
        await page.addStyleTag({ content: '*{content-visibility:visible!important;font-family:Arial,"Liberation Sans",sans-serif!important}' });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, `${pathname} at ${width}px`);
      }, phone))),

    // The outline beside the text marks the section that was opened.
    visit(ARTICLE, 1440, async page => {
      await page.waitForSelector('#dn-toc-float a', { state: 'attached' });
      for (const index of [3, 9]) {
        const link = page.locator('#dn-toc-float a').nth(index);
        const id = await link.getAttribute('data-toc');
        await link.evaluate(item => item.click());
        await page.waitForFunction(key => {
          const now = document.querySelector('#dn-toc-float a[aria-current]');
          return now && now.dataset.toc === key;
        }, id);
      }
    }),

    // Home page: the search field under the slogan on phones only; a tap outside the menu only closes it.
    visit('/', 390, async page => {
      const field = page.locator('.mag-find');
      assert.equal(await field.evaluate(box => box.getBoundingClientRect().bottom < 420), true, 'near the top');
      await field.click();
      await page.waitForFunction(() => { const box = document.getElementById('dn-cmdk-overlay'); return box && box.classList.contains('open'); });
      await page.locator('#dn-cmdk-close').click();
      await page.locator('header button[aria-expanded]').first().click();
      const address = page.url();
      await page.touchscreen.tap(195, 700);
      await page.waitForFunction(() => document.querySelector('header button[aria-expanded]').getAttribute('aria-expanded') === 'false');
      assert.equal(page.url(), address, 'the link behind the menu is not opened');
    }, phone),
    visit('/', 1440, async page => { assert.equal(await page.locator('.mag-find').isVisible(), false); }),
  ]);
};
