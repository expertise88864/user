// Bundle the browser zh-Hans converter (DECISIONS D-24):
//   _hans_runtime.mjs + opencc-js (lockfile-pinned) + data/zh-hans/terms.json
//   -> assets/hans/hans.bundle.js and assets/hans/hans.LICENSE.txt
//   _hans_watch.mjs -> assets/hans/hans-watch.js (mirror-page recorder)
//
//   node _build_hans.mjs           # write
//   node _build_hans.mjs --check   # fail if the committed bundle is stale
import {build} from 'esbuild';
import {readFile, writeFile, readdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {sameGitTextArtifact} from './_editor_artifact_text.mjs';

const root = path.dirname(fileURLToPath(import.meta.url));
const output = path.join(root, 'assets/hans/hans.bundle.js');
const licenseFile = path.join(root, 'assets/hans/hans.LICENSE.txt');
const watchFile = path.join(root, 'assets/hans/hans-watch.js');
const result = await build({
  absWorkingDir: root, entryPoints: ['_hans_runtime.mjs'], outfile: output,
  bundle: true, format: 'iife', target: 'es2020', minify: true,
  legalComments: 'eof', charset: 'utf8', write: false, metafile: true,
});
const watchResult = await build({
  absWorkingDir: root, entryPoints: ['_hans_watch.mjs'], outfile: watchFile,
  bundle: true, format: 'iife', target: 'es2020', minify: true,
  legalComments: 'none', charset: 'utf8', write: false, metafile: true,
});
if (Object.keys(watchResult.metafile.inputs).some((file) => file.startsWith('node_modules/'))) {
  throw Error('hans-watch.js must not bundle dependencies');
}
const packageNames = [...new Set(Object.keys(result.metafile.inputs).filter((file) => file.startsWith('node_modules/')).map((file) => {
  const parts = file.slice('node_modules/'.length).split('/');
  return parts[0].startsWith('@') ? parts.slice(0, 2).join('/') : parts[0];
}))].sort();
const notices = [];
for (const name of packageNames) {
  const directory = path.join(root, 'node_modules', name);
  const pkg = JSON.parse(await readFile(path.join(directory, 'package.json'), 'utf8'));
  const candidates = (await readdir(directory)).filter((file) => /^(?:licen[sc]e)(?:\.(?:txt|md))?$/i.test(file)).sort();
  if (!candidates.length) throw Error('Missing bundled dependency license: ' + name);
  notices.push(name + ' ' + pkg.version + '\n' + await readFile(path.join(directory, candidates[0]), 'utf8'));
  // opencc-js ships OpenCC's dictionary data under Apache-2.0.
  for (const extra of ['THIRD_PARTY_LICENSES.md', 'LICENSES/Apache-2.0.txt']) {
    try { notices.push(name + ' ' + extra + '\n' + await readFile(path.join(directory, extra), 'utf8')); } catch (_) { /* optional */ }
  }
}
const outputs = new Map([
  [output, result.outputFiles[0].contents],
  [watchFile, watchResult.outputFiles[0].contents],
  [licenseFile, Buffer.from(notices.join('\n\n---\n\n').trimEnd() + '\n')],
]);
if (process.argv.slice(2).includes('--check')) {
  for (const [file, bytes] of outputs) {
    let actual;
    try { actual = await readFile(file); } catch (_) { throw Error('zh-Hans bundle artifact is missing: ' + path.basename(file)); }
    if (!sameGitTextArtifact(actual, bytes)) throw Error('zh-Hans bundle artifact is stale: ' + path.basename(file) + ' (run node _build_hans.mjs)');
  }
  console.log('zh-Hans converter bundle matches pinned source, terms and dependencies');
} else {
  for (const [file, bytes] of outputs) await writeFile(file, bytes);
  console.log(`zh-Hans converter bundle generated: ${result.outputFiles[0].contents.length} JS bytes`);
}
