'use strict';
// English articles: everything the page scripts add (the older diagrams,
// the reading tools) reads English, labels stay inside their drawing, and Chinese
// that belongs to the article is left alone.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');

module.exports = async function checkEnglishRuntime(browser) {
  const runtime = read('assets/en/en-runtime.js');
  const sources = ['blog/blog-diagrams.js', 'blog/blog-article-reading.js'].map(read);
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block' });
  const rows = [];
  try {
    const slugs = ['acne-overview', 'acne-scar-treatment', 'sunscreen-myths', 'topical-steroids-guide', 'laser-dermatology',
      'rosacea-myths', 'biologics-overview', 'alopecia-areata', 'vitiligo', 'tinea-myths'];
    const keys = new Set();
    for (const [lang, slug] of [...slugs.map(slug => ['en', slug]), ['zh-Hant', 'sunscreen-myths']]) {
      const page = await context.newPage();
      await page.route('**/*', route => route.abort());
      await page.setContent(`<!doctype html><html lang="${lang}"><head></head><body><article class="max-w-3xl" style="width:720px"><p id="own">Rosacea (酒糟肌)</p><div id="proseZh" class="prose">` +
        Array.from({ length: 10 }, (_, i) => `<h2 id="s${i}">Heading ${i}</h2><p>Paragraph ${i}</p>`).join('') + '</div></article></body></html>');
      await page.evaluate(slug => { delete window.IntersectionObserver; window.DN = { currentSlug: () => slug }; }, slug);
      await page.addScriptTag({ content: runtime });
      for (const source of sources) await page.addScriptTag({ content: source });
      const result = await page.evaluate(async () => {
        const out = document.getElementById('proseZh'), wide = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/;
        DN.injectMedDiagrams();
        const added = document.createElement('p');
        added.id = 'mixed';
        added.innerHTML = '<span title="關閉">關閉</span><b>關閉</b>。<i>未收錄的字</i>';
        out.appendChild(added);
        await new Promise(done => setTimeout(done, 50));
        const left = [], cut = [];
        for (const figure of out.querySelectorAll('.dn-med-fig')) {
          const view = figure.querySelector('svg').getBoundingClientRect();
          for (const text of figure.querySelectorAll('text')) {
            if (wide.test(text.textContent)) left.push(figure.dataset.diagramKey + ': ' + text.textContent);
            const box = text.getBoundingClientRect();
            if (box.width && !text.closest('[transform*="rotate"]') && (box.left < view.left - 1 || box.right > view.right + 1)) cut.push(figure.dataset.diagramKey + ': ' + text.textContent);
          }
        }
        return { keys: Array.from(out.querySelectorAll('.dn-med-fig'), f => f.dataset.diagramKey), left, cut, own: document.getElementById('own').textContent, mixed: added.textContent, title: added.firstChild.title };
      });
      assert.ok(result.keys.length, `${slug}: drawings`);
      result.keys.forEach(key => keys.add(key));
      assert.equal(result.own, 'Rosacea (酒糟肌)', 'Chinese in the article itself stays');
      if (lang === 'en') {
        assert.deepEqual(result.left, [], 'no Chinese left in a drawing');
        assert.deepEqual(result.cut, [], 'every label stays inside its drawing');
        assert.equal(result.mixed, 'CloseClose. 未收錄的字', 'known text is translated, unknown text stays');
        assert.equal(result.title, 'Close');
      } else {
        assert.ok(result.left.length > 20, 'a Chinese page keeps its Chinese');
        assert.equal(result.title, '關閉');
      }
      rows.push({ lang, slug, figures: result.keys.length });
      await page.close();
    }
    // A saved reading position: the prompt quotes an English heading in Chinese quotation
    // marks. Rewriting a text with itself would notify the observer again without end.
    const page = await context.newPage();
    await page.route('**/*', route => route.fulfill({ contentType: 'text/html', body: '<!doctype html><html lang="en"><body><article class="max-w-3xl"><div id="proseZh" class="prose"><h2 id="a">Treatment Options</h2><p style="height:9000px">Text</p></div></article></body></html>' }));
    await page.goto('https://en-runtime.test/en/blog/fixture');
    await page.evaluate(() => {
      localStorage.setItem('dn:scroll:fixture', JSON.stringify({ y: 4000, pct: 40, ts: Date.now() - 1000, h2: 'Treatment Options' }));
      window.DN = { currentSlug: () => 'fixture' };
    });
    await page.addScriptTag({ content: runtime });
    await page.addScriptTag({ content: sources[1] });
    const resumed = await Promise.race([
      page.evaluate(async () => {
        DN.bindScrollMemory();
        await new Promise(done => setTimeout(done, 900));
        const odd = document.createElement('p');
        odd.innerHTML = '<i title="〔x〕">〔x〕</i>';  // full-width marks without an English form
        document.body.appendChild(odd);
        await new Promise(done => setTimeout(done, 100));
        const toast = document.getElementById('dn-resume-toast');
        return { toast: toast && toast.innerText, odd: odd.textContent + odd.firstChild.title };
      }),
      new Promise(done => setTimeout(done, 15000, 'the page froze')),
    ]);
    assert.notEqual(resumed, 'the page froze');
    assert.match(resumed.toast, /40%[\s\S]*\u201cTreatment Options\u201d/);
    assert.doesNotMatch(resumed.toast, /[\u3000-\u303f\u3400-\u9fff]/, 'the prompt reads English');
    assert.equal(resumed.odd, '〔x〕〔x〕');
    await page.close();
    assert.equal(keys.size, 17, 'every older drawing was checked');
  } finally { await context.close(); }
  return { checked: rows.length, rows };
};
