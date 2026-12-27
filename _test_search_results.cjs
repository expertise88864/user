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

function setup({ pagefind = null, index = [], exam = EXAM, en = false, lang = null } = {}) {
  const window = { DN: lang ? { detectLang: () => lang } : {} };
  const head = { appendChild() {} };
  const document = { getElementById() { return null; }, createElement() { return {}; }, head };
  const fetch = url => Promise.resolve({ ok: url === (lang ? '/' + lang : '') + '/exam/nav-search.json', json: async () => exam });
  vm.runInNewContext(source, { window, document, fetch, Promise, Object, Math, Array, String, RegExp, Error });
  let epoch = 1;
  const S = {
    results: { innerHTML: '', addEventListener(type, fn) { this.handlers[type] = fn; }, handlers: {} }, isEn: en, norm, matches: [], renders: 0,
    index: () => index, pagefind: () => pagefind,
    set(m, keep) { this.matches = m; this.keeps.push(!!keep); }, keeps: [],
    fresh: (q, e) => e === epoch,
    rerender() { this.renders += 1; window.DN.searchRender(S, S.q, epoch); },
  };
  return { DN: window.DN, window, S, run(q) { S.q = q; epoch += 1; return window.DN.searchRender(S, q, epoch); } };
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

test('Korean and Japanese pages search and show the translated catalog entry', async () => {
  const x = setup({ exam: [], lang: 'ja', index: [{ title: '圓禿完整衛教', url: '/blog/alopecia-areata', search: '圓禿完整衛教 alopecia areata jak',
    meta: '圓禿 · 2026-05-04 \u2014 圓禿是自體免疫造成的禿髮' }] });
  const T = { '圓禿完整衛教': '円形脱毛症と JAK 阻害薬', '圓禿 · 2026-05-04': '円形脱毛症 · 2026-05-04' };
  x.DN.koText = v => T[v] || null;
  x.DN.koPath = u => '/ja' + u;
  for (const q of ['jak', '円形']) {
    x.run(q);
    const html = x.S.results.innerHTML;
    assert.match(html, /href="\/ja\/blog\/alopecia-areata"/, q);
    assert.match(html.replace(/<\/?mark>/g, ''), /円形脱毛症と JAK 阻害薬/);
    assert.doesNotMatch(html, /圓|禿/, 'no Chinese title or snippet');
  }
});

test('a language without published exam notes never asks for their index', async () => {
  const asked = [];
  const window = { DN: { detectLang: () => 'ja', noExamNotes: true } };
  vm.runInNewContext(source, { window, document: { getElementById() { return null; }, createElement() { return {}; }, head: { appendChild() {} } },
    fetch: url => { asked.push(url); return Promise.resolve({ ok: false }); }, Promise, Object, Math, Array, String, RegExp, Error });
  const S = { results: { innerHTML: '', addEventListener() {} }, norm, index: () => [], pagefind: () => null, set() {}, fresh: () => true, rerender() {} };
  window.DN.searchRender(S, '乾癬', 1);
  await tick();
  assert.deepEqual(asked, []);
});

test('a mistyped name is searched under the right one, and the reader is told', async () => {
  const index = [{ title: '異位性皮膚炎', url: '/blog/atopic-dermatitis-overview', search: '異位性皮膚炎' },
    { title: '圓禿', url: '/blog/alopecia-areata', search: '圓禿' }, { title: '痘痘', url: '/blog/acne-overview', search: '痘痘' },
    { title: 'Dupilumab', url: '/blog/dupilumab-long-term-maintenance', search: 'dupilumab' },
    { title: '帶狀疱疹', url: '/blog/herpes-zoster-overview', search: '帶狀疱疹' }];
  for (const [typed, name, url] of [
    ['異味性皮膚炎', '異位性皮膚炎', '/blog/atopic-dermatitis-overview'], ['異位皮膚炎', '異位性皮膚炎', '/blog/atopic-dermatitis-overview'],
    ['異味性皮膚炎可以打疫苗嗎', '異位性皮膚炎可以打疫苗嗎', '/blog/atopic-dermatitis-overview'],
    ['圓型禿', '圓形禿', '/blog/alopecia-areata'], ['羅克坦', '羅可坦', '/blog/acne-overview'],
    ['dupixnet', 'dupixent', '/blog/dupilumab-long-term-maintenance'], ['dupixant', 'dupixent', '/blog/dupilumab-long-term-maintenance'],
  ]) for (const pagefind of [null, pf([])]) {
    const x = setup({ index, exam: [], pagefind });
    x.run(typed); await tick(); await tick(); await tick();
    assert.match(x.S.results.innerHTML, new RegExp('沒有找到「' + typed + '」，以下是「' + name + '」的結果'), typed);
    assert.equal(x.S.matches[0].url, url, typed);
  }
  // Another writing of the same word needs no correction.
  for (const typed of ['帶狀泡疹', '帶狀皰疹']) {
    const x = setup({ index, exam: [] });
    x.run(typed);
    assert.equal(x.S.matches[0].url, '/blog/herpes-zoster-overview', typed);
    assert.doesNotMatch(x.S.results.innerHTML, /沒有找到/);
  }
  // A short name one character away is another disease, and a found query is never replaced.
  for (const typed of ['口腔癌', '皮膚癢', 'qqqzzz']) {
    const x = setup({ index, exam: [] });
    x.run(typed);
    assert.doesNotMatch(x.S.results.innerHTML, /沒有找到「/, typed);
  }
  const x = setup({ index, exam: [], pagefind: pf([{ url: '/blog/x.html', meta: { title: 'X' }, excerpt: '圓型禿', sub_results: [] }]) });
  x.run('圓型禿'); await tick(); await tick(); await tick();
  assert.equal(x.S.matches[0].url, '/blog/x', 'the full text holds the words as typed');
});

test('pages that share only single characters or a shorter word are not results', async () => {
  const page = (url, title, excerpt) => ({ url, meta: { title }, excerpt, sub_results: [] });
  let x = setup({ exam: [], pagefind: pf([page('/blog/a.html', '必要的發炎', '<mark>必</mark>要時<mark>炎</mark>症<mark>緩</mark>解')]) });
  x.run('炎必緩'); await tick(); await tick(); await tick();
  assert.equal(x.S.matches.length, 0);
  assert.match(x.S.results.innerHTML, /找不到符合的內容/);
  x = setup({ exam: [], pagefind: pf([page('/blog/q.html', 'Q-switched laser', 'the <mark>q</mark> switched laser')]) });
  x.run('qqqzzz'); await tick(); await tick(); await tick();
  assert.equal(x.S.matches.length, 0);
  x = setup({ exam: [], pagefind: pf([page('/blog/b.html', '切片', '<mark>切片</mark>當天可以<mark>洗澡</mark>')]) });
  x.run('切片後可以洗澡嗎'); await tick(); await tick(); await tick();
  assert.equal(x.S.matches[0].url, '/blog/b');
  assert.match(x.S.results.innerHTML, /沒有完全符合的內容，以下可能相關/);
});

test('the sections shown under a page are the ones that answer the query', async () => {
  const section = (id, title, excerpt) => ({ url: '/blog/c.html#' + id, title, excerpt });
  const x = setup({ exam: [], pagefind: pf([{ url: '/blog/c.html', meta: { title: 'C' }, excerpt: '乾癬', sub_results: [
    section('one', '前言', '其他'), section('two', '其他', '其他'), section('three', '治療', '乾癬的藥'), section('four', '乾癬的照顧', '乾癬')] }]) });
  x.run('乾癬'); await tick(); await tick(); await tick();
  const html = x.S.results.innerHTML;
  assert.ok(html.indexOf('#four') > 0 && html.indexOf('#four') < html.indexOf('#three'));
  assert.doesNotMatch(html, /#one|#two/);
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

test('a Japanese page searches the Japanese exam index and labels its results in Japanese (D-30)', async () => {
  const x = setup({ lang: 'ja', exam: [[28, 'Psoriasis', [], ['乾癬'], '乾癬']] });
  x.run('乾癬');
  for (let i = 0; i < 4; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/ja/exam/fitz-28']));
  assert.match(x.S.results.innerHTML, /専門医試験ノート/);
  x.run('zzqqxx');
  for (let i = 0; i < 4; i += 1) await tick();
  assert.match(x.S.results.innerHTML, /一致する内容が見つかりません/);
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

test('everyday words, spacing and variant characters find the article that answers them', async () => {
  const A = (slug, title, search) => ({ title, url: '/blog/' + slug, search: norm(title + ' ' + (search || '')), meta: '' });
  const index = [A('dermatology-faq', '皮膚科 25 個最常見問題', '青春痘 圓形禿 酒糟 A 酸 口周炎'), A('acne-overview', '痘痘（痤瘡）完整介紹', 'acne'),
    A('alopecia-areata', '圓禿（鬼剃頭）完整衛教'), A('rosacea-myths', '玫瑰痤瘡 6 大迷思'), A('psoriasis-overview', '乾癬完整介紹'),
    A('perioral-dermatitis-guide', '口周皮膚炎完整介紹'), A('prurigo-nodularis', '結節性癢疹是什麼'), A('hidradenitis-suppurativa', '化膿性汗腺炎（HS）完整衛教'),
    A('nail-psoriasis-topical-intralesional', '指甲乾癬怎麼治')];
  const x = setup({ exam: [], index });
  for (const [q, slug] of [['青春痘', 'acne-overview'], ['口服a酸', 'acne-overview'], ['口服 A 酸', 'acne-overview'], ['圓形禿', 'alopecia-areata'],
    ['酒糟', 'rosacea-myths'], ['牛皮癬藥膏', 'psoriasis-overview'], ['口週皮膚炎會自己好嗎', 'perioral-dermatitis-guide'], ['結節性痒疹', 'prurigo-nodularis'],
    ['hs 是什麼', 'hidradenitis-suppurativa'], ['乾癬', 'psoriasis-overview'], ['指甲乾癬', 'nail-psoriasis-topical-intralesional']]) {
    x.run(norm(q));
    assert.equal((x.S.matches[0] || {}).url, '/blog/' + slug, q);
  }
  x.run('3 months');
  assert.equal(x.S.matches.length, 0, 'a short Latin word counts only as a whole word');
});

test('the home page and the article list are never results; the glossary comes after the articles', async () => {
  const x = setup({ exam: [], pagefind: pf(['/blog/index.html', '/', '/glossary.html', '/blog/some-guide.html']
    .map(url => ({ url, meta: { title: url }, excerpt: '<mark>汗管瘤</mark>' }))) });
  x.run('汗管瘤');
  for (let i = 0; i < 6; i += 1) await tick();
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), JSON.stringify(['/blog/some-guide', '/glossary']));
});

test('a word that stands only in a later section of the page still finds it, with that section quoted', async () => {
  const x = setup({ exam: [], pagefind: pf([{ url: '/blog/z.html', meta: { title: 'Z' }, excerpt: '疹子好了為什麼還在痛', sub_results: [
    { url: '/blog/z.html#a', title: '症狀', excerpt: '疹子通常只在單側' },
    { url: '/blog/z.html#b', title: '疫苗', excerpt: '疫苗<mark>帶狀甲乙</mark>打兩劑' }] }]) });
  x.run('帶狀甲乙'); await tick(); await tick(); await tick();
  assert.match(x.S.results.innerHTML, /href="\/blog\/z(?:\.html)?"/);
  assert.match(x.S.results.innerHTML, /打兩劑/);
  assert.doesNotMatch(x.S.results.innerHTML, /以下可能相關/);
});

test('a page that holds the whole query answers it, also when only the character-split retry found it', async () => {
  const page = { url: '/blog/y.html', meta: { title: 'Y' }, excerpt: '別的段落', sub_results: [{ url: '/blog/y.html#a', title: 'A', excerpt: '又稱圓型禿' }] };
  const x = setup({ exam: [], index: [{ title: '圓禿', url: '/blog/alopecia-areata', search: '圓禿' }],
    pagefind: { search: async q => ({ results: q === '圓型禿' ? [] : [{ id: 'r', data: async () => ({ ...page }) }] }) } });
  x.run('圓型禿'); for (let i = 0; i < 6; i++) await tick();
  assert.equal(x.S.matches[0].url, '/blog/y');
  assert.doesNotMatch(x.S.results.innerHTML, /沒有找到|以下可能相關/);
});

test('everyday names lead to their article', async () => {
  for (const [query, slug] of [['飛蛇', 'herpes-zoster-overview'], ['生蛇', 'herpes-zoster-overview'], ['欣剋疹', 'herpes-zoster-overview'],
    ['切片後可以洗澡嗎', 'skin-biopsy-excision'], ['切片前要注意什麼', 'skin-biopsy-excision'], ['落健', 'hairloss-myths']]) {
    const x = setup({ exam: [], index: [{ title: 'T', url: '/blog/' + slug, search: 't' }], pagefind: pf([]) });
    x.run(query); await tick(); await tick(); await tick();
    assert.equal(x.S.matches[0].url, '/blog/' + slug, query);
    assert.doesNotMatch(x.S.results.innerHTML, /以下可能相關/, query);
  }
});

test('a Simplified or spaced-out query finds the Traditional article', async () => {
  const index = [['psoriasis-overview', '乾癬完整介紹'], ['urticaria-overview', '蕁麻疹完整介紹'], ['hairloss-myths', '落髮 7 大迷思'], ['acne-overview', '痘痘完整介紹']]
    .map(([slug, title]) => ({ slug, title, url: '/blog/' + slug, search: title.toLowerCase(), meta: '' }));
  for (const [query, slug] of [['银屑病怎么办', 'psoriasis-overview'], ['干癣', 'psoriasis-overview'], ['荨麻疹', 'urticaria-overview'], ['掉头发', 'hairloss-myths'], ['青 春 痘', 'acne-overview']]) {
    const x = setup({ index });
    x.run(query); await tick(); await tick();
    assert.match(x.S.results.innerHTML, new RegExp('^<div class="dn-sg">[^]*?href="/blog/' + slug + '"'), query);
  }
  // Japanese shares many Simplified forms: its queries are not converted.
  const ja = setup({ lang: 'ja', index, pagefind: { search: async q => { ja.asked = ja.asked || q; return { results: [] }; } } });
  ja.run('学会'); await tick(); assert.equal(ja.asked, '学会');
});

test('制 stays in 抑制劑 and becomes 製 in 生物製劑', async () => {
  for (const [query, asked] of [['jak 抑制剂', 'jak 抑制劑'], ['抑制剂', '抑制劑'], ['生物制剂', '生物製劑'], ['制剂', '製劑']]) {
    const x = setup({ exam: [], pagefind: { search: async q => { x.asked = x.asked || q; return { results: [] }; } } });
    x.run(query); await tick();
    assert.equal(x.asked, asked);
    assert.equal(x.DN.traditionalQuery(query), asked);
  }
});

test('Chinese and Latin words of one query also match apart', () => {
  const x = setup({ exam: [], index: [{ title: '臨床量表計算器', url: '/tools', search: 'tools 量表 計算 scorad pasi dlqi', meta: '' },
    { title: '其他', url: '/blog/other', search: 'a 口服 酸痛 其他', meta: '' }, { title: '病毒疣', url: '/blog/warts', search: '病毒疣 皮膚 plantar wart', meta: '' }] });
  x.run('量表 pasi');
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), '["/tools"]');
  x.run('疣 plantar');
  assert.equal(JSON.stringify(x.S.matches.map(m => m.url)), '["/blog/warts"]', 'one Chinese character is a word');
  x.run('口服 a 酸');
  assert.equal(x.S.matches.length, 0, 'a single letter does not match by itself');
});

test('the article finder scores a query with repeated spaces like the header search', () => {
  const { DN } = setup();
  DN.normalizeSearchText = v => String(v || '').normalize('NFKC').toLowerCase().trim(); // blog-hub.js keeps the spaces
  const slug = 'nail-psoriasis-topical-intralesional';
  assert.equal(DN.articleWordScore(slug, 'nail  psoriasis'), DN.articleWordScore(slug, 'nail psoriasis'));
  assert.ok(DN.articleWordScore(slug, 'nail  psoriasis') > DN.articleWordScore('psoriasis-overview', 'nail  psoriasis'));
});

test('no character of the Traditional pages is converted as Simplified', () => {
  // A new article may use a character of the table (松香, 都卜勒): take it out of HANS and HANT.
  const [hans, hant] = ['HANS', 'HANT'].map(name => source.match(new RegExp('var ' + name + " = '([^']+)'"))[1]);
  assert.equal(hans.length, hant.length);
  const used = {};
  for (const dir of ['blog', 'exam']) for (const name of fs.readdirSync(dir).filter(file => file.endsWith('.html'))) {
    const text = fs.readFileSync(dir + '/' + name, 'utf8').replace(/<(script|style|select)\b[^]*?<\/\1>|<a\b[^>]*hreflang[^>]*>[^<]*|<[^>]+>/g, ' ');
    for (const char of text) if (char >= '\u3400' && hans.includes(char)) used[char] = name;
  }
  assert.deepEqual(used, {});
});

// D-38: everyday symptom words. Published articles come from the shared catalog.
function catalog() {
  const shared = fs.readFileSync('blog/blog-shared.js', 'utf8');
  const start = shared.indexOf('DN.ARTICLES = ['), list = shared.slice(start + 'DN.ARTICLES = '.length, shared.indexOf('\n  ];', start) + 4);
  return vm.runInNewContext('(' + list + ')').filter(a => !a.unpublished);
}
function table(name) {
  const body = source.slice(source.indexOf('var ' + name + ' = ['));
  return vm.runInNewContext('(' + body.slice(body.indexOf('['), body.indexOf('\n  ];') + 4) + ')');
}

test('every symptom leads to published articles, and no phrase is listed twice', () => {
  const slugs = new Set(catalog().map(a => a.slug)), seen = new Set();
  // The FAQ and the clinical versions are outside the shared catalog but are pages of their own.
  const page = slug => slugs.has(slug) || fs.existsSync(`blog/${slug}.html`) && !/noindex/.test(fs.readFileSync(`blog/${slug}.html`, 'utf8').slice(0, 3000));
  for (const [phrases, targets] of [...table('SYMPTOMS'), ...table('UNCOVERED')]) {
    for (const slug of targets.split(',').filter(Boolean)) assert.ok(page(slug), slug);
    for (const w of phrases.split(',')) { assert.ok(!seen.has(w), w); seen.add(w); }
  }
});

test('a complaint called uncovered has no published article about it', () => {
  const titles = catalog().map(a => a.title).join('|');
  for (const [phrases] of table('UNCOVERED')) for (const w of phrases.split(',')) if (/[\u3400-\u9fff]/.test(w)) assert.ok(!titles.includes(w), w);
});

test('a symptom in everyday words finds its article first and says it is no diagnosis', () => {
  const { DN } = setup();
  DN.normalizeSearchText = norm;
  const first = q => catalog().map(a => [DN.articleWordScore(a.slug, q), a.slug]).filter(r => r[0] > 0).sort((a, b) => b[0] - a[0]).map(r => r[1])[0];
  for (const [q, slug] of [['臉紅', 'rosacea-myths'], ['臉很紅怎麼辦', 'rosacea-myths'], ['腳癢', 'tinea-myths'], ['腳一直好癢', 'tinea-myths'],
    ['脚痒', 'tinea-myths'], ['手脫皮', 'hand-eczema-overview'], ['長水泡', 'herpes-zoster-overview'], ['黑痣', 'skin-biopsy-excision'],
    ['小孩起疹子', 'atopic-dermatitis-overview'], ['指甲有黑線', 'skin-biopsy-excision'], ['掉一塊頭髮', 'alopecia-areata'], ['itchy feet', 'tinea-myths'],
    ['腋下長膿包', 'hidradenitis-suppurativa'], ['癢', 'urticaria-overview'], ['頭皮屑', 'psoriasis-overview']]) assert.equal(first(q), slug, q);
  assert.match(DN.searchNote('腳癢'), /不能代替看診/);
  for (const q of ['蚊子咬', '頭皮屑', '疥瘡']) assert.match(DN.searchNote(q), /還沒有專門談/, q);
  // Names of diseases, drugs and exam terms are no complaint.
  for (const q of ['異位性濕疹', '乾癬', '過敏性休克', '染髮過敏', '杜避炎']) assert.equal(DN.searchNote(q), '', q);
  // A disease the reader names still comes before the symptom beside it.
  assert.equal(first('乾癬 皮膚癢'), 'psoriasis-overview');
});

test('a disease named in English is no symptom', () => {
  const { DN } = setup();
  DN.normalizeSearchText = norm;
  for (const q of ['hand eczema', 'acne scar']) assert.equal(DN.searchNote(q), '', q);
  for (const q of ['eczema', 'itchy feet']) assert.notEqual(DN.searchNote(q), '', q);
  // No phrase of the two tables is hidden by a name of the same words.
  for (const [phrases] of [...table('SYMPTOMS'), ...table('UNCOVERED')]) for (const w of phrases.split(',')) assert.notEqual(DN.searchNote(w), '', w);
});

test('the Simplified pages know the same symptoms and disease names', () => {
  const { DN, window } = setup();
  const document = { documentElement: {}, dispatchEvent() {} };
  const context = { window, document, CustomEvent: class {} };
  vm.runInNewContext(fs.readFileSync('assets/hans/hans.bundle.js', 'utf8'), context);
  DN.normalizeSearchText = norm;
  DN.isHansMirror = () => true;
  for (const q of ['脸很红怎么办', '脚痒怎么办', '为什么脸红', '脸有点红', '脚有点痒', '脸一直好红', '皮肤好干', '脸红吗', '长水泡']) assert.match(DN.searchNote(q), /只供参考/, q);
  for (const q of ['蚊子咬', '头皮屑']) assert.match(DN.searchNote(q), /还没有专门谈/, q);
  for (const q of ['染发过敏', '手部湿疹', '手湿疹', '异位性湿疹', '银屑病', 'hand eczema']) assert.equal(DN.searchNote(q), '', q);
  assert.equal(DN.articleWordScore('urticaria-overview', '染发过敏'), 0);
});

test('the header search shows the note above the results, also when nothing is found', () => {
  const x = setup({ exam: [] });
  x.run('蚊子咬');
  assert.match(x.S.results.innerHTML, /dn-sn">站上還沒有專門談.*找不到符合的內容/s);
  x.run('乾癬');
  assert.doesNotMatch(x.S.results.innerHTML, /dn-sn/);
});
