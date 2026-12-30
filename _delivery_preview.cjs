/* Read-only preview acceptance; never submits forms or changes visual baselines. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { createHash } = require('node:crypto');
// Never attach the preview credential to analytics, images, or redirect hosts.
function previewHeaders(url, origin, secret) {
  return secret && new URL(url).origin === origin
    ? { 'x-vercel-protection-bypass': secret } : {};
}
// Phones: the field under the slogan opens the full-window search; the hub's own field is not shown (D-57).
async function checkPhoneSearch(page) {
  assert.equal(await page.locator('#dn-search-input').isVisible(), false, 'Phones show one search field, not two');
  const dialog = page.locator('#dn-cmdk-overlay');
  await page.locator('.mag-find').click();
  await dialog.waitFor();
  const box = await page.locator('#dn-cmdk-modal').boundingBox(), size = page.viewportSize();
  assert.ok(box.width >= size.width - 1 && box.height >= size.height - 1, 'Phone search must fill the window');
  const input = page.locator('#dn-cmdk-input');
  await input.fill('杜避炎 打多久');
  await page.locator('#dn-cmdk-results a[href$="/dupilumab-long-term-maintenance"]').first().waitFor();
  await input.fill('zzzznomatchingarticlezzzz');
  await page.waitForFunction(() => !document.querySelector('#dn-cmdk-results a[href*="/blog/"]'));
  await page.locator('#dn-cmdk-close').click();
  await dialog.waitFor({ state: 'hidden' });
}
async function checkHubStatus(page) {
  const status = page.locator('#dn-search-status');
  await page.locator('#dn-tag-chips .dn-tag-all').waitFor();  // the status line is empty until something is chosen
  const english = await page.locator('html').getAttribute('lang').then(lang => lang.startsWith('en'));
  async function assertStatus(pattern) {
    const text = await status.textContent();
    assert.match(text, pattern);
    assert.equal(text, await status.getAttribute(english ? 'data-en' : 'data-zh'));
  }
  await assertStatus(/^$/);
  const cards = page.locator('#dn-article-list > .article-list-item');
  const total = await page.evaluate(() => document.querySelectorAll('#dn-article-list > .article-list-item').length +
    (document.getElementById('dn-home-card-rest')?.content.querySelectorAll('.article-list-item').length || 0));
  const limit = Number(await page.locator('#dn-hub').getAttribute('data-show-count'));
  assert.equal(await cards.count(), Math.min(limit,total),
    'The initial homepage must keep remaining cards inert');
  assert.equal(await page.locator('#dn-article-list > .article-list-item:visible').count(), Math.min(limit, total),
    'Homepage must initially display only its configured latest articles');
  const initialOrder = await page.locator('#dn-article-list > .article-list-item:visible').evaluateAll(
    nodes => nodes.map(node => node.getAttribute('href')));
  const input = page.locator('#dn-search-input');
  const phone = page.viewportSize().width < 768;
  const found = page.locator('#dn-hub-list > .article-list-item:visible');
  // Search first: revealing the full catalog beforehand would mask lazy-load failures.
  if (phone) await checkPhoneSearch(page);
  else {
    await input.fill('杜避炎 打多久');
    await assertStatus(english ? /^\d+ results?$/ : /^找到 \d+ 篇文章$/);
    // Results open under the search box; the page's own latest articles above stay as they are.
    assert.ok(await page.locator('#dn-hub-list > a[href$="/dupilumab-long-term-maintenance"]').isVisible());
    assert.equal(await page.locator('#dn-article-list > .article-list-item:visible').count(), initialOrder.length);
    await input.fill('');
  }
  await assertStatus(/^$/);
  assert.equal(await found.count(), 0, 'Clearing the search closes its results');
  assert.deepEqual(await page.locator('#dn-article-list > .article-list-item:visible').evaluateAll(
    nodes => nodes.map(node => node.getAttribute('href'))), initialOrder,
    'A search must not change the latest articles');
  await page.locator('.dn-tag-all').click();
  await assertStatus(english ? /^\d+ articles?$/ : /^\d+ 篇文章$/);
  assert.equal(await found.count(), total,
    'All topics must reveal the complete catalog despite the initial CSS limit');
  // Phones show the articles first and fold the topic list; readers open it to pick one.
  const fold = page.locator('#dn-hub details.dn-tag-more');
  assert.equal(await fold.evaluate(el => el.open), !phone, 'The topic list must start folded on phones only');
  const topics = page.locator('.dn-tag-chip:not(.dn-tag-all)');
  for (const topic of await topics.all()) {
    const label = await topic.getAttribute(english ? 'data-en' : 'data-zh');
    assert.ok(label, 'Every topic must have a localized label');
    if (english) assert.doesNotMatch(label, /[\u3400-\u9fff]/, 'English topic label must be translated');
    // Choosing a topic folds the list on phones, so its articles follow at once.
    if (phone && !await topic.isVisible()) await fold.locator('summary').click();
    await topic.click();
    assert.equal(await status.textContent(), english ? 'Articles about ' + label : label + ' 相關文章');
  }
  if (phone) return;
  await input.fill('杜避炎 打多久');
  await assertStatus(english ? /^\d+ results?$/ : /^找到 \d+ 篇文章$/);
  assert.ok(await page.locator('#dn-hub-list > a[href$="/dupilumab-long-term-maintenance"]').isVisible(),
    'Search must reveal matching articles outside the initial latest-card limit');
  await input.fill('zzzznomatchingarticlezzzz');
  await assertStatus(english ? /^0 results$/ : /^找到 0 篇文章$/);
  await input.fill('');
  await assertStatus(/^$/);
  assert.equal(await found.count(), 0);
}
async function checkStaticHome(browser, base, secret, width) {
  const context = await browser.newContext({viewport:{width,height:900},javaScriptEnabled:false});
  try {
    await authenticatePreview(context, base, secret);
    for (const route of ['/', '/en']) {
      const page = await context.newPage();
      await page.goto(new URL(route, base).href, {waitUntil:'load'});
      const cards = page.locator('#dn-article-list > .article-list-item');
      const total = await page.evaluate(() => document.querySelectorAll('#dn-article-list > .article-list-item').length +
        (document.getElementById('dn-home-card-rest')?.content.querySelectorAll('.article-list-item').length || 0));
      const limit = Number(await page.locator('#dn-hub').getAttribute('data-show-count'));
      assert.ok(total > limit, 'Static home must retain the complete catalog');
      assert.equal(await cards.count(), limit, 'Only initial cards may be live DOM nodes');
      assert.equal(await page.locator('#dn-article-list > .article-list-item:visible').count(), limit,
        'The initial card limit must apply even when JavaScript is unavailable');
      const target = route === '/en' ? '/en/blog' : '/blog';
      const link = page.locator('#articles a[href="' + target + '"]').first();
      await Promise.all([page.waitForURL(base.origin + target),link.click()]);
      assert.equal(await page.locator('#dn-topic-index li a:visible').count(), total,
        'Native All articles navigation must expose every article without JavaScript');
      assert.equal(await page.locator('.dn-docband a[href="/exam"]:visible').count(), route === '/en' ? 0 : 1,
        'The board-exam band stands on the Chinese article index only');
      await page.close();
    }
  } finally { await context.close(); }
}
async function authenticatePreview(context, base, secret) {
  if (!secret) return;
  // Bootstrap a host-only Vercel session without forwarding the secret on redirects.
  // Native browser requests then retain normal service-worker/cache behavior.
  let response;
  try {
    response = await context.request.get(base.origin + '/', {
      headers: { ...previewHeaders(base.href, base.origin, secret), 'x-vercel-set-bypass-cookie': 'true' },
      maxRedirects: 0,
    });
  } catch (_) {
    // Playwright request errors can contain request headers: keep credentials out of logs.
    throw new Error('Preview authentication request failed');
  }
  assert.ok([200, 301, 302, 303, 307, 308].includes(response.status()), 'Preview authentication failed');
  const redirect = response.headers().location;
  if (response.status() !== 200) {
    let redirectOrigin;
    try { redirectOrigin = redirect && new URL(redirect, base).origin; } catch (_) {}
    assert.ok(redirectOrigin === base.origin,
      'Preview authentication redirect must stay on the verified origin');
  }
  const cookies = await context.cookies();
  assert.ok(cookies.length > 0 && cookies.every(cookie =>
    cookie.domain === base.hostname && cookie.secure && cookie.httpOnly),
    'Preview authentication requires secure, HttpOnly, exact-host cookies');
}
async function checkHomeNavigation(page, base, route) {
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  await page.reload({waitUntil: 'load'});
  await page.waitForFunction(() => !!navigator.serviceWorker.controller);
  const target = route === '/en' ? '/en/blog' : '/blog';
  const link = page.locator('a.dn-show-more');
  assert.equal(await link.getAttribute('href'), target);
  await Promise.all([
    page.waitForURL(base.origin + target),
    link.click(),
  ]);
  await page.locator('.article-list-item').first().waitFor();
  // Exercise the old bookmarked route too, with the service worker active.
  const response = await page.goto(base.origin + target + '/', {waitUntil: 'load'});
  assert.equal(response.status(), 200);
  assert.equal(new URL(page.url()).pathname, target);
  await page.locator('.article-list-item').first().waitFor();
}
// The deployment serves the staged public site (dist/), never the repository.
// The authoritative file census comes through the Vercel API from the exact-SHA
// deployment's own build (see readCensus); the CDN then only answers a small
// sample, so the check costs a few dozen requests instead of one HEAD per
// checkout file.
const ADMIN_SHELL = /^admin(?:\.html$|\/)/;  // middleware.js matcher: /admin.html, /admin/*
const VERCEL_API = 'https://api.vercel.com';
const VERCEL_PROJECT = 'chendermatologist';
const VERCEL_TEAM_SLUG = 'expertise88864s-projects';
const GENERATED = /^pagefind\//;  // built on Vercel (`npm run build:deploy`), absent from the checkout manifest

// The token is only ever placed in the Authorization header. Errors carry fixed
// labels and the HTTP status, never the request, the response body or the token.
async function vercelApi(path, label, token, request = fetch) {
  if (typeof token !== 'string' || !/^[\x21-\x7e]{8,512}$/.test(token)) {
    throw new Error('VERCEL_FILES_TOKEN is missing or malformed: the deployed file set cannot be verified');
  }
  let response;
  try {
    response = await request(VERCEL_API + path, {
      headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' },
      redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(30000),
    });
  } catch (_) {
    throw new Error('Vercel API ' + label + ' request failed (network)');
  }
  if (!response || !response.ok) {
    throw new Error('Vercel API ' + label + ' request failed: HTTP ' + (response ? response.status : 'none'));
  }
  let text;
  try { text = await response.text(); } catch (_) { throw new Error('Vercel API ' + label + ' response unreadable'); }
  if (text.length > 64 * 1024 * 1024) throw new Error('Vercel API ' + label + ' response is too large');
  try { return JSON.parse(text); } catch (_) { throw new Error('Vercel API ' + label + ' response is not JSON'); }
}

// Same binding as `_delivery.py preview`: the preview URL comes from the GitHub
// deployment Vercel created for this exact SHA; the API must confirm that very
// deployment (same URL, project and commit, ready, not production).
async function vercelDeployment(base, sha, token, request = fetch) {
  assert.match(sha || '', /^[0-9a-f]{40}$/, 'A full commit SHA is required to verify deployed files');
  const host = base.hostname;
  assert.match(host, /^[a-z0-9-]+\.vercel\.app$/, 'Preview host must be a vercel.app deployment');
  const data = await vercelApi('/v13/deployments/' + encodeURIComponent(host) + '?slug=' + VERCEL_TEAM_SLUG,
    'deployment', token, request);
  assert.ok(data && typeof data === 'object' && !Array.isArray(data), 'Vercel API deployment response is malformed');
  assert.equal(data.url, host, 'Vercel API returned a different deployment');
  assert.ok(typeof data.id === 'string' && /^dpl_[A-Za-z0-9]+$/.test(data.id), 'Vercel deployment id is malformed');
  assert.equal(data.name, VERCEL_PROJECT, 'Vercel deployment belongs to another project');
  assert.equal(data.readyState, 'READY', 'Vercel deployment is not ready');
  assert.ok(data.target !== 'production', 'A production deployment is never Preview evidence');
  assert.equal(data.meta && data.meta.githubCommitSha, sha, 'Vercel deployment is not bound to this exact commit');
  return data.id;
}

// The output census: the deployment's own build stages dist/ (the only static
// output Vercel serves) and prints one `[site-census]` line describing exactly
// what dist/ holds (_site_publish.py census()). The Vercel API offers no output
// file listing for Git deployments (List Deployment Files answers 404 "File tree
// not found"), so the line is read back from this exact deployment's build
// events and must match the checkout's public selection: same number of files
// and the same sha256 over the sorted list, so any missing, extra or internal
// file fails; the generated search bundle must be present.
const CENSUS = /\[site-census\] files=(\d+) sha256=([0-9a-f]{64}) generated=(\d+) search=([01])\b/g;

function expectedCensus(manifest) {
  // api/ is deployed as functions from the project root, never as static source files.
  const internal = manifest.private.filter(name => !name.startsWith('api/'));
  assert.ok(manifest.published.includes('index.html') && internal.includes('_delivery.py'), 'Incomplete file manifest');
  const tracked = manifest.published.filter(name => !GENERATED.test(name)).sort((a, b) => a < b ? -1 : a > b ? 1 : 0);
  return { files: tracked.length, sha256: createHash('sha256').update(tracked.join('\n'), 'utf8').digest('hex'),
    private: internal.length };
}

function readCensus(events) {
  assert.ok(Array.isArray(events), 'Vercel API build events response is malformed');
  const found = [];
  for (const event of events) {
    const text = event && ((event.payload && event.payload.text) || event.text);
    if (typeof text !== 'string') continue;
    for (const match of text.matchAll(CENSUS)) found.push(match);
  }
  // A second line (for example forged into a runtime log) is never resolved in its favour.
  assert.equal(found.length, 1, 'The deployment build must report exactly one output census (found ' + found.length + ')');
  const [, files, sha256, generated, search] = found[0];
  return { files: Number(files), sha256, generated: Number(generated), search: search === '1' };
}

function compareCensus(manifest, census) {
  const expected = expectedCensus(manifest);
  const failures = [];
  if (census.files !== expected.files) {
    failures.push('deployment holds ' + census.files + ' public files, checkout selects ' + expected.files);
  }
  if (census.sha256 !== expected.sha256) failures.push('deployed file list differs from the public selection');
  if (!census.search || census.generated < 1) failures.push('generated search bundle missing from the deployment');
  assert.deepEqual(failures, [], 'Deployed file set differs from the public site selection');
  return { published: expected.files, generated: census.generated, private: expected.private };
}

// A few files of every type (first and last by name), the generated search bundle
// and representative internal paths: proves the CDN really answers as the census says.
function cdnSample(manifest) {
  const byType = new Map();
  for (const name of [...manifest.published].filter(name => !GENERATED.test(name)).sort()) {
    const type = (name.match(/\.[A-Za-z0-9]+$/) || ['(none)'])[0].toLowerCase();
    if (!byType.has(type)) byType.set(type, []);
    byType.get(type).push(name);
  }
  const jobs = [];
  for (const names of byType.values()) {
    for (const name of new Set([names[0], names[names.length - 1]])) jobs.push([name, 200]);
  }
  jobs.push(['pagefind/pagefind.js', 200]);
  const internal = manifest.private.filter(name => !name.startsWith('api/'));
  const probes = new Set(['_delivery.py', internal.find(name => name.endsWith('.md')),
    internal.find(name => name.startsWith('.github/')), '__pycache__/_run_quality.cpython-312.pyc']);
  for (const name of probes) if (name) jobs.push([name, 404]);
  return jobs;
}

async function checkDeployedFiles(context, base, manifest, { sha, token, request = fetch } = {}) {
  const id = await vercelDeployment(base, sha, token, request);
  const events = await vercelApi('/v3/deployments/' + encodeURIComponent(id) +
    '/events?builds=1&limit=-1&direction=forward&slug=' + VERCEL_TEAM_SLUG, 'deployment build events', token, request);
  const counts = compareCensus(manifest, readCensus(events));
  const encode = name => '/' + name.split('/').map(encodeURIComponent).join('/');
  const jobs = cdnSample(manifest), failures = [];
  let next = 0, gated = 0;
  async function worker() {
    while (next < jobs.length) {
      const [name, expected] = jobs[next++];
      let response;
      try { response = await context.request.head(base.origin + encode(name), { maxRedirects: 5 }); } catch (_) {}
      const status = response ? response.status() : 'request failed';
      // middleware.js may put the admin shell behind Basic Auth (ADMIN_BASIC_USER/PASS).
      // Its challenge proves the gate, not the file, which the API census already proved.
      if (expected === 200 && status === 401 && ADMIN_SHELL.test(name) &&
          (response.headers()['www-authenticate'] || '').startsWith('Basic realm="ChenDermatologist Admin"')) {
        gated++;
        continue;
      }
      if (status !== expected) failures.push(name + ': HTTP ' + status + ', expected ' + expected);
    }
  }
  await Promise.all(Array.from({ length: 4 }, worker));
  // Functions still deploy from the project root, not from the static output.
  let og;
  try { og = await context.request.get(base.origin + '/api/og?title=DermNotes', { maxRedirects: 0 }); } catch (_) {}
  if (!og || og.status() !== 200 || !/^image\/svg\+xml/.test(og.headers()['content-type'] || '')) {
    failures.push('api/og: serverless function did not answer');
  }
  assert.deepEqual(failures.sort().slice(0, 40), [], 'Deployed file set differs from the public site selection');
  return { deployment: id, ...counts, adminBasicAuth: gated, cdnRequests: jobs.length + 1, apiRequests: 2 };
}

// Every request a browser context sends to the Preview origin over the network
// (service-worker cache hits excluded): the Vercel cost of these checks.
function countPreviewRequests(context, base, counter) {
  const own = request => { try { return new URL(request.url()).origin === base.origin; } catch (_) { return false; } };
  context.on('requestfinished', request => {
    if (!own(request)) return;
    request.response().then(response => { if (!response || !response.fromServiceWorker()) counter.browser++; },
      () => { counter.browser++; });
  });
  context.on('requestfailed', request => { if (own(request)) counter.browser++; });
}

// The header search's full text is Pagefind, a WebAssembly engine, so it must run under the
// deployment's own CSP: a query found only in a page body (not in any title or heading index)
// must come back from the real Pagefind index of that page's language.
const FULL_TEXT_QUERIES = [
  ['/en', 'neuroendocrine skin cancer', /^\/en\/exam\/fitz-113(?:\.html)?$/],
  ['/', 'Merkel cell carcinoma', /^\/exam\/fitz-113(?:\.html)?$/],
];

async function checkFullTextSearch(contexts, base, secret) {
  const context = await contexts.newContext({ viewport: { width: 1440, height: 900 } });
  try {
    await authenticatePreview(context, base, secret);
    for (const [route, query, expected] of FULL_TEXT_QUERIES) {
      const page = await context.newPage();
      try {
        await page.goto(new URL(route, base).href, { waitUntil: 'load' });
        const result = await page.evaluate(async q => {
          try {
            const pagefind = await import('/pagefind/pagefind.js');
            await pagefind.options({ noWorker: true });  // as blog-shared.js loads it
            const found = await pagefind.search(q);
            const data = await Promise.all(found.results.slice(0, 20).map(r => r.data()));
            return { urls: data.map(d => String(d.url || '').split('#')[0]) };
          } catch (error) { return { error: String(error && error.message || error) }; }
        }, query);
        assert.equal(result.error, undefined, route + ': Pagefind must run under the deployed CSP: ' + result.error);
        assert.ok(result.urls.some(url => expected.test(url)),
          route + ': full-text search for "' + query + '" must find ' + expected + ', got ' + result.urls.join(', '));
      } finally { await page.close(); }
    }
  } finally { await context.close(); }
}

// The served article has lost its unused data-zh/data-en (_slim_pages.py). /admin/edit exports the page
// it loads, so it must get the untouched copy, not the admin shell or the slim article.
async function checkEditorSource(contexts, base, secret, slug = 'psoriasis-overview') {
  const context = await contexts.newContext();
  try {
    await authenticatePreview(context, base, secret);
    const get = async path => {
      const response = await context.request.get(new URL(path, base).href);
      return { status: response.status(), html: await response.text() };
    };
    const article = await get('/blog/' + slug);
    assert.equal(article.status, 200);
    assert.match(article.html, /<html[^>]* data-dn-slim/, 'The served article must be the slim one');
    const source = await get('/admin/source/' + slug + '.html?_cb=1');
    if (source.status === 401) return 'behind Basic Auth';  // middleware.js; the editor's own page passed it
    assert.equal(source.status, 200, 'The editor source must be served');
    assert.doesNotMatch(source.html, /<html[^>]* data-dn-slim/, 'The editor source must be the untouched page');
    const count = html => (html.match(/ data-en="/g) || []).length;
    assert.ok(source.html.includes('id="proseZh"') && count(source.html) > count(article.html) + 100,
      'The editor source must keep the English text');
    return count(source.html) + ' data-en attributes kept';
  } finally { await context.close(); }
}

module.exports = { checkEditorSource, previewHeaders, checkHubStatus, authenticatePreview, checkStaticHome, checkDeployedFiles,
  vercelDeployment, readCensus, compareCensus, expectedCensus, cdnSample, checkFullTextSearch };

if (require.main === module) (async () => {
  const { chromium } = require('playwright');
  const base = new URL(process.env.PW_BASE_URL);
  assert.equal(base.protocol, 'https:');
  assert.ok(base.hostname.endsWith('.vercel.app'));
  const policy = JSON.parse(fs.readFileSync('_delivery_policy.json', 'utf8'));
  fs.mkdirSync('delivery-preview', { recursive: true });
  const secret = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
  const counter = { browser: 0, authentication: 0 };
  const browser = await chromium.launch();
  // Same browser, every context counted; authenticatePreview sends one request per context.
  const contexts = {
    newContext: async options => {
      const context = await browser.newContext(options);
      countPreviewRequests(context, base, counter);
      if (secret) counter.authentication++;
      return context;
    },
  };
  let files;
  try {
    const manifest = JSON.parse(require('node:child_process').execFileSync('python', ['_site_publish.py', '--manifest'],
      { encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 }));
    const filesContext = await contexts.newContext();
    try {
      await authenticatePreview(filesContext, base, secret);
      files = await checkDeployedFiles(filesContext, base, manifest,
        { sha: process.env.GITHUB_SHA, token: process.env.VERCEL_FILES_TOKEN });
      fs.writeFileSync('delivery-preview/deployed-files.json', JSON.stringify(files) + '\n');
      console.log('Deployed files (Vercel API build census of ' + files.deployment + '): exactly the ' + files.published +
        ' public files + ' + files.generated + ' generated search files, none of the ' + files.private +
        ' internal files; CDN sample ' + files.cdnRequests + ' requests, ' + files.adminBasicAuth +
        ' admin files behind Basic Auth');
    } finally { await filesContext.close(); }
    await checkFullTextSearch(contexts, base, secret);
    console.log('Full-text search (Pagefind) runs under the deployed CSP: ' + FULL_TEXT_QUERIES.length + ' queries');
    console.log('Editor source: ' + await checkEditorSource(contexts, base, secret));
    for (const width of [390, 800, 1440]) {
      // Every width starts from fresh contexts: no cookies, caches or service worker carry over.
      await checkStaticHome(contexts, base, secret, width);
      const context = await contexts.newContext({ viewport: { width, height: 900 }, locale: 'zh-TW' });
      try {
        await authenticatePreview(context, base, secret);
        for (const [index, route] of policy.preview_paths.entries()) {
          const page = await context.newPage();
          const errors = [];
          page.on('pageerror', e => errors.push(e.message));
          try {
            const response = await page.goto(new URL(route, base).href, { waitUntil: 'load' });
            assert.ok(response && response.status() === 200, route + ' must return HTTP 200');
            assert.equal(new URL(page.url()).hostname, base.hostname, 'Preview must not redirect to production/login');
            assert.ok((await page.title()).trim().length > 0, 'Document title missing');
            assert.ok(await page.locator('main').count() > 0, 'Main content missing');
            const nav = page.locator('nav.dn-nav');
            if (await nav.count()) {
              // 2026-10-17: calculators, glossary and the support (coffee) icon
              // left the header; the pages themselves stay reachable elsewhere.
              assert.equal(await page.locator('#dn-nav-support, #dn-bmc-header').count(), 0,
                'Header must not carry a support icon');
              assert.equal(await nav.locator('a[href$="/tools"], a[href$="/glossary"]').count(), 0,
                'Header must not link calculators or glossary');
              const burger = page.locator('#dn-nav-burger');
              const search = page.locator('#dn-nav-search');
              if (width <= 899) {
                assert.ok(await burger.isVisible(), 'Mobile/tablet menu control missing');
                assert.equal(await nav.isVisible(), false, 'Mobile/tablet menu must start collapsed');
                await burger.click();
                assert.ok(await nav.isVisible(), 'Mobile/tablet menu did not open');
                assert.ok(await search.evaluate(el => el.getBoundingClientRect().width > 100
                  && getComputedStyle(el, '::after').display !== 'none'), 'Menu labels must have room');
                for (const id of ['dn-nav-search', 'dn-nav-theme']) {
                  assert.ok(await page.locator('#' + id).evaluate(el =>
                    getComputedStyle(el, '::after').content === JSON.stringify(el.getAttribute('aria-label'))),
                    'Visible menu label must match the current page language: ' + id);
                }
                await burger.click();
                assert.equal(await nav.isVisible(), false, 'Mobile/tablet menu did not close');
              } else {
                assert.ok(await nav.isVisible(), 'Desktop navigation missing');
                assert.equal(await burger.isVisible(), false, 'Desktop hamburger should be hidden');
                assert.equal(await search.evaluate(el => getComputedStyle(el, '::after').display),
                  'none', 'Desktop icon labels must not overflow compact buttons');
              }
            }
            await page.screenshot({ path: 'delivery-preview/' + width + '-' + index + '.png', fullPage: true });
            if (route === '/' || route === '/en') {
              await checkHubStatus(page);
              await checkHomeNavigation(page, base, route);
            }
            assert.deepEqual(errors, [], 'Page JavaScript errors');
          } catch (error) {
            // Diagnostics only (the failure still fails): where the page was when a check failed.
            let where = 'unknown';
            try { where = new URL(page.url()).pathname + ' "' + (await page.title()).slice(0, 80) + '"'; } catch (_) {}
            console.error('Failed at ' + width + 'px ' + route + '; page at ' + where);
            await page.screenshot({ path: 'delivery-preview/failure-' + width + '-' + index + '.png', fullPage: true })
              .catch(() => {});
            throw error;
          }
          await page.close();
        }
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
    const requests = { browser: counter.browser, authentication: counter.authentication,
      cdnSample: files ? files.cdnRequests : 0, vercelApi: files ? files.apiRequests : 0 };
    requests.previewTotal = requests.browser + requests.authentication + requests.cdnSample;
    fs.writeFileSync('delivery-preview/vercel-requests.json', JSON.stringify(requests) + '\n');
    console.log('Vercel requests this attempt: ' + requests.previewTotal + ' to the Preview deployment (browser ' +
      requests.browser + ', authentication ' + requests.authentication + ', CDN sample ' + requests.cdnSample +
      ') + ' + requests.vercelApi + ' Vercel API');
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
