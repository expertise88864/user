// zh-Hans mirror and language choice in a real browser (DECISIONS D-24):
// the #dn-lang-pref head redirect, the first-visit suggestion bar, the
// language menu (blog/blog-lang.js) and the client-side Simplified view on
// the exam section.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://hans-choice.test';
// The project's local static server (DN.isLocalStaticHost): routes there carry
// .html and directory indexes are index.html files.
const LOCAL = 'http://localhost:4317';
const ARTICLE = '/blog/psoriasis-overview';
const MIRROR = '/zh-hans' + ARTICLE;

function serve(context, root) {
  return context.route('**/*', route => {
    const request = route.request(), url = new URL(request.url());
    if ((url.origin !== ORIGIN && url.origin !== LOCAL) || request.method() !== 'GET') return route.abort();
    let name = decodeURIComponent(url.pathname).slice(1);
    if (!name) name = 'index.html';
    else if (['zh-hans', 'blog', 'zh-hans/blog', 'zh-hans/exam', 'exam', 'en', 'en/blog', 'en/exam', 'ko', 'ko/blog', 'ko/exam', 'ja', 'ja/blog', 'ja/exam'].includes(name)) name += '/index.html';
    else if (!path.extname(name)) name += '.html';
    if (name.includes('\\') || name.split('/').some(part => part.startsWith('.')) ||
        !/^(?:zh-hans\/|blog\/|exam\/|en\/|ko\/|ja\/|assets\/|data\/|(?:index|support|about|glossary)\.html$)/.test(name) ||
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

// A stored language choice for the first document. Init scripts run on every
// new document, so later navigations and reloads keep what the page stored.
const seedChoice = choice => `try { if (localStorage.getItem('dn_lang_choice') === null) ` +
  `localStorage.setItem('dn_lang_choice', ${JSON.stringify(choice)}); } catch (e) {}`;

// A gtag stand-in that keeps search_result_click events across navigation.
const recordSearchClicks = () => {
  window.gtag = (...args) => {
    if (args[1] !== 'search_result_click') return;
    const list = JSON.parse(sessionStorage.getItem('dnClicks') || '[]');
    list.push(args[2].result_url);
    sessionStorage.setItem('dnClicks', JSON.stringify(list));
  };
};
const searchClicks = page => page.evaluate(() => JSON.parse(sessionStorage.getItem('dnClicks') || '[]'));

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
  await withContext(browser, {}, seedChoice('hans'), async page => {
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
    assert.equal(new URL(page.url()).hash, '#overview', 'the notice link keeps the reader\'s place');
    assert.equal(await page.evaluate(() => localStorage.getItem('dn_lang_choice')), 'zh');
    rows.push('stored hans choice');
  });

  // 2. A stored 繁體 choice moves an external mirror entry back.
  await withContext(browser, {}, seedChoice('zh'), async page => {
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

  // 5. The exam section is mirrored too (D-31): a stored 简体 choice opens the
  //    mirror, whose text is Simplified in the HTML.
  await withContext(browser, {}, seedChoice('hans'), async page => {
    await page.goto(ORIGIN + '/exam', { waitUntil: 'load' });
    await page.waitForURL(u => u.pathname === '/zh-hans/exam');
    const title = await page.title();
    assert.ok(/皮肤科/.test(title) && !/皮膚/.test(title), 'exam title is converted: ' + title);
    await langReady(page);
    assert.equal(await page.locator('#langToggle').inputValue(), 'hans');
    // The exam search finds a chapter by the Simplified name the page shows,
    // and its links stay on the mirror.
    await page.locator('#ex-search-input').fill('银屑病');
    await page.waitForFunction(() => /银屑病/.test(document.getElementById('ex-search-results').textContent));
    const links = await page.locator('#ex-search-results a[href]').evaluateAll(as => as.map(a => a.getAttribute('href')));
    assert.ok(links.length && links.every(h => h.startsWith('/zh-hans/exam/')), links.join(' '));
    const notice = page.locator('#dn-hans-notice');
    assert.equal(await notice.count(), 1);
    assert.ok((await notice.textContent()).startsWith('本页由繁体中文版自动转换'));
    rows.push('exam mirror');
  });
  // The notice's link on an exam chapter section opens it in zh-Hant there.
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/exam/fitz-15#bm-structure', { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#dn-hans-notice-hant').click();
    await page.waitForURL(u => u.pathname === '/exam/fitz-15');
    assert.equal(new URL(page.url()).hash, '#bm-structure');
    assert.equal(await page.evaluate(() => localStorage.getItem('dn_lang_choice')), 'zh');
    rows.push('exam notice link keeps the section');
  });
  // The concept index matches the converted names, also for a query in the URL
  // that ran before the converter arrived; an old #c-… link stays on the mirror.
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/exam/concepts?kw=' + encodeURIComponent('银屑病'), { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelectorAll('#cx-results li').length > 0, null, { timeout: 15000 });
    const href = await page.locator('#cx-results a[href]').first().getAttribute('href');
    assert.ok(href.startsWith('/zh-hans/exam/concepts-p'), href);
    await page.goto('about:blank');
    await page.goto(ORIGIN + '/zh-hans/exam/concepts' + href.slice(href.indexOf('#')), { waitUntil: 'load' });
    await page.waitForURL(u => u.pathname === href.slice(0, href.indexOf('#')));
    rows.push('exam concept search in Simplified');
  });
  // Header search on the mirror reads the Simplified exam index, and what the
  // exam script renders is Simplified once the converter runs.
  await withContext(browser, {}, null, async page => {
    await page.route(/\/pagefind\//, route => route.abort());
    await page.goto(ORIGIN + '/zh-hans/exam/fitz-28', { waitUntil: 'load' });
    await langReady(page);
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    await page.waitForFunction(() => typeof window.DN.searchRender === 'function');
    await page.locator('#dn-cmdk-input').fill('银屑病');
    await page.waitForFunction(() => [...document.querySelectorAll('#dn-cmdk-results a[href]')]
      .some(a => a.getAttribute('href').startsWith('/zh-hans/exam/fitz-')));
    // A Traditional name, and a Traditional heading only (no alias), find the chapter too.
    for (const query of ['乾癬', '定義與流行病學']) {
      await page.locator('#dn-cmdk-input').fill('');
      await page.locator('#dn-cmdk-input').fill(query);
      await page.waitForFunction(() => [...document.querySelectorAll('#dn-cmdk-results a[href]')]
        .some(a => a.getAttribute('href').startsWith('/zh-hans/exam/fitz-28')));
    }
    rows.push('exam mirror header search');
  });
  // A Traditional keyword in the address survives the switch to the mirror, also when the
  // filter first ran before the converter arrived.
  await withContext(browser, {}, null, async page => {
    const count = () => page.evaluate(() => [...document.querySelectorAll('[data-cx-page] > li')].filter(li => !li.hidden).length);
    await page.goto(ORIGIN + '/exam/concepts-p21?kw=' + encodeURIComponent('鋅缺乏'), { waitUntil: 'load' });
    const source = await count();
    assert.ok(source > 0, 'the zh page has the concept');
    await page.goto(ORIGIN + '/zh-hans/exam/concepts-p21?kw=' + encodeURIComponent('鋅缺乏'), { waitUntil: 'load' });
    await page.waitForFunction(() => [...document.querySelectorAll('[data-cx-page] > li')].some(li => !li.hidden), null, { timeout: 15000 });
    assert.equal(await count(), source);
    assert.equal(await page.locator('.cx-q').inputValue(), '鋅缺乏');
    rows.push('exam concept filter keeps a Traditional keyword');
  });
  // The converter arrives late, after the page has searched or opened a linked concept.
  const lateConverter = async page => {
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route(/\/assets\/hans\/hans\.bundle\.js/, async route => { await gate; await route.fallback(); });
    await page.addInitScript(() => window.addEventListener('dn-hans-ready', () => { window.hansReady = true; }));
    return async () => { release(); await page.waitForFunction(() => window.hansReady); };
  };
  await withContext(browser, {}, null, async page => {
    const release = await lateConverter(page);
    await page.route(/\/pagefind\//, route => route.abort());
    await page.goto(ORIGIN + '/zh-hans/exam/fitz-1', { waitUntil: 'load' });
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    await page.waitForFunction(() => typeof window.DN.searchRender === 'function');
    const hit = () => page.evaluate(() => [...document.querySelectorAll('#dn-cmdk-results a[href]')]
      .some(a => a.getAttribute('href').startsWith('/zh-hans/exam/fitz-28')));
    await page.locator('#dn-cmdk-input').fill('银屑病');  // the exam index has settled
    await page.waitForFunction(() => [...document.querySelectorAll('#dn-cmdk-results a[href]')]
      .some(a => a.getAttribute('href').startsWith('/zh-hans/exam/fitz-28')));
    await page.locator('#dn-cmdk-input').fill('定義與流行病學');
    assert.equal(await hit(), false, 'not found before the converter arrives');
    await release();
    await page.waitForFunction(() => [...document.querySelectorAll('#dn-cmdk-results a[href]')]
      .some(a => a.getAttribute('href').startsWith('/zh-hans/exam/fitz-')));
    rows.push('late converter: the header search runs again');
  });
  await withContext(browser, {}, null, async page => {
    const last = await (async () => {
      await page.goto(ORIGIN + '/zh-hans/exam/concepts-p21', { waitUntil: 'load' });
      return page.evaluate(() => { const items = [...document.querySelectorAll('[data-cx-page] > li')]; return items.filter(li => li.hidden).pop().id; });
    })();
    await page.goto('about:blank');
    const release = await lateConverter(page);
    await page.goto(ORIGIN + '/zh-hans/exam/concepts-p21?kw=Ch.#' + last, { waitUntil: 'load' });
    const open = () => page.evaluate(id => { const li = document.getElementById(id); return !li.hidden && li.querySelector('details').open; }, last);
    assert.equal(await open(), true, 'the linked concept is open');
    await release();
    assert.equal(await open(), true, 'and stays open when the converter arrives');
    rows.push('late converter: a linked concept stays open');
  });

  // 6. Mirror pages: the generated text is never converted again, and text a
  //    page script inserts is converted once, without feeding back into the
  //    observer (A酸 -> 维A酸 must not grow into 维维A酸).
  const watched = page => page.waitForFunction(() => window.DNHans && window.DNHansWatch && !window.DNHansWatch.mo);
  // Every generated CJK text of <main> is still on the page verbatim.
  async function assertStaticTextKept(page) {
    const missing = await page.evaluate(async () => {
      const html = await (await fetch(location.href)).text();
      const served = Array.from(new DOMParser().parseFromString(html, 'text/html').querySelectorAll('main *'))
        .filter(el => !el.children.length && /[\u3400-\u9fff]/.test(el.textContent)).map(el => el.textContent);
      const live = document.querySelector('main').textContent;
      return { total: served.length, missing: served.filter(text => !live.includes(text)) };
    });
    assert.ok(missing.total > 50, 'fixture page has generated text');
    assert.deepEqual(missing.missing, [], 'generated text changed in the browser');
  }
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/blog/photodynamic-therapy-overview', { waitUntil: 'load' });
    await langReady(page);
    await watched(page);
    await assertStaticTextKept(page);
    const live = await page.evaluate(() => document.querySelector('main').textContent);
    assert.ok(live.includes('显著') && !live.includes('显着'), '显著 is not converted again');
  });
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/blog/topical-acids-patient', { waitUntil: 'load' });
    await langReady(page);
    await watched(page);
    await assertStaticTextKept(page);
    assert.ok(!(await page.evaluate(() => document.body.textContent.includes('维维A酸'))));
    await page.evaluate(() => {
      const p = document.createElement('p');
      p.id = 'dn-hans-probe';
      p.title = '外用A酸';
      p.textContent = '外用A酸效果顯著';
      document.querySelector('main').appendChild(p);
    });
    const probe = page.locator('#dn-hans-probe');
    await page.waitForFunction(() => document.getElementById('dn-hans-probe').textContent === '外用维A酸效果显著');
    await page.waitForTimeout(300);
    assert.equal(await probe.textContent(), '外用维A酸效果显著');
    assert.equal(await probe.getAttribute('title'), '外用维A酸');
    await page.evaluate(() => { document.getElementById('dn-hans-probe').firstChild.nodeValue = '口服A酸與外用A酸'; });
    await page.waitForFunction(() => document.getElementById('dn-hans-probe').textContent === '口服A酸与外用维A酸');
    await page.waitForTimeout(300);
    assert.equal(await probe.textContent(), '口服A酸与外用维A酸');
    // Insert and change a text node in one task: one batch, one conversion
    // (一好一壞 -> 一好一坏; converting 一好一坏 again would give 一好一坯).
    await page.evaluate(() => {
      const text = document.createTextNode('');
      const p = document.createElement('p');
      p.id = 'dn-hans-batch';
      p.appendChild(text);
      document.querySelector('main').appendChild(p);
      text.nodeValue = '一好一壞';
    });
    await page.waitForFunction(() => document.getElementById('dn-hans-batch').textContent !== '一好一壞');
    await page.waitForTimeout(300);
    assert.equal(await page.locator('#dn-hans-batch').textContent(), '一好一坏');
    // Move that converted node and change its text in one task: the edit is
    // still converted once.
    await page.evaluate(() => {
      const text = document.getElementById('dn-hans-batch').firstChild;
      const p = document.createElement('p');
      p.id = 'dn-hans-moved';
      document.querySelector('main').appendChild(p);
      p.appendChild(text);
      text.nodeValue = '一好一壞';
    });
    await page.waitForFunction(() => document.getElementById('dn-hans-moved').textContent !== '一好一壞');
    await page.waitForTimeout(300);
    assert.equal(await page.locator('#dn-hans-moved').textContent(), '一好一坏');
    rows.push('mirror text stable, inserted text converted once');
  });
  await withContext(browser, {}, null, async page => {
    // An unpublished article has no mirror: its link stays on the zh-Hant page.
    await page.goto(ORIGIN + '/zh-hans/blog/pemphigoid-elderly-eczema', { waitUntil: 'load' });
    await langReady(page);
    const hrefs = await page.locator('a[href*="severe-scabies-treatment"]').evaluateAll(as => as.map(a => a.getAttribute('href')));
    assert.ok(hrefs.length > 0, 'fixture page links the unpublished article');
    for (const href of hrefs) assert.ok(!href.startsWith('/zh-hans/'), 'no mirror for an unpublished article: ' + href);
    // Cmd-K: Enter on a quick-jump stays on the mirror, like a click would.
    await page.evaluate(() => window.DN.openSearch());
    await page.locator('#dn-cmdk-input').fill('glossary');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    await page.locator('#dn-cmdk-input').press('Enter');
    await page.waitForURL(u => u.pathname === '/zh-hans/glossary');
    rows.push('unpublished link kept, Cmd-K Enter stays on mirror');
  });
  // A failed converter download releases the early mutation recorder.
  await withContext(browser, {}, null, async page => {
    await page.context().route('**/assets/hans/hans.bundle.js', route => route.abort());
    await page.goto(ORIGIN + '/zh-hans/blog/psoriasis-overview', { waitUntil: 'load' });
    await langReady(page);
    await page.waitForFunction(() => window.DNHansWatch && window.DNHansWatch.mo === null, null, { timeout: 15000 });
    assert.equal(await page.evaluate(() => window.DNHansWatch.q.length), 0);
    assert.equal(await page.evaluate(() => !!window.DNHans), false);
    rows.push('recorder released on load failure');
  });
  // ... also when the language bundle itself (blog-lang.min.js) fails.
  await withContext(browser, {}, null, async page => {
    await page.route('**/blog/blog-lang.min.js*', route => route.abort());
    await page.goto(ORIGIN + '/zh-hans/blog/psoriasis-overview', { waitUntil: 'load' });
    await page.waitForFunction(() => window.DNHansWatch && window.DNHansWatch.mo === null, null, { timeout: 15000 });
    assert.equal(await page.evaluate(() => window.DNHansWatch.q.length), 0);
    // The menu stays inert rather than treating the mirror as a zh-Hant page.
    assert.equal(await page.locator('#langToggle').isDisabled(), true);
    rows.push('recorder released when the language bundle fails');
  });
  // Mirror pages run blog-lang.min.js before the page scripts: while it is on
  // its way the menu is disabled and Cmd-K is not set up, so neither can act
  // on the mirror as on a zh-Hant page; once it arrives, the menu works and
  // Cmd-K's Enter stays on the mirror, without waiting for DN.langReady.
  await withContext(browser, {}, null, async page => {
    let release;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/blog/blog-lang.min.js*', async route => { await held; await route.fallback(); });
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'commit' });
    await page.waitForFunction(() => window.DN && typeof window.DN.isHans === 'function');
    await page.waitForTimeout(300);
    assert.equal(await page.evaluate(() => typeof window.DN.openSearch), 'undefined');
    assert.equal(await page.evaluate(() => typeof window.DN.hansHref), 'undefined');
    assert.equal(await page.locator('#langToggle').isDisabled(), true);
    release();
    await page.waitForFunction(() => typeof window.DN.openSearch === 'function');
    assert.equal(await page.locator('#langToggle').isDisabled(), false);
    assert.equal(await page.evaluate(() => document.querySelectorAll('script[src*="blog-lang.min.js"]').length), 1);
    await page.evaluate(() => window.DN.openSearch());
    await page.locator('#dn-cmdk-input').fill('glossary');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    await page.locator('#dn-cmdk-input').press('Enter');
    await page.waitForURL(u => u.pathname === '/zh-hans/glossary');
    rows.push('mirror language bundle before page scripts; Cmd-K stays on mirror');
  });
  // The menu's EN choice right after the page becomes usable opens /en.
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'domcontentloaded' });
    await page.locator('#langToggle:not([disabled])').waitFor();
    await page.locator('#langToggle').selectOption('en');
    await page.waitForURL(u => u.pathname === '/en/about');
    rows.push('early EN choice on the mirror');
  });
  // The deferred bundle failed and its retry is still on its way: Cmd-K's
  // Enter waits for it and then stays on the mirror.
  await withContext(browser, {}, null, async page => {
    let release, requests = 0;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/blog/blog-lang.min.js*', async route => {
      if (++requests === 1) return route.abort();
      await held;
      await route.fallback();
    });
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'commit' });
    await page.waitForFunction(() => window.DN && typeof window.DN.openSearch === 'function');
    assert.equal(await page.evaluate(() => typeof window.DN.hansHref), 'undefined');
    await page.evaluate(recordSearchClicks);
    await page.evaluate(() => window.DN.openSearch());
    await page.locator('#dn-cmdk-input').fill('glossary');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    await page.locator('#dn-cmdk-input').press('Enter');
    await page.waitForTimeout(300);
    assert.equal(new URL(page.url()).pathname, '/zh-hans/about');
    assert.equal(requests, 2, 'the failed load and its pending retry');
    assert.deepEqual(await searchClicks(page), [], 'counted when the navigation is committed');
    release();
    await page.waitForURL(u => u.pathname === '/zh-hans/glossary');
    assert.deepEqual(await searchClicks(page), ['/glossary'], 'one Enter is one search_result_click');
    rows.push('Cmd-K waits for the language bundle retry');
  });
  // A pending Enter is dropped when the reader changes the query or closes
  // the dialog; a new Enter opens the result submitted then, counted once.
  await withContext(browser, {}, null, async page => {
    let release, requests = 0;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/blog/blog-lang.min.js*', async route => {
      if (++requests === 1) return route.abort();
      await held;
      await route.fallback();
    });
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'commit' });
    await page.waitForFunction(() => window.DN && typeof window.DN.openSearch === 'function');
    await page.evaluate(recordSearchClicks);
    await page.evaluate(() => window.DN.openSearch());
    const input = page.locator('#dn-cmdk-input');
    await input.fill('glossary');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    await input.press('Enter');
    await input.fill('about');
    await page.evaluate(() => window.DN.closeSearch());
    release();
    await page.waitForFunction(() => window.DN.langReady === true);
    await page.waitForTimeout(300);
    assert.equal(new URL(page.url()).pathname, '/zh-hans/about', 'a dropped Enter does not navigate');
    assert.deepEqual(await searchClicks(page), []);
    await page.evaluate(() => window.DN.openSearch());
    await input.fill('glossary');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    await input.press('Enter');
    await page.waitForURL(u => u.pathname === '/zh-hans/glossary');
    assert.deepEqual(await searchClicks(page), ['/glossary']);
    rows.push('pending Cmd-K Enter dropped on query change or close');
  });
  // The mobile bar is left out on About, also on its mirror.
  await withContext(browser, { viewport: { width: 390, height: 844 } }, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/glossary', { waitUntil: 'load' });
    await page.locator('#dn-sticky-cta').waitFor({ state: 'attached' });
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'load' });
    await langReady(page);
    await page.waitForTimeout(500);
    assert.equal(await page.locator('#dn-sticky-cta').count(), 0);
    rows.push('no mobile bar on the About mirror');
  });

  // 7. The article hub on the mirror finds an article by its Simplified name,
  // also when the query is typed before the converter arrives.
  await withContext(browser, {}, null, async page => {
    let release;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/assets/hans/hans.bundle.js*', async route => { await held; await route.fallback(); });
    await page.goto(ORIGIN + '/zh-hans/blog', { waitUntil: 'domcontentloaded' });
    const input = page.locator('#dn-search-input');
    await input.waitFor({ state: 'visible' });
    await input.fill('银屑病');
    await page.waitForTimeout(300);
    assert.equal(await page.evaluate(() => !!window.DNHans), false);
    release();
    await page.locator('a.article-list-item[href*="psoriasis-overview"]').first().waitFor({ state: 'visible' });
    rows.push('hub search in Simplified');
  });

  // 8. On an English page the suggestion's "stay" button keeps English and
  //    says so; 9. switching to 简体 maps the English section id.
  await withContext(browser, { locale: 'zh-CN' }, null, async page => {
    await page.goto(ORIGIN + '/en/about', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    const stay = bar.locator('button').nth(1);
    assert.equal(await stay.textContent(), 'Stay in English');
    assert.equal(await stay.getAttribute('lang'), 'en');
    await stay.click();
    assert.equal(await page.evaluate(() => localStorage.getItem('dn_lang_choice')), 'en');
    rows.push('stay label on English page');
  });
  await withContext(browser, { locale: 'zh-TW' }, null, async page => {
    await page.goto(ORIGIN + '/en/about', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === '/about');
    rows.push('zh-TW reader offered 繁體 on English page');
  });
  await withContext(browser, { locale: 'en-US' }, null, async page => {
    await page.goto(ORIGIN + '/zh-hans/about', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    assert.equal(await bar.locator('button').nth(1).textContent(), '继续使用简体中文');
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === '/en/about');
    rows.push('English reader offered English on zh-Hans page');
  });
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/en/blog/hairloss-myths#m1-en', { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#langToggle').selectOption('hans');
    await page.waitForURL(u => u.pathname === '/zh-hans/blog/hairloss-myths');
    assert.equal(new URL(page.url()).hash, '#m1');
    rows.push('English fragment mapped');
  });

  // 10. /support has no DN.initBlog but still offers its zh-Hans mirror.
  await withContext(browser, { locale: 'zh-CN' }, null, async page => {
    await page.goto(ORIGIN + '/support', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === '/zh-hans/support');
    rows.push('support page suggestion');
  });

  // 11. Local static server: the blog index switches to its index.html file.
  await withContext(browser, {}, null, async page => {
    await page.goto(LOCAL + '/zh-hans/blog/index.html', { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#langToggle').selectOption('zh');
    await page.waitForURL(u => u.pathname === '/blog/index.html');
    await langReady(page);
    await page.locator('#langToggle').selectOption('hans');
    await page.waitForURL(u => u.pathname === '/zh-hans/blog/index.html');
    rows.push('local blog index paths');
  });

  // 12. 简体 on /en/exam opens the Simplified exam page, from the menu and from
  //     the first-visit suggestion.
  await withContext(browser, {}, null, async page => {
    await page.goto(ORIGIN + '/en/exam', { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#langToggle').selectOption('hans');
    await page.waitForURL(u => u.pathname === '/zh-hans/exam');
    rows.push('exam 简体 from English');
  });
  await withContext(browser, { locale: 'zh-CN' }, null, async page => {
    await page.goto(ORIGIN + '/en/exam', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === '/zh-hans/exam');
    rows.push('exam suggestion 简体 from English');
  });
  await withContext(browser, { locale: 'en-US' }, null, async page => {
    await page.goto(ORIGIN + '/exam', { waitUntil: 'load' });
    await langReady(page);
    await page.mouse.wheel(0, 400);
    const bar = page.locator('#dn-lang-suggest');
    await bar.waitFor({ state: 'visible' });
    await bar.locator('button').first().click();
    await page.waitForURL(u => u.pathname === '/en/exam');
    rows.push('exam suggestion English');
  });

  // 13. Korean exam section (D-28) on the local static server: the three exam
  //     hubs are directory indexes there.
  await withContext(browser, {}, null, async page => {
    await page.goto(LOCAL + '/exam/index.html', { waitUntil: 'load' });
    await langReady(page);
    await page.locator('#langToggle').selectOption('ko');
    await page.waitForURL(u => u.pathname === '/ko/exam/index.html');
    await langReady(page);
    await page.locator('#langToggle').selectOption('en');
    await page.waitForURL(u => u.pathname === '/en/exam/index.html');
    rows.push('local exam hub paths');
  });

  // 14. Korean pages relabel the search dialog and the mobile toolbar that
  //     blog-shared.js builds in zh/en; the toolbar leads to the Korean exam
  //     hub and to the Korean home and About pages (D-29).
  await withContext(browser, { viewport: { width: 390, height: 800 } }, null, async page => {
    await page.goto(ORIGIN + '/ko/exam/fitz-28', { waitUntil: 'load' });
    await langReady(page);
    await page.waitForFunction(() => {
      const bar = document.getElementById('dn-sticky-cta');
      return bar && bar.getAttribute('data-dn-ui') === '1';
    });
    const bar = page.locator('#dn-sticky-cta');
    assert.equal(await bar.getAttribute('aria-label'), '빠른 메뉴');
    assert.deepEqual(await bar.locator('a').evaluateAll(links => links.map(a =>
      [a.getAttribute('href'), a.getAttribute('aria-label'), a.textContent.trim()])),
    [['/ko', '홈', '홈'], ['/ko/exam', '전문의 시험', '전문의 시험'], ['#qs-h', '기출문제', '기출문제'], ['/ko/about', '소개', '소개']]);
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    const dialog = page.locator('#dn-cmdk-overlay');
    await page.waitForFunction(() => {
      const el = document.getElementById('dn-cmdk-overlay');
      return el && el.getAttribute('data-dn-ui') === '1';
    });
    assert.equal(await dialog.getAttribute('aria-label'), '검색');
    assert.equal(await page.locator('#dn-cmdk-input').getAttribute('aria-label'), '검색');
    assert.match(await page.locator('#dn-cmdk-input').getAttribute('placeholder'), /검색/);
    assert.deepEqual(await page.locator('#dn-cmdk-foot > span > span, #dn-cmdk-close')
      .allTextContents(), ['이동', '열기', '닫기', '닫기']);
    await page.locator('#dn-cmdk-input').fill('뷁뷁뷁뷁');
    await page.waitForFunction(() => {
      const empty = document.getElementById('dn-cmdk-empty');
      return empty && empty.textContent === '일치하는 내용이 없습니다';
    });
    rows.push('Korean search dialog and toolbar');
  });

  // 14b. Japanese exam pages (D-30): the same relabelling, with links to the
  //      Japanese pages. The menu offers 日本語 on pages that declare a Japanese
  //      version and leads both ways.
  //      Only once that section is published (TRANSLATIONS in _gen_exam.py).
  const jaExam = fs.existsSync(path.join(process.cwd(), 'ja/exam/fitz-28.html'));
  if (jaExam) await withContext(browser, { viewport: { width: 390, height: 800 } }, null, async page => {
    await page.goto(ORIGIN + '/exam/fitz-28', { waitUntil: 'load' });
    await langReady(page);
    assert.equal(await page.locator('#langToggle option[value="ja"]').textContent(), '日本語');
    const choose = lang => page.evaluate(code => {
      const toggle = document.getElementById('langToggle');
      toggle.value = code;
      toggle.dispatchEvent(new Event('change', { bubbles: true }));
    }, lang);
    await choose('ja');
    await page.waitForURL(u => u.pathname === '/ja/exam/fitz-28');
    await langReady(page);
    assert.equal(await page.evaluate(() => document.documentElement.lang), 'ja');
    assert.equal(await page.locator('#langToggle').inputValue(), 'ja');
    await page.waitForFunction(() => {
      const bar = document.getElementById('dn-sticky-cta');
      return bar && bar.getAttribute('data-dn-ui') === '1';
    });
    const bar = page.locator('#dn-sticky-cta');
    assert.equal(await bar.getAttribute('aria-label'), 'クイックメニュー');
    assert.deepEqual(await bar.locator('a').evaluateAll(links => links.map(a =>
      [a.getAttribute('href'), a.getAttribute('aria-label'), a.textContent.trim()])),
    [['/ja', 'ホーム', 'ホーム'], ['/ja/exam', '専門医試験', '専門医試験'], ['#qs-h', '過去問', '過去問'], ['/ja/about', 'プロフィール', 'プロフィール']]);
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    await page.waitForFunction(() => {
      const el = document.getElementById('dn-cmdk-overlay');
      return el && el.getAttribute('data-dn-ui') === '1';
    });
    assert.equal(await page.locator('#dn-cmdk-overlay').getAttribute('aria-label'), '検索');
    assert.deepEqual(await page.locator('#dn-cmdk-foot > span > span, #dn-cmdk-close')
      .allTextContents(), ['移動', '開く', '閉じる', '閉じる']);
    await choose('zh');
    await page.waitForURL(u => u.pathname === '/exam/fitz-28');
    rows.push('Japanese exam page: menu, toolbar and search dialog');
  });

  // 14c. A Japanese site page (D-30): reached from the menu, its runtime text and
  //      links are Japanese, diagram labels stay in their boxes, and search shows
  //      the translated title of a catalog entry, also with a highlighted word.
  await withContext(browser, { viewport: { width: 1000, height: 800 } }, null, async page => {
    await page.route(/\/pagefind\//, route => route.abort());
    await page.goto(ORIGIN + '/blog/psoriasis-overview', { waitUntil: 'load' });
    await langReady(page);
    assert.equal(await page.locator('#langToggle option[value="ja"]').textContent(), '日本語');
    await page.locator('#langToggle').selectOption('ja');
    await page.waitForURL(u => u.pathname === '/ja/blog/psoriasis-overview');
    await langReady(page);
    assert.equal(await page.evaluate(() => document.documentElement.lang), 'ja');
    const hrefs = await page.locator('header a[href^="/"]').evaluateAll(links => links.map(a => a.getAttribute('href')));
    assert.ok(hrefs.includes('/ja/blog') && hrefs.includes('/ja/about') && hrefs.includes(jaExam ? '/ja/exam' : '/exam'), hrefs.join(' '));
    const outside = await page.evaluate(() => [...document.querySelectorAll('main svg')].flatMap(svg => {
      const view = svg.getBoundingClientRect();
      if (view.width < 120) return [];
      return [...svg.querySelectorAll('text')].filter(t => {
        const r = t.getBoundingClientRect();
        return r.width && (r.left < view.left - 1 || r.right > view.right + 1);
      }).map(t => t.textContent);
    }));
    assert.deepEqual(outside, [], 'labels outside their diagram');
    assert.ok(await page.locator('main svg text[data-fit]').count() > 0, 'the longer labels were fitted');
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    await page.waitForFunction(() => typeof window.DN.searchRender === 'function');
    await page.locator('#dn-cmdk-input').fill('乾癬');
    await page.waitForFunction(() => document.querySelector('#dn-cmdk-results a[href="/ja/blog/psoriasis-overview"] mark'));
    // Articles only: exam chapters join the list when their index has loaded, and their titles are English.
    const titles = await page.locator('#dn-cmdk-results a[href^="/ja/blog/"] .t').allTextContents();
    assert.ok(titles.length && titles.every(t => /[\u3040-\u30ff]/.test(t)), titles.join(' | '));
    rows.push('Japanese site page: menu, links, diagram labels and search titles');
  });

  // 15. A Korean site page (D-29): text the page scripts render after load
  //     (reading tools, the generated cover) is Korean, and internal links
  //     lead to the Korean pages that exist. A page's other text may still
  //     show Chinese until a changed string is translated (D-29(2)), so only
  //     these stable strings are checked.
  await withContext(browser, { viewport: { width: 390, height: 800 } }, null, async page => {
    await page.goto(ORIGIN + '/ko/blog/rosacea-myths', { waitUntil: 'load' });
    await langReady(page);
    await page.evaluate(async () => {
      for (let y = 0; y < document.body.scrollHeight; y += 600) {
        window.scrollTo(0, y);
        await new Promise(resolve => setTimeout(resolve, 50));
      }
    });
    await page.waitForFunction(() => document.querySelector('[title^="\uae00\uaf34 \ud06c\uae30"]'));
    const sizes = await page.locator('[title^="\uae00\uaf34 \ud06c\uae30"]').evaluateAll(buttons =>
      buttons.map(b => [b.getAttribute('title'), b.getAttribute('aria-label')]));
    assert.ok(sizes.length >= 4, JSON.stringify(sizes));
    assert.ok(sizes.every(pair => !/[\u3400-\u9fff]/.test(pair.join(' '))), JSON.stringify(sizes));
    const cover = await page.locator('svg text').allTextContents();
    assert.ok(cover.some(text => text.startsWith('Dr. Yi-Jia Chen \u00b7 ')), cover.join(' | '));
    const hrefs = await page.locator('header a[href^="/"]').evaluateAll(links => links.map(a => a.getAttribute('href')));
    assert.ok(hrefs.includes('/ko/blog') && hrefs.includes('/ko/about') && hrefs.includes('/ko/exam'), hrefs.join(' '));
    assert.equal(await page.locator('#langToggle').inputValue(), 'ko');
    // The mobile toolbar keeps the Korean article list on site pages.
    await page.waitForFunction(() => {
      const bar = document.getElementById('dn-sticky-cta');
      return bar && bar.getAttribute('data-dn-ui') === '1';
    });
    assert.deepEqual(await page.locator('#dn-sticky-cta a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
      ['/ko', '/ko/blog', '/ko/about']);
    // Cmd-K: Enter opens the Korean page of a published result, like a click.
    await page.evaluate(() => window.DN.openSearch());
    await page.locator('#dn-cmdk-input').fill('sunscreen-myths');
    await page.locator('#dn-cmdk-results .row').first().waitFor();
    // Enter that confirms a Hangul composition opens nothing.
    const before = page.url();
    await page.evaluate(() => document.getElementById('dn-cmdk-input').dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true, cancelable: true })));
    await page.waitForTimeout(300);
    assert.equal(page.url(), before);
    await page.locator('#dn-cmdk-input').press('Enter');
    await page.waitForURL(u => u.pathname === '/ko/blog/sunscreen-myths');
    rows.push('Korean site page runtime text, toolbar and Cmd-K Enter');
  });

  // 15b. Longer translated diagram labels are fitted into the picture, and a catalog
  //      title with a highlighted word stays Korean in the search results.
  await withContext(browser, { viewport: { width: 1000, height: 800 } }, null, async page => {
    await page.route(/\/pagefind\//, route => route.abort());
    await page.goto(ORIGIN + '/ko/blog/acne-overview', { waitUntil: 'load' });
    await langReady(page);
    const labels = await page.evaluate(() => [...document.querySelectorAll('main svg')].flatMap(svg => {
      const view = svg.getBoundingClientRect();
      if (view.width < 120) return [];
      return [...svg.querySelectorAll('text')].map(t => {
        const r = t.getBoundingClientRect();
        return { text: t.textContent, fitted: t.hasAttribute('data-fit'), outside: r.width > 0 && (r.left < view.left - 1 || r.right > view.right + 1) };
      });
    }));
    assert.ok(labels.some(l => l.fitted), 'no label was fitted');
    assert.deepEqual(labels.filter(l => l.outside).map(l => l.text), []);
    await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
    await page.waitForFunction(() => typeof window.DN.searchRender === 'function');
    await page.locator('#dn-cmdk-input').fill('JAK');
    await page.waitForFunction(() => document.querySelector('#dn-cmdk-results .t mark'));
    const titles = await page.locator('#dn-cmdk-results .t').allTextContents();
    assert.deepEqual(titles.filter(t => /[\u3400-\u9fff]/.test(t)), []);
    rows.push('Korean diagram labels and highlighted search titles');
  });

  // 15c. Pages are published one by one (D-29, D-30): where the home page, the article
  //      list and About are not translated yet, the toolbar keeps the Chinese pages.
  await withContext(browser, { viewport: { width: 390, height: 844 } }, null, async page => {
    const runtime = fs.readFileSync(require('node:path').join(__dirname, 'assets/ko/ko-runtime.js'), 'utf8');
    const partial = runtime.replace(/"p":\[[^\]]*\]/, '"p":["/blog/acne-overview"]');
    assert.notEqual(partial, runtime);
    await page.route(/\/assets\/ko\/ko-runtime\.js/, route => route.fulfill({ contentType: 'text/javascript', body: partial }));
    await page.goto(ORIGIN + '/ko/blog/acne-overview', { waitUntil: 'load' });
    await page.waitForFunction(() => {
      const bar = document.getElementById('dn-sticky-cta');
      return bar && bar.getAttribute('data-dn-ui') === '1';
    });
    assert.deepEqual(await page.locator('#dn-sticky-cta a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
      ['/', '/blog', '/about']);
    rows.push('toolbar keeps Chinese pages that are not translated yet');
  });

  // 16. A Korean exam page (D-29): header search leads to the published
  //     Korean site pages in every way results are drawn — the title list
  //     before the search bundle arrives (here it never does), the empty
  //     query, and the bundle's rows — by click target and by Enter. The
  //     menu and back-to-top buttons keep Korean labels.
  const exam = '/ko/exam/fitz-28';
  const published = fs.readFileSync(path.join(process.cwd(), 'ko/exam/fitz-28.html'), 'utf8')
    .match(/data-site-routes="([^"]*)"/)[1].split(' ');
  assert.ok(published.includes('/about') && published.includes('/blog/sunscreen-myths'), published.join(' '));
  const zhPublished = hrefs => hrefs.filter(h => published.includes(h.split(/[?#]/)[0]));
  for (const bundle of [false, true]) {
    await withContext(browser, { viewport: { width: 390, height: 800 } }, null, async page => {
      await page.route(/\/pagefind\//, route => route.abort());
      if (!bundle) await page.route(/\/blog\/blog-search\.min\.js/, route => route.abort());
      await page.goto(ORIGIN + exam, { waitUntil: 'load' });
      await langReady(page);
      assert.equal(await page.locator('#dn-nav-burger').getAttribute('aria-label'), '메뉴 열기');
      await page.evaluate(() => window.DN.addScrollToTop());
      assert.equal(await page.locator('#dn-totop').getAttribute('aria-label'), '맨 위로');
      assert.equal(await page.locator('#dn-totop').getAttribute('title'), '맨 위로');
      await page.evaluate(() => { window.DN.initCmdK(); window.DN.openSearch(); });
      if (bundle) await page.waitForFunction(() => typeof window.DN.searchRender === 'function');
      const links = () => page.locator('#dn-cmdk-results a[href]').evaluateAll(as => as.map(a => a.getAttribute('href')));
      if (!bundle) {
        // Empty query: the shared runtime's first catalog entries.
        await page.locator('#dn-cmdk-results a[href]').first().waitFor();
        const empty = await links();
        assert.deepEqual(zhPublished(empty), [], empty.join(' '));
      }
      await page.locator('#dn-cmdk-input').fill(bundle ? 'sunscreen-myths' : 'about');
      const target = bundle ? '/ko/blog/sunscreen-myths' : '/ko/about';
      await page.waitForFunction(t => [...document.querySelectorAll('#dn-cmdk-results .row.active, #dn-cmdk-results .row.active a')]
        .some(a => a.getAttribute('href') === t), target);
      const shown = await links();
      assert.deepEqual(zhPublished(shown), [], shown.join(' '));
      assert.equal(await page.evaluate(() => typeof window.DN.searchRender === 'function'), bundle);
      await page.locator('#dn-cmdk-input').press('Enter');
      await page.waitForURL(u => u.pathname === target);
    });
  }
  rows.push('Korean exam page search leads to Korean site pages; menu and back-to-top labels');

  return { cases: rows.length, rows };
};
