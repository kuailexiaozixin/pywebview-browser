"""注入式浏览器界面：工具栏/标签(组)/收藏夹栏/菜单面板/查找/缩放/右键与悬停菜单。

pywebview 无原生标签条（见技能审计），故 UI 完全由注入 JS 生成；
本脚本经 WebView2 文档起始钩子（AddScriptToExecuteOnDocumentCreated）每页自动执行。
状态经 js_api.get_state() 现取，故一份脚本通用于所有页面。
"""
_CSS = """
<style>
#pwb{position:fixed;top:0;left:0;right:0;z-index:2147483646;font:13px/1.4 system-ui,sans-serif;
--bg:#fff;--fg:#222;--mut:#888;--line:#ddd;--hi:#4a90d9;background:var(--bg);color:var(--fg);
box-shadow:0 1px 4px rgba(0,0,0,.15)}
#pwb.dark{--bg:#1e1e1e;--fg:#eaeaea;--mut:#999;--line:#444;--hi:#7bb4e0}
#pwb-tabs{display:flex;align-items:center;gap:2px;padding:4px 6px 0;overflow-x:auto}
#pwb-tab{display:inline-flex;align-items:center;gap:6px;max-width:200px;padding:5px 10px;
border:1px solid transparent;border-bottom:none;border-radius:8px 8px 0 0;cursor:default;white-space:nowrap}
#pwb-tab.on{background:var(--fg);color:var(--bg);border-color:var(--line)}
#pwb-tab span{overflow:hidden;text-overflow:ellipsis}
#pwb-tab b{cursor:pointer;font-weight:400}
#pwb-tab img{width:14px;height:14px;border-radius:2px;flex:none}
.pwb-g{font-style:normal;font-size:11px;padding:0 5px;border-radius:8px;color:#fff;margin-right:4px}
#pwb-new{border:none;background:none;color:var(--mut);cursor:pointer;font-size:15px;padding:0 6px}
#pwb-bar{display:flex;align-items:center;gap:4px;padding:6px}
#pwb-bar button{border:none;background:none;color:var(--fg);cursor:pointer;font-size:15px;padding:3px 7px;border-radius:4px}
#pwb-bar button:disabled{color:var(--mut);cursor:default}
#pwb-addr{flex:1;border:1px solid var(--line);border-radius:14px;padding:5px 12px;font-size:13px;background:var(--bg);color:var(--fg)}
#pwb-priv{display:none;font-size:11px;padding:1px 6px;border-radius:8px;background:#5c2d91;color:#fff}
#pwb-fav{display:none;gap:6px;padding:3px 8px;border-top:1px solid var(--line);overflow-x:auto;white-space:nowrap}
#pwb-fav b{font-weight:500;cursor:pointer;padding:2px 9px;border-radius:10px;background:var(--line);font-size:12px}
#pwb-fav b:hover{background:var(--hi);color:#fff}
#pwb-find{display:none;align-items:center;gap:6px;padding:4px 10px;border-top:1px solid var(--line)}
#pwb-find.on{display:flex}
#pwb-findq{flex:1;max-width:280px;border:1px solid var(--line);border-radius:10px;padding:3px 9px;font-size:13px;background:var(--bg);color:var(--fg)}
#pwb-menu{position:absolute;top:100%;left:0;right:0;background:var(--bg);border-top:1px solid var(--line);
padding:8px;display:none;max-height:70vh;overflow:auto}
#pwb-menu.on{display:block}
#pwb-menu a,#pwb-menu label{display:block;padding:4px 8px;color:var(--fg);cursor:pointer}
#pwb-menu a:hover{background:var(--line)}
#pwb-menu hr{border:none;border-top:1px solid var(--line);margin:6px 0}
#pwb-panel{position:absolute;top:100%;left:0;right:0;background:var(--bg);border-top:1px solid var(--line);
padding:8px;max-height:70vh;overflow:auto;display:none}
.pwb-item{padding:5px 8px;border-radius:6px;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pwb-item:hover{background:var(--line)}
.pwb-item small{color:var(--mut);margin-left:8px}
.pwb-act{margin-left:6px;border:1px solid var(--line);background:none;color:var(--fg);border-radius:6px;cursor:pointer;font-size:12px;padding:0 6px}
#pwb-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;font-weight:600}
#pwb-x{cursor:pointer;padding:0 6px;font-weight:400}
#pwb-ctx{position:fixed;z-index:2147483647;background:var(--bg);color:var(--fg);border:1px solid var(--line);
border-radius:8px;box-shadow:0 6px 18px rgba(0,0,0,.25);padding:4px;display:none;min-width:180px}
#pwb-ctx div{padding:5px 10px;border-radius:5px;cursor:pointer;white-space:nowrap}
#pwb-ctx div:hover{background:var(--line)}
#pwb-hover{position:fixed;z-index:2147483647;background:var(--bg);color:var(--fg);border:1px solid var(--line);
border-radius:8px;box-shadow:0 6px 18px rgba(0,0,0,.25);padding:7px 10px;display:none;max-width:420px;
font:12px system-ui;pointer-events:none}
#pwb-hover b{display:block;margin-bottom:2px}
#pwb-hover small{color:var(--mut);word-break:break-all}
</style>
"""

_HTML = """
<div id="pwb">
  <div id="pwb-tabs"></div>
  <div id="pwb-bar">
    <button data-act="back" title="后退 (Alt+←)">←</button>
    <button data-act="fwd" title="前进 (Alt+→)">→</button>
    <button data-act="reload" title="刷新 (F5)">⟳</button>
    <button data-act="home" title="主页">⌂</button>
    <span id="pwb-priv" title="隐私模式：不记录历史">🕶 隐私</span>
    <input id="pwb-addr" data-act="addr" spellcheck="false">
    <button data-act="menu" title="菜单">☰</button>
  </div>
  <div id="pwb-fav"></div>
  <div id="pwb-find"><input id="pwb-findq" placeholder="页内查找（Enter 下一个 / Shift+Enter 上一个 / Esc 关闭）"></div>
  <div id="pwb-menu">
    <a data-act="bm">☆ 书签</a>
    <a data-act="hist">⏱ 历史</a>
    <a data-act="dl">⬇ 下载</a>
    <a data-act="ext">🧩 扩展</a>
    <a data-act="translate">🌐 翻译此页</a>
    <a data-act="shot">📷 网页截图</a>
    <a data-act="print">🖨 打印</a>
    <a data-act="pdf">📄 另存为 PDF</a>
    <a data-act="mhtml">💾 另存为 MHTML</a>
    <a data-act="split">◫ 分屏</a>
    <a data-act="priv">🕶 隐私模式</a>
    <a data-act="clear">清除历史</a>
    <a data-act="cleardata">🧹 清除 Cookie 与缓存</a>
    <a data-act="reopen">↩ 重新打开关闭的标签页</a>
    <a data-act="keys">⌨ 快捷键一览</a>
    <a data-act="about">关于 PyWebView Browser</a>
    <hr>
    <label><input type="checkbox" data-act="dark"> 深色模式</label>
    <label><input type="checkbox" id="pwb-favtoggle"> 显示收藏夹栏 (Ctrl+Shift+B)</label>
    <label>主页 <input type="text" id="pwb-home" style="width:130%"></label>
    <label>搜索 <select id="pwb-engine"></select></label>
  </div>
  <div id="pwb-panel">
    <div id="pwb-head"><span id="pwb-title"></span><span id="pwb-x">✕</span></div>
    <div id="pwb-items"></div>
  </div>
  <div id="pwb-ctx"></div>
  <div id="pwb-hover"></div>
</div>
"""

_JS = """
(async function(){
  if(window.__pwb_injected) return; window.__pwb_injected=true;
  // 文档起始时桥接尚未就绪：等到 api.get_state 已挂上（finish.js 完成后）且 body 存在
  let api=null, body=null;
  for(let i=0;i<150 && !(api&&body);i++){
    const p=window.pywebview&&window.pywebview.api;
    if(p&&typeof p.get_state==='function') api=p;
    body=document.body;
    if(!(api&&body)) await new Promise(r=>setTimeout(r,100));
  }
  if(!api||!body) return;
  document.head.insertAdjacentHTML('afterbegin', `__CSS__`);
  document.body.insertAdjacentHTML('afterbegin', `__HTML__`);
  const $=s=>document.querySelector(s);
  const root=document.getElementById('pwb');
  const tabsEl=$('#pwb-tabs'), addr=$('#pwb-addr'), menu=$('#pwb-menu'), fav=$('#pwb-fav');
  const panel=document.getElementById('pwb-panel'), panelItems=$('#pwb-items'), findBar=$('#pwb-find'), findQ=$('#pwb-findq');
  const ctx=$('#pwb-ctx'), hover=$('#pwb-hover');
  let state={tabs:[],active:0,can_back:false,can_forward:false,url:'',title:'',private:false,favicon:'',audio:false};
  let bookmarks=[];
  const GCOLORS=['#d13438','#ff8c00','#107c10','#0078d4','#5c2d91','#e3008c','#00b7c3','#8764b8'];
  function favOn(){ try{ return localStorage.getItem('pwb_favbar')!=='0'; }catch(e){ return true; } }
  function syncPad(){ document.body.style.paddingTop=Math.ceil(root.getBoundingClientRect().height+4)+'px'; }

  function showHover(e, t){
    hover.innerHTML='<b></b><small></small>';
    hover.querySelector('b').textContent=t.title||t.url;
    hover.querySelector('small').textContent=t.url;
    const r=e.currentTarget.getBoundingClientRect();
    hover.style.left=Math.max(4,Math.min(r.left,innerWidth-430))+'px';
    hover.style.top=(r.bottom+6)+'px';
    hover.style.display='block';
  }
  function hideHover(){ hover.style.display='none'; }
  function showCtx(x,y,items){
    ctx.innerHTML='';
    items.forEach(it=>{
      const d=document.createElement('div'); d.textContent=it.label;
      d.onclick=(ev)=>{ ev.stopPropagation(); hideCtx(); it.fn && it.fn(); };
      ctx.appendChild(d);
    });
    ctx.style.left=Math.max(4,Math.min(x,innerWidth-200))+'px';
    ctx.style.top=Math.max(4,Math.min(y,innerHeight-30*items.length-10))+'px';
    ctx.style.display='block';
  }
  function hideCtx(){ ctx.style.display='none'; }

  function renderFav(){
    fav.innerHTML='';
    const show=favOn() && bookmarks.length>0 && !state.private;
    fav.style.display=show?'flex':'none';
    if(!show) return;
    bookmarks.forEach(b=>{
      const el=document.createElement('b'); el.textContent=b.title||b.url; el.title=b.url;
      el.onclick=()=>api.navigate(b.url);
      fav.appendChild(el);
    });
  }
  function nextGroup(){
    const names=[...new Set(state.tabs.map(t=>t.group).filter(Boolean))];
    const n=names.length+1;
    return {name:'组'+n, color:GCOLORS[(n-1)%GCOLORS.length]};
  }
  function render(){
    tabsEl.innerHTML='';
    state.tabs.forEach((t,i)=>{
      const el=document.createElement('div');
      el.id='pwb-tab'; if(i===state.active) el.className='on';
      if(t.group){ const g=document.createElement('i'); g.className='pwb-g'; g.style.background=t.color||'#888'; g.textContent=t.group; el.appendChild(g); }
      if(i===state.active && state.favicon){ const im=document.createElement('img'); im.src=state.favicon; im.alt=''; el.appendChild(im); }
      if(i===state.active && state.audio){ const au=document.createElement('span'); au.textContent='🔊'; au.title='正在播放音频'; el.appendChild(au); }
      const sp=document.createElement('span'); sp.textContent=t.title||t.url; el.appendChild(sp);
      const x=document.createElement('b'); x.textContent='×'; el.appendChild(x);
      sp.onclick=()=>api.activate_tab(i);
      x.onclick=(e)=>{ e.stopPropagation(); api.close_tab(i); };
      el.oncontextmenu=(e)=>{
        e.preventDefault(); e.stopPropagation();
        const items=[{label:'关闭标签', fn:()=>api.close_tab(i)}];
        if(t.group) items.push({label:'移出分组“'+t.group+'”', fn:async()=>{ state=await api.set_group(i,'',''); render(); }});
        else items.push({label:'加入新分组', fn:async()=>{ const g=nextGroup(); state=await api.set_group(i,g.name,g.color); render(); }});
        showCtx(e.clientX,e.clientY,items);
      };
      el.onmouseenter=(e)=>showHover(e,t);
      el.onmouseleave=hideHover;
      tabsEl.appendChild(el);
    });
    const plus=document.createElement('button'); plus.id='pwb-new'; plus.textContent='＋'; plus.title='新建标签 (Ctrl+T)';
    plus.onclick=()=>api.new_tab();
    tabsEl.appendChild(plus);
    if(document.activeElement!==addr) addr.value=state.url;
    addr.placeholder=(state.start&&state.url===state.start)?'搜索或输入网址':'';
    $('[data-act=back]').disabled=!state.can_back;
    $('[data-act=fwd]').disabled=!state.can_forward;
    $('#pwb-priv').style.display=state.private?'inline-block':'none';
    const ft=$('#pwb-favtoggle'); if(ft) ft.checked=favOn();
    renderFav();
    syncPad();
  }
  window.__pwb_sync=s=>{Object.assign(state,s);render();};

  function openPanel(title, rows, onPick){
    $('#pwb-title').textContent=title;
    panelItems.innerHTML='';
    if(!rows.length){ const d=document.createElement('div'); d.className='pwb-item'; d.textContent='（空）'; panelItems.appendChild(d); }
    rows.forEach(r=>{
      if(r.file){
        const d=document.createElement('div'); d.className='pwb-item'; d.style.cursor='default';
        const lab=document.createElement('span'); lab.textContent=r.label+' '; d.appendChild(lab);
        const fi=document.createElement('input'); fi.type='file'; fi.accept='.html,.htm,text/html';
        fi.onclick=(ev)=>ev.stopPropagation();
        fi.onchange=()=>{ const f=fi.files&&fi.files[0]; if(!f) return; const rd=new FileReader(); rd.onload=()=>{ r.onFile && r.onFile(String(rd.result||'')); }; rd.readAsText(f); };
        d.appendChild(fi); panelItems.appendChild(d); return;
      }
      if(r.input){
        const inp=document.createElement('input');
        inp.className='pwb-filter'; if(!document.getElementById('pwb-filter')) inp.id='pwb-filter';
        inp.placeholder=r.input; inp.value=r.value||'';
        inp.style.cssText='width:100%;padding:5px 9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);margin-bottom:5px';
        inp.oninput=()=>{ r.onInput && r.onInput(inp.value); };
        inp.onclick=(ev)=>ev.stopPropagation();
        panelItems.appendChild(inp);
        return;
      }
      const d=document.createElement('div'); d.className='pwb-item';
      d.textContent=r.label;
      if(r.sub){ const s=document.createElement('small'); s.textContent=r.sub; d.appendChild(s); }
      (r.buttons||[]).forEach(b=>{
        const btn=document.createElement('button'); btn.className='pwb-act'; btn.textContent=b.label;
        const label=b.title||b.label; btn.title=label; btn.setAttribute('aria-label', label);
        btn.onclick=(ev)=>{ ev.stopPropagation(); b.fn && b.fn(); };
        d.appendChild(btn);
      });
      d.title=r.value||'';
      d.onclick=()=>{ closePanel(); onPick && onPick(r); };
      panelItems.appendChild(d);
    });
    panel.style.display='block'; menu.classList.remove('on');
  }
  function closePanel(){ panel.style.display='none'; }
  $('#pwb-x').onclick=closePanel;
  function panelNote(title, text){ openPanel(title, [{label:text}], null); }

  async function refreshBookmarks(){ bookmarks=await api.get_bookmarks()||[]; renderFav(); syncPad(); }
  async function doScreenshot(){
    try{
      const p=await api.screenshot();
      if(p) openPanel('网页截图', [{label:'已保存：'+p, sub:'点击打开所在文件夹', value:p}], r=>api.open_in_folder(r.value));
      else panelNote('网页截图', '截图失败（原生接口不可用）');
    }catch(e){ panelNote('网页截图', '截图失败：'+e); }
  }
  async function doPdf(){
    try{
      const p=await api.save_pdf();
      if(p) openPanel('另存为 PDF', [{label:'已保存：'+p, sub:'点击打开所在文件夹', value:p}], r=>api.open_in_folder(r.value));
      else panelNote('另存为 PDF', '保存失败（原生接口不可用）');
    }catch(e){ panelNote('另存为 PDF', '保存失败：'+e); }
  }
  async function doMhtml(){
    try{
      const p=await api.save_mhtml();
      if(p) openPanel('另存为 MHTML', [{label:'已保存：'+p, sub:'点击打开所在文件夹', value:p}], r=>api.open_in_folder(r.value));
      else panelNote('另存为 MHTML', '保存失败（原生接口不可用）');
    }catch(e){ panelNote('另存为 MHTML', '保存失败：'+e); }
  }
  async function openExtPanel(){
    const l=await api.get_extensions()||[];
    const rows=[{label:'📂 打开扩展目录', act:'openDir'}].concat(l.map(x=>({
      label:x.name,
      sub:'v'+x.version+' · MV'+x.manifest_version+' · '+(x.enabled?'启用中':'已停用')+' · 点击移除',
      act:'remove', value:x.id,
      buttons:[{label:x.enabled?'⏸ 停用':'▶ 启用', fn:async()=>{ await api.set_extension_enabled(x.id, !x.enabled); openExtPanel(); }}],
    })));
    openPanel('扩展管理（data/extensions）', rows, async r=>{
      if(r.act==='openDir'){ api.open_extensions_dir(); return; }
      if(r.act==='remove'){ await api.remove_extension(r.value); openExtPanel(); }
    });
  }
  function baseName(p){ p=String(p||''); const i=Math.max(p.lastIndexOf('/'),p.lastIndexOf(String.fromCharCode(92))); return i>=0?p.slice(i+1):p; }
  function dlRows(l){
    const head=[{label:'📂 打开下载目录', act:'openDir'}];
    if(l.some(x=>x.state!=='in_progress')) head.push({label:'🧹 清除已结束记录', act:'clearFinished'});
    return head.concat(l.map(x=>{
      const pct=(x.total>0)?(' '+Math.floor(100*x.received/x.total)+'%'):'';
      const buttons=[];
      if(x.state==='in_progress'){
        buttons.push({label:'⏸', title:'暂停下载', fn:()=>api.download_action(x.path,'pause')});
        buttons.push({label:'▶', title:'继续下载', fn:()=>api.download_action(x.path,'resume')});
        buttons.push({label:'✕', title:'取消下载', fn:async()=>{ await api.download_action(x.path,'cancel'); openDownloadsPanel(); }});
      }
      return {label:baseName(x.path||x.uri), sub:(x.state||'')+pct+' · '+(x.uri||''), act:'open', value:x.path, buttons};
    }));
  }
  async function openDownloadsPanel(){
    clearInterval(window.__pwb_dl_timer);
    const pick=async r=>{
      if(r.act==='openDir'){ api.open_downloads(); return; }
      if(r.act==='clearFinished'){ await api.clear_finished_downloads(); openDownloadsPanel(); return; }
      api.open_in_folder(r.value);
    };
    const show=async()=>{ const l=await api.get_downloads()||[]; openPanel('下载管理', dlRows(l), pick); };
    await show();
    window.__pwb_dl_timer=setInterval(()=>{
      if(panel.style.display!=='block' || document.getElementById('pwb-title').textContent!=='下载管理'){ clearInterval(window.__pwb_dl_timer); return; }
      show();
    }, 1000);
  }
  async function openBookmarksPanel(){
    await refreshBookmarks();
    const rows=[
      {label:'📤 导出书签（Netscape HTML）', act:'export'},
      {label:'📥 导入书签（选择 HTML 文件）', file:true, onFile:async text=>{ await api.import_bookmarks(text); openBookmarksPanel(); }},
    ].concat(bookmarks.map(x=>({label:x.title, sub:x.url, value:x.url,
      buttons:[
        {label:'✎', title:'编辑书签', fn:()=>openEditBookmark(x.url, x.title)},
        {label:'🗑', title:'删除书签', fn:async()=>{ await api.remove_bookmark(x.url); openBookmarksPanel(); }},
      ]})));
    openPanel('书签', rows, async r=>{
      if(r.act==='export'){
        const p=await api.export_bookmarks();
        if(p) openPanel('导出书签', [{label:'已导出：'+p, sub:'点击打开所在文件夹', value:p}], rr=>api.open_in_folder(rr.value));
        else panelNote('导出书签','导出失败');
        return;
      }
      api.navigate(r.value);
    });
  }
  function openEditBookmark(oldUrl, oldTitle){
    let et=oldTitle||'', eu=oldUrl||'';
    const rows=[
      {input:'书签标题', value:et, onInput:v=>{ et=v; }},
      {input:'书签网址', value:eu, onInput:v=>{ eu=v; }},
      {label:'💾 保存修改', act:'save'},
    ];
    openPanel('编辑书签', rows, async r=>{
      if(r.act==='save'){
        const ok=await api.update_bookmark(oldUrl, eu, et);
        if(ok) openBookmarksPanel();
        else openPanel('编辑书签', [{label:'保存失败：网址为空、与其他书签重复或未找到'}], null);
      }
    });
  }
  let histQuery='';
  async function openHistoryPanel(){
    const l=await api.get_history(100, histQuery)||[];
    const rows=[
      {input:'搜索历史（按标题 / 网址筛选）', value:histQuery, onInput:(q)=>{ histQuery=q; openHistoryPanel(); setTimeout(()=>{ const f=document.getElementById('pwb-filter'); if(f){ f.focus(); try{ f.setSelectionRange(f.value.length,f.value.length); }catch(e){} } },0); }},
      {label:'🗑 清除全部历史', act:'clear'},
    ].concat(l.map(x=>({label:x.title, sub:x.url, value:x.url, ts:x.ts,
      buttons:[{label:'🗑', title:'删除此条历史', fn:async()=>{ await api.remove_history(x.url, x.ts); openHistoryPanel(); }}]})));
    openPanel('历史记录', rows, r=>{ if(r.act==='clear'){ api.clear_history(); histQuery=''; openHistoryPanel(); } else api.navigate(r.value); });
  }

  function setZoom(z){
    z=Math.max(0.5,Math.min(3,Math.round(z*100)/100));
    try{ localStorage.setItem('pwb_zoom',String(z)); }catch(e){}
    try{ api.set_zoom && api.set_zoom(z); }catch(e){}
  }
  function getZoom(){ try{ return parseFloat(localStorage.getItem('pwb_zoom'))||1; }catch(e){ return 1; } }
  function toggleFav(){ try{ localStorage.setItem('pwb_favbar', favOn()?'0':'1'); }catch(e){} renderFav(); syncPad(); const ft=$('#pwb-favtoggle'); if(ft) ft.checked=favOn(); }
  function copy(t){
    const fb=()=>{ const ta=document.createElement('textarea'); ta.value=t; ta.style.cssText='position:fixed;left:-999px;top:0'; document.body.appendChild(ta); ta.select(); try{ document.execCommand('copy'); }catch(e){} ta.remove(); };
    if(navigator.clipboard&&navigator.clipboard.writeText) navigator.clipboard.writeText(t).catch(fb); else fb();
  }

  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]'); if(!b) return;
    const a=b.dataset.act;
    if(a==='addr'){b.focus();b.select();return;}
    if(a==='back')return api.go_back();
    if(a==='fwd')return api.go_forward();
    if(a==='reload')return api.reload();
    if(a==='home')return api.home();
    if(a==='menu'){menu.classList.toggle('on');closePanel();return;}
    if(a==='bm'){await openBookmarksPanel();}
    if(a==='hist')return openHistoryPanel();
    if(a==='dl')return openDownloadsPanel();
    if(a==='ext')return openExtPanel();
    if(a==='translate'){closePanel();menu.classList.remove('on');api.translate_page();}
    if(a==='shot'){closePanel();menu.classList.remove('on');doScreenshot();}
    if(a==='print'){closePanel();menu.classList.remove('on');api.print_page();}
    if(a==='pdf'){closePanel();menu.classList.remove('on');doPdf();}
    if(a==='mhtml'){closePanel();menu.classList.remove('on');doMhtml();}
    if(a==='split'){closePanel();menu.classList.remove('on');api.toggle_split();}
    if(a==='clear'){api.clear_history();}
    if(a==='cleardata'){const ok=await api.clear_browsing_data();panelNote('清除浏览数据', ok?'已清除 Cookie / 缓存 / 站点存储':'清除失败（原生接口不可用）');}
    if(a==='reopen'){closePanel();menu.classList.remove('on');api.reopen_tab();}
    if(a==='priv'){const s=await api.get_settings();s.private=!s.private;const ns=await api.save_settings(s);state.private=!!ns.private;render();if(ns.private) api.clear_browsing_data();}
    if(a==='dark'){const s=await api.get_settings();s.dark=!s.dark;await api.save_settings(s);root.classList.toggle('dark',s.dark);}
    if(a==='keys'){openPanel('快捷键一览', [
      {label:'Ctrl+T', sub:'新建标签页'},
      {label:'Ctrl+W', sub:'关闭当前标签页'},
      {label:'Ctrl+Shift+T', sub:'重新打开关闭的标签页'},
      {label:'Ctrl+L', sub:'聚焦地址栏'},
      {label:'Ctrl+F', sub:'页内查找（Enter 下一个 / Shift+Enter 上一个）'},
      {label:'F5', sub:'刷新'},
      {label:'Ctrl+D', sub:'收藏当前页面'},
      {label:'Alt+← / Alt+→', sub:'后退 / 前进'},
      {label:'Ctrl+= / Ctrl+- / Ctrl+0', sub:'放大 / 缩小 / 重置缩放'},
      {label:'Ctrl+Shift+B', sub:'显示/隐藏收藏夹栏'},
      {label:'Enter（查找栏）', sub:'下一个匹配；Shift+Enter 上一个'},
    ], null);}
    if(a==='about')openPanel('关于', [{label:'PyWebView Browser v0.2.0',sub:'pywebview + Edge WebView2'}], null);
  });
  $('#pwb-favtoggle').onchange=toggleFav;

  addr.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();addr.blur();api.navigate(addr.value);e.stopPropagation();}});

  function findNext(back){ const q=findQ.value; if(!q) return; try{ window.find(q, false, !!back, true); }catch(e){} }
  findQ.addEventListener('keydown',e=>{ if(e.key==='Enter'){e.preventDefault();findNext(e.shiftKey);} else if(e.key==='Escape'){findBar.classList.remove('on');} e.stopPropagation(); });
  function openFind(){ findBar.classList.add('on'); findQ.focus(); findQ.select(); }

  // target=_blank / Ctrl+点击 / window.open → 应用内新标签（避免 pywebview 默认交给系统浏览器）
  window.open=function(u){ try{ if(u){ api.new_tab(new URL(String(u), location.href).href); } }catch(e){} return null; };
  document.addEventListener('click', function(e){
    if(e.defaultPrevented) return;
    var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
    if(!a) return;
    var t=(a.getAttribute('target')||'').toLowerCase();
    if(!(t==='_blank'||e.ctrlKey||e.metaKey)) return;
    var href=a.href;
    if(!/^https?:/i.test(href)) return;
    e.preventDefault(); e.stopPropagation();
    api.new_tab(href);
  }, false);

  // 页面右键菜单（替代默认菜单）
  document.addEventListener('contextmenu', e=>{
    if(e.target && e.target.closest && e.target.closest('#pwb')) return;
    e.preventDefault();
    const items=[];
    const a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
    if(a && /^https?:/i.test(a.href)){ items.push({label:'在新标签页打开链接', fn:()=>api.new_tab(a.href)}); items.push({label:'复制链接地址', fn:()=>copy(a.href)}); }
    const sel=String(window.getSelection&&window.getSelection()||'').trim();
    if(sel){ items.push({label:'在必应中搜索所选文本', fn:()=>api.navigate(sel)}); items.push({label:'复制', fn:()=>copy(sel)}); }
    if(state.can_back) items.push({label:'后退', fn:()=>api.go_back()});
    if(state.can_forward) items.push({label:'前进', fn:()=>api.go_forward()});
    items.push({label:'刷新', fn:()=>api.reload()});
    items.push({label:'页内查找', fn:openFind});
    items.push({label:'翻译此页', fn:()=>api.translate_page()});
    items.push({label:'网页截图', fn:doScreenshot});
    items.push({label:'打印', fn:()=>api.print_page()});
    items.push({label:'复制页面地址', fn:()=>copy(location.href)});
    showCtx(e.clientX, e.clientY, items);
  }, true);
  document.addEventListener('click', e=>{ if(!ctx.contains(e.target)) hideCtx(); }, true);
  document.addEventListener('scroll', ()=>{ hideCtx(); hideHover(); }, true);

  try{ state=await api.get_state()||state; }catch(e){}
  try{ bookmarks=await api.get_bookmarks()||[]; }catch(e){}
  render();
  if(api.report_injection) api.report_injection({toolbar:!!document.getElementById('pwb'),tabs:state.tabs.length});
  if(getZoom()!==1){ try{ api.set_zoom && api.set_zoom(getZoom()); }catch(e){} }

  const s0=await api.get_settings();
  const home=$('#pwb-home'); if(home){home.value=s0.home||''; home.onchange=()=>api.save_settings({home:home.value});}
  const eng=$('#pwb-engine'); if(eng){eng.innerHTML=''; ['bing','google','baidu','duckduckgo','brave'].forEach(n=>{const o=document.createElement('option');o.value=o.textContent=n;if(n===s0.engine)o.selected=true;eng.appendChild(o);}); eng.onchange=()=>api.save_settings({engine:eng.value});}
  if(s0.dark)root.classList.add('dark');

  document.addEventListener('keydown',e=>{
    const k=e.key.toLowerCase();
    if(e.ctrlKey&&e.shiftKey&&k==='b'){e.preventDefault();toggleFav();return;}
    if(e.ctrlKey&&k==='l'){e.preventDefault();addr.focus();addr.select();return;}
    if(e.ctrlKey&&k==='f'){e.preventDefault();openFind();return;}
    if(e.ctrlKey&&(k==='='||k==='+')){e.preventDefault();setZoom(getZoom()+0.1);return;}
    if(e.ctrlKey&&k==='-'){e.preventDefault();setZoom(getZoom()-0.1);return;}
    if(e.ctrlKey&&k==='0'){e.preventDefault();setZoom(1);return;}
    if(e.key==='Escape'){hideCtx();closePanel();menu.classList.remove('on');findBar.classList.remove('on');return;}
    if(e.key==='F5'){e.preventDefault();api.reload();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='t'){e.preventDefault();api.reopen_tab();return;}
    if(e.ctrlKey&&k==='t'){e.preventDefault();api.new_tab();return;}
    if(e.ctrlKey&&k==='w'){e.preventDefault();api.close_tab();return;}
    if(e.ctrlKey&&k==='d'){e.preventDefault();api.toggle_bookmark();refreshBookmarks();return;}
    if(e.altKey&&e.key==='ArrowLeft'){api.go_back();return;}
    if(e.altKey&&e.key==='ArrowRight'){api.go_forward();return;}
  },true);

  // 真实导航状态轮询（页内点击链接 / 前进后退 / SPA pushState 时同步地址栏与按钮）
  setInterval(async ()=>{
    try{
      if(!api||document.hidden) return;
      const st=await api.get_state();
      if(st&&(st.url!==state.url||st.can_back!==state.can_back||st.can_forward!==state.can_forward||st.title!==state.title||st.favicon!==state.favicon||st.audio!==state.audio)){
        state=Object.assign(state,st); render();
      }
    }catch(e){}
  },800);

  let to=null;
  new MutationObserver(()=>{if(to)return;to=setTimeout(()=>{to=null;api.set_title(document.title);},800);})
    .observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:false});
})();
"""


def chrome_js() -> str:
    """浏览器外壳脚本：经 WebView2 文档起始钩子注入，每页自动重跑。"""
    return _JS.replace("__CSS__", _CSS).replace("__HTML__", _HTML)


def doc_start_js(scripts: list) -> str:
    """文档起始注入 = 外壳 + 用户脚本。状态经 js_api.get_state() 现取，故一份脚本通用于所有页面。"""
    parts = [chrome_js()]
    parts += [f"(function(){{{s}}})()" for s in scripts]
    return "\n".join(parts)


def injection_js(state: dict, scripts: list) -> str:
    """run_js 兜底注入（与 doc_start_js 同义；保留供非 WebView2 后端或测试）。"""
    return doc_start_js(scripts)
