'use strict';
// The wide drawings (charts, flow charts, comparisons) on a phone: data-phone sets each again in one
// column. No word of the drawing is lost, nothing is cut off or too small to read, and a wide window
// shows the drawing as it was made. Runs over the published pages of all five languages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const LANGS = process.env.ONLY ? [process.env.ONLY === 'zh' ? '' : process.env.ONLY + '/'] : ['', 'en/', 'ko/', 'ja/', 'zh-hans/'];

module.exports = async function checkPhoneDiagrams(browser, { report } = {}) {
  const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
  const source = read('blog/blog-article-reading.js');
  const styles = ['assets/tw-mini.css', 'assets/dn-below-fold.css'].map(read);
  const drawn = html => (html.match(/data-phone=/g) || []).length;
  const slugs = fs.readdirSync(path.join(__dirname, 'blog')).filter(name => name.endsWith('.html') && drawn(read('blog/' + name))).map(name => name.slice(0, -5));
  assert.ok(slugs.reduce((sum, slug) => sum + drawn(read('blog/' + slug + '.html')), 0) >= 87, 'drawings with a phone layout');
  // An article may have no page in every language.
  const jobs = slugs.flatMap(slug => LANGS.map(lang => [lang, slug])).filter(([lang, slug]) => fs.existsSync(path.join(__dirname, lang + 'blog', slug + '.html')));
  // Other systems have wider letters than this one: the Chinese pages once more with room between them.
  jobs.push(...slugs.map(slug => ['', slug, 'svg text{letter-spacing:.6px}']));
  const whole = [];
  let shown = 0;
  const work = async () => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' });
    const page = await context.newPage();
    await page.route('**/*', route => route.abort());
    for (let job; (job = jobs.shift());) {
      const [lang, slug, extra] = job, file = lang + 'blog/' + slug + '.html', html = read(file);
      assert.ok(drawn(html) >= drawn(read('blog/' + slug + '.html')) || html.includes('id="proseEn"'), file + ': the same drawings are marked');
      await page.setViewportSize({ width: 390, height: 844 });
      await page.setContent(html.replace(/<script\b[\s\S]*?<\/script>|<link\b[^>]*>/g, ''));
      for (const content of extra ? [...styles, extra] : styles) await page.addStyleTag({ content });
      await page.evaluate(() => { window.DN = { currentSlug: () => 'fixture' }; });
      await page.addScriptTag({ content: source });
      const rows = await page.evaluate(() => {
        DN.enhanceArticleDiagrams();
        DN.enhanceArticleDiagrams();
        const clean = node => node.textContent.replace(/\s+/g, ' ').trim();
        return [...document.querySelectorAll('svg[data-phone]')].filter(svg => !svg.closest('#proseEn[style*="none"]')).map(svg => {
          const stack = svg.parentNode.querySelector('.dn-cut'), figure = svg.closest('.dn-fig-zoom');
          const row = { spec: svg.dataset.phone, split: !!stack, stacks: svg.parentNode.querySelectorAll('.dn-cut').length, buttons: figure ? figure.querySelectorAll('.dn-med-enlarge').length : 0 };
          if (!stack) return row;
          const all = clean(stack).replace(/\s/g, ''), box = stack.getBoundingClientRect(), sizes = [];
          stack.querySelectorAll('text').forEach(node => {
            const own = node.closest('svg'), k = own.getBoundingClientRect().width / own.viewBox.baseVal.width;
            if (node.textContent.trim()) sizes.push(parseFloat(getComputedStyle(node).fontSize) * k);
          });
          return Object.assign(row, {
            lost: [...svg.querySelectorAll('text')].map(clean).filter(text => text && !all.includes(text.replace(/\s/g, ''))),
            edge: [...stack.querySelectorAll('text')].filter(node => {
              const a = node.getBoundingClientRect(), b = node.closest('svg').getBoundingClientRect();
              return a.width && (a.left < b.left - 1.5 || a.right > b.right + 1.5 || a.top < b.top - 3 || a.bottom > b.bottom + 3);
            }).map(clean),
            out: [...stack.querySelectorAll('div')].filter(node => node.scrollWidth > node.clientWidth + 1 && node.clientWidth).map(clean).slice(0, 3),
            wide: stack.scrollWidth > Math.ceil(box.width), min: Math.min(99, ...sizes), whole: getComputedStyle(svg).display, label: stack.getAttribute('aria-label') });
        });
      });
      rows.forEach((row, index) => {
        const name = file + (extra ? ' (wide letters)' : '') + ' #' + index;
        if (report) report(name, row);
        if (!row.split) { whole.push(name); return; }
        shown++;
        assert.equal(row.stacks, 1, name + ': drawn once');
        assert.equal(row.buttons, 1, name + ': one enlarge button');
        assert.deepEqual(row.lost, [], name + ': no word is lost');
        assert.deepEqual(row.edge, [], name + ': no word is cut off');
        assert.deepEqual(row.out, [], name + ': words stay in their boxes');
        assert.equal(row.wide, false, name + ': fits the column');
        assert.ok(row.min >= 7, name + ': words of ' + row.min);
        assert.equal(row.whole, 'none', name + ': the small drawing is not shown as well');
        assert.ok(row.label, name + ': keeps its name');
      });
      if (lang || extra) continue;
      // In the dark theme the narrow layout stands on the same white paper as the drawing it replaces.
      const paper = await page.evaluate(() => {
        document.documentElement.setAttribute('data-theme', 'dark');
        const found = [...document.querySelectorAll('.dn-cut')].filter(stack => stack.offsetWidth).map(stack => {
          let node = stack;
          while (node && getComputedStyle(node).backgroundColor === 'rgba(0, 0, 0, 0)') node = node.parentElement;
          return node ? getComputedStyle(node).backgroundColor : 'none';
        });
        document.documentElement.removeAttribute('data-theme');
        return found.filter(colour => colour !== 'rgb(255, 255, 255)');
      });
      assert.deepEqual(paper, [], file + ': white paper in the dark theme');
      if (slug === 'jaki-switching-alopecia-areata') {
        // 100% and 1% start at the same axis.
        const bars = await page.evaluate(() => [...document.querySelectorAll('svg[data-phone*="chart"]')].map(svg => {
          const rects = [...svg.parentNode.querySelectorAll('.dn-cut svg rect')].map(rect => rect.getBoundingClientRect()).filter(rect => rect.height > 8 && rect.width);
          return rects.map(rect => Math.round(rect.left * 10) / 10);
        }));
        if (report) report('BARS', bars);
        assert.ok(bars.some(row => row.length >= 5 && row.every(left => Math.abs(left - row[0]) < 0.3)), file + ': every bar starts at the axis ' + JSON.stringify(bars));
      }
      await page.setViewportSize({ width: 1280, height: 900 });
      assert.equal(await page.evaluate(() => [...document.querySelectorAll('svg[data-phone]')].filter(svg => {
        const stack = svg.parentNode.querySelector('.dn-cut');
        return !svg.closest('#proseEn[style*="none"]') && (getComputedStyle(svg).display === 'none' || (stack && getComputedStyle(stack).display !== 'none'));
      }).length), 0, file + ': the drawing itself on a wide window');
    }
    await context.close();
  };
  await Promise.all([work(), work(), work(), work()]);
  if (report) report('WHOLE', whole);
  // A drawing whose translation does not fit is shown whole; that stays the exception.
  assert.ok(whole.length <= 6, 'drawings left whole: ' + whole.join(', '));
  return { shown, whole };
};
