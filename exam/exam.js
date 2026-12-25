/* Board-exam review pages (/exam/**): quiz/browse mode, timed year papers,
 * wrong-answer notebook and Anki export. Pages are fully rendered as static
 * HTML; this script only adds interaction. Progress lives in localStorage on
 * this device only. All dynamic text is inserted with textContent. */
(function () {
  'use strict';
  var MODE_KEY = 'dnExamMode';
  var WRONG_KEY = 'dnExamWrong';
  // Latest attempt per question: { id: [1 right / 0 wrong, epoch ms, picked key] }.
  // The picked key ('' = handed in blank on a free-credit question) restores
  // the answer when the page is opened again; older records have no third item.
  var PROGRESS_KEY = 'dnExamProgress';
  // The same records kept per chapter page, for answers given on that page
  // only: { 'fitz-53': { id: [ok, epoch ms, key] } }. The hub's chapter table
  // and a chapter page's restored answers read these, so answering a question
  // shared by several chapters (or on a year paper) leaves the other chapters
  // untouched. Answers from before this key existed have no page and are not
  // assigned to any chapter.
  var CHAPTER_PROGRESS_KEY = 'dnExamChapterProgress';
  // Chapters whose textbook chapter has been read: { chapter: epoch ms }.
  var READ_KEY = 'dnExamRead';
  // Last reading place per chapter page: { 'fitz-53': { id, dy, t, h } } — id of
  // the note section, #qs-h or question card at the top of the window, dy = how
  // many px of it had been scrolled past, h = its title (shown on the hub's
  // 「繼續閱讀」 card; records from before h existed lack it).
  var POS_KEY = 'dnExamPos';
  // Reading coverage of a chapter's study notes, per chapter page:
  // { 'fitz-52': { g: generation id (changes when the record is created or reset),
  // r: rounds completed, seen: { sectionId: 1 } read in the current round,
  // pct: weighted coverage 0-100 of the current round, t: epoch ms of the last
  // change, done: [epoch ms of each completed round, newest 20] } }.
  var READING_KEY = 'dnExamReading';
  // Timed papers not yet handed in: { 'year-105' | 'practice': { start, seen,
  // ids (practice only), sel: { id: key picked, not submitted }, done: { id: key submitted } } }.
  var PAPER_KEY = 'dnExamPaper';
  // 模擬考 answers (practice page with the mock bank): { 'M-01': [ok, epoch ms, key] }.
  // Kept apart from every official-question record above, so mock questions
  // never reach the hub statistics, chapter progress or the wrong notebook.
  var MOCK_PROGRESS_KEY = 'dnExamMockProgress';
  // English pages (/en/exam/**, <html lang="en">) get the English copy: L(zh, en, ko, ja).
  // Korean (/ko/exam/**, <html lang="ko">) and Japanese pages (/ja/exam/**) get theirs.
  var EN = /^en\b/i.test(document.documentElement.getAttribute('lang') || '');
  var KO = /^ko\b/i.test(document.documentElement.getAttribute('lang') || '');
  var JA = /^ja\b/i.test(document.documentElement.getAttribute('lang') || '');
  // A translated page: not the Chinese source.
  var TR = EN || KO || JA;
  function L(zh, en, ko, ja) { return JA ? ja : KO ? ko : EN ? en : zh; }
  // For text the Chinese source never needs: translated pages only.
  function EK(en, ko, ja) { return JA ? ja : KO ? ko : en; }
  // The zh-Hans mirror (/zh-hans/exam/**, D-31) runs the Chinese copy, which the browser
  // converter turns into Simplified; its links stay on the mirror.
  var HANS = /^\/zh-hans\//.test(location.pathname);
  var EXAM_BASE = L(HANS ? '/zh-hans' : '', '/en', '/ko', '/ja') + '/exam/';
  // Translated page, a record still pending translation: each run of Chinese text inside
  // `root` gets lang="zh-Hant". `root` holds the record's own text only, never a label of
  // this script: Japanese labels are written with Han too (選択肢) and keep the page language.
  function markZh(root) {
    if (!root) return root;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var runs = [];
    var node;
    while ((node = walker.nextNode())) if (/[㐀-鿿豈-﫿]/.test(node.nodeValue)) runs.push(node);
    runs.forEach(function (text) {
      var span = document.createElement('span');
      span.setAttribute('lang', 'zh-Hant');
      text.parentNode.replaceChild(span, text);
      span.appendChild(text);
    });
    return root;
  }
  function zhIf(pending, node) { return pending ? markZh(node) : node; }
  // English chapter pages lack the note sections, so their reading places live
  // apart: a Chinese place never points at an anchor the English page lacks
  // (which would forget it), and the hub's 「繼續閱讀」 reopens the language it came from.
  // Korean and Japanese pages keep their own reading places for the same reason.
  if (EN) POS_KEY = 'dnExamPosEn';
  if (KO) POS_KEY = 'dnExamPosKo';
  if (JA) POS_KEY = 'dnExamPosJa';
  var LIST_SEP = L('、', ', ', ', ', '、');
  var MOCK_LABEL = L('模擬題，非官方考題', 'Practice question, not an official exam question', '모의 문제, 공식 기출 문제 아님', '模擬問題、公式の過去問ではありません');
  var body = document.body;

  function store(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; /* storage disabled */ }
  }
  function load(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function wrongSet() {
    var list = load(WRONG_KEY, []);
    return Array.isArray(list) ? list : [];
  }
  function markWrong(id, isWrong) {
    var list = wrongSet().filter(function (x) { return x !== id; });
    if (isWrong) list.push(id);
    store(WRONG_KEY, list);
  }

  // 'chapter' | 'year' | 'book' | 'practice' | 'review' | 'hub' | 'concepts' (a part page) |
  // 'concepts-hub' (set by _gen_exam.py).
  function pageKind() {
    var main = document.querySelector('[data-exam-page]');
    return main ? main.getAttribute('data-exam-page') : '';
  }
  // Storage key of this page: 'fitz-53', 'year-105', 'kantor', 'practice'.
  function pageSlug() {
    var slug = window.location.pathname.replace(/\/+$/, '').split('/').pop() || '';
    return slug.replace(/\.html$/, '');
  }

  function isMap(value) {
    return !!value && typeof value === 'object' && !Array.isArray(value);
  }
  function progressMap() {
    var map = load(PROGRESS_KEY, {});
    return isMap(map) ? map : {};
  }
  function own(map, key) {
    return Object.prototype.hasOwnProperty.call(map, key);
  }
  // Storage key of this chapter page ('fitz-53'), or '' on any other page.
  function chapterSlug() {
    if (pageKind() !== 'chapter') return '';
    var slug = pageSlug();
    return /^fitz-\d+$/.test(slug) ? slug : '';
  }
  function chapterProgressAll() {
    var all = load(CHAPTER_PROGRESS_KEY, {});
    return isMap(all) ? all : {};
  }
  function chapterProgress(slug) {
    var all = chapterProgressAll();
    return own(all, slug) && isMap(all[slug]) ? all[slug] : {};
  }
  // Replace one chapter's records (null removes them), keeping the others.
  function saveChapterProgress(slug, map) {
    var all = chapterProgressAll();
    if (map) all[slug] = map; else delete all[slug];
    return store(CHAPTER_PROGRESS_KEY, all);
  }
  function recordProgress(id, ok, key) {
    if (!id) return;
    var rec = [ok ? 1 : 0, Date.now(), key || ''];
    var map = progressMap();
    map[id] = rec;
    store(PROGRESS_KEY, map);
    // A chapter page also keeps its own copy (same time stamp, so clearing the
    // chapter can tell whether the overall record is still this answer).
    var slug = chapterSlug();
    if (slug) {
      var mine = chapterProgress(slug);
      mine[id] = rec.slice();
      saveChapterProgress(slug, mine);
    }
  }

  function recordMock(id, ok, key) {
    if (!id) return;
    var map = load(MOCK_PROGRESS_KEY, {});
    if (!isMap(map)) map = {};
    map[id] = [ok ? 1 : 0, Date.now(), key || ''];
    store(MOCK_PROGRESS_KEY, map);
  }

  // ---------------------------------------------------------- timed papers
  // The paper being worked on in this page (year paper after 開始計時作答, or
  // the generated practice paper), mirrored to storage so a reload resumes it.
  // Each attempt has an id and a revision (rev, raised on every save), so a
  // page open in two tabs never writes a stale copy over a paper the other
  // tab handed in, replaced or saved newer answers to.
  var paper = null;
  var paperKey = null;
  // False when the paper could not be written when it began (storage off or
  // full): it then lives in this page only and is not compared with storage.
  var paperSynced = true;
  var paperBar = null;  // { start, stop } of the page's timer bar
  function paperMap() {
    var map = load(PAPER_KEY, {});
    return isMap(map) ? map : {};
  }
  function normPaper(p) {
    if (!isMap(p) || typeof p.start !== 'number') return null;
    if (!isMap(p.sel)) p.sel = {};
    if (!isMap(p.done)) p.done = {};
    // Saved before attempts had ids: every tab derives the same one.
    if (typeof p.id !== 'string') p.id = 'start-' + p.start;
    if (typeof p.rev !== 'number') p.rev = 0;
    return p;
  }
  function loadPaper(key) {
    return normPaper(paperMap()[key]);
  }
  // Save the paper; edit(p) applies this page's change to the latest saved
  // copy, which replaces this page's copy when another tab saved after it.
  function savePaper(edit) {
    if (!paperKey || !paper) return;
    if (!paperSynced) { if (edit) edit(paper); return; }
    var map = paperMap();
    var cur = normPaper(map[paperKey]);
    if (!cur || cur.id !== paper.id) { lostPaper(); return; }
    var newer = cur.rev > paper.rev;
    var next = newer ? cur : paper;
    if (edit) edit(next);
    next.rev = Math.max(cur.rev, paper.rev) + 1;
    next.seen = Date.now();
    map[paperKey] = next;
    store(PAPER_KEY, map);
    if (newer) adoptPaper(next);
    else paper = next;
  }
  function beginPaper(key, data) {
    data.id = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    data.rev = 1;
    data.seen = Date.now();
    paperKey = key;
    paper = data;
    var map = paperMap();
    map[key] = data;
    paperSynced = store(PAPER_KEY, map);
  }
  // Hand-in: remove this attempt only, never a newer one begun in another tab.
  function endPaper() {
    var id = paper && paper.id;
    paper = null;
    if (!paperKey || !paperSynced) return;
    var map = paperMap();
    var cur = normPaper(map[paperKey]);
    if (!cur || cur.id !== id) return;
    delete map[paperKey];
    store(PAPER_KEY, map);
  }
  // Another tab handed this paper in or began a new one: stop timing and
  // saving here, so the old copy cannot bring the record back.
  function lostPaper() {
    paper = null;
    if (paperBar) paperBar.stop(L('這份試卷已在其他分頁交卷或重新開始，本頁不再計時或保存；請重新整理頁面。',
      'This paper was handed in or restarted in another tab; this page no longer times or saves it. Please reload the page.',
      '이 시험지는 다른 탭에서 제출되었거나 다시 시작되어, 이 페이지에서는 더 이상 시간을 재거나 저장하지 않습니다. 페이지를 새로 고쳐 주세요.', 'この試験は別のタブで提出または再開されたため、このページでは計時も保存も行いません。ページを再読み込みしてください。'));
  }
  // Take over the copy another tab saved: its answers and its start time.
  function adoptPaper(next) {
    var old = paper;
    paper = next;
    if (JSON.stringify([old.sel, old.done]) !== JSON.stringify([next.sel, next.done])) {
      var cards = pageCards();
      cards.forEach(resetQuestion);
      restoreFromPaper(cards);
      if (answerBar) setOnlyTodo(answerBar.only.getAttribute('aria-pressed') === 'true');
      updateAnswerBar();
    }
    if (old.start !== next.start && paperBar) paperBar.start(next.start);
  }
  function syncPaperFromStorage(event) {
    if (!paper || !paperSynced || (event.key !== PAPER_KEY && event.key !== null)) return;
    var cur = loadPaper(paperKey);
    if (!cur || cur.id !== paper.id) lostPaper();
    else if (cur.rev > paper.rev) adoptPaper(cur);
  }

  function setMode(mode) {
    body.classList.toggle('ex-quiz', mode === 'quiz');
    document.querySelectorAll('.ex-mode').forEach(function (btn) {
      btn.setAttribute('aria-pressed', btn.getAttribute('data-mode') === mode ? 'true' : 'false');
    });
    store(MODE_KEY, mode);
  }

  function resetQuestion(card) {
    card.classList.remove('ex-done');
    card.classList.remove('ex-hide');
    card.removeAttribute('data-graded');
    card.querySelectorAll('.ex-opt').forEach(function (opt) { opt.classList.remove('ex-picked'); });
    card.querySelectorAll('input[type=radio]').forEach(function (input) { input.checked = false; input.disabled = false; });
    var result = card.querySelector('.ex-result');
    if (result) result.textContent = '';
  }

  function answerLetters(card) {
    return (card.getAttribute('data-answer') || '').split('').join(LIST_SEP);
  }
  function verdict(card, ok) {
    if (card.hasAttribute('data-free')) return L('此題官方公告送分，任何選項皆給分', 'Voided by the society: every answer scores', '학회 공고에 따라 모든 보기가 정답 처리된 문제입니다',
      'この問題は公式発表により全員正解扱い（どの選択肢でも得点）');
    return ok ? L('答對了', 'Correct', '정답입니다', '正解です') : L('答錯了，正確答案是 ', 'Wrong; the correct answer is ', '오답입니다. 정답은 ', '不正解です。正解は ') + answerLetters(card);
  }
  // Lock a graded card and show its result (the explanation opens through CSS).
  function showGraded(card, ok, text, silent) {
    var picked = card.querySelector('input[type=radio]:checked');
    card.setAttribute('data-graded', ok ? 'right' : 'wrong');
    card.classList.add('ex-done');
    if (picked) picked.closest('.ex-opt').classList.add('ex-picked');
    card.querySelectorAll('input[type=radio]').forEach(function (input) { input.disabled = true; });
    var result = card.querySelector('.ex-result');
    if (result) {
      // Grading a whole paper at once must not queue 50 screen-reader announcements.
      result.setAttribute('aria-live', silent ? 'off' : 'polite');
      result.textContent = text;
    }
  }

  function grade(card, silent) {
    var picked = card.querySelector('input[type=radio]:checked');
    var result = card.querySelector('.ex-result');
    // Free-credit questions (官方公告送分) earn the point whatever is chosen —
    // including nothing at all when a whole paper is handed in.
    var free = card.hasAttribute('data-free');
    if (!picked && !(free && silent)) {
      if (!silent && result) result.textContent = L('請先選擇一個選項', 'Choose an option first', '먼저 보기를 선택하세요', '先に選択肢を1つ選んでください');
      return null;
    }
    var answer = card.getAttribute('data-answer') || '';
    var ok = free || answer.indexOf(picked.value) !== -1;
    showGraded(card, ok, verdict(card, ok), silent);
    if (card.hasAttribute('data-mock')) {
      recordMock(card.getAttribute('data-qid'), ok, picked ? picked.value : '');
      return ok;
    }
    markWrong(card.getAttribute('data-qid'), !ok);
    recordProgress(card.getAttribute('data-qid'), ok, picked ? picked.value : '');
    return ok;
  }

  function radioFor(card, key) {
    var found = null;
    if (typeof key !== 'string' || !key) return null;
    card.querySelectorAll('input[type=radio]').forEach(function (input) {
      if (input.value === key) found = input;
    });
    return found;
  }

  // Show an answer given earlier without recording it again: key is the
  // option picked then (may be missing in records made before keys were
  // kept), rec the stored [ok, time, key] record. Returns the verdict, or
  // null when there is nothing to restore.
  function restoreCard(card, key, rec) {
    var free = card.hasAttribute('data-free');
    var input = radioFor(card, key);
    if (!input && !free && !rec) return null;
    if (input) input.checked = true;
    var ok = free || (input ? (card.getAttribute('data-answer') || '').indexOf(key) !== -1 : !!rec[0]);
    var text = input || free ? verdict(card, ok)
      : (ok ? L('上次答對了', 'Correct last time', '지난번에는 정답이었습니다', '前回は正解でした') : L('上次答錯了，正確答案是 ', 'Wrong last time; the correct answer is ', '지난번에는 오답이었습니다. 정답은 ', '前回は不正解でした。正解は ')
        + answerLetters(card)) + L('（舊紀錄未保存所選選項）', ' (older records did not keep the option picked)', ' (이전 기록에는 선택한 보기가 저장되어 있지 않음)', '（以前の記録には選んだ選択肢が保存されていません）');
    if (rec && rec[1]) text += L('（' + day(rec[1]) + ' 作答）', ' (answered ' + day(rec[1]) + ')', ' (' + day(rec[1]) + ' 풀이)', '（' + day(rec[1]) + 'に解答）');
    showGraded(card, ok, text, true);
    return ok;
  }

  // Verdict of a stored [ok, time, key] record under the current official
  // answer (the same rule restoreCard shows).
  function recordVerdict(card, rec) {
    if (card.hasAttribute('data-free')) return true;
    var input = radioFor(card, rec[2]);
    return input ? (card.getAttribute('data-answer') || '').indexOf(rec[2]) !== -1 : !!rec[0];
  }
  // A record whose verdict no longer matches the official answer (the key was
  // corrected since) is fixed in place, so the hub statistics agree with what
  // the page shows. syncWrong: the wrong notebook follows the corrected
  // overall record, as it always has. Returns whether map changed.
  function correctRecords(cards, map, syncWrong) {
    var changed = false;
    cards.forEach(function (card) {
      var id = card.getAttribute('data-qid');
      var rec = own(map, id) ? map[id] : null;
      if (!Array.isArray(rec)) return;
      var ok = recordVerdict(card, rec);
      if ((ok ? 1 : 0) !== (rec[0] ? 1 : 0)) {
        rec[0] = ok ? 1 : 0;
        if (syncWrong) markWrong(id, !ok);
        changed = true;
      }
    });
    return changed;
  }
  // Static question pages reopen with each question's latest answer: a
  // chapter page with the answers given on that chapter page, any other page
  // with the latest answer given anywhere.
  function restoreFromProgress(cards) {
    var overall = progressMap();
    if (correctRecords(cards, overall, true)) store(PROGRESS_KEY, overall);
    var slug = chapterSlug();
    var map = overall;
    if (slug) {
      map = chapterProgress(slug);
      if (correctRecords(cards, map, false)) saveChapterProgress(slug, map);
    }
    cards.forEach(function (card) {
      var id = card.getAttribute('data-qid');
      var rec = own(map, id) ? map[id] : null;
      if (Array.isArray(rec)) restoreCard(card, rec[2], rec);
    });
  }

  // A resumed paper: answers submitted during it come back graded, picks not
  // yet submitted come back selected, everything else stays blank.
  function restoreFromPaper(cards) {
    cards.forEach(function (card) {
      var id = card.getAttribute('data-qid');
      if (Object.prototype.hasOwnProperty.call(paper.done, id) &&
          restoreCard(card, paper.done[id], null) !== null) return;
      var input = radioFor(card, paper.sel[id]);
      if (input) input.checked = true;
    });
  }

  function wireQuestion(card) {
    var submit = card.querySelector('.ex-submit');
    var reset = card.querySelector('.ex-reset');
    var id = card.getAttribute('data-qid');
    if (submit) submit.addEventListener('click', function () {
      if (grade(card, false) === null) return;
      if (paper) {
        var picked = card.querySelector('input[type=radio]:checked');
        var key = picked ? picked.value : '';
        savePaper(function (p) { p.done[id] = key; });
      }
      updateAnswerBar();
    });
    if (reset) reset.addEventListener('click', function () {
      resetQuestion(card);
      if (paper) {
        savePaper(function (p) {
          delete p.done[id];
          delete p.sel[id];
        });
      }
      updateAnswerBar();
    });
    card.querySelectorAll('input[type=radio]').forEach(function (input) {
      input.addEventListener('change', function () {
        var result = card.querySelector('.ex-result');
        if (result) result.textContent = '';
        if (paper) {
          savePaper(function (p) { p.sel[id] = input.value; });
        }
      });
    });
  }

  // ---------------------------------------------------------- answer summary
  // 「已作答 x／y 題」 bar above a page's questions (shown in quiz mode only).
  var answerBar = null;
  function pageCards() {
    var list = document.getElementById('ex-practice-list');
    return Array.prototype.slice.call((list || document).querySelectorAll('.ex-q'));
  }
  function isAnswered(card) {
    var graded = card.getAttribute('data-graded');
    return graded === 'right' || graded === 'wrong';
  }
  function updateAnswerBar() {
    if (!answerBar) return;
    var cards = pageCards();
    var done = cards.filter(isAnswered).length;
    var todo = cards.length - done;
    answerBar.count.textContent = L('已作答 ' + done + '／' + cards.length + ' 題，未作答 ' + todo + ' 題',
      done + ' of ' + cards.length + ' answered, ' + todo + ' not answered',
      '풀이 완료 ' + done + '/' + cards.length + '문항, 미풀이 ' + todo + '문항', cards.length + '問中' + done + '問解答済み、未解答' + todo + '問');
    answerBar.jump.disabled = todo === 0;
    if (answerBar.clear) answerBar.clear.disabled = done === 0;
  }
  function setOnlyTodo(on) {
    if (!answerBar) return;
    answerBar.only.setAttribute('aria-pressed', on ? 'true' : 'false');
    // Cards answered while the filter is on stay visible until it is toggled,
    // so a result and its explanation never vanish on submit.
    pageCards().forEach(function (card) { card.classList.toggle('ex-hide', on && isAnswered(card)); });
  }
  // 清除本章作答: drop this chapter's records, and an overall record only
  // while it is still the answer given here (same time and pick) — one given
  // later on another page stays.
  function clearChapter(slug) {
    var mine = chapterProgress(slug);
    var overall = progressMap();
    var changed = false;
    Object.keys(mine).forEach(function (id) {
      var rec = mine[id];
      var cur = own(overall, id) ? overall[id] : null;
      if (Array.isArray(rec) && Array.isArray(cur) && cur[1] === rec[1] && cur[2] === rec[2]) {
        delete overall[id];
        changed = true;
      }
    });
    if (changed) store(PROGRESS_KEY, overall);
    saveChapterProgress(slug, null);
  }
  function buildAnswerBar(clearLabel, scopeLabel) {
    var bar = el('div', 'ex-answer-bar');
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', L('作答紀錄', 'Answer record', '풀이 기록', '解答記録'));
    var count = el('span', 'ex-answer-count');
    var only = el('button', 'ex-only-todo', L('只看未作答', 'Show unanswered only', '미풀이만 보기', '未解答のみ表示'));
    only.setAttribute('aria-pressed', 'false');
    var jump = el('button', 'ex-jump-todo', L('跳到第一個未作答', 'Go to the first unanswered', '첫 미풀이 문제로 이동', '最初の未解答へ移動'));
    bar.appendChild(count);
    bar.appendChild(only);
    bar.appendChild(jump);
    var clear = null;
    if (clearLabel) {
      clear = el('button', 'ex-clear-answers', clearLabel);
      bar.appendChild(clear);
    }
    bar.querySelectorAll('button').forEach(function (b) { b.type = 'button'; });
    answerBar = { node: bar, count: count, only: only, jump: jump, clear: clear };
    only.addEventListener('click', function () {
      setOnlyTodo(only.getAttribute('aria-pressed') !== 'true');
    });
    jump.addEventListener('click', function () {
      var target = pageCards().filter(function (card) { return !isAnswered(card); })[0];
      if (!target) return;
      layoutNow();
      target.scrollIntoView({ block: 'start' });
      var radio = target.querySelector('input[type=radio]:not(:disabled)');
      if (radio) {
        try { radio.focus({ preventScroll: true }); } catch (e) { radio.focus(); }
      }
    });
    if (clear) {
      clear.addEventListener('click', function () {
        var cards = pageCards();
        var done = cards.filter(isAnswered).length;
        if (!done) return;
        var slug = chapterSlug();
        if (slug) {
          if (!window.confirm(L('清除本章已作答的 ' + done + ' 題紀錄並重新作答？\n' +
            '本章在專科考試首頁的「已做」、正確率與最後作答日期會歸零。這些題目若最近一次是在本章作答，' +
            '也會從首頁全站「已作答／正確率」移除；之後在其他章節或考卷的作答保留。\n' +
            '其他章節的統計不受影響；錯題本保留，重新答對時才移出。',
            'Clear the record of the ' + done + ' questions answered in this chapter and start again?\n' +
            'The chapter\'s "Done", accuracy and last-attempt date on the board exam hub go back to zero. Questions whose ' +
            'most recent attempt was in this chapter also leave the hub\'s site-wide "Answered / accuracy"; attempts made ' +
            'later in other chapters or papers are kept.\n' +
            'Other chapters\' statistics are not affected; the wrong-answer list is kept, and a question leaves it only when answered right.',
            '이 챕터에서 푼 ' + done + '문항의 기록을 지우고 다시 풀까요?\n' +
            '전문의 시험 홈에서 이 챕터의 "완료" 수, 정답률, 마지막 풀이 날짜가 0으로 돌아갑니다. 가장 최근 풀이가 이 챕터였던 문제는 ' +
            '홈의 전체 "풀이 수/정답률"에서도 빠지며, 이후 다른 챕터나 시험지에서 푼 기록은 유지됩니다.\n' +
            '다른 챕터의 통계는 영향을 받지 않습니다. 오답 노트는 유지되고, 다시 맞혔을 때만 오답 노트에서 빠집니다.',
            'この章で解答済みの' + done + '問の記録を消去し、解き直しますか？\n' +
            '専門医試験のホームでのこの章の「完了」数、正答率、最終解答日が0に戻ります。直近の解答がこの章だった問題は、' +
            'ホームの全体「解答済み／正答率」からも除かれます。以後に他の章や試験問題で解答した記録は保持されます。\n' +
            '他の章の統計には影響しません。間違いノートは保持され、再び正解したときにのみ外れます。'))) return;
          clearChapter(slug);
          cards.forEach(resetQuestion);
        } else {
          if (!window.confirm(L('清除' + scopeLabel + '已作答的 ' + done + ' 題紀錄並重新作答？\n' +
            '專科考試首頁全站的「已作答／正確率」會一併重算（各章節的統計只計算在章節頁作答的題目，不受影響）；' +
            '錯題本保留，重新答對時才移出。',
            'Clear the record of the ' + done + ' questions answered on ' + scopeLabel + ' and start again?\n' +
            'The hub\'s site-wide "Answered / accuracy" is recalculated (chapter statistics count only answers given on ' +
            'chapter pages and are not affected); the wrong-answer list is kept, and a question leaves it only when answered right.',
            scopeLabel + '에서 푼 ' + done + '문항의 기록을 지우고 다시 풀까요?\n' +
            '홈의 전체 "풀이 수/정답률"이 함께 다시 계산됩니다(챕터별 통계는 챕터 페이지에서 푼 문제만 집계하므로 영향을 받지 않습니다). ' +
            '오답 노트는 유지되고, 다시 맞혔을 때만 오답 노트에서 빠집니다.',
            scopeLabel + 'で解答済みの' + done + '問の記録を消去し、解き直しますか？\n' +
            '専門医試験のホームの全体「解答済み／正答率」も再計算されます（各章の統計は章ページで解答した問題のみ' +
            '集計するため、影響しません）。間違いノートは保持され、再び正解したときにのみ外れます。'))) return;
          var map = progressMap();
          cards.forEach(function (card) {
            delete map[card.getAttribute('data-qid')];
            resetQuestion(card);
          });
          store(PROGRESS_KEY, map);
        }
        if (paper) {
          savePaper(function (p) {
            p.done = {};
            p.sel = {};
          });
        }
        setOnlyTodo(false);
        updateAnswerBar();
      });
    }
    return bar;
  }

  function wireExamBar(bar) {
    var timerEl = bar.querySelector('.ex-timer');
    var scoreEl = bar.querySelector('.ex-score');
    var startedAt = null;
    var timer = null;
    var lastSeen = 0;
    function tick() {
      var s = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
      var m = Math.floor(s / 60);
      timerEl.textContent = (m < 10 ? '0' : '') + m + ':' + (s % 60 < 10 ? '0' : '') + (s % 60);
      // Note the time now and then, so a paper resumed later does not count
      // the hours the page was closed.
      if (paper && Date.now() - lastSeen > 10000) {
        lastSeen = Date.now();
        savePaper();
      }
    }
    // resumeAt: continue a paper that started at that time (cards keep their
    // restored state); without it, start afresh with every card blank.
    function start(resumeAt) {
      setMode('quiz');
      if (!resumeAt) document.querySelectorAll('.ex-q').forEach(resetQuestion);
      scoreEl.textContent = '';
      startedAt = resumeAt || Date.now();
      if (timer) clearInterval(timer);
      timer = setInterval(tick, 1000);
      tick();
      return startedAt;
    }
    function stop(message) {
      if (timer) { clearInterval(timer); timer = null; }
      scoreEl.textContent = message || '';
    }
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden' && paper) savePaper();
    });
    // A page kept in the back-forward cache comes back without init, so the
    // time spent on other pages is taken off here instead: pause on leaving,
    // and on return continue from the latest saved copy of the paper.
    var leftAt = 0;
    window.addEventListener('pagehide', function () {
      if (!paper || !timer) return;
      savePaper();
      if (timer) { clearInterval(timer); timer = null; }
      leftAt = Date.now();
    });
    window.addEventListener('pageshow', function (event) {
      if (!event.persisted || !leftAt) return;
      var from = leftAt;
      leftAt = 0;
      if (!paper) return;
      if (paperSynced) {
        var cur = loadPaper(paperKey);
        if (!cur || cur.id !== paper.id) { lostPaper(); return; }
        if (typeof cur.seen === 'number') from = cur.seen;
        if (cur.rev > paper.rev) adoptPaper(cur);
      }
      var away = Math.max(0, Date.now() - from);
      savePaper(function (p) { p.start += away; });
      if (paper) start(paper.start);
    });
    var startBtn = bar.querySelector('.ex-start');
    if (startBtn) startBtn.addEventListener('click', function () {
      var at = start();
      if (pageSlug()) beginPaper(pageSlug(), { start: at, sel: {}, done: {} });
      setOnlyTodo(false);
      updateAnswerBar();
    });
    bar.querySelector('.ex-finish').addEventListener('click', function () {
      if (timer) { clearInterval(timer); timer = null; }
      if (paper) endPaper();
      setMode('quiz');
      var cards = document.querySelectorAll('.ex-q');
      var right = 0;
      var blank = 0;
      cards.forEach(function (card) {
        if (card.classList.contains('ex-done')) {
          var graded = card.getAttribute('data-graded');
          if (graded === 'right') right += 1;
          else if (graded === 'blank') blank += 1;
          return;
        }
        var ok = grade(card, true);
        if (ok === null) {
          // Finalize unanswered questions like answered ones: lock the options so a
          // later pick cannot sit there while every hand-in keeps counting it blank.
          blank += 1;
          card.setAttribute('data-graded', 'blank');
          card.classList.add('ex-done');
          card.querySelectorAll('input[type=radio]').forEach(function (input) { input.disabled = true; });
          var result = card.querySelector('.ex-result');
          if (result) {
            result.setAttribute('aria-live', 'off');
            result.textContent = L('未作答，正確答案是 ', 'Not answered; the correct answer is ', '미풀이. 정답은 ', '未解答です。正解は ') + answerLetters(card);
          }
        } else if (ok) {
          right += 1;
        }
      });
      scoreEl.textContent = L('得分 ', 'Score ', '점수 ', '得点 ') + right + ' / ' + cards.length
        + (blank ? L('（未作答 ' + blank + ' 題）', ' (' + blank + ' not answered)', ' (미풀이 ' + blank + '문항)', '（未解答' + blank + '問）') : '');
      updateAnswerBar();
    });
    paperBar = { start: start, stop: stop };
    return paperBar;
  }

  // ---------------------------------------------------------- review page
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // Question and explanation text marks organism names as [i]Genus species[/i]; render them
  // in italics. appendRich adds the text to an existing node, richText makes a new one.
  function appendRich(node, text) {
    String(text).split(/(\[i\].+?\[\/i\])/).forEach(function (part) {
      if (/^\[i\].+\[\/i\]$/.test(part)) node.appendChild(el('em', null, part.slice(3, -4)));
      else if (part) node.appendChild(document.createTextNode(part));
    });
    return node;
  }
  function richText(tag, cls, text) {
    return appendRich(el(tag, cls), text);
  }

  function renderCard(q, removable) {
    var card = el('article', 'ex-q');
    card.id = 'q-' + q.id;
    card.setAttribute('data-qid', q.id);
    card.setAttribute('data-answer', q.answer.join(''));
    if (q.free) card.setAttribute('data-free', '');
    // A mock question has no year page and is on no chapter page: its header
    // names it as a mock question and its chapter chips open the chapter notes.
    if (q.mock) card.setAttribute('data-mock', '');
    var head = el('header', 'ex-q-head');
    var no = el('span', 'ex-q-no');
    if (q.mock) {
      no.appendChild(document.createTextNode(L('模擬題 ', 'Mock ', '모의 문제 ', '模擬問題 ') + q.id));
    } else {
      var link = el('a', null, L(q.year + ' 年第 ' + q.number + ' 題', 'Year ' + q.year + ' · Q' + q.number, q.year + '년 ' + q.number + '번',
      '民国' + q.year + '年 第' + q.number + '問'));
      link.href = EXAM_BASE + 'year-' + q.year + '#q-' + q.id;
      no.appendChild(link);
    }
    head.appendChild(no);
    var chips = el('span', 'ex-chips');
    if (q.mock) chips.appendChild(el('span', 'ex-mock-tag', MOCK_LABEL));
    q.fitz.forEach(function (c) {
      var chip = el('a', 'ex-chip', 'Ch.' + c);
      chip.href = EXAM_BASE + 'fitz-' + c + (q.mock ? '' : '#q-' + q.id);
      chips.appendChild(chip);
    });
    head.appendChild(chips);
    card.appendChild(head);
    // English page, translation still pending: the Chinese original, noted where it is
    // shown (zhIf tags each of its fields). A mock record is one unit: its explanation
    // follows its question.
    var zhQ = TR && !!q.pending;
    var zhE = TR && (!!q.expl_pending || (zhQ && !!q.mock));
    var zhT = TR && !!q.tm_pending;
    function pendingNote() {
      return el('p', 'ex-en-pending', EK('English translation pending; the Chinese original is shown.',
        '한국어 번역 준비 중입니다. 중국어 원문을 표시합니다.', '日本語訳は準備中です。中国語の原文を表示しています。'));
    }
    if (zhQ) card.appendChild(pendingNote());
    card.appendChild(zhIf(zhQ, richText('p', 'ex-stem', q.stem)));
    if (q.statements) {
      var ul = el('ul', 'ex-stmts');
      q.statements.forEach(function (s) {
        var li = el('li');
        li.appendChild(el('span', 'ex-stmt-id', s.id));
        appendRich(li, s.text);
        ul.appendChild(li);
      });
      card.appendChild(zhIf(zhQ, ul));
    }
    var fs = el('fieldset', 'ex-opts');
    fs.appendChild(el('legend', 'ex-sr', L('選項', 'Options', '보기', '選択肢')));
    Object.keys(q.options).forEach(function (k) {
      var label = el('label', 'ex-opt');
      label.setAttribute('data-key', k);
      if (q.answer.indexOf(k) !== -1) label.setAttribute('data-correct', '');
      var input = el('input');
      input.type = 'radio';
      input.name = 'ans-' + q.id;
      input.value = k;
      var keyEl = el('span', 'ex-opt-key', k);
      var textEl = zhIf(zhQ, richText('span', 'ex-opt-text', q.options[k]));
      keyEl.id = 'o-' + q.id + '-' + k;
      textEl.id = 't-' + q.id + '-' + k;
      input.setAttribute('aria-labelledby', keyEl.id + ' ' + textEl.id);
      label.appendChild(input);
      label.appendChild(keyEl);
      label.appendChild(textEl);
      fs.appendChild(label);
    });
    card.appendChild(fs);
    var actions = el('div', 'ex-actions');
    actions.appendChild(el('button', 'ex-submit', L('送出答案', 'Submit', '제출', '解答を送信')));
    actions.appendChild(el('button', 'ex-reset', L('重新作答', 'Try again', '다시 풀기', '解き直す')));
    if (removable) {
      var remove = el('button', 'ex-remove', L('移出錯題本', 'Remove from the wrong-answer list', '오답 노트에서 제거', '間違いノートから外す'));
      remove.addEventListener('click', function () {
        markWrong(q.id, false);
        // Re-render so the 「共 N 題錯題」 count and the empty state stay current.
        var list = document.getElementById('ex-review-list');
        if (list) renderReview(list); else card.remove();
      });
      actions.appendChild(remove);
    }
    actions.querySelectorAll('button').forEach(function (b) { b.type = 'button'; });
    actions.appendChild(el('span', 'ex-result'));
    card.appendChild(actions);
    var reveal = el('div', 'ex-reveal');
    var ans = el('p', 'ex-answer', q.mock ? L('答案（' + MOCK_LABEL + '）：', 'Answer (' + MOCK_LABEL.toLowerCase() + '): ', '정답(' + MOCK_LABEL + '): ',
    '解答（' + MOCK_LABEL + '）：')
      : L('官方答案：', 'Official answer: ', '공식 정답: ', '公式解答：'));
    ans.appendChild(el('strong', null, q.answer.join(LIST_SEP)));
    if (q.note) ans.appendChild(el('span', 'ex-flag', q.note));
    reveal.appendChild(ans);
    if (q.expl && zhE && !zhQ) reveal.appendChild(pendingNote());
    if (q.expl) {
      reveal.appendChild(zhIf(zhE, richText('p', 'ex-summary', q.expl.summary)));
      var items = el('ul', 'ex-items');
      q.expl.items.forEach(function (it) {
        var li = el('li', it.ok ? 'ex-ok' : 'ex-no');
        li.appendChild(el('span', 'ex-item-key', it.key));
        li.appendChild(zhIf(zhE, el('span', 'ex-item-label', it.label)));
        li.appendChild(zhIf(zhE, richText('span', 'ex-item-text', it.text)));
        li.appendChild(el('span', 'ex-item-refs', it.refs.join(L('；', '; ', '; ', '、'))));
        items.appendChild(li);
      });
      reveal.appendChild(items);
      (q.expl.flags || []).forEach(function (flag) {
        var note = zhIf(zhE, richText('p', 'ex-flag-note', flag));
        note.insertBefore(el('span', 'ex-flag-tag', L('附註', 'Note', '참고', '注記')), note.firstChild);
        reveal.appendChild(note);
      });
      if (q.expl.dispute) reveal.appendChild(disputeBlock(q.expl.dispute, zhE));
    } else {
      reveal.appendChild(el('p', 'ex-pending', L('詳解尚未整理。', 'No explanation yet.', '해설이 아직 정리되지 않았습니다.', '解説は準備中です。')));
    }
    // Last in the reveal, so quiz mode hides it with the answer (as on the static pages).
    if (q.tm) {
      if (zhT) reveal.appendChild(pendingNote());
      reveal.appendChild(zhIf(zhT, timeMachineBlock(q.tm, q.tm_pending)));  // pending: Chinese labels too
    }
    card.appendChild(reveal);
    wireQuestion(card);
    return card;
  }

  var DISPUTE_KINDS = KO ? {
    old: '구버전 개념', missing: '교과서에 언급 없음', conflict: '설명이 상충함',
    ambiguous: '보기가 모호함', typo: '문제 오기', figure: '그림 또는 표 누락'
  } : JA ? {
    old: '以前の考え方', missing: '教科書に記載なし', conflict: '資料間で相違',
    ambiguous: '選択肢があいまい', typo: '問題文の誤植', figure: '図または表の欠落'
  } : EN ? {
    old: 'outdated concept', missing: 'not in the textbooks', conflict: 'sources disagree',
    ambiguous: 'ambiguous options', typo: 'misprint in the question', figure: 'missing figure or table'
  } : {
    old: '舊版觀念', missing: '課本未提及', conflict: '說法矛盾',
    ambiguous: '選項模稜兩可', typo: '題目誤植', figure: '缺圖或缺表'
  };
  var DISPUTE_OTHER = L('疑義', 'disputed', '이의 제기', '疑義');
  var CJK = /[\u3400-\u9fff]/;
  // '考試答案：…' keeps its label bold, as on the static pages ('Exam answer: …' in English,
  // '試験の正答：…' in Japanese).
  function labelled(text) {
    var p = el('p');
    text = String(text);
    var e = text.indexOf(': ');
    if (TR && !JA && !CJK.test(text) && e > 0 && e <= 24 && text.slice(0, e).split(' ').length <= 4) {
      p.appendChild(el('strong', null, text.slice(0, e)));
      p.appendChild(document.createTextNode(': '));
      p.appendChild(richText('span', null, text.slice(e + 2)));
      return p;
    }
    var i = text.indexOf('：');
    if (i > 0 && i <= (JA ? 8 : 6)) {
      p.appendChild(el('strong', null, text.slice(0, i)));
      p.appendChild(document.createTextNode('：'));
      p.appendChild(richText('span', null, text.slice(i + 1)));
    } else {
      p.appendChild(richText('span', null, text));
    }
    return p;
  }
  function sourceList(sources, pending) {
    var ul = el('ul', 'ex-sources');
    ul.setAttribute('data-hans-script', 'late');  // zh-Hans: titles of cited documents, characters only (D-24)
    sources.forEach(function (src) {
      var li = el('li');
      var a = zhIf(pending, richText('a', null, src.title));
      a.href = src.url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      li.appendChild(a);
      li.appendChild(document.createTextNode((src.year ? L('（' + src.year + '）', ' (' + src.year + ')', ' (' + src.year + ')', '（' + src.year + '）') : '')
        + (src.pmid ? ' PMID ' + src.pmid : '')));
      ul.appendChild(li);
    });
    return ul;
  }
  function disputeBlock(d, pending) {
    var box = el('div', 'ex-dispute');
    box.appendChild(el('p', 'ex-dispute-h', L('⚠ 疑義題 · ', '⚠ Disputed question · ', '⚠ 이의 제기 문항 · ', '⚠ 疑義のある問題 · ') + (DISPUTE_KINDS[d.kind] || DISPUTE_OTHER)));
    box.appendChild(zhIf(pending, labelled(d.exam)));
    if (d.current) box.appendChild(zhIf(pending, labelled(d.current)));
    if (d.sources && d.sources.length) box.appendChild(sourceList(d.sources, pending));
    return box;
  }
  // 「考試當年 vs 現行觀念」, same markup as _gen_exam.timemachine_html.
  var TM_DIFF = '依現行觀念答案會不同';
  // The level is a fixed Chinese code in the data; translated pages show it translated.
  function tmLevel(level) {
    if (!TR) return level;
    if (KO) return level === TM_DIFF ? '현행 관점에서는 정답이 달라짐' : '정답에 영향 없음';
    if (JA) return level === TM_DIFF ? '現行の考え方では正解が異なる' : '正解に影響なし';
    return level === TM_DIFF ? 'Answer differs under the current view' : 'No effect on the answer';
  }
  function timeMachineBlock(tm, pending) {
    var box = el('div', 'ex-tm');
    // `en`: the page is translated and this record is too (labels in the page language).
    var en = TR && !pending;
    box.appendChild(el('p', 'ex-tm-h', en ? EK('Exam year vs current view', '출제 당시 vs 현행 관점', '出題当時 vs 現行の考え方') : '考試當年 vs 現行觀念'));
    var dl = el('dl', 'ex-tm-rows');
    (en ? (JA ? [['出題当時', tm.then], ['現行の考え方', tm.now], ['変わった時期', tm.changed]]
      : KO ? [['출제 당시', tm.then], ['현행 관점', tm.now], ['변경 시기', tm.changed]]
      : [['In the exam year', tm.then], ['Current view', tm.now], ['When it changed', tm.changed]])
      : [['考試當年', tm.then], ['現行觀念', tm.now], ['何時改變', tm.changed]]).forEach(function (row) {
      dl.appendChild(el('dt', null, row[0]));
      dl.appendChild(richText('dd', null, row[1]));
    });
    dl.appendChild(el('dt', null, en ? EK('Effect on the answer', '정답에 미치는 영향', '正解への影響') : '對答案的影響'));
    var impact = richText('dd', null, tm.answer_impact.note);
    impact.insertBefore(el('span', 'ex-tm-level ' + (tm.answer_impact.level === TM_DIFF ? 'ex-tm-diff' : 'ex-tm-same'),
      en ? tmLevel(tm.answer_impact.level) : tm.answer_impact.level), impact.firstChild);
    dl.appendChild(impact);
    box.appendChild(dl);
    box.appendChild(el('p', 'ex-tm-src-h', en ? EK('References', '참고문헌', '参考文献') : '參考文獻'));
    box.appendChild(sourceList(tm.sources || []));
    return box;
  }

  var mockPromise = null;
  // The practice page's 模擬考 bank (exam/mock-data.json), loaded only when used.
  function mockData() {
    if (!mockPromise) {
      var main = document.querySelector('[data-mock-data]');
      if (!main) return Promise.reject(new Error('no mock bank'));
      mockPromise = fetch(main.getAttribute('data-mock-data'), { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
      // A failed load is tried again on the next attempt.
      mockPromise.catch(function () { mockPromise = null; });
    }
    return mockPromise;
  }

  var dataPromise = null;
  function examData() {
    if (!dataPromise) {
      var main = document.querySelector('[data-exam-data]');
      var url = (main && main.getAttribute('data-exam-data')) || L('', '', '/ko', '/ja') + '/exam/exam-data.json';
      dataPromise = fetch(url, { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    }
    return dataPromise;
  }

  function renderReview(list) {
    examData().then(function (data) {
      var wrong = wrongSet();
      var byId = {};
      data.questions.forEach(function (q) { byId[q.id] = q; });
      while (list.firstChild) list.removeChild(list.firstChild);
      var rows = wrong.map(function (id) { return byId[id]; }).filter(Boolean);
      if (!rows.length) {
        list.appendChild(el('p', 'ex-pending', L('目前沒有錯題。到章節頁或年度考古卷切換「作答模式」作答，答錯的題目會出現在這裡。',
          'No wrong answers yet. Switch to quiz mode on a chapter page or a year\'s paper; questions answered wrong appear here.',
          '아직 오답이 없습니다. 챕터 페이지나 연도별 기출 페이지에서 "풀이 모드"로 전환해 풀면, 틀린 문제가 여기에 나타납니다.', '間違えた問題はまだありません。章ページまたは年度別過去問で「解答モード」に切り替えて解答すると、' +
          '間違えた問題がここに表示されます。')));
        return;
      }
      list.appendChild(el('p', 'ex-meta', L('共 ' + rows.length + ' 題錯題', rows.length + ' wrong answers', '오답 총 ' + rows.length + '문항', '間違えた問題は計' + rows.length + '問')));
      rows.forEach(function (q) { list.appendChild(renderCard(q, true)); });
    }).catch(function () {
      list.appendChild(el('p', 'ex-pending', L('題庫載入失敗，請重新整理頁面。', 'The questions could not be loaded; please reload the page.', '문제를 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.',
        '問題の読み込みに失敗しました。ページを再読み込みしてください。')));
    });
  }

  function csvCell(text) {
    return '"' + String(text).replace(/"/g, '""') + '"';
  }
  function htmlText(text) {
    return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/\[i\](.+?)\[\/i\]/g, '<i>$1</i>').replace(/\n/g, '<br>');
  }
  function ankiRows(questions) {
    return questions.map(function (q) {
      var front = htmlText(q.stem) + '<br>';
      (q.statements || []).forEach(function (s) { front += htmlText(s.id + ' ' + s.text) + '<br>'; });
      Object.keys(q.options).forEach(function (k) { front += htmlText('(' + k + ') ' + q.options[k]) + '<br>'; });
      front += '<small>' + L(q.year + ' 年第 ' + q.number + ' 題', 'Year ' + q.year + ' · Q' + q.number, q.year + '년 ' + q.number + '번', '民国' + q.year + '年 第' + q.number + '問') + '</small>';
      var back = L('答案：', 'Answer: ', '정답: ', '解答：') + q.answer.join(LIST_SEP)
        + (q.note ? htmlText(L('（' + q.note + '）', ' (' + q.note + ')', ' (' + q.note + ')', '（' + q.note + '）')) : '');
      var srcYear = function (src) { return src.year ? L('（' + src.year + '）', ' (' + src.year + ')', ' (' + src.year + ')', '（' + src.year + '）') : ''; };
      if (q.expl) {
        back += '<br>' + htmlText(q.expl.summary);
        q.expl.items.forEach(function (it) {
          back += '<br>' + htmlText(L(it.key + ' ' + it.label + '：' + it.text + '（' + it.refs.join('；') + '）',
            it.key + ' ' + it.label + ': ' + it.text + ' (' + it.refs.join('; ') + ')',
            it.key + ' ' + it.label + ': ' + it.text + ' (' + it.refs.join('; ') + ')', it.key + ' ' + it.label + '：' + it.text + '（' + it.refs.join('、') + '）'));
        });
        (q.expl.flags || []).forEach(function (flag) { back += '<br>' + htmlText(L('附註：', 'Note: ', '참고: ', '注記：') + flag); });
        var d = q.expl.dispute;
        if (d) {
          back += '<br>' + htmlText(L('⚠ 疑義題（' + (DISPUTE_KINDS[d.kind] || DISPUTE_OTHER) + '）',
            '⚠ Disputed question (' + (DISPUTE_KINDS[d.kind] || DISPUTE_OTHER) + ') ',
              '⚠ 이의 제기 문항(' + (DISPUTE_KINDS[d.kind] || DISPUTE_OTHER) + ') ', '⚠ 疑義のある問題（' + (DISPUTE_KINDS[d.kind] || DISPUTE_OTHER) + '）') + d.exam);
          if (d.current) back += '<br>' + htmlText(d.current);
          (d.sources || []).forEach(function (src) {
            back += '<br>' + htmlText(src.title + srcYear(src) + ' ' + src.url);
          });
        }
      }
      var tm = q.tm;
      if (tm) {
        var en = TR && !q.tm_pending;
        back += '<br>' + htmlText(en ? EK('Exam year vs current view', '출제 당시 vs 현행 관점', '出題当時 vs 現行の考え方') : '考試當年 vs 現行觀念');
        back += en && JA
          ? '<br>' + htmlText('出題当時：' + tm.then) + '<br>' + htmlText('現行の考え方：' + tm.now)
            + '<br>' + htmlText('変わった時期：' + tm.changed)
            + '<br>' + htmlText('正解への影響（' + tmLevel(tm.answer_impact.level) + '）：' + tm.answer_impact.note)
          : en && KO
          ? '<br>' + htmlText('출제 당시: ' + tm.then) + '<br>' + htmlText('현행 관점: ' + tm.now)
            + '<br>' + htmlText('변경 시기: ' + tm.changed)
            + '<br>' + htmlText('정답에 미치는 영향(' + tmLevel(tm.answer_impact.level) + '): ' + tm.answer_impact.note)
          : en
          ? '<br>' + htmlText('In the exam year: ' + tm.then) + '<br>' + htmlText('Current view: ' + tm.now)
            + '<br>' + htmlText('When it changed: ' + tm.changed)
            + '<br>' + htmlText('Effect on the answer (' + tmLevel(tm.answer_impact.level) + '): ' + tm.answer_impact.note)
          : '<br>' + htmlText('考試當年：' + tm.then) + '<br>' + htmlText('現行觀念：' + tm.now)
            + '<br>' + htmlText('何時改變：' + tm.changed)
            + '<br>' + htmlText('對答案的影響（' + tm.answer_impact.level + '）：' + tm.answer_impact.note);
        (tm.sources || []).forEach(function (src) {
          back += '<br>' + htmlText(src.title + srcYear(src) + ' ' + src.url);
        });
      }
      return csvCell(front) + ',' + csvCell(back);
    }).join('\n');
  }
  function download(name, text) {
    var blob = new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' });
    var a = el('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }

  function shuffle(list) {
    for (var i = list.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = list[i]; list[i] = list[j]; list[j] = tmp;
    }
    return list;
  }

  function initPractice(form, barApi) {
    var list = document.getElementById('ex-practice-list');
    var note = form.querySelector('.ex-build-note');
    var bar = document.querySelector('[data-exam-bar]');
    function setAll(checked) {
      form.querySelectorAll('input[name=ex-year]').forEach(function (box) { box.checked = checked; });
    }
    form.querySelector('.ex-years-all').addEventListener('click', function () { setAll(true); });
    form.querySelector('.ex-years-none').addEventListener('click', function () { setAll(false); });
    // 模擬考: the paper comes from the mock bank and the year selection is off.
    var mockBox = form.querySelector('input[name=ex-mock]');
    var yearSet = form.querySelector('.ex-year-set');
    function syncMock() {
      if (yearSet) yearSet.disabled = !!(mockBox && mockBox.checked);
    }
    if (mockBox) mockBox.addEventListener('change', syncMock);
    syncMock();
    // 章節: every chapter, or the chapters ticked in the list.
    var pick = form.querySelector('.ex-chap-pick');
    var chapBoxes = Array.prototype.slice.call(form.querySelectorAll('input[name=ex-chap]'));
    function chosen(name) {
      var box = Array.prototype.slice.call(form.querySelectorAll('input[name=' + name + ']'))
        .filter(function (b) { return b.checked; })[0];
      return box ? box.value : 'all';
    }
    function pickedChapters() {
      return chapBoxes.filter(function (box) { return box.checked; }).map(function (box) { return Number(box.value); });
    }
    function syncChapters() {
      if (!pick) return;
      pick.hidden = chosen('ex-scope') !== 'pick';
      var n = pickedChapters().length;
      form.querySelector('.ex-chap-count').textContent = n ? L('已選 ' + n + ' 章', n + ' chapters chosen', n + '개 챕터 선택', n + '章を選択中')
        : L('尚未選章節', 'No chapter chosen', '선택한 챕터 없음', '章が未選択です');
      form.querySelectorAll('.ex-chap-list').forEach(function (group) {
        var boxes = Array.prototype.slice.call(group.querySelectorAll('input[name=ex-chap]'));
        var on = boxes.filter(function (box) { return box.checked; }).length;
        var label = form.querySelector('[data-part-picked="' + group.getAttribute('data-part') + '"]');
        if (label) label.textContent = on ? L('（已選 ' + on + '／' + boxes.length + ' 章）', '(' + on + ' of ' + boxes.length + ' chapters chosen)', '(' + on + '/' + boxes.length + '개 챕터 선택)',
          '（' + boxes.length + '章中' + on + '章を選択中）')
          : L('（' + boxes.length + ' 章）', '(' + boxes.length + ' chapters)', '(' + boxes.length + '개 챕터)', '（' + boxes.length + '章）');
      });
    }
    form.querySelectorAll('input[name=ex-scope]').forEach(function (box) { box.addEventListener('change', syncChapters); });
    chapBoxes.forEach(function (box) { box.addEventListener('change', syncChapters); });
    form.querySelectorAll('.ex-part-all').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var boxes = Array.prototype.slice.call(btn.closest('.ex-chap-list').querySelectorAll('input[name=ex-chap]'));
        var every = boxes.every(function (box) { return box.checked; });
        boxes.forEach(function (box) { box.checked = !every; });
        syncChapters();
      });
    });
    var chapNone = form.querySelector('.ex-chap-none');
    if (chapNone) {
      chapNone.addEventListener('click', function () {
        chapBoxes.forEach(function (box) { box.checked = false; });
        syncChapters();
      });
    }
    syncChapters();
    // 作答狀況, from the latest recorded answer (mock questions keep their own records).
    function statusTest(status, mock) {
      var map = mock ? load(MOCK_PROGRESS_KEY, {}) : progressMap();
      if (!isMap(map)) map = {};
      return function (q) {
        var rec = own(map, q.id) && Array.isArray(map[q.id]) ? map[q.id] : null;
        if (status === 'new') return !rec;
        if (status === 'wrong') return !!rec && !rec[0];
        if (status === 'todo') return !rec || !rec[0];
        return true;
      };
    }
    var summary = buildAnswerBar(null, '');
    summary.hidden = true;
    list.parentNode.insertBefore(summary, list);
    function show(pool, mock) {
      while (list.firstChild) list.removeChild(list.firstChild);
      if (mock) {
        list.appendChild(el('p', 'ex-mock-notice', L('以下為' + MOCK_LABEL + '：依 Fitzpatrick 與 McKee 新撰寫，' +
          '並非臺灣皮膚科醫學會的歷屆試題；作答紀錄不計入考古題統計與錯題本。',
          'The questions below are practice questions, newly written from Fitzpatrick and McKee, not past questions of the ' +
          'Taiwanese Dermatological Association; their attempts do not count toward past-question statistics or the wrong-answer list.',
          '아래는 모의 문제입니다. Fitzpatrick과 McKee를 바탕으로 새로 작성한 문제이며, 대만피부과학회(Taiwanese Dermatological Association)의 ' +
          '기출 문제가 아닙니다. 풀이 기록은 기출 통계와 오답 노트에 반영되지 않습니다.',
          '以下は模擬問題です（公式の過去問ではありません）。Fitzpatrick と McKee をもとに新たに作成した問題で、' +
          '台湾皮膚科医学会の過去問ではありません。解答記録は過去問の統計と間違いノートには反映されません。')));
      }
      pool.forEach(function (q, i) {
        var card = renderCard(q, false);
        var no = card.querySelector('.ex-q-no');
        if (no) no.insertBefore(document.createTextNode((i + 1) + '. '), no.firstChild);
        list.appendChild(card);
      });
      if (bar) bar.hidden = false;
      summary.hidden = false;
    }
    // Each click on 產生試卷 takes a number, before its choices are checked; the
    // two banks load independently, so a request that finishes after a newer
    // click (valid or not) is dropped instead of replacing the paper on screen.
    var buildSeq = 0;
    form.querySelector('.ex-build').addEventListener('click', function () {
      var seq = ++buildSeq;
      var mock = !!(mockBox && mockBox.checked);
      var years = [];
      form.querySelectorAll('input[name=ex-year]:checked').forEach(function (box) { years.push(Number(box.value)); });
      if (!mock && !years.length) { note.textContent = L('請至少選一個年份', 'Choose at least one year', '연도를 하나 이상 선택하세요', '年を1つ以上選択してください'); return; }
      var chapters = chosen('ex-scope') === 'pick' ? pickedChapters() : null;
      if (chapters && !chapters.length) { note.textContent = L('請至少選一章', 'Choose at least one chapter', '챕터를 하나 이상 선택하세요', '章を1つ以上選択してください'); return; }
      var status = chosen('ex-status');
      var count = Number(form.querySelector('select[name=ex-count]').value);
      var order = form.querySelector('input[name=ex-order]:checked').value;
      note.textContent = L('題目載入中…', 'Loading questions…', '문제를 불러오는 중…', '問題を読み込み中…');
      (mock ? mockData() : examData()).then(function (data) {
        if (seq !== buildSeq) return;
        var pool = mock ? data.questions.slice()
          : data.questions.filter(function (q) { return years.indexOf(q.year) !== -1; });
        if (chapters) {
          pool = pool.filter(function (q) {
            return (q.fitz || []).some(function (n) { return chapters.indexOf(n) !== -1; });
          });
        }
        pool = pool.filter(statusTest(status, mock));
        var found = pool.length;
        if (!found) {
          // Nothing is replaced: a paper already on screen stays as it is.
          note.textContent = L('沒有符合條件的題目，請放寬' + (mock ? '' : '年份、') + '章節或作答狀況',
            'No questions match; widen the ' + (mock ? '' : 'years, ') + 'chapters or attempt status',
              '조건에 맞는 문제가 없습니다. ' + (mock ? '' : '연도, ') + '챕터 또는 풀이 상태 조건을 넓혀 보세요', '条件に合う問題がありません。' + (mock ? '' : '年、') + '章または解答状況の条件を広げてください');
          return;
        }
        if (order === 'random') shuffle(pool);
        if (count > 0) pool = pool.slice(0, count);
        // Cards read paper.sel/done when wired, so the paper exists first.
        var fresh = {
          start: Date.now(), ids: pool.map(function (q) { return q.id; }), sel: {}, done: {}
        };
        if (mock) fresh.mock = true;
        beginPaper('practice', fresh);
        show(pool, mock);
        note.textContent = L('共 ' + pool.length + ' 題' + (mock ? MOCK_LABEL : '') +
          (found < count ? '（符合條件的只有 ' + found + ' 題）' : '') + '，計時開始',
          pool.length + (mock ? ' practice questions' : ' questions') +
          (found < count ? ' (only ' + found + ' match)' : '') + '; the timer has started',
          '총 ' + pool.length + '문항' + (mock ? ' (' + MOCK_LABEL + ')' : '') +
          (found < count ? ' (조건에 맞는 문제는 ' + found + '문항뿐)' : '') + ', 타이머 시작',
          '全' + pool.length + '問' + (mock ? '（' + MOCK_LABEL + '）' : '') +
          (found < count ? '（条件に合う問題は' + found + '問のみ）' : '') + '。タイマーを開始しました');
        barApi.start(paper.start);
        setOnlyTodo(false);
        updateAnswerBar();
        list.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }).catch(function () {
        if (seq === buildSeq) note.textContent = L('題庫載入失敗，請重新整理頁面。', 'The questions could not be loaded; please reload the page.', '문제를 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.',
          '問題の読み込みに失敗しました。ページを再読み込みしてください。');
      });
    });
    // A paper generated earlier and not handed in yet continues where it was.
    var saved = loadPaper('practice');
    if (!saved || !Array.isArray(saved.ids) || !saved.ids.length) return;
    note.textContent = L('載入上次未交卷的試卷…', 'Loading the paper you have not handed in…', '지난번에 제출하지 않은 시험지를 불러오는 중…', '前回未提出の試験を読み込み中…');
    var savedMock = saved.mock === true;
    if (savedMock && mockBox) { mockBox.checked = true; syncMock(); }
    var resumeSeq = buildSeq;
    // A message from a later click on 產生試卷 is kept.
    function say(text) { if (buildSeq === resumeSeq) note.textContent = text; }
    (savedMock ? mockData() : examData()).then(function (data) {
      // A new paper was generated meanwhile (one still loading, or a click that
      // matched nothing, does not keep the saved paper off the screen).
      if (paper) return;
      // Another tab may have handed it in or saved to it while the data loaded.
      saved = loadPaper('practice');
      if (!saved || !Array.isArray(saved.ids) || !saved.ids.length) { say(''); return; }
      if ((saved.mock === true) !== savedMock) { say(L('試卷已在其他分頁更換，請重新整理頁面。', 'The paper was replaced in another tab; please reload the page.', '다른 탭에서 시험지가 교체되었습니다. 페이지를 새로 고쳐 주세요.',
        '別のタブで試験が入れ替えられました。ページを再読み込みしてください。')); return; }
      var byId = {};
      data.questions.forEach(function (q) { byId[q.id] = q; });
      var pool = saved.ids.map(function (id) { return byId[id]; }).filter(Boolean);
      paperKey = 'practice';
      paper = saved;
      if (!pool.length) { endPaper(); say(''); return; }
      show(pool, savedMock);
      restoreFromPaper(pageCards());
      // The timer continues from where the page was left, not from the wall clock.
      var away = typeof saved.seen === 'number' ? Math.max(0, Date.now() - saved.seen) : 0;
      savePaper(function (p) { p.start += away; });
      if (paper) barApi.start(paper.start);
      updateAnswerBar();
      say(L('已接續上次未交卷的試卷（共 ' + pool.length + ' 題）。按「產生試卷並開始計時」會改出一份新的試卷。',
        'Continuing the paper you had not handed in (' + pool.length + ' questions). "Build the paper and start the timer" makes a new one.',
        '지난번에 제출하지 않은 시험지를 이어서 진행합니다(총 ' + pool.length + '문항). "시험지 생성 및 타이머 시작"을 누르면 새 시험지가 만들어집니다.',
          '前回未提出の試験を引き継ぎました（全' + pool.length + '問）。「試験問題を作成してタイマーを開始」を押すと、' +
          '新しい試験が作成されます。'));
    }).catch(function () {
      say(L('題庫載入失敗，請重新整理頁面。', 'The questions could not be loaded; please reload the page.', '문제를 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.', '問題の読み込みに失敗しました。ページを再読み込みしてください。'));
    });
  }

  // ---------------------------------------------------------- reading coverage
  var READ_FULL_PCT = 75;     // coverage that counts as one finished round
  var DWELL_MIN = 5000;       // ms a section must stay on screen: 50 ms per character,
  var DWELL_MAX = 30000;      // but never less than 5 s or more than 30 s
  var DWELL_PER_CHAR = 50;
  var DWELL_TICK = 1000;
  var DONE_KEEP = 20;

  // A stored record, checked and copied; null when its shape is wrong.
  function normReading(rec) {
    if (!isMap(rec)) return null;
    function whole(v, max) { return typeof v === 'number' && isFinite(v) && v >= 0 && v <= max && Math.floor(v) === v; }
    if (!whole(rec.r, 100000) || !whole(rec.pct, 100)) return null;
    if (typeof rec.t !== 'number' || !isFinite(rec.t) || rec.t < 0) return null;
    if (!isMap(rec.seen) || !Array.isArray(rec.done)) return null;
    var seen = {};
    Object.keys(rec.seen).forEach(function (id) {
      if (rec.seen[id] === 1 && /^[a-z0-9-]{1,80}$/.test(id)) seen[id] = 1;
    });
    var done = rec.done.filter(function (x) { return typeof x === 'number' && isFinite(x) && x >= 0; }).slice(-DONE_KEEP);
    // g: generation id of the record ('' for one written before ids existed;
    // the next write gives it one).
    var g = typeof rec.g === 'string' && /^[a-z0-9]{1,40}$/.test(rec.g) ? rec.g : '';
    return { g: g, r: rec.r, seen: seen, pct: rec.pct, t: rec.t, done: done };
  }
  // { 'fitz-52': record } with every malformed entry left out.
  function readingMap() {
    var all = load(READING_KEY, {});
    var out = {};
    if (!isMap(all)) return out;
    Object.keys(all).forEach(function (key) {
      if (!/^fitz-\d+$/.test(key)) return;
      var rec = normReading(all[key]);
      if (rec) out[key] = rec;
    });
    return out;
  }
  // Replace one chapter's record, leaving every other entry exactly as stored.
  function saveReading(slug, rec) {
    var all = load(READING_KEY, {});
    if (!isMap(all)) all = {};
    all[slug] = rec;
    return store(READING_KEY, all);
  }

  // Chapter page: time on screen per note section -> coverage of the notes.
  // Only a visible tab counts; nothing runs unless a section is on screen.
  //
  // Several tabs may show the same chapter, so a page never writes back a copy
  // of the record it loaded. It remembers only `pending` (section ids it saw
  // read since its last sync) and `baseG` (the generation id of the record it
  // last synced with). sync() re-reads the stored record, merges the pending
  // ids into it and writes the result; a record that was reset or recreated
  // elsewhere (different g) is adopted as it is and the pending ids dropped.
  function initReading(slug) {
    var status = document.getElementById('ex-reading');
    var nodes = document.querySelectorAll('.ex-notes section.ex-note[id]');
    if (!slug || !status || !nodes.length || !window.IntersectionObserver || !storageWorks()) return;

    var secs = [], byId = {}, total = 0;
    nodes.forEach(function (node) {
      if (own(byId, node.id)) return;
      var w = parseInt(node.getAttribute('data-w'), 10);
      if (!(w >= 1)) w = 1;
      var sec = { el: node, id: node.id, w: w, need: Math.min(DWELL_MAX, Math.max(DWELL_MIN, DWELL_PER_CHAR * w)), ms: 0 };
      secs.push(sec);
      byId[sec.id] = sec;
      total += w;
    });

    function newGeneration() {
      return Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    }
    function freshRecord(g) {
      return { g: g, r: 0, seen: {}, pct: 0, t: Date.now(), done: [] };
    }
    // Only the sections of this page count towards coverage.
    function coverage(seen) {
      var sum = 0;
      secs.forEach(function (sec) { if (own(seen, sec.id)) sum += sec.w; });
      return Math.round(100 * sum / total);
    }
    function onPage(record) {
      var seen = {};
      Object.keys(record.seen).forEach(function (id) { if (own(byId, id)) seen[id] = 1; });
      return { g: record.g, r: record.r, seen: seen, pct: coverage(seen), t: record.t, done: record.done.slice() };
    }
    function stored() { return readingMap()[slug] || null; }
    function resetTimers() { secs.forEach(function (sec) { sec.ms = 0; }); }

    var pending = {};          // ids read since the last sync
    var first = stored();
    var baseG = first ? first.g : null;   // null: the chapter had no record when loaded
    var rec = first ? onPage(first) : freshRecord('');  // what the status line shows

    var line = el('span', 'ex-reading-text');
    var reset = el('button', 'ex-reading-reset', L('重設本章閱讀紀錄', 'Reset reading record for this chapter', '이 챕터 읽기 기록 초기화', 'この章の閲覧記録をリセット'));
    reset.type = 'button';
    status.appendChild(line);
    status.appendChild(reset);
    function render() {
      var text = L('本章重點：第 ' + (rec.r + 1) + ' 輪，已讀 ' + rec.pct + '%' + (rec.r >= 1 ? '（已讀完 ' + rec.r + ' 次）' : ''),
        'Chapter notes: round ' + (rec.r + 1) + ', ' + rec.pct + '% read' + (rec.r >= 1 ? ' (finished ' + rec.r + (rec.r === 1 ? ' time)' : ' times)') : ''),
        '챕터 핵심 정리: ' + (rec.r + 1) + '회독, ' + rec.pct + '% 읽음' + (rec.r >= 1 ? ' (' + rec.r + '회 완독)' : ''),
          'この章の要点：' + (rec.r + 1) + '周目、' + rec.pct + '%読了' + (rec.r >= 1 ? '（読了' + rec.r + '回）' : ''));
      if (line.textContent !== text) line.textContent = text;
    }
    render();
    status.hidden = false;

    // Show the stored record (null: none) without writing anything. Reads of
    // this page that predate a reset or recreation elsewhere are dropped.
    function adopt(record) {
      var next = record ? onPage(record) : freshRecord('');
      var forgotten = record ? (baseG !== null && record.g !== baseG) : baseG !== null;
      if (forgotten) pending = {};
      if (forgotten || next.r !== rec.r) resetTimers();
      baseG = record ? record.g : null;
      rec = next;
      render();
    }
    function sync() {
      if (!Object.keys(pending).length) return;
      var latest = stored();
      if (latest && baseG !== null && latest.g !== baseG) { adopt(latest); return; }
      var base, apply = true;
      if (latest) {
        base = latest;
      } else {
        base = freshRecord(newGeneration());
        apply = baseG === null;  // storage was cleared since we loaded: those reads are not trusted
      }
      if (!base.g) base.g = newGeneration();  // a record from before generation ids
      if (apply) Object.keys(pending).forEach(function (id) { if (own(byId, id)) base.seen[id] = 1; });
      base = onPage(base);
      var finished = apply && base.pct >= READ_FULL_PCT;
      if (finished) {
        base.r += 1;
        base.done.push(Date.now());
        if (base.done.length > DONE_KEEP) base.done = base.done.slice(-DONE_KEEP);
        base.seen = {};
        base.pct = 0;
      }
      base.t = Date.now();
      if (!saveReading(slug, base)) return;  // keep the pending ids for the next try
      var changedRound = base.r !== rec.r;
      baseG = base.g;
      pending = {};
      rec = base;
      render();
      if (finished || changedRound) resetTimers();
      if (finished) showToast(L('本章重點第 ' + rec.r + ' 輪讀完 ✓', 'Chapter notes round ' + rec.r + ' finished ✓', '챕터 핵심 정리 ' + rec.r + '회독 완료 ✓', 'この章の要点' + rec.r + '周目を読了 ✓'));
    }

    var active = [], timer = null, last = 0;
    function unseen(sec) { return !own(rec.seen, sec.id) && !own(pending, sec.id); }
    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
    }
    function start() {
      if (timer || document.visibilityState !== 'visible' || !active.some(unseen)) return;
      last = Date.now();
      timer = setInterval(tick, DWELL_TICK);
    }
    // At least half of the section, or half of the window's height, is on screen.
    function inView(sec, vh) {
      var r = sec.el.getBoundingClientRect();
      if (!(r.height > 0)) return false;
      var shown = Math.max(0, Math.min(r.bottom, vh) - Math.max(r.top, 0));
      return shown >= r.height * 0.5 || shown >= vh * 0.5;
    }
    function tick() {
      if (document.visibilityState !== 'visible') { stop(); return; }
      var now = Date.now();
      var dt = Math.min(Math.max(now - last, 0), 2500);  // a stalled timer is not reading time
      last = now;
      var vh = window.innerHeight || document.documentElement.clientHeight || 0;
      var waiting = false;
      active.slice().forEach(function (sec) {
        if (!unseen(sec)) return;
        waiting = true;
        if (!inView(sec, vh)) return;
        sec.ms += dt;
        if (sec.ms >= sec.need) { pending[sec.id] = 1; sync(); }
      });
      if (!waiting) stop();
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        var sec = null;
        for (var i = 0; i < secs.length; i++) if (secs[i].el === entry.target) { sec = secs[i]; break; }
        if (!sec) return;
        var at = active.indexOf(sec);
        if (entry.isIntersecting) { if (at < 0) active.push(sec); }
        else if (at >= 0) active.splice(at, 1);
      });
      start();
    });
    secs.forEach(function (sec) { io.observe(sec.el); });

    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible') { adopt(stored()); start(); }
      else { stop(); sync(); }
    });
    window.addEventListener('pagehide', sync);
    // Another tab changed the record: show it (nothing is written here).
    window.addEventListener('storage', function (event) {
      if (event.key !== null && event.key !== READING_KEY) return;
      adopt(stored());
      start();
    });

    reset.addEventListener('click', function () {
      var ok = false;
      try { ok = window.confirm(L('重設本章的閱讀次數與進度？作答紀錄不受影響。', 'Reset the reading rounds and progress for this chapter? Your answers are not affected.', '이 챕터의 읽기 횟수와 진행률을 초기화할까요? 풀이 기록에는 영향이 없습니다.',
        'この章の閲覧回数と進捗をリセットしますか？解答記録には影響しません。')); } catch (e) { ok = false; }
      if (!ok) return;
      // A new generation, so tabs that still hold older reads cannot revive them.
      var fresh = freshRecord(newGeneration());
      saveReading(slug, fresh);
      pending = {};
      baseG = fresh.g;
      rec = fresh;
      resetTimers();
      render();
      start();
    });
  }
  // Small status toast in the look of the reading-place hint; closes itself.
  function showToast(text) {
    var box = el('div', 'ex-resume ex-toast');
    box.setAttribute('role', 'status');
    // Sit above the reading-place hint while that is still showing.
    if (document.querySelector('.ex-resume')) box.classList.add('ex-resume-up');
    box.appendChild(el('span', 'ex-resume-text', text));
    var close = el('button', 'ex-resume-close', '×');
    close.type = 'button';
    close.setAttribute('aria-label', L('關閉提示', 'Close', '닫기', '通知を閉じる'));
    box.appendChild(close);
    var timer = setTimeout(dismiss, 6000);
    function dismiss() { clearTimeout(timer); box.remove(); }
    close.addEventListener('click', dismiss);
    document.body.appendChild(box);
  }

  // Hub: per-chapter progress from this browser's storage (static cells show —).
  // Without working storage nothing could be saved, so the placeholders stay
  // and the controls stay disabled rather than accepting edits that vanish.
  function storageWorks() {
    try {
      var probe = '__dnExamProbe';
      localStorage.setItem(probe, '1');
      localStorage.removeItem(probe);
      return true;
    } catch (e) { return false; }
  }
  function saveRead(value) {
    try { localStorage.setItem(READ_KEY, JSON.stringify(value)); return true; } catch (e) { return false; }
  }
  function readMap() {
    var read = load(READ_KEY, {});
    return read && typeof read === 'object' && !Array.isArray(read) ? read : {};
  }
  function day(ms) {
    var d = new Date(ms);
    return d.getFullYear() + '/' + (d.getMonth() + 1) + '/' + d.getDate();
  }
  function progressSummary() {
    var el2 = document.getElementById('ex-progress-summary');
    if (!el2) return;
    var map = progressMap();
    var answered = 0, right = 0;
    Object.keys(map).forEach(function (id) {
      if (Array.isArray(map[id])) { answered += 1; if (map[id][0]) right += 1; }
    });
    var total = document.querySelector('[data-exam-total]');
    var totalCount = total ? Number(total.getAttribute('data-exam-total')) : 0;
    el2.textContent = L('已作答 ' + answered + (totalCount ? ' / ' + totalCount : '') + ' 題' +
      (answered ? '，正確率 ' + Math.round(100 * right / answered) + '%' : '') +
      '，課本已讀完 ' + Object.keys(readMap()).length + ' 章',
      answered + (totalCount ? ' / ' + totalCount : '') + ' questions answered' +
      (answered ? ', accuracy ' + Math.round(100 * right / answered) + '%' : '') +
      ', ' + Object.keys(readMap()).length + ' textbook chapters read',
      '풀이 ' + answered + (totalCount ? ' / ' + totalCount : '') + '문항' +
      (answered ? ', 정답률 ' + Math.round(100 * right / answered) + '%' : '') +
      ', 교과서 완독 ' + Object.keys(readMap()).length + '개 챕터',
        '解答済み' + answered + (totalCount ? '／' + totalCount : '') + '問' +
        (answered ? '、正答率' + Math.round(100 * right / answered) + '%' : '') +
        '、教科書は' + Object.keys(readMap()).length + '章を読了');
    var noteRows = document.querySelectorAll('.ex-progress tbody tr[data-notes]');
    if (noteRows.length) {
      var reading = readingMap();
      var once = 0, twice = 0;
      noteRows.forEach(function (row) {
        var key = 'fitz-' + row.getAttribute('data-ch');
        var rec = own(reading, key) ? reading[key] : null;
        if (rec && rec.r >= 1) once += 1;
        if (rec && rec.r >= 2) twice += 1;
      });
      el2.textContent += L('，重點已讀完 ' + once + '／' + noteRows.length + ' 章（其中 ' + twice + ' 章 2 次以上）',
        ', notes read through in ' + once + ' of ' + noteRows.length + ' chapters (' + twice + ' of them twice or more)',
          ', 핵심 정리 완독 ' + once + '/' + noteRows.length + '개 챕터 (그중 ' + twice + '개 챕터는 2회 이상)', '、章の要点は' + noteRows.length + '章中' + once + '章を読了（うち' + twice + '章は2回以上）');
    }
  }
  // 閱讀 cell of a chapter with notes: ✓rounds badge, coverage bar and percentage.
  function fillReading(cell, rec) {
    var r = rec ? rec.r : 0;
    var pct = rec ? rec.pct : 0;
    var row = cell.closest('tr');
    row.setAttribute('data-r', String(r));
    row.setAttribute('data-rpct', String(pct));
    while (cell.firstChild) cell.removeChild(cell.firstChild);
    var wrap = el('span', 'ex-rd');
    if (r >= 1) {
      var badge = el('span', 'ex-rd-badge', '✓' + r);
      badge.setAttribute('role', 'img');
      badge.setAttribute('aria-label', L('讀完 ' + r + ' 次', 'Read through ' + r + ' times', '완독 ' + r + '회', '読了' + r + '回'));
      badge.title = L('讀完 ' + r + ' 次', 'Read through ' + r + ' times', '완독 ' + r + '회', '読了' + r + '回');
      wrap.appendChild(badge);
    }
    // Bar and percentage stay together; on a narrow cell the badge sits above them.
    var meter = el('span', 'ex-rd-meter');
    var bar = el('span', 'ex-rd-bar');
    bar.setAttribute('aria-hidden', 'true');
    var fill = el('span', 'ex-rd-fill');
    fill.style.width = pct + '%';
    bar.appendChild(fill);
    meter.appendChild(bar);
    meter.appendChild(el('span', 'ex-rd-pct', pct + '%'));
    wrap.appendChild(meter);
    cell.appendChild(wrap);
  }
  // 出題頻率 table: a ✓rounds badge after the chapter link once its notes have
  // been read through at least once on this device; none for 0 rounds.
  function fillRankBadges(reading) {
    document.querySelectorAll('#ex-rank tbody tr[data-ch]').forEach(function (row) {
      var ch = row.getAttribute('data-ch') || '';
      var slug = 'fitz-' + ch;
      var r = /^\d+$/.test(ch) && own(reading, slug) ? reading[slug].r : 0;
      var cell = row.querySelector('td');
      if (!cell) return;
      var old = cell.querySelector('.ex-rd-badge');
      if (old) old.parentNode.removeChild(old);
      if (r < 1) return;
      var badge = el('span', 'ex-rd-badge', '✓' + r);
      badge.setAttribute('role', 'img');
      badge.setAttribute('aria-label', L('讀完 ' + r + ' 次', 'Read through ' + r + ' times', '완독 ' + r + '회', '読了' + r + '回'));
      badge.title = L('讀完 ' + r + ' 次', 'Read through ' + r + ' times', '완독 ' + r + '회', '読了' + r + '回');
      cell.appendChild(badge);
    });
  }
  // Fill every row from storage; safe to repeat (back-forward cache restores).
  // A row counts only the answers given on that chapter's own page.
  function refreshProgress() {
    var all = chapterProgressAll();
    var read = readMap();
    var reading = readingMap();
    document.querySelectorAll('.ex-progress tbody tr').forEach(function (row) {
      var ids = (row.getAttribute('data-qids') || '').split(',').filter(Boolean);
      var ch = row.getAttribute('data-ch') || '';
      var slug = 'fitz-' + ch;
      var map = /^\d+$/.test(ch) && own(all, slug) && isMap(all[slug]) ? all[slug] : {};
      var done = 0, ok = 0, last = 0;
      ids.forEach(function (id) {
        var rec = own(map, id) ? map[id] : null;
        if (!Array.isArray(rec)) return;
        done += 1;
        if (rec[0]) ok += 1;
        if (typeof rec[1] === 'number' && rec[1] > last) last = rec[1];
      });
      var acc = done ? Math.round(100 * ok / done) : null;
      row.setAttribute('data-done', String(done));
      row.setAttribute('data-acc', acc === null ? '' : String(acc));
      row.querySelector('.ex-pg-done').textContent = ids.length ? done + ' / ' + ids.length : '—';
      var accCell = row.querySelector('.ex-pg-acc');
      accCell.textContent = acc === null ? '—' : acc + '%';
      accCell.classList.toggle('ex-pg-low', acc !== null && acc < 60);
      row.querySelector('.ex-pg-date').textContent = last ? day(last) : '—';
      var readingCell = row.querySelector('.ex-pg-reading');
      if (readingCell && row.hasAttribute('data-notes')) fillReading(readingCell, own(reading, slug) ? reading[slug] : null);
      var box = row.querySelector('.ex-pg-read');
      box.disabled = false;
      box.checked = Object.prototype.hasOwnProperty.call(read, row.getAttribute('data-ch'));
    });
    fillRankBadges(reading);
    progressSummary();
    var sort = document.querySelector('.ex-progress-sort');
    if (sort && sort.value !== 'order') sortProgress(sort.value);
  }
  function sortProgress(mode) {
    document.querySelectorAll('.ex-progress').forEach(function (table) {
      var tbody = table.querySelector('tbody');
      var rows = Array.prototype.slice.call(tbody.rows);
      rows.sort(function (a, b) {
        var oa = Number(a.getAttribute('data-order')), ob = Number(b.getAttribute('data-order'));
        if (mode === 'todo') {
          var da = Number(a.getAttribute('data-done')), db = Number(b.getAttribute('data-done'));
          return (da === 0) === (db === 0) ? oa - ob : (da === 0 ? -1 : 1);
        }
        if (mode === 'reading') {
          // Chapters with notes first: fewest finished rounds, then lowest coverage.
          var na = a.hasAttribute('data-notes'), nb = b.hasAttribute('data-notes');
          if (na !== nb) return na ? -1 : 1;
          if (!na) return oa - ob;
          return (Number(a.getAttribute('data-r')) || 0) - (Number(b.getAttribute('data-r')) || 0) ||
            (Number(a.getAttribute('data-rpct')) || 0) - (Number(b.getAttribute('data-rpct')) || 0) || oa - ob;
        }
        if (mode === 'low') {
          var aa = a.getAttribute('data-acc'), ab = b.getAttribute('data-acc');
          if (aa === '' && ab === '') return oa - ob;
          if (aa === '') return 1;
          if (ab === '') return -1;
          return Number(aa) - Number(ab) || oa - ob;
        }
        return oa - ob;
      });
      rows.forEach(function (row) { tbody.appendChild(row); });
    });
  }
  // /exam/slides: one search box filters every table on the page; the select
  // narrows the 626-item list to items the slide questions did or did not ask.
  function initSlides(tools) {
    var input = document.getElementById('sl-q');
    var state = document.getElementById('sl-state');
    var status = tools.querySelector('.sl-status');
    var empty = document.querySelector('.sl-empty');
    var filter = document.querySelector('.sl-filter');
    var rows = Array.prototype.slice.call(document.querySelectorAll('.sl-table tr[data-s]'));
    var chapters = Array.prototype.slice.call(document.querySelectorAll('.sl-ch'));
    var hy = document.getElementById('sl-hy');
    tools.hidden = false;
    if (filter) filter.hidden = false;
    // reveal: the diagnosis search or the 3-year filter changed (not the 626-list select).
    function apply(reveal) {
      var terms = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      var want = state ? state.value : '';
      var hyOn = !!(hy && hy.checked);
      var shown = { dx: 0, list: 0, culture: 0, photo: 0 };
      rows.forEach(function (tr) {
        var text = tr.getAttribute('data-s');
        var ok = terms.every(function (t) { return text.indexOf(t) !== -1; });
        var inList = !!tr.closest('.sl-list');
        if (ok && inList && want) {
          var tested = tr.getAttribute('data-state') === 'slide';
          ok = want === 'slide' ? tested : !tested;
        }
        // 只看考過 3 年以上: applies to the two diagnosis tables (rows carry data-n = years asked).
        if (ok && hyOn && tr.hasAttribute('data-n') && +tr.getAttribute('data-n') < 3) ok = false;
        tr.hidden = !ok;
        // A study card (or its load error) follows its diagnosis row in and out of the filter.
        var btn = tr.querySelector('.sl-card-btn');
        for (var extra = tr.nextElementSibling; extra && !extra.hasAttribute('data-s') && !extra.classList.contains('sl-grp');
             extra = extra.nextElementSibling) {
          extra.hidden = !ok || (extra.classList.contains('sl-card-row') &&
                                 !(btn && btn.getAttribute('aria-expanded') === 'true'));
        }
        if (!ok) return;
        if (inList) shown.list += 1;
        else if (tr.closest('[aria-labelledby="sl-photo-h"]')) shown.photo += 1;
        else if (tr.closest('.sl-culture')) shown.culture += 1;
        else shown.dx += 1;
      });
      var narrowed = terms.length > 0 || !!want || hyOn;
      // A new search or the 3-year filter opens folded chapters that hold matches;
      // a chapter folded afterwards stays folded.
      if (reveal === true && (terms.length > 0 || hyOn)) revealSlideMatches();
      chapters.forEach(function (d) {
        var any = !!d.querySelector('tr[data-s]:not([hidden])');
        d.hidden = narrowed && !any;
        if (narrowed && any) {
          // Only chapters the filter opened are closed again when it clears.
          if (!d.open) { d.open = true; d.setAttribute('data-sl-opened', ''); }
        }
        else if (!narrowed && d.hasAttribute('data-sl-opened')) {
          d.open = false; d.removeAttribute('data-sl-opened');
        }
      });
      var total = shown.dx + shown.list + shown.culture + shown.photo;
      status.textContent = narrowed
        ? L('符合：玻片題診斷 ' + shown.dx + ' 個、清單項目 ' + shown.list + ' 項、真菌玻片 ' + shown.culture + ' 題、照片題診斷 ' + shown.photo + ' 個',
          'Matches: ' + shown.dx + ' slide diagnoses, ' + shown.list + ' list items, ' + shown.culture + ' fungal slides, '
          + shown.photo + ' photo diagnoses',
          '일치: 슬라이드 문제 진단 ' + shown.dx + '개, 목록 항목 ' + shown.list + '개, 진균 슬라이드 ' + shown.culture + '문항, 사진 문제 진단 ' + shown.photo + '개',
          '該当：スライド問題の診断' + shown.dx + '件、リスト項目' + shown.list + '項目、真菌スライド' + shown.culture +
          '問、写真問題の診断' + shown.photo + '件')
        : '';
      if (empty) empty.hidden = !(narrowed && total === 0);
      updateSlideGroups();
    }
    input.addEventListener('input', function () { apply(true); });
    if (state) state.addEventListener('change', function () { apply(false); });
    if (hy) hy.addEventListener('change', function () { apply(true); });
    apply(false);
  }

  // Diagnosis tables on /exam/slides come grouped by 626-list chapter; a chapter
  // heading row shows only in that order and only while one of its rows is shown.
  // A folded chapter hides its rows and their card or error rows.
  function revealSlideMatches() {
    Array.prototype.forEach.call(document.querySelectorAll('.sl-dx tr.sl-grp'), function (g) {
      var btn = g.querySelector('.sl-grp-btn');
      var table = g.closest('table');
      if (btn && table.querySelector('tr[data-s][data-g="' + g.getAttribute('data-g') + '"]:not([hidden])')) {
        btn.setAttribute('aria-expanded', 'true');
      }
    });
  }
  function updateSlideGroups() {
    Array.prototype.forEach.call(document.querySelectorAll('.sl-dx'), function (table) {
      var byList = table.getAttribute('data-sort') === 'list';
      var folded = {};
      Array.prototype.forEach.call(table.querySelectorAll('tr.sl-grp'), function (g) {
        var key = g.getAttribute('data-g');
        var btn = g.querySelector('.sl-grp-btn');
        folded[key] = byList && !!btn && btn.getAttribute('aria-expanded') === 'false';
        g.hidden = !byList || !table.querySelector('tr[data-s][data-g="' + key + '"]:not([hidden])');
      });
      var current = false;
      Array.prototype.forEach.call(table.tBodies[0].rows, function (tr) {
        if (tr.classList.contains('sl-grp')) return;
        if (tr.hasAttribute('data-s')) current = !!folded[tr.getAttribute('data-g')];
        tr.classList.toggle('sl-folded', current);
      });
    });
  }

  // Chapter heading rows become fold buttons; 考試紀錄 buttons open a row's exam record.
  function initSlideRows() {
    Array.prototype.forEach.call(document.querySelectorAll('.sl-dx'), function (table) {
      table.classList.add('sl-js');
      Array.prototype.forEach.call(table.querySelectorAll('tr.sl-grp > th'), function (th) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sl-grp-btn';
        btn.setAttribute('aria-expanded', 'true');
        while (th.firstChild) btn.appendChild(th.firstChild);
        th.appendChild(btn);
        btn.addEventListener('click', function () {
          btn.setAttribute('aria-expanded', btn.getAttribute('aria-expanded') === 'true' ? 'false' : 'true');
          updateSlideGroups();
        });
      });
      Array.prototype.forEach.call(table.querySelectorAll('.sl-rec-btn'), function (btn) {
        var tr = btn.closest('tr');
        btn.hidden = false;
        btn.addEventListener('click', function () {
          var open = btn.getAttribute('aria-expanded') !== 'true';
          btn.setAttribute('aria-expanded', open ? 'true' : 'false');
          tr.classList.toggle('sl-open', open);
        });
      });
    });
    updateSlideGroups();
  }

  // Tabs over the sections of /exam/slides; the hash keeps the choice.
  function initSlideTabs(bar) {
    var tabs = Array.prototype.slice.call(bar.querySelectorAll('[data-tab]'));
    function panel(id) { return document.querySelector('section[aria-labelledby="' + id + '"]'); }
    function show(id, push) {
      tabs.forEach(function (t) {
        var on = t.getAttribute('data-tab') === id;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        var sec = panel(t.getAttribute('data-tab'));
        if (sec) sec.hidden = !on;
      });
      if (push && history.replaceState) history.replaceState(null, '', '#' + id);
      // The search box and 3-year filter act on the diagnosis tables only, not on the
      // tabs marked data-notools (自我測驗, 型態索引, 比較表).
      var off = tabs.some(function (t) { return t.getAttribute('data-tab') === id && t.hasAttribute('data-notools'); });
      var tools = document.querySelector('[data-sl-tools]');
      if (tools) tools.classList.toggle('sl-off', off);
      var empty = document.querySelector('.sl-empty');
      if (empty) empty.classList.toggle('sl-off', off);
    }
    tabs.forEach(function (t, i) {
      var id = t.getAttribute('data-tab');
      var sec = panel(id);
      t.id = 'tab-' + id;
      if (sec) {
        if (!sec.id) sec.id = 'panel-' + id;
        sec.setAttribute('role', 'tabpanel');
        t.setAttribute('aria-controls', sec.id);
      }
      t.addEventListener('click', function () { show(id, true); });
      t.addEventListener('keydown', function (e) {
        var to = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1
          : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : null;
        if (to === null) return;
        e.preventDefault();
        var next = tabs[(to + tabs.length) % tabs.length];
        show(next.getAttribute('data-tab'), true);
        next.focus();
      });
    });
    // A link to a heading inside a tab (#pat-…, #cmp-…) opens that tab and scrolls to it.
    function inner(hash) {
      var el = /^(pat|cmp)-[a-z0-9-]+$/.test(hash) ? document.getElementById(hash) : null;
      var home = el && el.closest('section[role="tabpanel"]');
      var tab = home && tabs.filter(function (t) { return panel(t.getAttribute('data-tab')) === home; })[0];
      return tab ? { el: el, id: tab.getAttribute('data-tab') } : null;
    }
    function isTab(hash) { return tabs.some(function (t) { return t.getAttribute('data-tab') === hash; }); }
    var start = (location.hash || '').slice(1);
    var at = inner(start);
    show(at ? at.id : isTab(start) ? start : 'sl-slide-h', false);
    bar.hidden = false;
    if (at) at.el.scrollIntoView({ block: 'start' });
    // Back/Forward (or a typed hash) may land on a heading or on a tab id: show its tab
    // without rewriting history. Other hashes (#card-…, #dx-…) are left to their own code.
    window.addEventListener('hashchange', function () {
      var hash = (location.hash || '').slice(1);
      var to = inner(hash);
      if (to) {
        show(to.id, false);
        to.el.scrollIntoView({ block: 'start' });
      } else if (isTab(hash)) {
        show(hash, false);
      }
    });
  }

  // The sort switch above each diagnosis table: 626-list chapters or years asked.
  // A row moves together with the study card (or load error) rows under it.
  function initSlideSort(select) {
    var table = document.getElementById(select.getAttribute('data-sl-sort') + '-t');
    if (!table) return;
    var body = table.tBodies[0];
    select.closest('.sl-sort').hidden = false;
    select.addEventListener('change', function () {
      var mode = select.value === 'years' ? 'years' : 'list';
      var key = mode === 'years' ? 'data-y' : 'data-l';
      var groups = {};
      Array.prototype.forEach.call(body.querySelectorAll('tr.sl-grp'), function (g) {
        groups[g.getAttribute('data-g')] = g;
      });
      var units = Array.prototype.map.call(body.querySelectorAll('tr[data-s]'), function (tr) {
        var unit = [tr];
        for (var x = tr.nextElementSibling; x && !x.hasAttribute('data-s') && !x.classList.contains('sl-grp');
             x = x.nextElementSibling) unit.push(x);
        return unit;
      });
      units.sort(function (a, b) { return +a[0].getAttribute(key) - +b[0].getAttribute(key); });
      var frag = document.createDocumentFragment();
      var last = null;
      units.forEach(function (unit) {
        var g = unit[0].getAttribute('data-g');
        if (mode === 'list' && g !== last && groups[g]) { frag.appendChild(groups[g]); last = g; }
        unit.forEach(function (tr) { frag.appendChild(tr); });
      });
      if (mode === 'years') Object.keys(groups).forEach(function (g) { frag.appendChild(groups[g]); });
      body.appendChild(frag);
      table.setAttribute('data-sort', mode);
      updateSlideGroups();
    });
  }

  // 重點卡 on /exam/slides: the card text is fetched once from slide-cards.json
  // and shown in a row under the diagnosis.
  function initSlideCards(table) {
    var url = table.getAttribute('data-cards');
    var loading = null;
    function cards() {
      if (!loading) {
        loading = fetch(url).then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        });
        loading.catch(function () { loading = null; });  // let a later click retry
      }
      return loading;
    }
    table.querySelectorAll('.sl-card-btn').forEach(function (btn) {
      var slug = btn.getAttribute('data-card');
      var tr = btn.closest('tr');
      var cols = tr.children.length;
      btn.hidden = false;
      btn.addEventListener('click', function () {
        var row = document.getElementById('card-' + slug);
        if (btn.getAttribute('aria-expanded') === 'true') {
          btn.setAttribute('aria-expanded', 'false');
          tr.classList.remove('sl-open');
          if (row) row.hidden = true;
          return;
        }
        tr.classList.add('sl-open');
        if (row) {
          row.hidden = false;
          btn.setAttribute('aria-expanded', 'true');
          return;
        }
        var hadFocus = document.activeElement === btn;
        btn.disabled = true;
        row = document.createElement('tr');
        row.className = 'sl-card-row';
        row.id = 'card-' + slug;
        var td = document.createElement('td');
        td.colSpan = cols;
        row.appendChild(td);
        cards().then(function (data) {
          if (!data[slug]) throw new Error('missing card');
          td.innerHTML = data[slug];
          row.hidden = tr.hidden;  // the filter may have hidden the diagnosis while the card loaded
          tr.parentNode.insertBefore(row, tr.nextSibling);
          updateSlideGroups();  // the chapter may have been folded while the card loaded
          btn.setAttribute('aria-controls', row.id);
          btn.setAttribute('aria-expanded', 'true');
        }).catch(function () {
          var old = tr.parentNode.querySelector('.sl-card-err-row[data-for="' + slug + '"]');
          if (!old) {
            var err = document.createElement('tr');
            err.className = 'sl-card-err-row';
            err.setAttribute('data-for', slug);
            err.innerHTML = '<td colspan="' + cols + '"><p class="sl-card-err" role="alert">'
              + L('重點卡載入失敗，請確認網路後再點一次。', 'The study card could not be loaded; check the connection and click again.', '핵심 카드를 불러오지 못했습니다. 네트워크를 확인한 뒤 다시 눌러 주세요.',
                '要点カードを読み込めませんでした。ネットワークを確認して、もう一度クリックしてください。') + '</p></td>';
            err.hidden = tr.hidden;
            tr.parentNode.insertBefore(err, tr.nextSibling);
            updateSlideGroups();
          }
        }).then(function () {
          btn.disabled = false;
          // Some browsers drop focus from a disabled button; give it back if nothing else took it.
          if (hadFocus && (document.activeElement === document.body || !document.activeElement)) btn.focus();
          if (btn.getAttribute('aria-expanded') === 'true') {
            var stale = tr.parentNode.querySelector('.sl-card-err-row[data-for="' + slug + '"]');
            if (stale) stale.parentNode.removeChild(stale);
          }
        });
      });
    });
  }

  // Open a diagnosis's study card from anywhere on /exam/slides (a 長得像 link inside
  // another card, or 自我測驗's answer): switch to the 玻片題 tab, clear filters that hide
  // the row, unfold its chapter, open the card and move focus to its button.
  function openSlideCard(slug) {
    var btn = document.querySelector('.sl-dx .sl-card-btn[data-card="' + slug + '"]');
    if (!btn) return false;
    var tab = document.querySelector('.sl-tabs [data-tab="sl-slide-h"]');
    if (tab && tab.getAttribute('aria-selected') !== 'true') tab.click();
    var tr = btn.closest('tr');
    if (tr.hidden) {
      var q = document.getElementById('sl-q');
      var hy = document.getElementById('sl-hy');
      if (q && q.value) { q.value = ''; q.dispatchEvent(new Event('input')); }
      if (hy && hy.checked) { hy.checked = false; hy.dispatchEvent(new Event('change')); }
    }
    var table = tr.closest('table');
    var fold = table.querySelector('tr.sl-grp[data-g="' + tr.getAttribute('data-g') + '"] .sl-grp-btn');
    if (fold && fold.getAttribute('aria-expanded') === 'false') {
      fold.setAttribute('aria-expanded', 'true');
      updateSlideGroups();
    }
    // Focus first: the button is disabled while the card loads and a disabled button cannot take focus.
    btn.focus({ preventScroll: true });
    if (btn.getAttribute('aria-expanded') !== 'true') btn.click();
    tr.scrollIntoView({ block: 'start' });
    return true;
  }
  function initSlideXrefs() {
    // A card link opened in a new tab lands on #card-<slug> (or #dx-<slug>, the diagnosis row):
    // open that card once the page is ready.
    var start = /^#(?:card|dx)-([a-z0-9-]+)$/.exec(location.hash || '');  // card_slug() output only
    if (start) openSlideCard(start[1]);
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a.sl-xref');
      // Ctrl/Cmd/Shift-click and middle click keep the browser's own new-tab behaviour.
      if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      if (openSlideCard(a.getAttribute('data-card'))) e.preventDefault();
    });
  }

  // 自我測驗 on /exam/slides: draw cards in random order from slide-quiz.json, show the
  // masked 低倍/高倍 bullets, then the stain hint and the answer on request. Nothing is stored.
  function initSlideQuiz(sec) {
    var url = sec.getAttribute('data-sl-quiz');
    var groupSel = document.getElementById('sl-quiz-g');
    var hy = document.getElementById('sl-quiz-hy');
    var status = sec.querySelector('.sl-quiz-status');
    var box = sec.querySelector('.sl-quiz-q');
    var hint = sec.querySelector('.sl-quiz-hint');
    var ans = sec.querySelector('.sl-quiz-ans');
    var hintBtn = sec.querySelector('.sl-quiz-hintbtn');
    var revealBtn = sec.querySelector('.sl-quiz-reveal');
    var startBtn = sec.querySelector('.sl-quiz-start');
    var data = null;
    var loading = null;
    var pool = [];
    var at = 0;
    function load() {
      if (data) return Promise.resolve(data);
      if (!loading) {
        loading = fetch(url).then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        }).then(function (d) { data = d; return d; });
        loading.catch(function () { loading = null; });
      }
      return loading;
    }
    function fill(field, items, pending) {
      var ul = box.querySelector('ul[data-f="' + field + '"]');
      ul.innerHTML = items.length ? items.map(function (t) { return '<li>' + t + '</li>'; }).join('')
        : '<li>' + L('課本未提及', 'Not mentioned in the textbook', '교과서에 언급 없음', '教科書に記載なし') + '</li>';
      if (pending && items.length) markZh(ul);
    }
    function show() {
      var c = pool[at];
      fill('low', c.low, c.pending);
      fill('high', c.high, c.pending);
      fill('stains', c.stains, c.pending);
      var pend = box.querySelector('.ex-en-pending');
      if (pend) pend.hidden = !c.pending;
      hint.hidden = true;
      hintBtn.hidden = !c.stains.length;
      ans.hidden = true;
      revealBtn.hidden = false;
      box.hidden = false;
      status.textContent = L('第 ' + (at + 1) + ' 題／共 ' + pool.length + ' 題', 'Question ' + (at + 1) + ' of ' + pool.length, (at + 1) + '번 문제 / 총 ' + pool.length + '문항',
      '第' + (at + 1) + '問／全' + pool.length + '問');
    }
    function draw() {
      startBtn.disabled = true;
      load().then(function (d) {
        var g = groupSel.value;
        pool = d.filter(function (c) { return (!g || c.g === g) && (!hy.checked || c.n >= 3); });
        for (var i = pool.length - 1; i > 0; i--) {
          var j = Math.floor(Math.random() * (i + 1));
          var t = pool[i]; pool[i] = pool[j]; pool[j] = t;
        }
        at = 0;
        startBtn.textContent = L('重新抽題', 'Draw again', '다시 뽑기', '出題し直す');
        if (!pool.length) { box.hidden = true; status.textContent = L('這個範圍沒有重點卡，請換個範圍。', 'No study cards in this range; choose another.', '이 범위에는 핵심 카드가 없습니다. 다른 범위를 선택하세요.',
          'この範囲には要点カードがありません。別の範囲を選んでください。'); return; }
        show();
      }).catch(function () {
        status.textContent = L('自我測驗題目載入失敗，請確認網路後再按一次。', 'The self-test could not be loaded; check the connection and press again.', '자가 테스트 문제를 불러오지 못했습니다. 네트워크를 확인한 뒤 다시 눌러 주세요.',
          '自己テストの問題を読み込めませんでした。ネットワークを確認して、もう一度押してください。');
      }).then(function () { startBtn.disabled = false; });
    }
    startBtn.addEventListener('click', draw);
    groupSel.addEventListener('change', function () { if (data) draw(); });
    hy.addEventListener('change', function () { if (data) draw(); });
    hintBtn.addEventListener('click', function () { hint.hidden = false; hintBtn.hidden = true; });
    revealBtn.addEventListener('click', function () {
      var c = pool[at];
      ans.querySelector('.sl-quiz-name').textContent = c.name;
      ans.querySelector('.sl-quiz-zh').textContent = c.zh;
      var meta = ans.querySelector('.sl-quiz-meta');
      meta.textContent = L('玻片題考過 ' + c.n + ' 年 · ', 'Tested as a slide in ' + c.n + (c.n === 1 ? ' year · ' : ' years · '), '슬라이드 문제로 ' + c.n + '개 연도 출제 · ',
        'スライド問題として' + c.n + '年分に出題 · ');
      var open = document.createElement('a');
      open.href = '#card-' + c.s;
      open.className = 'sl-xref';
      open.setAttribute('data-card', c.s);
      open.textContent = L('看完整重點卡', 'Open the full study card', '핵심 카드 전체 보기', '要点カードを全文表示');
      meta.appendChild(open);
      if (c.mcq.length) {
        meta.appendChild(document.createTextNode(L(' · 選擇題也考過：', ' · Also asked in multiple choice: ', ' · 객관식에서도 출제: ', ' · 選択式問題でも出題：')));
        c.mcq.forEach(function (id, k) {
          if (k) meta.appendChild(document.createTextNode(LIST_SEP));
          var a = document.createElement('a');
          a.href = EXAM_BASE + 'year-' + id.split('-')[0] + '#q-' + id;
          a.textContent = id;
          meta.appendChild(a);
        });
      }
      hint.hidden = false;
      hintBtn.hidden = true;
      ans.hidden = false;
      revealBtn.hidden = true;
      ans.focus();
    });
    sec.querySelector('.sl-quiz-next').addEventListener('click', function () {
      if (at + 1 < pool.length) { at += 1; show(); }
      else draw();  // the round is done: reshuffle and start again
    });
  }

  function initProgress() {
    var summaryEl = document.getElementById('ex-progress-summary');
    if (!storageWorks()) {
      if (summaryEl) summaryEl.textContent = L('這個瀏覽器無法儲存資料（例如無痕模式或停用網站資料），讀書進度無法記錄。',
        'This browser cannot store data (for example in private mode or with site data disabled), so study progress cannot be recorded.',
          '이 브라우저는 데이터를 저장할 수 없어(예: 시크릿 모드 또는 사이트 데이터 차단) 학습 진행 상황을 기록할 수 없습니다.', 'このブラウザではデータを保存できないため（シークレットモードやサイトデータの無効化など）、学習の進捗を記録できません。');
      return;
    }
    document.querySelectorAll('.ex-pg-read').forEach(function (box) {
      box.addEventListener('change', function () {
        var ch = box.getAttribute('data-ch');
        var current = readMap();
        if (box.checked) current[ch] = Date.now(); else delete current[ch];
        if (!saveRead(current)) {
          box.checked = !box.checked;  // the change could not be kept
          if (summaryEl) summaryEl.textContent = L('無法儲存「課本已讀完」，請確認瀏覽器允許網站資料。',
            '"Textbook read" could not be saved; check that the browser allows site data.',
            '"교과서 완독"을 저장하지 못했습니다. 브라우저가 사이트 데이터를 허용하는지 확인하세요.', '「教科書読了」を保存できませんでした。ブラウザがサイトデータを許可しているか確認してください。');
          return;
        }
        progressSummary();
      });
    });
    var sort = document.querySelector('.ex-progress-sort');
    if (sort) {
      sort.disabled = false;
      sort.addEventListener('change', function () { sortProgress(sort.value); });
    }
    refreshProgress();
    // A page restored from the back-forward cache skips DOMContentLoaded;
    // answers given on other pages since then must still show up here.
    window.addEventListener('pageshow', function (event) {
      if (event.persisted) refreshProgress();
    });
  }

  // ---------------------------------------------------------- hub: continue reading
  function relativeTime(t) {
    var diff = Date.now() - t;
    if (diff < 60000) return L('剛剛', 'just now', '방금 전', 'たった今');
    if (diff < 3600000) return Math.floor(diff / 60000) + L(' 分鐘前', ' min ago', '분 전', '分前');
    if (diff < 86400000) return Math.floor(diff / 3600000) + L(' 小時前', ' h ago', '시간 전', '時間前');
    if (diff < 30 * 86400000) return Math.floor(diff / 86400000) + L(' 天前', ' days ago', '일 전', '日前');
    return day(t);
  }
  function shortTitle(title) {
    if (title.length <= 24) return title;
    var cut = title.slice(0, 24);
    var space = cut.lastIndexOf(' ');
    return (space > 12 ? cut.slice(0, space) : cut).replace(/[\s,:;]+$/, '') + '…';
  }
  // 「繼續閱讀」 card from the reading places saved on chapter pages; it stays
  // hidden (as generated) without JS or without a record for a listed chapter.
  function initContinue(box) {
    var rows = {};
    document.querySelectorAll('.ex-progress tbody tr[data-ch]').forEach(function (row) {
      var link = row.querySelector('th a');
      var ch = row.getAttribute('data-ch') || '';
      if (!link || !/^\d+$/.test(ch)) return;
      rows[ch] = { title: link.textContent.replace(/^\s*Ch\.\d+\s*/, '').trim(), notes: row.hasAttribute('data-notes') };
    });
    function fill() {
      while (box.firstChild) box.removeChild(box.firstChild);
      var map = posMap();
      var list = [];
      Object.keys(map).forEach(function (key) {
        var m = /^fitz-(\d+)$/.exec(key);
        var rec = map[key];
        if (!m || !own(rows, m[1]) || !isMap(rec) || typeof rec.t !== 'number' || !isFinite(rec.t)) return;
        var h = typeof rec.h === 'string' ? rec.h.replace(/\s+/g, ' ').trim().slice(0, 120) : '';
        list.push({ n: m[1], t: rec.t, h: h });
      });
      list.sort(function (a, b) { return b.t - a.t; });
      if (!list.length) { box.hidden = true; return; }
      var top = list[0];
      var info = rows[top.n];
      var heading = el('h2', 'ex-h2 ex-h2-sm', L('繼續閱讀', 'Continue reading', '이어서 읽기', '続きを読む'));
      heading.id = 'ex-continue-h';
      box.appendChild(heading);
      box.appendChild(el('p', 'ex-continue-main', 'Ch.' + top.n + ' ' + info.title + (top.h ? ' 〈' + top.h + '〉' : '')));
      var sub = relativeTime(top.t);
      if (info.notes) {
        var reading = readingMap();
        sub += L(' · 本章重點已讀 ', ' · notes read ', ' · 핵심 정리 읽음 ', ' · この章の要点の読了率') + (own(reading, 'fitz-' + top.n) ? reading['fitz-' + top.n].pct : 0) + '%';
      }
      box.appendChild(el('p', 'ex-continue-sub', sub));
      var go = el('p', 'ex-continue-go');
      var cta = el('a', 'ex-cta', L('繼續 →', 'Continue →', '이어서 →', '続きから →'));
      cta.href = EXAM_BASE + 'fitz-' + top.n;  // no #: the page itself reopens at the saved place
      go.appendChild(cta);
      box.appendChild(go);
      var more = list.slice(1, 4);
      if (more.length) {
        var line = el('p', 'ex-continue-more', L('最近也讀過：', 'Also read recently: ', '최근 읽은 챕터: ', '最近読んだ章：'));
        more.forEach(function (item) {
          var a = el('a', null, 'Ch.' + item.n + ' ' + shortTitle(rows[item.n].title));
          a.href = EXAM_BASE + 'fitz-' + item.n;
          line.appendChild(a);
        });
        box.appendChild(line);
      }
      box.hidden = false;
    }
    fill();
    // A page restored from the back-forward cache skips DOMContentLoaded.
    window.addEventListener('pageshow', function (event) {
      if (event.persisted) fill();
    });
  }

  // ---------------------------------------------------------- hub search
  // exam/search-index.json (built by _gen_exam.py): chapters {n: title},
  // notes [chapters with notes], entries [chapter, section id ('' = chapter
  // page), section title, names, abbreviations, n primary names, n primary
  // abbreviations]. Primary terms (the section's own heading, the chapter
  // title) rank above terms that only occur inside the section.
  var SEARCH_GROUPS = 12;
  var SEARCH_PER_GROUP = 6;

  function normTerm(text) {
    var s = String(text);
    if (s.normalize) s = s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
    return s.toLowerCase().replace(/[\-\u2010-\u2015_\/\u00b7]/g, ' ').replace(/[\u2019']/g, '')
      .replace(/\s+/g, ' ').trim();
  }
  // Scripts written without spaces between words (Han, kana): any substring is a
  // word-start match. Hangul is spaced and keeps the Latin word rules.
  var HAS_CJK = /[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]/;

  function prepareIndex(raw) {
    var notes = {};
    (raw.notes || []).forEach(function (n) { notes[n] = true; });
    var entries = raw.entries.map(function (e, i) {
      var terms = [];
      e[3].forEach(function (t, j) { terms.push({ text: t, key: normTerm(t), abbr: false, primary: j < e[5] }); });
      e[4].forEach(function (t, j) { terms.push({ text: t, key: normTerm(t), abbr: true, primary: j < e[6] }); });
      return { ch: e[0], sid: e[1], title: e[2], terms: terms, order: i };
    });
    return { chapters: raw.chapters, notes: notes, entries: entries };
  }

  // 0 exact abbreviation, 1 exact name, 2 prefix, 3 word start, 4 substring; -1 none.
  function matchTier(term, q, shortAscii, cjk) {
    var k = term.key;
    if (k === q) return term.abbr ? 0 : 1;
    var at = k.indexOf(q);
    if (at === 0) return 2;
    if (at < 0) return -1;
    if (k.indexOf(' ' + q) >= 0 || cjk) return 3;
    return term.abbr || shortAscii ? -1 : 4;
  }

  // Simplified view (DECISIONS D-24): the reader sees converted names (乾癬 is
  // shown as 银屑病), so each term also gets the key of its converted form. Added
  // on the first search in that view, also when the view started after the
  // index loaded; the result keeps the original text, which the view converts.
  function addHansKeys(index) {
    var hans = window.DN && DN.isHans && DN.isHans() && window.DNHans;
    if (!hans || index.hans) return;
    index.hans = true;
    index.entries.forEach(function (entry) {
      entry.terms.slice().forEach(function (term) {
        var key = normTerm(hans.convert(term.text));
        if (key !== term.key) entry.terms.push({ text: term.text, key: key, abbr: term.abbr, primary: term.primary });
      });
    });
  }

  function searchIndex(index, query) {
    var q = normTerm(query);
    if (!q) return null;
    addHansKeys(index);
    var cjk = HAS_CJK.test(q);
    // Short Latin queries (HES, BP) look like abbreviations: no mid-word hits.
    var shortAscii = !cjk && q.length <= 3;
    var hits = [];
    index.entries.forEach(function (entry) {
      var best = Infinity;
      var matched = [];
      entry.terms.forEach(function (term) {
        var tier = matchTier(term, q, shortAscii, cjk);
        if (tier < 0) return;
        var score = tier * 2 + (term.primary ? 0 : 1);
        matched.push({ text: term.text, score: score });
        if (score < best) best = score;
      });
      if (!matched.length) return;
      matched.sort(function (a, b) { return a.score - b.score; });
      // A term and its converted key can both match: keep the better one.
      matched = matched.filter(function (m, i) {
        return !matched.slice(0, i).some(function (o) { return o.text === m.text; });
      });
      hits.push({ entry: entry, score: best, matched: matched });
    });
    hits.sort(function (a, b) {
      return a.score - b.score || (a.entry.sid ? 1 : 0) - (b.entry.sid ? 1 : 0) ||
        a.entry.ch - b.entry.ch || a.entry.order - b.entry.order;
    });
    var groups = [];
    var byChapter = {};
    hits.forEach(function (hit) {
      var g = byChapter[hit.entry.ch];
      if (!g) {
        g = byChapter[hit.entry.ch] = { ch: hit.entry.ch, hits: [] };
        groups.push(g);
      }
      g.hits.push(hit);
    });
    return { query: query.trim(), total: hits.length, groups: groups };
  }

  function initSearch(box) {
    var input = box.querySelector('.ex-search-input');
    var list = box.querySelector('.ex-search-results');
    var status = box.querySelector('.ex-search-status');
    var url = box.getAttribute('data-exam-search');
    var index = null;
    var loading = null;
    var timer = null;
    var options = [];
    var active = -1;
    // Query the listed options were found for; typing makes them stale until
    // the debounced search runs again.
    var shownQuery = null;
    box.hidden = false;

    function loadIndex() {
      if (!loading) {
        loading = fetch(url, { credentials: 'same-origin' })
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
          .then(function (raw) { index = prepareIndex(raw); return index; });
        loading.catch(function () { loading = null; });
      }
      return loading;
    }
    function setActive(i) {
      if (active >= 0 && options[active]) options[active].setAttribute('aria-selected', 'false');
      active = i;
      if (i >= 0 && options[i]) {
        options[i].setAttribute('aria-selected', 'true');
        input.setAttribute('aria-activedescendant', options[i].id);
        options[i].scrollIntoView({ block: 'nearest' });
      } else {
        input.removeAttribute('aria-activedescendant');
      }
    }
    function close() {
      setActive(-1);
      options = [];
      while (list.firstChild) list.removeChild(list.firstChild);
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
    }
    function render(result) {
      close();
      if (!result) { status.textContent = ''; return; }
      if (!result.total) {
        status.textContent = L('找不到「' + result.query + '」。可以試試英文全名、縮寫或中文名稱。',
          'Nothing found for “' + result.query + '”. Try the full English name or an abbreviation.',
          '“' + result.query + '”에 대한 결과가 없습니다. 한국어 이름, 영문 전체 이름 또는 약어로 검색해 보세요.', '「' + result.query + '」は見つかりませんでした。英語の正式名称、略語、または日本語名でお試しください。');
        return;
      }
      var shownGroups = result.groups.slice(0, SEARCH_GROUPS);
      shownGroups.forEach(function (g, gi) {
        var title = index.chapters[g.ch] || '';
        var chLabel = 'Ch.' + g.ch + ' ' + title;
        var group = el('div', 'ex-s-group');
        group.setAttribute('role', 'group');
        var head = el('p', 'ex-s-ch', chLabel);
        head.id = 'ex-s-g' + gi;
        head.setAttribute('aria-hidden', 'true');
        group.setAttribute('aria-labelledby', head.id);
        group.appendChild(head);
        g.hits.slice(0, SEARCH_PER_GROUP).forEach(function (hit) {
          var e = hit.entry;
          var opt = el('a', 'ex-s-opt');
          opt.id = 'ex-s-o' + options.length;
          opt.setAttribute('role', 'option');
          opt.setAttribute('aria-selected', 'false');
          opt.tabIndex = -1;
          opt.href = EXAM_BASE + 'fitz-' + e.ch + (e.sid ? '#' + e.sid : '');
          opt.appendChild(el('span', 'ex-sr', chLabel + ' '));
          opt.appendChild(el('span', 'ex-s-sec', e.sid ? '› ' + e.title
            : (index.notes[e.ch] ? L('章節頁（重點整理與考題）', 'Chapter page (notes and questions)', '챕터 페이지(핵심 정리와 기출 문제)', '章ページ（要点整理と過去問）')
              : L('章節頁（尚無重點整理，可看考題）', 'Chapter page (no notes yet; questions only)', '챕터 페이지(핵심 정리는 아직 없고 기출 문제만 있음)', '章ページ（要点整理はまだありません。過去問のみ）'))));
          var names = [];
          hit.matched.forEach(function (m) {
            if (names.length < 3 && m.score === hit.matched[0].score && names.indexOf(m.text) < 0) names.push(m.text);
          });
          opt.appendChild(el('span', 'ex-s-hit', L('命中：' + names.join('、'), 'Matched: ' + names.join(', '), '일치: ' + names.join(', '), '一致：' + names.join('、'))));
          opt.addEventListener('mousemove', function () {
            var i = options.indexOf(opt);
            if (i !== active) setActive(i);
          });
          group.appendChild(opt);
          options.push(opt);
        });
        if (g.hits.length > SEARCH_PER_GROUP) {
          var more = g.hits.length - SEARCH_PER_GROUP;
          group.appendChild(el('p', 'ex-s-more', L('本章另有 ' + more + ' 個段落也提到，請輸入更完整的名稱。',
            more + ' more section' + (more === 1 ? '' : 's') + ' of this chapter also match; type a fuller name.',
              '이 챕터에 ' + more + '개 단락이 더 일치합니다. 더 구체적인 이름을 입력하세요.', 'この章にはほかに' + more + '個の段落も該当します。より詳しい名称を入力してください。')));
        }
        list.appendChild(group);
      });
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      var nch = result.groups.length;
      status.textContent = L('找到 ' + result.total + ' 筆，分布在 ' + nch + ' 章' +
        (nch > SEARCH_GROUPS ? '（先列出最相關的 ' + SEARCH_GROUPS + ' 章）' : '') + '。',
        result.total + ' match' + (result.total === 1 ? '' : 'es') + ' in ' + nch + ' chapter' + (nch === 1 ? '' : 's') +
        (nch > SEARCH_GROUPS ? ' (the ' + SEARCH_GROUPS + ' most relevant chapters are listed)' : '') + '.',
        '총 ' + result.total + '건, ' + nch + '개 챕터에 분포' +
        (nch > SEARCH_GROUPS ? ' (관련도가 높은 ' + SEARCH_GROUPS + '개 챕터만 표시)' : '') + '.',
        result.total + '件が' + nch + '章で見つかりました' +
        (nch > SEARCH_GROUPS ? '（関連度の高い' + SEARCH_GROUPS + '章を先に表示）' : '') + '。');
    }
    function run() {
      var query = input.value;
      if (!normTerm(query)) { render(null); return; }
      if (!index) status.textContent = L('搜尋索引載入中…', 'Loading the search index…', '검색 색인을 불러오는 중…', '検索インデックスを読み込み中…');
      loadIndex().then(function () {
        if (input.value !== query) return;
        render(searchIndex(index, query));
        shownQuery = query;
      }).catch(function () {
        close();
        status.textContent = L('搜尋索引載入失敗，請重新整理頁面。', 'The search index failed to load; please reload the page.', '검색 색인을 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.',
          '検索インデックスの読み込みに失敗しました。ページを再読み込みしてください。');
      });
    }
    input.addEventListener('focus', function () { loadIndex().catch(function () {}); });
    // The Simplified view's converter arrived (blog-lang.js): search again.
    window.addEventListener('dn-hans-ready', function () { if (normTerm(input.value)) run(); });
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(run, 150);
    });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!options.length) return;
        event.preventDefault();
        var step = event.key === 'ArrowDown' ? 1 : -1;
        setActive(active < 0 ? (step > 0 ? 0 : options.length - 1)
          : (active + step + options.length) % options.length);
      } else if (event.key === 'Enter') {
        if (event.isComposing) return;  // finishing a 注音／倉頡 composition
        event.preventDefault();
        clearTimeout(timer);
        // Results still listed for an earlier query (or a cleared box): search
        // what is typed now instead of opening one of them; an empty box only
        // clears the list.
        if (!options.length || shownQuery !== input.value || !normTerm(input.value)) { run(); return; }
        var target = options[active >= 0 ? active : 0];
        if (target) window.location.href = target.href;
      } else if (event.key === 'Escape') {
        if (!list.hidden) { event.preventDefault(); close(); }
        else if (input.value) { event.preventDefault(); input.value = ''; render(null); }
      }
    });
  }

  // Hub frequency table: every chapter is in the HTML; show RANK_PAGE rows at
  // a time behind 「載入更多」 (without JS the whole table stays visible).
  function initRank(table) {
    var page = Number(table.getAttribute('data-rank-page')) || 25;
    var rows = table.tBodies[0] ? table.tBodies[0].rows : [];
    var wrap = document.querySelector('.ex-more-wrap');
    var btn = wrap && wrap.querySelector('.ex-more');
    var count = wrap && wrap.querySelector('.ex-more-count');
    if (!btn || rows.length <= page) return;
    var shown = page;
    for (var i = page; i < rows.length; i++) rows[i].hidden = true;
    function label() {
      if (count) count.textContent = L('已顯示 ' + shown + '／' + rows.length + ' 章', shown + ' of ' + rows.length + ' chapters shown', shown + '/' + rows.length + '개 챕터 표시 중',
      shown + '／' + rows.length + '章を表示中');
    }
    label();
    wrap.hidden = false;
    btn.addEventListener('click', function () {
      var first = rows[shown];
      var end = Math.min(shown + page, rows.length);
      for (var j = shown; j < end; j++) rows[j].hidden = false;
      shown = end;
      if (shown >= rows.length) {
        wrap.hidden = true;  // focus would be lost with the button; move it to the new rows
        var link = first.querySelector('a');
        if (link) link.focus();
      } else {
        label();
      }
    });
  }

  // ---------------------------------------------------------- concept overview
  // /exam/concepts-p<k>: every concept of the part is a static <li> (sorted by question count).
  // This adds the search box, the chapter filter, the sort switch and
  // 「載入更多」 paging; without JS the whole list stays visible. Filters are
  // mirrored in the address (?kw=…&ch=…; not ?q=, which opens the site-wide search) so a filtered view can be linked.
  function initConcepts(list) {
    var tools = document.querySelector('[data-cx-tools]');
    var wrap = document.querySelector('.cx-more-wrap');
    var more = wrap && wrap.querySelector('.ex-more');
    var empty = document.querySelector('.cx-empty');
    if (!tools || !more) return;
    var input = tools.querySelector('.cx-q');
    var chapter = tools.querySelector('.cx-ch-select');
    var sort = tools.querySelector('.cx-sort');
    var status = tools.querySelector('.cx-status');
    var page = Number(list.getAttribute('data-cx-page')) || 50;
    var byCount = Array.prototype.slice.call(list.children);
    var byChapter = byCount.map(function (li, i) {
      return { li: li, ch: Number((li.getAttribute('data-ch') || '').split(' ')[0]) || 0, i: i };
    }).sort(function (a, b) { return a.ch - b.ch || a.i - b.i; }).map(function (x) { return x.li; });
    var text = null;  // lower-cased name / whole-item text, built on the first search
    var matches = byCount;
    var shown = 0;
    function norm(s) { return String(s).toLowerCase().replace(/\s+/g, ' '); }
    function texts(li) {
      if (!text) {
        text = new Map();
        byCount.forEach(function (item) {
          var name = item.querySelector('.cx-name');
          text.set(item, { name: norm(name ? name.textContent : ''), all: norm(item.textContent) });
        });
      }
      return text.get(li);
    }
    function showMore(count) {
      var end = Math.min(shown + count, matches.length);
      for (var i = shown; i < end; i++) matches[i].hidden = false;
      shown = end;
      wrap.hidden = shown >= matches.length;
      if (!wrap.hidden) {
        more.textContent = L('載入更多（' + (shown + 1) + '–' + Math.min(shown + page, matches.length) +
          '，共 ' + matches.length + ' 個）',
          'Load more (' + (shown + 1) + '–' + Math.min(shown + page, matches.length) + ' of ' + matches.length + ')',
          '더 보기 (' + (shown + 1) + '–' + Math.min(shown + page, matches.length) + ', 총 ' + matches.length + '개)',
            'さらに読み込む（' + (shown + 1) + '–' + Math.min(shown + page, matches.length) +
            '、全' + matches.length + '件）');
      }
    }
    // A Traditional keyword on the Simplified mirror (the address keeps ?kw= across a
    // language switch) matches the converted text too.
    function keywords(q) {
      var hans = q && window.DN && DN.isHans && DN.isHans() && window.DNHans;
      var other = hans ? norm(hans.convert(q)) : q;
      return other === q ? [q] : [q, other];
    }
    function apply() {
      var q = norm(input.value.trim());
      var keys = keywords(q);
      function has(s) { return keys.some(function (k) { return s.indexOf(k) >= 0; }); }
      var ch = chapter.value;
      var named = [];
      var other = [];
      (sort.value === 'ch' ? byChapter : byCount).forEach(function (li) {
        if (ch && (' ' + li.getAttribute('data-ch') + ' ').indexOf(' ' + ch + ' ') < 0) return;
        if (!q) { other.push(li); return; }
        var t = texts(li);
        // Concepts whose own name matches come first, then those matched in a 考法 sentence.
        if (has(t.name)) named.push(li);
        else if (has(t.all)) other.push(li);
      });
      matches = named.concat(other);
      var frag = document.createDocumentFragment();
      var inList = new Set(matches);
      matches.forEach(function (li) { li.hidden = true; frag.appendChild(li); });
      byCount.forEach(function (li) {
        if (!inList.has(li)) { li.hidden = true; frag.appendChild(li); }
      });
      list.appendChild(frag);
      shown = 0;
      showMore(page);
      empty.hidden = matches.length > 0;
      var msg = '';
      if (q || ch) {
        msg = L('找到 ' + matches.length + ' 個考點', matches.length + ' concepts found', '출제 포인트 ' + matches.length + '개 찾음', '出題ポイント' + matches.length + '件が見つかりました');
        if (q && named.length && other.length) {
          msg += L('（名稱符合的 ' + named.length + ' 個排在前面）', ' (the ' + named.length + ' with a matching name first)', ' (이름이 일치하는 ' + named.length + '개를 앞에 표시)',
            '（名称が一致する' + named.length + '件を先頭に表示）');
        }
      } else {
        msg = L('共 ' + matches.length + ' 個考點，依' + (sort.value === 'ch' ? '章節順序' : '考過的題數') + '排列',
          matches.length + ' concepts, ' + (sort.value === 'ch' ? 'in chapter order' : 'most tested first'),
          '출제 포인트 총 ' + matches.length + '개, ' + (sort.value === 'ch' ? '챕터' : '출제 문항 수') + ' 순으로 정렬',
            '出題ポイント計' + matches.length + '件、' + (sort.value === 'ch' ? '章の順' : '出題数の多い順') + 'に並べています');
      }
      status.textContent = msg;
      try {
        var params = new URLSearchParams();
        if (input.value.trim()) params.set('kw', input.value.trim());
        if (ch) params.set('ch', ch);
        if (sort.value === 'ch') params.set('sort', 'ch');
        var qs = params.toString();
        history.replaceState(history.state, '', window.location.pathname + (qs ? '?' + qs : '') + window.location.hash);
      } catch (e) { /* replaceState unavailable: the filter still works */ }
    }
    var params = new URLSearchParams(window.location.search);
    input.value = params.get('kw') || '';
    if (params.get('ch') && chapter.querySelector('option[value="' + Number(params.get('ch')) + '"]')) {
      chapter.value = String(Number(params.get('ch')));
    }
    if (params.get('sort') === 'ch') sort.value = 'ch';
    var timer = 0;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(apply, 150);
    });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') { clearTimeout(timer); apply(); }
    });
    chapter.addEventListener('change', apply);
    sort.addEventListener('change', apply);
    more.addEventListener('click', function () {
      var first = matches[shown];
      showMore(page);
      if (wrap.hidden && first) {
        var summary = first.querySelector('summary');  // the button is gone: keep focus in the list
        if (summary) summary.focus();
      }
    });
    // A link to #c-<concept> must show (and open) that concept even if it is on a later page.
    function revealConcept() {
      var id = window.location.hash.slice(1);
      var target = id && /^c-[A-Za-z0-9-]+$/.test(id) ? document.getElementById(id) : null;
      if (!target || target.parentNode !== list) return;
      target.hidden = false;
      var details = target.querySelector('details');
      if (details) details.open = true;
      target.scrollIntoView();
    }
    tools.hidden = false;
    apply();
    revealConcept();
    // The converter arrived: filter again only if it changes the keyword, and keep a linked concept open.
    window.addEventListener('dn-hans-ready', function () {
      if (keywords(norm(input.value.trim())).length > 1) { apply(); revealConcept(); }
    });
    window.addEventListener('hashchange', revealConcept);
  }

  // ---------------------------------------------------------- concept hub
  // /exam/concepts lists the parts and the most-tested concepts statically; every
  // concept's full text is on its part page (/exam/concepts-p<k>#c-<id>). The
  // search box, chapter filter and sort search all parts through
  // exam/concepts-index.json, fetched on first use: rows are [id, 中文, English,
  // own chapter, every chapter, questions, part]. Old links to
  // /exam/concepts#c-<id> (and ?ch=, ?kw=, ?sort=) keep working: the id is looked
  // up and the page replaced by the concept on its part page.
  function initConceptHub(root) {
    var url = root.getAttribute('data-cx-hub');
    var tools = root.querySelector('[data-cx-tools]');
    var list = document.getElementById('cx-results');
    var wrap = root.querySelector('.cx-more-wrap');
    var more = wrap && wrap.querySelector('.ex-more');
    var empty = root.querySelector('.cx-empty');
    if (!url || !tools || !list || !more || !window.fetch) return;
    var input = tools.querySelector('.cx-q');
    var chapter = tools.querySelector('.cx-ch-select');
    var sort = tools.querySelector('.cx-sort');
    var status = tools.querySelector('.cx-status');
    var PAGE = 50;
    var index = null;
    var loading = null;
    var matches = [];
    var shown = 0;
    function norm(s) { return String(s).toLowerCase().replace(/\s+/g, ' '); }
    function load() {
      if (!loading) {
        loading = fetch(url, { credentials: 'same-origin' })
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
          .then(function (data) {
            var rows = data && Array.isArray(data.concepts) ? data.concepts : [];
            index = rows.filter(function (r) {
              return Array.isArray(r) && /^[A-Za-z0-9-]+$/.test(String(r[0])) && /^\d+$/.test(String(r[6]));
            }).map(function (r, i) {
              return { id: String(r[0]), zh: String(r[1] || ''), en: String(r[2] || ''), ch: Number(r[3]) || 0,
                chs: Array.isArray(r[4]) ? r[4].map(Number) : [], n: Number(r[5]) || 0, part: Number(r[6]), i: i,
                name: norm(String(r[1] || '') + ' ' + String(r[2] || '')) };
            });
            return index;
          });
        loading.catch(function () {
          loading = null;
          status.textContent = L('考點索引載入失敗，請重新整理頁面，或從下方的 Part 列表瀏覽。',
            'The concept index failed to load. Reload the page, or browse by Part below.',
            '출제 포인트 색인을 불러오지 못했습니다. 페이지를 새로 고치거나 아래 Part 목록에서 찾아보세요.', '出題ポイント索引の読み込みに失敗しました。ページを再読み込みするか、下の Part 一覧から探してください。');
        });
      }
      return loading;
    }
    function href(c) { return EXAM_BASE + 'concepts-p' + c.part + '#c-' + c.id; }
    function item(c) {
      var li = el('li');
      var a = el('a');
      a.href = href(c);
      var name = el('span', 'cx-name', c.zh);
      if (c.en) name.appendChild(el('small', '', c.en));
      a.appendChild(name);
      li.appendChild(a);
      var meta = el('span', 'cx-meta');
      meta.appendChild(el('b', '', L(c.n + ' 題', c.n + (c.n === 1 ? ' question' : ' questions'), c.n + '문항', c.n + '問')));
      meta.appendChild(el('i', '', 'Ch.' + c.ch));
      li.appendChild(meta);
      return li;
    }
    function showMore(count) {
      var end = Math.min(shown + count, matches.length);
      var frag = document.createDocumentFragment();
      for (var i = shown; i < end; i++) frag.appendChild(item(matches[i]));
      list.appendChild(frag);
      shown = end;
      wrap.hidden = shown >= matches.length;
      if (!wrap.hidden) {
        more.textContent = L('載入更多（' + (shown + 1) + '–' + Math.min(shown + PAGE, matches.length) +
          '，共 ' + matches.length + ' 個）',
          'Load more (' + (shown + 1) + '–' + Math.min(shown + PAGE, matches.length) + ' of ' + matches.length + ')',
          '더 보기 (' + (shown + 1) + '–' + Math.min(shown + PAGE, matches.length) + ', 총 ' + matches.length + '개)',
            'さらに読み込む（' + (shown + 1) + '–' + Math.min(shown + PAGE, matches.length) +
            '、全' + matches.length + '件）');
      }
    }
    function remember() {
      try {
        var params = new URLSearchParams();
        if (input.value.trim()) params.set('kw', input.value.trim());
        if (chapter.value) params.set('ch', chapter.value);
        if (sort.value === 'ch') params.set('sort', 'ch');
        var qs = params.toString();
        history.replaceState(history.state, '', window.location.pathname + (qs ? '?' + qs : ''));
      } catch (e) { /* replaceState unavailable: the filter still works */ }
    }
    var generation = 0;  // every filter change invalidates searches still waiting for the index
    function apply() {
      var q = norm(input.value.trim());
      var ch = Number(chapter.value) || 0;
      var mine = ++generation;
      remember();
      if (!q && !ch) {
        // No filter: the static part list and most-tested list are the page.
        list.hidden = true;
        wrap.hidden = true;
        empty.hidden = true;
        list.textContent = '';
        status.textContent = sort.value === 'ch'
          ? L('輸入關鍵字或選擇章節後，結果依章節順序排列。', 'Type a keyword or pick a chapter; results will be in chapter order.', '키워드를 입력하거나 챕터를 선택하면 결과가 챕터 순으로 정렬됩니다.',
            'キーワードを入力するか章を選ぶと、結果が章の順に並びます。') : '';
        return;
      }
      status.textContent = L('搜尋中…', 'Searching…', '검색 중…', '検索中…');
      load().then(function (rows) {
        if (mine !== generation) return;  // the filter changed (or was cleared) meanwhile
        // Simplified view (D-24): names are shown converted (乾癬 as 银屑病),
        // so they are also matched converted.
        var hans = window.DN && DN.isHans && DN.isHans() && window.DNHans;
        matches = rows.filter(function (c) {
          if (hans && q && c.hname == null) c.hname = norm(hans.convert(c.zh + ' ' + c.en));
          return (!ch || c.chs.indexOf(ch) >= 0) &&
            (!q || c.name.indexOf(q) >= 0 || (hans && c.hname.indexOf(q) >= 0));
        });
        if (sort.value === 'ch') matches.sort(function (a, b) { return a.ch - b.ch || a.i - b.i; });
        list.textContent = '';
        shown = 0;
        list.hidden = matches.length === 0;
        showMore(PAGE);
        empty.hidden = matches.length > 0;
        status.textContent = L('找到 ' + matches.length + ' 個考點' +
          (q ? '（比對考點名稱；考法內容請在各 Part 頁面內搜尋）' : '') + '，點選後到所屬 Part 頁面',
          matches.length + ' concepts found' +
          (q ? ' (names only; search the Part pages for how they were tested)' : '') + '. Each opens on its Part page.',
          '출제 포인트 ' + matches.length + '개 찾음' +
          (q ? ' (이름만 비교하며, 출제 방식은 각 Part 페이지에서 검색하세요)' : '') + '. 클릭하면 해당 Part 페이지로 이동합니다.',
            '出題ポイント' + matches.length + '件が見つかりました' +
            (q ? '（出題ポイント名のみ照合します。出題のされ方は各 Part ページ内で検索してください）' : '') +
            '。選択すると所属の Part ページに移動します');
      }, function () { /* message set by load() */ });
    }
    function redirectOldLink() {
      var id = window.location.hash.slice(1);
      if (!/^c-[A-Za-z0-9-]+$/.test(id)) return;
      load().then(function (rows) {
        for (var i = 0; i < rows.length; i++) {
          if ('c-' + rows[i].id === id) { window.location.replace(href(rows[i])); return; }
        }
      }, function () { /* message set by load() */ });
    }
    var params = new URLSearchParams(window.location.search);
    input.value = params.get('kw') || '';
    if (params.get('ch') && chapter.querySelector('option[value="' + Number(params.get('ch')) + '"]')) {
      chapter.value = String(Number(params.get('ch')));
    }
    if (params.get('sort') === 'ch') sort.value = 'ch';
    var timer = 0;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(apply, 150);
    });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') { clearTimeout(timer); apply(); }
    });
    chapter.addEventListener('change', apply);
    sort.addEventListener('change', apply);
    more.addEventListener('click', function () {
      var first = shown;
      showMore(PAGE);
      var link = list.children[first] && list.children[first].querySelector('a');
      if (wrap.hidden && link) link.focus();  // the button is gone: keep focus in the list
    });
    tools.hidden = false;
    redirectOldLink();
    window.addEventListener('hashchange', redirectOldLink);
    // The Simplified view's converter arrived (blog-lang.js): search again.
    window.addEventListener('dn-hans-ready', function () { if (input.value.trim()) apply(); });
    if (input.value || chapter.value) apply();
  }

  // Chapter pages: a link to #section must show it even if it sits in a
  // closed <details>; the :target highlight itself is plain CSS.
  function openDetails(target) {
    var opened = false;
    for (var d = target.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) {
      if (!d.open) { d.open = true; opened = true; }
    }
    return opened;
  }
  function revealTarget() {
    var id = window.location.hash.slice(1);
    if (!id) return;
    try { id = decodeURIComponent(id); } catch (e) { return; }
    var target = document.getElementById(id);
    if (!target) return;
    if (openDetails(target)) target.scrollIntoView();
  }

  // ---------------------------------------------------------- reading place
  // Chapter pages remember, on this device only, which note section (or which
  // question) was at the top of the window, and reopen there next time —
  // unless the address carries a #section, which always wins.
  var POS_LINE = 96;  // px below the top of the window: under the 64px site header
  var POS_ANCHORS = 'main section.ex-note[id], #qs-h, main .ex-q[id]';
  function posMap() {
    var map = load(POS_KEY, {});
    return isMap(map) ? map : {};
  }
  function anchorTitle(node) {
    if (node.id === 'qs-h') return L('考題', 'Questions', '문제', '過去問');
    if (node.classList.contains('ex-q')) {
      var no = node.querySelector('.ex-q-no');
      return L('考題 ', 'Question ', '문제 ', '過去問 ') + (no ? no.textContent.trim() : '');
    }
    var h = node.querySelector('h2');
    return (h ? h.textContent : node.id).replace(/\s+/g, ' ').trim();
  }
  function initReadingPlace(slug) {
    if (!slug || !storageWorks()) return;
    var settling = false;  // our own jump is not the reader's position
    var pending = null;

    function current() {
      var list = document.querySelectorAll(POS_ANCHORS);
      var best = null;
      var top = 0;
      for (var i = 0; i < list.length; i++) {
        if (!list[i].getClientRects().length) continue;  // hidden (只看未作答)
        var r = list[i].getBoundingClientRect();
        if (r.top > POS_LINE) break;
        best = list[i];
        top = r.top;
      }
      return best ? { id: best.id, dy: Math.round(POS_LINE - top), h: anchorTitle(best).slice(0, 120) } : null;
    }
    function save() {
      if (pending) { clearTimeout(pending); pending = null; }
      if (settling) return;
      var pos = current();
      var map = posMap();
      if (pos) {
        map[slug] = { id: pos.id, dy: pos.dy, t: Date.now() };
        if (pos.h) map[slug].h = pos.h;
      }
      else delete map[slug];  // back above the notes: next visit starts at the top
      store(POS_KEY, map);
    }
    function forget() {
      var map = posMap();
      delete map[slug];
      store(POS_KEY, map);
    }
    window.addEventListener('scroll', function () {
      if (settling || pending) return;
      pending = setTimeout(save, 300);
    }, { passive: true });
    window.addEventListener('pagehide', save);

    var rec = posMap()[slug];
    if (!isMap(rec) || typeof rec.id !== 'string') return;
    var target = document.getElementById(rec.id);
    if (!target || !target.matches(POS_ANCHORS)) { forget(); return; }
    if (window.location.hash.length > 1) return;  // a link to a section wins

    // Blocks still waiting for DN.layoutInSteps have no real height: lay the page out before jumping.
    layoutNow();
    function jump() {
      openDetails(target);
      var r = target.getBoundingClientRect();
      var dy = Math.max(0, Math.min(Number(rec.dy) || 0, Math.max(0, r.height - 40)));
      window.scrollTo(0, Math.max(0, window.pageYOffset + r.top - (POS_LINE - dy)));
    }
    function settle() {
      if (!settling) return;
      settling = false;
      ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (type) {
        window.removeEventListener(type, settle, true);
      });
    }
    settling = true;
    // The browser's own reload scroll restoration would fight the jump.
    try { if ('scrollRestoration' in history) history.scrollRestoration = 'manual'; } catch (e) { /* ignore */ }
    jump();
    // Any input from the reader ends the restore; until then, re-apply it
    // once fonts and late layout have settled.
    ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (type) {
      window.addEventListener(type, settle, { capture: true, passive: true });
    });
    function finish() {
      if (!settling) return;
      jump();
      requestAnimationFrame(function () { setTimeout(settle, 100); });
    }
    if (document.readyState === 'complete') setTimeout(finish, 0);
    else window.addEventListener('load', finish);
    setTimeout(finish, 3000);
    showResumeHint(anchorTitle(target), function () {
      settle();
      forget();
      window.scrollTo(0, 0);
    });
  }
  function showResumeHint(title, restart) {
    var box = el('div', 'ex-resume');
    box.setAttribute('role', 'status');
    box.appendChild(el('span', 'ex-resume-text', L('已回到上次閱讀位置：〈' + title + '〉', 'Back where you left off: ' + title, '지난번 읽던 위치로 돌아왔습니다: ' + title,
      '前回読んでいた位置に戻りました：〈' + title + '〉')));
    var top = el('button', 'ex-resume-top', L('從頭開始', 'Start from the top', '처음부터 보기', '最初から読む'));
    var close = el('button', 'ex-resume-close', '×');
    close.setAttribute('aria-label', L('關閉提示', 'Close', '닫기', '通知を閉じる'));
    top.type = close.type = 'button';
    box.appendChild(top);
    box.appendChild(close);
    function dismiss() { box.remove(); }
    top.addEventListener('click', function () { restart(); dismiss(); });
    close.addEventListener('click', dismiss);
    document.body.appendChild(box);
    // Leave quietly after a while unless the reader is using it.
    setTimeout(function () {
      if (!box.contains(document.activeElement) && !box.matches(':hover')) dismiss();
    }, 12000);
  }

  // Blocks that DN.layoutInSteps has not reached yet get their real size (blog-shared.js).
  function layoutNow() {
    if (window.DN && DN.layoutNow) DN.layoutNow();
    else document.documentElement.classList.remove('dn-lazy');
  }

  // ------------------------------------------------------------ wide tables
  // A note table wider than its box keeps its first column in view and fades at
  // the right edge until it is scrolled to the end (.ex-wide / .ex-end).
  function initWideTables() {
    var wraps = document.querySelectorAll('.ex-notes .ex-table-wrap');
    function atEnd(wrap) { return wrap.scrollLeft + wrap.clientWidth >= wrap.scrollWidth - 4; }
    function edge(wrap) { wrap.classList.toggle('ex-end', atEnd(wrap)); }
    function measure() {
      // .ex-wide lets the first column wrap, so measure the plain tables. All writes, then
      // all reads: one layout instead of one per table.
      wraps.forEach(function (wrap) { wrap.classList.remove('ex-wide'); });
      var wide = [].map.call(wraps, function (wrap) { return wrap.scrollWidth > wrap.clientWidth + 4; });
      wraps.forEach(function (wrap, i) { wrap.classList.toggle('ex-wide', wide[i]); });
      var ends = [].map.call(wraps, atEnd);
      wraps.forEach(function (wrap, i) { wrap.classList.toggle('ex-end', ends[i]); });
    }
    wraps.forEach(function (wrap) {
      wrap.addEventListener('scroll', function () { edge(wrap); }, { passive: true });
    });
    window.addEventListener('resize', measure);
    // Measuring a table below the first screens would lay it out before its turn.
    if (window.DN && DN.afterLayout) DN.afterLayout(measure);
    else measure();
  }

  // ------------------------------------------------------------ image links
  // Folded on phones only. Wider screens and print always show the list (CSS does
  // it before paint), so there the heading is no control for the keyboard either.
  function initImageLinks(links) {
    var wide = window.matchMedia('(min-width: 768px)');
    var summary = links.querySelector('summary');
    var reopened = false;
    function sync() {
      links.open = wide.matches;
      summary.tabIndex = wide.matches ? -1 : 0;
    }
    summary.addEventListener('click', function (event) {
      if (wide.matches) event.preventDefault();
    });
    if (wide.addEventListener) wide.addEventListener('change', sync);
    window.addEventListener('beforeprint', function () {
      reopened = !links.open;
      links.open = true;
    });
    window.addEventListener('afterprint', function () {
      if (reopened && !wide.matches) links.open = false;
      reopened = false;
    });
    sync();
  }

  // ------------------------------------------------------------ TOC scrollspy
  // Chapter pages: mark the 本章目錄 entry of the section being read
  // (aria-current="location" plus a highlight) and keep it inside the visible
  // sidebar. Only the sidebar's own scroll position moves, never the page's.
  var SPY_LINE = 0.3;  // a section is "current" once its top passed 30% of the window
  function initTocSpy() {
    var links = document.querySelectorAll('.ex-toc a');
    if (!links.length || !window.IntersectionObserver) return;
    var byId = {}, order = [];
    links.forEach(function (link) {
      var href = link.getAttribute('href') || '';
      var id = href.charAt(0) === '#' ? href.slice(1) : '';
      var node = id ? document.getElementById(id) : null;
      if (!node) return;
      // #concepts-h and #qs-h are headings; the block they open is the section.
      var anchor = node.matches('section') ? node : (node.closest('section') || node);
      if (!own(byId, id)) { byId[id] = { id: id, el: anchor, links: [] }; order.push(byId[id]); }
      byId[id].links.push(link);
    });
    if (!order.length) return;
    order.sort(function (a, b) {
      return a.el === b.el ? 0 : (a.el.compareDocumentPosition(b.el) & 4 ? -1 : 1);
    });
    var reduced = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    var shown = null;

    function keepVisible(link) {
      var box = link.closest('.ex-toc-side');
      if (!box || !link.getClientRects().length || box.scrollHeight <= box.clientHeight + 1) return;
      var b = box.getBoundingClientRect(), r = link.getBoundingClientRect();
      var pad = 8, top = box.scrollTop;
      if (r.top < b.top + pad) top += r.top - b.top - pad;
      else if (r.bottom > b.bottom - pad) top += r.bottom - b.bottom + pad;
      else return;
      top = Math.max(0, top);
      if (typeof box.scrollTo === 'function') box.scrollTo({ top: top, behavior: reduced ? 'auto' : 'smooth' });
      else box.scrollTop = top;
    }
    function update() {
      var line = (window.innerHeight || document.documentElement.clientHeight || 0) * SPY_LINE;
      var best = null;
      for (var i = 0; i < order.length; i++) {
        if (!order[i].el.getClientRects().length) continue;  // hidden (只看未作答)
        if (order[i].el.getBoundingClientRect().top <= line) best = order[i];
        else break;
      }
      if (best === shown) return;
      if (shown) shown.links.forEach(function (link) { link.removeAttribute('aria-current'); });
      shown = best;
      if (!best) return;
      best.links.forEach(function (link) { link.setAttribute('aria-current', 'location'); });
      best.links.forEach(keepVisible);
    }
    // The observed band is the top 30% of the window: a section enters or
    // leaves it exactly when its top crosses the reading line.
    var io = new IntersectionObserver(update, { rootMargin: '0px 0px -70% 0px', threshold: [0, 1] });
    order.forEach(function (item) { io.observe(item.el); });
    window.addEventListener('resize', update);
    update();
  }

  function init() {
    var search = document.querySelector('[data-exam-search]');
    if (search && window.fetch) initSearch(search);
    var rank = document.getElementById('ex-rank');
    if (rank) initRank(rank);
    var conceptList = document.getElementById('cx-all');
    if (conceptList) initConcepts(conceptList);
    var conceptHub = document.querySelector('[data-cx-hub]');
    if (conceptHub) initConceptHub(conceptHub);
    // Before revealTarget: folding the list for phones must not close it again for a link to it.
    var links = document.querySelector('.ex-links details');
    if (links && window.matchMedia) initImageLinks(links);
    revealTarget();
    window.addEventListener('hashchange', revealTarget);
    document.querySelectorAll('.ex-mode').forEach(function (btn) {
      btn.addEventListener('click', function () { setMode(btn.getAttribute('data-mode')); });
    });
    setMode(load(MODE_KEY, 'browse') === 'quiz' ? 'quiz' : 'browse');
    document.querySelectorAll('.ex-q').forEach(wireQuestion);
    var bar = document.querySelector('[data-exam-bar]');
    var barApi = bar ? wireExamBar(bar) : null;
    window.addEventListener('storage', syncPaperFromStorage);
    var kind = pageKind();
    var CLEAR_SCOPE = JA ? { chapter: 'この章', year: 'この試験問題', book: 'このページ' }
      : KO ? { chapter: '이 챕터', year: '이 시험지', book: '이 페이지' }
      : EN ? { chapter: 'this chapter', year: 'this paper', book: 'this page' }
      : { chapter: '本章', year: '本卷', book: '本頁' };
    var modeBar = document.querySelector('.ex-mode');
    modeBar = modeBar && modeBar.closest('.ex-toolbar');
    if (CLEAR_SCOPE[kind] && modeBar && document.querySelector('.ex-q')) {
      var cards = pageCards();
      var resumed = kind === 'year' && barApi ? loadPaper(pageSlug()) : null;
      if (resumed) {
        // 開始計時作答 was pressed and the paper not handed in: continue it.
        paperKey = pageSlug();
        paper = resumed;
        restoreFromPaper(cards);
        var away = typeof resumed.seen === 'number' ? Math.max(0, Date.now() - resumed.seen) : 0;
        savePaper(function (p) { p.start += away; });
        if (paper) barApi.start(paper.start);
      } else {
        restoreFromProgress(cards);
      }
      var scope = CLEAR_SCOPE[kind];
      modeBar.parentNode.insertBefore(buildAnswerBar(L('清除' + scope + '作答紀錄', 'Clear the answers on ' + scope, scope + ' 풀이 기록 지우기', scope + 'の解答記録を消去'), scope),
        modeBar.nextSibling);
      updateAnswerBar();
    }
    var form = document.querySelector('[data-practice-form]');
    if (form && barApi) initPractice(form, barApi);
    if (kind === 'chapter') {
      initReadingPlace(pageSlug());
      initReading(chapterSlug());
      initTocSpy();
      initWideTables();
    }
    var continueBox = document.querySelector('.ex-continue');
    if (continueBox) initContinue(continueBox);
    var list = document.getElementById('ex-review-list');
    if (list) renderReview(list);
    if (document.querySelector('.ex-progress')) initProgress();
    var slideTools = document.querySelector('[data-sl-tools]');
    if (slideTools) initSlides(slideTools);
    var cardTable = document.querySelector('.sl-dx[data-cards]');
    if (cardTable) initSlideCards(cardTable);
    Array.prototype.forEach.call(document.querySelectorAll('select[data-sl-sort]'), initSlideSort);
    if (document.querySelector('.sl-dx')) initSlideRows();
    var quiz = document.querySelector('section[data-sl-quiz]');
    if (quiz) initSlideQuiz(quiz);
    var slideTabs = document.querySelector('.sl-tabs');
    if (slideTabs) initSlideTabs(slideTabs);
    if (cardTable) initSlideXrefs();  // after the tabs, so a #card-… link can switch to 玻片題
    document.querySelectorAll('.ex-anki').forEach(function (btn) {
      btn.addEventListener('click', function () {
        examData().then(function (data) {
          var scope = btn.getAttribute('data-scope');
          var wrong = wrongSet();
          var rows = scope === 'wrong'
            ? data.questions.filter(function (q) { return wrong.indexOf(q.id) !== -1; })
            : data.questions;
          download(scope === 'wrong' ? 'derm-board-wrong.csv' : 'derm-board-all.csv', ankiRows(rows));
        });
      });
    });
    var clear = document.querySelector('.ex-clear-wrong');
    if (clear) {
      clear.addEventListener('click', function () {
        store(WRONG_KEY, []);
        if (list) renderReview(list);
      });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

// Korean and Japanese exam pages (D-29, D-30): the header search (blog-shared.js and its lazy
// search bundle) lists site pages by their Chinese URL. Point the results at
// the published pages in this language (listed on <main data-site-routes>) as soon as they
// are drawn, and let Enter open the rendered link, since the shared runtime
// opens its stored URL. This runs right after blog-shared.js, before search
// can open, and covers every way results are drawn (title fallback, empty
// query, the search bundle and a section link under an article).
(function () {
  'use strict';
  var main = document.querySelector('main[data-site-routes]');
  if (!main) return;
  var routes = {}, base = '/' + document.documentElement.lang;
  main.getAttribute('data-site-routes').split(' ').forEach(function (r) { if (r) routes[r] = true; });
  function siteHref(href) {
    if (!href || href.charAt(0) !== '/' || href.charAt(1) === '/') return null;
    var cut = href.search(/[?#]/), path = cut < 0 ? href : href.slice(0, cut);
    if (!routes[path]) return null;
    return (path === '/' ? base : base + path) + (cut < 0 ? '' : href.slice(cut));
  }
  function fix(root) {
    if (!root || !root.querySelectorAll) return;
    [].forEach.call(root.querySelectorAll('a[href]'), function (a) {
      var own = siteHref(a.getAttribute('href'));
      if (own) a.setAttribute('href', own);
    });
  }
  var watched = null;
  function watch() {
    var results = document.getElementById('dn-cmdk-results');
    if (!results || results === watched) return;
    watched = results;
    fix(results);
    new MutationObserver(function () { fix(results); }).observe(results, { childList: true, subtree: true });
  }
  if (window.MutationObserver) {
    // The dialog is built on first use; watch for it until then.
    var body = new MutationObserver(function () {
      watch();
      if (watched) body.disconnect();
    });
    body.observe(document.body, { childList: true });
    watch();
  }
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || !e.target || e.target.id !== 'dn-cmdk-input') return;
    // Enter that confirms a Hangul composition: let the IME finish it, but
    // keep the search from opening a result.
    if (e.isComposing || e.keyCode === 229) { e.stopImmediatePropagation(); return; }
    var row = document.querySelector('#dn-cmdk-results .row.active');
    var link = row && (row.tagName === 'A' ? row : row.querySelector('a[href]'));
    var href = link && link.getAttribute('href');
    href = siteHref(href) || href;
    if (!href || (href + '/').replace(/[?#]/, '/').indexOf(base + '/') !== 0) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    try {
      if (typeof window.gtag === 'function') window.gtag('event', 'search_result_click', {
        result_url: href, result_position: Number(row.getAttribute('data-idx')) || 0
      });
    } catch (err) {}
    location.href = href;
  }, true);
})();
