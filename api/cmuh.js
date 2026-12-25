// /api/cmuh — 中國醫院區服務（/cmuh）向院方公開頁面查一位醫師的門診，或一間診的看診進度。
//
//   GET /api/cmuh?doctor=D16830   姓名、近九週各診的日期、診間、掛號人數
//   GET /api/cmuh?room=102        現在看到幾號、各號碼的狀態
//
// 只在使用者查詢時才去院方，同一位醫師 5 分鐘內、同一診 20 秒內共用一份結果（瀏覽器、CDN、
// 這個函式各記一次），同時最多排 8 件，院方沒回應就回 busy，不重試。院方頁面上只有號碼和
// 「完成／已報到／未看診」，沒有病人姓名；這裡不收、不存、不記錄任何使用者資料。
//
// 院方主機只回應台灣來的連線，這個函式在國外執行，所以經過台灣的轉接站（_cmuh_relay.yaml）。
// 轉接站只准那三種頁面，原樣轉回來，解讀都在這裡。
//
// 為什麼用 Node：院方頁面是 big5，Edge 執行環境的 TextDecoder 不保證支援。

const BASE = 'https://cmuh-relay-622681709972.asia-east1.run.app/';
const AGENT = 'Mozilla/5.0 (compatible; clinic-lookup/1.0)';
const DOCTOR_KEEP = 300e3, LIGHT_KEEP = 20e3, NONE_KEEP = 20e3, GAP = 250, WAITING = 8, MAX_BYTES = 2e6;
const PART = ['', '上午', '下午', '晚上'];

export const codeOf = (q) => String(q || '').trim().toUpperCase().match(/^D?\d{4,6}$/)?.[0] || '';
export const roomOf = (q) => String(q || '').trim().toUpperCase().match(/^[A-Z]?\d{1,4}$/)?.[0] || '';
const text = (s) => s.replace(/<[^>]+>|&nbsp;?/g, ' ').replace(/\s+/g, ' ').trim();

// reg52.cgi（可掛號的診）與 reg51.cgi（每一診的人數）格式相同。查無此醫師回 null。
export function parseDoctor(html) {
  const head = html.match(/請點選&nbsp;\s*([^<]*)<span[^>]*>\s*\((\w+)\)/);
  if (!head) return null;
  const slots = [];
  for (const block of html.split('<div class="visitDate">').slice(1)) {
    const value = block.match(/value="?(\d{3})(\d\d)(\d\d)#(\d)#/);
    const day = value ? value.slice(1, 4) : block.match(/(\d{3})\/(\d\d)\/(\d\d)/)?.slice(1);
    if (!day) continue;
    const t = text(block.split('</td>')[0]);
    const count = t.match(/已掛號：\s*(\d+)/);
    const say = /休診|停診|請假/.test(t) ? '休診' : /額滿/.test(t) ? '額滿' : /止掛|停止掛號|截止/.test(t) ? '止掛' : '';
    slots.push({
      d: `${+day[0] + 1911}-${day[1]}-${day[2]}`, slot: value ? +value[4] : 0,
      room: t.match(/\(([A-Za-z]*\d+)診\)/)?.[1] || '', n: count ? +count[1] : null,
      say, self: /自費/.test(t), shut: /<input[^>]*\bdisabled\b/.test(block),
    });
  }
  return { id: head[2], name: text(head[1]), slots };
}

// reg64.cgi：一間診、一個時段的燈號。沒有這一診回 null。
export function parseLight(html, part) {
  if (!/看診號/.test(html)) return null;
  const t = text(html);
  const rows = [...html.matchAll(/<tr>\s*<td[^>]*>\s*(\d+)\s*<\/td>\s*<td[^>]*>([\s\S]*?)<\/td>/g)]
    .map((m) => [+m[1], /完成/.test(m[2]) ? 'd' : /已報到|保留/.test(m[2]) ? 'w' : 'a']);
  return {
    name: t.match(/醫師：\s*([^\s〈]+)/)?.[1] || '', day: t.match(/日期：\s*(\d+\/\d+\/\d+)/)?.[1] || '',
    part: PART[part], from: t.match(/應診時間：\s*(\d{4})\s*~/)?.[1] || '',
    light: +(t.match(/診間目前燈號\s*[：:]\s*(\d+)/)?.[1] || 0),
    closed: /已關診/.test(t), off: /未開診/.test(t), rows,
  };
}

// 台灣時間 13:00 前是上午診，17:30 前是下午診，之後是晚上診。
export function partNow(at = Date.now()) {
  const d = new Date(at + 288e5), m = d.getUTCHours() * 60 + d.getUTCMinutes();
  return m < 780 ? 1 : m < 1050 ? 2 : 3;
}

let line = Promise.resolve(), waiting = 0, last = 0;
function page(path) {
  if (waiting >= WAITING) return Promise.reject(new Error('queue'));
  waiting += 1;
  const mine = line.then(async () => {
    const wait = last + GAP - Date.now();
    if (wait > 0) await new Promise((done) => setTimeout(done, wait));
    last = Date.now();
    const r = await fetch(BASE + path, {
      headers: { 'user-agent': AGENT }, redirect: 'error', signal: AbortSignal.timeout(9000),
    });
    if (!r.ok) throw new Error('upstream');
    const big5 = new TextDecoder('big5');
    let size = 0, out = '';
    for await (const part of r.body) {           // 邊收邊數，太大就不收完
      size += part.length;
      if (size > MAX_BYTES) throw new Error('size');
      out += big5.decode(part, { stream: true });
    }
    return out + big5.decode();
  }).finally(() => { waiting -= 1; });
  line = mine.catch(() => {});
  return mine;
}

async function lookDoctor(id) {
  const out = parseDoctor(await page(`reg52.cgi?DocNo=${id}`));
  if (!out) return { error: 'none' };
  // 額滿的診在這一頁不寫人數，人數在另一頁；那一頁查不到就留空。
  if (out.slots.some((s) => s.say && s.n === null)) {
    const all = parseDoctor(await page(`reg51.cgi?DocNo=${id}`).catch(() => ''))?.slots || [];
    for (const s of out.slots) {
      if (s.n === null) s.n = all.find((x) => x.d === s.d && x.slot === s.slot && x.room === s.room)?.n ?? null;
    }
  }
  return out;
}

const running = (x) => x && !x.closed && (x.light > 0 || x.rows.some((r) => r[1] === 'd'));
async function lookRoom(room) {
  const one = async (p) => parseLight(await page(`reg64.cgi?CliRoom=${room}&TimeCode=${p}`), p);
  const p = partNow();
  let out = await one(p);
  // 上一診拖班還沒看完時，先看上一診。
  if (p > 1 && !running(out) && !out?.closed) {
    const before = await one(p - 1);
    if (running(before)) out = before;
  }
  return out ? { room, ...out } : { error: 'none' };
}

const memory = new Map();
// 還在查的一律共用同一次；查到之後才開始算保存時間，排隊再久也不會重複問院方。
async function remember(key, keep, look) {
  const old = memory.get(key);
  if (old && (!old.until || Date.now() < old.until)) return old.value;
  const mine = { value: look().then((v) => ({ ...v, at: Date.now() })), until: 0 };
  memory.delete(key);
  memory.set(key, mine);
  if (memory.size > 500) memory.delete(memory.keys().next().value);
  try {
    const found = await mine.value;
    // 「查不到」只記一下子：院方換診或剛開診時，很快就會查得到。
    mine.until = Date.now() + (found.error ? NONE_KEEP : keep);
    return found;
  } catch (e) {
    if (memory.get(key) === mine) memory.delete(key);
    throw e;
  }
}

function answer(status, body, cache) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': cache,
      'X-Content-Type-Options': 'nosniff', 'X-Robots-Tag': 'noindex',
    },
  });
}

export async function GET(req) {
  const q = new URL(req.url, 'https://chendermatologist.com').searchParams;
  const site = req.headers.get('sec-fetch-site');
  if (site && site !== 'same-origin') return answer(403, { error: 'origin' }, 'no-store');
  const id = codeOf(q.get('doctor')), room = id ? '' : roomOf(q.get('room'));
  if (!id && !room) return answer(400, { error: 'code' }, 'no-store');
  try {
    const out = await remember(id ? `d${id}` : `r${room}`, id ? DOCTOR_KEEP : LIGHT_KEEP, () => (id ? lookDoctor(id) : lookRoom(room)));
    const keep = out.error ? NONE_KEEP : id ? DOCTOR_KEEP : LIGHT_KEEP;
    return answer(200, out, `public, max-age=0, s-maxage=${keep / 1000}, stale-while-revalidate=${keep / 500}`);
  } catch (_) {
    return answer(503, { error: 'busy' }, 'no-store');
  }
}
