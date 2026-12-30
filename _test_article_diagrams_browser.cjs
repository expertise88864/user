'use strict';
// Drawings inside articles on a phone: independent panels stand under each other with readable words,
// no word is lost, and every drawing opens enlarged. Runs over the published pages of all five languages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const LANGS = process.env.ONLY_ZH ? [''] : ['', 'en/', 'ko/', 'ja/', 'zh-hans/'];

module.exports = async function checkArticleDiagrams(browser, { report } = {}) {
  const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
  const source = read('blog/blog-article-reading.js');
  const styles = ['assets/tw-mini.css', 'assets/dn-below-fold.css'].map(read);
  const slugs = fs.readdirSync(path.join(__dirname, 'blog')).filter(name => name.endsWith('.html') &&
    name !== 'index.html' && read('blog/' + name).includes('data-cut=')).map(name => name.slice(0, -5));
  assert.ok(slugs.length >= 18, 'articles with panels: ' + slugs.length);
  const jobs = slugs.flatMap(slug => LANGS.map(lang => [lang, slug]));
  // Some systems (Linux) set small letters narrower than large ones: a part shown larger than it was measured
  // in the whole drawing has wider words. Here every system does.
  if (!process.env.ONLY_ZH) jobs.push(...LANGS.map(lang => [lang, 'acne-overview', '.dn-cut text{letter-spacing:.4px}']));
  const whole = [];
  let cut = 0;
  const work = async () => {
    const context = await browser.newContext({ viewport: { width: 375, height: 812 }, serviceWorkers: 'block', javaScriptEnabled: true });
    const page = await context.newPage();
    await page.route('**/*', route => route.abort());
    for (let job; (job = jobs.shift());) {
      const [lang, slug, extra] = job, file = lang + 'blog/' + slug + '.html', html = read(file);
      // Three articles have an English text of their own, without these drawings.
      if (lang === 'en/' && html.includes('id="proseEn"') && !html.includes('data-cut=') && !/<svg\b[^>]*viewBox="0 0 [4-9]\d\d /.test(html)) continue;
      // A Chinese page with an English text of its own keeps that text, and its drawings, hidden at the end.
      const marked = text => (text.split('id="proseEn"')[0].match(/data-cut=/g) || []).length;
      const drawn = marked(read('blog/' + slug + '.html')), own = marked(html) || (html.match(/data-cut=/g) || []).length;
      const kept = text => [...(text.split('id="proseEn"')[1] || '').matchAll(/<svg\b(?=[^>]*data-cut=)[^>]*\baria-labelledby="([\w-]+)/g)].map(m => m[1]);
      // An article with an English text of its own shows the drawings of that text.
      if (lang === 'en/' && kept(html).length) assert.deepEqual(kept(html), kept(read('blog/' + slug + '.html')), file + ': the drawings of the English text');
      else assert.equal(own, drawn, file + ': the same drawings are marked');
      // An English page shows both the shared part and its own text: one drawing must not stand in each.
      if (lang === 'en/') {
        const names = [...html.matchAll(/<svg\b[^>]*\baria-labelledby="([\w-]+)/g)].map(m => m[1].replace(/-en$/, ''));
        assert.deepEqual(names.filter((name, i) => names.indexOf(name) !== i), [], file + ': no drawing is shown twice');
      }
      await page.setViewportSize({ width: 375, height: 812 });
      await page.setContent(html.replace(/<script\b[\s\S]*?<\/script>|<link\b[^>]*>/g, ''));
      for (const content of extra ? [...styles, extra] : styles) await page.addStyleTag({ content });
      await page.evaluate(() => { window.DN = { currentSlug: () => 'fixture' }; });
      await page.addScriptTag({ content: source });
      const rows = await page.evaluate(() => {
        DN.enhanceArticleDiagrams();
        DN.enhanceArticleDiagrams();
        const words = root => [...root.querySelectorAll('text,.dn-cut-note>div')].map(node => node.textContent.replace(/\s+/g, ' ').trim()).sort();
        return [...document.querySelectorAll('svg[data-cut]')].filter(svg => !svg.closest('#proseEn[style*="none"]')).map((svg, index) => {
          const figure = svg.closest('.dn-fig-zoom'), stack = figure.querySelector('.dn-cut');
          const row = { index, buttons: figure.querySelectorAll('.dn-med-enlarge').length, split: !!stack };
          if (!stack) return row;
          const box = stack.getBoundingClientRect();
          const sizes = [...stack.querySelectorAll('.dn-cut-panel text')].map(node => {
            const own = node.closest('svg'), k = own.getBoundingClientRect().width / own.viewBox.baseVal.width;
            return parseFloat(getComputedStyle(node).fontSize) * k;
          });
          const edge = [...stack.querySelectorAll('text')].filter(node => {
            const a = node.getBoundingClientRect(), b = node.closest('svg').getBoundingClientRect();
            return a.left < b.left - 1 || a.right > b.right + 1 || a.top < b.top - 2 || a.bottom > b.bottom + 2;
          }).map(node => node.textContent);
          return Object.assign(row, { same: JSON.stringify(words(stack)) === JSON.stringify(words(svg)), edge,
            whole: getComputedStyle(svg).display, wide: stack.scrollWidth > Math.ceil(box.width), height: Math.round(box.height),
            median: sizes.sort((a, b) => a - b)[Math.floor(sizes.length / 2)], min: sizes[0], label: stack.getAttribute('aria-label') });
        });
      });
      for (const row of rows) {
        const name = file + ' #' + row.index + (extra ? ' wider words' : '');
        if (report) report(name, row);
        assert.equal(row.buttons, 1, name + ': one enlarge button');
        if (!row.split) { whole.push(name); continue; }
        cut++;
        assert.ok(row.same, name + ': every word is shown once');
        assert.deepEqual(row.edge, [], name + ': no word is cut off');
        assert.equal(row.whole, 'none', name + ': the small drawing is not shown as well');
        assert.equal(row.wide, false, name + ': fits the column');
        assert.ok(row.median >= 8.5, name + ': words of ' + row.median);
        assert.ok(row.label, name + ': keeps its name');
      }
      if (lang || extra) continue;
      // A tap on the drawing opens it enlarged; a wide window shows the drawing as it was made.
      const button = page.locator('.dn-med-enlarge:visible').first();
      await button.scrollIntoViewIfNeeded();
      await button.click();
      // The whole drawing first; a tap on it makes it as large as it was made.
      const view = page.locator('dialog.dn-med-viewer[open] .dn-med-viewer-scroll');
      assert.ok(await view.evaluate(box => box.scrollWidth <= box.clientWidth + 1), file + ': the whole drawing first');
      await view.locator('svg').click();
      const big = await page.locator('dialog.dn-med-viewer[open] svg').evaluate(svg => svg.getBoundingClientRect().width / svg.viewBox.baseVal.width);
      assert.ok(big >= 0.95, file + ': enlarged ' + big);
      await page.keyboard.press('Escape');
      await page.setViewportSize({ width: 1280, height: 900 });
      assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('svg[data-cut]')].filter(svg => !svg.closest('#proseEn[style*="none"]')).map(svg => {
        const stack = svg.parentNode.querySelector('.dn-cut');
        return getComputedStyle(svg).display !== 'none' && (!stack || getComputedStyle(stack).display === 'none');
      }).filter(ok => !ok)), [], file + ': the drawing itself on a wide window');
    }
    await context.close();
  };
  // A long label over its box (one and two thirds as wide) is set smaller until the box holds it.
  const label = async () => {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    const page = await context.newPage();
    await page.route('**/*', route => route.abort());
    await page.setContent(read('en/blog/dermatologic-oral-examination.html').replace(/<script\b[\s\S]*?<\/script>|<link\b[^>]*>/g, ''));
    for (const content of styles) await page.addStyleTag({ content });
    await page.evaluate(() => {
      window.DN = { currentSlug: () => 'fixture' };
      const words = [...document.querySelectorAll('svg text')].find(node => node.textContent.startsWith('④ Mucous'));
      words.id = 'long-label';
      const size = parseFloat(getComputedStyle(words).fontSize), letters = words.textContent.length;
      words.style.letterSpacing = (200 * 1.67 - words.getComputedTextLength()) / letters / size + 'em';
    });
    await page.addScriptTag({ content: source });
    const over = await page.evaluate(() => {
      DN.enhanceArticleDiagrams();
      const words = document.getElementById('long-label'), a = words.getBoundingClientRect(), b = words.parentNode.querySelector('rect').getBoundingClientRect();
      return Math.max(b.left - a.left, a.right - b.right);
    });
    assert.ok(over <= 1, 'a long label stays in its box: ' + over);
    await context.close();
  };
  await Promise.all([work(), work(), work(), work(), label()]);
  if (report) report('WHOLE', whole);
  return { cut, whole };
};
