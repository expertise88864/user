'use strict';
// The reference pages (D-58): calculators, glossary, disease figures, support and the page for a
// wrong address. Serves files from disk; nothing leaves the machine.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://reference.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png' };
const LANGS = ['', '/en', '/ko', '/ja', '/zh-hans'];

module.exports = async function checkReferencePages(browser) {
  async function visit(pathname, width, scheme, check) {
    const context = await browser.newContext({ viewport: { width, height: 844 }, colorScheme: scheme, serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const name = path.extname(url.pathname) ? url.pathname : url.pathname + '.html';
        const file = path.join(process.cwd(), decodeURIComponent(name));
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

  // Every page, every language: nothing wider than the screen, no text under 13px, a line icon for the theme.
  const pages = LANGS.flatMap(lang => ['/tools', '/glossary', '/dashboard', '/support'].map(name => lang + name)).concat('/404');
  for (const [width, scheme] of [[360, 'light'], [1280, 'dark']]) {
    for (let i = 0; i < pages.length; i += 5) {
      await Promise.all(pages.slice(i, i + 5).map(pathname => visit(pathname, width, scheme, async page => {
        const at = `${pathname} at ${width}px`;
        // Blocks further down are laid out only when reached, and long parts are folded: measure them too.
        await page.addStyleTag({ content: '*{content-visibility:visible!important}' });
        await page.evaluate(() => document.querySelectorAll('main details').forEach(el => { el.open = true; }));
        const found = await page.evaluate(() => ({
          over: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          h1: document.querySelectorAll('main h1').length,
          small: [...document.querySelectorAll('.pg-wrap *')].filter(el => el.getClientRects().length && !el.closest('.pg-sr') &&
            [...el.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(el).fontSize) < 13).map(el => el.textContent.trim().slice(0, 30)),
          moon: getComputedStyle(document.getElementById('dn-nav-theme'), '::before').maskImage,
          headings: [...document.querySelectorAll('main h2')].flatMap(el => el.innerText.split('\n')).filter(line => /^\s*(?:\d\d\S|—)/.test(line)),
          labels: document.documentElement.lang.startsWith('en') ? [...document.querySelectorAll('main [aria-label]')].map(el => el.getAttribute('aria-label')).filter(label => /[\u4e00-\u9fff]/.test(label)) : [],
          emoji: getComputedStyle(document.getElementById('dn-nav-theme')).fontSize,
          plain: [...document.querySelectorAll('.pg .crumbs a')].filter(el => !getComputedStyle(el).textDecorationLine.includes('underline')).length,
        }));
        assert.equal(found.over, 0, `${at}: nothing scrolls sideways`);
        assert.deepEqual(found.headings, [], `${at}: no leftover number or dash before a heading`);
        assert.deepEqual(found.labels, [], `${at}: labels in the page's language`);
        assert.equal(found.h1, 1, `${at}: one title`);
        assert.deepEqual(found.small, [], `${at}: text is at least 13px`);
        assert.match(found.moon, /svg/, `${at}: the theme button shows a line icon`);
        assert.equal(found.emoji, '0px', `${at}: and no emoji`);
        assert.equal(found.plain, 0, `${at}: a link beside plain text is not told apart by colour alone`);
      })));
    }
  }

  // DESIGN.md (D-61): one breadcrumb, one search box and one fold mark on every kind of page.
  for (const [pathname, search, fold] of [
    ['/about', null, null], ['/tools', null, '.pg-fold'], ['/glossary', '.gloss-search input', null],
    ['/blog/index', '#dn-search-input', null], ['/exam/index', '.ex-search-input', '.ex-more-info'],
    ['/exam/fitz-28', null, '.ex-toc-mobile'], ['/blog/alopecia-areata', null, '.dn-fold'],
    ['/blog/dermatology-faq', null, '.faq:not([open])'], ['/en/blog/urticaria-overview', null, '.dn-faq-item:not([open])'],
  ]) {
    await visit(pathname, 390, 'light', async page => {
      if (search) await page.locator(search).first().waitFor({ state: 'attached' });
      if (fold) await page.locator(`${fold} > summary`).first().waitFor({ state: 'attached' });
      const found = await page.evaluate(([box, mark]) => {
        const style = (el, pseudo) => el && getComputedStyle(el, pseudo);
        const crumb = document.querySelector('.crumbs a, nav[aria-label="breadcrumb" i] a');
        const input = box && style(document.querySelector(box));
        const after = mark && style(document.querySelector(`${mark} > summary`), '::after');
        return {
          crumb: crumb && [style(crumb).fontSize, style(crumb).textDecorationLine],
          input: input && [input.height, input.borderTopWidth, input.borderTopColor, input.borderTopLeftRadius],
          mark: after && [after.content, after.borderRightWidth, after.borderBottomWidth],
        };
      }, [search, fold]);
      if (pathname !== '/blog/index') assert.deepEqual(found.crumb, ['14px', 'underline'], `${pathname}: breadcrumb`);
      if (search) assert.deepEqual(found.input, ['52px', '1px', 'rgb(38, 37, 35)', '8px'], `${pathname}: search box`);
      if (fold) assert.deepEqual(found.mark, ['""', '2px', '2px'], `${pathname}: chevron`);
    });
  }

  // Each scale in the list leads to its own section on the page and to a calculator that exists.
  await visit('/tools', 390, 'light', async page => {
    const broken = await page.evaluate(() => [...document.querySelectorAll('.pg-index li')].filter(li =>
      !document.getElementById(li.querySelector('.pg-ix-name').getAttribute('href').slice(1))).length);
    assert.equal(await page.locator('.pg-index li').count(), 10);
    assert.equal(broken, 0, 'every scale has its section');
    for (const href of await page.locator('.pg-ix-go').evaluateAll(links => links.map(a => a.getAttribute('href')))) {
      const [file, id] = href.split('#');
      await visit(file + '#' + id, 390, 'light', article => article.locator('#' + id).waitFor({ state: 'attached', timeout: 15000 }));
    }
    const fold = page.locator('.pg-fold').first();
    assert.equal(await fold.evaluate(el => el.open), false);
    await fold.locator('summary').click();
    assert.equal(await fold.locator('.pg-fold-body').isVisible(), true);
  });

  // The filter leaves only the sections that still have an entry, and gives them all back.
  await visit('/glossary', 390, 'light', async page => {
    const shown = () => page.evaluate(() => ({
      cards: [...document.querySelectorAll('.gloss-card')].filter(el => el.getClientRects().length).length,
      sections: [...document.querySelectorAll('.gloss-section')].filter(el => el.getClientRects().length).length,
      empty: [...document.querySelectorAll('.gloss-section')].filter(el => el.getClientRects().length && ![...el.querySelectorAll('.gloss-card')].some(c => c.getClientRects().length)).length,
    }));
    const all = await shown();
    assert.equal(all.cards, 74);
    await page.locator('#dn-gloss-search').fill('IL-17');
    const some = await shown();
    assert(some.cards > 0 && some.cards < 10 && some.sections < all.sections, JSON.stringify(some));
    assert.equal(some.empty, 0, 'no heading without an entry');
    await page.locator('#dn-gloss-search').fill('zzzz');
    assert.equal((await shown()).sections, 0);
    assert((await page.locator('#dn-gloss-status').textContent()).length > 0, 'the reader is told nothing matched');
    await page.locator('#dn-gloss-search').fill('');
    assert.deepEqual(await shown(), all);
  });

  // The reading record counts published articles only and can be cleared.
  await visit('/dashboard', 390, 'light', async page => {
    const record = () => page.evaluate(() => [document.getElementById('dn-reading-map-stats').textContent,
      document.getElementById('dn-reading-map-reset').hidden, document.getElementById('dn-reading-bar').style.width === '0%']);
    const total = await page.evaluate(() => DN.publishedArticles().length);
    assert.deepEqual(await record(), [`0 / ${total}`, true, true]);
    await page.evaluate(() => { const [a, b] = DN.publishedArticles(); DN.markRead(a.slug); DN.markRead(b.slug); DN.markRead('no-such-article'); });
    await page.reload();
    await page.waitForFunction(() => window.DN && window.DN.langReady);
    assert.deepEqual(await record(), [`2 / ${total}`, false, false]);
    page.once('dialog', dialog => dialog.accept());
    await page.locator('#dn-reading-map-reset').click();
    assert.deepEqual(await record(), [`0 / ${total}`, true, true]);
  });
  return { pages: pages.length };
};
