// Native DOM regression coverage. Collectors and all network access are blocked.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const cases = [
  ['SCORAD', 'atopic-dermatitis-overview', 'dn-scorad'], ['SALT', 'alopecia-areata', 'dn-salt'],
  ['UAS7', 'urticaria-overview', 'dn-uas7'], ['PASI', 'psoriasis-overview', 'dn-pasi'],
  ['DLQI', 'atopic-dermatitis-overview', 'dn-dlqi'], ['Hurley', 'hidradenitis-suppurativa', 'dn-hurley'],
  ['HairScale', 'hairloss-myths', 'dn-hair-scale'], ['Fitzpatrick', 'sunscreen-myths', 'dn-fitzpatrick'],
  ['GAGS', 'acne-overview', 'dn-gags'], ['MASI', 'melasma-myths', 'dn-masi'],
  ['POEM', 'atopic-dermatitis-overview', 'dn-poem'], ['IHS4', 'hidradenitis-suppurativa', 'dn-ihs4'],
  ['NAPSI', 'psoriasis-overview', 'dn-napsi'], ['VASPruritus', 'prurigo-nodularis', 'dn-vas-itch'],
  ['IGA', 'atopic-dermatitis-overview', 'dn-iga'], ['ASIS', 'acne-overview', 'dn-asis'],
  ['VASI', 'vitiligo', 'dn-vasi'], ['EASI', 'atopic-dermatitis-overview', 'dn-easi'],
];
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
async function mount(page, source, [name, slug, id]) {
  await page.setContent('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"></head><body><article class="max-w-3xl mx-auto">Isolated calculator fixture</article></body></html>');
  await page.addStyleTag({ content: fs.readFileSync('assets/tw-mini.css', 'utf8') });
  await page.evaluate(slug => { window.DN = { currentSlug: () => slug }; window.fixtureEvents = []; window.gtag = (...args) => fixtureEvents.push(args); }, slug);
  await page.addScriptTag({ content: source });
  await page.evaluate(name => DN['inject' + name](), name);
  await page.locator('#' + id).waitFor();
}
async function profile(page, id, mode) {
  await page.locator('#' + id).evaluate((box, mode) => {
    const controls = [...box.querySelectorAll('input[type="number"],select')];
    controls.forEach((input, index) => {
      if (input.tagName === 'SELECT') {
        const answers = [...input.options].filter(option => option.value !== '');
        input.value = answers[mode === 'min' ? 0 : mode === 'max' ? answers.length - 1 : Math.floor(answers.length / 2)].value;
      } else {
        // step="any" fields keep the historical 1-unit profile so contract hashes are stable.
        const min = Number(input.min), max = Number(input.max), step = input.step === 'any' ? 1 : Number(input.step || 1);
        input.value = String(mode === 'min' ? min : mode === 'max' ? max : min + Math.floor((max - min) / step / 2) * step);
      }
      input.dispatchEvent(new Event('input', { bubbles: true }));
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }, mode);
}
async function clinicalHash(page, id) {
  const value = await page.locator('#' + id).evaluate(box => ({
    title: box.querySelector('.dn-calc-title').textContent,
    subtitle: box.querySelector('.dn-calc-sub').innerHTML,
    labels: [...box.querySelectorAll('label')].map(label => label.innerHTML),
    score: box.querySelector('.dn-calc-score').textContent, band: box.querySelector('.dn-calc-band').textContent,
    interpretation: box.querySelector('.dn-calc-interp').innerHTML,
    disclaimer: box.querySelector('.dn-calc-disclaimer').innerHTML,
    links: [...box.querySelectorAll('a')].map(link => [link.getAttribute('href'), link.innerHTML]),
  }));
  return hash(JSON.stringify(value));
}
async function captureContract(browser, source) {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  await context.route('**/*', route => route.abort());
  try {
    const page = await context.newPage(), snapshots = {};
    for (const item of cases) {
      await mount(page, source, item);
      const values = { initial: await clinicalHash(page, item[2]) };
      for (const mode of ['min', 'max', 'middle']) { await profile(page, item[2], mode); values[mode] = await clinicalHash(page, item[2]); }
      snapshots[item[0]] = values;
    }
    return { scope: 'Existing valid UI output identity, not approval of medical correctness', snapshots };
  } finally { await context.close(); }
}
async function checkCalculators(browser) {
  const source = fs.readFileSync('blog/blog-calculators.min.js', 'utf8');
  const expected = JSON.parse(fs.readFileSync('_test_calculator_contract.json', 'utf8'));
  const context = await browser.newContext({ serviceWorkers: 'block' });
  await context.route('**/*', route => route.abort());
  let invalidCases = 0;
  let decimalCases = 0;
  try {
    const page = await context.newPage();
    const shared = fs.readFileSync('blog/blog-shared.js', 'utf8');
    const start = shared.indexOf('  DN.injectCalculatorByName = function');
    const end = shared.indexOf('  DN.isLocalStaticHost = function', start);
    assert.ok(start >= 0 && end > start, 'actual production dispatcher is present');
    await mount(page, source, ['DLQI', 'atopic-dermatitis-overview', 'dn-dlqi']);
    await page.locator('#dn-dlqi').evaluate(node => node.parentElement.remove());
    await page.addScriptTag({ content: '(function(){var DN=window.DN;' + shared.slice(start, end) + '})();' });
    await page.evaluate(() => { DN.currentSlug = () => 'dermatology-faq'; DN.autoInjectCalculators('dermatology-faq'); });
    await page.locator('#dn-dlqi').waitFor();
    assert.equal(await page.locator('#dn-dlqi select').count(), 10, 'existing tools DLQI link reaches the configured widget');
    assert.equal(await page.evaluate(() => DN._forceInject), false, 'dispatcher releases its temporary override');
    for (const width of [390, 800, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      for (const item of cases) {
        const [name, , id] = item;
        await mount(page, source, item);
        assert.equal(await clinicalHash(page, id), expected.snapshots[name].initial, name + ' initial');
        const box = page.locator('#' + id);
        // No sample values: a reader must never see a severity or a treatment that is not theirs.
        const untouched = await box.evaluate(box => ({
          filled: [...box.querySelectorAll('input[type="number"],select')].filter(input => input.value !== '').length,
          red: box.querySelectorAll('[aria-invalid="true"]').length,
          result: ['score', 'band', 'interp'].map(part => box.querySelector('.dn-calc-' + part).textContent),
          notice: box.querySelector('.dn-calc-input-notice.dn-calc-waiting').textContent,
        }));
        assert.deepEqual(untouched, { filled: 0, red: 0, result: ['—', '', ''], notice: '填完所有欄位後，這裡會顯示結果。' }, name + ' opens empty');
        const all = await box.locator('input[type="number"],select').count();
        for (let index = 0; index < all - 1; index++) await box.locator('input[type="number"],select').nth(index).evaluate(input => {
          input.value = input.tagName === 'SELECT' ? input.options[1].value : input.min;
          input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
        });
        assert.deepEqual(await box.evaluate(box => [box.querySelector('.dn-calc-score').textContent, box.querySelector('.dn-calc-interp').textContent,
          box.querySelector('.dn-calc-band').textContent, box.querySelectorAll('[aria-invalid="true"]').length]),
          ['—', '', all > 3 ? (all - 1) + ' / ' + all : '', 0], name + ' waits for the last field');
        assert.equal(await box.locator('input,select').evaluateAll(inputs => inputs.filter(input => !input.labels.length && !input.getAttribute('aria-label') && !input.getAttribute('aria-labelledby')).length), 0, name + ' labels');
        for (const mode of ['min', 'max', 'middle']) {
          await profile(page, id, mode);
          assert.equal(await clinicalHash(page, id), expected.snapshots[name][mode], name + ' valid ' + mode);
          assert.equal(await box.locator('[aria-invalid="true"]').count(), 0);
        }
        const before = await clinicalHash(page, id);
        const results = await box.evaluate(box => {
          const results = [];
          for (const input of box.querySelectorAll('input[type="number"]')) {
            const saved = input.value;
            // A half-step value is invalid only where the field declares a step grid.
            const offGrid = input.step === 'any' ? [] : [String(Number(input.min) + Number(input.step || 1) / 2)];
            for (const value of ['', String(Number(input.min) - 1), String(Number(input.max) + 1), ...offGrid]) {
              input.value = value; input.dispatchEvent(new Event('input', { bubbles: true }));
              const notice = box.querySelector('.dn-calc-input-notice');
              results.push({ value: input.value, expected: value, invalid: input.getAttribute('aria-invalid'),
                score: box.querySelector('.dn-calc-score').textContent, band: box.querySelector('.dn-calc-band').textContent,
                interpretation: box.querySelector('.dn-calc-interp').textContent, visible: notice && !notice.hidden,
                linked: notice && (input.getAttribute('aria-describedby') || '').split(/\s+/).includes(notice.id), role: notice && notice.getAttribute('role') });
              input.value = saved; input.dispatchEvent(new Event('input', { bubbles: true }));
            }
          }
          return results;
        });
        for (const result of results) {
          assert.equal(result.value, result.expected, name + ' does not clamp'); assert.equal(result.invalid, 'true');
          assert.equal(result.score, '—'); assert.equal(result.band, ''); assert.equal(result.interpretation, '');
          assert.equal(result.visible, true); assert.equal(result.linked, true); assert.equal(result.role, 'status');
        }
        const decimals = await box.evaluate(box => {
          const out = [];
          for (const input of box.querySelectorAll('input[type="number"][step="any"]')) {
            const saved = input.value, value = String(Number(input.min) + 13.5);
            input.value = value; input.dispatchEvent(new Event('input', { bubbles: true }));
            out.push({ id: input.id, value, invalid: input.getAttribute('aria-invalid'),
              score: box.querySelector('.dn-calc-score').textContent });
            input.value = saved; input.dispatchEvent(new Event('input', { bubbles: true }));
          }
          return out;
        });
        for (const result of decimals) {
          assert.equal(result.invalid, 'false', name + ' ' + result.id + ' rejects a decimal area ' + result.value);
          assert.notEqual(result.score, '—', name + ' ' + result.id + ' does not score a decimal area');
        }
        decimalCases += decimals.length;
        invalidCases += results.length;
        assert.equal(await clinicalHash(page, id), before, name + ' recovery');
        const first = box.locator('input[type="number"]').first();
        if (await first.count()) {
          const saved = await first.inputValue(); await first.fill('');
          assert.equal(await box.locator('.dn-calc-score').textContent(), '—');
          await page.evaluate(() => { document.documentElement.lang = 'en'; });
          await first.fill('-1'); assert.match(await box.locator('.dn-calc-input-notice').textContent(), /Complete all fields/);
          await first.fill(saved); await first.focus(); await first.press('ArrowUp');
          assert.equal(await first.getAttribute('aria-invalid'), 'false', name + ' keyboard');
          assert.equal(await box.locator('.dn-calc-score').locator('..').getAttribute('aria-live'), 'polite');
        }
        const geometry = await box.boundingBox(); assert.ok(geometry && geometry.x >= 0 && geometry.x + geometry.width <= width + 1, name + ' width');
        const events = await page.evaluate(() => fixtureEvents);
        assert.ok(events.every(event => event[0] === 'event' && event[1] === 'calculator_view' && Object.keys(event[2]).sort().join(',') === 'page_path,tool'), 'no input/result telemetry');
      }
    }
    // SALT bands at the edges the articles name: mild up to 20, moderate 21-49, severe from 50.
    await mount(page, source, cases.find(item => item[0] === 'SALT'));
    for (const [zones, band] of [[[50, 0, 0, 0], '輕度'], [[20, 20, 20, 20], '輕度'], [[51, 0, 0, 0], '中度'], [[21, 21, 21, 21], '中度'], [[49, 49, 49, 49], '中度'], [[50, 50, 50, 50], '重度']]) {
      for (const [index, zone] of ['V', 'B', 'L', 'R'].entries()) await page.locator('#dn-salt-' + zone).fill(String(zones[index]));
      assert.equal(await page.locator('#dn-salt-band').textContent(), band, 'SALT ' + zones.join('/'));
      if (band === '中度') assert.match(await page.locator('#dn-salt-interp').textContent(), /超過 20、未滿 50/);
    }
    // At a cut-off the shown score, the band and the sentence must agree (weights such as 0.1 are inexact in binary).
    const spread = (sum, count, top) => Array.from({ length: count }, (_, i) => Math.max(0, Math.min(top, sum - i * top)));
    const sites = { PASI: [['head', 'arm', 'trunk', 'leg'], 'EID', 4], EASI: [['head', 'arm', 'trunk', 'leg'], 'EIXL', 3], MASI: [['forehead', 'rcheek', 'lcheek', 'chin'], 'DH', 4] };
    for (const [name, grid, score, band] of [
      ['PASI', [[3, 5], [0, 6], [3, 3], [1, 2]], '5.0', '中度'], ['PASI', [[8, 5], [1, 4], [2, 6], [1, 4]], '10.0', '中重度'], ['PASI', [[5, 5], [12, 6], [3, 3], [1, 1]], '20.0', '重度'],
      ['MASI', [[3, 3], [1, 5], [1, 1], [7, 5]], '8.0', '中度'], ['MASI', [[8, 6], [7, 3], [1, 4], [7, 3]], '24.0', '重度'],
      ['EASI', [[1, 2], [0, 6], [1, 3], [0, 6]], '1.1', '輕度'], ['EASI', [[11, 1], [7, 4], [1, 1], [0, 6]], '7.0', '輕度'],
      ['EASI', [[11, 5], [11, 6], [1, 1], [1, 5]], '21.0', '中度'], ['EASI', [[10, 5], [11, 6], [7, 6], [8, 6]], '50.0', '重度'],
    ]) {
      const item = cases.find(item => item[0] === name), [parts, signs, top] = sites[name];
      await mount(page, source, item);
      for (const [index, part] of parts.entries()) {
        const [sum, area] = grid[index], values = spread(sum, signs.length, top);
        for (const [at, sign] of [...signs].entries()) await page.locator('#' + item[2] + '-' + part + '_' + sign).fill(String(values[at]));
        await page.locator('#' + item[2] + '-' + part + '_A').fill(String(area));
      }
      assert.deepEqual(await page.locator('#' + item[2]).evaluate(box => ['score', 'band'].map(x => box.querySelector('.dn-calc-' + x).textContent)), [score, band], name + ' at ' + score);
    }
    await mount(page, source, cases.find(item => item[0] === 'SCORAD'));
    for (const [A, B, C, score, band] of [[19.9, 6, 0, '24.98', '輕度'], [19.999999, 6, 0, '24.9999998', '輕度'], [24.999999, 12, 3, '49.9999998', '中度'], [20, 6, 0, '25.0', '中度'], [24.9, 12, 3, '49.98', '中度'], [25, 12, 3, '50.0', '重度'], [19.4, 6, 0, '24.9', '輕度']]) {
      for (const [key, value] of Object.entries({ A, B, C })) await page.locator('#dn-scorad-' + key).fill(String(value));
      assert.deepEqual([await page.locator('#dn-scorad-score').textContent(), await page.locator('#dn-scorad-band').textContent()], [score, band], 'SCORAD ' + score);
    }
    await mount(page, source, cases.find(item => item[0] === 'VASI'));
    for (const part of ['hands', 'trunk', 'legs', 'feet']) { await page.locator('#dn-vasi-' + part + '_hu').fill('0'); await page.locator('#dn-vasi-' + part + '_dp').selectOption('0'); }
    for (const [units, share, score, band] of [['10', '0.1', '1.0 / ~100', '輕度'], ['5.5', '0.9', '4.95 / ~100', '輕度'], ['5', '1', '5.0 / ~100', '中度']]) {
      await page.locator('#dn-vasi-face_hu').fill(units); await page.locator('#dn-vasi-face_dp').selectOption(share);
      assert.deepEqual(await page.locator('#dn-vasi').evaluate(box => ['score', 'band'].map(x => box.querySelector('.dn-calc-' + x).textContent)), [score, band], 'VASI ' + score);
    }
    console.log('Calculator UI passed: 18 components, 390/800/1440, preserved valid medical text/results, ' + invalidCases + ' invalid input cases, ' + decimalCases + ' decimal area cases, correction/keyboard/labels, isolated collectors');
    // SCORAD A + SALT V/B/L/R, at each of the three viewport widths: the
    // decimal check must actually run (5 fields x 3 widths).
    assert.equal(decimalCases, 5 * 3, 'decimal area coverage changed');
  } finally { await context.close(); }
}
module.exports = checkCalculators;
module.exports.captureContract = captureContract;
