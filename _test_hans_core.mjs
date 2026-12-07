// Tests for the shared zh-Hant -> zh-Hans conversion core (DECISIONS D-24).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { validateTerms, makeConverter, makeScriptConverter } from './_hans_core.mjs';

const require = createRequire(import.meta.url);
const OpenCC = require('opencc-js/t2cn');
const table = JSON.parse(readFileSync(new URL('./data/zh-hans/terms.json', import.meta.url), 'utf8'));

test('the approved term table validates and every target is stable', () => {
  validateTerms(table.terms);
  assert.doesNotThrow(() => makeConverter(OpenCC, table.terms));
});

test('longer approved terms win over shorter ones', () => {
  const convert = makeConverter(OpenCC, table.terms);
  assert.equal(convert('異位性皮膚炎與接觸性皮膚炎'), '特应性皮炎与接触性皮炎');
  assert.equal(convert('乾癬'), '银屑病');
});

test('script-only base keeps medical wording that the IT phrase table would change', () => {
  const convert = makeConverter(OpenCC, table.terms);
  // OpenCC twp would turn these into 禁用 / 进程 / 内核 / 指针 / 图像.
  for (const [tw, cn] of [['停用', '停用'], ['程序', '程序'], ['核心', '核心'], ['指標', '指标'], ['影像', '影像']]) {
    assert.equal(convert(tw), cn);
  }
});

test('text without CJK passes through unchanged', () => {
  const convert = makeConverter(OpenCC, table.terms);
  assert.equal(convert('Dupilumab 300 mg q2w'), 'Dupilumab 300 mg q2w');
});

test('invalid term tables are rejected', () => {
  assert.throws(() => validateTerms([]), /empty/);
  assert.throws(() => validateTerms([{ tw: '乾癬', cn: '' }]), /non-empty/);
  assert.throws(() => validateTerms([{ tw: '乾癬', cn: '银屑病' }, { tw: '乾癬', cn: '牛皮癣' }]), /Duplicate/);
  // A Traditional target would be silently changed by the base stage.
  assert.throws(() => makeConverter(OpenCC, [{ tw: '乾癬', cn: '銀屑病' }]), /not stable/);
});

test('script-only conversion keeps wording (cited document titles)', () => {
  const script = makeScriptConverter(OpenCC);
  assert.equal(script('尋常型乾癬治療共識手冊'), '寻常型干癣治疗共识手册');
  assert.equal(makeConverter(OpenCC, table.terms)('尋常型乾癬'), '寻常型银屑病');
});

test('the approved table is dated and keeps oral A-acid wording', () => {
  assert.match(String(table.approved), /^\d{4}-\d{2}-\d{2}$/);
  const convert = makeConverter(OpenCC, table.terms);
  assert.equal(convert('口服A酸'), '口服A酸');
});

test('a second pass leaves converted text unchanged (no 维维A酸, no 显着)', () => {
  const convert = makeConverter(OpenCC, table.terms);
  for (const tw of ['外用A酸與口服A酸', 'A酸', '特異度顯著高於 HE', '沒有顯著差異', '異位性皮膚炎', '乾癬的類固醇治療']) {
    const once = convert(tw);
    assert.equal(convert(once), once, tw);
    assert.equal(convert(convert(once)), once, tw);
  }
  assert.equal(convert('外用A酸'), '外用维A酸');
  assert.equal(convert('外用维A酸'), '外用维A酸');
  assert.equal(convert('显著'), '显著');
});

test('the stability guards do not change how zh-Hant text converts', () => {
  const convert = makeConverter(OpenCC, table.terms);
  const plain = OpenCC.ConverterFactory(OpenCC.Locale.from.tw, OpenCC.Locale.to.cn);
  // Words whose conversion depends on phrase entries, plus the guarded ones.
  for (const tw of ['顯著', '著作', '著急', '回覆', '反覆發作', '頭髮', '乾燥', '皮膚乾燥', '後來', '藉著', '沉重', '一好一壞']) {
    assert.equal(convert(tw), plain(tw), tw);
  }
});
