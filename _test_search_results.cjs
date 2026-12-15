// Grouped header search (blog/blog-search.js): exam headings, escaping, ranking.
const test = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs');
const source = fs.readFileSync('blog/blog-search.js', 'utf8');
const tick = () => new Promise(r => setImmediate(r));
const norm = v => String(v || '').normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();

const EXAM = [
  [28, 'Psoriasis', [['pustular', '3. Pustular Psoriasis（膿疱型乾癬）']], ['乾癬']],
  [52, 'Pemphigus', [['dx', '5. Diagnosis（診斷）']], []],
  [12, 'Soluble Mediators', [['ps', '16. Psoriasis（乾癬的 cytokines）'], ['bad"id', 'x 乾癬']], []],
];

function setup({ pagefind = null, index = [], exam = EXAM, en = false, lang = null, gate = null, fail = false } = {}) {
  const window = { DN: {} };
  const head = { appendChild() {} };
  const document = { getElementById() { return null; }, createElement() { return {}; }, head };
  const navSearch = lang === 'ko' ? '/ko/exam/nav-search.json' : '/exam/nav-search.json';
  const fetch = url => (gate || Promise.resolve()).then(() => ({ ok: !fail && url === navSearch, json: async () => exam }));
  vm.runInNewContext(source, { window, document, fetch, Promise, Object, Math, Array, String, RegExp, Error });
  let epoch = 1;
  const S = {
    results: { innerHTML: '', addEventListener(type, fn) { this.handlers[type] = fn; }, handlers: {} }, isEn: en, lang, norm, matches: [], renders: 0,
    index: () => index, pagefind: () => pagefind,
    set(m, keep) { this.matches = m; this.keeps.push(!!keep); }, keeps: [],
    fresh: (q, e) => e === epoch,
    rerender() { this.renders += 1; window.DN.searchRender(S, S.q, epoch); },
  };
  return { DN: window.DN, S, run(q) { S.q = q; epoch += 1; return window.DN.searchRender(S, q, epoch); } };
}

function pf(results) {
  return { search: async () => ({ results: results.map((d, i) => ({ id: 'r' + i, data: async () => d })) }) };
}

test('exam chapters match Chinese headings and aliases before Pagefind loads', async () => {
  const x = setup();
  assert.equal(x.run('乾癬'), true);
  await tick(); await tick();
  assert.equal(x.S.renders, 1, 'exam index arrival re-renders the open query');
  const html = x.S.results.innerHTML;
  assert.match(html, /考試重點/);
  assert.ok(html.indexOf('Ch.28 Psoriasis') < html.indexOf('Ch.12 Soluble'), 'alias match outranks heading-only match');
  assert.match(html, /href="\/exam\/fitz-28#pustular"/);
  assert.doesNotMatch(html, /bad"id|bad&quot;id/, 'unsafe section ids are dropped');
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/exam/fitz-28', '/exam/fitz-12']));
});

test('results escape titles and excerpts but keep Pagefind highlights', async () => {
  const x = setup({ pagefind: pf([{ url: '/blog/acne.html', meta: { title: '<img src=x onerror=alert(1)>痘痘' },
    excerpt: 'A & B <mark>痘痘</mark><script>alert(1)</script>', sub_results: [] }]) });
  x.run('痘痘');
  for (let i = 0; i < 6; i += 1) await tick();
  const html = x.S.results.innerHTML;
  assert.doesNotMatch(html, /<img|<script/);
  assert.match(html, /&lt;img src=x onerror=alert\(1\)&gt;<mark>痘痘<\/mark>/);
  assert.match(html, /A &amp; B <mark>痘痘<\/mark>alert\(1\)/);
  assert.match(html, /href="\/blog\/acne"/, 'Pagefind file URLs become clean site URLs');
});

test('highlighting never splits an entity and off-site URLs collapse to /', async () => {
  const x = setup({ exam: [], index: [{ title: 'amp & amp', url: '//evil.example/x', search: 'amp & amp', meta: '' }] });
  x.run('amp');
  await tick(); await tick();
  const html = x.S.results.innerHTML;
  assert.match(html, /<mark>amp<\/mark> &amp; <mark>amp<\/mark>/);
  assert.match(html, /href="\/"/);
  assert.doesNotMatch(html, /evil\.example/);
});

test('a top exact Pagefind hit can outrank heading-only exam matches', async () => {
  const x = setup({ pagefind: pf([{ url: '/exam/fitz-52.html', meta: { title: 'Ch.52 Pemphigus' }, excerpt: '天疱瘡', sub_results: [] }]),
    exam: [[105, 'Pregnancy', [['pg', '妊娠類天疱瘡']], []], [52, 'Pemphigus', [], []]] });
  x.run('天疱瘡');
  for (let i = 0; i < 10; i += 1) await tick(); // exam index arrives, then Pagefind
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/exam/fitz-52', '/exam/fitz-105']));
});

test('a stale Pagefind response never replaces a newer query', async () => {
  const pending = [];
  const slow = { search: () => new Promise(r => pending.push(r)) };
  const x = setup({ pagefind: slow, exam: [] });
  x.run('old');
  x.run('new');
  await tick();
  const shown = x.S.results.innerHTML;
  pending[0]({ results: [{ id: 'a', data: async () => ({ url: '/blog/old.html', meta: { title: 'Old' }, excerpt: '' }) }] });
  for (let i = 0; i < 6; i += 1) await tick();
  assert.equal(x.S.results.innerHTML, shown);
});

test('English pages never load or show exam results', async () => {
  const x = setup({ en: true, exam: [[22, 'Acne', [], []]],
    index: [{ title: 'Acne guide', url: '/en/blog/acne', search: 'acne guide', meta: '' }] });
  x.run('acne');
  for (let i = 0; i < 4; i += 1) await tick();
  assert.doesNotMatch(x.S.results.innerHTML, /考試重點|fitz-22/);
  assert.match(x.S.results.innerHTML, /Articles/);
  assert.equal(x.S.renders, 0, 'no exam index request');
});

test('Chinese Pagefind hits that share only single characters are dropped', async () => {
  const x = setup({ exam: [[45, 'Drugs', [['lichenoid', '9. Lichenoid（苔蘚樣藥疹）']], []]],
    pagefind: pf([{ url: '/blog/noise.html', meta: { title: 'Noise' }, excerpt: '雙<mark>樣</mark>本', sub_results: [] },
                  { url: '/blog/real.html', meta: { title: 'Real' }, excerpt: '<mark>苔</mark>​<mark>蘚樣藥疹</mark>', sub_results: [] }]) });
  x.run('苔蘚樣藥疹');
  for (let i = 0; i < 10; i += 1) await tick();
  const urls = JSON.stringify(x.S.matches.map(m => m.url));
  assert.equal(urls, JSON.stringify(['/blog/real', '/exam/fitz-45']));
});

test('repainting the same query keeps the arrow-key selection; a new query resets it', async () => {
  const x = setup({ pagefind: pf([{ url: '/blog/a.html', meta: { title: '乾癬 A' }, excerpt: '乾癬', sub_results: [] }]) });
  x.run('乾癬');
  for (let i = 0; i < 10; i += 1) await tick();
  assert.equal(x.S.keeps[0], false, 'first paint of a query starts at the top');
  assert.ok(x.S.keeps.slice(1).length && x.S.keeps.slice(1).every(Boolean), 'later paints keep the selection');
  x.run('痘痘');
  assert.equal(x.S.keeps.at(-1), false);
});

test('clicking any result link closes the dialog (same-page section links only change the hash)', async () => {
  const x = setup();
  let closed = 0;
  x.DN.closeSearch = () => { closed += 1; };
  x.run('乾癬');
  const click = x.S.results.handlers.click;
  click({ target: { closest: sel => (sel === 'a[href]' ? {} : null) } });
  click({ target: { closest: () => null } });
  assert.equal(closed, 1);
});

test('Chinese chapter names find English-titled chapters, fold 皰/疱, and show beside the title', async () => {
  const x = setup({ exam: [[52, 'Pemphigus', [], ['天疱瘡'], '天疱瘡'],
                           [165, 'Varicella and Herpes Zoster', [], ['水痘與帶狀疱疹', '皮蛇'], '水痘與帶狀疱疹']] });
  x.run('帶狀皰疹');
  for (let i = 0; i < 4; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/exam/fitz-165']));
  assert.match(x.S.results.innerHTML, /Ch\.165 Varicella and Herpes Zoster · 水痘與帶狀疱疹/);
  x.run('天疱瘡');
  for (let i = 0; i < 4; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/exam/fitz-52']));
});

test('a query equal to a chapter name ranks that chapter above titles that merely contain it', async () => {
  const x = setup({ exam: [[52, 'Pemphigus', [], ['天疱瘡'], '天疱瘡'], [57, 'IgA Dermatosis (IgA Pemphigus)', [], [], '']] });
  x.run('pemphigus'); // the shared runtime passes the query already lower-cased
  for (let i = 0; i < 4; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/exam/fitz-52', '/exam/fitz-57']));
});

test('a published Korean page and its catalog entry are one result (D-29)', async () => {
  const x = setup({ exam: [], index: [{ title: '健保規範', url: '/blog/nhi-derm-drugs', search: 'nhi 健保規範', meta: '' }],
    pagefind: pf([{ url: '/ko/blog/nhi-derm-drugs.html', meta: { title: '건강보험 규정' }, excerpt: 'NHI', sub_results: [] },
      { url: '/ko/exam/fitz-28.html', meta: { title: 'Ch.28 Psoriasis' }, excerpt: 'NHI', sub_results: [] }]) });
  x.run('nhi');
  for (let i = 0; i < 10; i += 1) await tick();
  const urls = x.S.matches.map(m => m.url);
  assert.equal(JSON.stringify(urls.filter(u => /nhi-derm-drugs/.test(u))), '["/ko/blog/nhi-derm-drugs"]', JSON.stringify(urls));
  assert.match(x.S.results.innerHTML, /href="\/ko\/blog\/nhi-derm-drugs"/);
  assert.ok(urls.includes('/ko/exam/fitz-28'), 'Korean exam pages stay their own result: ' + JSON.stringify(urls));
});

test('a selected article keeps its selection when Pagefind gives it the Korean URL (D-29)', async () => {
  let release;
  const slow = { search: () => new Promise(r => { release = r; }) };
  const x = setup({ exam: [], index: [
    { title: '健保 A', url: '/blog/a', search: 'nhi a', meta: '' },
    { title: '健保 B', url: '/blog/nhi-derm-drugs', search: 'nhi b', meta: '' }], pagefind: slow });
  // The shared runtime's selection keeping (blog-shared.js SEARCH.set).
  let current = [], active = 0;
  x.S.set = (m, keep) => {
    const url = keep && current[active] && current[active].url;
    current = m; active = 0;
    m.forEach((r, i) => { if (url && r.url === url) active = i; });
  };
  x.run('nhi');
  for (let i = 0; i < 4; i += 1) await tick();
  active = current.findIndex(m => m.url === '/blog/nhi-derm-drugs');
  assert.ok(active > 0, JSON.stringify(current));
  release({ results: [
    { id: 'r0', data: async () => ({ url: '/ko/blog/zz.html', meta: { title: 'NHI zz' }, excerpt: 'NHI', rank: 12, sub_results: [] }) },
    { id: 'r1', data: async () => ({ url: '/ko/blog/nhi-derm-drugs.html', meta: { title: '건강보험' }, excerpt: 'NHI', rank: 1, sub_results: [] }) }] });
  for (let i = 0; i < 10; i += 1) await tick();
  assert.equal(current[active].url, '/ko/blog/nhi-derm-drugs', JSON.stringify(current.map(m => m.url)) + ' active=' + active);
});

test('Korean pages link catalog entries of published Korean pages to /ko from the exam index (D-29)', async () => {
  const x = setup({ lang: 'ko', exam: [[28, 'Psoriasis', [], []], { site: ['/', '/blog/nhi-derm-drugs'] }],
    index: [{ title: '健保', url: '/blog/nhi-derm-drugs', search: 'nhi', meta: '' },
            { title: 'Other', url: '/blog/other', search: 'nhi other', meta: '' }] });
  x.run('nhi');
  for (let i = 0; i < 6; i += 1) await tick();
  const urls = JSON.stringify(x.S.matches.map(m => m.url));
  assert.ok(urls.includes('"/ko/blog/nhi-derm-drugs"'), urls);
  assert.ok(urls.includes('"/blog/other"'), 'an untranslated article keeps its zh URL: ' + urls);
  assert.match(x.S.results.innerHTML, /href="\/ko\/blog\/nhi-derm-drugs"/);
});

test('zh pages ignore the Korean site list', async () => {
  const x = setup({ exam: [[28, 'Psoriasis', [], []], { site: ['/blog/nhi-derm-drugs'] }],
    index: [{ title: '健保', url: '/blog/nhi-derm-drugs', search: 'nhi', meta: '' }] });
  x.run('nhi');
  for (let i = 0; i < 6; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/blog/nhi-derm-drugs']));
});

test('Korean pages show no catalog link before the Korean site list arrives (D-29)', async () => {
  let open;
  const gate = new Promise(r => { open = r; });
  const x = setup({ lang: 'ko', gate, exam: [{ site: ['/about'] }],
    index: [{ title: 'About', url: '/about', search: 'about', meta: '' }] });
  x.run('about');
  await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), '[]', 'nothing to open yet');
  assert.doesNotMatch(x.S.results.innerHTML, /href="\/about"/);
  assert.match(x.S.results.innerHTML, /전문 검색 중/);
  open();
  for (let i = 0; i < 6; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/ko/about']));
});

test('a Korean page whose site list fails to load still lists catalog entries', async () => {
  const x = setup({ lang: 'ko', fail: true, index: [{ title: 'About', url: '/about', search: 'about', meta: '' }] });
  x.run('about');
  for (let i = 0; i < 6; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/about']));
});
