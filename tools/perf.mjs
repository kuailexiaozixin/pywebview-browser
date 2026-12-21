// 性能探针（CDP）：测量工具栏就绪、菜单/面板打开、页面加载、后退、新建标签耗时
// 用法: node tools/perf.mjs <port> <launchEpochMs> <pageUrl>
const port = Number(process.argv[2]);
const launchTs = Number(process.argv[3]);
const pageUrl = process.argv[4];

const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = list.find(t => t.type === 'page');
if (!page) { console.log('PERF {"error":"no page target"}'); process.exit(1); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0; const pend = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
const send = (method, params = {}, ms = 5000) => Promise.race([
  new Promise(res => { const i = ++id; pend.set(i, m => res(m.result || m)); ws.send(JSON.stringify({ id: i, method, params })); }),
  new Promise(res => setTimeout(() => res({ timeout: true }), ms))]);
const ev = async (x, ap = false) => { const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: ap }); if (r && r.result) return r.result.value; return null; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function timeUntil(expr, timeout = 15000, step = 15, absolute = false) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    try { if (await ev(expr, false) === true) return absolute ? (Date.now() - launchTs) : (Date.now() - t0); } catch (_) {}
    await sleep(step);
  }
  return -1;
}
const READY = `(function(){var a=window.pywebview&&window.pywebview.api;return !!(document.getElementById('pwb')&&a&&typeof a.get_state==='function'&&document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=1);})()`;
const out = {};
out.ready_ms = await timeUntil(READY, 25000, 30, true);

// 菜单打开
await ev(`document.querySelector('[data-act=menu]').click()`);
out.menu_ms = await timeUntil(`!!document.querySelector('#pwb-menu.on')`, 3000, 8);
await ev(`document.querySelector('[data-act=menu]').click()`);
await sleep(120);

// 书签面板打开
await ev(`document.querySelector('[data-act=bm]').click()`);
out.panel_ms = await timeUntil(`getComputedStyle(document.getElementById('pwb-panel')).display!=='none'`, 3000, 8);
await ev(`document.getElementById('pwb-x').click()`);
await sleep(120);

// api 往返（get_state 5 次平均）
{
  const t0 = Date.now();
  for (let i = 0; i < 5; i++) { await ev(`window.pywebview.api.get_state()`, true); }
  out.api_ms = Math.round((Date.now() - t0) / 5);
}

// 页面加载（新 URL）
await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(pageUrl)});return 1;})()`);
out.page_load_ms = await timeUntil(`location.href.endsWith('/index.html') && (${READY})`, 15000, 20);

// 后退（真实历史 → newtab）
await ev(`document.querySelector('[data-act=back]').click()`);
out.back_ms = await timeUntil(`location.href.includes('/newtab') && (${READY})`, 15000, 20);
await sleep(300);

// 点击 ＋ 新建标签
await ev(`document.getElementById('pwb-new').click()`);
out.new_tab_ms = await timeUntil(`(${READY}) && document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=2`, 15000, 20);

console.log('PERF ' + JSON.stringify(out));
ws.close();
process.exit(0);
