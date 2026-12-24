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
    zh: { article: '衛教文章', pending: '全文搜尋中…', none: '找不到符合的內容' },
    en: { article: 'Articles', pending: 'Searching full text…', none: 'No matching content found' },
    ko: { article: '건강 정보 글', pending: '전문 검색 중…', none: '일치하는 내용이 없습니다' },
    ja: { article: '健康情報の記事', pending: '全文検索中…', none: '一致する内容が見つかりません' }
  };
  // The page's language: /ko pages are Korean (D-28), /ja Japanese (D-30), /en English.
  function pageLang(S) { return S.lang || (DN.detectLang ? DN.detectLang() : (S.isEn ? 'en' : 'zh')); }
  function examLang(S) { return (DN.isHansMirror && DN.isHansMirror() && EXAM_LANG.hans) || EXAM_LANG[pageLang(S)] || EXAM_LANG.zh; }
  // Everyday words for an article (2026-12-22, from the site's Search Console queries). A query
  // that is, holds or begins one of them lists that article first. Only names of the same
  // condition, drug or procedure: these are search words, never text shown on the site.
  var WORDS = {
    'acne-overview': '痘痘,青春痘,痤瘡,粉刺,閉鎖性粉刺,acne,口服 A 酸,羅可坦,isotretinoin,accutane',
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
    'hairloss-myths': '落髮,掉髮,掉頭髮,雄性禿,禿頭,hair loss',
    'hand-eczema-overview': '手部濕疹,手濕疹,手指濕疹,富貴手,汗皰疹,汗疱疹,hand eczema',
    'herpes-zoster-overview': '帶狀疱疹,皮蛇,疱疹後神經痛,herpes zoster,zoster,shingles',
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
    'skin-biopsy-excision': '皮膚切片,切除手術,biopsy,excision',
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
  // Lists of articles match almost any query: after the pages that answer it.
  var LISTS = /^(?:\/en)?\/(?:blog(?:\/topics)?|glossary|dashboard)?$/;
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
    var text = String(value || '').replace(/\u200b/g, '').replace(/<(\/?)mark>/gi, '\u0001$1\u0002');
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

  // The site writes both 疱/皰 and 麻/痲 (帶狀疱疹, 帶狀皰疹); match either.
  var VARIANT = { '皰': '疱', '痲': '麻', '週': '周', '痒': '癢' };
  function fold(text) {
    return String(text || '').replace(/[皰痲週痒]/g, function (c) { return VARIANT[c]; })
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

  // How well an article's everyday words answer the query: 0, or above any title match (100).
  function wordScore(S, url, q) {
    var slug = (/\/blog\/([a-z0-9-]+)$/.exec(url) || [])[1];
    if (!slug || !Object.prototype.hasOwnProperty.call(WORDS, slug)) return 0;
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

  // The article finder on the home and article pages (blog-hub.js) uses the same everyday words.
  DN.articleWordScore = function (slug, query) {
    var S = { norm: DN.normalizeSearchText };
    return wordScore(S, '/blog/' + slug, fold(traditional(S, S.norm(query).replace(/\s+/g, ' '))));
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
  // so a Chinese hit only counts when its excerpt holds the whole query.
  function whole(S, q, excerpt) {
    return !CJK.test(q) || fold(S.norm(String(excerpt || '').replace(/<[^>]*>|\u200b/g, ''))).indexOf(fold(q)) >= 0;
  }

  function merge(S, q, local, datas) {
    var rows = local.map(function (row) { return Object.assign({}, row); });
    var byKey = {};
    rows.forEach(function (row) { byKey[pageKey(row.url)] = row; });
    (datas || []).forEach(function (d) {
      if (!d || !d.url) return;
      var key = pageKey(d.url);
      if (byKey[key]) byKey[key].score += Math.min(d.rank || 0, 12);
      var subs = (d.sub_results || []).filter(function (s) {
        return s && s.url && s.url.indexOf('#') > 0 && !GENERIC_SUBS[s.title] && s.title !== (d.meta && d.meta.title);
      }).slice(0, 2).map(function (s) { return { url: cleanUrl(s.url), title: s.title }; });
      var row = byKey[key];
      if (row) {
        // The translated page's own URL wins over the catalog's zh one (exam
        // pages have no ko-runtime.js or ja-runtime.js to rewrite the link).
        var own = cleanUrl(d.url).split('#')[0];
        if (/^\/(?:ko|ja)\//.test(own) && !/^\/(?:ko|ja)\//.test(row.url)) row.url = own;
        if (!row.excerpt) row.excerpt = d.excerpt;
        if (!row.subs.length) row.subs = subs;
        return;
      }
      // A top exact Pagefind hit can outrank a heading-only match (an exam
      // chapter titled only in English, e.g. Ch.52 Pemphigus for 天疱瘡).
      row = { url: cleanUrl(d.url), title: (EXAM_BY_URL[key] && EXAM_BY_URL[key].title) || (d.meta && d.meta.title) || key,
        excerpt: d.excerpt, subs: subs,
        score: !d.rank || !whole(S, q, d.excerpt) ? 0 : LISTS.test(key) ? 20 : 60 + Math.min(d.rank, 12) };
      // A page outside the shared catalog has no local row: its everyday words count here.
      if (d.rank) row.score = Math.max(row.score, wordScore(S, key, fold(S.norm(q))));
      byKey[key] = row;
      rows.push(row);
    });
    // Stable: equal scores keep local order, then Pagefind's.
    rows = rows.map(function (row, i) { return [row, i]; }).sort(function (a, b) {
      return b[0].score - a[0].score || a[1] - b[1];
    }).map(function (pair) { return pair[0]; });
    // Character-split Pagefind hits (score 0) are only a last resort: one
    // shared character such as 樣 is enough for them to match.
    if (rows.some(function (row) { return row.score > 0; })) {
      rows = rows.filter(function (row) { return row.score > 0; });
    }
    var groups = { article: [], exam: [] };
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

  function paint(S, q, words, local, datas, pending) {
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
    S.results.innerHTML = html;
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
  }

  function injectStyle() {
    if (document.getElementById('dn-search-style')) return;
    var st = document.createElement('style');
    st.id = 'dn-search-style';
    st.textContent =
      '#dn-cmdk-results .dn-sg{display:flex;align-items:center;gap:8px;padding:12px 20px 4px;font-size:12px;font-weight:700;letter-spacing:.08em;color:var(--teal-deep,#46607a)}' +
      '#dn-cmdk-results .dn-sg span{font-weight:600;font-size:12px;color:var(--muted,#6b675f);background:var(--paper-deep,#f5f2ec);border-radius:999px;padding:0 7px;letter-spacing:0}' +
      '#dn-cmdk-results .dn-sr{gap:4px;padding:9px 20px 10px}' +
      '#dn-cmdk-results .dn-sr .ra{display:flex;flex-direction:column;gap:3px;text-decoration:none;color:inherit}' +
      '#dn-cmdk-results .dn-sr .x{font-size:12px;line-height:1.65;color:var(--ink-2,#4d4a45);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
      '#dn-cmdk-results .dn-sr .subs{display:flex;flex-direction:column;margin-top:1px}' +
      '#dn-cmdk-results .dn-sr .sub{font-size:12px;line-height:1.5;color:var(--teal-deep,#46607a);text-decoration:none;display:block;min-height:0;padding:4px 0 4px 14px;position:relative;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
      '#dn-cmdk-results .dn-sr .sub::before{content:"↳";position:absolute;left:0;top:4px;opacity:.6}' +
      '#dn-cmdk-results .dn-sr .sub:hover,#dn-cmdk-results .dn-sr .ra:hover .t{text-decoration:underline}' +
      '#dn-cmdk-results .dn-sr mark{background:#fde9a8;color:inherit;border-radius:2px;padding:0 1px}' +
      '#dn-cmdk-results .dn-sp{padding:10px 20px;font-size:12px;color:var(--muted,#6b675f)}' +
      ':root[data-theme="dark"] #dn-cmdk-results .dn-sr mark{background:rgba(234,179,8,.32)}';
    document.head.appendChild(st);
  }

  // Called by initCmdK.render for a non-empty query; true = handled here.
  DN.searchRender = function (S, q, epoch) {
    var term = traditional(S, q), words = term.split(' ').filter(Boolean);
    if (!words.length) return false;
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
    var fq = fold(term);
    // A single Latin letter (口服 A 酸) would match nearly every page, so such a query stays joined.
    var joined = fq.split(' ').filter(Boolean), apart = words.map(fold);
    var local = localHits(S, fq, joined, apart.length > joined.length && !apart.some(function (w) { return /^[a-z0-9]$/.test(w); }) ? apart : null);
    var pf = S.pagefind();
    paint(S, term, words, local, null, !!pf);
    if (!pf) return true;
    // Local matches are already shown; when Pagefind settles, repaint only if
    // no result link has keyboard focus (repainting would remove it). The next
    // keystroke shows the full-text matches.
    function settle(datas) {
      if (!S.fresh(q, epoch)) return;
      if (S.focusInside && S.focusInside()) {
        // Keep the focused link; only the search is no longer pending.
        var sp = S.results.querySelector && S.results.querySelector('.dn-sp');
        if (sp && sp.parentNode) sp.parentNode.removeChild(sp);
        return;
      }
      paint(S, term, words, local, datas, false);
    }
    pagefindData(pf, term).then(settle, function () { settle([]); });
    return true;
  };
})();
