// 评测探针（CDP）：引擎/域能力、注入 UI 无障碍、隐私行为、虚拟标签内存负载
// 用法: node tools/eval.mjs <port> <pageUrl>
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const port = Number(process.argv[2]);
const pageUrl = process.argv[3];
const mode = process.argv[4] || 'audit';
const base = pageUrl.replace(/\/index\.html$/, '');

const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = list.find(t => t.type === 'page');
if (!page) { console.log('EVAL {"error":"no page target"}'); process.exit(1); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0; const pend = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
const send = (method, params = {}, ms = 10000) => new Promise((res, rej) => {
  const i = ++id;
  const timer = setTimeout(() => { pend.delete(i); rej(new Error('CDP timeout: ' + method)); }, ms);
  pend.set(i, m => { clearTimeout(timer); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const ev = async (x, ap = false) => { const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: ap }); return r && r.result ? r.result.value : null; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const READY = `(function(){var a=window.pywebview&&window.pywebview.api;return !!(document.getElementById('pwb')&&a&&typeof a.get_state==='function'&&document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=1);})()`;
async function waitFor(expr, timeout = 15000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    try { if (await ev(expr, false) === true) return true; } catch (_) {}
    await sleep(50);
  }
  return false;
}
async function apiCall(callExpr, timeout = 5000) {
  await ev(`(function(){window.__ev_val=undefined;window.__ev_err=null;
    try{Promise.resolve(${callExpr}).then(v=>{window.__ev_val=v}).catch(e=>{window.__ev_err=String(e)});}
    catch(e){window.__ev_err=String(e)}return 1;})()`, false);
  const t0 = Date.now();
  let wait = 5;  // 首查立即，未中再指数退避（原 sleep(100) 把 ~2ms 的往返虚增到 ~110ms）
  while (Date.now() - t0 < timeout) {
    const raw = await ev(`(function(){return JSON.stringify({v:window.__ev_val===undefined?null:window.__ev_val,e:window.__ev_err})})()`, false);
    const o = JSON.parse(raw);
    if (o.e) throw new Error(o.e);
    if (o.v !== null) return o.v;
    await sleep(wait);
    wait = Math.min(wait * 2, 100);
  }
  throw new Error('apiCall timeout');
}

const out = {};
await waitFor(READY, 20000);

if (mode === 'tabs') {
  const count = Number(process.argv[5] || 20);
  for (let i = 0; i < count; i++) {
    await ev(`(function(){window.pywebview.api.new_tab(${JSON.stringify(base + '/index.html?tab=' + i)});return 1;})()`);
    await sleep(120);
  }
  await sleep(800);
  await waitFor(`document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=${count + 1}`, 10000);
  const want = String(count + 1);
  for (let w = 0; w < 3; w++) {
    try {
      const ok = await (async () => (await window.pywebview.api.get_state()).tabs.length >= Number(want))();
      if (ok) break;
    } catch (e) {}
    await sleep(500);
  }
  await waitFor(`(function(){try{return window.pywebview.api.get_state().tabs.length>=${want};}catch(e){return false;}})()`, 12000);
  out.tabs_after = await ev(`document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false);
  out.tab_scroll = await ev(`(function(){var t=document.querySelector('#pwb-tabs');if(!t)return {overflow:false};return {overflow:t.scrollWidth>t.clientWidth+2};})()`, false);
  await waitFor(READY, 8000);
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

if (mode === 'command') {
  // 11) 命令栏真实键盘链路：Ctrl+K 打开 → 输入过滤 → ↓ 选择 → Enter 执行
  const key = (type, keyName, code, vk, modifiers = 0) =>
    send('Input.dispatchKeyEvent', { type, key: keyName, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk, modifiers });
  try {
    await waitFor(READY, 15000);
    const st0 = await ev(`window.pywebview.api.get_state()`, true);
    const urls = [`${base}/index.html?cmd=a`, `${base}/index.html?cmd=a`, `${base}/index.html?cmd=b`];
    for (let i = 0; i < urls.length; i++) {
      await ev(`(function(){window.pywebview.api.new_tab(${JSON.stringify(urls[i])});return 1;})()`, false);
      await waitFor(`document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length>=${st0.tabs.length + i + 1}`, 10000);
    }
    await sleep(500);
    await ev(`(async function(){window.__pwb_sync(await window.pywebview.api.get_state());return 1;})()`, true);
    await key('rawKeyDown', 'k', 'KeyK', 75, 2);
    await key('keyUp', 'k', 'KeyK', 75, 2);
    await waitFor(`document.getElementById('pwb-panel').style.display==='block'&&document.getElementById('pwb-title').textContent.startsWith('命令栏')`, 8000);
    out.command_opened = await ev(`(function(){var p=document.getElementById('pwb-panel');var t=document.getElementById('pwb-title');return !!(p&&p.style.display==='block'&&t&&t.textContent.indexOf('命令栏')===0);})()`, false);
    await send('Input.insertText', { text: 'cmd=a' });
    await sleep(300);
    await ev(`(function(){var f=document.getElementById('pwb-filter');if(f)f.dispatchEvent(new Event('input',{bubbles:true}));return 1;})()`, false);
    await sleep(500);
    out.command_rows = await ev(`(function(){return Array.prototype.filter.call(document.querySelectorAll('#pwb-panel .pwb-row'),function(r){return r.textContent.indexOf('cmd=a')>=0;}).length;})()`, false);
    await sleep(200);
    await key('rawKeyDown', 'ArrowDown', 'ArrowDown', 40);
    await key('keyUp', 'ArrowDown', 'ArrowDown', 40);
    await sleep(150);
    await key('rawKeyDown', 'ArrowDown', 'ArrowDown', 40);
    await key('keyUp', 'ArrowDown', 'ArrowDown', 40);
    await sleep(300);
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(fileURLToPath(new URL('../docs/images/61-command-bar.png', import.meta.url)), Buffer.from(shot.data, 'base64'));
    await key('rawKeyDown', 'Enter', 'Enter', 13);
    await key('keyUp', 'Enter', 'Enter', 13);
    await sleep(1000);
    const st1 = await apiCall('window.pywebview.api.get_state()');
    out.command_active = st1.active;
    out.command_url = st1.url;
    out.command_ok = out.command_opened === true && out.command_rows >= 2
      && st1.active === st0.tabs.length + 1 && /cmd=a$/.test(st1.url || '');
  } catch (e) {
    out.command_ok = false;
    out.command_err = e.message;
  }
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

if (mode === 'pinmute') {
  // 12) 标签固定/静音：状态持久化 + 注入 UI 图标 + 截图
  try {
    await waitFor(READY, 15000);
    const st0 = await apiCall('window.pywebview.api.get_state()');
    await apiCall('window.pywebview.api.set_tab_pinned(0, true)');
    await apiCall('window.pywebview.api.set_tab_muted(0, true)');
    await ev(`(async function(){window.__pwb_sync(await window.pywebview.api.get_state());return 1;})()`, true);
    await sleep(300);
    const st1 = await apiCall('window.pywebview.api.get_state()');
    const dom = await ev(`(function(){var a=document.querySelector('#pwb-tabs [id=pwb-tab]');return !!(a&&a.textContent.indexOf('📌')>=0&&a.textContent.indexOf('🔇')>=0);})()`, false);
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(fileURLToPath(new URL('../docs/images/62-tab-pin-mute.png', import.meta.url)), Buffer.from(shot.data, 'base64'));
    out.pinmute_ok = st1.tabs[0].pinned === true && st1.tabs[0].muted === true && dom === true;
  } catch (e) {
    out.pinmute_ok = false;
    out.pinmute_err = e.message;
  }
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

if (mode === 'duplicate') {
  // 13) 复制标签页：追加副本、激活副本、UI 同步 + 截图
  try {
    await waitFor(READY, 15000);
    const st0 = await apiCall('window.pywebview.api.get_state()');
    await ev(`(function(){window.pywebview.api.duplicate_tab(${st0.tabs.length - 1});return 1;})()`, false);
    await sleep(500);
    await ev(`(async function(){window.__pwb_sync(await window.pywebview.api.get_state());return 1;})()`, true);
    await sleep(500);
    const st1 = await apiCall('window.pywebview.api.get_state()');
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(fileURLToPath(new URL('../docs/images/63-tab-duplicate.png', import.meta.url)), Buffer.from(shot.data, 'base64'));
    const src = st0.tabs[st0.tabs.length - 1];
    out.duplicate_ok = st1.tabs.length === st0.tabs.length + 1
      && st1.active === st0.tabs.length && st1.tabs[st1.active].url === src.url;
  } catch (e) {
    out.duplicate_ok = false;
    out.duplicate_err = e.message;
  }
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

if (mode === 'shortcuts') {
  // 14) 快捷键处理链：原生全屏 API + 直接键盘事件触发隐私窗口（CDP 合成键在无 OS 焦点时不送达页面）
  try {
    await waitFor(READY, 15000);
    await apiCall('window.pywebview.api.toggle_fullscreen()');
    await sleep(400);
    await ev(`(function(){document.dispatchEvent(new KeyboardEvent('keydown',{key:'n',ctrlKey:true,shiftKey:true,bubbles:true}));return 1;})()`, false);
    await sleep(500);
    const st = await apiCall('window.pywebview.api.get_state()');
    const privVisible = await ev(`(function(){var e=document.getElementById('pwb-priv');return !!(e&&getComputedStyle(e).display!=='none');})()`, false);
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(fileURLToPath(new URL('../docs/images/64-fullscreen-private.png', import.meta.url)), Buffer.from(shot.data, 'base64'));
    await apiCall('window.pywebview.api.toggle_fullscreen()');
    out.shortcuts_ok = st.private === true && privVisible === true;
  } catch (e) {
    out.shortcuts_ok = false;
    out.shortcuts_err = e.message;
  }
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

if (mode === 'home') {
  // 15) Alt+Home 回主页（配置的 home）+ Ctrl+U 查看源码（真实键盘）
  const key = (type, keyName, code, vk, modifiers = 0) =>
    send('Input.dispatchKeyEvent', { type, key: keyName, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk, modifiers });
  try {
    await waitFor(READY, 15000);
    await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(base + '/page3.html')});return 1;})()`, false);
    await waitFor(`location.href.includes('page3.html') && (${READY})`, 12000);
    await key('rawKeyDown', 'Home', 'Home', 36, 1);
    await key('keyUp', 'Home', 'Home', 36, 1);
    await sleep(700);
    const homeUrl = (await apiCall('window.pywebview.api.get_settings()')).home;
    let st = await apiCall('window.pywebview.api.get_state()');
    out.home_ok = st.url === homeUrl;
    if (!out.home_ok) {  // 偶发按键丢失 → 重试一次
      await key('rawKeyDown', 'Home', 'Home', 36, 1);
      await key('keyUp', 'Home', 'Home', 36, 1);
      await sleep(900);
      st = await apiCall('window.pywebview.api.get_state()');
      out.home_ok = st.url === homeUrl;
      out.home_err = out.home_ok ? null : `url=${st.url} home=${homeUrl}`;
    }
  } catch (e) {
    out.home_ok = false;
    out.home_err = e.message;
  }
  console.log('EVAL ' + JSON.stringify(out));
  ws.close();
  process.exit(0);
}

// 1) 引擎版本 + CDP domain 能力
try {
  const ver = await send('Browser.getVersion');
  out.engine = ver.product; out.js = ver.jsVersion;
} catch (e) { out.engine = 'ERR ' + e.message; }
try {
  const doms = (await send('Schema.getDomains')).domains.map(d => d.name);
  out.domains_count = doms.length;
  const need = ['Runtime', 'Page', 'Network', 'Input', 'DOM', 'Memory', 'Accessibility', 'Emulation', 'Performance', 'Schema', 'Target'];
  out.domains_missing = need.filter(n => !doms.includes(n));
  out.domains = doms.sort();
} catch (e) { out.domains_count = 0; out.domains_missing = ['ERR ' + e.message]; }
try {
  const prot = await fetch(`http://127.0.0.1:${port}/json/protocol`);
  if (prot.ok) {
    const j = await prot.json();
    out.protocol_ok = Array.isArray(j.domains) && j.domains.length >= 10;
    out.protocol_domains = j.domains.map(d => d.domain).sort();
  } else { out.protocol_ok = false; }
} catch (e) { out.protocol_ok = false; }

// 2) 注入 UI 无障碍：可交互元素可访问名称 + 焦点可见
out.a11y = await ev(`(function(){
  var sel='#pwb button, #pwb input, #pwb select, #pwb [role=tab], #pwb [role=button], #pwb [role=menuitem], #pwb a';
  var els=[...document.querySelectorAll(sel)];
  var missing=[];
  els.forEach(function(el){
    var name=(el.getAttribute('aria-label')||el.getAttribute('title')||el.getAttribute('placeholder')||(el.textContent||'').trim());
    if(!name) missing.push((el.id||el.dataset.act||el.tagName)+':'+((el.textContent||'').trim().slice(0,10)));
  });
  return {total: els.length, missing: missing};
})()`, false);
out.focus = await ev(`(function(){
  var cands=[document.querySelector('[data-act=back]'),document.querySelector('[data-act=home]'),document.querySelector('[data-act=menu]')].filter(Boolean);
  var b=cands.find(x=>!x.disabled)||cands[0]; if(!b) return {ok:false,why:'no buttons'};
  b.focus();
  if(document.activeElement!==b) b.focus();  // 偶发首次 focus 无效 → 重试
  var cs=getComputedStyle(b);
  return {ok: document.activeElement===b && cs.outlineStyle!=='none' && parseFloat(cs.outlineWidth)>0, act:b.getAttribute('data-act')||b.tagName, focused:document.activeElement===b, disabled:!!b.disabled, style: cs.outlineStyle, width: cs.outlineWidth};
})()`, false);

// 3) 隐私模式：开启后导航不写入历史；原生 ClearBrowsingDataAsync 可用
try {
  const s = await apiCall('window.pywebview.api.get_settings()');
  await apiCall(`window.pywebview.api.save_settings(${JSON.stringify({ ...s, private: true })})`);
  const h0 = await apiCall('window.pywebview.api.get_history(500)');
  await ev(`(function(){window.pywebview.api.navigate(${JSON.stringify(base + '/page2.html')});return 1;})()`);
  await waitFor(`location.href.includes('page2.html') && (${READY})`, 12000);
  await sleep(400);
  const h1 = await apiCall('window.pywebview.api.get_history(500)');
  out.privacy_history_unchanged = h0.length === h1.length && !h1.some(x => (x.url || '').includes('page2.html'));
  await sleep(700);
  out.priv_dbg = await apiCall(`(async function(){ var st=await window.pywebview.api.get_state(); var el=document.getElementById('pwb-fav'); var cs=el?getComputedStyle(el):null; return {private:st.private, disp:cs?cs.display:null}; })()`);
  out.private_fav_hidden = !!(out.priv_dbg && out.priv_dbg.private===true && out.priv_dbg.disp==='none');
  await apiCall(`window.pywebview.api.save_settings(${JSON.stringify({ ...s, private: false })})`);
  out.clear_data_ok = (await apiCall('window.pywebview.api.clear_browsing_data()')) === true;
} catch (e) { out.privacy_history_unchanged = false; out.clear_data_ok = false; out.privacy_err = e.message; }

// 4) CDP 自动化面：Target.getTargets 至少一个 page 目标
try {
  const tg = await send('Target.getTargets');
  out.target_page = (tg.targetInfos || []).filter(t => t.type === 'page').length;
} catch (e) { out.target_page = 0; out.target_err = e.message; }

// 5) 本地新标签页：pwb://newtab → 本地服务含搜索框
try {
  await ev(`(function(){window.pywebview.api.navigate('pwb://newtab');return 1;})()`, false);
  await waitFor(`location.href.includes('/newtab') && !!document.getElementById('q')`, 12000);
  out.ntp_ok = await ev(`(function(){ return !!document.getElementById('q') && !!document.getElementById('f'); })()`, false);
} catch (e) { out.ntp_ok = false; out.ntp_err = e.message; }

// 6) 原生截图（CapturePreviewAsync 返回路径）
await waitFor(READY, 15000);
try {
  const shot = await apiCall('window.pywebview.api.screenshot()');
  out.screenshot_ok = !!(shot && String(shot).length > 0);
} catch (e) { out.screenshot_ok = false; out.screenshot_err = e.message; }

// 7) 无障碍深度：标签条 role=tab + 活动标签 aria-selected
try {
  const n = await ev(`document.querySelectorAll('#pwb-tabs [id=pwb-tab]').length`, false);
  out.tab_roles = n;
  out.tab_selected = await ev(`(function(){var a=document.querySelector('#pwb-tabs [id=pwb-tab].on'); return !!(a && a.getAttribute('aria-selected')==='true');})()`, false);
} catch (e) { out.tab_roles = 0; out.tab_selected = false; }

// 8) 自动补全回归：失焦后下拉隐藏
try {
  await apiCall(`window.pywebview.api.import_bookmarks('<DL><DT><A HREF="http://localhost:8765/index.html">Index Page</A></DL>')`);
  await ev(`(function(){var a=document.getElementById('pwb-addr');a.focus();a.value='index';a.dispatchEvent(new Event('input',{bubbles:true}));return 1;})()`, false);
  await waitFor(`getComputedStyle(document.getElementById('pwb-sugg')).display==='block'`, 4000);
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: 640, y: 400, button: 'left', clickCount: 1 });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: 640, y: 400, button: 'left', clickCount: 1 });
  await sleep(400);
  out.sugg_hidden_on_blur = await ev(`(function(){return getComputedStyle(document.getElementById('pwb-sugg')).display==='none';})()`, false);
} catch (e) { out.sugg_hidden_on_blur = false; out.sugg_err = e.message; }

// 9) js_api 往返延迟（注入桥响应性）
await waitFor(READY, 15000);
try {
  const t0 = Date.now();
  await apiCall('window.pywebview.api.get_state()');
  out.api_ms = Date.now() - t0;
} catch (e) { out.api_ms = null; out.api_err = e.message; }

// 5) 真实页面加载耗时（performance.timing 轮询，避免事件丢失）
try {
  await send('Page.navigate', { url: base + '/page3.html' });
  await waitFor(READY, 10000);
  const ms = await ev(`performance.timing.loadEventEnd - performance.timing.navigationStart`, false);
  out.page_load_ms = ms > 0 ? ms : null;
} catch (e) { out.page_load_ms = null; out.page_load_err = e.message; }

console.log('EVAL ' + JSON.stringify(out));
ws.close();
process.exit(0);
