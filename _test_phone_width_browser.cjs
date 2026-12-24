// No page may be wider than the phone: Safari then shrinks it or lets it slide sideways.
// 2026-12-23: 46 article pages and two exam chapters were, from wide tables and long words.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://phone-width.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
// Every article with a comparison table, in the two widest languages; long words; every exam hub.
const articles = fs.readdirSync('blog').filter(name => name.endsWith('.html') && fs.readFileSync('blog/' + name, 'utf8').includes('<table class="dn"'));
const PAGES = [...articles.map(name => '/blog/' + name), ...articles.map(name => '/en/blog/' + name),
  '/ko/blog/psoriasis-biologic-monitoring.html', '/ko/blog/herpes-zoster-overview.html', '/ja/blog/nhi-derm-drugs.html', '/zh-hans/blog/herpes-zoster-overview.html',
  '/exam/fitz-13.html', '/exam/fitz-184.html', ...['', '/en', '/zh-hans', '/ko', '/ja'].map(prefix => prefix + '/exam/index.html')]
  .filter(name => fs.existsSync('.' + name));

module.exports = async function checkPhoneWidth(browser) {
  assert.ok(articles.length > 40, 'the articles with tables are found');
  const queue = [...PAGES], wide = [];
  async function worker() {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true, serviceWorkers: 'block' });
    await context.route('**/*', route => {
      const url = new URL(route.request().url()), file = path.join(process.cwd(), url.pathname);
      if (url.origin !== ORIGIN) return route.abort();
      if (!path.extname(file) || !fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
    });
    // Saved reading places, so the exam hub shows its "continue reading" card.
    await context.addInitScript(() => {
      const places = JSON.stringify(Object.fromEntries([28, 143, 34, 110].map((n, i) =>
        ['fitz-' + n, { id: 'q', dy: 0, t: Date.now() - 60000 * (i + 1), h: 'Noncutaneous Findings & Comorbidities' }])));
      for (const key of ['dnExamPos', 'dnExamPosEn', 'dnExamPosKo', 'dnExamPosJa']) localStorage.setItem(key, places);
    });
    const page = await context.newPage();
    while (queue.length) {
      const name = queue.shift();
      await page.goto(ORIGIN + name, { waitUntil: 'load' });
      const extra = await page.evaluate(async () => {
        document.documentElement.classList.remove('dn-lazy');
        await new Promise(done => setTimeout(done, 200));
        return document.documentElement.scrollWidth - document.documentElement.clientWidth;
      });
      if (extra > 0) wide.push(`${name} +${extra}px`);
      if (!name.endsWith('/exam/index.html')) continue;
      const hub = await page.evaluate(() => {
        const box = selector => document.querySelector(selector).getBoundingClientRect(), banner = box('.ex-info-banner'), arrow = box('.ex-info-banner-go');
        const heading = document.querySelector('.ex-continue h2').textContent.replace(/\s/g, '');
        const font = new URL(document.querySelector('link[data-dn-serif]').href).searchParams.get('text');
        return { card: !document.querySelector('.ex-continue').hidden, offCentre: Math.abs(arrow.top + arrow.bottom - banner.top - banner.bottom) / 2,
          besideText: arrow.left >= box('.ex-info-banner-t').right, missing: [...heading].filter(char => !font.includes(char)) };
      });
      assert.ok(hub.card, name + ': the saved places fill the card');
      assert.ok(hub.offCentre < 3 && hub.besideText, name + ': the arrow stays beside the text, not on a line of its own');
      assert.deepEqual(hub.missing, [], name + ': the heading a script writes is in the heading font');
    }
    await context.close();
  }
  // The key above the notes with a browser's enlarged minimum text size, and the hub banner on a wide screen.
  async function details() {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 }, serviceWorkers: 'block' });
    await context.route('**/*', route => {
      const url = new URL(route.request().url()), file = path.join(process.cwd(), url.pathname);
      if (url.origin !== ORIGIN) return route.abort();
      if (!path.extname(file) || !fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
    });
    const page = await context.newPage();
    await page.goto(ORIGIN + '/en/exam/fitz-80.html', { waitUntil: 'load' });
    await page.addStyleTag({ content: '.ex-notes-tools,.ex-notes-tools *{font-size:18px!important}' });
    const over = await page.locator('.ex-legend').evaluate(el => Math.max(...[...el.children].map(part => part.getBoundingClientRect().right)) - el.closest('.ex-content').getBoundingClientRect().right);
    assert.ok(over <= 0, 'enlarged key stays inside the page: ' + over);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(ORIGIN + '/exam/index.html', { waitUntil: 'load' });
    const [title, text, arrow] = await page.evaluate(() => ['k', 't', 'go'].map(name => document.querySelector('.ex-info-banner-' + name).getBoundingClientRect().left));
    assert.ok(title < text && text < arrow, 'the banner reads title, description, arrow: ' + [title, text, arrow]);
    await context.close();
  }
  await Promise.all([1, 2, 3, 4].map(worker).concat(details()));
  assert.deepEqual(wide, [], 'pages wider than the phone');
  return { cases: PAGES.length };
};
