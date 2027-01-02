// 中國醫便民工具（/cmuh，DECISIONS D-36）。頁面內容是照院方格式編的，人名與數字都是假的。
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { createServer } from 'node:http';
import zlib, { inflateRawSync } from 'node:zlib';
import test from 'node:test';
import vm from 'node:vm';
import { GET, codeOf, parseDoctor, parseLight, partNow, roomOf } from './api/cmuh.js';

const read = (f) => readFileSync(new URL(f, import.meta.url), 'utf8');
const json = (f) => JSON.parse(read(`./assets/cmuh/${f}.json`));
const slot = (day, part, body, attrs = '') => `<td><div class="visitDate"><input type="radio" value="${day}#${part}#x" ${attrs}>${body}</td>`;
const doctorPage = (slots) => `<b>請點選&nbsp; 王小明<span class="c"> (D12345)</span></b><table>${slots}</table>`;
const lightPage = (rows, more = '') => `日期：115/12/24&nbsp;晚上 診間：A102診 醫師：王小明 〈應診時間：1800~2100〉 診間目前燈號：3 ${more}
<table><tr><td>看診號</td><td>狀態</td></tr>${rows.map(([n, s]) => `<tr><td>${n}</td><td>${s}</td></tr>`).join('')}</table>`;

// 院方頁面是 big5，Node 沒有 big5 編碼器，用解碼表反查。
const BIG5 = new Map();
for (let a = 0xa1; a < 0xfa; a += 1) {
  for (let b = 0x40; b < 0xff; b += 1) {
    const c = new TextDecoder('big5').decode(Uint8Array.of(a, b));
    if (c.length === 1 && !BIG5.has(c)) BIG5.set(c, [a, b]);
  }
}
const big5 = (s) => Uint8Array.from([...s].flatMap((c) => (c < '\x80' ? [c.charCodeAt(0)] : BIG5.get(c))));

test('codes and rooms are validated', () => {
  assert.equal(codeOf(' d12345 '), 'D12345');
  assert.equal(codeOf('100123'), '100123');
  for (const bad of ['', '123', 'D1234567', "D123'--", '../1234', null]) assert.equal(codeOf(bad), '');
  assert.equal(roomOf('a102'), 'A102');
  for (const bad of ['', '12345', 'A 1', '1&x=2', null]) assert.equal(roomOf(bad), '');
});

test('a doctor page gives date, session, room, count and state', () => {
  const v = parseDoctor(doctorPage(slot('1151228', 2, '(A101診) 已掛號：72 人') + slot('1151229', 3, '(A102診) 額滿', 'disabled') + slot('1151230', 1, '(669診) 自費 休診')));
  assert.equal(v.id, 'D12345');
  assert.equal(v.name, '王小明');
  assert.deepEqual(v.slots[0], { d: '2026-12-28', slot: 2, room: 'A101', n: 72, say: '', self: false, shut: false });
  assert.deepEqual([v.slots[1].say, v.slots[1].n, v.slots[1].shut], ['額滿', null, true]);
  assert.deepEqual([v.slots[2].say, v.slots[2].self], ['休診', true]);
  assert.equal(parseDoctor('<p>查無資料</p>'), null);
});

test('a clinic light page gives numbers and states only', () => {
  const v = parseLight(lightPage([[1, '完成'], [3, '未看診(已報到)'], [4, '保留'], [5, '未看診']]), 3);
  assert.deepEqual(v.rows, [[1, 'd'], [3, 'w'], [4, 'w'], [5, 'a']]);
  assert.deepEqual([v.light, v.part, v.from, v.closed, v.off], [3, '晚上', '1800', false, false]);
  assert.equal(parseLight(lightPage([[1, '完成']], '(已關診)'), 3).closed, true);
  assert.equal(parseLight('查無此診間的資料', 3), null);
});

test('the session follows Taiwan time', () => {
  const at = (h, m) => partNow(Date.UTC(2026, 11, 24, h - 8, m));
  assert.deepEqual([at(9, 0), at(12, 59), at(13, 0), at(17, 29), at(17, 30), at(21, 0)], [1, 1, 2, 2, 3, 3]);
});

test('the endpoint refuses other sites and bad input, shares answers, and reports a silent hospital', async (t) => {
  const asked = [];
  let reply = async () => new Response(big5(doctorPage(slot('1151228', 2, '(A101診) 已掛號：5 人'))));
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    asked.push(String(url));
    assert.equal(options.redirect, 'error');
    return reply();
  });
  const ask = (q, headers = {}) => GET(new Request(`https://x.test/api/cmuh?${q}`, { headers }));
  assert.equal((await ask('doctor=D12345', { 'sec-fetch-site': 'cross-site' })).status, 403);
  assert.equal((await ask('doctor=x')).status, 400);
  assert.equal((await ask('')).status, 400);
  assert.equal(asked.length, 0);
  const [a, b] = await Promise.all([ask('doctor=D12345'), ask('doctor=d12345')]);
  assert.equal((await a.json()).name, '王小明');
  assert.match(b.headers.get('cache-control'), /s-maxage=300/);
  assert.deepEqual(asked, ['https://cmuh-relay-622681709972.asia-east1.run.app/reg52.cgi?DocNo=D12345']);
  reply = async () => { throw new Error('down'); };
  const busy = await ask('room=102');
  assert.deepEqual([busy.status, await busy.json(), busy.headers.get('cache-control')], [503, { error: 'busy' }, 'no-store']);
});

test('a slow lookup is shared until it is answered, and an oversized answer is dropped', async (t) => {
  // 另外載入一份，排隊時間才不會受前一個測試的真實時鐘影響
  const { GET } = await import('./api/cmuh.js?fresh');
  t.mock.timers.enable({ apis: ['Date'], now: Date.UTC(2026, 11, 24, 2) });
  let asked = 0, finish;
  t.mock.method(globalThis, 'fetch', () => { asked += 1; return new Promise((done) => { finish = done; }); });
  const ask = (q) => GET(new Request(`https://x.test/api/cmuh?${q}`));
  const settle = () => new Promise((done) => setTimeout(done, 300));
  const first = ask('room=201');
  await settle();
  t.mock.timers.tick(60e3);                      // 超過保存時間，但還沒查到
  const second = ask('room=201');
  finish(new Response(big5(lightPage([[1, '完成']]))));
  assert.deepEqual([(await first).status, (await second).status, asked], [200, 200, 1]);
  assert.equal((await ask('room=201')).status, 200);
  assert.equal(asked, 1);                        // 保存時間從查到的那一刻算起

  let sent = 0;
  const endless = new ReadableStream({ pull(c) { sent += 1; c.enqueue(new Uint8Array(500e3)); } });
  const big = ask('room=202');
  await settle();
  finish(new Response(endless));
  assert.equal((await big).status, 503);
  assert.ok(sent < 10, 'reading stops at the limit');
});

test('the relay in Taiwan passes on the public pages only, unchanged, and bounds its queue', async (t) => {
  const code = read('./_cmuh_relay.yaml').replace(/\r/g, '').split('            - |\n')[1].replace(/^ {14}/gm, '');
  const asked = [], body = big5(lightPage([[1, '完成']]));
  let reply = async () => new Response(body), server;
  const http = { createServer: (handler) => (server = createServer(handler)) };
  vm.runInNewContext(code, {
    require: (name) => (name === 'http' ? http : zlib), process: { env: { PORT: 0 } }, Buffer, AbortSignal, setTimeout,
    fetch: async (url, options) => { asked.push(url); assert.equal(options.redirect, 'error'); return reply(); },
  });
  t.after(() => { server.closeAllConnections(); server.close(); });
  if (!server.listening) await new Promise((done) => server.once('listening', done));
  const ask = (path, options) => fetch(`http://127.0.0.1:${server.address().port}${path}`, options);
  const bad = ['/', '/reg22.cgi?DocNo=D12345', '/reg52.cgi?DocNo=D12345&x=1', '/reg64.cgi?CliRoom=102&TimeCode=4', '/reg52.cgi?DocNo=../a'];
  const since = Date.now();
  assert.deepEqual(await Promise.all(bad.map(async (path) => (await ask(path)).status)), bad.map(() => 404));
  assert.ok(Date.now() - since > 900, 'a refused request is slow, so a flood stays cheap');
  assert.equal((await ask('/reg64.cgi?CliRoom=102&TimeCode=1', { method: 'POST' })).status, 404);
  assert.equal(asked.length, 0);
  const good = await ask('/reg64.cgi?CliRoom=102&TimeCode=1');
  assert.equal(good.headers.get('content-encoding'), 'gzip');
  const plain = await ask('/reg64.cgi?CliRoom=102&TimeCode=1', { headers: { 'accept-encoding': 'identity' } });
  assert.deepEqual([plain.headers.get('content-encoding'), (await plain.arrayBuffer()).byteLength], [null, body.length]);
  assert.deepEqual([good.status, Buffer.from(await good.arrayBuffer()).equals(Buffer.from(body))], [200, true]);
  assert.equal(asked.pop(), asked[0]);
  assert.deepEqual(asked, ['https://appointment.cmuh.org.tw/cgi-bin/reg64.cgi?CliRoom=102&TimeCode=1']);
  reply = async () => { throw new Error('down'); };
  assert.equal((await ask('/reg51.cgi?DocNo=12345')).status, 502);
  let open;
  const wall = new Promise((done) => { open = done; });
  reply = async () => { await wall; return new Response(body); };
  const many = Array.from({ length: 9 }, (_, i) => ask(`/reg64.cgi?CliRoom=${i + 1}&TimeCode=1`));
  assert.equal((await Promise.race(many)).status, 503);        // 第九件不排隊
  open();
  assert.equal((await Promise.all(many)).filter((r) => r.status === 200).length, 8);
});

// 頁面程式裡不碰畫面的那一段：時刻表、位置、診斷碼。
function pure() {
  const js = read('./assets/cmuh/app.js');
  const part = js.slice(js.indexOf('const store='), js.indexOf('/* ---------- 醫師、診次、燈號'));
  const files = { base: json('base'), dx: json('dx') };
  const box = {
    document: { currentScript: { src: 'https://x.test/a.js' } }, URL, localStorage: {},
    fetch: async (u) => ({ json: async () => files[u.match(/(\w+)\.json/)[1]] }),
  };
  vm.createContext(box);
  return vm.runInContext(`${part};D=undefined;({load:async v=>{D=v;await needDx()},findDx,nextBuses,openTo})`, box);
}

test('an encounter code is explained, never replaced by the initial encounter', async () => {
  const page = pure();
  await page.load(json('base'));
  const [found] = page.findDx('S52.501K');
  assert.deepEqual([found.c, found.note], ['S52.501', 'K，後續就診']);
  assert.doesNotMatch(found.z + found.e, /初期|initial/);
  assert.equal(page.findDx('S00.01XS')[0].note, 'S，後遺症');
  assert.equal(page.findDx('S52.501A')[0].c, 'S52.501A');
  assert.equal(page.findDx('S52.501Z').length, 0);           // 沒有這個代碼
  assert.equal(page.findDx('S00.01XK').length, 0);
});

test('staff buses are neither the next nor the last departure', async () => {
  const page = pure(), base = json('base');
  await page.load(base);
  const staffed = base.lines.flatMap((l) => [l.there, l.back]).filter((w) => w.staff.length);
  assert.ok(staffed.length > 0);
  for (const w of staffed) {
    for (const day of [0, 1, 6]) assert.ok(page.openTo(w, day).every((x) => !w.staff.includes(x)));
    assert.ok(page.nextBuses(w, new Date(2026, 11, 28, 5), 60).every((b) => !w.staff.includes(b.x)));
  }
  assert.match(read('./assets/cmuh/app.js'), /openTo\(x,n\.getDay\(\)\)\.at\(-1\)/);
});

test('data files are complete and carry no patient or timetable notes', () => {
  const { groups, doctors } = json('doctors'), base = json('base'), dx = json('dx');
  const departments = new Set(groups.flatMap((g) => g[1]));
  assert.ok(doctors.length > 600 && departments.size > 40);
  for (const d of doctors) {
    assert.deepEqual(Object.keys(d), ['id', 'name', 'dep']);
    assert.equal(codeOf(d.id), d.id);
    assert.ok(d.dep.split('、').some((x) => departments.has(x)), `${d.id} has no listed department`);
  }
  assert.equal(new Set(doctors.map((d) => d.id)).size, doctors.length);
  assert.ok(base.lines.length >= 8 && base.places.length > 200 && dx.dx.length > 30000);
  assert.ok(base.lines.flatMap(l => [l.there, l.back]).every(w => w.ride > 0 || Object.keys(w.later).length > 0));  // where the bus roughly is
  const codes = new Set([...dx.dx, ...dx.heads].map((x) => x[0]));
  for (const c of [...dx.common, ...base.alias.map((x) => x[1])]) assert.ok(codes.has(c), `${c} is not in the code book`);
});

test('every Traditional Chinese menu links the section after the exam area, translated menus never do', () => {
  const pages = (dir) => readdirSync(new URL(`./${dir}`, import.meta.url)).filter((f) => f.endsWith('.html')).map((f) => dir + f);
  const menu = (f) => read('./' + f).match(/<nav[^>]*class="dn-nav"[\s\S]*?<\/nav>/)?.[0];
  const linked = /href="(?:\/zh-hans)?\/exam"[^>]*>[^<]*<\/a><a href="\/cmuh" class="dn-nav-link"/;
  let seen = 0;
  for (const f of ['', 'blog/', 'exam/', 'zh-hans/', 'zh-hans/blog/', 'zh-hans/exam/'].flatMap(pages)) {
    const nav = menu(f);
    if (nav) { seen += 1; assert.match(nav, linked, f); assert.equal(nav.split('href="/cmuh"').length, 2, `${f}: one link`); }
  }
  assert.ok(seen > 600, `only ${seen} menus found`);
  assert.ok(read('./admin.html').includes('/cmuh'), 'new articles get the menu from admin.html');
  for (const lang of ['en/', 'ko/', 'ja/'])
    for (const f of ['', 'blog/', 'exam/'].flatMap((d) => pages(lang + d))) assert.doesNotMatch(read('./' + f), /href="\/(?:\w+\/)?cmuh"/, f);
});

test('the program download holds one plain first-run file', () => {
  const zip = readFileSync(new URL('./assets/cmuh/setup.zip', import.meta.url));
  assert.equal(zip.readUInt32LE(0), 0x04034b50);
  assert.equal(zip.readUInt16LE(zip.length - 12), 1);                    // one file, nothing after the directory
  assert.equal(zip.readUInt32LE(zip.length - 22), 0x06054b50);
  const name = zip.readUInt16LE(26), start = 30 + name + zip.readUInt16LE(28);
  assert.equal(zip.subarray(30, 30 + name).toString('utf8'), '第一次執行先點我.bat');
  const text = inflateRawSync(zip.subarray(start, start + zip.readUInt32LE(18))).toString('latin1');
  assert.match(text, /^@echo off\r\n/i);
  assert.match(text, /^[\t\r\n -~]+$/);
  for (const [, host] of text.matchAll(/https?:\/\/([^/'"\s]+)/g)) assert.match(host, /^(raw\.githubusercontent\.com|github\.com|api\.github\.com)$/);
  assert.match(read('./assets/cmuh/app.js'), /href="\$\{SETUP\}" download="[^"]+\.zip"/);
});

test('the page and its script keep the limits of D-36', () => {
  const page = read('./cmuh.html'), js = read('./assets/cmuh/app.js');
  new vm.Script(js);
  // 樣式、程式、資料長期快取，內容一改網址就要跟著改（_normalize_css_links.py）。
  const hash = createHash('sha256');
  for (const f of readdirSync(new URL('./assets/cmuh/', import.meta.url)).sort()) hash.update(Buffer.from(`${f}\0${readFileSync(new URL(`./assets/cmuh/${f}`, import.meta.url), 'latin1').replaceAll('\r\n', '\n')}`, 'latin1'));
  const version = hash.digest('hex').slice(0, 12);
  for (const f of ['app.css', 'app.js']) assert.ok(page.includes(`/assets/cmuh/${f}?v=${version}"`), 'run python _normalize_css_links.py');
  assert.doesNotMatch(page, /ad-slot|article-ad\.js|worksFor|affiliation/);
  assert.doesNotMatch(js, /sendBeacon|gtag|document\.cookie/);
  const hosts = new Set([...js.matchAll(/https:\/\/([a-z0-9.-]+)/g)].map((m) => m[1]));
  for (const h of hosts) assert.match(h, /(^|\.)cmuh\.(org|cmu\.edu)\.tw$/, `unexpected link to ${h}`);
});

test('text on the page keeps to one scale', () => {
  const used = new Set([...read('./assets/cmuh/app.css').matchAll(/font-size:([^;}]+)/g)].map((m) => m[1]));
  assert.deepEqual([...used].sort((a, b) => parseFloat(a) - parseFloat(b)), [12, 13, 14, 15, 16, 18, 20, 24, 32, 44, 72, 96].map((n) => `${n}px`));
});

test('the time to a number counts the people in front once', () => {
  const js = read('./assets/cmuh/app.js').split('\n');
  const { paceNow, eachNow, before } = vm.runInNewContext(`${['paceNow', 'eachNow', 'before'].map((f) => js.find((x) => x.startsWith(`function ${f}(`))).join('\n')};({paceNow,eachNow,before})`);
  const min = 6e4;
  const rows = (s) => [...s].map((x, i) => [i + 1, x]);
  // 看完三位、4 號在看、5 和 6 號報到、7 號還沒來
  const v = { light: 4, closed: false, at: 30 * min, rows: rows('dddwwwaw') };
  assert.equal(paceNow(v, 1), Math.min(15, (42 + (30 * min - 1) / min) / 9));
  assert.equal(before(v, 5), 1);                               // 只有正在看的那位
  assert.equal(before(v, 8), 3.1);                             // 自己到了：還沒報到的只算一成
  assert.equal(before({ ...v, rows: rows('dddwwwaa') }, 8), 3.5); // 自己也還沒到：算一半
  // 燈號已經到 6，正在看的其實是過號的 2 號：只算一次
  assert.equal(before({ light: 6, rows: rows('dwdddaww') }, 7), 1);
  // 三位過號：一位在裡面，另外兩位每兩號插一位
  assert.equal(before({ light: 6, rows: rows('wwwddaw') }, 7), 1);
  assert.equal(before({ light: 6, rows: rows('wwwddawww') }, 9), 4);
  // 燈號後面先看完的，不當成看得快
  assert.equal(paceNow({ light: 2, closed: false, at: 60 * min, rows: rows('dwddddd') }, 0), null);
  assert.equal(paceNow({ light: 2, closed: false, at: 60 * min + 1, rows: rows('dwddddd') }, 1), 102 / 7);
  assert.equal(paceNow({ ...v, at: 4 * min }, 1), null);       // 剛開診不估
  assert.ok(paceNow({ ...v, at: 6 * min }, 1) > 0);
  // 看完現場的人：看完的全部算，打 85 折；不能估的時候一起不估
  assert.equal(eachNow({ light: 2, closed: false, at: 60 * min + 1, rows: rows('dwddddd') }, 1), .85 * (102 / 12));
  for (const no of [{ at: 4 * min }, { light: 0 }, { closed: true }]) assert.equal(eachNow({ ...v, ...no }, 1), null);
  assert.equal(paceNow({ ...v, light: 0 }, 1), null);
  assert.equal(paceNow({ ...v, closed: true }, 1), null);
});
