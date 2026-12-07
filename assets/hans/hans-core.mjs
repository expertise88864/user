// zh-Hant (Taiwan) -> zh-Hans conversion core, shared by the build-time
// mirror generator (_hans_convert.mjs) and the browser bundle
// (assets/hans/hans-runtime.mjs -> assets/hans/hans.bundle.js).
//
// DECISIONS D-24: the base conversion is OpenCC script-only (Taiwan variants
// -> OpenCC standard -> mainland simplified characters). OpenCC's TWPhrases
// vocabulary dictionary is deliberately NOT used: it is IT-oriented and
// rewrites medical wording (停用 -> 禁用, 程序 -> 进程, 核心 -> 内核,
// 指標 -> 指针, 影像 -> 图像). The only wording changes are the
// physician-approved pairs in data/zh-hans/terms.json, applied first with
// longest-match so a longer term (異位性皮膚炎) wins over a shorter one (皮膚炎).

const CJK_RE = /[\u3400-\u9fff\uf900-\ufaff]/;

export function validateTerms(terms) {
  if (!Array.isArray(terms) || !terms.length) throw Error('zh-Hans term table is empty');
  const seen = new Set();
  for (const term of terms) {
    if (!term || typeof term.tw !== 'string' || typeof term.cn !== 'string' || !term.tw || !term.cn) {
      throw Error('zh-Hans term entries need non-empty tw and cn strings');
    }
    if (seen.has(term.tw)) throw Error('Duplicate zh-Hans term: ' + term.tw);
    seen.add(term.tw);
  }
  return terms;
}

// Script-only conversion (no wording changes). Used for the titles of cited
// documents, which are proper names (D-24, physician decision 2026-12-07).
export function makeScriptConverter(OpenCC) {
  const base = OpenCC.ConverterFactory(OpenCC.Locale.from.tw, OpenCC.Locale.to.cn);
  return function (text) {
    const value = String(text);
    return CJK_RE.test(value) ? base(value) : value;
  };
}

export function makeConverter(OpenCC, terms) {
  validateTerms(terms);
  const base = OpenCC.ConverterFactory(OpenCC.Locale.from.tw, OpenCC.Locale.to.cn);
  // An approved target must survive the base stages unchanged; otherwise the
  // published wording would silently differ from what the physician approved.
  for (const term of terms) {
    if (base(term.cn) !== term.cn) throw Error('zh-Hans term target is not stable under base conversion: ' + term.cn);
  }
  const pairs = terms.map((term) => [term.tw, term.cn]);
  const convert = OpenCC.ConverterFactory([pairs], OpenCC.Locale.from.tw, OpenCC.Locale.to.cn);
  return function (text) {
    const value = String(text);
    // Fast path: nothing to convert outside the CJK ranges.
    return CJK_RE.test(value) ? convert(value) : value;
  };
}
