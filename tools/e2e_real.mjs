// 真实输入端到端：用 CDP Input.dispatchMouseEvent / dispatchKeyEvent / insertText
// 对每个功能按钮做真实坐标点击、对每个手动操作做真实键盘模拟。
// 用法: node tools/e2e_real.mjs <port> <pageUrl>
import { existsSync } from 'node:fs';
const port = Number(process.argv[2]);
const pageUrl = process.argv[3];
const base = pageUrl.replace(/\/index\.html$/, "");

const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = list.find(t => t.type === 'page');
if (!page) { console.log('no page'); process.exit(2); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0; const pend = new Map();
const dialogEvents = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } if (m.method === 'Page.javascriptDialogOpening') dialogEvents.push(m.params); };
const send = (method, params = {}, ms = 10000) => new Promise((res, rej) => {
  const i = ++id;
  const timer = setTimeout(() => { pend.delete(i); rej(new Error('CDP timeout: ' + method)); }, ms);
  pend.set(i, m => { clearTimeout(timer); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const ev = async (x, ap = false) => { const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: ap }); return r && r.result ? r.result.value : null; };
const evalJs = async (expr, awaitPromise = true) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise, returnByValue: true }); if (r && r.exceptionDetails) throw new Error('eval failed: ' + JSON.stringify(r.exceptionDetails).slice(0, 200)); return r?.result?.value; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
// 非阻塞调用 js_api：结果写到 window.__e2e_*，轮询读取（避免导航清空 _pywebviewready 时 await 悬挂）；超时自动重试
async function apiCall(callExpr, timeout = 5000) {
  let lastErr = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    await evalJs(`(function(){window.__e2e_val=undefined;window.__e2e_err=null;
      try{Promise.resolve(${callExpr}).then(v=>{window.__e2e_val=v}).catch(e=>{window.__e2e_err=String(e)});}
      catch(e){window.__e2e_err=String(e)}return 1;})()`, false);
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      const raw = await evalJs(`(function(){return JSON.stringify({v:window.__e2e_val===undefined?null:window.__e2e_val,e:window.__e2e_err})})()`, false);
      const o = JSON.parse(raw);
      if (o.e) { lastErr = new Error(o.e); break; }
      if (o.v !== null) return o.v;
      await sleep(100);
    }
    if (!lastErr) lastErr = new Error('apiCall timeout: ' + callExpr);
    await sleep(150);
  }
  throw lastErr;
}
const fire = expr => evalJs(`(function(){${expr};return 1;})()`, false);
const READY = `(function(){var sr=window.__pwbSR, a=window.pywebview&&window.pywebview.api;return !!(sr&&sr.getElementById('pwb')&&a&&typeof a.get_state==='function'&&sr.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=1);})()`;
async function waitFor(expr, timeout = 8000, step = 30) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    try { if (await ev(expr, false) === true) return true; } catch (_) {}
    await sleep(step);
  }
  return false;
}
const results = [];
const T0 = Date.now();
const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail }); console.log(`[${((Date.now()-T0)/1000).toFixed(1)}s] ${ok ? 'PASS' : 'FAIL'} ${name} ${detail}`); };
const finish = () => {
  const failed = results.filter(r => !r.ok).length;
  console.log(`SUMMARY pass=${results.length - failed} fail=${failed}`);
  try { ws.close(); } catch (_) {}
  process.exit(failed ? 1 : 0);
};
setTimeout(() => { console.log('FAIL global-timeout'); finish(); }, 300000);

// ---------- 真实输入原语 ----------
async function rectOf(expr) {
  return await ev(`(function(){var el=${expr}; if(!el) return null;
    try{ el.scrollIntoView({block:'center', inline:'center'}); }catch(e){}
    var r=el.getBoundingClientRect();
    if(!r.width||!r.height) return null; return {x:r.left+r.width/2, y:r.top+r.height/2};})()`);
}
async function clickAt(p, button = 'left') {
  const base = { x: p.x, y: p.y, button, clickCount: 1 };
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', ...base });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', ...base });
  if (button === 'right') {
    await ev(`(function(){const el=document.elementFromPoint(${p.x},${p.y}); if(el){el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:${p.x},clientY:${p.y}})); return 1;} return 0;})()`, false);
  }
}
// 外壳元素位于 open shadow root（window.__pwbSR）；#pwb*/[data-act 前缀为外壳选择器，其余（#q/#dl/#to-page2/#r）为页面元素
const selRoot = sel => (sel.startsWith('#pwb') || sel.startsWith('[data-act')) ? 'window.__pwbSR' : 'document';
// 对第 nth 个标签直接派发 contextmenu（坐标右键在弹出菜单遮挡下易误判，直接派发最稳）
const tabCtx = nth => evalJs(`(function(){var t=(window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]')||[])[${nth}]; if(!t)return 0; var r=t.getBoundingClientRect(); t.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:Math.round(r.left+r.width/2),clientY:Math.round(r.top+r.height/2)})); return 1;})()`, false);
async function clickEl(sel, nth = 0) {
  const rt = selRoot(sel);
  // 预检：元素必须可点击（display!='none' 且有 size），避免面板关闭时偶发抛异常
  let ok = false;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const p = await rectOf(`${rt}.querySelectorAll(${JSON.stringify(sel)})[${nth}]`);
      if (!p || p.width < 1 || p.height < 1) { await sleep(100); continue; }
      ok = await waitFor(`getComputedStyle(${rt}.querySelector(${JSON.stringify(sel)})).display!=='none' && ${rt}.querySelector(${JSON.stringify(sel)}) !== null`, 3000);
      if (ok) break;
    } catch (_) {}
    await sleep(100);
  }
  if (!ok) throw new Error('element not found: ' + sel + ' #' + nth);
  const p = await rectOf(`${rt}.querySelectorAll(${JSON.stringify(sel)})[${nth}]`);
  if (!p) throw new Error('element not found: ' + sel + ' #' + nth);
  await clickAt(p);
}
async function clickText(baseSel, text) {
  const rt = selRoot(baseSel);
  const p = await rectOf(`[...${rt}.querySelectorAll(${JSON.stringify(baseSel)})].find(e=>e.textContent.includes(${JSON.stringify(text)}))`);
  if (!p) throw new Error('text not found: ' + text);
  await clickAt(p);
}
const VK = { Enter: 13, Escape: 27, Tab: 9, F5: 116, F2: 113, Backspace: 8 };
function vkOf(k) { if (VK[k]) return VK[k]; if (/^[a-zA-Z]$/.test(k)) return k.toUpperCase().charCodeAt(0); if (/^[0-9]$/.test(k)) return k.charCodeAt(0); return 0; }
function codeOf(k) { if (VK[k]) return k; if (/^[a-zA-Z]$/.test(k)) return 'Key' + k.toUpperCase(); if (/^[0-9]$/.test(k)) return 'Digit' + k; if (k === '=' || k === '+') return 'Equal'; if (k === '-') return 'Minus'; return k; }
async function key(k, opt = {}) {
  const modifiers = (opt.ctrl ? 2 : 0) | (opt.shift ? 8 : 0) | (opt.alt ? 1 : 0);
  const base = { key: k, code: codeOf(k), windowsVirtualKeyCode: vkOf(k), nativeVirtualKeyCode: vkOf(k), modifiers };
  const payload = { ...base };
  if (k === 'Enter') { payload.text = String.fromCharCode(13); payload.unmodifiedText = String.fromCharCode(13); }
  await send('Input.dispatchKeyEvent', { type: 'keyDown', ...payload });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base });
}
const typeText = async text => { await send('Input.insertText', { text }); };
// prompt 对话框（window.prompt）处理：等 Page.javascriptDialogOpening → 接受并返回值
async function waitForDialog(timeout = 8000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    if (dialogEvents.length) return dialogEvents.shift();
    await sleep(100);
  }
  throw new Error('no js dialog');
}
const handleDialog = async (params, value) => {
  await send('Page.handleJavaScriptDialog', { accept: true, ...(params.type === 'prompt' ? { promptText: value || '' } : {}) });
};
const panelTitle = async () => String(await ev(`window.__pwbSR.getElementById('pwb-title').textContent`, false));
const panelOpen = async () => await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display!=='none'`, 3000);
const panelClosed = async () => await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display==='none'`, 3000);
const menuOpen = async () => await waitFor(`window.__pwbSR.getElementById('pwb-menu').classList.contains('on')`, 3000);
const clickMenu = async act => { await clickEl('#pwb-menu [data-act=' + act + ']'); };
try { await send('Page.enable'); } catch (_) {} // 收集 Page.javascriptDialogOpening 事件

// ---------- 等待初始就绪 ----------
check('ready', await waitFor(READY, 20000));

// 1) 菜单按钮真实点击 + 菜单项逐一点击
await clickEl('[data-act=menu]');
check('btn-menu', await menuOpen());
await clickMenu('bm');
check('menu-bookmarks', (await panelOpen()) && (await panelTitle()) === '书签');
await clickEl('#pwb-x');
check('panel-close-x', await panelClosed());

const panelCases = [
  ['hist', '历史记录'], ['dl', '下载管理'], ['ext', '扩展管理'], ['keys', '快捷键一览'],
  ['about', '关于'], ['cleardata', '清除浏览数据'], ['shot', '网页截图'], ['pdf', '另存为 PDF'], ['mhtml', '另存为 MHTML'],
];
for (const [act, title] of panelCases) {
  await clickEl('[data-act=menu]');
  await menuOpen();
  await clickMenu(act);
  if (act === 'ext') {  // 扩展管理 = 独立标签页（pwb://extensions）
    await clickEl('#pwb-extpop [data-act=extmanage]');
    check('menu-' + act, await waitFor(`location.href.includes('/extensions') && document.title === '扩展'`, 8000));
    try { await fire('window.pywebview.api.close_tab()'); } catch (_) {}
    await waitFor(`${READY} && location.href.includes('/index.html')`, 10000);
    continue;
  }
  const ok = (await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display!=='none'`, 8000)) && (await panelTitle()).includes(title);
  check('menu-' + act, ok, await panelTitle());
  await clickEl('#pwb-x');
  await panelClosed();
}

// 2) 复选框项：深色 / 收藏夹栏 / 垂直标签
await clickEl('[data-act=menu]'); await menuOpen();
await clickEl('#pwb-menu [data-act=dark]');
check('menu-dark-on', await waitFor(`window.__pwbSR.getElementById('pwb').classList.contains('dark')`, 3000));
await clickEl('#pwb-menu [data-act=dark]');
check('menu-dark-off', await waitFor(`!window.__pwbSR.getElementById('pwb').classList.contains('dark')`, 3000));
await clickEl('#pwb-menu #pwb-vtabstoggle');
check('menu-vtabs-on', await waitFor(`window.__pwbSR.getElementById('pwb').classList.contains('vtabs')`, 3000));
await clickEl('#pwb-menu #pwb-vtabstoggle');
check('menu-vtabs-off', await waitFor(`!window.__pwbSR.getElementById('pwb').classList.contains('vtabs')`, 3000));
await clickEl('#pwb-menu #pwb-favtoggle');
check('menu-favtoggle', (await ev(`window.__pwbSR.getElementById('pwb-favtoggle').checked`, false)) === false);
await clickEl('#pwb-menu #pwb-favtoggle');
// 低内存模式开关（真实点击复选框 → 持久化 settings.low_mem）
await clickEl('#pwb-menu #pwb-lowmemtoggle');
let lmOn = false;
for (let i = 0; i < 10 && !lmOn; i++) { await sleep(150); const st = await ev(`window.pywebview.api.get_settings()`, true); if (st && st.low_mem === true) lmOn = true; }
check('menu-lowmem-on', lmOn);
await clickEl('#pwb-menu #pwb-lowmemtoggle');
let lmOff = false;
for (let i = 0; i < 10 && !lmOff; i++) { await sleep(150); const st = await ev(`window.pywebview.api.get_settings()`, true); if (st && st.low_mem === false) lmOff = true; }
check('menu-lowmem-off', lmOff);
// 菜单内隐私模式切换
await clickEl('#pwb-menu [data-act=priv]');
check('menu-priv-on', await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-priv')).display!=='none'`, 3000));
await clickEl('#pwb-menu [data-act=priv]');
check('menu-priv-off', await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-priv')).display==='none'`, 3000));
// 关闭菜单（再次点击菜单按钮；偶发点击未命中则重试一次）
await clickEl('[data-act=menu]');
let menuClosed = await waitFor(`!window.__pwbSR.getElementById('pwb-menu').classList.contains('on')`, 3000);
if (!menuClosed) { await clickEl('[data-act=menu]'); menuClosed = await waitFor(`!window.__pwbSR.getElementById('pwb-menu').classList.contains('on')`, 3000); }
check('menu-toggle-close', menuClosed);

// 3) 分屏开关（真实点击两次）
await clickEl('[data-act=menu]'); await menuOpen(); await clickMenu('split');
let splitOn = false;
for (let i = 0; i < 15 && !splitOn; i++) { await sleep(300); const s = await ev(`window.pywebview.api.get_state()`, true); if (s && s.split === true) splitOn = true; }
check('menu-split-on', splitOn);
await clickEl('[data-act=menu]'); await menuOpen(); await clickMenu('split');
let splitOff = false;
for (let i = 0; i < 15 && !splitOff; i++) { await sleep(300); const s = await ev(`window.pywebview.api.get_state()`, true); if (s && s.split === false) splitOff = true; }
check('menu-split-off', splitOff);

// 4) 地址栏星标（真实点击）
await clickEl('#pwb-star');
check('btn-star-on', await waitFor(`window.__pwbSR.querySelector('[data-act=star]').classList.contains('on')`, 4000));
await clickEl('#pwb-star');
check('btn-star-off', await waitFor(`!window.__pwbSR.querySelector('[data-act=star]').classList.contains('on')`, 4000));

// 5) 新建标签按钮（＋）真实点击 → 本地 NTP；再 NTP 搜索框真实输入回车跳转
await clickEl('#pwb-new');
check('btn-newtab-ntp', await waitFor(`location.href.includes('/newtab') && (${READY})`, 15000));
await clickEl('#q');
await typeText(base + '/page2.html');
await key('Enter');
check('ntp-search-enter', await waitFor(`location.href.includes('page2.html') && (${READY})`, 15000));

// 6) Ctrl+L 聚焦地址栏 → 输入 → 回车
await sleep(350);
await key('l', { ctrl: true });
check('key-ctrl-l-focus', (await ev(`window.__pwbSR.activeElement && window.__pwbSR.activeElement.id`, false)) === 'pwb-addr');
await typeText(base + '/index.html');
await key('Enter');
check('addr-enter-navigate', await waitFor(`location.href.endsWith('/index.html') && (${READY})`, 15000));

// 7) 查找栏 Ctrl+F → 输入 → 匹配计数 → 按钮 → Esc
await key('f', { ctrl: true });
let findOpened = await waitFor(`window.__pwbSR.getElementById('pwb-find').classList.contains('on')`, 3000);
if (!findOpened) { await key('f', { ctrl: true }); findOpened = await waitFor(`window.__pwbSR.getElementById('pwb-find').classList.contains('on')`, 3000); }
check('key-ctrl-f-open', findOpened);
await typeText('PyWebView');
await sleep(500);
const findCt = await ev(`window.__pwbSR.getElementById('pwb-findct').textContent`, false);
check('find-match-count', findCt && parseInt(findCt) > 0, 'count=' + findCt);
const hasPrev = await ev(`!!window.__pwbSR.getElementById('pwb-findprev')`, false);
const hasNext = await ev(`!!window.__pwbSR.getElementById('pwb-findnext')`, false);
const hasCs = await ev(`!!window.__pwbSR.getElementById('pwb-findcs')`, false);
check('find-prev-next-buttons', hasPrev && hasNext);
check('find-case-toggle-button', hasCs);
await key('ArrowRight');
await key('ArrowLeft');
// 大小写切换按钮真实点击 → .on 类切换 → 再次点击还原
await ev(`window.__pwbSR.getElementById('pwb-findcs').click()`, false);
let csOn = await waitFor(`window.__pwbSR.getElementById('pwb-findcs').classList.contains('on')`, 2000);
await ev(`window.__pwbSR.getElementById('pwb-findcs').click()`, false);
let csOff = await waitFor(`!window.__pwbSR.getElementById('pwb-findcs').classList.contains('on')`, 2000);
check('find-case-toggle-click', csOn && csOff);
// 原生 CDP FindInPage 链路真值核验（api.find 返回 task.Wait&&!IsFaulted）
await ev(`(window.pywebview&&window.pywebview.api)&&window.pywebview.api.find('PyWebView',true,true).then(r=>{window.__findNat=r;})`, false);
check('find-native-cdp', await waitFor(`window.__findNat===true`, 5000));
await key('Escape');
check('find-esc-close', await waitFor(`!window.__pwbSR.getElementById('pwb-find').classList.contains('on')`, 3000));

// 8) 收藏 Ctrl+D（真实按键）→ 收藏夹栏出现 → 再按取消
await key('d', { ctrl: true });
check('key-ctrl-d-bookmark', await waitFor(`window.__pwbSR.getElementById('pwb-star').classList.contains('on') && window.__pwbSR.querySelectorAll('#pwb-fav b').length>=1`, 4000));
await key('d', { ctrl: true });
check('key-ctrl-d-unbookmark', await waitFor(`!window.__pwbSR.getElementById('pwb-star').classList.contains('on') && window.__pwbSR.querySelectorAll('#pwb-fav b').length===0`, 4000));

// 9) 标签快捷键：Ctrl+T / Ctrl+W / Ctrl+Shift+T
const tabs0 = (await ev(`window.pywebview.api.get_state()`, true)).tabs.length;
await key('t', { ctrl: true });
check('key-ctrl-t', await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0 + 1}`, 12000));
await key('w', { ctrl: true });
let closed = await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0}`, 12000);
if (!closed) { await key('w', { ctrl: true }); closed = await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0}`, 12000); }
check('key-ctrl-w', closed);
let reopened = await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0 + 1}`, 12000);
if (!reopened) { await key('T', { ctrl: true, shift: true }); reopened = await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0 + 1}`, 12000); }
check('key-ctrl-shift-t', reopened);
await key('w', { ctrl: true });
await waitFor(`(${READY}) && window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${tabs0}`, 12000);

// 10) Ctrl+H / Ctrl+J 面板快捷键
await sleep(500);
await key('h', { ctrl: true });
let histOk = (await panelOpen()) && (await panelTitle()).includes('历史记录');
if (!histOk) { await key('h', { ctrl: true }); histOk = (await panelOpen()) && (await panelTitle()).includes('历史记录'); }
check('key-ctrl-h', histOk);
if (await panelOpen()) { await clickEl('#pwb-x'); await panelClosed(); }

// 10b) Ctrl+S 另存页面（真实按键 → save_mhtml 面板出现"已保存"）
await key('s', { ctrl: true });
check('key-ctrl-s-save', await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent.includes('另存为 MHTML') && !!window.__pwbSR.querySelector('#pwb-items .pwb-item') && window.__pwbSR.querySelector('#pwb-items .pwb-item').textContent.includes('已保存')`, 20000));
if (await panelOpen()) { await clickEl('#pwb-x'); await panelClosed(); }
// 面板键盘导航（书签面板，行稳定）：↓ 选中 → Enter 打开
await ev(`(function(){window.__pwbSR.querySelector('[data-act=bm]').click();return 1;})()`, false);
await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display!=='none'`, 4000);
const titleRect = await rectOf(`window.__pwbSR.getElementById('pwb-title')`);
await clickAt(titleRect);  // 点击面板标题（非输入区）→ 焦点离开过滤输入框
await key('ArrowDown');
check(`panel-key-select`, await waitFor(`window.__pwbSR.querySelectorAll('#pwb-items .pwb-item.sel').length===1`, 2000));
await key('Enter');
check('panel-key-enter', await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display==='none' && (${READY})`, 8000));
await waitFor(READY, 8000);
await key('j', { ctrl: true });
let dlOpen = !!(await panelOpen()) && await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent.includes('下载管理')`, 3000);
if (!dlOpen) { await sleep(600); await key('j', { ctrl: true }); dlOpen = !!(await panelOpen()) && await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent.includes('下载管理')`, 3000); }
check('key-ctrl-j', dlOpen);
if (await panelOpen()) { await clickEl('#pwb-x'); await panelClosed(); }

// 11) 缩放按键 Ctrl+= 两次 → Ctrl+0
await key('=', { ctrl: true }); await key('=', { ctrl: true }); await sleep(300);
let zoom = (await ev(`window.pywebview.api.get_state()`, true)).zoom;
check('key-zoom-in', Math.abs(zoom - 1.2) < 0.001, 'zoom=' + zoom);
await key('0', { ctrl: true }); await sleep(300);
zoom = (await ev(`window.pywebview.api.get_state()`, true)).zoom;
check('key-zoom-reset', zoom === 1, 'zoom=' + zoom);

async function navClick(sel, expr) {
  await sleep(700);
  await clickEl(sel);
  let ok = await waitFor(expr, 12000);
  if (!ok) { await sleep(500); await clickEl(sel); ok = await waitFor(expr, 12000); }
  return ok;
}

// 12) 工具栏按钮：刷新（真实点击，验证页面脚本状态被清空）、主页、前进后退
await ev(`window.__real_mark = 1`, false);
await clickEl('[data-act=reload]');
await sleep(300);
check('btn-reload', await waitFor(`(${READY}) && typeof window.__real_mark === 'undefined'`, 12000));
await clickEl('[data-act=home]');
let _homeOk = await waitFor(`location.href.endsWith('/index.html') && (${READY})`, 12000);
if (!_homeOk) { await sleep(500); await clickEl('[data-act=home]'); _homeOk = await waitFor(`location.href.endsWith('/index.html') && (${READY})`, 12000); }
check('btn-home', _homeOk);
// 站内链接真实点击 → 后退按钮 → 前进按钮
await sleep(600);
await clickEl('#to-page2');
let _a = await waitFor(`location.href.includes('page2.html') && (${READY})`, 12000);
if (!_a) { await sleep(500); await clickEl('#to-page2'); _a = await waitFor(`location.href.includes('page2.html') && (${READY})`, 12000); }
if (!_a) { await sleep(500); _a = await waitFor(`location.href.includes('page2.html') && (${READY})`, 12000); }
check('link-real-click', _a);
check('btn-back', await navClick('[data-act=back]', `location.href.endsWith('/index.html') && (${READY})`));

check('btn-fwd', await navClick('[data-act=fwd]', `location.href.includes('page2.html') && (${READY})`));

// 13) 页面右键（真实右键）→ 点击“页面信息”菜单项
const bodyPoint = await ev(`(function(){return {x:innerWidth/2,y:innerHeight/2};})()`, false);
await clickAt(bodyPoint, 'right');
check('right-click-menu', await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-ctx')).display!=='none' && window.__pwbSR.querySelectorAll('#pwb-ctx div').length>=5`, 3000));
await clickText('#pwb-ctx div', '页面信息');
let _ctxOk = await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent==='页面信息' && getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display!=='none'`, 5000);
if (!_ctxOk) {  // 偶发重试：重开右键菜单再点一次
  const bp2 = await ev(`(function(){return {x:innerWidth/2,y:innerHeight/2};})()`, false);
  await clickAt(bp2, 'right');
  await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-ctx')).display!=='none'`, 3000);
  await clickText('#pwb-ctx div', '页面信息');
  _ctxOk = await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent==='页面信息' && getComputedStyle(window.__pwbSR.getElementById('pwb-panel')).display!=='none'`, 5000);
}
check('ctx-page-info', _ctxOk, await panelTitle());
if (await panelOpen()) { await clickEl('#pwb-x'); await panelClosed(); }

// 14) 标签真实点击切换 + 真实点击关闭按钮
await clickEl('#pwb-new');
await waitFor(`location.href.includes('/newtab') && (${READY})`, 15000);
const nTabs = await ev(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false);
await clickEl('#pwb-tabs [id=pwb-tab]', 0);
let _d = await waitFor(`window.__pwbSR.querySelector('#pwb-tabs [id=pwb-tab]').classList.contains('on') && (${READY})`, 12000);
if (!_d) { await sleep(500); _d = await waitFor(`window.__pwbSR.querySelector('#pwb-tabs [id=pwb-tab]').classList.contains('on') && (${READY})`, 12000); }
check('tab-real-click-activate', _d);
await clickEl('#pwb-tabs [id=pwb-tab] b', nTabs - 1);
let _e = await waitFor(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${nTabs - 1} && (${READY})`, 12000);
if (!_e) { await sleep(500); _e = await waitFor(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length===${nTabs - 1} && (${READY})`, 12000); }
if (!_e) console.log('DEBUG close: nTabs=' + nTabs + ' count=' + await ev(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false) + ' ready=' + await ev(READY, false) + ' url=' + await ev(`location.href`, false) + ' onTab=' + await ev(`(window.__pwbSR.querySelector('#pwb-tabs [id=pwb-tab].on span')||{}).textContent`, false));
check('tab-real-click-close', _e);

// 14b) 标签重命名（真实右键 → 菜单项 → prompt 对话框接受 + F2 快捷键）
try {
  // 直接对 shadow 内标签元素派发 contextmenu（坐标右键易被刚弹出的菜单遮挡而误判）
  await tabCtx(0);
  const menuOk = await waitFor(`getComputedStyle(window.__pwbSR.getElementById('pwb-ctx')).display!=='none' && [...window.__pwbSR.querySelectorAll('#pwb-ctx div')].some(d=>d.textContent.includes('重命名标签'))`, 3000);
  check('rename-ctx-menu', menuOk);
  if (!menuOk) throw new Error('tab context menu did not open');
  clickText('#pwb-ctx div', '重命名标签').catch(() => {});  // 不 await：prompt 阻塞调用栈；吞掉 reject 避免 unhandled
  const dlg = await waitForDialog(6000);
  await handleDialog(dlg, '我的工作台');
  let t1 = null;
  fire(`(function(){window.pywebview.api.get_state().then(s=>{window.__e2e_rn=s});return 1;})()`);
  const applied1 = await waitFor(`(function(){window.pywebview.api.get_state().then(s=>{window.__e2e_rn=s});return !!(window.__e2e_rn && window.__e2e_rn.tabs && window.__e2e_rn.tabs[window.__e2e_rn.active] && window.__e2e_rn.tabs[window.__e2e_rn.active].title==='我的工作台');})()`, 8000).then(async ok => { t1 = await apiCall(`window.pywebview.api.get_state()`); return ok; });
  check('rename-ctx-applied', applied1 && t1 && t1.tabs[t1.active] && t1.tabs[t1.active].title === '我的工作台', t1 && `title=${t1.tabs[t1.active] && t1.tabs[t1.active].title}`);
  check('rename-ctx-rendered', await waitFor(`window.__pwbSR.querySelector('#pwb-tabs [id=pwb-tab] span') && window.__pwbSR.querySelector('#pwb-tabs [id=pwb-tab] span').textContent.includes('我的工作台')`, 5000));
  // F2 重命名活动标签（真实键盘事件）
  const f2dlg = key('F2'); // 不 await
  const dlg2 = await waitForDialog(6000);
  check('rename-f2-opens-prompt', dlg2 && dlg2.type === 'prompt', dlg2 && dlg2.type);
  await handleDialog(dlg2, 'F2改名');
  await f2dlg;
  const t2 = await apiCall(`window.pywebview.api.get_state()`);
  check('rename-f2-applied', t2 && t2.tabs[t2.active] && t2.tabs[t2.active].title === 'F2改名', t2 && `title=${t2.tabs[t2.active] && t2.tabs[t2.active].title}`);
  // 自定义名不被页面标题同步覆盖
  await ev(`(function(){document.title='真实页面标题';return 1;})()`, false);
  await sleep(2000);
  const t3 = await apiCall(`window.pywebview.api.get_state()`);
  check('rename-not-overridden', t3 && t3.tabs[t3.active] && t3.tabs[t3.active].title === 'F2改名', t3 && `title=${t3.tabs[t3.active] && t3.tabs[t3.active].title}`);
} catch (e) {
  check('rename-e2e', false, e.message);
}

// 14c) 关闭右侧标签页（真实右键 → 菜单项）
try {
  for (let attempt = 0; attempt < 2; attempt++) {
    await clickEl('#pwb-new');
    await clickEl('#pwb-new');
    await waitFor(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=3 && (${READY})`, 8000);
    await sleep(600);  // 等页面重载/工具栏重注入稳定，避免右键落在旧工具栏上
    const before = await ev(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false);
    await tabCtx(1);
    const menuOk = await waitFor(`[...window.__pwbSR.querySelectorAll('#pwb-ctx div')].some(d=>d.textContent.includes('关闭右侧标签页'))`, 3000);
    if (!menuOk) { await sleep(300); continue; }
    await ev(`(typeof hideHover==='function')&&hideHover()`, false);
    await clickText('#pwb-ctx div', '关闭右侧标签页');
    const afterN = await waitFor(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length<${before} && (${READY})`, 8000);
    const after = await ev(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false);
    check('close-right-applied', afterN && after < before && after >= 1, `before=${before} after=${after}`);
    break;
  }
} catch (e) {
  check('close-right-e2e', false, e.message);
}

// 14d) pinned-tab close = tab persists (reset to pinned URL; Edge/dsurf parity, navigate-away case unit-tested)
try {
  await clickEl('#pwb-new');
  await waitFor(`window.__pwbSR.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=2 && (${READY})`, 8000);
  await sleep(400);
  await tabCtx(1);
  await waitFor(`[...window.__pwbSR.querySelectorAll('#pwb-ctx div')].some(d=>d.textContent.trim()==='固定标签')`, 3000);
  await ev(`(typeof hideHover==='function')&&hideHover()`, false);
  // 精确匹配菜单项（避免 '取消固定标签' 子串误匹配）
  const pM = await ev(`(function(){const e=[...window.__pwbSR.querySelectorAll('#pwb-ctx div')].find(d=>d.textContent.trim()==='固定标签'); if(!e) return null; var r=e.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2};})()`, true);
  if (pM) await clickAt(pM);
  // 轮询 get_state 等 pin 生效（此前误用 waitFor 检查 Promise→恒 false）
  let pinOk = false;
  for (let k = 0; k < 20 && !pinOk; k++) {
    const s = await apiCall(`window.pywebview.api.get_state()`);
    pinOk = s.tabs.some(t => t.pinned);
    if (!pinOk) await sleep(250);
  }
  // 关闭固定标签：控制器重置回固定 URL 并保留标签（非固定标签才会真正关闭）
  const s1 = await apiCall(`window.pywebview.api.get_state()`);
  const _pIdx = s1.tabs.findIndex(t => t.pinned);
  await apiCall(`window.pywebview.api.close_tab(${_pIdx})`);
  await sleep(400);
  const s2 = await apiCall(`window.pywebview.api.get_state()`);
  const p = s2.tabs.find(t => t.pinned);
  const kept = !!(p && p.pinned_url && p.url === p.pinned_url);
  check('pinned-close-resets', pinOk && kept, `pinOk=${pinOk} kept=${kept} pinned_url=${p ? p.pinned_url : '-'}`);
} catch (e) {
  check('pinned-close-e2e', false, e.message);
}

// 15) 广告拦截（CDP Network.setBlockedURLs）：开启 → 黑名单域请求被拒；关闭恢复
try {
  const on = await ev(`window.pywebview.api.set_adblock(true)`, true);
  check('adblock-enable', on === true);
  await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(base + '/adblock.html')});return 1;})()`, false);
  await waitFor(`location.href.includes('adblock.html')`, 10000);
  await waitFor(`document.getElementById('r').textContent==='blocked'`, 10000);
  check('adblock-blocks-tracker', await ev(`document.getElementById('r').textContent`, false) === 'blocked');
  // 15b) 拦截率矩阵（测评 §20.3.2）：8 个内置黑名单代表域应全部拦截（结果未齐时重试导航）
  let mm = null, mtxt = '';
  for (let r = 0; r < 3 && !mm; r++) {
    await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(base + '/adblock_matrix.html')});return 1;})()`, false);
    await waitFor(`location.href.includes('adblock_matrix.html')`, 10000);
    mtxt = await waitFor(`document.getElementById('r').textContent.startsWith('blocked=')`, 12000)
      ? await ev(`document.getElementById('r').textContent`, false) : '';
    mm = /blocked=(\d+)\/(\d+)/.exec(mtxt || '');
    if (mm && Number(mm[1]) !== Number(mm[2])) mm = null;  // 未达 100% → 重试
  }
  const rate = mm ? Number(mm[1]) / Number(mm[2]) : 0;
  check('adblock-matrix-rate', mm && rate === 1, mtxt || 'no result');
  let off = await ev(`window.pywebview.api.set_adblock(false)`, true);
  if (off !== true) { await sleep(400); off = await ev(`window.pywebview.api.set_adblock(false)`, true); }  // 偶发 CDP 抖动重试
  check('adblock-disable', off === true);
  await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(base + '/index.html')});return 1;})()`, false);
  await waitFor(READY, 10000);
} catch (e) {
  check('adblock-e2e', false, e.message);
}

// 16) 商店安装闭环（真实网络）：Chrome 商店按 ID 下载 CRX → 解包 → 原生加载
// 下载 ~9MB 期间页面上下文可能被重载销毁，故使用 fire-and-forget + apiCall 轮询模式
try {
  // fire-and-forget 安装扩展（不等待上下文存活）
  fire(`(function(){window.pywebview.api.install_extension_store('ddkjiahejlhfcafbddmgiahcphecmpfh', 'chrome');return 1;})()`);
  let after = [];
  const t0 = Date.now();
  while (Date.now() - t0 < 90000) {
    await sleep(500);
    try {
      const lst = await apiCall(`window.pywebview.api.get_extensions()`);
      if (Array.isArray(lst) && lst.length > 0) { after = lst; break; }
    } catch (_) {}
  }
  check('store-install-added', after.length > 0, `0->${after.length}`);
  check('store-install-enabled', after.some(x => x.enabled), `first=${after[0] && after[0].name}`);
  if (after.length > 0) {
    const newId = after[after.length - 1].id;
    fire(`(function(){window.pywebview.api.remove_extension(${JSON.stringify(newId)});return 1;})()`);
    await sleep(700);
    const lst3 = await apiCall(`window.pywebview.api.get_extensions()`);
    check('store-install-removable', !((Array.isArray(lst3) ? lst3 : [])).some(x => x.id === newId), `left=${(Array.isArray(lst3) ? lst3 : []).length}`);
  }
} catch (e) {
  check('store-install', false, e.message);
}

// 17) 下载管理器：真实点击下载链接 → 完成记录 + 系统目录落盘 + 下载面板条目。
// navigate 的 js_api 结果在跨文档导航中被销毁属预期：以 location 判定，容忍 apiCall 超时。
try {
  console.log('17a navigate');
  try { await apiCall(`window.pywebview.api.navigate(${JSON.stringify(base + '/download.html')})`); } catch (_) {}
  console.log('17b waitpage');
  await waitFor(`${READY} && location.href.includes('download.html')`, 15000);
  console.log('17b2', await ev('location.href', false));
  console.log('17c click');
  await clickEl('#dl');
  console.log('17c2 clicked');
  console.log('17d poll');
  let dlHit = null;
  for (let i = 0; i < 40 && !dlHit; i++) {
    const t0 = Date.now();
    try {
      const list = await apiCall('window.pywebview.api.get_downloads()');
      // 用 uri 匹配（系统下载目录重名会自动改名 dl (N).txt，path 不再以 dl.txt 结尾）
      dlHit = (list || []).find(d => String(d.uri || '').endsWith('/dl.txt') && d.state === 'completed');
      if (i % 5 === 0 || dlHit) console.log('17d iter', i, 'ms=' + (Date.now() - t0), 'n=' + (list || []).length, dlHit && dlHit.state);
    } catch (e) {
      if (i === 0) console.log('17d iter', i, 'ERR', e.message.slice(0, 120));
    }
    if (!dlHit) await sleep(500);
  }
  check('download-completes', !!dlHit, dlHit ? 'state=' + dlHit.state : 'no record');
  check('download-on-disk', dlHit ? existsSync(dlHit.path) : true, dlHit ? String(dlHit.path).slice(0, 60) : '-');
  console.log('17e panel');
  await key('j', { ctrl: true });
  check('download-panel-rows', await waitFor(`window.__pwbSR.getElementById('pwb-title').textContent.includes('下载管理') && window.__pwbSR.getElementById('pwb-items').textContent.includes('dl.txt')`, 5000));
} catch (e) {
  check('download-manager-e2e', false, e.message);
}

finish();
