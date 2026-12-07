// zh-Hant (Taiwan) -> zh-Hans conversion core, shared by the build-time
// mirror generator (_hans_convert.mjs) and the browser bundle
// (_hans_runtime.mjs -> assets/hans/hans.bundle.js).
//
// DECISIONS D-24: the base conversion is OpenCC script-only (Taiwan variants
// -> OpenCC standard -> mainland simplified characters). OpenCC's TWPhrases
// vocabulary dictionary is deliberately NOT used: it is IT-oriented and
// rewrites medical wording (停用 -> 禁用, 程序 -> 进程, 核心 -> 内核,
// 指標 -> 指针, 影像 -> 图像). The only wording changes are the
// physician-approved pairs in data/zh-hans/terms.json, applied first with
// longest-match so a longer term (異位性皮膚炎) wins over a shorter one (皮膚炎).

const CJK_RE = /[\u3400-\u9fff\uf900-\ufaff]/;

// Attributes the browser converts (with text nodes) and hans-watch.js records.
export const WATCH_ATTRS = ['alt', 'title', 'aria-label', 'placeholder'];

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

function dictEntries(dict) {
  return typeof dict === 'string' ? dict.split('|').map((entry) => entry.split(' ')) : dict;
}

// OpenCC's stages are not idempotent on their own output: a phrase entry
// converts 顯著 to 显著, but the bare 著 of the output then becomes 着 on a
// second pass (显着). Every multi-character phrase output that a second pass
// would change is added to each stage as an identity entry with the lowest
// precedence, so a real dictionary key of the same spelling still wins and
// zh-Hant input converts exactly as before (_test_hans_core.mjs checks both).
// A few dictionary keys are ambiguous on purpose (一坏 is both Simplified
// 一坏 and a variant of 一坯); text containing those can still change on a
// second pass, which is why the browser never converts static mirror text
// again (_hans_runtime.mjs).
function stableStages(OpenCC, pairs) {
  const stages = [OpenCC.Locale.from.tw, OpenCC.Locale.to.cn];
  const plain = OpenCC.ConverterFactory([pairs], ...stages);
  const outputs = new Set(pairs.map((pair) => pair[1]));
  for (const stage of stages) {
    for (const group of stage) {
      for (const dict of group) {
        for (const [from, to] of dictEntries(dict)) {
          if ([...from].length > 1) outputs.add(plain(from));
          if ([...to].length > 1) outputs.add(plain(to));
        }
      }
    }
  }
  const guard = [...outputs].filter((text) => [...text].length > 1 && plain(text) !== text).sort().map((text) => [text, text]);
  return stages.map((stage) => stage.map((group) => [...group, guard]));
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
  // Converting already converted text must not change it: page scripts on the
  // zh-Hans mirror copy converted text into new nodes (tables of contents,
  // search results), and the browser converts every node they insert. A
  // target that still contains a source term (A酸 -> 维A酸) would grow on
  // every pass, so each target is also an identity entry, which the
  // longest-match dictionary prefers.
  const keys = new Set(terms.map((term) => term.tw));
  for (const term of terms) {
    if (!keys.has(term.cn)) { pairs.push([term.cn, term.cn]); keys.add(term.cn); }
  }
  const convert = OpenCC.ConverterFactory([pairs], ...stableStages(OpenCC, pairs));
  for (const term of terms) {
    const once = convert(term.tw);
    if (convert(term.cn) !== term.cn || convert(once) !== once) {
      throw Error('zh-Hans term is not stable under repeated conversion: ' + term.tw + ' -> ' + term.cn);
    }
  }
  return function (text) {
    const value = String(text);
    // Fast path: nothing to convert outside the CJK ranges.
    return CJK_RE.test(value) ? convert(value) : value;
  };
}
