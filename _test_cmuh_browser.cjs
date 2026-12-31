// 中國醫便民工具（/cmuh，D-36）在瀏覽器裡的樣子：過期的門診人數、跨週、診斷碼的就診階段、診間格數。
// 頁面從硬碟讀，院方查詢（/api/cmuh）用編的資料回答；人名與數字都是假的。
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ORIGIN = 'https://cmuh-page.test';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
const SUNDAY = Date.UTC(2026, 11, 27, 15, 50);                    // 台灣時間 12/27（日）23:50
const slot = (d, n, say = '') => ({ d, slot: 1, room: '101', n, say, self: false, shut: Boolean(say) });
const SLOTS = [slot('2026-12-29', 12), slot('2026-12-30', 80, '額滿'), slot('2027-01-05', 7)];
const doctor = (at) => ({ id: 'D00001', name: '王小明', dep: '皮膚科', slots: SLOTS, at });

module.exports = async function checkHospitalServices(browser) {
  const csp = JSON.parse(fs.readFileSync('vercel.json', 'utf8')).headers.find(entry => entry.source === '/(.*)')
    .headers.find(header => header.key === 'Content-Security-Policy').value;

  async function visit(hash, saved, answer, check, time = SUNDAY) {
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block', timezoneId: 'America/New_York' });
    try {
      const asked = [];
      await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();
        if (url.pathname === '/api/cmuh') {
          asked.push(url.search);
          const body = await answer(url.searchParams);
          return route.fulfill({ status: body.error ? 503 : 200, contentType: 'application/json', body: JSON.stringify(body) });
        }
        const file = path.join(process.cwd(), path.extname(url.pathname) ? url.pathname : url.pathname + '.html');
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: '' });
        return route.fulfill({ contentType: TYPES[path.extname(file)] || 'application/octet-stream', headers: { 'Content-Security-Policy': csp }, body: fs.readFileSync(file) });
      });
      const page = await context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.clock.install({ time });
      await page.addInitScript(items => {
        if (localStorage.getItem('cmuh.test')) return;
        localStorage.setItem('cmuh.test', '1');
        for (const [key, value] of Object.entries(items)) localStorage.setItem('cmuh.' + key, JSON.stringify(value));
      }, saved);
      await page.goto(ORIGIN + '/cmuh' + hash);
      await page.locator('#view[data-page]').waitFor();
      await check(page, asked);
      assert.deepEqual(errors, [], hash);
    } finally { await context.close(); }
  }
  const down = () => ({ error: 'busy' });

  // 三天前存下來的門診，院方又沒有回應：不能說哪一診可以掛。
  const old = { docs: ['D00001'], live: { D00001: doctor(SUNDAY - 3 * 864e5) } };
  await visit('#doctor', old, down, async page => {
    const card = page.locator('.doc');
    await card.locator('.rt', { hasText: '院方沒有回應' }).waitFor();
    const text = await card.innerText();
    assert.doesNotMatch(text, /節可掛|都滿了|最快可以掛|額滿|即時/);
    assert.deepEqual([await card.locator('.btn', { hasText: /^掛號$/ }).count(), await card.locator('.btn', { hasText: '看院方' }).count()], [0, 1]);
    assert.deepEqual([await card.locator('.cal button').count(), await card.locator('.cal .q').count()], [3, 3]);
    assert.doesNotMatch(await card.locator('.cal button').first().getAttribute('aria-label'), /可掛|人/);
  });
  await visit('', old, down, async page => {
    await page.locator('#t1 a', { hasText: '到院方網頁看門診' }).waitFor();
  });

  // 剛查到的門診，一直開到星期一：月曆從今天（星期日從隔天）開始，選的日期和焦點都留著。
  await visit('#doctor', { docs: ['D00001'], live: { D00001: doctor(SUNDAY) } }, () => doctor(SUNDAY), async page => {
    const card = page.locator('.doc'), list = card.locator('.wg'), days = card.locator('.cal button');
    assert.match(await card.innerText(), /最快可以掛\s*12\/29 週二上午/);
    assert.match(await list.innerText(), /12\/29 週二\s*1 節可掛[\s\S]*上午[\s\S]*12/);
    assert.deepEqual(await days.evaluateAll(all => all.map(day => day.innerText.replace(/\s+/g, ' '))), ['29 12 人', '30 額滿', '5 7 人']);
    assert.match(await card.locator('.cal .c').first().innerText(), /^12\/28$/);
    await days.nth(1).click();
    await page.clock.runFor(12 * 60e3);
    assert.match(await list.innerText(), /12\/30 週三\s*這天掛不到[\s\S]*額滿/);
    assert.match(await card.locator('.cal .now').innerText(), /^12\/28$/);
    assert.deepEqual(await page.evaluate(() => [document.activeElement.innerText.replace(/\s+/g, ' '), document.activeElement.getAttribute('aria-pressed')]), ['30 額滿', 'true']);
    // 「再看後面的日期」多四週；「最快可以掛」回到那一天。
    const before = await card.locator('.cal .c').count();
    await card.locator('.wide').click();
    assert.equal(await card.locator('.cal .c').count(), before + 24);
    assert.equal(await page.evaluate(() => document.activeElement.className), 'wide');
    await card.locator('.near').click();
    assert.match(await list.innerText(), /12\/29 週二/);
  });

  // 只有很後面才掛得到：月曆自己拉長，星期日有門診時多一欄。
  const later = { ...doctor(SUNDAY), slots: [slot('2026-12-30', 80, '額滿'), slot('2027-02-14', 3)] };
  await visit('#doctor', { docs: ['D00001'], live: { D00001: later } }, query => query.has('room') ? down() : later, async page => {
    assert.match(await page.locator('.doc .wg').innerText(), /2\/14 週日/);
    assert.equal(await page.locator('.doc .cal.seven').count(), 1);
    assert.equal(await page.locator('.doc .wide').count(), 0);
  });

  // 三天前存的資料裡，只有很後面那一診可以掛：不拿舊的狀態選日期，停在最近的一診，月曆也不拉長。
  await visit('#doctor', { docs: ['D00001'], live: { D00001: { ...later, at: SUNDAY - 3 * 864e5 } } }, down, async page => {
    const card = page.locator('.doc');
    await card.locator('.rt', { hasText: '院方沒有回應' }).waitFor();
    assert.match(await card.locator('.wg').innerText(), /12\/30 週三/);
    assert.equal(await card.locator('.wide').count(), 1);
  });

  // 星期日早上，今天就有門診：月曆從這一週開始，點了別天還回得來。
  const morningSunday = Date.UTC(2026, 11, 27, 0, 30), sunday = { ...doctor(morningSunday), slots: [slot('2026-12-27', 5), ...SLOTS] };
  await visit('#doctor', { docs: ['D00001'], live: { D00001: sunday } }, query => query.has('room') ? down() : sunday, async page => {
    const today = page.locator('.doc .cal .now');
    assert.match(await today.innerText(), /^12\/27\s*5 人$/);
    assert.equal(await today.getAttribute('aria-pressed'), 'true');
    await page.locator('.doc .cal button').nth(1).click();
    assert.match(await page.locator('.doc .wg').innerText(), /12\/29 週二/);
    await today.click();
    assert.match(await page.locator('.doc .wg').innerText(), /12\/27 週日/);
  }, morningSunday);

  // 星期一 11:55 還能掛的上午診，過了中午就不列，改選下一個可以掛的日子；焦點也跟過去。
  const noon = Date.UTC(2026, 11, 28, 3, 55), morning = { ...doctor(noon), slots: [slot('2026-12-28', 9), ...SLOTS] };
  for (const target of ['.cal [aria-pressed=true]', 'li .btn']) {
    await visit('#doctor', { docs: ['D00001'], live: { D00001: morning } }, query => query.has('room') ? down() : morning, async page => {
      assert.match(await page.locator('.doc .wg').innerText(), /12\/28 週一\s*1 節可掛/);
      await page.locator('.doc ' + target).focus();
      await page.clock.runFor(10 * 60e3);
      assert.match(await page.locator('.doc .wg').innerText(), /12\/29 週二\s*1 節可掛/);
      assert.match(await page.evaluate(() => document.activeElement.getAttribute('aria-label')), /^12\/29 週二/);
    }, noon);
  }
  // 停在別天的「掛號」連結時，重畫後還是同一個連結。
  await visit('#doctor', { docs: ['D00001'], live: { D00001: morning } }, query => query.has('room') ? down() : morning, async page => {
    await page.locator('.doc .cal button').nth(1).click();
    const link = page.locator('.doc li .btn'), label = await link.getAttribute('aria-label'), old = await link.elementHandle();
    await link.focus();
    await page.clock.runFor(10 * 60e3);
    assert.equal(await old.evaluate(node => node.isConnected), false);
    assert.equal(await page.evaluate(() => document.activeElement.getAttribute('aria-label')), label);
  }, noon);

  // 院方的回答慢慢才到、整張重畫時，也停在同一個連結。
  let reply;
  await visit('#doctor', { docs: ['D00001'], live: { D00001: doctor(SUNDAY - 6 * 60e3) } }, query => query.has('room') ? down() : new Promise(done => { reply = () => done(doctor(SUNDAY)); }), async page => {
    const link = page.locator('.doc li .btn').last(), label = await link.getAttribute('aria-label');
    await link.focus();
    const before = await link.elementHandle();
    reply();
    await page.waitForFunction(old => !old.isConnected, before);
    assert.equal((await page.evaluate(() => document.activeElement.getAttribute('aria-label')))?.split('，')[0], label.split('，')[0]);
  });
  // 接駁車頁每半分鐘重畫一次，選到一半的路線不可以跑掉。
  for (const box of ['#lines', '#map']) {
    await visit('#shuttle', {}, down, async page => {
      const line = page.locator(`${box} [data-k="east"]`);
      await line.focus();
      const before = await line.elementHandle();
      await page.clock.runFor(65e3);
      assert.equal(await before.evaluate(old => old.isConnected), false);
      assert.deepEqual(await page.evaluate(() => [document.activeElement.dataset.k, document.activeElement.closest('#map,#lines')?.id]), ['east', box.slice(1)]);
    });
  }

  // 第一次打開的總覽：科別按鈕帶到那一類，打到一半的診間號碼不會被每分鐘的重畫清掉。
  await visit('', {}, down, async page => {
    await page.locator('#t1 a', { hasText: '外科' }).first().waitFor();
    await page.locator('#rm').fill('1');
    await page.clock.runFor(65e3);
    assert.deepEqual(await page.evaluate(() => [document.activeElement.id, document.activeElement.value]), ['rm', '1']);
    await page.locator('#rm').fill('102');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => location.hash === '#light/102');
    assert.equal(await page.locator('.rm').first().inputValue(), '102');
    await page.goBack();
    await page.locator('#t1 a', { hasText: '外科' }).first().click();
    await page.locator('#deps .allb', { hasText: '外科' }).waitFor();
    // 「精神科」是大類也是科別，有些科名裡有斜線：從搜尋點進去都要列出那一科的醫師。
    const slashed = JSON.parse(fs.readFileSync('assets/cmuh/doctors.json', 'utf8')).groups.flatMap(group => group[1]).filter(dep => dep.includes('/'));
    assert.ok(slashed.length);
    for (const dep of ['精神科', ...slashed]) {
      await page.goto(ORIGIN + '/cmuh#');
      await page.locator('#all').fill(dep);
      await page.locator(`#alls a[href="#doctor/${encodeURIComponent(dep)}"]`).click();
      await page.locator('#dl button').first().waitFor();
      assert.equal(await page.locator('#dq').inputValue(), dep);
    }
    await page.goto(ORIGIN + '/cmuh#');
    await page.locator('#t1 a', { hasText: '精神科' }).click();
    await page.locator('#deps .allb', { hasText: '精神科' }).waitFor();
  });
  // 記住的診間慢慢才有回答：打到一半的另一個號碼要留著，清空離開後才換成進度。
  const MORNING = Date.UTC(2026, 11, 28, 2, 0), slow = [];
  const LIGHT = at => ({ room: '101', name: '王小明', part: '上午', light: 1, rows: [[1, 'd'], [2, 'w']], closed: false, off: false, from: '', at });
  await visit('', { rooms: [{ room: '101', no: '' }] }, query => query.has('room') ? new Promise(done => slow.push(done)) : down(), async page => {
    await page.locator('#t2', { hasText: '正在向院方查詢' }).waitFor();
    while (!slow.length) await page.waitForTimeout(50);
    slow.splice(0).forEach(done => done(down()));
    const box = page.locator('#rm');
    await box.waitFor();
    await box.fill('10');
    while (!slow.length) { await page.clock.runFor(10e3); await page.waitForTimeout(50); }
    slow.splice(0).forEach(done => done(LIGHT(MORNING)));
    await page.waitForTimeout(300);
    assert.deepEqual(await page.evaluate(() => [document.activeElement.id, document.activeElement.value]), ['rm', '10']);
    await box.fill('');
    await box.blur();
    while (await box.count()) { slow.splice(0).forEach(done => done(LIGHT(MORNING))); await page.clock.runFor(10e3); await page.waitForTimeout(50); }
    assert.match(await page.locator('#t2').innerText(), /王小明/);
  }, MORNING);
  // 瀏覽器在紐約：開診 0900、現在台灣 10:01，照樣推估幾點輪到。
  const QUEUE = Date.UTC(2026, 11, 28, 2, 1);
  await visit('#light', { rooms: [{ room: '101', no: '7' }] }, () => ({ ...LIGHT(QUEUE), light: 5, from: '0900', rows: [...'ddddwww'].map((s, i) => [i + 1, s]) }), async page => {
    await page.locator('.lampc .ans', { hasText: '前面約 2 位' }).waitFor();
    assert.match(await page.locator('.lampc .ans').first().innerText(), /最早 10:05，\s*多半在 10:50 前輪到/);
    assert.match(await page.locator('.lampc dl').first().innerText(), /一位約\s*9\s*分/);
  }, QUEUE);
  // 還沒報到：最晚的時間抓得近一些。沒有輸入號碼：現場兩位大約 17 分鐘看完。
  await visit('#light', { rooms: [{ room: '101', no: '7' }, { room: '102', no: '' }] }, () => ({ ...LIGHT(QUEUE), light: 5, from: '0900', rows: [...'ddddwwa'].map((s, i) => [i + 1, s]) }), async page => {
    await page.locator('.lampc .ans', { hasText: '您還沒報到' }).waitFor();
    assert.match(await page.locator('.lampc .ans').first().innerText(), /最早 10:05，\s*多半在 10:40 前輪到/);
    assert.match(await page.locator('.lampc .ans').nth(1).innerText(), /約 10:18 看完現場的人/);
  }, QUEUE);
  // 國定假日（12/25 週五）照平日的班次；地圖上的字不可以超出框。
  const HOLIDAY = Date.UTC(2026, 11, 25, 2, 2), LATE = Date.UTC(2026, 11, 28, 15, 30);
  for (const [time, words] of [[HOLIDAY, '\\d 分'], [SUNDAY, '今天沒車'], [LATE, '今天開完了']]) {
    await visit('#shuttle', {}, down, async page => {
      assert.match(await page.locator('#map .pl[data-k="main"]').textContent(), new RegExp(words));
      assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#map .pl')].filter(g => { const box = g.querySelector('rect').getBBox(); return [...g.querySelectorAll('text')].some(t => t.getBBox().width > box.width - 6); }).map(g => g.dataset.k)), []);
    }, time);
  }

  // 總覽查受傷的代碼：點進去以後，就診階段的說明還在。
  await visit('', {}, down, async page => {
    for (const [code, note] of [['S52.501K', 'K，後續就診'], ['S00.01XS', 'S，後遺症']]) {
      await page.evaluate(() => { location.hash = '#'; });
      await page.locator('#all').fill(code);
      await page.locator('#alls a[href^="#dx/"]', { hasText: code }).first().click();
      await page.locator('#xd', { hasText: note }).waitFor();
      assert.doesNotMatch(await page.locator('#xd h2').innerText(), /初期照護/);
    }
  });

  // 還在等院方回答就換到別頁：不能出錯，也不能把別頁畫成醫師門診。
  let late;
  await visit('#doctor/D00001', {}, query => query.has('room') ? down() : new Promise(done => { late = () => done(doctor(SUNDAY)); }), async page => {
    while (!late) await new Promise(done => setTimeout(done, 20));
    await page.evaluate(() => { location.hash = '#shuttle'; });
    await page.locator('#lines [data-k]').first().waitFor();
    const answered = page.waitForResponse(/doctor=/);
    late();
    await (await answered).finished();
    await page.waitForFunction(() => 'D00001' in JSON.parse(localStorage.getItem('cmuh.live') || '{}'));
    assert.deepEqual(await page.evaluate(() => [document.querySelector('#view').dataset.page, document.querySelectorAll('.doc').length]), ['shuttle', 0]);
  });

  // 空格子列出加入過的醫師：每 8 秒更新時，選到一半的按鈕不可以被換掉。
  await visit('#light', { docs: ['D00001'], live: { D00001: morning } }, query => query.has('room') ? down() : morning, async page => {
    const pick = page.locator('.pick button').first();
    await pick.focus();
    const before = await pick.elementHandle();
    await page.clock.runFor(30e3);
    assert.equal(await before.evaluate(old => old === document.activeElement), true);
  }, noon);

  // 總覽每個地方點下去，都到自己那一頁：整塊可以點的連結不能蓋住別的東西。
  await visit('', old, down, async page => {
    const goes = async (what, hash) => {
      await what.click({ timeout: 5000 });
      await page.waitForFunction(to => location.hash === to, hash);
      await page.goto(ORIGIN + '/cmuh');
      await page.locator('#view[data-page] .big3').waitFor();
    };
    for (const [width, height] of [[1280, 900], [375, 1400]]) {
      await page.setViewportSize({ width, height });
      await page.locator('#all').click({ timeout: 5000 });
      assert.equal(await page.evaluate(() => document.activeElement.id + location.hash), 'all');
      for (const hash of ['#doctor', '#light', '#shuttle']) await goes(page.locator('.big3 h2 a[href="' + hash + '"]'), hash);
      for (const hash of ['#booking', '#dx']) await goes(page.locator('.index a[href="' + hash + '"]').first(), hash);
    }
  });

  // 只留一格空的可以填；填了才出現「再加一個診間」。
  await visit('#light', { rooms: [{ room: '101', no: '' }, { room: '', no: '' }, { room: '', no: '' }] }, down, async page => {
    assert.equal(await page.locator('.lampc').count(), 2);
    assert.equal(await page.locator('#plus').isVisible(), false);
    await page.locator('.lampc .rm').nth(1).fill('102');
    await page.locator('#plus').click();
    assert.deepEqual(await page.locator('.lampc .rm').evaluateAll(all => all.map(one => one.value)), ['101', '102', '']);
  });

  // 掛號與取消：列出加入的醫師最近一節可以掛的門診，連到院方頁面；查不到時不說哪一診可以掛。
  await visit('#booking', { docs: ['D00001'], live: { D00001: doctor(SUNDAY) } }, () => doctor(SUNDAY), async page => {
    const row = page.locator('#mine li').first();
    assert.match(await row.innerText(), /皮膚科\s*王小明\s*12\/29 週二上午\s*101 診\s*12 人\s*去掛號/);
    assert.match(await row.locator('a').getAttribute('href'), /^https:\/\/appointment\.cmuh\.org\.tw\/cgi-bin\/reg52\.cgi\?DocNo=D00001$/);
  });
  await visit('#booking', old, down, async page => {
    await page.locator('#mine li', { hasText: '門診時間在院方網頁' }).waitFor();
    assert.doesNotMatch(await page.locator('#mine').innerText(), /去掛號|12\/29/);
  });
  await visit('#booking', {}, down, async page => {
    assert.match(await page.locator('#mine').innerText(), /還沒有加入醫師\s*選科別，加入醫師/);
    assert.equal(await page.locator('.ruled').nth(1).locator('a').count(), 2);
  });

  // 八間都記滿了：再點進別的診間只是看看，原本的都還在，也不會越積越多。
  const rooms = Array.from({ length: 8 }, (_, i) => ({ room: String(101 + i), no: String(i + 1) }));
  await visit('#light/201', { rooms }, down, async page => {
    for (const room of ['201', '202', '203']) {
      await page.evaluate(r => { location.hash = '#light/' + r; }, room);
      await page.waitForFunction(r => document.querySelector('.lampc .rm')?.value === r, room);
      assert.equal(await page.locator('.lampc').count(), 9);
      assert.equal(await page.locator('#over').isVisible(), true);
    }
    await page.locator('.lampc .me').nth(1).fill('25');
    const saved = await page.evaluate(() => JSON.parse(localStorage.getItem('cmuh.rooms')));
    assert.deepEqual(saved, [{ room: '101', no: '25' }, ...rooms.slice(1)]);
  });

  // 九間一起查：同時送出的不超過伺服器排得下的數量，最後每一間都有答案。
  let open = 0, most = 0;
  await visit('#light/201', { rooms }, async query => {
    most = Math.max(most, ++open);
    await new Promise(done => setTimeout(done, 60));
    open -= 1;
    return { room: query.get('room'), name: '王小明', part: '晚上', light: 1, rows: [[1, 'd'], [2, 'w']], closed: false, off: false, from: '', at: SUNDAY };
  }, async (page, asked) => {
    await page.waitForFunction(() => document.querySelectorAll('.lampc .cur').length === 9);
    assert.equal(asked[0], '?room=201');
    assert.ok(most <= 6, `${most} at once`);
  });
};

if (require.main === module) {
  (async () => {
    const { chromium } = require('playwright');
    const browser = await chromium.launch();
    try { await module.exports(browser); } finally { await browser.close(); }
    console.log('hospital services: ok');
  })().catch(error => { console.error(error); process.exitCode = 1; });
}
