// Long pages are laid out in steps (html.dn-lazy, DN.layoutInSteps) on real generated pages:
// the finished page is identical to a page laid out at once, and nothing lands in the wrong
// place - a #fragment, a reload, a contents link clicked at once. Files from disk only.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://steps.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
const PAGES = [['/blog/psoriasis-overview', '#proseZh h2[id]'], ['/exam/fitz-28', '.ex-q[id]']];

module.exports = async function checkLayoutSteps(browser) {
  const css = fs.readFileSync('assets/dn-below-fold.css', 'utf8'), source = fs.readFileSync('blog/blog-shared.js', 'utf8');
  const blocks = source.match(/var LAZY_BLOCKS = '([^']+)'/)[1];
  // The rule and the script must mean the same blocks (commas inside :is()/:not() do not split).
  const prefixed = blocks.split(/,(?![^(]*\))/).map(part => '.dn-lazy ' + part).join(',');
  assert.ok(css.includes('@media screen{' + prefixed + '{content-visibility:auto;'), 'CSS and LAZY_BLOCKS select the same blocks');

  async function open(address, width, before, slower) {
    const context = await browser.newContext({ viewport: { width, height: 800 }, serviceWorkers: 'block' });
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== ORIGIN) return route.abort();
      const name = path.extname(url.pathname) ? url.pathname : url.pathname + '.html', file = path.join(process.cwd(), name);
      if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
    });
    const page = await context.newPage();
    if (slower) await (await context.newCDPSession(page)).send('Emulation.setCPUThrottlingRate', { rate: slower });
    await page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => { window.startedLazy = document.documentElement.classList.contains('dn-lazy'); }));
    if (before) await page.addInitScript(before);
    await page.goto(ORIGIN + address, { waitUntil: 'load' });
    return { context, page };
  }
  const settled = page => page.waitForFunction(() => !document.documentElement.classList.contains('dn-lazy'), null, { timeout: 30000 });
  const shape = page => page.evaluate(async selector => {
    await new Promise(done => setTimeout(done, 2500));  // idle enhancements of either page
    return { skipped: [...document.querySelectorAll(selector)].filter(el => getComputedStyle(el).contentVisibility !== 'visible').length,
      // The dark theme matches inline colours by their text, so the steps must not rewrite style="...".
      styles: [...document.querySelectorAll(selector)].map(el => el.getAttribute('style')),
      tops: [...document.querySelectorAll(selector)].map(el => Math.round(el.getBoundingClientRect().top + scrollY)) };
  }, blocks);
  const top = (page, id) => page.evaluate(async id => {
    let last, now;
    do { last = now; await new Promise(done => setTimeout(done, 400)); now = Math.round(document.getElementById(id).getBoundingClientRect().top); } while (now !== last);
    return now;
  }, id);

  for (const [address, target] of PAGES) for (const width of [390, 1300]) {
    const label = address + ' ' + width;
    const stepped = await open(address, width);
    let id;
    try {
      assert.equal(await stepped.page.evaluate(() => window.startedLazy), true, label + ' opens in steps');
      await settled(stepped.page);
      const steps = await shape(stepped.page);
      id = await stepped.page.locator(target).nth(6).getAttribute('id');
      await stepped.page.reload({ waitUntil: 'load' });
      assert.equal(await stepped.page.evaluate(() => window.startedLazy), false, label + ' reload is laid out at once');
      const whole = await shape(stepped.page);
      assert.equal(steps.skipped, 0, label);
      assert.deepEqual(steps.styles, whole.styles, label + ': inline styles are untouched');
      assert.deepEqual(steps.tops, whole.tops, label + ': every block ends where a page laid out at once has it');
    } finally { await stepped.context.close(); }

    const fragment = await open(address + '#' + id, width);
    let expected;
    try {
      assert.equal(await fragment.page.evaluate(() => window.startedLazy), false, label + ' with a #fragment is laid out at once');
      expected = await top(fragment.page, id);
      assert.ok(expected >= 0 && expected < 400, label + ' fragment in view: ' + expected);
    } finally { await fragment.context.close(); }

    // A contents link used while most of the page still has placeholder heights.
    const early = await open(address, width, () => { window.requestIdleCallback = () => 1; });
    try {
      await early.page.evaluate(id => {
        const link = document.createElement('a');
        link.href = '#' + id; link.textContent = 'jump';
        document.querySelector('main').prepend(link);
        link.click();
      }, id);
      assert.equal(await early.page.evaluate(() => document.documentElement.classList.contains('dn-lazy')), false, label);
      const landed = await top(early.page, id);
      assert.ok(Math.abs(landed - expected) <= 8, label + ' jump lands at ' + landed + ', a fresh #fragment at ' + expected);
    } finally { await early.context.close(); }
  }

  // A link to a passage (search engines and AI answers use them): location.hash is empty then.
  // On a slower phone the drawing right above it is taken apart after the browser has scrolled there.
  for (const slower of [1, 6]) {
    const passage = await open('/blog/psoriasis-overview#:~:text=' + encodeURIComponent('要留意的症狀包括：關節痛、腫'), 390, null, slower);
    try {
      assert.equal(await passage.page.evaluate(() => window.startedLazy), false, 'a passage link is laid out at once');
      await passage.page.locator('.dn-cut').first().waitFor({ state: 'attached' });
      await passage.page.waitForTimeout(1500);
      const at = await passage.page.evaluate(() => [...document.querySelectorAll('#proseZh p')].find(p => p.textContent.includes('要留意的症狀包括')).getBoundingClientRect().top);
      assert.ok(at >= 0 && at < 800, 'the passage is in view: ' + at);
    } finally { await passage.context.close(); }
  }

  // A returning reader is taken to the last place read, also while the page is laid out in steps.
  const place = [...fs.readFileSync('exam/fitz-28.html', 'utf8').matchAll(/<article class="ex-q[^>]* id="([^"]+)"/g)][6][1];
  const back = await open('/exam/fitz-28', 390, `window.requestIdleCallback = () => 1;
    localStorage.setItem('dnExamPos', JSON.stringify({ 'fitz-28': { id: '${place}', dy: 0, t: 1 } }));`);
  try {
    const landed = await top(back.page, place);
    assert.ok(landed >= 0 && landed < 250, 'last place read is in view: ' + landed);
  } finally { await back.context.close(); }
};
