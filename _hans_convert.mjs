// Build-time zh-Hant -> zh-Hans text converter for _gen_hans_pages.py.
//
//   node _hans_convert.mjs IN.json OUT.json   # IN: {full: [...], script: [...]}
//     full: approved term table + script conversion; script: script only
//     (titles of cited documents, D-24). OUT has the same shape.
//   node _hans_convert.mjs --sample TEXT      # print one conversion
//
// Uses the lockfile-pinned opencc-js package and data/zh-hans/terms.json via
// the same core the browser bundle uses (assets/hans/hans-core.mjs), so the
// static mirror and the client-side exam view convert identically.
import {readFile, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {makeConverter, makeScriptConverter} from './assets/hans/hans-core.mjs';

const root = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const OpenCC = require('opencc-js/t2cn');
const table = JSON.parse(await readFile(path.join(root, 'data/zh-hans/terms.json'), 'utf8'));
const convert = makeConverter(OpenCC, table.terms);
const convertScript = makeScriptConverter(OpenCC);

const args = process.argv.slice(2);
if (args[0] === '--sample') {
  process.stdout.write(convert(args.slice(1).join(' ')) + '\n');
} else if (args.length === 2) {
  const input = JSON.parse(await readFile(args[0], 'utf8'));
  const isStrings = (list) => Array.isArray(list) && list.every((item) => typeof item === 'string');
  if (!input || !isStrings(input.full) || !isStrings(input.script)) {
    throw Error('Expected {full: [strings], script: [strings]}');
  }
  const output = {full: input.full.map(convert), script: input.script.map(convertScript)};
  await writeFile(args[1], JSON.stringify(output), 'utf8');
} else {
  throw Error('usage: node _hans_convert.mjs IN.json OUT.json | --sample TEXT');
}
