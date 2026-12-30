// Choosing a topic or searching shows the articles right where the reader is looking: they used to
// open above the topics on phones, out of sight (2026-12-23). Also: folded lines look alike.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://topic-results.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

module.exports = async function checkTopicResults(browser) {
  async function open(address, width, check, { height = 800, bundle = null } = {}) {
    const context = await browser.newContext({ viewport: { width, height }, isMobile: width < 768, hasTouch: width < 768, reducedMotion: 'reduce', serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const name = url.pathname.endsWith('/') ? url.pathname + 'index.html' : path.extname(url.pathname) ? url.pathname : url.pathname + '.html';
        const file = path.join(process.cwd(), name);
        if (bundle !== null && name.endsWith('/blog-search.min.js')) return route.fulfill({ contentType: 'text/javascript', body: bundle });
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
      });
      const page = await context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(ORIGIN + address, { waitUntil: 'load' });
      await check(page);
      assert.deepEqual(errors, [], address);
    } finally { await context.close(); }
  }
  const state = page => page.evaluate(() => {
    const seen = selector => [...document.querySelectorAll(selector)].filter(el => el.getClientRects().length);
    const box = el => el.getBoundingClientRect(), cards = seen('#dn-hub-results .article-list-item');
    return { cards: cards.length, first: cards.length ? box(cards[0]).top : null, status: box(document.getElementById('dn-search-status')).top,
      text: document.getElementById('dn-search-status').textContent, height: innerHeight,
      chips: box(document.getElementById('dn-tag-chips')), input: box(document.getElementById('dn-search-input')).bottom,
      latest: seen('.dn-latest .article-list-item').map(el => el.getAttribute('href')) };
  });
  // Scrolling and the phone's folding list settle within a frame or two.
  const settle = page => page.waitForTimeout(250);

  const jobs = [];
  for (const [address, home] of [['/', true], ['/en/', true], ['/zh-hans/', true], ['/ko/', true], ['/ja/', true], ['/blog/', false]]) for (const width of [390, 1280]) {
    jobs.push(() => open(address, width, async page => {
      const label = `${address} ${width}`, phone = width < 768;
      await page.locator('.dn-tag-chip').first().waitFor();
      const before = await state(page);
      const near = (now, what) => {
        assert.ok(now.cards > 0, `${label}: ${what} lists articles`);
        assert.ok(now.status >= 0 && now.first < now.height * .85, `${label}: ${what} is on screen (${now.first} of ${now.height})`);
        assert.equal(now.latest.length, 7);
        assert.deepEqual(now.latest, before.latest, `${label}: the latest articles stay as they are`);
      };
      await page.locator('.dn-tag-chips-row-primary .dn-tag-chip').nth(1).click();
      await settle(page);
      const quick = await state(page);
      near(quick, 'a quick topic');
      assert.ok(quick.first > quick.chips.bottom && quick.first - quick.chips.bottom < 140, `${label}: the articles follow the topics`);
      if (phone) await page.locator('.dn-tag-more > summary').click();
      const topic = page.locator('.dn-tag-card .dn-tag-chip').nth(5), name = await topic.locator('span').first().textContent();
      await topic.click();
      await settle(page);
      const chosen = await state(page);
      near(chosen, 'a condition');
      assert.ok(chosen.text.includes(name), `${label}: the heading names ${name}: ${chosen.text}`);
      assert.equal(await page.locator('.dn-tag-more').evaluate(el => el.open), !phone, `${label}: the phone's list folds after a choice`);
      if (home && phone) {
        // The phone home page has its search field under the slogan; the hub's own is not shown twice.
        assert.equal(await page.locator('#dn-search-input').isVisible(), false, label);
        await page.locator('.dn-hub-clear').click();
        await settle(page);
        assert.equal((await state(page)).cards, 0, `${label}: the filter can be closed`);
        await page.locator('.mag-find').click();
        await page.locator('#dn-cmdk-input').waitFor({ state: 'visible' });
        return;
      }
      await page.locator('#dn-search-input').fill('psoriasis');
      await settle(page);
      const found = await state(page);
      near(found, 'a search');
      assert.ok(found.first > found.input && found.first - found.input < 140 && found.first < found.chips.top, `${label}: results follow the search box`);
      assert.equal(await page.evaluate(() => document.activeElement.id), 'dn-search-input', `${label}: typing goes on`);
      await page.locator('.dn-hub-clear').click();
      await settle(page);
      assert.equal((await state(page)).cards, 0, `${label}: the filter can be closed`);
      assert.equal(await page.locator('#dn-search-input').inputValue(), '');
      assert.equal(await page.locator('.dn-hub-clear').isVisible(), false);
      if (!home) assert.ok(await page.locator('#dn-topic-index li a:visible').count() > 40, `${label}: every article is listed by topic`);
    }));
  }
  // On a short window a topic chosen with the keyboard scrolls out of sight: Tab goes on from the results.
  jobs.push(() => open('/', 1280, async page => {
    const chip = page.locator('.dn-tag-chips-row-primary .dn-tag-chip').nth(1);
    await chip.waitFor();
    await chip.focus();
    await page.keyboard.press('Shift+Tab'); await page.keyboard.press('Tab'); // focus as a keyboard user has it
    await page.keyboard.press('Enter');
    await settle(page);
    const [id, top] = await page.evaluate(() => [document.activeElement.id, document.activeElement.getBoundingClientRect().top]);
    assert.equal(id, 'dn-search-status', 'focus is on the results');
    assert.ok(top >= 0 && top < 420, 'and on screen: ' + top);
  }, { height: 420 }));
  jobs.push(() => open('/', 1280, async page => {
    await page.locator('#dn-search-input').fill('换药');
    await page.waitForFunction(() => window.DN.traditionalQuery);
    await settle(page);
    const hrefs = await page.locator('#dn-hub-results .article-list-item:visible').evaluateAll(cards => cards.map(card => card.getAttribute('href')));
    assert.ok(hrefs.some(href => /jak/.test(href)), 'a Simplified title word finds the article: ' + hrefs);
    await page.locator('#dn-search-input').fill('牛皮癬');
    await settle(page);
    assert.ok((await state(page)).cards > 0, 'an everyday name finds its article');
  }));
  // An older search bundle without the everyday words must not keep the page busy.
  jobs.push(() => open('/', 1280, async page => {
    await page.locator('#dn-search-input').fill('psoriasis');
    await settle(page);
    assert.ok((await state(page)).cards > 0, 'the catalog still answers');
  }, { bundle: '' }));
  jobs.push(() => open('/exam/fitz-105', 390, async page => {
    const looks = await page.evaluate(() => ['.ex-more-info>summary', '.ex-links summary h2', '.ex-toc-mobile>summary'].map(selector => {
      const el = document.querySelector(selector), style = getComputedStyle(el), row = el.closest('summary').getBoundingClientRect();
      return [style.fontFamily, style.fontSize, style.fontWeight, style.color, Math.round(row.left), Math.round(row.height)].join(' ');
    }));
    assert.equal(new Set(looks).size, 1, 'the three folded lines of a chapter look alike: ' + looks.join(' | '));
    const parts = await page.evaluate(() => [...document.querySelectorAll('.ex-legend>span')].map(el => el.getClientRects().length));
    assert.deepEqual(parts, [1, 1, 1], 'each marker stays with its meaning');
  }));
  let next = 0;
  await Promise.all([1, 2, 3, 4].map(async () => { while (next < jobs.length) await jobs[next++](); }));
  return { cases: jobs.length };
};
