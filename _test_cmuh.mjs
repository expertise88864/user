// 中國醫院區服務（/cmuh，DECISIONS D-36）。頁面內容是照院方格式編的，人名與數字都是假的。
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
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
  assert.deepEqual(asked, ['https://appointment.cmuh.org.tw/cgi-bin/reg52.cgi?DocNo=D12345']);
  reply = async () => { throw new Error('down'); };
  const busy = await ask('room=102');
  assert.deepEqual([busy.status, await busy.json(), busy.headers.get('cache-control')], [503, { error: 'busy' }, 'no-store']);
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

test('the page and its script keep the limits of D-36', () => {
  const page = read('./cmuh.html'), js = read('./assets/cmuh/app.js');
  new vm.Script(js);
  // 樣式、程式、資料長期快取，內容一改網址就要跟著改（_normalize_css_links.py）。
  const hash = createHash('sha256');
  for (const f of readdirSync(new URL('./assets/cmuh/', import.meta.url)).sort()) hash.update(`${f}\0${read(`./assets/cmuh/${f}`).replaceAll('\r\n', '\n')}`);
  const version = hash.digest('hex').slice(0, 12);
  for (const f of ['app.css', 'app.js']) assert.ok(page.includes(`/assets/cmuh/${f}?v=${version}"`), 'run python _normalize_css_links.py');
  assert.doesNotMatch(page, /ad-slot|article-ad\.js|worksFor|affiliation/);
  assert.doesNotMatch(js, /sendBeacon|gtag|document\.cookie/);
  const hosts = new Set([...js.matchAll(/https:\/\/([a-z0-9.-]+)/g)].map((m) => m[1]));
  for (const h of hosts) assert.match(h, /(^|\.)cmuh\.(org|cmu\.edu)\.tw$/, `unexpected link to ${h}`);
});
