// zh-Hans mirror and language choice in a real browser (DECISIONS D-24):
// the #dn-lang-pref head redirect, the first-visit suggestion bar, the
// language menu (blog/blog-lang.js) and the client-side Simplified view on
// the exam section.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://hans-choice.test';
const ARTICLE = '/blog/psoriasis-overview';
const MIRROR = '/zh-hans' + ARTICLE;

function serve(context, root) {
  return context.route('**/*', route => {
    const request = route.request(), url = new URL(request.url());
    if (url.origin !== ORIGIN || request.method() !== 'GET') return route.abort();
    let name = decodeURIComponent(url.pathname).slice(1);
    if (!name) name = 'index.html';
    else if (['zh-hans', 'blog', 'zh-hans/blog', 'exam'].includes(name)) name += '/index.html';
    else if (!path.extname(name)) name += '.html';
    if (name.includes('\\') || name.split('/').some(part => part.startsWith('.')) ||
        !/^(?:zh-hans\/|blog\/|exam\/|assets\/|data\/|index\.html$)/.test(name) ||
        name === 'assets/inline/analytics-loader.js') return route.abort();
    const file = path.resolve(root, name);
    if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      return route.fulfill({ status: 404, body: '' });
    }
    const contentType = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
      '.svg': 'image/svg+xml', '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png',
      '.woff2': 'font/woff2' }[path.extname(file)];
    if (!contentType) return route.abort();
    return route.fulfill({ status: 200, contentType, body: fs.readFileSync(file) });
  });
}

const langReady = page => page.waitForFunction(() => window.DN && window.DN.langReady === true);

async function withContext(browser, options, init, fn) {
  const context = await browser.newContext({ serviceWorkers: 'block', reducedMotion: 'reduce', ...options });
  try {
    // Playwright marks itself as automation; the suggestion bar skips webdriver.
    await context.addInitScript(() => { Object.defineProperty(navigator, 'webdriver', { get: () => false }); });
    if (init) await context.addInitScript(init);
    await serve(context, process.cwd());
    const page = await context.newPage();
    await fn(page);
  } finally { await context.close(); }
}

module.exports = async function checkHansChoice(browser) {
  const rows = [];

  // 1. A stored 简体 choice moves an external entry to the mirror ...
  await withContext(browser, {}, () => { localStorage.setItem('dn_lang_choice', 'hans'); }, async page => {
    await page.goto(ORIGIN + ARTICLE + '?from=x#overview', { waitUntil: 'load' });
    await page.waitForURL(u => u.pathname === MIRROR);
    const url = new URL(page.url());
    assert.equal(url.search, '?from=x');
    assert.equal(url.hash, '#overview');
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-Hans');
    await langReady(page);
    assert.equal(await page.locator('#langToggle').inputValue(), 'hans');
    // ... and the notice's link back to the original is not redirected again.
    await page.locator('#dn-hans-notice-hant').click();
    await page.waitForURL(u => u.pathname === ARTICLE);
    await page.waitForLoadState('load');
    assert.equal(new URL(page.url()).pathname, ARTICLE, 'same-site navigation must not be redirected');
    rows.push('stored hans choice');
  });

  // 2. A stored 繁體 choice moves an external mirror entry back.
  await withContext(browser, {}, () => { localStorage.setItem('dn_lang_choice', 'zh'); }, async page => {
    await page.goto(ORIGIN + MIRROR, { waitUntil: 'load' });
    await page.waitForURL(u => u.pathname === ARTICLE);
    rows.push('stored zh choice');
  });

  // 3. No choice: nothing moves; the suggestion appears only after interaction
  //    and an explicit "switch" stores the choice and opens the mirror.
  await withContext(browser, { locale: 'zh-CN' }, null, async page => {
    await page.goto(ORIGIN + ARTICLE, { waitUntil: 'load' });
    assert.equal(new URL(page.url()).pathname, ARTICLE, 'no choice, no redirect');
    await langReady(page);
    assert.equal(await page.locator('#dn-lang-suggest').count(), 0, 'no bar before interaction');
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === MIRROR);
    assert.equal(await page.evaluate(() => localStorage.getItem('dn_lang_choice')), 'hans');
    rows.push('suggestion bar');
  });

  // 4. Language menu on the mirror returns to 繁體 and stores that choice.
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + MIRROR, { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#langToggle').selectOption('zh');
    await page.waitForURL(u => u.pathname === ARTICLE);
    assert.equal(await page.evaluate(() => localStorage.getItem('dn_lang_choice')), 'zh');
    rows.push('menu back to zh');
  });

  // 5. The exam section has no mirror: a 简体 choice converts it in place.
  await withContext(browser, {}, () => { localStorage.setItem('dn_lang_choice', 'hans'); }, async page => {
    await page.goto(ORIGIN + '/exam', { waitUntil: 'load' });
    assert.equal(new URL(page.url()).pathname, '/exam');
    await page.waitForFunction(() => document.documentElement.lang === 'zh-Hans' && !!window.DNHans);
    const title = await page.title();
    assert.ok(/皮肤科/.test(title) && !/皮膚/.test(title), 'exam title is converted: ' + title);
    await langReady(page);
    assert.equal(await page.locator('#langToggle').inputValue(), 'hans');
    rows.push('exam client view');
  });

  return { cases: rows.length, rows };
};
