// Isolated article fixture: no credentials, collectors or repository writes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

module.exports = async function checkReadingMetadata(browser) {
  const context = await browser.newContext({viewport:{width:390,height:900},serviceWorkers:'block'});
  try {
    await context.route('**/*', async route => {
      const request = route.request(), url = new URL(request.url());
      if (url.origin !== 'https://reading.test' || request.method() !== 'GET' ||
          url.pathname.includes('blog-article-footer')) return route.abort();
      const root = process.cwd();
      let file = path.resolve(root, '.' + url.pathname);
      if (!path.extname(file) && !fs.existsSync(file)) file += '.html';
      if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
        return route.fulfill({status:404,body:''});
      }
      const contentType = file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' :
        file.endsWith('.html') ? 'text/html' : file.endsWith('.svg') ? 'image/svg+xml' : 'application/octet-stream';
      await route.fulfill({status:200,contentType,body:fs.readFileSync(file)});
    });
    await context.addInitScript(() => {
      Number.prototype.toLocaleString = function () { throw Error('Locale formatter must not be needed for reading metadata'); };
    });
    for (const route of ['/blog/acne-overview','/en/blog/acne-overview','/blog/psoriasis-overview','/blog/sunscreen-myths',
                         '/en/blog/dupilumab-long-term-maintenance','/blog/topical-acids-patient']) {
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror',error=>errors.push(error.message));
      await page.goto('https://reading.test'+route);
      // Author decision 2026-11-20: no reading-information bar (number, reading time,
      // author link, word count) above articles.
      // The approved 2026-12-22 design opens with the title and lede, without a drawn cover.
      await page.waitForFunction(() => window.DN && window.DN.addReadingMeta && document.getElementById('dn-font-sizer'));
      assert.equal(await page.locator('#dn-article-hero').count(),0,'No drawn cover above the text');
      assert.equal(await page.locator('#dn-reading-meta').count(),0,'No reading-information bar');
      assert.equal(await page.locator('[data-dn-wordcount]').count(),0,'No word-count badge');
      const panel = await page.locator('#dn-secondary-meta').textContent();
      assert.doesNotMatch(panel,/閱讀約|min read|№|封面與閱讀資訊|Cover and reading information/);
      const header = await page.locator('main').evaluate(main => {
        const meta = document.getElementById('dn-secondary-meta');
        const panel = meta && (meta.closest('section') || meta.parentElement);
        return (panel ? panel.textContent : '') + ' ' + (document.getElementById('dn-article-details')?.textContent || '');
      });
      assert.doesNotMatch(header,/封面與閱讀資訊|Cover and reading information|cover and reading information/,route+': no cover/reading heading');
      await page.evaluate(() => window.DN.addReadingMeta());
      assert.equal(await page.locator('#dn-reading-meta').count(),0,'Reinitialization adds no bar');
      assert.deepEqual(errors,[],'Reading metadata must not require locale initialization');
      await page.close();
    }
  } finally { await context.close(); }
};
