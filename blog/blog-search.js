/* blog-search.js — grouped header search results (patient articles + exam notes).
 *
 * Lazy-loaded by DN.initCmdK the first time the search dialog opens; the
 * shared runtime keeps its own title search as the fallback. Pagefind splits
 * Traditional Chinese into single characters, so a query such as 「乾癬」 or
 * 「異位性皮膚炎」 misses most pages. Exact substring matches over article
 * titles/headings and exam section headings (nav-search.json of the page's
 * language, see EXAM_LANG) are listed first; Pagefind full text follows,
 * retried character by character when an exact Chinese query finds little.
 */
(function () {
  'use strict';
  var DN = window.DN;
  if (!DN) return;

  var CJK = /[\u3400-\u9fff\uf900-\ufaff]/;
  var MAX_ARTICLES = 6;
  var MAX_EXAM = 8;
  var GENERIC_SUBS = { '重點整理': 1, '考題': 1, '本章考點': 1, '圖片與延伸閱讀': 1, '本章目錄': 1,
    'Study notes': 1, 'Questions': 1, 'Key concepts': 1, 'Images and further reading': 1, 'Chapter outline': 1,
    '핵심 정리': 1, '기출문제': 1, '이 챕터의 출제 포인트': 1, '사진 및 추가 자료': 1, '이 챕터 목차': 1,
    '章の要点': 1, '過去問': 1, 'この章の出題ポイント': 1, '画像と参考資料': 1, 'この章の目次': 1 };
  // The exam notes of each site language: its exam pages, the two hub pages listed
  // with the chapters, and the label of the exam group of results.
  // /zh-hans pages search the Simplified index (_gen_hans_pages.py, D-31).
  var EXAM_LANG = {
    zh: { base: '/exam', hub: '皮膚科專科醫師考試重點整理', concepts: '考點總覽', label: '考試重點' },
    hans: { base: '/zh-hans/exam', hub: '皮肤科专科医师考试重点整理', concepts: '考点总览', label: '考试重点' },
    en: { base: '/en/exam', hub: 'Taiwan Dermatology Board Exam Review', concepts: 'Key Concepts Overview', label: 'Board exam notes' },
    ko: { base: '/ko/exam', hub: '대만 피부과 전문의 시험 핵심 정리', concepts: '출제 포인트 총정리', label: '전문의 시험 노트' },
    ja: { base: '/ja/exam', hub: '皮膚科専門医試験（台湾）の要点整理', concepts: '出題ポイント総覧', label: '専門医試験ノート' }
  };
  // Labels of the result list in the page's language.
  var LABEL = {
    zh: { article: '衛教文章', pending: '全文搜尋中…', none: '找不到符合的內容',
      related: '沒有完全符合的內容，以下可能相關。', instead: '沒有找到「{q}」，以下是「{w}」的結果。', count: '{n} 筆結果',
      symptom: '依症狀找到的文章，只供參考，不能代替看診。',
      uncovered: '站上還沒有專門談這個問題的文章。症狀持續、變嚴重或不放心時，請找皮膚科醫師看診。' },
    en: { article: 'Articles', pending: 'Searching full text…', none: 'No matching content found',
      related: 'Nothing matches exactly. These may be related.', instead: 'Nothing found for “{q}”. Showing results for “{w}”.', count: '{n} results',
      symptom: 'Articles found by symptom, for reference only. They do not replace a doctor’s visit.',
      uncovered: 'No article here is about this problem yet. If it lasts, gets worse or worries you, please see a dermatologist.' },
    ko: { article: '건강 정보 글', pending: '전문 검색 중…', none: '일치하는 내용이 없습니다',
      related: '정확히 일치하는 내용이 없습니다. 관련될 수 있는 글입니다.', instead: '‘{q}’에 대한 결과가 없어 ‘{w}’의 결과를 표시합니다.', count: '결과 {n}개',
      symptom: '증상으로 찾은 글이며 참고용입니다. 진료를 대신할 수 없습니다.',
      uncovered: '아직 이 문제를 다룬 글이 없습니다. 증상이 계속되거나 심해지거나 걱정되면 피부과 진료를 받으세요.' },
    ja: { article: '健康情報の記事', pending: '全文検索中…', none: '一致する内容が見つかりません',
      related: '完全に一致する内容はありません。関連しそうなページです。', instead: '「{q}」は見つかりませんでした。「{w}」の結果を表示しています。', count: '{n} 件の結果',
      symptom: '症状から見つかった記事です。参考用であり、診察の代わりにはなりません。',
      uncovered: 'この症状を専門に扱う記事はまだありません。症状が続く、悪化する、心配なときは皮膚科を受診してください。' }
  };
  // The page's language: /ko pages are Korean (D-28), /ja Japanese (D-30), /en English.
  function pageLang(S) { return S.lang || (DN.detectLang ? DN.detectLang() : (S.isEn ? 'en' : 'zh')); }
  function examLang(S) { return (DN.isHansMirror && DN.isHansMirror() && EXAM_LANG.hans) || EXAM_LANG[pageLang(S)] || EXAM_LANG.zh; }
  // Everyday words for an article (2026-12-22, from the site's Search Console queries). A query
  // that is, holds or begins one of them lists that article first. Only names of the same
  // condition, drug or procedure: these are search words, never text shown on the site.
  var WORDS = {
    'acne-overview': '痘痘,青春痘,痤瘡,粉刺,閉鎖性粉刺,acne,口服 A 酸,羅可坦,isotretinoin,accutane,A 酸懷孕,A 酸可以懷孕,A 酸能懷孕,A 酸避孕,A 酸備孕,懷孕 A 酸,懷孕吃 A 酸,懷孕可以吃 A 酸',
    'acne-scar-treatment': '痘疤,凹疤,acne scar',
    'actinic-keratosis-scc': '日光性角化,日光角化,光化性角化,波文氏症,波文氏病,鱗狀細胞癌,皮膚癌,actinic keratosis',
    'alopecia-areata': '圓禿,圓形禿,鬼剃頭,斑禿,alopecia areata',
    'atopic-dermatitis-overview': '異位性皮膚炎,異位性濕疹,atopic dermatitis',
    'bimekizumab-hidradenitis-suppurativa': 'bimekizumab',
    'biologics-overview': '生物製劑,標靶藥,JAK 抑制劑,JAK抑制劑,小分子標靶,biologics',
    'bullous-pemphigoid': '類天疱瘡,bullous pemphigoid,pemphigoid',
    'contact-dermatitis': '接觸性皮膚炎,過敏性接觸性皮膚炎,貼膚試驗,貼布試驗,染髮過敏,contact dermatitis',
    'cutaneous-t-cell-lymphoma': '皮膚淋巴瘤,蕈狀肉芽腫,mycosis fungoides,ctcl',
    'dermatologic-oral-examination': '嘴破,口腔切片,舌頭切片,口腔白斑,口腔黏膜,oral mucosa',
    'dupilumab-long-term-maintenance': '杜避炎,杜必炎,dupilumab,dupixent',
    'epidermoid-cyst': '粉瘤,表皮囊腫,epidermoid cyst',
    'filler-vascular-occlusion': '玻尿酸,填充物,血管栓塞',
    'hairloss-myths': '落髮,掉髮,掉頭髮,雄性禿,禿頭,落健,落建,hair loss',
    'hand-eczema-overview': '手部濕疹,手濕疹,手指濕疹,富貴手,汗皰疹,汗疱疹,hand eczema',
    'herpes-zoster-overview': '帶狀疱疹,皮蛇,飛蛇,生蛇,疱疹後神經痛,欣剋疹,shingrix,herpes zoster,zoster,shingles',
    'hidradenitis-suppurativa': '化膿性汗腺炎,hidradenitis suppurativa,hidradenitis,hs',
    'isotretinoin-clinical': '口服 A 酸,羅可坦,isotretinoin,accutane',
    'laser-dermatology': '雷射,激光,脈衝光,皮秒,laser',
    'melasma-myths': '肝斑,三合一藥膏,tri-luma,triluma,melasma',
    'mpox-care': '猴痘,M 痘,mpox',
    'nail-psoriasis-topical-intralesional': '指甲乾癬,乾癬指甲,nail psoriasis',
    'nhi-derm-drugs': '健保,健保給付',
    'perioral-dermatitis-guide': '口周皮膚炎,口周炎,口周皮炎,口周圍皮膚炎,嘴周皮膚炎,嘴周,口周,嘴巴周圍,嘴邊,perioral dermatitis,perioral,periorificial dermatitis',
    'photodynamic-therapy-overview': '光動力,pdt',
    'prurigo-nodularis': '結節性癢疹,結節癢疹,癢疹,prurigo nodularis,prurigo',
    'psoriasis-overview': '乾癬,牛皮癬,銀屑病,psoriasis',
    'rosacea-myths': '酒糟,玫瑰痤瘡,rosacea',
    'skin-biopsy-excision': '皮膚切片,切片前,切片後,切片傷口,切除手術,biopsy,excision',
    'skin-whitening-agents': '美白,氫醌,對苯二酚,傳明酸,hydroquinone,tri-luma',
    'spironolactone-dermatology-safety': 'spironolactone,aldactone,愛達信',
    'sunscreen-myths': '防曬,SPF,sunscreen',
    'targeted-therapy-skin': 'TKI,EGFR,targeted therapy',
    'tinea-myths': '香港腳,灰指甲,灰甲,足癬,甲癬,股癬,tinea',
    'toenail-mechanical-disorders': '腳趾甲,腳指甲,趾甲變形,甲溝炎,凍甲,嵌甲,toenail',
    'topical-acids-patient': 'A 醇,杜鵑花酸,壬二酸,A 酸,果酸,水楊酸,azelaic acid',
    'topical-steroids-guide': '類固醇,類固醇藥膏,topical steroid,topical corticosteroid',
    'urticaria-overview': '蕁麻疹,風疹塊,urticaria',
    'vitiligo': '白斑,白癜風,vitiligo',
    'warts-overview': '病毒疣,菜花,雞眼,尋常疣,足底疣,扁平疣,wart'
  };
  // What readers call a symptom, and the articles that describe it, likeliest first (D-38; the
  // physician approves this table). It only finds articles: the reader is told it is no diagnosis.
  // The longest phrase the query holds decides; the name of a disease (WORDS) still comes first.
  var SYMPTOMS = [
    ['臉紅,臉泛紅,臉潮紅,臉頰紅,鼻子紅,臉發燙,臉上血絲,臉上微血管,facial redness,red face,flushing', 'rosacea-myths,perioral-dermatitis-guide'],
    ['嘴巴旁邊長疹子,嘴巴周圍紅,嘴巴周圍長痘,鼻子旁邊脫皮,rash around mouth', 'perioral-dermatitis-guide'],
    ['臉脫皮,臉癢,臉過敏,臉紅癢,itchy face', 'atopic-dermatitis-overview,contact-dermatitis,perioral-dermatitis-guide,rosacea-myths'],
    ['眼皮癢,眼皮腫,眼皮脫皮,itchy eyelids,eyelid', 'atopic-dermatitis-overview,contact-dermatitis,urticaria-overview'],
    ['長痘,冒痘,痘子,長粉刺,黑頭,白頭,背上長痘,背部長痘,pimple,pimples,blackheads', 'acne-overview,topical-acids-patient'],
    ['下巴長痘,月經前長痘,生理期長痘', 'acne-overview,spironolactone-dermatology-safety,perioral-dermatitis-guide'],
    ['痘印,痘痘留下紅印,痘痘凹洞,acne marks', 'acne-scar-treatment,skin-whitening-agents,acne-overview'],
    ['臉上長斑,臉上斑,黑斑,曬斑,雀斑,臉上咖啡色,臉變黑,dark spots,freckles', 'melasma-myths,laser-dermatology,skin-whitening-agents'],
    ['皮膚變白,皮膚白白一塊,白色斑塊,臉上白斑,長白點,white patches', 'vitiligo'],
    ['黑痣,長痣,痣變大,痣流血,痣癢,痣變黑,黑色素瘤,mole,moles', 'skin-biopsy-excision,laser-dermatology'],
    ['傷口不會好,傷口一直不好,不癒合,粗粗的紅斑,曬太陽長斑塊,老人皮膚癌', 'actinic-keratosis-scc,skin-biopsy-excision'],
    ['摸到硬塊,皮下硬塊,皮膚硬塊,皮膚腫塊,皮下腫塊,皮膚長一顆,皮下一顆,lump under skin', 'epidermoid-cyst,skin-biopsy-excision'],
    ['腋下長膿包,腋下硬塊,腋下長一顆,鼠蹊長膿包,胯下長膿包,屁股長膿包,膿包反覆,armpit lump', 'hidradenitis-suppurativa,epidermoid-cyst'],
    ['腳癢,腳趾縫癢,腳趾癢,香港腳癢,腳臭,腳脫皮,腳底脫皮,腳長水泡,腳起水泡,腳底水泡,itchy feet', 'tinea-myths'],
    ['胯下癢,鼠蹊癢,大腿內側癢,屁股癢,jock itch', 'tinea-myths'],
    ['手癢,手脫皮,手裂,手乾裂,手龜裂,手指裂,手粗,手長水泡,手起水泡,手指水泡,手指癢,itchy hands,cracked hands', 'hand-eczema-overview,contact-dermatitis'],
    ['指甲變厚,指甲變黃,指甲變色,指甲變形,指甲裂,thick nail,yellow nail', 'tinea-myths,toenail-mechanical-disorders,nail-psoriasis-topical-intralesional'],
    ['指甲凹洞,指甲凹凸,指甲凹點,指甲剝離,指甲分離,nail pitting', 'nail-psoriasis-topical-intralesional,toenail-mechanical-disorders,tinea-myths'],
    ['指甲黑線,指甲有黑線,指甲變黑,指甲黑,black line nail', 'skin-biopsy-excision,toenail-mechanical-disorders'],
    ['指甲刺進肉,指甲長進肉,腳趾甲痛,腳趾痛,ingrown', 'toenail-mechanical-disorders'],
    ['腳底長一粒,腳底長繭,腳底硬塊,腳底痛,手指長一粒,手長一粒,長肉芽,私密處長東西,下體長東西,生殖器長東西', 'warts-overview'],
    ['長水泡,起水泡,水泡,水疱,blister,blisters', 'herpes-zoster-overview,bullous-pemphigoid,hand-eczema-overview'],
    ['單側痛,半邊痛,一側長水泡,腰長水泡,背長水泡,一條水泡,皮膚刺痛,皮膚灼熱,painful rash', 'herpes-zoster-overview'],
    ['老人起水泡,長輩起水泡,老人長水泡,長輩長水泡', 'bullous-pemphigoid,herpes-zoster-overview'],
    ['老人癢,長輩癢,老人皮膚癢,老人全身癢,長輩全身癢,長輩濕疹', 'pemphigoid-elderly-eczema,bullous-pemphigoid'],
    ['全身癢,身體癢,皮膚癢,發癢,癢,晚上癢,睡覺癢,itch,itching,itchy skin', 'urticaria-overview,atopic-dermatitis-overview,contact-dermatitis,pemphigoid-elderly-eczema,prurigo-nodularis'],
    ['膨疹,一塊一塊腫,紅腫癢,像蚊子咬,抓了浮起來,嘴唇腫,起風疹,hives', 'urticaria-overview'],
    ['小孩起疹子,小孩皮膚癢,小孩癢,小孩濕疹,寶寶濕疹,寶寶起疹子,嬰兒濕疹,嬰兒起疹子,手肘癢,膝蓋後面癢,baby rash', 'atopic-dermatitis-overview,urticaria-overview'],
    ['起疹子,長疹子,紅疹,疹子,濕疹,過敏,皮膚過敏,rash,eczema', 'urticaria-overview,atopic-dermatitis-overview,contact-dermatitis,hand-eczema-overview'],
    ['濕疹治不好,濕疹擦不好,濕疹一直不好', 'refractory-atopic-dermatitis-workup,pemphigoid-elderly-eczema,contact-dermatitis'],
    ['皮膚乾,皮膚乾癢,冬天癢,皮膚乾燥,dry skin', 'atopic-dermatitis-overview,dermatology-faq'],
    ['脫屑,皮屑,銀白色皮屑,手肘脫皮,膝蓋脫皮,紅斑脫皮,scaly', 'psoriasis-overview,atopic-dermatitis-overview'],
    ['抓破結痂,越抓越癢,抓到長硬塊,癢到長一粒一粒', 'prurigo-nodularis,atopic-dermatitis-overview'],
    ['戴耳環癢,耳環過敏,化妝品過敏,染髮頭皮癢,金屬過敏,ok 繃過敏,貼布過敏', 'contact-dermatitis,hand-eczema-overview'],
    ['頭髮變少,頭髮稀疏,髮際線,頭頂稀疏,頭髮變細,掉頭髮很多,thinning hair', 'hairloss-myths,alopecia-areata'],
    ['掉一塊頭髮,頭髮掉一塊,一塊沒頭髮,頭上禿一塊,bald patch', 'alopecia-areata'],
    ['嘴巴破,嘴巴破不好,舌頭破,舌頭白,嘴巴白,嘴巴裡白白,牙齦破皮,mouth sore,mouth sores', 'dermatologic-oral-examination'],
    ['曬傷,曬黑,sunburn', 'sunscreen-myths'],
    ['擦藥皮膚變薄,藥膏擦太久,停藥變嚴重', 'topical-steroids-guide'],
    ['疤痕,蟹足腫,凸起的疤,scar,keloid', 'acne-scar-treatment,laser-dermatology']
  ];
  // Common complaints no published article is about: the reader is told so, then sees the related
  // articles, if any. _test_search_results.cjs fails when a published title covers one of them.
  var UNCOVERED = [
    ['頭皮屑,頭皮癢,頭皮脫屑,頭皮紅,脂漏性皮膚炎,脂漏,dandruff', 'psoriasis-overview'],
    ['疥瘡,疥蟲,scabies', ''], ['蚊子,蚊蟲,蟲咬,跳蚤,床蝨,小黑蚊,mosquito,insect bite,bed bugs', ''],
    ['汗斑,皮膚念珠菌', ''], ['毛囊炎,folliculitis', 'acne-overview,hidradenitis-suppurativa'],
    ['蜂窩性組織炎,cellulitis', ''], ['唇疱疹,口唇疱疹,單純疱疹,嘴唇長水泡,cold sore', ''],
    ['狐臭,腋下臭', ''], ['手汗,多汗,流汗很多,腋下多汗', ''], ['汗疹,痱子,heat rash', ''], ['尿布疹,紅屁股,diaper rash', ''],
    ['燙傷,燒傷', ''], ['頭蝨', ''], ['凍瘡', ''], ['黑眼圈', ''], ['妊娠紋,生長紋,stretch marks', ''], ['皮贅,老人斑,skin tag', 'skin-biopsy-excision,laser-dermatology']
  ];
  // Words around a symptom that change nothing: 腳「很」癢, 頭髮「一直」掉.
  var FILLER = /很|超|非常|一直|有[點点]|突然|常常|最近|怎[麼么][辦办]|是什[麼么]|怎[麼么]了|[為为]什[麼么]|的|了|[嗎吗]|好(?=[癢痛紅红乾干])/g;
  // Lists of articles match almost any query: after the pages that answer it.
  var LISTS = /^(?:\/en)?\/(?:glossary|dashboard)$/;
  // The home page and the list of articles name every topic and answer none.
  var HUBS = /^(?:\/en)?\/(?:blog)?$|^\/en$/;
  var EXAM = null;
  var examLoading = null;
  var lastSearch = null;
  var lastPainted = null, lastMatches = [];
  var EXAM_BY_URL = {};

  function escapeHtml(value) {
    return String(value || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeSiteUrl(value) {
    var url = String(value || '').replace(/[\u0000-\u001f\u007f]/g, '');
    if (url[0] !== '/' || url[1] === '/' || url.includes('\\')) return '/';
    return url;
  }

  // Pagefind reports file URLs (/blog/acne.html, /exam/); the site serves clean ones.
  function cleanUrl(value) {
    var url = String(value || '').split('?')[0];
    var hash = url.indexOf('#') >= 0 ? url.slice(url.indexOf('#')) : '';
    url = url.split('#')[0].replace(/\.html$/, '').replace(/\/index$/, '/');
    if (url.length > 1) url = url.replace(/\/$/, '');
    return url + hash;
  }

  // A published Korean or Japanese site page (/ko/blog/x) is the same result as the
  // catalog's /blog/x, which ko-runtime.js shows as /ko/blog/x (D-29, D-30); so is
  // a Simplified page, whose links blog-lang.js rewrites.
  function pageKey(url) {
    return cleanUrl(url).split('#')[0].replace(/^\/(?:ko|ja|zh-hans)(?=\/(?!exam(?:\/|$))|$)/, '') || '/';
  }

  // /exam and the same section in another language (/en/exam, /ko/exam, /ja/exam, /zh-hans/exam).
  function kindOf(url) {
    return /^\/(?:[a-z]{2}\/|zh-hans\/)?exam(?:\/|$)/.test(url) ? 'exam' : 'article';
  }

  // Escaped text with every query word wrapped in <mark> (case-insensitive).
  // Split the raw text first so a match can never land inside an entity.
  function highlight(text, words) {
    var parts = words.map(function (w) {
      return w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }).filter(Boolean);
    if (!parts.length) return escapeHtml(text);
    return String(text || '').split(new RegExp('(' + parts.join('|') + ')', 'gi')).map(function (piece, i) {
      return i % 2 ? '<mark>' + escapeHtml(piece) + '</mark>' : escapeHtml(piece);
    }).join('');
  }

  // Pagefind excerpts are raw text plus <mark> tags: escape all, then restore marks.
  function excerptHtml(value) {
    var text = String(value || '').replace(/\u200b/g, '').replace(/^(?:-\d\d){1,2}\.?\s*/, '')  // the tail of a cut date
      .replace(/<(\/?)mark>/gi, '\u0001$1\u0002');
    return escapeHtml(text.replace(/<[^>]*>/g, '')).replace(/\u0001(\/?)\u0002/g, '<$1mark>');
  }

  function loadExam(S) {
    if (EXAM || examLoading || DN.noExamNotes) return;
    var lang = examLang(S);
    examLoading = fetch(lang.base + '/nav-search.json', { credentials: 'omit' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!Array.isArray(data)) throw new Error('exam index');
        var list = [{ url: lang.base, title: lang.hub, heads: [] },
                    { url: lang.base + '/concepts', title: lang.concepts, heads: [] }];
        data.forEach(function (row) {
          if (!Array.isArray(row) || !/^\d+$/.test(String(row[0]))) return;
          list.push({
            url: lang.base + '/fitz-' + row[0],
            title: 'Ch.' + row[0] + ' ' + String(row[1] || '') + (row[4] ? ' · ' + String(row[4]) : ''),
            aliases: Array.isArray(row[3]) ? row[3].join(' ') : '',
            names: [String(row[1] || '')].concat(Array.isArray(row[3]) ? row[3] : []),
            heads: (Array.isArray(row[2]) ? row[2] : []).filter(function (h) {
              return Array.isArray(h) && /^[a-z0-9-]+$/.test(String(h[0]));
            }).map(function (h) { return { id: String(h[0]), text: String(h[1] || '') }; })
          });
        });
        list.forEach(function (item) {
          item.norm = fold(S.norm(item.title + ' ' + (item.aliases || '')));
          item.exact = (item.names || []).map(function (t) { return fold(S.norm(t)); });
          item.heads.forEach(function (h) { h.norm = fold(S.norm(h.text)); });
          EXAM_BY_URL[item.url] = item;
        });
        EXAM = list;
        if (lastSearch && lastSearch.S.fresh(lastSearch.q, lastSearch.epoch)) lastSearch.S.rerender();
      })
      .catch(function () { examLoading = null; });
  }

  // The site writes both 疱/皰 and 麻/痲 (帶狀疱疹, 帶狀皰疹), and readers 水泡, 乾蘚, 尋麻疹; match either.
  var VARIANT = { '皰': '疱', '泡': '疱', '痲': '麻', '週': '周', '痒': '癢', '蘚': '癬', '廯': '癬', '藓': '癣' };
  function fold(text) {
    return String(text || '').replace(/[皰泡痲週痒蘚廯藓]/g, function (c) { return VARIANT[c]; })
      .replace(/尋(?=麻)/g, '蕁').replace(/寻(?=麻)/g, '荨')
      .replace(/([\u3400-\u9fff]) +(?=[a-z0-9])|([a-z0-9]) +(?=[\u3400-\u9fff])/g, '$1$2');
  }

  // A Simplified query on the Traditional pages (银屑病, 荨麻疹): the characters of the titles, section
  // headings and exam chapters, each Simplified form above its Traditional one. Forms that those
  // Traditional texts use too (台, 制, 松) are left out (_test_search_results.cjs); 发, 干 and 制 (抑制剂 but 生物製劑) depend on the word.
  var HANS = '万与专业丛东丝两严个临为举么义乌乐习书买争于亚产亲从仪众优会传伤伪体余侣侧儿兰关兴兹养内写冲决况冻净减几凯击凿则刚创别剂剥剧办务动劲势区医单卫却历压厘厢参双变叠叶号后吗听启员咨响团围国图圆坏块声处备复够头妆妇婴学宝实宠审宽对寻导尔尝尽层属岁币师带帮并广库应开异张弥弹强归当录征径御忆怀态总恒恶恼惧惯扩扰抠护报担拟择挡挤损换据掺摆敛数断无旧时显晒晕暂术机杀杂杆条来杨极构枢标树栖样桥检榈槛槟横樱欧气氢汇汉沟没泽洁浅浆测浓涂润淀渐渗温湾湿溃滚滞满滤滥潜灯点烟烦烧烫热爱状独献环现电画畴疖疗疟疡疬疮疯痒癞癣皑皱盐监盖着睾矶矿码砜础确碍碱离秃种积称稳窝筛简类粪紧红纤约级纪纯纳纹线绀组细织终绍经绑结绕给绝统绩绪续维绵绷综绿缓缔编缘缝缩网罗羟职联肠肤肾肿胀胆胶脉脏脑脓脚脱脸节范荐荨药莱获萝萤营蓝藓虑虫虱虽蚁蛲蝇蝎螨补装见观规视览觉触计认讨让议讯记讲论设证评识诉诊词试话询该详语误诱说请诺读谁调谈谢谱贝负败质贫贯贴贵费资赘赛赞赢趋跖踪车轨转轮软轴轻较辅辈辐辑输边达迁过迈运还这进远连迟迹适选递逻遗郁释鉴针钉钙钩钱钳钾铜银链销锁锌错锥键锯镍镜镶长门闭问间闷阅队阳阴阵阶际陆险隐难静页顶项顺须顽顾颂预频颗题颜额颧风飞饮马驱驳驻验骤鱼鲍鲜鳞鸡鸦鸭鹃黄龄龈龙';
  var HANT = '萬與專業叢東絲兩嚴個臨為舉麼義烏樂習書買爭於亞產親從儀眾優會傳傷偽體餘侶側兒蘭關興茲養內寫衝決況凍淨減幾凱擊鑿則剛創別劑剝劇辦務動勁勢區醫單衛卻歷壓釐廂參雙變疊葉號後嗎聽啟員諮響團圍國圖圓壞塊聲處備復夠頭妝婦嬰學寶實寵審寬對尋導爾嘗盡層屬歲幣師帶幫併廣庫應開異張瀰彈強歸當錄徵徑禦憶懷態總恆惡惱懼慣擴擾摳護報擔擬擇擋擠損換據摻擺斂數斷無舊時顯曬暈暫術機殺雜桿條來楊極構樞標樹棲樣橋檢櫚檻檳橫櫻歐氣氫彙漢溝沒澤潔淺漿測濃塗潤澱漸滲溫灣濕潰滾滯滿濾濫潛燈點菸煩燒燙熱愛狀獨獻環現電畫疇癤療瘧瘍癧瘡瘋癢癩癬皚皺鹽監蓋著睪磯礦碼碸礎確礙鹼離禿種積稱穩窩篩簡類糞緊紅纖約級紀純納紋線紺組細織終紹經綁結繞給絕統績緒續維綿繃綜綠緩締編緣縫縮網羅羥職聯腸膚腎腫脹膽膠脈臟腦膿腳脫臉節範薦蕁藥萊獲蘿螢營藍蘚慮蟲蝨雖蟻蟯蠅蠍蟎補裝見觀規視覽覺觸計認討讓議訊記講論設證評識訴診詞試話詢該詳語誤誘說請諾讀誰調談謝譜貝負敗質貧貫貼貴費資贅賽讚贏趨蹠蹤車軌轉輪軟軸輕較輔輩輻輯輸邊達遷過邁運還這進遠連遲跡適選遞邏遺鬱釋鑑針釘鈣鉤錢鉗鉀銅銀鏈銷鎖鋅錯錐鍵鋸鎳鏡鑲長門閉問間悶閱隊陽陰陣階際陸險隱難靜頁頂項順須頑顧頌預頻顆題顏額顴風飛飲馬驅駁駐驗驟魚鮑鮮鱗雞鴉鴨鵑黃齡齦龍';
  function traditional(S, q) {
    if (!/^(?:zh|en)$/.test(pageLang(S)) || (DN.isHansMirror && DN.isHansMirror())) return q;
    return q.replace(/([掉落脱毛头秃染植生])发|发(?=[际根量])/g, '$1髮').replace(/发/g, '發').replace(/干(?=[癣燥皮])/g, '乾').replace(/(抑?)制(?=剂)/g, function (m, keep) { return keep ? m : '製'; })
      .replace(/[\u3400-\u9fff]/g, function (c) { var at = HANS.indexOf(c); return at < 0 ? c : HANT.charAt(at); });
  }

  function hasAll(text, words) {
    return words.every(function (w) { return text.indexOf(w) >= 0; });
  }

  // The symptom a query is about: { slugs, uncovered }, or null.
  var symptomSeen = {};
  function symptomOf(S, q) {
    var hans = DN.isHansMirror && DN.isHansMirror() && window.DNHans, best = null, size = 0;
    if (symptomSeen.q === q && symptomSeen.hans === !!hans) return symptomSeen.found;
    function plain(text) { return fold(S.norm(text)).replace(FILLER, '').replace(/([\u3400-\u9fff]) (?=[\u3400-\u9fff])/g, '$1'); }
    var asked = plain(q);
    function forms(raw) { return [raw].concat(hans ? window.DNHans.convert(raw) : []).map(plain); }
    // Where the query holds the word, or -1; a Latin word only as a whole word.
    function find(w) {
      var at = asked.indexOf(w);
      return at >= 0 && !CJK.test(w) && (/[a-z0-9]/.test(asked.charAt(at - 1)) || /[a-z0-9]/.test(asked.charAt(at + w.length))) ? -1 : at;
    }
    [SYMPTOMS, UNCOVERED].forEach(function (table, uncovered) {
      table.forEach(function (row) {
        row[0].split(',').forEach(function (raw) {
          forms(raw).forEach(function (w) {
            if (w.length <= size || find(w) < 0) return;
            // A single character (癢) is a symptom only alone.
            if (w.length === 1 && asked !== w) return;
            // Two characters inside a longer term (過敏性休克) are that term, not a complaint.
            if (w.length === 2 && CJK.test(w) && asked.replace(/\s/g, '').length > 4) return;
            size = w.length;
            best = { slugs: row[1] ? row[1].split(',') : [], uncovered: !!uncovered };
          });
        });
      });
    });
    // The query names a disease or drug at least as long (異位性濕疹 holds 濕疹): that is what it is about.
    if (best && Object.keys(WORDS).some(function (slug) {
      return WORDS[slug].split(',').some(function (raw) {
        return forms(raw).some(function (w) { return w.length >= size && find(w) >= 0; });
      });
    })) best = null;
    symptomSeen = { q: q, hans: !!hans, found: best };
    return best;
  }

  // The line above the results of a symptom query, in the page's language; '' for any other query.
  function symptomNote(S, q) {
    var found = symptomOf(S, q);
    if (!found) return '';
    var text = (LABEL[pageLang(S)] || LABEL.zh)[found.uncovered ? 'uncovered' : 'symptom'];
    return DN.isHansMirror && DN.isHansMirror() && window.DNHans ? window.DNHans.convert(text) : text;
  }

  // How well an article's everyday words answer the query: 0, or above any title match (100).
  function wordScore(S, url, q) {
    var slug = (/\/blog\/([a-z0-9-]+)$/.exec(url) || [])[1];
    if (!slug) return 0;
    var symptom = symptomOf(S, q), at = symptom ? symptom.slugs.indexOf(slug) : -1;
    return Math.max(at < 0 ? 0 : 109 - at, nameScore(S, slug, q));
  }

  function nameScore(S, slug, q) {
    if (!Object.prototype.hasOwnProperty.call(WORDS, slug)) return 0;
    var hans = DN.isHansMirror && DN.isHansMirror() && window.DNHans, best = 0;
    q = q.replace(/([\u3400-\u9fff]) (?=[\u3400-\u9fff])/g, '$1');
    WORDS[slug].split(',').forEach(function (raw) {
      [raw].concat(hans ? window.DNHans.convert(raw) : []).forEach(function (w) {
        w = fold(S.norm(w));
        var at = q.indexOf(w), latin = !CJK.test(w), size = latin ? w.length / 4 : w.length;
        // A Latin word counts only as a whole word (「hs」 is not in 「months」).
        if (at >= 0 && latin && (/[a-z0-9]/.test(q.charAt(at - 1)) || /[a-z0-9]/.test(q.charAt(at + w.length)))) at = -1;
        if (q === w) best = Math.max(best, 140);
        else if (at >= 0) best = Math.max(best, 110 + Math.min(size, 12));
        else if (q.length > 1 && w.indexOf(q) === 0) best = Math.max(best, 104);
      });
    });
    return best;
  }

  // Characters typed for one another by sound or shape. Only for a query that found nothing.
  var ALIKE = { '型': '形', '克': '可', '味': '位', '班': '斑', '創': '瘡', '姓': '性', '胞': '疱' };
  function alike(text) { return text.replace(/[型克味班創姓胞]/g, function (c) { return ALIKE[c]; }); }

  // One letter or character wrong, missing, extra or swapped with its neighbour.
  function oneSlip(a, b) {
    var i = 0, n = a.length, m = b.length;
    if (a === b || Math.abs(n - m) > 1) return false;
    while (i < n && a[i] === b[i]) i++;
    if (n !== m) return n > m ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
    return a.slice(i + 1) === b.slice(i + 1) ||
      (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  }

  // The query with a mistyped name put right (異味性皮膚炎, 羅克坦, dupixant), or ''. Names come from
  // the word tables. A short name counts only for the pairs above: one other character makes
  // another disease of it (皮膚癌, 皮膚炎). Two possible names: none.
  function corrected(S, q) {
    var hans = DN.isHansMirror && DN.isHansMirror() && window.DNHans, names = {}, found = '', size = 0, close = {};
    q = q.replace(/([\u3400-\u9fff]) (?=[\u3400-\u9fff])/g, '$1');
    function add(list, about) {
      list.split(',').forEach(function (raw) {
        [raw].concat(hans ? window.DNHans.convert(raw) : []).forEach(function (w) { names[fold(S.norm(w))] = about; });
      });
    }
    SYMPTOMS.concat(UNCOVERED).forEach(function (row) { add(row[0], row[0]); });
    Object.keys(WORDS).forEach(function (slug) { add(WORDS[slug], slug); });
    var said = alike(q);
    Object.keys(names).forEach(function (w) {
      if (CJK.test(w)) {
        var at = w.length > 2 ? said.indexOf(alike(w)) : -1;
        if (at >= 0 && w.length > size) { size = w.length; found = q.slice(0, at) + w + q.slice(at + w.length); }
        if (w.length > 4 && q.length > 4 && oneSlip(q, w)) close[names[w]] = close[names[w]] || w;
      } else if (w.length > 5 && q.length > 5 && w[0] === q[0] && oneSlip(q, w)) close[names[w]] = close[names[w]] || w;
    });
    var one = Object.keys(close);
    return found && found !== q ? found : one.length === 1 ? close[one[0]] : '';
  }

  // The article finder on the home and article pages (blog-hub.js) uses the same everyday words.
  DN.articleWordScore = function (slug, query) {
    var S = { norm: DN.normalizeSearchText };
    return wordScore(S, '/blog/' + slug, fold(traditional(S, S.norm(query).replace(/\s+/g, ' '))));
  };
  DN.searchNote = function (query) {
    var S = { norm: DN.normalizeSearchText };
    return symptomNote(S, fold(traditional(S, S.norm(query).replace(/\s+/g, ' '))));
  };
  // ... and the same Simplified-to-Traditional query for its catalog titles (换药 finds 換藥).
  DN.traditionalQuery = function (query) { return traditional({}, query); };

  // On the zh-Hans mirror a Traditional query (kept across a language switch) is also
  // tried in Simplified, once the page's converter is there.
  function hansQuery(S, q) {
    if (!(DN.isHansMirror && DN.isHansMirror() && window.DNHans)) return q;
    return fold(S.norm(window.DNHans.convert(q)));
  }
  // The converter arrived after the query was searched: search again if it changes the query.
  window.addEventListener && window.addEventListener('dn-hans-ready', function () {
    var l = lastSearch;
    if (l && l.S.fresh(l.q, l.epoch) && hansQuery(l.S, fold(l.q)) !== fold(l.q)) l.S.rerender();
  });

  // Korean and Japanese pages: the shared catalog is Chinese. Its titles and tags are
  // translated (ko-runtime.js / ja-runtime.js) before they are searched and highlighted: a
  // title split by <mark> is no longer one known text. The Chinese snippet is left out.
  function localize(S, it) {
    if (!DN.koText || it.local) return;
    it.local = true;
    var cut = String(it.meta || '').split(' \u2014 ')[0];
    it.title = DN.koText(it.title) || it.title;
    it.lmeta = DN.koText(cut) || cut;
    it.url = (DN.koPath && DN.koPath(it.url)) || it.url;
    it.lsearch = ' ' + S.norm(it.title + ' ' + it.lmeta);
  }

  // `apart`: the query's own words when folding joined them (「量表 PASI」 is 「量表pasi」); each may match on its own.
  function localHits(S, q, words, apart) {
    var hits = [];
    var hq = hansQuery(S, q), hwords = hq === q ? words : hq.split(' ').filter(Boolean);
    function matches(text) { return hasAll(text, words) || (apart && hasAll(text, apart)); }
    function found(text) { return matches(text) || (hwords !== words && hasAll(text, hwords)); }
    (S.index() || []).forEach(function (it) {
      if (!it || !it.search) return;
      localize(S, it);
      var word = wordScore(S, it.url, q);
      if (!word && !matches(fold(it.search + (it.lsearch || '')))) return;
      var title = fold(S.norm(it.title));
      hits.push({ url: it.url, title: it.title, meta: it.lmeta || it.meta || '', subs: [],
        score: word || (title.indexOf(q) >= 0 ? 100 : matches(title) ? 80 : 50) });
    });
    (EXAM || []).forEach(function (ch) {
      var heads = ch.heads.filter(function (h) { return found(h.norm); });
      var inTitle = found(ch.norm);
      // The query is exactly the chapter's name (「pemphigus」, 「天疱瘡」).
      var exact = (ch.exact || []).indexOf(q) >= 0 || (ch.exact || []).indexOf(hq) >= 0;
      if (!inTitle && !heads.length) return;
      hits.push({
        url: ch.url, title: ch.title, meta: '', score: exact ? 99 : inTitle ? 95 : 70 + Math.min(heads.length, 9),
        subs: heads.slice(0, 3).map(function (h) { return { url: ch.url + '#' + h.id, title: h.text }; })
      });
    });
    return hits.sort(function (a, b) { return b.score - a.score; });
  }

  function pagefindData(pf, q) {
    var exact = 0;
    return Promise.resolve().then(function () { return pf.search(q); }).then(function (res) {
      var list = res.results.slice(0, 12);
      exact = list.length;
      var split = q.replace(/([\u3400-\u9fff\uf900-\ufaff])/g, ' $1 ').replace(/\s+/g, ' ').trim();
      if (list.length >= 8 || !CJK.test(q) || split === q) return list;
      return Promise.resolve().then(function () { return pf.search(split); }).then(function (more) {
        var seen = {};
        list.forEach(function (r) { seen[r.id] = 1; });
        more.results.forEach(function (r) { if (list.length < 12 && !seen[r.id]) list.push(r); });
        return list;
      }, function () { return list; });
    }).then(function (list) {
      return Promise.all(list.map(function (r) { return r.data(); }));
    }).then(function (datas) {
      // Only the exact query's ranking is a useful tie-breaker; the
      // character-split retry matches characters anywhere on the page.
      datas.forEach(function (d, i) { if (d) d.rank = i < exact ? 12 - i : 0; });
      return datas;
    });
  }

  // Pagefind matches Chinese character by character even for the exact query,
  // so a Chinese hit only counts when its excerpt holds the whole query. For a Latin
  // word it does not know, it answers with pages of the nearest shorter word: the
  // excerpt must hold the beginning of a word of the query (urticaria, urticarial).
  function plainText(S, value) { return fold(S.norm(String(value || '').replace(/<[^>]*>|\u200b/g, ''))); }
  function whole(S, q, excerpt) {
    var text = plainText(S, excerpt);
    if (CJK.test(q)) return text.indexOf(fold(q)) >= 0;
    var list = fold(q).split(/[^a-z0-9\u00c0-\uffff]+/).filter(function (w) { return w.length > 1; });
    return !list.length || list.some(function (w) { return text.indexOf(w.length > 5 ? w.slice(0, -2) : w) >= 0; });
  }

  // Whether a page found character by character shares enough of the query to be offered as
  // related: two in five of its neighbouring character pairs (切片後可以洗澡嗎: 切片, 洗澡).
  function related(S, q, text) {
    var pairs = [];
    text = plainText(S, text);
    (fold(q).match(/[\u3400-\u9fff]{2,}/g) || []).forEach(function (run) {
      for (var i = 0; i < run.length - 1; i++) pairs.push(run.substr(i, 2));
    });
    return pairs.length > 0 && pairs.filter(function (p) { return text.indexOf(p) >= 0; }).length >= pairs.length * 0.4;
  }

  function merge(S, q, local, datas) {
    var rows = local.map(function (row) { return Object.assign({}, row); });
    var byKey = {};
    rows.forEach(function (row) { byKey[pageKey(row.url)] = row; });
    (datas || []).forEach(function (d) {
      if (!d || !d.url) return;
      var key = pageKey(d.url);
      if (HUBS.test(key)) return;
      if (byKey[key]) byKey[key].score += Math.min(d.rank || 0, 12);
      // The sections that answer the query: named after it first, then those that hold it.
      function fit(s) { return plainText(S, s.title).indexOf(fold(q)) >= 0 ? 2 : whole(S, q, s.excerpt) ? 1 : 0; }
      var subs = (d.sub_results || []).filter(function (s) {
        return s && s.url && s.url.indexOf('#') > 0 && !GENERIC_SUBS[s.title] && s.title !== (d.meta && d.meta.title);
      }).map(function (s, i) { return [s, fit(s), i]; }).sort(function (a, b) { return b[1] - a[1] || a[2] - b[2]; })
        .map(function (pair) { return pair[0]; }).slice(0, 2).map(function (s) { return { url: cleanUrl(s.url), title: s.title }; });
      // The words may stand in a later section than the one Pagefind quotes for the page.
      var quote = whole(S, q, d.excerpt) ? d.excerpt :
        ((d.sub_results || []).filter(function (s) { return s && whole(S, q, s.excerpt); })[0] || {}).excerpt;
      var row = byKey[key];
      if (row) {
        // The translated page's own URL wins over the catalog's zh one (exam
        // pages have no ko-runtime.js or ja-runtime.js to rewrite the link).
        var own = cleanUrl(d.url).split('#')[0];
        if (/^\/(?:ko|ja)\//.test(own) && !/^\/(?:ko|ja)\//.test(row.url)) row.url = own;
        if (!row.excerpt) row.excerpt = quote || d.excerpt;
        if (!row.subs.length) row.subs = subs;
        return;
      }
      // A top exact Pagefind hit can outrank a heading-only match (an exam
      // chapter titled only in English, e.g. Ch.52 Pemphigus for 天疱瘡).
      row = { url: cleanUrl(d.url), title: (EXAM_BY_URL[key] && EXAM_BY_URL[key].title) || (d.meta && d.meta.title) || key,
        excerpt: quote || d.excerpt, subs: subs,
        score: !quote ? 0 : LISTS.test(key) ? 20 : 60 + Math.min(d.rank || 0, 12) };
      // A page outside the shared catalog has no local row: its everyday words count here.
      if (d.rank) row.score = Math.max(row.score, wordScore(S, key, fold(S.norm(q))));
      byKey[key] = row;
      rows.push(row);
    });
    // Stable: equal scores keep local order, then Pagefind's.
    rows = rows.map(function (row, i) { return [row, i]; }).sort(function (a, b) {
      return b[0].score - a[0].score || a[1] - b[1];
    }).map(function (pair) { return pair[0]; });
    // Character-split Pagefind hits (score 0) are only a last resort, and only when they
    // share more than a character such as 樣; paint() says they are not exact.
    var answered = rows.some(function (row) { return row.score > 0; });
    rows = rows.filter(function (row) { return answered ? row.score > 0 : related(S, q, row.title + ' ' + (row.excerpt || '')); });
    var groups = { article: [], exam: [], answered: answered };
    rows.forEach(function (row) {
      var group = groups[kindOf(pageKey(row.url))];
      if (group.length < (group === groups.exam ? MAX_EXAM : MAX_ARTICLES)) group.push(row);
    });
    return groups;
  }

  function rowHtml(row, i, words) {
    var subs = row.subs.map(function (s) {
      return '<a class="sub" href="' + escapeHtml(safeSiteUrl(s.url)) + '">' + highlight(s.title, words) + '</a>';
    }).join('');
    var body = row.excerpt ? '<span class="x">' + excerptHtml(row.excerpt) + '</span>'
      : row.meta ? '<span class="x">' + escapeHtml(row.meta) + '</span>' : '';
    return '<div class="row dn-sr' + (i === 0 ? ' active' : '') + '" data-idx="' + i + '">' +
      '<a class="ra" href="' + escapeHtml(safeSiteUrl(row.url)) + '"><span class="t">' + highlight(row.title, words) + '</span>' + body + '</a>' +
      (subs ? '<span class="subs">' + subs + '</span>' : '') + '</div>';
  }

  // A label in the page's language ({q}: what was typed, {w}: what was searched instead, {n}: how many).
  function label(S, name, values) {
    var text = (LABEL[pageLang(S)] || LABEL.zh)[name];
    if (DN.isHansMirror && DN.isHansMirror() && window.DNHans) text = window.DNHans.convert(text);
    return text.replace(/\{([qwn])\}/g, function (m, key) { return values[key]; });
  }

  // `typed`: the reader's own words when `q` is the corrected query. Returns whether anything answers it.
  function paint(S, q, words, local, datas, pending, typed) {
    var groups = merge(S, q, local, datas);
    var text = LABEL[pageLang(S)] || LABEL.zh;
    var order = [
      { rows: groups.article, label: text.article },
      { rows: groups.exam, label: examLang(S).label }
    ];
    // Patient articles lead unless only the exam notes match well.
    var best = function (rows) { return rows.length ? rows[0].score : -1; };
    if (best(groups.exam) > best(groups.article) && best(groups.article) < 60) order.reverse();
    var matches = [];
    var html = '';
    order.forEach(function (g) {
      if (!g.rows.length) return;
      html += '<div class="dn-sg">' + g.label + '<span>' + g.rows.length + '</span></div>';
      g.rows.forEach(function (row) {
        html += rowHtml(row, matches.length, words);
        matches.push({ url: row.url, title: row.title });
      });
    });
    if (pending) html += '<div class="dn-sp">' + text.pending + '</div>';
    else if (!matches.length) html = '<div id="dn-cmdk-empty">' + text.none + '</div>';
    var note = symptomNote(S, fold(S.norm(q)));
    if (!note && !pending && matches.length && !groups.answered) note = label(S, 'related');
    if (note) html = '<div class="dn-sp dn-sn">' + note + '</div>' + html;
    if (typed) html = '<div class="dn-sp dn-sn">' + escapeHtml(label(S, 'instead', { q: typed, w: q })) + '</div>' + html;
    S.results.innerHTML = html;
    // Screen readers hear how many results a finished search has.
    var status = document.getElementById('dn-cmdk-status');
    if (status && !pending) status.textContent = matches.length ? label(S, 'count', { n: matches.length }) : text.none;
    // Repainting the same query (Pagefind arriving, exam index loaded) keeps
    // the row picked with the arrow keys. A row that now carries its translated
    // page's URL is still the same page: the shared runtime matches the
    // selection by URL, so the rows it holds take the new URL first.
    var keep = q === lastPainted;
    if (keep) lastMatches.forEach(function (old) {
      matches.forEach(function (m) { if (m.url !== old.url && pageKey(m.url) === pageKey(old.url)) old.url = m.url; });
    });
    S.set(matches, keep);
    lastPainted = q;
    lastMatches = matches;
    return groups.answered;
  }

  function injectStyle() {
    if (document.getElementById('dn-search-style')) return;
    var st = document.createElement('style');
    st.id = 'dn-search-style';
    st.textContent =
      '#dn-cmdk-results .dn-sg{display:flex;align-items:center;gap:8px;padding:12px 20px 4px;font-size:12px;font-weight:700;letter-spacing:.08em;color:var(--teal-deep,#46607a)}' +
      '#dn-cmdk-results .dn-sg span{font-weight:600;font-size:12px;color:var(--muted,#6b675f);background:var(--paper-deep,#f5f2ec);border-radius:9999px;padding:0 7px;letter-spacing:0}' +
      '#dn-cmdk-results .dn-sr{gap:4px;padding:9px 20px 10px}' +
      '#dn-cmdk-results .dn-sr .ra{display:flex;flex-direction:column;gap:3px;text-decoration:none;color:inherit}' +
      '#dn-cmdk-results .dn-sr .x{font-size:12px;line-height:1.65;color:var(--ink-2,#4d4a45);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
      '#dn-cmdk-results .dn-sr .subs{display:flex;flex-direction:column;margin-top:1px}' +
      '#dn-cmdk-results .dn-sr .sub{font-size:12px;line-height:1.5;color:var(--teal-deep,#46607a);text-decoration:none;display:block;min-height:0;padding:4px 0 4px 14px;position:relative;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
      '#dn-cmdk-results .dn-sr .sub::before{content:"↳";position:absolute;left:0;top:4px;opacity:.6}' +
      '#dn-cmdk-results .dn-sr .sub:hover,#dn-cmdk-results .dn-sr .ra:hover .t{text-decoration:underline}' +
      '#dn-cmdk-results .dn-sr mark{background:#fde9a8;color:inherit;border-radius:4px;padding:0 1px}' +
      '#dn-cmdk-results .dn-sp{padding:10px 20px;font-size:12px;color:var(--muted,#6b675f)}' +
      '#dn-cmdk-results .dn-sn{font-size:13px;line-height:1.6;color:var(--ink-2,#4d4a45);border-bottom:1px solid var(--border,#e0dbd1)}' +
      ':root[data-theme="dark"] #dn-cmdk-results .dn-sr mark{background:rgba(234,179,8,.32)}';
    document.head.appendChild(st);
  }

  // Called by initCmdK.render for a non-empty query; true = handled here.
  DN.searchRender = function (S, q, epoch) {
    var term = traditional(S, q);
    if (!term.split(' ').filter(Boolean).length) return false;
    injectStyle();
    loadExam(S);
    lastSearch = { S: S, q: q, epoch: epoch };
    // A section link on the current page only changes the hash, so close the
    // dialog on any result click instead of leaving it over the destination.
    if (!S.results.dnCloseOnPick && S.results.addEventListener) {
      S.results.dnCloseOnPick = true;
      S.results.addEventListener('click', function (e) {
        if (e.target && e.target.closest && e.target.closest('a[href]') && DN.closeSearch) DN.closeSearch();
      });
    }
    search(S, q, epoch, term, '');
    return true;
  };

  // `typed` is set on the second search, of the corrected query.
  function search(S, q, epoch, term, typed) {
    var words = term.split(' ').filter(Boolean), fq = fold(term);
    // A single Latin letter (口服 A 酸) would match nearly every page, so such a query stays joined.
    var joined = fq.split(' ').filter(Boolean), apart = words.map(fold);
    var local = localHits(S, fq, joined, apart.length > joined.length && !apart.some(function (w) { return /^[a-z0-9]$/.test(w); }) ? apart : null);
    var pf = S.pagefind();
    function correct() {
      var name = typed || symptomOf(S, fq) ? '' : corrected(S, fq);
      if (name) search(S, q, epoch, name, term);
    }
    var answered = paint(S, term, words, local, null, !!pf, typed);
    if (!pf) {
      if (!answered) correct();
      return;
    }
    // Local matches are already shown; when Pagefind settles, repaint only if
    // no result link has keyboard focus (repainting would remove it). The next
    // keystroke shows the full-text matches.
    function settle(datas) {
      if (!S.fresh(q, epoch)) return;
      if (S.focusInside && S.focusInside()) {
        // Keep the focused link; only the search is no longer pending.
        var sp = S.results.querySelector && S.results.querySelector('.dn-sp:not(.dn-sn)');
        if (sp && sp.parentNode) sp.parentNode.removeChild(sp);
        return;
      }
      if (!paint(S, term, words, local, datas, false, typed)) correct();
    }
    pagefindData(pf, term).then(settle, function () { settle([]); });
  }
})();
