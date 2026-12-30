// Dark theme on real generated pages: it is there at the first paint, without waiting for
// blog-shared.js (D-40); every rule of the stylesheet that holds it must survive parsing (one bad selector used to drop the whole inline-white rule), and
// article text must stay readable on the tinted boxes that pages define themselves.
// Serves files from disk on a fixture origin; nothing leaves the machine.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://dark-palette.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
// Between them these pages use every box family in assets/dn-below-fold.css.
const PAGES = ['/blog/perioral-dermatitis-guide', '/blog/melasma-myths', '/blog/laser-dermatology', '/blog/topical-acids-patient', '/tools', '/glossary', '/dashboard', '/support', '/404', '/exam/fitz-28', '/en/about', '/blog/acne-scar-treatment', '/blog/dermatology-faq', '/blog/ai-dermatology-roles',
  '/blog/rosacea-myths', '/blog/alopecia-areata'];

function unreadable() {
  const parse = c => { const m = c.match(/[\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const lum = c => { const f = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const ground = el => {
    if (!el || el === document.documentElement) return parse(getComputedStyle(document.body).backgroundColor);
    const style = getComputedStyle(el), parent = ground(el.parentElement);
    let result = over(parse(style.backgroundColor), parent);
    const stops = style.backgroundImage.includes('gradient(') && style.backgroundImage.match(/rgba?\([^)]+\)/g);
    if (stops) result = over(parse(stops[0]), result);
    return result;
  };
  const bad = [], walker = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const text = walker.currentNode.textContent.trim(), el = walker.currentNode.parentElement;
    if (!text || el.closest('svg,script,style,noscript,template') || !el.getClientRects().length) continue;
    const color = parse(getComputedStyle(el).color);
    if (!color[3]) continue; // gradient-clipped headings
    const bg = ground(el), a = lum(over(color, bg)), b = lum(bg);
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    // Sage and teal pill buttons keep one gradient in both themes.
    if (ratio < 3 && !el.closest('.tool-launch,.tool-num,.btn-teal,#dn-font-sizer')) bad.push(`${ratio.toFixed(2)} ${el.tagName}.${el.className} ${text.slice(0, 40)}`);
  }
  // Diagram labels that follow the theme variables sit on white paper.
  for (const label of document.querySelectorAll('main svg text[fill^="var("]')) {
    if (!label.getClientRects().length) continue;
    const bg = ground(label.closest('svg')), a = lum(over(parse(getComputedStyle(label).fill), bg)), b = lum(bg);
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 3) bad.push(`${ratio.toFixed(2)} svg text ${label.textContent.trim().slice(0, 40)}`);
  }
  return bad;
}

// The page as it is first painted: the shared runtime never arrives.
async function firstPaint(browser, pathname, scheme, saved) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: scheme, serviceWorkers: 'block' });
  try {
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== ORIGIN || /blog-shared/.test(url.pathname)) return route.abort();
      const file = path.join(process.cwd(), path.extname(url.pathname) ? url.pathname : url.pathname + '.html');
      if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
    });
    const page = await context.newPage();
    if (saved) await page.addInitScript(value => localStorage.setItem('dn-theme', value), saved);
    await page.goto(ORIGIN + pathname);
    return await page.evaluate(() => [document.documentElement.dataset.theme, getComputedStyle(document.body).backgroundColor]);
  } finally { await context.close(); }
}

module.exports = async function checkDarkPalette(browser) {
  const DARK = ['dark', 'rgb(26, 24, 22)'], LIGHT = ['light', 'rgb(253, 252, 250)'];
  await Promise.all([
    ...['/index', '/blog/index', '/blog/mpox-care', '/exam/fitz-28', '/en/index', '/ko/blog/mpox-care', '/ja/exam/index', '/zh-hans/index', '/support', '/404', '/dashboard'].map(async pathname =>
      assert.deepEqual(await firstPaint(browser, pathname, 'dark'), DARK, `${pathname}: dark before the shared runtime`)),
    (async () => assert.deepEqual(await firstPaint(browser, '/index', 'light', 'dark'), DARK, 'the reader chose dark'))(),
    (async () => assert.deepEqual(await firstPaint(browser, '/index', 'dark', 'light'), LIGHT, 'the reader chose light'))(),
    // It has no dark colours, and it has never had the theme.
    (async () => assert.deepEqual(await firstPaint(browser, '/offline', 'dark'), [undefined, 'rgb(246, 247, 248)'], 'the offline page stays light'))(),
    (async () => assert.deepEqual(await firstPaint(browser, '/index', 'light'), LIGHT, 'a light system stays light'))(),
  ]);
  await Promise.all(PAGES.map(async pathname => {
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, colorScheme: 'dark', serviceWorkers: 'block' });
    try {
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        const file = path.join(process.cwd(), path.extname(url.pathname) ? url.pathname : url.pathname + '.html');
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', body: fs.readFileSync(file) });
      });
      const page = await context.newPage();
      await page.goto(ORIGIN + pathname);
      // Measure the finished page: laying it out in steps once changed inline colours on the way.
      await page.waitForFunction(() => window.DN && DN._darkMode && !document.documentElement.classList.contains('dn-lazy'));
      assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'dark', pathname);
      const parsed = await page.evaluate(() => {
        const count = rules => [...rules].reduce((n, r) => n + 1 + (r.cssRules ? count(r.cssRules) : 0), 0);
        return count(document.querySelector('link[href^="/assets/tw-mini.css"]').sheet.cssRules);
      });
      const written = fs.readFileSync('assets/tw-mini.css', 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').split('{').length - 1;
      assert.equal(parsed, written, `${pathname}: the browser dropped a dark rule with an invalid selector`);
      const accents = await page.evaluate(() => {
        const probe = document.body.appendChild(document.createElement('i'));
        probe.style.color = 'var(--teal-deep)';
        const accent = getComputedStyle(probe).color;
        probe.remove();
        return [...document.querySelectorAll('.scar-card .tx,.faq-cat-pill')].filter(el => getComputedStyle(el).color !== accent).length;
      });
      assert.equal(accents, 0, `${pathname}: a more specific rule hides the accent colour`);
      await page.evaluate(() => document.querySelectorAll('details').forEach(d => { d.open = true; }));
      await page.addStyleTag({ content: '*{content-visibility:visible!important;transition:none!important}' });
      assert.deepEqual(await page.evaluate(unreadable), [], `${pathname}: text below 3:1 in the dark theme`);
    } finally { await context.close(); }
  }));
};
