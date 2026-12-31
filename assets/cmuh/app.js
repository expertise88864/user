/* 中國醫便民工具（/cmuh）。資料來自同一資料夾的 json 和 /api/cmuh，不收集使用者資料。 */
(()=>{'use strict';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store={get(k,d){try{return JSON.parse(localStorage.getItem('cmuh.'+k))??d}catch{return d}},set(k,v){try{localStorage.setItem('cmuh.'+k,JSON.stringify(v))}catch{}}};
const pad=n=>String(n).padStart(2,'0'),WD='日一二三四五六';
/* 一律用台灣時間 */
const now=()=>{const d=new Date();return new Date(d.getTime()+(d.getTimezoneOffset()+480)*6e4)};
const hm=d=>pad(d.getHours())+':'+pad(d.getMinutes()),md=d=>`${d.getMonth()+1}/${d.getDate()}`,mdw=d=>`${md(d)}（${WD[d.getDay()]}）`;
/* 時間戳記 → 台灣時間 */
const tw=t=>new Date(t+(new Date().getTimezoneOffset()+480)*6e4);
const plus=(d,n)=>{const x=new Date(d);x.setDate(x.getDate()+n);return x},day0=d=>new Date(d.getFullYear(),d.getMonth(),d.getDate());
/* 資料檔和程式一起更新，網址帶同一個版本號 */
const file=(v=>n=>`/assets/cmuh/${n}.json${v}`)(new URL(document.currentScript.src).search);
const SETUP='/assets/cmuh/setup.zip'+new URL(document.currentScript.src).search;
let D;
/* 診斷碼表比較大，用到才載入 */
let dxFile;const needDx=()=>dxFile??=fetch(file('dx')).then(r=>r.json()).then(v=>{Object.assign(D,v);const list=new Set(D.dx.map(x=>x[0]));
 D.X=D.dx.map(([c,z,e,later])=>({c,z,e:e||'',f:flat(c),later})).concat(D.heads.filter(([c])=>!list.has(c)).map(([c,z,e])=>({c,z,e:e||'',f:flat(c),head:true}))).sort((a,b)=>a.c<b.c?-1:1);
 D.byCode=new Map(D.X.map(x=>[x.c,x]));D.usual=new Set(D.common);D.heads=D.dx=null}).catch(e=>{dxFile=null;throw e});

/* ---------- 接駁車 ---------- */
/* 總覽最下方：給院內同仁的程式有哪些功能（使用者 2026-12-25） */
const APPS=[['醫師掛號總覽','一次看兩週、最遠到第十週的掛號人數，標出額滿、止掛與看診中；可換成各科醫師。'],['門診動態','各診間現在看到幾號，可縮成浮動小視窗。'],
 ['門診熱鍵','換算照光劑量、一次輸入多項醫令，從病歷找出診斷碼給醫師勾選。'],['診斷碼快查','中英文、俗名、縮寫都能查 ICD-10 與對應的 ICD-9。'],
 ['掛號與取消掛號','掛號：核對資料後送出。取消：先填好院方頁面，由本人送出。'],['護理站與診間位置','查在哪一棟、哪一樓。'],['院區接駁車','下一班還有幾分鐘、路線圖與整天時刻。'],['排班','值班與跟診自動排班，可匯出 Excel、Word、PDF。']];
/* 只看星期幾：國定假日照常開診，也照平常的班次（使用者 2026-12-25） */
const tableOf=(w,wd)=>wd===6?w.sat:wd===0?w.sun:w.wd;
/* 醫護專車一般民眾不能搭，下一班和末班都不算 */
const openTo=(w,wd)=>tableOf(w,wd).filter(x=>!w.staff.includes(x));
function nextBuses(w,n=now(),count=2){const out=[],m=new Date(n);m.setSeconds(0,0);
 for(let i=0;i<21&&out.length<count;i++){const d=plus(day0(n),i),t=openTo(w,d.getDay());
  t.forEach((x,k)=>{const at=new Date(d);at.setHours(+x.slice(0,2),+x.slice(3));if(at>=m&&out.length<count)out.push({at,x,last:k===t.length-1})})}return out}
/* 剛開走的那一班大約開到哪裡：有公布各站時間就照公布的，其他用推估的車程；不是車子的實際位置。 */
function onTheWay(w,n=now()){const t0=x=>{const d=new Date(n);d.setHours(+x.slice(0,2),+x.slice(3),0,0);return d};
 const x=openTo(w,n.getDay()).filter(x=>t0(x)<=n).at(-1);if(!x)return null;
 const gone=(n-t0(x))/6e4,later=w.later[x],marks=later?[0,...later.map(y=>(t0(y)-t0(x))/6e4)]:w.stops.map((_,i)=>w.ride*i/(w.stops.length-1));
 if(gone>=marks.at(-1))return null;const i=marks.findIndex(m=>m>gone);
 return{x,part:(i-1+(gone-marks[i-1])/(marks[i]-marks[i-1]))/(marks.length-1),left:Math.ceil(marks.at(-1)-gone)}}
const left=(at,n=now())=>Math.max(0,Math.floor((at-n)/6e4));
const soonText=b=>{const m=left(b.at);return day0(b.at)-day0(now())===0?(m<1?'即將發車':m<60?`${m} 分鐘`:`${Math.floor(m/60)} 小時 ${m%60} 分`):`${mdw(b.at)} ${b.x}`};

/* ---------- 院內位置（和主程式同一套查法） ---------- */
const clean=s=>s.normalize('NFKC').replace(/\s+/g,' ').toUpperCase().replace('哺(集)乳','哺集乳').trim();
const has=(t,w)=>/^[\x00-\x7f]+$/.test(w)?new RegExp('(?:^|[^A-Z0-9])'+w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).test(t):t.includes(w);
const short=p=>(p.l?p.l+' 棟 ':p.b.slice(0,2)+' ')+p.f;
const floorName=n=>(n<0?'地下 ':'')+Math.abs(n)+' 樓';
const uniq=a=>{const s=new Set;return a.filter(p=>{const k=p.b+p.f+p.n;return !s.has(k)&&s.add(k)})};
const onLevel=(lv,es)=>uniq((lv?es.filter(p=>p.v.includes(lv)).map(p=>({...p,f:floorName(lv),v:[lv]})):es)).sort((a,b)=>lv?b.n.includes('病房')-a.n.includes('病房'):0);
function findPlace(q){const a=clean(q);if(!/[\p{L}\p{N}]/u.test(a))return[];const code=a.replace(/[\s-]|診間?$|護理站$|病房$/g,''),E=D.P;
 const ex=E.filter(p=>p.c.includes(code));if(ex.length)return uniq(ex);
 let m=/^([A-K])棟?(?:(B?)(\d{1,2})(?:F|樓)?)?$/.exec(code);if(m)return onLevel(m[3]?+m[3]*(m[2]?-1:1):0,E.filter(p=>p.l===m[1]));
 if(D.says[code]){const re=new RegExp(D.says[code]);return uniq(E.filter(p=>re.test(p.t)))}
 const ws=a.split(' ');return uniq(E.filter(p=>ws.every(w=>has(p.t,w))).sort((x,y)=>y.t.startsWith(ws[0])-x.t.startsWith(ws[0])))}

/* ---------- 診斷碼 ---------- */
const flat=s=>s.replace(/[.\s]/g,'').toUpperCase();
function article(code){for(let c=code;c.length>=3;c=c.slice(0,-1)){if(D.arts[c])return D.arts[c][0];}const k=Object.keys(D.arts).find(x=>code.length===3&&x.startsWith(code));return k?D.arts[k][0]:null}
function findDx(q,limit=40){const s=q.trim();if(!s)return[];const f=flat(s);
 if(/^[A-Z]\d[\dA-Z]{0,5}$/.test(f)){let r=D.X.filter(x=>x.f===f);
  /* 受傷的代碼只列初診那一個；其他就診階段列上一層的名稱，再說明最後一碼，不拿初診的名稱代替 */
  if(!r.length&&f.length===7&&D.X.some(x=>x.later?.includes(f[6])&&x.f.slice(0,6)===f.slice(0,6))){const up=f.slice(0,6).replace(/X+$/,''),note=f[6]+(f[6]==='S'?'，後遺症':'，後續就診');r=D.X.filter(x=>x.f===up).map(x=>({...x,note,q:f.slice(0,3)+'.'+f.slice(3)}))}
  return r.concat(D.X.filter(x=>x.f!==f&&x.f.startsWith(f))).slice(0,limit)}
 const low=s.toLowerCase(),han=/[一-鿿]/.test(s),ws=low.split(/\s+/),seen=new Set,out=[];
 const add=(x,known)=>{if(!seen.has(x.c)){seen.add(x.c);out.push(known?{...x,known}:x)}};
 for(const[n,c]of D.alias)if(n===s){const x=D.byCode.get(c);if(x)add(x,n)}
 const hits=[];for(const x of D.X){const t=han?x.z:x.e.toLowerCase();if(!ws.every(w=>t.includes(w)))continue;
  hits.push([(t===low?0:t.startsWith(ws[0])?2:4)+(D.usual.has(x.c)?-1.5:0)+(x.head?.5:0)+t.length/60+(/^[STVWXYZ]/.test(x.c)?1.5:0),x])}
 for(const[n,c]of D.alias)if(n!==s&&ws.every(w=>n.toLowerCase().includes(w))){const x=D.byCode.get(c);if(x)hits.push([3+n.length/60,x,n])}
 hits.sort((a,b)=>a[0]-b[0]);for(const[,x,n]of hits){add(x,n);if(out.length>=limit)break}return out}

/* ---------- 醫師、診次、燈號：都向院方的公開頁面查 ---------- */
/* 院方有時寫 A102、有時寫 102，是同一診 */
const plain=x=>String(x||'').trim().toUpperCase().replace(/^A(?=\d{3}$)/,'');
const DOCS=[],PARTS=['上午','下午','晚上'],schedCache=new Map;
/* 「看完了沒」跟現在幾點有關，每分鐘重算 */
function schedule(doc,weeks=9){const minute=Math.floor(Date.now()/6e4),old=schedCache.get(doc.id);if(old?.minute===minute)return old.out;
 const out=[],t=day0(now()),mon=plus(t,-((t.getDay()+6)%7));
 for(const s of doc.live||[]){const d=new Date(s.d+'T00:00'),wk=Math.floor(Math.round((d-mon)/864e5)/7);if(wk<0||wk>=weeks)continue;const end=new Date(d);end.setHours([12,12,17,21][s.slot]);
  out.push({doc,d,part:PARTS[s.slot-1]||'',room:plain(s.room),n:s.n,wk,self:s.self,say:s.say||(s.shut?'不能掛':''),st:end<now()?'past':s.say==='休診'?'off':s.say||s.shut?'full':'open'})}
 out.sort((a,b)=>a.d-b.d||PARTS.indexOf(a.part)-PARTS.indexOf(b.part));schedCache.set(doc.id,{minute,out});return out}
const canBook=x=>x.st==='open';
const official=id=>`https://appointment.cmuh.org.tw/cgi-bin/reg52.cgi?DocNo=${id}`;
const BOOKING='https://www.cmuh.cmu.edu.tw/OnlineAppointment/AppointmentByDivision',RECORDS='https://www.cmuh.cmu.edu.tw/OnlineAppointment/RegQuery?flag=second';
/* 診間燈號。號碼的狀態：done 看完、cur 正在看、wait 已報到、away 還沒報到 */
const LIGHTS=new Map,looking=new Set,FRESH=25e3;
const at4=t=>{const d=day0(now());d.setHours(+t.slice(0,2),+t.slice(2));return d};
/* 一位看多久：開診到現在的時間，除以燈號以前看完的人（燈號後面先看完的多半只是領藥、看報告），再加上六位、每位七分鐘的一般情形。開診不到 5 分鐘不估。
   前面幾位：正在看的、比我前面已報到的、過號的（大約每兩號插進一位），再加還沒報到的（自己也還沒報到時算一半，已經報到算一成）。2026-12-25、26 兩天 11 個診次實測，比舊算法準。
   eachNow 是算「現場的人幾點看完」用的：看完的人全部算，再打 85 折。2026-12-28～31 量了 55 科約四百個診次：平均差 13 分鐘，原本 18 分鐘；依科別分開算沒有比較準。 */
function paceNow(v,start){const m=start?(v.at-start)/6e4:0,seen=v.rows.filter(([n,s])=>s==='d'&&n<=v.light).length;return v.closed||!v.light||m<5?null:Math.min(15,Math.max(1,(42+m)/(6+seen)))}
function eachNow(v,start){return paceNow(v,start)&&.85*Math.min(15,Math.max(1,(42+(v.at-start)/6e4)/(6+v.rows.filter(x=>x[1]==='d').length)))}
function before(v,me){const c=v.light,W=v.rows.filter(([n,s])=>s==='w'&&n!==me).map(x=>x[0]),late=W.filter(n=>n<c).length,busy=v.rows.some(([n,s])=>n===c&&s==='w'),room=busy||late?1:0,q=Math.max(0,late-(busy?0:1)),between=to=>W.filter(n=>n>c&&n<=to).length;return me>c?room+between(me-1)+Math.min(q,Math.floor((me-c)/2))+(v.rows.some(([n,s])=>n===me&&s==='w')?.1:.5)*v.rows.filter(([n,s])=>s==='a'&&n>c&&n<me).length:room+q/2+between(c+q+2)}
function keepLight(v){if(v.error){LIGHTS.set(v.room,{room:v.room,error:v.error,at:Date.now()});return}
 const st={};for(const[n,x]of v.rows)st[n]={d:'done',w:'wait'}[x]||'away';const done=v.rows.filter(x=>x[1]==='d').length,started=v.light>0||done>=3;if(v.light&&!v.closed&&st[v.light])st[v.light]='cur';
 const start=v.from?at4(v.from):null,k=KNOWN.find(x=>x.name===v.name);
 LIGHTS.set(v.room,{room:v.room,doc:{name:v.name,dep:k?k.dep.split('、')[0]:''},total:v.rows.length,cur:v.light,st,closed:v.closed,off:v.off,started,start,part:v.part,done,rows:v.rows,pace:paceNow({...v,at:+tw(v.at)},start),each:eachNow({...v,at:+tw(v.at)},start),at:v.at})}
const lightOf=no=>LIGHTS.get(plain(no)),shown=no=>{const x=lightOf(no);return x&&!x.error?x:null};
/* 伺服器一次只排八個查詢：最多同時問六間，問完再問下一間 */
const queue=[];let busy=0;const send=()=>{while(busy<6&&queue.length){busy++;queue.shift()().finally(()=>{busy--;send()})}},turnTo=f=>new Promise((ok,no)=>{queue.push(()=>f().then(ok,no));send()});
/* 太舊才再問；半夜不問 */
function askLights(rooms){if(now().getHours()<7)return;for(const no of new Set(rooms.map(plain).filter(x=>/^[A-Z]?\d{1,4}$/.test(x)))){const x=LIGHTS.get(no);if(looking.has(no)||x&&Date.now()-(x.seen||0)<FRESH)continue;looking.add(no);
 turnTo(()=>fetch('/api/cmuh?room='+no,{signal:AbortSignal.timeout(3e4)})).then(r=>r.json()).catch(()=>({error:'busy'})).then(v=>{looking.delete(no);const old=LIGHTS.get(no);if(v.error==='busy'&&old&&!old.error)old.late=true;else keepLight({...v,room:no});LIGHTS.get(no).seen=Date.now();if(tick)tick()})}}
const count=(r,s)=>Object.values(r.st).filter(x=>x===s).length;
/* 我的號碼：前面幾位、最早和多半在幾點以前。最早的時間抓得早，因為提早叫到最容易錯過。
   「多半」是十個人裡約八個；還沒報到時前面算得比較多，所以乘得比較少 */
function turn(r,v){if(r.closed)return{k:'closed'};if(!v)return{k:'none'};if(!r.st[v])return{k:'bad'};if(r.st[v]==='cur')return{k:'now'};if(r.st[v]==='done')return{k:'done'};if(r.started&&v<r.cur&&r.st[v]==='away')return{k:'missed'};
 const n=r.started?before({light:r.cur,rows:r.rows},v):Object.entries(r.st).filter(([k,s])=>s==='wait'&&+k<v).length,t={k:'wait',ahead:Math.round(n),here:r.st[v]==='wait'},w=n*(r.pace||0)/5,at=+now()/3e5;
 if(r.pace)Object.assign(t,{lo:new Date(Math.max(Math.ceil(at),Math.floor(at+.2*w))*3e5),hi:new Date(Math.ceil(at+(t.here?1.8:1.4)*w+2)*3e5)});return t}
/* ---------- 共用 ---------- */
const ic={home:'<path d="M12 3 3 11v9.500h6.500v-6h5v6H21V11z"/>',doctor:'<path d="M5.500 4.500H7V3h2.400v1.500h5.200V3H17v1.500h1.500a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-12a2 2 0 0 1 2-2zM5.700 10v1.300h12.600V10zM7 13.500V16h2.500v-2.500zm4 0V16h2.500v-2.500z"/>',light:'<path d="M12 2.800a9.200 9.200 0 1 0 0 18.400 9.200 9.200 0 0 0 0-18.400zm-1.100 4.400h2.100v4.700l3.200 2-1.100 1.800-4.200-2.600z"/>',booking:'<path d="M6.500 3H14l5 5v11.500a1.500 1.500 0 0 1-1.500 1.500h-11A1.500 1.500 0 0 1 5 19.500v-15A1.500 1.500 0 0 1 6.500 3zm9.300 8.300-4.500 4.700-2.100-2.100-1.400 1.400 3.500 3.500 5.900-6.100z"/>',shuttle:'<path d="M7 3h10a3 3 0 0 1 3 3v11.500a1 1 0 0 1-1 1h-.500V20a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1.500h-7V20a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1.500H5a1 1 0 0 1-1-1V6a3 3 0 0 1 3-3zm-.800 3.800V12h11.600V6.800zM7.500 14a1.300 1.300 0 1 0 0 2.600 1.300 1.300 0 0 0 0-2.600zm9 0a1.300 1.300 0 1 0 0 2.600 1.300 1.300 0 0 0 0-2.600z"/>',place:'<path d="M11 3h9v18h-9zM4 9h6v12H4zm9-3v2h1.800V6zm3.300 0v2H18V6zM13 10v2h1.800v-2zm3.300 0v2H18v-2zM13 14v2h1.800v-2zm3.300 0v2H18v-2zM6 12v2h2v-2zm0 4v2h2v-2z"/>',dx:'<path d="M3 5h11v2.200H3zm0 5h6.500v2.200H3zm0 5h5v2.200H3zM15 9.500a5 5 0 0 1 4.200 7.700l2.600 2.600-1.700 1.700-2.600-2.600A5 5 0 1 1 15 9.500zm0 2.200a2.800 2.800 0 1 0 0 5.600 2.800 2.800 0 0 0 0-5.600z"/>'};
const icon=k=>`<svg class="i" viewBox="0 0 24 24" fill="currentColor" fill-rule="evenodd" aria-hidden="true">${ic[k]}</svg>`;
const PAGES=[['','總覽','home'],['doctor','醫師門診','doctor'],['light','門診動態','light'],['shuttle','接駁車','shuttle'],['place','院內位置','place'],['booking','掛號與取消','booking'],['dx','診斷碼','dx']];
const ext='target="_blank" rel="noopener"',calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
const V={};let tick=null;
const wdName=d=>'週'+WD[d.getDay()];
const press=(xs,x)=>xs.forEach(b=>b.setAttribute('aria-pressed',b===x));
const levelOf=m=>m<=3?'red':m<=5?'amber':'';
/* 院內位置的快選：使用者 2026-12-25 只留這三個 */
const QUICK=['抽血','批價','藥局'];
function busWords(w,n=now()){const b=nextBuses(w,n)[0],m=left(b.at,n),today=+day0(b.at)===+day0(n);return{b,m:today?m:9999,today,big:!today?openTo(w,n.getDay()).length?'今天開完了':'今天沒車':m<1?'開車中':m<60?`${m} 分`:`${Math.floor(m/60)} 小時 ${m%60} 分`,cls:today?levelOf(m):'off'}}
const roomPlace=no=>findPlace(no)[0];
const visit=()=>store.get('visit',{room:'172',no:30,from:'self'}),setVisit=v=>store.set('visit',v);

/* ---------- 記在這台裝置上的東西 ---------- */
let KNOWN=[];
const liveDoc=v=>{let d=DOCS.find(x=>x.id===v.id);if(!d)DOCS.push(d={id:v.id});Object.assign(d,{name:v.name,dep:KNOWN.find(k=>k.id===v.id)?.dep||v.dep||d.dep||'',room:'',live:v.slots,at:v.at,miss:false});schedCache.delete(d.id);return d};
const keepLive=d=>store.set('live',{...store.get('live',{}),[d.id]:{id:d.id,name:d.name,dep:d.dep,slots:d.live,at:d.at}});
Object.values(store.get('live',{})).forEach(liveDoc);
/* 醫師的科別以名單為準 */
const DEP=()=>GROUPS.flatMap(g=>g[1]);
const codeOf=q=>{const s=q.trim().toUpperCase();return s.match(/DOCNO=(D?\d{4,6})\b/)?.[1]||s.match(/^D?\d{4,6}$/)?.[0]||''};
/* 向院方查一位醫師；同一位正在查就等同一個結果 */
const asking=new Map;
function ask(id){if(!asking.has(id))asking.set(id,fetch('/api/cmuh?doctor='+encodeURIComponent(id)).then(r=>r.json()).catch(()=>({error:'file'})).then(v=>{asking.delete(id);if(v.name){liveDoc(v);if(!KNOWN.some(k=>k.id===v.id))KNOWN.push({id:v.id,name:v.name,dep:v.dep||''})}return v}));return asking.get(id)}
/* 半小時內查到的才算現在的；太舊就說是哪時候的，不拿來說哪一診可以掛 */
const fresh=d=>Date.now()-d.at<18e5,asOf=d=>{const t=tw(d.at);return(+day0(t)===+day0(now())?'':mdw(t)+' ')+hm(t)};
/* 重查超過 `age` 的醫師；沒有回應的五分鐘後再試 */
function renew(ds,age,done){ds.filter(d=>Date.now()-d.at>age&&Date.now()-(d.asked||0)>3e5).forEach(async d=>{d.asked=Date.now();const v=await ask(d.id);if(v.name)keepLive(d);else d.miss=true;done()})}
/* 這裡查不到時（院方主機可能不接受國外連線，網站主機在國外），請使用者用自己的瀏覽器開院方那一頁 */
const roomPage=no=>{const n=now(),m=n.getHours()*60+n.getMinutes();return`https://appointment.cmuh.org.tw/cgi-bin/reg64.cgi?CliRoom=${encodeURIComponent(no)}&TimeCode=${m<780?1:m<1050?2:3}`},there=(url,t)=>`<p class="there"><a class="btn s ghost" href="${url}" ${ext}>${t}</a></p>`;
const WHY={none:'院方現在查不到這位醫師。請過幾分鐘再試。',busy:'這裡暫時查不到，可以直接看院方網頁。',file:'這個檔案不能連線查詢，請用網址打開。'};
let GROUPS=[];const deptName=(d,q='')=>{const l=(d.dep||'').split('、').filter(Boolean);return esc(l.find(x=>q&&x.toUpperCase().includes(q))||l[0]||'總院')};
const everyone=()=>[...KNOWN,...DOCS.filter(d=>!KNOWN.some(k=>k.id===d.id))];
const names=fetch(file('doctors')).then(r=>r.json()).then(v=>{KNOWN=v.doctors;GROUPS=v.groups;DOCS.forEach(d=>d.dep=KNOWN.find(k=>k.id===d.id)?.dep||d.dep)}).catch(()=>{});
const myDocs=()=>store.get('docs',[]).map(id=>DOCS.find(d=>d.id===id)).filter(Boolean),saveDocs=l=>store.set('docs',l.map(d=>d.id));
const slots=()=>store.get('rooms',Array.from({length:4},()=>({room:'',no:''}))),saveSlots=l=>store.set('rooms',l);
/* 這位醫師今天的診：正在看的時段先，再來是晚一點的 */
const today=d=>schedule(d).filter(x=>+day0(x.d)===+day0(now())&&x.st!=='past'&&x.st!=='off'&&x.room);
const nowRoom=d=>{const x=today(d)[0],l=x&&shown(x.room);return l&&l.doc.name===d.name&&l.cur&&!l.closed?l:null};
const upcoming=d=>schedule(d).filter(x=>x.st!=='past');
const stateOf=x=>x.say;
const when=x=>`<b class="num">${md(x.d)}</b> ${wdName(x.d)}${x.part}`;

/* ---------- 總覽 ---------- */
const links=a=>`<p>${a.map(([h,s,x])=>`<a href="${h}" ${x?ext:''}>${s}</a>`).join('')}</p>`;
V['']=el=>{
 const quick=(a)=>`<p class="quick">${a.map(([h,t,x])=>`<a href="${h}" ${x?ext:''}>${t}</a>`).join('')}</p>`;
 el.innerHTML=`<header class="hero"><h1>中國醫便民工具</h1><p id="day" class="num"></p></header>
 <div class="find-all home"><svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.500"/><path d="m16 16 4.500 4.500"/></svg><input id="all" type="search" autocomplete="off" aria-label="查醫師、診間、地點或診斷碼" placeholder="查醫師、診間、地點、診斷碼"><div class="drop" id="alls" hidden></div></div>
 <div class="big3">
  <section class="tile"><h2><a class="go" href="#doctor">醫師門診</a></h2><ul class="rows" id="t1"></ul></section>
  <section class="tile"><h2><a class="go" href="#light">門診動態</a></h2><ul class="rows" id="t2"></ul></section>
  <section class="tile t-bus"><h2><a class="go" href="#shuttle">接駁車</a></h2><ul class="rows" id="t3"></ul></section>
 </div>
 <ul class="index">
  <li><h2><a href="#place">院內位置</a></h2>${links([...QUICK.map(x=>['#place/'+encodeURIComponent(x),x]),['#place','其他病房、診間']])}</li>
  <li><h2><a href="#booking">掛號與取消</a></h2>${links([[BOOKING,'院方掛號網站',1],[RECORDS,'查詢或取消掛號',1]])}</li>
  <li><h2><a href="#dx">診斷碼</a></h2>${links([['#dx/L30.9','濕疹'],['#dx/B02.9','帶狀疱疹'],['#dx/I10','高血壓'],['#dx','查別的病名或代碼']])}</li>
 </ul>
 <section class="tile app"><div class="ah"><div><h2>中國醫常用程式與院內小工具</h2><p>需使用院內網路，適用 <span class="nw">Windows 10、11</span>。</p></div><a class="btn" href="${SETUP}" download="中國醫常用程式安裝檔.zip">下載安裝檔</a></div>
  <dl>${APPS.map(([a,b])=>`<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>
  <p>軟體以 Python 寫成，由作者一人開發與維護，有新版會自動更新。</p>
  <p>安裝：打開下載的壓縮檔，點兩下「第一次執行先點我」，再按「開始安裝」。</p></section>`;
 searchBox();
 const row=(a,b,c,d,k='')=>`<li class="${k}"><small>${a}</small><b>${b}</b><span class="num">${c}</span><em class="num">${d}</em></li>`;
 /* 內容沒變就不重畫；診間號碼打到一半時，等打完再換內容 */
 const was={},put=(id,h)=>{const box=$('form input',$(id));if(was[id]===h||box&&(box.value||box===document.activeElement))return;was[id]=h;$(id).innerHTML=h;const go=$('form',$(id));if(go)go.onsubmit=e=>{e.preventDefault();const r=plain($('input',go).value);location.hash=/^[A-Z]?\d{1,4}$/.test(r)?'#light/'+r:'#light'}};
 const draw=()=>{const n=now();$('#day').textContent=`${n.getMonth()+1} 月 ${n.getDate()} 日 ${wdName(n)}　${hm(n)}`;
  const ds=myDocs().slice(0,3);put('#t1',ds.map(d=>{const x=upcoming(d).find(canBook);if(!fresh(d))return row(deptName(d),esc(d.name),d.miss||!d.at?`<a href="${official(d.id)}" ${ext}>到院方網頁看門診</a>`:'正在更新…','');return row(deptName(d),esc(d.name),x?`${md(x.d)} ${wdName(x.d)}${x.part}`:upcoming(d).length?'九週內都滿了':'九週內沒有門診',x&&x.n!==null?`${x.n}<i>人</i>`:'')}).join('')||`<li class="none"><p>選科別，加入常看的醫師</p>${GROUPS.length?quick(GROUPS.map(([g])=>['#doctor/類別/'+encodeURIComponent(g),esc(g)])):''}</li>`);
  askLights(slots().map(s=>s.room));const rs=slots().map(s=>[s,shown(s.room)]).filter(x=>x[1]).slice(0,3);put('#t2',rs.map(([s,r])=>{const t=turn(r,+s.no);return row(esc(r.doc.dep||'總院'),esc(r.doc.name),`${r.room} 診　${r.closed||r.off?'':t.k==='wait'?t.ahead?`您前面 ${t.ahead} 位`:'您前面沒有人':`等待 ${count(r,'wait')} 人`}`,r.closed?'關診':r.cur?`${r.cur}<i>號</i>`:r.started?'看診中':'未開始')}).join('')||(now().getHours()>6&&slots().some(s=>s.room&&!lightOf(s.room))?'<li class="none">正在向院方查詢…</li>':'<li class="none"><form class="ask"><label for="rm">掛號單上的診間號碼</label><p><input id="rm" class="num" maxlength="5" autocomplete="off" placeholder="例如 102"><button type="submit" class="btn">看進度</button></p></form></li>'));
  const M=D.lines.find(l=>l.key==='main'),o=D.lines.filter(l=>l!==M).map(l=>[l,nextBuses(l.there,n,1)[0]]).filter(x=>x[1]).sort((a,b)=>a[1].at-b[1].at)[0];
  $('#t3').innerHTML=[['往',M.there.b,M.there],['回','總院',M.back],...(o?[['往',o[0].there.b,o[0].there]]:[])].map(([a,k,w])=>{const b=busWords(w,n);return row(a,k,`${b.today?b.b.x:`${mdw(b.b.at)} ${b.b.x}`} 開`,b.big.replace(/(分|小時)/g,'<i>$1</i>'),b.cls)}).join('')};
 names.then(()=>{if($('#t1'))draw()});
 const again=age=>renew(myDocs().slice(0,3),age,()=>{if($('#t1'))draw()});
 draw();again(3e5);tick=()=>{draw();again(18e5)}};

/* 總覽搜尋診斷：碼表還沒載入時，先用常用病名找，並在背後載入 */
function quickDx(q){if(D.X)return findDx(q,4);const c=flat(q);if(!/[一-鿿]{2}|^[A-Z]\d\d/i.test(q))return[];needDx().then(()=>{const b=$('#all');if(b&&b.value.trim()===q)b.oninput()},()=>{});
 return D.alias.filter(([n,k])=>n.includes(q)||flat(k).startsWith(c)).slice(0,4).map(([n,k])=>({c:k,z:n}))}
function searchBox(){const box=$('#all'),drop=$('#alls');
 const show=()=>{const q=box.value.trim();if(!q){drop.hidden=true;return}let h='';const U=q.toUpperCase(),g=(t,a)=>{if(a.length)h+=`<h3>${t}</h3>`+a.join('')};
  g('醫師門診',[...DEP().filter(d=>d.includes(q)).slice(0,4).map(d=>`<a href="#doctor/${encodeURIComponent(d)}">${esc(d)}<small>看有哪些醫師</small></a>`),...everyone().filter(d=>d.name.includes(q)||codeOf(q)===d.id).slice(0,5).map(d=>`<a href="#doctor/${d.id}">${esc(d.name)} 醫師<small>${deptName(d)}</small></a>`)]);
  g('門診動態',/^[A-Z]?\d{1,4}$/.test(U)?[`<a href="#light/${U}">${U} 診<small>看現在幾號</small></a>`]:[]);
  g('院內位置',findPlace(q).slice(0,4).map(p=>`<a href="#place/${encodeURIComponent(q)}">${esc(p.n)}<small>${short(p)}</small></a>`));
  g('診斷',quickDx(q).map(x=>`<a href="#dx/${encodeURIComponent(x.q||x.c)}">${esc(x.known||x.z)}<small class="num">${x.q||x.c}</small></a>`));
  g('接駁車',D.lines.filter(l=>(l.name+l.there.stops.join()).includes(q)).map(l=>`<a href="#shuttle/${l.key}">往${l.there.b}<small class="num">${busWords(l.there).big}</small></a>`));
  drop.innerHTML=h||'<p>找不到。可以試試醫師姓名、診間號碼或疾病名稱。</p>';drop.hidden=false};
 box.oninput=box.onfocus=show;
 box.onkeydown=e=>{const f=$('a',drop);if(e.key==='Escape'){drop.hidden=true;box.blur()}if(drop.hidden||!f)return;if(e.key==='Enter')f.click();if(e.key==='ArrowDown'){e.preventDefault();f.focus()}};
 drop.onkeydown=e=>{const a=$$('a',drop),i=a.indexOf(document.activeElement);if(e.key==='Escape'){drop.hidden=true;box.focus()}if(/^Arrow(Down|Up)$/.test(e.key)){e.preventDefault();const t=a[i+(e.key==='ArrowDown'?1:-1)];t?t.focus():i===0&&box.focus()}}}


/* ---------- 醫師門診：自己加入醫師，並排比較 ---------- */
V.doctor=(el,arg,group)=>{const picked={},wide={};
 el.innerHTML=`<header class="ph"><h1>醫師門診</h1><p>加入常看的醫師，下次打開還在。只記在這台裝置。</p></header>
 <div class="adder"><label for="dq">加入醫師</label><div class="combo"><input id="dq" type="search" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="dl" placeholder="醫師姓名或科別"><div id="dl" class="drop" hidden></div></div><div class="chips" id="deps" role="group" aria-label="依科別找"></div></div>
 <div class="docs" id="docs"></div><p class="mu note">「掛號」會開啟院方頁面。人數每次打開時更新，以院方為準。</p>`;
 const box=$('#dq'),drop=$('#dl');
 const add=id=>{const l=myDocs(),d=DOCS.find(x=>x.id===id);if(!l.includes(d))saveDocs([d,...l]);askLights(today(d).slice(0,1).map(x=>x.room));box.value='';hide();draw();const c=$(`#docs [data-c="${id}"]`);c.scrollIntoView({behavior:calm?'auto':'smooth',block:'nearest'});c.classList.add('new')};
 const hide=()=>{drop.hidden=true;box.setAttribute('aria-expanded','false')};
 let wait,grp='';const open=h=>{drop.innerHTML=h;drop.hidden=false;box.setAttribute('aria-expanded','true')};
 const line=(d,have,q)=>`<button type="button" data-id="${d.id}" ${have?'disabled':''}><b>${esc(d.name)}</b><span>${deptName(d,q)}</span><small>${have?'已加入':''}</small></button>`;
 const doctorPage=id=>there(official(id),'到院方網頁看門診與掛號人數');
 /* 名單上的醫師點了就加入，人數在背後查；查不到時，卡片上是院方網頁的按鈕 */
 const take=async id=>{const k=DOCS.find(x=>x.id===id)||KNOWN.find(x=>x.id===id);
  if(k){const d=DOCS.includes(k)?k:liveDoc({...k,slots:[],at:0});d.asked=Date.now();if(!d.at)keepLive(d);add(id);const v=await ask(id);if(v.name)keepLive(v.id===id?d:liveDoc({...v,id,dep:d.dep}));else d.miss=true;if($('#docs'))draw();return}
  open('<p class="busy">正在向院方查詢…</p>'+doctorPage(id));const v=await ask(id);if(v.name)keepLive(liveDoc(v));if(!box.isConnected)return;/* 已經換到別頁 */if(v.name)add(v.id);else open(`<p>${WHY[v.error]||WHY.busy}</p>${v.error==='none'?'':doctorPage(id)}`)};
 const deps=()=>{const inside=GROUPS.find(g=>g[0]===grp),l=inside?inside[1]:GROUPS.length?GROUPS.map(g=>g[0]):[...new Set(everyone().flatMap(d=>d.dep.split('、')).filter(Boolean))];
  $('#deps').innerHTML=(inside?`<button type="button" class="allb">‹ ${esc(grp)}</button>`:'')+l.map(x=>`<button type="button" data-x="${esc(x)}">${esc(x)}</button>`).join('');
  const back=$('#deps .allb');if(back)back.onclick=e=>{e.stopPropagation();grp='';hide();box.value='';deps()};
  $$('#deps [data-x]').forEach(b=>b.onclick=e=>{e.stopPropagation();if(GROUPS.length&&!inside){grp=b.dataset.x;deps();$('#deps .allb').focus()}else{$$('#deps [data-x]').forEach(o=>o.setAttribute('aria-pressed',o===b));box.value=b.dataset.x;find()}})};
 const find=()=>{clearTimeout(wait);const raw=box.value.trim(),q=raw.replace(/\s*醫師$/,'').toUpperCase();if(!q)return hide();const code=codeOf(raw),ws=q.split(/\s+/);
  const who=everyone(),named=who.filter(d=>d.name.includes(q)),exact=who.filter(d=>d.dep.split('、').includes(raw)),l=code?who.filter(d=>d.id===code):exact.length?exact:named.length?named:who.filter(d=>ws.every(w=>(d.name+' '+d.dep).includes(w)));
  if(!l.length&&code){open('<p class="busy">正在向院方查詢…</p>');wait=setTimeout(async()=>{const v=await ask(code);if(codeOf(box.value)!==code)return;/* 院方回的代號寫法可能和輸入的不同，直接列出查到的這位 */v.name?offer([DOCS.find(d=>d.id===v.id)],''):open(`<p>${WHY[v.error]||WHY.busy}</p>${v.error==='none'?'':doctorPage(code)}`)},450);return}
  offer(l,ws[0])};
 const offer=(l,q)=>{const have=myDocs();open(l.map(d=>line(d,have.some(h=>h.id===d.id),q)).join('')||'<p>找不到這位醫師。可以只打姓，或點科別找。</p>');$$('button',drop).forEach(b=>b.onclick=()=>take(b.dataset.id))};
 deps();
 box.oninput=box.onfocus=find;box.onkeydown=e=>{const b=$('button:not(:disabled)',drop);if(e.key==='Escape')hide();if(drop.hidden||!b)return;if(e.key==='Enter'){e.preventDefault();b.click()}if(e.key==='ArrowDown'){e.preventDefault();b.focus()}};
 drop.onkeydown=e=>{const a=$$('button:not(:disabled)',drop),i=a.indexOf(document.activeElement);if(e.key==='Escape'){hide();box.focus()}if(/^Arrow(Up|Down)$/.test(e.key)){e.preventDefault();(a[i+(e.key==='ArrowDown'?1:-1)]||box).focus()}};
 names.then(()=>{if($('#deps'))deps()});
 if(arg)names.then(()=>{if(!$('#dq'))return;if(arg==='類別'){if(GROUPS.some(g=>g[0]===group)){grp=group;deps()}}else if(codeOf(arg))take(codeOf(arg));else{box.value=arg;box.focus();find()}});
 /* 重畫會換掉所有按鈕：畫完把鍵盤焦點放回同一個；那一診已經過了，就放在月曆上選的那一天 */
 function draw(){const at=spot();paint();if(at)($('#docs '+at)||$('#docs '+at.split(' ')[0]+' .cal [aria-pressed=true]'))?.focus({preventScroll:true})}
 function paint(){const l=myDocs(),t=day0(now()),mon=plus(t,-((t.getDay()+6)%7));$('#docs').innerHTML=l.map(d=>{const all=upcoming(d),r=nowRoom(d),near=all.find(canBook),ok=fresh(d);
   if(!d.at)return`<article class="doc bare" data-c="${d.id}"><header><div><p>${deptName(d)}</p><h2>${esc(d.name)}<small>醫師</small></h2></div><button type="button" class="x" aria-label="移除 ${esc(d.name)}">移除</button></header>
   <p class="cap">${d.miss?'門診時間、掛號人數和掛號都在院方網頁。':'正在查門診時間和掛號人數…'}</p>${there(official(d.id),'看門診與掛號')}</article>`;
   /* 月曆：格子裡是最少人的那一診；選的那天過了，就換成最快可以掛的（資料太舊時是最近的一診）。星期日還有門診才從這一週開始 */
   const by=new Map;for(const x of all)by.set(+x.d,[...(by.get(+x.d)||[]),x]);
   const day=by.has(picked[d.id])?picked[d.id]:+((ok&&near||all[0])?.d||0),first=t.getDay()||by.has(+t)?0:1,must=all.some(x=>+x.d===day&&x.wk>=first+5),far=wide[d.id]||must,sun=all.some(x=>!x.d.getDay()),cols=sun?7:6;
   const cell=(w,k)=>{const c=plus(mon,w*7+k),xs=by.get(+c),n=c.getDate()===1||+c===Math.max(+t,+plus(mon,first*7))?md(c):c.getDate(),today=+c===+t?' now':'';if(+c<+t)return'<span class="c"></span>';if(!xs)return`<span class="c num${today}">${n}</span>`;
    const free=xs.filter(canBook),ns=free.map(x=>x.n).filter(x=>x!==null),say=!ok?'門診':free.length?ns.length?Math.min(...ns)+' 人':'可掛':stateOf(xs[0]);
    return`<button type="button" class="c num ${!ok?'q':free.length?'o':'f'}${today}" data-day="${+c}" aria-pressed="${+c===day}" aria-label="${md(c)} ${wdName(c)}，${xs.map(x=>x.part+(!ok?'門診':canBook(x)?x.n===null?'可掛':` ${x.n} 人`:stateOf(x))).join('、')}">${n}<small>${say}</small></button>`};
   const rows=Array.from({length:(far?9:first+5)-first},(_,i)=>Array.from({length:cols},(_,k)=>cell(first+i,k)).join('')).join('');
   const xs=by.get(day)||[],k=xs.filter(canBook).length,list=xs.length?`<section class="wg"><h3 class="num">${md(xs[0].d)} ${wdName(xs[0].d)}<em>${ok?k?`${k} 節可掛`:'這天掛不到':''}</em></h3><ul>${xs.map(x=>{const s=ok?stateOf(x):'';return`<li data-s="${+x.d}${x.part}${x.room}" class="${s==='休診'?'off':s?'full':''}"><span><b>${x.part}</b><small class="num">${x.room} 診${x.self?'　自費':''}</small></span><span class="n num">${stateOf(x)==='休診'||x.n===null?'':`${x.n}<small>人</small>`}</span>${s?`<em>${s}</em>`:!ok?`<a class="btn s ghost" href="${official(d.id)}" ${ext} aria-label="${esc(d.name)} ${md(x.d)} ${x.part}，到院方頁面看現況">看院方</a>`:`<a class="btn s" href="${official(d.id)}" ${ext} aria-label="${esc(d.name)} ${md(x.d)} ${x.part}，到院方頁面掛號">掛號</a>`}</li>`}).join('')}</ul></section>`:'';
   return`<article class="doc${ok?'':' old'}" data-c="${d.id}"><header><div><p>${deptName(d)}<em class="rt num">${ok?`即時　${asOf(d)} 更新`:`${d.miss?'院方沒有回應':'正在更新'}，這是 ${asOf(d)} 的人數`}</em></p><h2>${esc(d.name)}<small>醫師</small></h2></div><button type="button" class="x" aria-label="移除 ${esc(d.name)}">移除</button></header>
   ${r?`<a class="nowline" href="#light/${r.room}"><span>${r.room} 診看診中</span><b class="num">${r.cur} 號</b></a>`:!ok?`<p class="nowline off">${d.miss?'暫時查不到哪一診可以掛':'正在查哪一診可以掛…'}</p>`:near?`<button type="button" class="nowline near" data-near="${+near.d}"><span>最快可以掛</span><b class="num">${md(near.d)} ${wdName(near.d)}${near.part}</b></button>`:`<p class="nowline off">${all.length?'九週內都滿了':'九週內沒有門診'}</p>`}
   ${all.length?`<p class="cap wk">${ok?'點日期看門診，數字是掛號人數':'點日期看門診，更新後才知道哪天可以掛'}</p><div class="cal${sun?' seven':''}" role="group" aria-label="選日期">${[...'一二三四五六日'].slice(0,cols).map(x=>`<b aria-hidden="true">${x}</b>`).join('')}${rows}</div>${must?'':`<button type="button" class="wide" data-wide="1">${far?'只看近五週':'再看後面的日期'}</button>`}${list}`:''}</article>`}).join('')||'<p class="empty">還沒有加入醫師。在上面輸入姓名、代號或科別。</p>';
  $$('#docs .doc').forEach(c=>{const d=DOCS.find(x=>x.id===c.dataset.c),to=(day,sel)=>{picked[d.id]=day;draw();$(`#docs [data-c="${d.id}"] ${sel}`)?.focus()};
   $('.x',c).onclick=()=>{const old=myDocs();saveDocs(old.filter(x=>x!==d));draw();toast(`已移除 ${d.name}`,()=>{saveDocs(old);draw()})};
   $$('.cal button',c).forEach(b=>b.onclick=()=>to(+b.dataset.day,`[data-day="${b.dataset.day}"]`));const wd=$('.wide',c);if(wd)wd.onclick=()=>{wide[d.id]=!wide[d.id];draw()};
   const n=$('.near',c);if(n)n.onclick=()=>to(+n.dataset.near,'.near')})}
 const again=age=>renew(myDocs(),age,()=>{if($('#docs'))draw()});
 draw();const lamp=()=>askLights(myDocs().flatMap(d=>today(d).slice(0,1).map(x=>x.room)));lamp();
 let sig='';function spot(){const b=document.activeElement,c=b?.closest('#docs .doc');if(!c)return'';const k=['day','wide','near'].find(x=>x in b.dataset),s=b.closest('[data-s]');return`[data-c="${c.dataset.c}"] `+(k==='near'?'.near':k?`[data-${k}="${b.dataset[k]}"]`:s?`[data-s="${s.dataset.s}"] a`:b.matches('.x')?'.x':b.matches('a.nowline')?'a.nowline':'.cal [aria-pressed=true]')}
 tick=()=>{lamp();again(18e5);const a=+day0(now())+myDocs().map(d=>`${nowRoom(d)?.cur||0}${fresh(d)}${upcoming(d).length}`).join();if(a===sig)return;sig=a;draw()};
 /* 打開時超過五分鐘就再查一次；一直開著的，半小時查一次 */
 again(3e5)};

/* ---------- 門診動態：四個診間並排 ---------- */
const ROOMS=8;
V.light=(el,no)=>{let l=slots().filter(s=>s.room),extra=0;if(l.length<ROOMS)l.push({room:'',no:''});/* 只留一格空的可以填 */no=plain(no);if(/^[A-Z]?\d{1,4}$/.test(no)&&!l.some(s=>s.room===no)){/* 空格先補；都滿了就多一格放最前面。已經有八間時，這一格只是暫時看看，不記下來 */const i=l.findIndex(s=>!s.room);extra=+(i<0&&l.length>=ROOMS);i>=0?l[i]={room:no,no:''}:l=[{room:no,no:''},...l];if(!extra)saveSlots(l)}
 const save=()=>saveSlots(l.slice(extra).map(x=>isRoom(x.room)?x:{...x,room:''}));
 el.innerHTML=`<header class="ph"><h1>門診動態</h1><p>輸入診間看現在幾號，再輸入自己的號碼，推估幾點輪到。</p><p class="mu num" id="up"></p></header><p class="mu" id="over" hidden>已經記了八個診間，第一格是暫時看看，下次打開不會留著。</p><div class="lamps" id="lamps"></div><button type="button" class="btn ghost" id="plus">再加一個診間</button>
 <p class="mu note">時間依這一診目前的看診速度推估，僅供參考，請以現場叫號為準。過號的人和檢查後回診的人會插進來，請提早回到診間。號碼只記在這台裝置。</p>`;
 const isRoom=x=>/^[A-Z]?\d{1,4}$/.test(x);
 const card=i=>`<article class="lampc" data-i="${i}"><div class="in"><label>診間或醫師<input class="rm num" maxlength="6" autocomplete="off" placeholder="102 或姓名" value="${esc(l[i].room)}"></label><label>我的號碼<input class="me num" inputmode="numeric" maxlength="3" autocomplete="off" placeholder="可不填" value="${esc(l[i].no)}"></label></div><div class="out" aria-live="polite"></div></article>`;
 const full=()=>{$('#plus').hidden=l.length>=ROOMS||l.some(s=>!s.room)};
 let wait;const all=()=>{$('#lamps').innerHTML=l.map((_,i)=>card(i)).join('');full();$('#over').hidden=!extra;
  $$('.lampc').forEach(c=>{const i=+c.dataset.i,put=()=>{l[i]={room:plain($('.rm',c).value),no:$('.me',c).value.replace(/\D/g,'')};save();full();one(c);clearTimeout(wait);wait=setTimeout(()=>askLights(l.map(x=>x.room)),500)};$$('input',c).forEach(x=>x.oninput=put);one(c)});askLights(l.map(x=>x.room))};
 const hint=t=>`<p class="hint">${t}</p>`;
 const set=(c,room)=>{$('.rm',c).value=room;$('.rm',c).oninput();$('.me',c).focus()};
 /* 打姓名：找到醫師再查今天在哪一診 */
 const choose=(c,o,list)=>{o.innerHTML=`${hint(list.t)}<div class="pick">${list.a.map(d=>`<button type="button" data-id="${d.id}">${d.room?`<b class="num">${d.room}</b>`:''}<span>${deptName(d)}　${esc(d.name)}</span><em>${d.part||''}</em></button>`).join('')}</div>`;
  $$('[data-id]',o).forEach(b=>b.onclick=async()=>{const d=list.a.find(x=>x.id===b.dataset.id);if(d.room)return set(c,d.room);o.innerHTML=hint('正在向院方查詢…');const v=await ask(d.id),x=v.name&&today(DOCS.find(y=>y.id===v.id))[0];if(!o.isConnected)return;if(x)set(c,x.room);else o.innerHTML=hint(v.name?`${esc(d.name)} 醫師今天沒有其他門診了。`:WHY[v.error]||WHY.busy)+(v.name||v.error==='none'?'':there(official(d.id),'到院方網頁看這位醫師'))})};
 const one=c=>{const i=+c.dataset.i,s=l[i],o=$('.out',c),x=isRoom(s.room)?lightOf(s.room):null,r=x&&!x.error?x:null;c.classList.toggle('is',!!r);
  if(!r){const mine=s.room||l.findIndex(y=>!y.room)!==i?[]:myDocs().flatMap(d=>today(d).slice(0,1).map(y=>({...d,room:y.room,part:y.part}))).filter(d=>!l.some(y=>y.room===d.room)).slice(0,6);
   const kept=o.dataset.k,k=s.room+(x?x.error:'')+KNOWN.length+(now().getHours()<7?'早':'')+(s.room?'':'|'+l.findIndex(y=>!y.room)+mine.map(d=>d.id+d.room+d.part));if(kept===k)return;o.dataset.k=k;o.dataset.r='';
   if(isRoom(s.room)){o.innerHTML=hint(now().getHours()<7?'早上七點以後才有看診進度。':!x?'正在向院方查詢…':x.error==='none'?`${esc(s.room)} 診現在沒有看診，請再確認診間號碼。`:WHY.busy)+(now().getHours()<7||x&&x.error==='none'?'':there(roomPage(s.room),`到院方網頁看 ${esc(s.room)} 診進度`));return}
   if(s.room){const a=everyone().filter(d=>d.name.includes(s.room)).slice(0,6);return a.length?choose(c,o,{t:'選醫師，帶入今天的診間',a}):void(o.innerHTML=hint('找不到這位醫師，也不是診間號碼。'))}
   if(l.findIndex(y=>!y.room)!==i){o.innerHTML='';return}
   return mine.length?choose(c,o,{t:'您加入的醫師今天有門診',a:mine}):void(o.innerHTML=hint('輸入掛號單上的診間號碼。不知道診間，可以打醫師姓名。'))}
  o.dataset.k='';const t=turn(r,+s.no),p=roomPlace(r.room),done=r.total?r.done/r.total*100:0,old=o.dataset.r===r.room?$('.no b',o)?.textContent:null,open=r.start?hm(r.start):'';
  const about=t.k==='wait'&&!t.ahead&&r.started?(t.here?'可能就快到您了，請留意叫號':'請先報到'):t.lo?`<i>最早 ${hm(t.lo)}，</i><i>多半在 ${hm(t.hi)} 前輪到</i>`:r.started?'開診 5 分鐘後推估時間':`${open?open+' ':''}開診後推估時間`;
  const mine={none:r.pace&&r.started?`<div class="ans"><b class="num">約 ${hm(new Date(+now()+Math.max(1,r.rows.filter(x=>x[1]==='w').length)*r.each*6e4))} 看完現場的人</b><span>輸入您的號碼，推估幾點輪到</span></div>`:`<div class="ans"><b class="num">${r.off?'這一診還沒有開診':r.started?'看診中':open?open+' 開診':'還沒開始看診'}</b><span>輸入您的號碼，看前面有幾位</span></div>`,closed:'<div class="ans"><b>這一診看完了</b><span>下次門診請看醫師門診</span></div>',bad:'<div class="ans"><b>名單上沒有這一號</b><span>請確認診間和號碼</span></div>',now:'<div class="ans hot"><b>輪到您了</b><span>請進診間</span></div>',done:'<div class="ans"><b>這一號看完了</b></div>',missed:'<div class="ans hot"><b>已經過號</b><span>請到診間報到</span></div>',
   wait:`<div class="ans"><b class="num">${t.ahead?`前面${r.started?'約':'已報到的有'} ${t.ahead} 位`:r.started?'前面沒有人在等':'前面還沒有人報到'}</b><span class="num">${about}${t.here||about==='請先報到'?'':'。<i>您還沒報到</i>'}</span></div>`}[t.k];
  o.innerHTML=`<div class="cur"><p class="dr"><span>${esc(r.doc.dep||'總院')}　${r.part}</span><b>${esc(r.doc.name)}</b><span>醫師</span></p><p class="no"><small>${r.closed||!r.cur?'這一診':'現在看到'}</small><b class="num${r.closed||!r.cur?' w':''}">${r.closed?'關診':r.cur?`${r.cur}<i>號</i>`:r.started?`已看 ${r.done}<i>位</i>`:'未開始'}</b></p></div>
  <div class="bar" role="img" aria-label="已看完 ${Math.round(done)}%"><i style="width:${done.toFixed(1)}%"></i></div>
  ${mine}<dl><div><dt>掛號人數</dt><dd class="num">${r.total}<small>人</small></dd></div><div><dt>等待人數</dt><dd class="num">${r.closed?0:count(r,'wait')}<small>人</small></dd></div><div><dt>一位約</dt><dd class="num">${r.each?`${Math.round(r.each)}<small>分</small>`:'－'}</dd></div></dl>${p?`<p class="where"><b class="bd">${p.l||p.b.slice(0,2)}<small>${p.l?'棟':''}</small></b><span><b class="num">${p.f}</b><small>${p.b}</small></span></p>`:''}`;o.dataset.r=r.room;
  if(old&&old!==r.cur+'號'&&!calm)$('.no b',o).animate([{transform:'translateY(.16em)',opacity:0},{transform:'none',opacity:1}],{duration:320,easing:'cubic-bezier(.2,.8,.2,1)'})};
 const stampit=()=>{const a=l.map(x=>shown(x.room)).filter(Boolean);$('#up').textContent=a.length?`${hm(new Date(Math.min(...a.map(x=>x.at))+(new Date().getTimezoneOffset()+480)*6e4))} 更新${a.some(x=>x.late)?'，院方系統暫時沒有回應':''}`:''};
 $('#plus').onclick=()=>{l.push({room:'',no:''});save();all();$$('.rm').at(-1).focus()};tick=()=>{askLights(l.map(x=>x.room));$$('.lampc').forEach(c=>one(c));stampit()};all();stampit();names.then(()=>{if($('#lamps'))tick()})};
/* ---------- 掛號與取消 ---------- */
V.booking=el=>{el.innerHTML=`<header class="ph"><div><h1>掛號與取消</h1><p>都在院方頁面辦理，這個網站不會收到身分證號碼和生日。</p></div></header>
 <section class="ruled"><h2>您加入的醫師，最近可以掛的門診</h2><ul id="mine"></ul></section>
 <section class="ruled"><h2>院方網頁</h2><ul><li class="w"><b>掛號</b><span class="to"><a href="${BOOKING}" ${ext}>掛號網站</a></span></li><li class="w"><b>查詢或取消掛號</b><span class="to"><a href="${RECORDS}" ${ext}>查詢頁</a></span></li></ul></section>`;
 let was='';const draw=()=>{const ds=myDocs(),h=ds.map(d=>{const ok=fresh(d),x=ok&&upcoming(d).find(canBook),say=x?`${md(x.d)} ${wdName(x.d)}${x.part}　${x.room} 診`:ok?upcoming(d).length?'九週內都滿了':'九週內沒有門診':d.miss||!d.at?'門診時間在院方網頁':'正在更新…';
   return`<li><small>${deptName(d)}</small><b>${esc(d.name)}</b><span class="num when">${say}</span><em class="num">${x&&x.n!==null?`${x.n} 人`:''}</em><span class="to"><a href="${official(d.id)}" ${ext} aria-label="${esc(d.name)}，${x?'到院方頁面掛號':'到院方頁面看門診'}">${x?'去掛號':'看院方'}</a></span></li>`}).join('')+`<li class="w"><b>${ds.length?'找別的醫師':'還沒有加入醫師'}</b><span class="to"><a href="#doctor">${ds.length?'醫師門診':'選科別，加入醫師'}</a></span></li>`;
  if(h!==was&&$('#mine')){was=h;const at=document.activeElement?.closest?.('#mine')&&document.activeElement.getAttribute('href');$('#mine').innerHTML=h;if(at)$$('#mine a').find(a=>a.getAttribute('href')===at)?.focus({preventScroll:true})}};
 const again=age=>renew(myDocs(),age,draw);draw();again(3e5);names.then(draw);tick=()=>{draw();again(18e5)}};

/* ---------- 接駁車 ---------- */
const CAMPUS={'第一醫療':[[280,150],'第一醫療'],'眼耳鼻喉':[[190,216],'眼耳鼻喉'],'立夫醫療':[[280,216],'立夫'],'兒童醫院':[[366,216],'兒童醫院'],'急重症':[[400,270],'']};
const INSIDE={'立夫醫療>急重症':[[334,270]],'急重症>第一醫療':[[344,270],[344,198],[296,150]],'第一醫療>眼耳鼻喉':[[190,150]],'眼耳鼻喉>立夫醫療':[],'急重症>眼耳鼻喉':[[222,270],[190,238]],'眼耳鼻喉>兒童醫院':[[214,240],[342,240]],'兒童醫院>急重症':[[400,250]]};
const SPOT={main:['急重症中心',[344,303]],city:['市立醫院',[534,150]],research:['水湳質子',[72,74]],east:['東區分院',[534,232]],asia:['亞大醫院',[534,336]],huisheng:['惠盛（豐原）',[280,36]],huihe:['惠和（草屯）',[280,366]],peide:['培德醫院',[72,150]]};
const EXIT={'city>第一醫療':[[444,150]],'research>兒童醫院':[[366,104],[366,74]],'research>眼耳鼻喉':[[190,104],[190,74]],'east>兒童醫院':[[444,216],[454,216],[470,232]],'east>急重症':[[444,270],[454,270],[470,254],[470,232]],'asia>第一醫療':[[444,150],[468,150],[468,336]],'asia>急重症':[[444,270],[468,270],[468,336]],'huisheng>第一醫療':[[280,104]],'huihe>第一醫療':[[156,150],[142,150],[142,366]],'peide>第一醫療':[[156,150]]};
const halts=w=>w.stops.flatMap(s=>Object.keys(CAMPUS).filter(k=>s.startsWith(k)));
const outside=(l,w)=>{if(l.key==='main')return[];const s=halts(w);return[...EXIT[l.key+'>'+(w===l.there?s.at(-1):s[0])],SPOT[l.key][1]]};
function routeOf(l,w){const s=halts(w),o=w===l.there?s:[...s].reverse(),p=[CAMPUS[o[0]][0]];for(let i=1;i<o.length;i++){const a=INSIDE[o[i-1]+'>'+o[i]]??[...INSIDE[o[i]+'>'+o[i-1]]].reverse();p.push(...a,CAMPUS[o[i]][0])}const out=[...p,...outside(l,w)];return w===l.there?out:out.reverse()}
function path(ps,r=12){let d=`M${ps[0]}`;for(let i=1;i<ps.length-1;i++){const[a,c,b]=[ps[i-1],ps[i],ps[i+1]],e=o=>{const f=Math.hypot(o[0]-c[0],o[1]-c[1])||1,k=Math.min(r/f,.5);return[c[0]+(o[0]-c[0])*k,c[1]+(o[1]-c[1])*k].map(n=>n.toFixed(1))};d+=`L${e(a)}Q${c} ${e(b)}`}return d+`L${ps.at(-1)}`}
V.shuttle=(el,key,dir)=>{let line=D.lines.find(l=>l.key===key)||D.lines.find(l=>l.key==='main'),back=dir==='back',wd=null,seen='';
 el.innerHTML=`<header class="ph"><div><h1>接駁車</h1></div><div class="seg" id="dir" role="group" aria-label="方向"><button type="button">從總院出發</button><button type="button">回總院</button></div><p class="mu num" id="clk"></p></header>
 <div class="bus2"><section class="card pad0"><div id="sign"></div><div class="inner"><div class="ch sth"><h2>停靠站</h2><p class="mu num" id="way"></p></div><ol class="stops" id="stops"></ol><div class="ch tth"><h2>整天發車時間</h2><div class="seg s" id="wds" role="group" aria-label="星期"><button type="button" data-w="1">平日</button><button type="button" data-w="6">週六</button><button type="button" data-w="0">週日</button></div></div><div class="hours num" id="hours"></div></div></section>
 <section class="card"><svg class="map" id="map" viewBox="0 0 606 400" role="img" aria-label="接駁車路線圖"></svg><p class="mu">示意圖，不照比例。點院區名稱換路線。</p><div class="lines" id="lines"></div></section></div>
 <p class="mu">依院方時刻表推算，不是車子的實際位置。時刻有變動時，請看<a href="https://www.cmuh.cmu.edu.tw/Contact/HospitalShuttle" ${ext}>院方公告</a>。時刻核對日期 <span class="num">${D.checked.replaceAll('-','/')}</span>。</p>`;
 const pick=k=>{line=D.lines.find(l=>l.key===k);draw()};
 $$('#dir button').forEach((b,i)=>b.onclick=()=>{back=!!i;draw()});$$('#wds button').forEach(b=>b.onclick=()=>{wd=+b.dataset.w;draw()});
 const box=$('#stops'),go=()=>{if(!box.isConnected)return clearInterval(timer);const r=onTheWay(back?line.back:line.there);box.classList.toggle('on',!!r);box.style.setProperty('--p',r?r.part.toFixed(4):0);const t=$('#way');t.textContent=r?`${r.x} 開的車，約 ${r.left} 分後到`:''},timer=setInterval(go,1000);
 const draw=()=>{const at=document.activeElement?.closest('#map [data-k],#lines [data-k]'),box=at?.closest('#map,#lines').id,way=l=>back?l.back:l.there,w=way(line),n=now(),s=busWords(w,n),b=s.b,next=nextBuses(w,n,4).slice(1).filter(x=>+day0(x.at)===+day0(b.at)),later=w.later[b.x],full=line.name.match(/（.*）/)?.[0]||'';
  $('#clk').textContent=`現在 ${hm(n)}`;press($$('#dir button'),$$('#dir button')[+back]);
  $('#sign').innerHTML=`<div class="sign ${s.cls}"><h2>${w.a}<i>→</i>${w.b}</h2><p>在${w.stops[0]}上車</p><div class="sr1"><b class="num${s.today?'':' day'}">${s.today?(s.m<1?'開車中':s.m<60?`${s.m}<small>分鐘</small>`:`${Math.floor(s.m/60)}<small>小時</small>${s.m%60}<small>分</small>`):`${mdw(b.at)}`}</b><span class="num">${b.x} 開</span></div><p class="num">${next.length?`接著 ${next.map(x=>x.x).join('　')}`:'這是最後一班'}</p></div>`;
  $('#stops').innerHTML=w.stops.map((x,i)=>`<li><time class="num">${i===0?b.x:later?later[i-1]:''}</time><span>${x}</span></li>`).join('')+'<li class="ln" aria-hidden="true"><i></i><b></b></li>';$('#stops').style.setProperty('--n',w.stops.length);go();
  const cur=wd??n.getDay(),kind=cur===6?6:cur===0?0:1,today=(n.getDay()===6?6:n.getDay()===0?0:1)===kind;press($$('#wds button'),$(`#wds [data-w="${kind}"]`));
  const by=new Map;for(const x of tableOf(w,kind)){const h=x.slice(0,2);by.has(h)||by.set(h,[]);by.get(h).push(x)}
  $('#hours').innerHTML=[...by].map(([h,xs])=>`<div><b>${h}</b>${xs.map(x=>`<span class="${today&&s.today&&x===b.x?'nx':today&&x<hm(n)?'ps':''}${w.staff.includes(x)?' st':''}" title="${x}${w.staff.includes(x)?'，醫護專車':''}">${x.slice(3)}</span>`).join('')}</div>`).join('')||'<p class="mu">這一天沒有班次。</p>';
  $('#hours').classList.toggle('two',by.size>7);$('#hours').style.setProperty('--r',Math.ceil(by.size/2));if(w.staff.some(x=>tableOf(w,kind).includes(x)))$('#hours').insertAdjacentHTML('beforeend','<p class="mu st1">灰底是醫護專車</p>');
  const stops=halts(w),route=routeOf(line,w),id=line.key+back;
  $('#map').innerHTML=`<rect class="campus" x="156" y="104" width="288" height="226" rx="12"/><text class="cn" x="168" y="318">總院院區</text>`+D.lines.filter(l=>l!==line).map(l=>{const o=outside(l,way(l));return o.length?`<path class="q" d="${path(o)}"/>`:''}).join('')+`<path class="r${seen!==id&&!calm?' go':''}" pathLength="1" d="${path(route)}"/>`+(calm?'':`<circle class="mv" r="4.500"><animateMotion dur="${route.length>6?6:4}s" repeatCount="indefinite" path="${path(route)}" keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines=".4 0 .6 1"/></circle>`)+
   Object.entries(CAMPUS).map(([k,[[x,y],t]])=>{const st=stops.includes(k),first=stops[0]===k&&(!back||line.key==='main');return`<circle class="${first?'f':st?'s':'e'}" cx="${x}" cy="${y}" r="${first?9:st?7:5.5}"/>${t?`<text class="${first?'tf':st?'ts':'te'}" x="${x+12}" y="${y-13}">${t}${first?'上車':''}</text>`:''}`}).join('')+
   D.lines.map(l=>{const[t,[x,y]]=SPOT[l.key],u=busWords(way(l),n),on=l===line,flat=l.key==='main',W=flat?Math.max(150,(t.length+1+u.big.length)*15+26):Math.max(92,t.length*15+18,u.big.length*9+34),H=flat?27:46;return`<g class="pl ${u.cls}${on?' on':''}" data-k="${l.key}" tabindex="0" role="button" aria-label="${t} ${u.big}"><rect x="${x-W/2}" y="${y-H/2}" width="${W}" height="${H}" rx="8"/>${flat?`<text x="${x}" y="${y+5}">${t}　<tspan class="b">${u.big}</tspan></text>`:`<text x="${x}" y="${y-5}">${t}</text><text class="b" x="${x}" y="${y+14}">${u.big}</text>`}</g>`}).join('');
  seen=id;$$('#map .pl').forEach(g=>{g.onclick=()=>pick(g.dataset.k);g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(g.dataset.k)}}});
  $('#lines').innerHTML=`<div class="lh"><span>${back?'從':'往'}</span><span>在哪裡上車</span><span>還有</span><span>下一班</span><span>末班</span></div>`+D.lines.map(l=>{const x=way(l),u=busWords(x,n);return`<button type="button" data-k="${l.key}" aria-pressed="${l===line}"><b>${l.name}</b><span>${x.stops[0]}</span><em class="num ${u.cls}">${u.big}</em><span class="num">${u.today?u.b.x:mdw(u.b.at)}</span><span class="num">${u.today?openTo(x,n.getDay()).at(-1)||'':''}</span></button>`}).join('');
  $$('#lines button').forEach(b=>b.onclick=()=>pick(b.dataset.k));if(at)$(`#${box} ${at.dataset.k?`[data-k="${at.dataset.k}"]`:'a'}`)?.focus({preventScroll:true})};
 draw();tick=draw};

/* ---------- 院內位置 ---------- */
function skyline(hits,mini){const on=new Set;hits.forEach(p=>p.v.forEach(v=>on.add((p.l||p.b)+'|'+v)));const lv=D.levels,top=lv.filter(v=>v>0),low=lv.filter(v=>v<0),h=mini?6:13,g=mini?2:3,w=mini?22:52,gap=mini?10:18,L=mini?0:34,X=i=>L+i*(w+gap),y0=top.length*(h+g),W=L+D.buildings.length*(w+gap)-gap,H=y0+8+low.length*(h+g)+(mini?0:26);
 return`<svg class="sky" viewBox="0 0 ${W} ${H}" role="group" aria-label="各棟樓層圖">${mini?'':top.concat(low).filter(v=>v%5===0||v===1||v===-1).map(v=>`<text class="fl" x="${L-10}" y="${(v>0?top.indexOf(v)*(h+g):y0+8+low.indexOf(v)*(h+g))+h-2}">${v<0?'B'+-v:v}</text>`).join('')}<path class="gr" d="M${L-6} ${y0+2.5}H${W}"/>${D.buildings.map(([k,l,has],i)=>`<g data-b="${k}">${lv.filter(v=>has.includes(v)).map(v=>`<rect class="${on.has(k+'|'+v)?'hit':''}" data-b="${k}" data-v="${v}" x="${X(i)}" y="${v>0?top.indexOf(v)*(h+g):y0+8+low.indexOf(v)*(h+g)}" width="${w}" height="${h}" rx="2"><title>${l} ${k.length===1?'棟 ':''}${floorName(v)}</title></rect>`).join('')}${mini?'':`<text class="bn" x="${X(i)+w/2}" y="${H-4}">${l}</text>`}</g>`).join('')}</svg>`}
V.place=(el,q0)=>{let bld=null,chosen=null,hits=[];const nameOf=k=>D.P.find(p=>p.l===k||(!p.l&&p.b===k)).b,label=k=>k.length===1?`${k} 棟`:'';
 el.innerHTML=`<header class="ph"><div><h1>院內位置</h1></div></header><div class="placepage"><section class="card pf"><label for="pq">地點、病房代號或診間號碼</label><input id="pq" type="search" autocomplete="off" placeholder="例如 C15、RCC1、172、抽血"><div class="chips">${QUICK.map(x=>`<button type="button" data-t="${x}">${x}</button>`).join('')}</div><p class="mu" id="pc" aria-live="polite"></p><ul class="spots" id="pl"></ul></section>
 <section class="card"><div id="sky"></div><div class="dir" id="dir2"></div></section></div><p class="mu">依院方網站的院區大樓配置整理，<span class="num">2026/12/23</span> 讀取。</p>`;
 const box=$('#pq');
 const paint=()=>{const hs=chosen?[chosen]:hits;$('#sky').innerHTML=skyline(hs);const k=bld||(hs[0]&&(hs[0].l||hs[0].b))||'C';$$('#sky g').forEach(g=>g.classList.toggle('sel',g.dataset.b===k));
  $$('#sky rect').forEach(r=>r.onclick=()=>{bld=r.dataset.b;const v=+r.dataset.v;box.value='';hits=onLevel(v,D.P.filter(p=>(p.l||p.b)===bld));chosen=null;list(`${label(bld)||nameOf(bld)} ${floorName(v)}`);paint()});$$('#sky .bn').forEach(t=>t.onclick=()=>{bld=t.parentNode.dataset.b;paint()});
  const ps=D.P.filter(p=>(p.l||p.b)===k),lit=new Set(hs.filter(p=>(p.l||p.b)===k).flatMap(p=>p.v)),fl=[];for(const p of ps){let r=fl.find(x=>x.f===p.f);if(!r)fl.push(r={f:p.f,v:p.v,n:[]});r.n.push(p.n)}fl.sort((a,b)=>Math.max(...b.v)-Math.max(...a.v));
  $('#dir2').innerHTML=`<h2>${label(k)} ${nameOf(k)}</h2><dl>${fl.map(x=>`<div class="${x.v.some(v=>lit.has(v))?'lit':''}"><dt class="num">${x.f}</dt><dd>${x.n.map(esc).join('、')}</dd></div>`).join('')}</dl>`;const li=$('#dir2 .lit'),dl=$('#dir2 dl');if(!li)return;/* 停在整行的開頭；捲到底時把清單縮短一點，最上面才不會露出半行 */
  const y=r=>r.offsetTop-dl.offsetTop,end=dl.scrollHeight-dl.clientHeight;let to=y(li.previousElementSibling||li);if(to>end){to=y([...dl.children].find(r=>y(r)>=end)||li);dl.style.maxHeight=dl.scrollHeight-to+'px'}dl.scrollTop=to};
 const list=t=>{$('#pc').textContent=t;const s=hits.slice(0,40);$('#pl').innerHTML=s.map((p,i)=>`<li><button type="button" data-i="${i}"><b class="num">${short(p)}</b><span>${esc(p.n)}<small>${p.b}</small></span></button></li>`).join('');$$('#pl button').forEach(b=>b.onclick=()=>{const p=s[b.dataset.i];chosen=chosen===p?null:p;bld=null;$$('#pl button').forEach(x=>x.setAttribute('aria-pressed',x===b&&!!chosen));paint()})};
 const run=()=>{const q=box.value.trim(),c=clean(q);bld=chosen=null;hits=q?findPlace(q):[];list(!q?'':hits.length?`找到 ${hits.length} 個地方`:D.unplaced.includes(c)?`${c} 的位置還沒有資料，請洽服務台。`:'找不到。可以試試中文名稱，例如「內視鏡」。');paint()};
 box.oninput=run;$$('[data-t]',el).forEach(b=>b.onclick=()=>{box.value=b.dataset.t;run()});if(q0)box.value=q0;run()};

/* ---------- 診斷碼 ---------- */
const CH=[['A00','B99','感染症與寄生蟲病'],['C00','D49','腫瘤'],['D50','D89','血液與免疫'],['E00','E89','內分泌、營養與代謝'],['F01','F99','精神與行為'],['G00','G99','神經系統'],['H00','H59','眼睛'],['H60','H95','耳朵'],['I00','I99','循環系統'],['J00','J99','呼吸系統'],['K00','K95','消化系統'],['L00','L99','皮膚與皮下組織'],['M00','M99','肌肉骨骼與結締組織'],['N00','N99','泌尿生殖系統'],['O00','O9A','懷孕與生產'],['P00','P96','周產期'],['Q00','Q99','先天異常'],['R00','R99','症狀與檢查異常'],['S00','T88','受傷與中毒'],['V00','Y99','外因'],['Z00','Z99','健康檢查與其他就醫原因']];
/* 人體圖：像面對面看病人，正面圖的左邊是病人的右邊 */
function bodyMap(){const B=D.body,g=(a,t,clip)=>`<g transform="${t}">${clip?`<g clip-path="url(#man)">`:''}${a.map(([k,p])=>`<path data-k="${k}" d="${p}"/>`).join('')}${clip?'</g>':''}</g>`;
 return`<svg class="body" viewBox="0 0 330 424" role="img" aria-label="人體圖，正面、背面和放大的臉部"><defs><clipPath id="man"><path d="${B.outline}"/></clipPath></defs>${g(B.front,'translate(94 12)',1)}${g(B.head,'translate(138 12)')}${g(B.back,'translate(256 176) scale(.6)',1)}<text x="22" y="90">右</text><text x="160" y="90">左</text><text x="256" y="168" text-anchor="middle">背面</text></svg>`}
const PARTSETS=[['頭頸','scalp forehead face eyelid ear nose lip neck'],['軀幹','chest abdomen back buttock groin genital'],['手','shoulder axilla upperarm elbow forearm wrist hand finger'],['腳','hip thigh knee lowerleg ankle foot toe']];
const partName=k=>D.body.names[D.body.order.indexOf(k)];
/* 需要選部位的診斷：從代碼或說法找到是哪一組 */
function groupOf(c){return D.groupAt??=new Map(D.body.groups.flatMap((g,i)=>g[2].map(x=>[x,i]))),D.groupAt.get(c)}
function headGroup(f){if(!D.headAt){D.headAt=new Map;D.body.groups.forEach((g,i)=>g[2].forEach(c=>{const k=flat(c);for(let n=3;n<k.length;n++)D.headAt.set(k.slice(0,n),i)}))}return D.headAt.get(f)}
function groupsNamed(q){const s=q.toLowerCase().replace(/\s+/g,' ').trim();if(s.length<(/[一-鿿]/.test(s)?1:3))return[];
 return D.body.groups.map((g,i)=>{const n=[g[0],...g[1].split('、')].filter(Boolean).map(x=>x.toLowerCase());return[n.includes(s)?0:n.some(x=>x.startsWith(s)&&s.length>1)?1:n.some(x=>x.includes(s)&&s.length>1)?2:9,i]}).filter(x=>x[0]<9).sort((a,b)=>a[0]-b[0]).map(x=>x[1])}
function groupsAndPart(q){q=q.replace(/腳/g,'足');const a=groupsNamed(q);if(a.length)return[a,''];
 for(const w of Object.keys(D.body.words).sort((a,b)=>b.length-a.length)){const m=q.match(new RegExp(`(右|左|雙)?(?:邊|側)?(${w})(?:部|子)?`));if(!m)continue;const rest=q.replace(m[0],'').replace(/^[的\s]+|[的\s]+$/g,''),g=rest&&groupsNamed(rest);
  if(g&&g.length){const[r,l]=D.body.words[w];return[g,m[1]==='右'||r===l?D.body.order[r]:m[1]==='左'?D.body.order[l]:'']}}
 return[[],'']}
/* 跳出人體圖，選好就回傳代碼 */
function pickPart(gi,part,done){const[name,,codes]=D.body.groups[gi],B=D.body,dlg=document.createElement('dialog');dlg.className='pp';
 const rows=codes.map(c=>D.byCode.get(c)).filter(Boolean),of=k=>{const i=B.order.indexOf(k);return rows.filter(x=>B.at[x.c]?.includes(i)).sort((a,b)=>B.at[a.c].length-B.at[b.c].length||a.z.includes('未明示')-b.z.includes('未明示'))},can=new Set(B.order.filter(k=>of(k).length)),none=rows.filter(x=>!B.at[x.c]);
 dlg.innerHTML=`<header><div><h2>${esc(name)}</h2><p>${'點患部的位置，找到對應的代碼。'}</p></div><button type="button" class="xx" aria-label="關閉">✕</button></header><div class="ppb"><div>${bodyMap()}<p class="hov"></p><select aria-label="從清單選部位"><option value="">從清單選部位</option>${PARTSETS.map(([t,ks])=>`<optgroup label="${t}">${ks.split(' ').flatMap(k=>B.order.filter(o=>(o===k||o.slice(0,-2)===k)&&can.has(o))).map(k=>`<option value="${k}">${partName(k)}</option>`).join('')}</optgroup>`).join('')}</select></div><div class="ppl" aria-live="polite"></div></div>`;
 $('#main-content').append(dlg);const hov=$('.hov',dlg),list=$('.ppl',dlg),sel=$('select',dlg),paths=$$('[data-k]',dlg);
 const say=k=>{const x=k||part;hov.innerHTML=x?`<b>${partName(x)}</b>${can.has(x)?'':'　這個診斷沒有這個部位'}`:'點圖上的部位'};
 const end=c=>{dlg.close();if(c)done(c)};
 const draw=()=>{paths.forEach(p=>{p.classList.toggle('no',!can.has(p.dataset.k));p.classList.toggle('on',p.dataset.k===part)});sel.value=part;say();const xs=part?of(part):none;
  list.innerHTML=(part?`<h3>${partName(part)}</h3>`:none.length?'<h3>沒有寫部位，或圖上沒有的部位</h3>':'<p class="hint">點圖上的部位，這裡會列出代碼。</p>')+`<ul class="res0">${xs.slice(0,60).map((x,i)=>`<li><button type="button" data-i="${i}"><b class="num">${x.c}</b><span>${esc(x.z)}</span></button></li>`).join('')}</ul>`;list.scrollTop=0;
  $$('[data-i]',list).forEach(b=>b.onclick=()=>end(xs[b.dataset.i].c))};
 const choose=k=>{if(!can.has(k))return;part=k===part?'':k;const xs=part?of(part):[];if(xs.length===1){end(xs[0].c);return}draw();if(part&&innerWidth<=700)list.scrollIntoView({behavior:calm?'auto':'smooth',block:'start'})};
 paths.forEach(p=>{p.onclick=()=>choose(p.dataset.k);p.onmouseenter=()=>{say(p.dataset.k);paths.forEach(o=>o.classList.toggle('hv',o.dataset.k===p.dataset.k&&can.has(o.dataset.k)))};p.onmouseleave=()=>{say();paths.forEach(o=>o.classList.remove('hv'))}});
 sel.onchange=()=>{const k=sel.value;part='';k?choose(k):draw()};$('.xx',dlg).onclick=()=>end();dlg.onclick=e=>{if(e.target===dlg)end()};dlg.onclose=()=>dlg.remove();
 if(part&&!can.has(part))part='';if(part&&of(part).length===1){dlg.remove();done(of(part)[0].c);return}draw();dlg.showModal()}
V.dx=(el,q0)=>{if(!D.X){el.innerHTML='<header class="ph"><h1>診斷碼</h1><p>正在載入診斷碼表…</p></header>';needDx().then(()=>{if(location.hash.startsWith('#dx'))render()},()=>{if(location.hash.startsWith('#dx'))el.innerHTML='<header class="ph"><h1>診斷碼</h1><p>診斷碼表載入失敗，請重新整理這一頁。</p></header>'});return}
 let ch=null,cat=null,sel=null,res=[],pre='';const B=D.body;
 el.innerHTML=`<header class="ph dxh"><h1>診斷碼</h1><p>輸入診斷書、收據或健康存摺上的代碼，看是什麼意思。</p></header><div class="find-all s"><svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.500"/><path d="m16 16 4.500 4.500"/></svg><input id="xq" type="search" autocomplete="off" aria-label="代碼或疾病名稱" placeholder="代碼或病名，例如 L20.9、香港腳"></div>
 <div class="dxpage"><nav class="card chs" id="cs" aria-label="分類">${CH.map(([a,b,t],i)=>`<button type="button" data-i="${i}"><span>${t}</span><small class="num">${a[0]===b[0]?a[0]:a[0]+'–'+b[0]}</small></button>`).join('')}</nav>
  <section class="card res"><p class="path" id="xp"></p><div id="xr"></div></section><section class="card det" id="xd" aria-live="polite"></section></div><p class="mu note">名稱來自健保署公布的 ICD-10-CM。代碼只是分類，病情請以醫師說明為準。</p>`;
 const box=$('#xq'),kids=c=>D.X.filter(x=>x.c!==c&&x.f.startsWith(flat(c)));
 const aka=c=>D.alias.filter(([n,k])=>k===c).map(v=>v[0]).sort((a,b)=>a.length-b.length)[0];
 const li=x=>{const i=res.push(x)-1,k=x.known||aka(x.c);return`<li><button type="button" data-i="${i}" aria-pressed="false"><b class="num">${x.c}</b><span>${esc(x.z)}${k&&k!==x.z?`<small>也叫${esc(k)}</small>`:''}</span></button></li>`};
 const gli=i=>{const g=B.groups[i];const c=g[2][0].slice(0,3);return`<li><button type="button" class="gr" data-g="${i}"><b class="num">${g[2].every(x=>x.startsWith(c))?c:'依部位'}</b><span>${esc(g[0])}</span><em>選部位</em></button></li>`};
 /* 同一個診斷只差在部位的代碼收成一列 */
 const list=(xs,first=[])=>{const n={},seen=new Set(first);xs.forEach(x=>{const g=groupOf(x.c);if(g!==undefined)n[g]=(n[g]||0)+1});
  return`<ul>${first.map(gli).join('')}${xs.map(x=>{const g=x.head?headGroup(x.f):groupOf(x.c);if(x.head)return g!==undefined&&(seen.has(g)||n[g]>=4)?'':li(x);if(g===undefined||n[g]<4&&!seen.has(g))return li(x);if(seen.has(g))return'';seen.add(g);return gli(g)}).join('')}</ul>`};
 const crumb=(...a)=>a.map((x,i)=>i<a.length-1?`<button type="button" class="link" data-up="${i}">${esc(x)}</button><i>/</i>`:`<span>${esc(x)}</span>`).join('');
 const draw=()=>{const q=box.value.trim();res=[];pre='';let title,h='';
  if(q){const code=/^[A-Za-z]\d/.test(q),[gs,part]=code?[[],'']:groupsAndPart(q),f=findDx(q,code?80:160);pre=part;h=code?`<ul>${f.map(li).join('')}</ul>`:list(f,gs);title=f.length||gs.length?`符合「${esc(q)}」`:'找不到。可以試試別的說法，或只打前面幾個字。'}
  else if(cat){title=crumb(CH[ch][2],D.byCode.get(cat)?.z||cat);h=list([D.byCode.get(cat),...kids(cat)].filter(x=>x&&!(x.head&&x.c!==cat&&groupOf(D.X[D.X.indexOf(x)+1]?.c)!==undefined)).slice(0,400))}
  else if(ch!==null){const[a,b]=CH[ch];title=crumb(CH[ch][2]);h=`<ul>${D.X.filter(x=>x.c.length===3&&x.c>=a&&x.c<=b).map(x=>`<li><button type="button" data-cat="${x.c}"><b class="num">${x.c}</b><span>${esc(x.z)}</span></button></li>`).join('')}</ul>`}
  else{title='常見的診斷';h=list([...D.usual].slice(0,28).map(c=>D.byCode.get(c)).filter(Boolean))}
  $$('#cs button').forEach((b,i)=>b.setAttribute('aria-pressed',!q&&i===ch));$('#xp').innerHTML=title;$('#xr').innerHTML=h;$('#xr').scrollTop=0;
  $$('#xp [data-up]').forEach(b=>b.onclick=()=>{cat=null;draw()});$$('#xr [data-cat]').forEach(b=>b.onclick=()=>{cat=b.dataset.cat;draw()});
  $$('#xr [data-g]').forEach(b=>b.onclick=()=>pickPart(+b.dataset.g,pre,c=>{show(D.byCode.get(c));near()}));
  $$('#xr [data-i]').forEach(b=>b.onclick=()=>{show(res[b.dataset.i]);near()});
  const top=$('#xr li button')?.dataset.g;top!==undefined?ask(+top):show(res[0]||(q?null:sel||D.byCode.get('L20.9')))};
 const ask=i=>{sel=null;$('#xd').hidden=false;$('#xd').innerHTML=`<h2>${esc(B.groups[i][0])}</h2><p class="en">患部不同，代碼就不同。${pre?`您輸入的是<b>${partName(pre)}</b>。`:'選好部位，這裡會顯示完整代碼。'}</p><button type="button" class="btn" id="ask">在人體圖上選部位</button>`;$('#ask').onclick=()=>$('#xr [data-g]').click()};
 const near=()=>{if(innerWidth<=1080)$('#xd').scrollIntoView({behavior:calm?'auto':'smooth',block:'center'})};
 const show=x=>{sel=x;const d=$('#xd');d.hidden=!x;if(!x)return;const i=res.findIndex(y=>y.c===x.c);$$('#xr [data-i]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.i===i));const gi=groupOf(x.c);$$('#xr [data-g]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.g===gi&&i<0));
  const up=[];for(let c=x.f.slice(0,-1);c.length>=3;c=c.slice(0,-1)){const y=D.X.find(z=>z.f===c);if(y&&y.z!==x.z)up.unshift(y)}const a=article(x.c),k=kids(x.c).slice(0,6),al=D.alias.filter(([n,c])=>c===x.c&&n!==x.z).map(v=>v[0]).slice(0,5),wh=(B.at[x.c]||[]).map(j=>B.names[j]);
  d.innerHTML=`<p class="num code">${x.c}</p><h2>${esc(x.z)}</h2><p class="en" lang="en">${esc(x.e)}</p>${gi!==undefined?'<button type="button" class="btn ghost s" id="chg">換部位</button>':''}<dl>${x.note?`<div><dt>最後一碼</dt><dd>${x.note}</dd></div>`:''}${al.length?`<div><dt>俗名</dt><dd>${al.map(esc).join('、')}</dd></div>`:''}${wh.length&&wh.length<9?`<div><dt>部位</dt><dd>${wh.join('、')}</dd></div>`:''}${up.length?`<div><dt>屬於</dt><dd>${up.map(y=>`<span class="num">${y.c}</span> ${esc(y.z)}`).join('<br>')}</dd></div>`:''}${k.length?`<div><dt>細分</dt><dd>${k.map(y=>`<span class="num">${y.c}</span> ${esc(y.z)}`).join('<br>')}</dd></div>`:''}</dl>${a?`<a class="readmore" href="/blog/${a[0]}" ${ext}><small>衛教文章</small>${esc(a[1].split(/[：\n]|完整/)[0])}</a>`:''}`;
  const c=$('#chg');if(c)c.onclick=()=>pickPart(gi,'',v=>show(D.byCode.get(v)))};
 box.oninput=()=>draw();$$('#cs button').forEach(b=>b.onclick=()=>{ch=+b.dataset.i;cat=null;box.value='';draw()});if(q0)box.value=q0;draw()};

/* ---------- 外框 ---------- */
let toastT;function toast(t,undo){const b=$('#toast');b.innerHTML=`<span>${esc(t)}</span><button type="button">復原</button>`;b.hidden=false;$('button',b).onclick=()=>{undo();b.hidden=true};clearTimeout(toastT);toastT=setTimeout(()=>b.hidden=true,6000)}
let first=true;
function render(){/* 科名裡可能有斜線：先切開再解碼 */let at=[''];try{at=location.hash.slice(1).split('/').map(x=>decodeURIComponent(x))}catch{}const[p,...rest]=at,page=Object.hasOwn(V,p)?p:'';tick=null;V[page]($('#view'),...rest);$('#view').dataset.page=page||'home';
 $$('.sub a').forEach(a=>{const on=a.getAttribute('href')==='#'+page;on?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current')});const c=$('.sub [aria-current]');if(c){const u=c.parentNode;u.scrollLeft=c.offsetLeft-u.clientWidth/2+c.offsetWidth/2}
 $('#more').classList.toggle('on',['place','booking','dx'].includes(page));document.title=(page?PAGES.find(x=>x[0]===page)[1]+'｜':'')+'中國醫便民工具｜陳翊嘉醫師';if(!first){scrollTo(0,0);$('#main-content').focus({preventScroll:true})}first=false}
const go=render;
document.addEventListener('click',e=>{const d=$('#dl')||$('#alls');if(d&&!e.target.closest('.combo,.find-all'))d.hidden=true});
$('.sub ul').innerHTML=PAGES.map(([k,t,i])=>`<li><a href="#${k}">${icon(i)}<span>${t}</span></a></li>`).join('')+`<li class="mo"><button type="button" id="more" aria-expanded="false"><svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>更多</span></button></li>`;
const sheet=on=>{$('.sub').classList.toggle('open',on);$('#more').setAttribute('aria-expanded',on)};
$('#more').onclick=e=>{e.stopPropagation();sheet(!$('.sub').classList.contains('open'))};document.addEventListener('click',()=>sheet(false));document.addEventListener('keydown',e=>{if(e.key==='Escape')sheet(false)});
fetch(file('base')).then(r=>r.json()).then(v=>{D=v;D.P=D.places.map(([b,l,f,n,v,t,c])=>({b,l,f,n,v,t,c}));
 addEventListener('hashchange',go);render();setInterval(()=>{if(tick&&!document.hidden)tick()},8000)}).catch(()=>{$('#view').innerHTML='<p>資料載入失敗，請重新整理這一頁。</p>'});})();
