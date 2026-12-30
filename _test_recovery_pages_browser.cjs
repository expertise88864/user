'use strict';
// Actual utility HTML and CSS: catch Tailwind control resets hiding recovery buttons.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

module.exports = async function testRecoveryPages(browser) {
  const root = __dirname;
  const origin = 'https://recovery-pages.invalid';
  const types = {'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8',
    '.js':'application/javascript; charset=utf-8','.svg':'image/svg+xml','.png':'image/png'};
  const recoveryRoutes = {'/404':'404.html','/offline':'offline.html',
    '/en/missing-recovery-fixture':'404.html','/en/blog/unvisited-recovery-fixture':'offline.html'};
  let cases = 0;
  for (const width of [390, 800, 1440]) {
    const context = await browser.newContext({viewport:{width,height:900},serviceWorkers:'block'});
    try {
      await context.route('**/*', async route => {
        const request = route.request(), url = new URL(request.url());
        if (url.origin !== origin || request.method() !== 'GET') {await route.abort();return;}
        const rel = decodeURIComponent(url.pathname).replace(/^\/+/, '');
        if (!recoveryRoutes[url.pathname] && !/^(?:assets|blog)\//.test(rel)) {await route.abort();return;}
        const file = path.resolve(root, recoveryRoutes[url.pathname] || rel);
        const fromRoot = path.relative(root,file);
        if (fromRoot.startsWith('..') || path.isAbsolute(fromRoot) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
          await route.abort();return;
        }
        await route.fulfill({status:200,contentType:types[path.extname(file)]||'application/octet-stream',body:fs.readFileSync(file)});
      });
      const page = await context.newPage();
      for (const utility of ['404','offline']) for (const locale of ['zh','en']) {
        const route = locale==='zh' ? '/'+utility : utility==='404' ? '/en/missing-recovery-fixture' : '/en/blog/unvisited-recovery-fixture';
        const prefix = locale==='en' ? '/en' : '';
        // Saved preferences cannot turn a Chinese URL into English or vice versa.
        await context.addCookies([{name:'dn_lang',value:locale==='en'?'zh':'en',url:origin}]);
        await page.goto(origin+route,{waitUntil:'load'});
        assert.equal(await page.locator('html').getAttribute('lang'),locale==='en'?'en':'zh-Hant-TW');
        assert.equal(await page.locator('.skip-to-main').textContent(),locale==='en'?'Skip to main content':'跳至主要內容');
        assert.equal(await page.title(),(utility==='404' ? locale==='en'?'Page not found':'找不到頁面' : locale==='en'?'Offline':'離線中')+' · ChenDermatologist');
        assert.equal(await page.locator('main a[href="'+prefix+'/blog"]').count(),1);
        assert(await page.locator('a[href="'+prefix+'/"]').count()>=1);
        const button = page.locator(utility==='404' ? 'main [data-open-search]' : '#retryConnection');
        assert.equal(await button.count(),1);
        const styles = await button.evaluate(el => {
          const s=getComputedStyle(el);
          return {color:s.color,background:s.backgroundColor,image:s.backgroundImage,text:el.textContent.trim()};
        });
        assert(styles.text.length>0);
        assert.equal(styles.image,'none','Recovery label needs a known readable solid background');
        const rgb = value => {
          const match=value.match(/^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/);
          assert(match, 'Contrast calculation requires opaque RGB, got '+value);
          return match.slice(1).map(Number);
        };
        const luminance = color => rgb(color).map(v=>v/255).map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4)
          .reduce((total,v,i)=>total+v*[0.2126,0.7152,0.0722][i],0);
        const a=luminance(styles.color),b=luminance(styles.background);
        const ratio=(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
        assert(ratio>=4.5, utility+' '+width+' button contrast '+ratio);
        for (let i=0;i<20 && !(await button.evaluate(el=>el===document.activeElement));i++) await page.keyboard.press('Tab');
        assert(await button.evaluate(el=>el===document.activeElement), 'Keyboard can reach the recovery button');
        assert(await button.evaluate(el=>getComputedStyle(el).outlineStyle!=='none'), 'Keyboard focus remains visible');
        if (utility==='404') {
          assert.equal(styles.text,locale==='en'?'Search symptoms, conditions or medicines':'搜尋症狀、疾病或藥名');
          assert.equal(await page.locator('main a[href="mailto:expertise88864@gmail.com"]').count(),1,'Locale changes retain the usable contact link');
          assert((await page.locator('main ul.popular a').evaluateAll(links=>links.map(a=>a.getAttribute('href')))).every(href=>href.startsWith(prefix+'/blog/')),'Articles in the language of the address');
          assert.equal(await page.locator('main ul.popular a').count(),6);
          // Header and footer: Chinese-only links and labels are gone in English, the feeds keep their one address.
          assert.equal(await page.locator('[data-dn-zh-only]').count(),locale==='en'?0:1);
          assert.deepEqual(await page.locator('footer a[href$=".xml"]').evaluateAll(links=>links.map(a=>a.getAttribute('href'))),['/blog/feed.xml','/blog/atom.xml']);
          if (locale==='en') assert.deepEqual(await page.locator('header [aria-label], header [title]').evaluateAll(els=>els.flatMap(el=>[el.getAttribute('aria-label'),el.getAttribute('title')]).filter(text=>/[\u4e00-\u9fff]/.test(text||''))),[],'Header labels in English');
          // The site's own search opens; nothing is sent to another search engine.
          assert.equal(await page.locator('main form').count(),0);
          await button.press('Enter');
          await page.locator('#dn-cmdk-input').waitFor({state:'visible'});
        } else {
          assert.equal(styles.text,locale==='en'?'↻ Retry connection':'↻ 重新嘗試連線');
          assert.equal(await page.locator('#savedPages').isVisible(),false,'Nothing saved: no list, no promise');
          // Pages in either worker cache are listed by title, only in the language of the address.
          await page.evaluate(async () => {
            const html = title => new Response('<title>'+title+' | site</title>',{headers:{'content-type':'text/html'}});
            const opened = await caches.open('cd-v1'), downloaded = await caches.open('cd-runtime-v1');
            await opened.put('/blog/acne-overview',html('痘痘'));await downloaded.put('/blog/warts-overview?utm_source=letter',html('病毒疣'));
            await opened.put('/en/blog/acne-overview',html('Acne'));await opened.put('/',html('Home'));
            await downloaded.put('/assets/tw-mini.css?v=1',new Response('',{headers:{'content-type':'text/css'}}));
          });
          await page.reload({waitUntil:'load'});
          await page.locator('#savedPages').waitFor({state:'visible'});
          assert.deepEqual(await page.locator('#savedPages a').evaluateAll(links => links.map(a => [a.getAttribute('href'),a.textContent])),
            locale==='en' ? [['/en/blog/acne-overview','Acne']] : [['/blog/acne-overview','痘痘'],['/blog/warts-overview?utm_source=letter','病毒疣']]);
          await page.evaluate(async () => {for (const name of await caches.keys()) await caches.delete(name);});
          await button.focus();
          const navigation = page.waitForNavigation({waitUntil:'load'});
          await page.keyboard.press('Enter');
          await navigation;
          assert.equal(page.url(),origin+route, 'Explicit retry preserves the route while reloading');
        }
        cases++;
      }
    } finally {await context.close();}
  }
  return {cases,isolatedSources:true,vendorTraffic:false,physicalPhoneAcceptance:false};
};
