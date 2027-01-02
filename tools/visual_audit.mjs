// 外壳视觉审计：多种页面下截图 + 测量 shell 元素几何/样式（零依赖）
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const DATA = path.join(process.env.TEMP || '.', 'pwb_visual_audit');
const CDP_PORT = 19223;
const EXE = path.join(ROOT, 'dist', 'PyWebView Browser', 'PyWebView Browser.exe');
const OUT = path.join(ROOT, 'docs', 'images', 'audit');
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });
fs.rmSync(DATA, { recursive: true, force: true });
fs.mkdirSync(DATA, { recursive: true });

const env = { ...process.env, PWB_DATA_DIR: DATA, PWB_CDP_PORT: String(CDP_PORT), PWB_NATIVE_CHROME: "0" };
const proc = spawn(EXE, [], { cwd: ROOT, env, stdio: 'ignore' });

const AUDIT = `(() => {
  const sr = window.__pwbSR;
  const r = el => { if(!el) return null; const b = el.getBoundingClientRect();
    return {x:Math.round(b.x), y:Math.round(b.y), w:Math.round(b.width), h:Math.round(b.height),
            vis: !!(b.width&&b.height), disp: getComputedStyle(el).display}; };
  const bar = sr ? sr.getElementById('pwb-bar') : null;
  const tabs = sr ? sr.getElementById('pwb-tabstrip') : null;
  const addr = sr ? sr.getElementById('pwb-addr') : null;
  const tabEls = tabs ? [...tabs.querySelectorAll('#pwb-tab')].filter(t=>t.style.display!=='none') : [];
  const back = sr ? sr.querySelector('[data-act=back]') : null;
  const menu = sr ? sr.getElementById('pwb-menu') : null;
  const de = document.documentElement;
  return JSON.stringify({
    page: location.href.slice(0,60),
    bar: r(bar), tabstrip: r(tabs), addr: r(addr), menuBtn: r(menu),
    addrValue: addr ? addr.value : null,
    addrMatchesUrl: addr ? (addr.value===location.href) : null,
    tabCount: tabEls.length,
    tabLabels: tabEls.slice(0,8).map(t=>t.querySelector('span')?t.querySelector('span').textContent.slice(0,18):'?'),
    backDisabled: back ? back.disabled : null,
    htmlPaddingTop: getComputedStyle(de).paddingTop,
    pwbTopVar: getComputedStyle(de).getPropertyValue('--pwb-top').trim(),
    shellHostAtBar: bar ? (document.elementFromPoint(10, bar.getBoundingClientRect().top+5)||{}).id==='pwb-host' : null,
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
  if (!page) { console.log('FAIL: CDP not ready'); process.exit(2); }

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

  const pages = [
    ['home', 'http://example.com'],
    ['newtab', 'BRIDGE:new_tab'],
    ['store', 'https://microsoftedge.microsoft.com/addons'],
  ];
  const results = [];
  for (const [name, url] of pages) {
    if (url && url.startsWith('BRIDGE:')) {
      await send('Runtime.evaluate', { expression: 'window.pywebview.api.new_tab()' });
    } else if (url) {
      await send('Page.navigate', { url });
    }
    await new Promise(r => setTimeout(r, 6000));
    const ev = await send('Runtime.evaluate', { expression: AUDIT, returnByValue: true });
    const audit = JSON.parse(ev.result.value);
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(OUT, name + '.png'), Buffer.from(shot.data, 'base64'));
    results.push(audit);
    console.log('=== ' + name + ' ===');
    console.log(JSON.stringify(audit, null, 1));
  }
  fs.writeFileSync(path.join(OUT, 'audit.json'), JSON.stringify(results, null, 2));
  console.log('screenshots ->', OUT);
} finally {
  spawn('taskkill', ['/F', '/T', '/PID', String(proc.pid)], { stdio: 'ignore' }).on('close', () => {
    setTimeout(() => { fs.rmSync(DATA, { recursive: true, force: true }); }, 800);
  });
}
