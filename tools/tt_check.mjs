// Trusted Types + 布局实机验证：computed style 检查 #pwb 是否 fixed 定位在窗口顶部（零依赖）
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const DATA = path.join(process.env.TEMP || '.', 'pwb_tt_check');
const CDP_PORT = 19222;
const EXE = path.join(ROOT, 'dist', 'PyWebView Browser', 'PyWebView Browser.exe');

fs.rmSync(DATA, { recursive: true, force: true });
fs.mkdirSync(DATA, { recursive: true });

const env = { ...process.env, PWB_DATA_DIR: DATA, PWB_CDP_PORT: String(CDP_PORT), PWB_NATIVE_CHROME: "0" };
const proc = spawn(EXE, [], { cwd: ROOT, env, stdio: 'ignore' });

const AUDIT = `(() => {
  const sr = window.__pwbSR;
  const pwb = sr ? sr.getElementById('pwb') : null;
  const cs = pwb ? getComputedStyle(pwb) : null;
  const bar = sr ? sr.getElementById('pwb-bar') : null;
  const tabs = sr ? sr.getElementById('pwb-tabstrip') : null;
  const addr = sr ? sr.getElementById('pwb-addr') : null;
  const tabEls = tabs ? [...tabs.querySelectorAll('#pwb-tab')].filter(t=>t.style.display!=='none') : [];
  const back = sr ? sr.querySelector('[data-act=back]') : null;
  const barRect = bar ? bar.getBoundingClientRect() : null;
  const de = document.documentElement;
  return JSON.stringify({
    position: cs ? cs.position : null,
    top: cs ? cs.top : null,
    zIndex: cs ? cs.zIndex : null,
    barAtTop: barRect ? Math.abs(barRect.y) < 60 : false,
    barH: barRect ? Math.round(barRect.height) : null,
    tabCount: tabEls.length,
    addrValue: addr ? addr.value : null,
    backDisabled: back ? back.disabled : null,
    bootError: window.__pwbBootError || null,
    htmlPaddingTop: getComputedStyle(de).paddingTop,
    pwbTopVar: getComputedStyle(de).getPropertyValue('--pwb-top').trim(),
    url: location.href.slice(0, 60),
  });
})()`;

try {
  let page = null;
  for (let i = 0; i < 60; i++) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
      page = targets.find(t => t.type === 'page');
      if (page) break;
    } catch {}
    await new Promise(r => setTimeout(r, 500));
  }
  if (!page) { console.log('FAIL: CDP endpoint not ready'); process.exit(2); }

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let seq = 0;
  const pending = new Map();
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  const send = (method, params = {}, ms = 20000) => new Promise((res, rej) => {
    const id = ++seq;
    const timer = setTimeout(() => { pending.delete(id); rej(new Error('timeout: ' + method)); }, ms);
    pending.set(id, m => { clearTimeout(timer); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); });
    ws.send(JSON.stringify({ id, method, params }));
  });
  await send('Page.enable');
  await send('Runtime.enable');

  const results = [];
  // store 走应用自身导航（api.navigate，需在内部页 newtab 上发起——外部 origin 上 api 已被收紧）；
  // example 在其后用 CDP 直接跳（外部→外部）。顺序刻意如此以匹配真实用户从内建页进商店的路径。
  const pages = [
    ['newtab', null],
    ['store', 'https://microsoftedge.microsoft.com/addons'],
    ['example', 'http://example.com'],
  ];
  for (const [name, url] of pages) {
    if (!url) {
      await send('Runtime.evaluate', { expression: 'window.pywebview&&window.pywebview.api?window.pywebview.api.new_tab():null' });
    } else if (name === 'store') {
      await send('Runtime.evaluate', { expression: `window.pywebview&&window.pywebview.api&&window.pywebview.api.navigate(${JSON.stringify(url)})` });
    } else {
      await send('Page.navigate', { url });
    }
    await new Promise(r => setTimeout(r, name === 'store' ? 25000 : 8000));
    let v = null;
    for (let k = 0; k < 4; k++) {
      const res = await send('Runtime.evaluate', { expression: AUDIT, returnByValue: true });
      v = JSON.parse(res.result.value);
      if (v.tabCount >= 1 && v.position === 'fixed' && parseInt(v.htmlPaddingTop) >= 40) break;  // 外壳未稳（重型 SPA/watchdog 未回填）再等
      await new Promise(r => setTimeout(r, 8000));
    }
    results.push({ name, ...v });
    console.log('=== ' + name + ' ===');
    console.log(JSON.stringify(v, null, 1));
  }
  const allOk = results.every(r =>
    r.position === 'fixed' && r.top === '0px' && r.barAtTop && r.tabCount >= 1 &&
    r.addrValue && !r.bootError && parseInt(r.htmlPaddingTop) >= 40);
  console.log(allOk ? 'RESULT: PASS' : 'RESULT: FAIL');
  process.exit(allOk ? 0 : 1);
} finally {
  spawn('taskkill', ['/F', '/T', '/PID', String(proc.pid)], { stdio: 'ignore' }).on('close', () => {
    setTimeout(() => { fs.rmSync(DATA, { recursive: true, force: true }); }, 800);
  });
}
