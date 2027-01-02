"""扩展管理内部页（pwb://extensions）：独立标签页形态，对标 edge://extensions。

由本地 127.0.0.1 服务托管；通过 window.pywebview.api 调用扩展管理接口
（get_extensions / set_extension_enabled / remove_extension / pack_extension /
 install_extension_file_b64 / install_extension_folder_b64 / install_extension_store /
 get_extension_site_access / set_extension_pinned / open_extensions_dir / reload_extensions）。
"""

HTML = r"""<!doctype html>
<meta charset="utf-8">
<title>扩展</title>
<style>
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;font:14px/1.5 "Segoe UI",system-ui,sans-serif;color:#1b1b1b;background:#f6f7f9;
       display:flex;overflow:hidden}
  aside{width:230px;flex:none;padding:22px 14px;background:#f6f7f9;border-right:1px solid #eceef1;
        display:flex;flex-direction:column;gap:6px}
  aside h1{font-size:26px;margin:0 8px 14px;font-weight:600}
  aside a{display:block;padding:8px 12px;border-radius:8px;color:#2b2b2b;text-decoration:none;font-size:14px}
  aside a:hover{background:#e9ebee}
  aside a.on{background:#e4f0fb;color:#0f6cbd;font-weight:600}
  main{flex:1;overflow:auto;padding:26px 34px 60px}
  .bar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:18px}
  .bar h2{margin:0;font-size:22px;font-weight:600}
  .search{display:flex;align-items:center;gap:8px;background:#fff;border:1px solid #d8dde4;border-radius:999px;
          padding:6px 14px;width:320px}
  .search input{border:none;outline:none;flex:1;font-size:13px;background:transparent}
  .dev{margin:6px 0 16px;padding:10px 14px;background:#fff;border:1px solid #e2e6eb;border-radius:10px;
       display:flex;flex-wrap:wrap;align-items:center;gap:10px}
  .dev b{font-size:13px;margin-right:auto}
  button.act{border:1px solid #d8dde4;background:#fff;border-radius:8px;padding:6px 12px;cursor:pointer;font-size:13px}
  button.act:hover{background:#f2f6fb;border-color:#b9d3ee}
  button.primary{background:#0f6cbd;color:#fff;border-color:#0f6cbd}
  button.primary:hover{background:#0c5da4}
  .card{display:flex;gap:16px;background:#fff;border:1px solid #e2e6eb;border-radius:12px;padding:16px 18px;margin-bottom:12px}
  .card img,.card .noicon{width:40px;height:40px;border-radius:8px;object-fit:contain;flex:none;background:#f0f3f7}
  .card .noicon{display:flex;align-items:center;justify-content:center;font-size:20px}
  .card .info{flex:1;min-width:0}
  .card .title{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
  .card .title b{font-size:15px}
  .card .title span{color:#5a6b7f;font-size:12px}
  .card .desc{color:#4b5563;font-size:13px;margin:4px 0 6px;overflow:hidden;display:-webkit-box;
              -webkit-line-clamp:2;-webkit-box-orient:vertical}
  .card .meta{color:#6b7280;font-size:12px}
  .card .acts{display:flex;gap:8px;margin-top:10px}
  .card .right{display:flex;flex-direction:column;align-items:flex-end;gap:8px}
  .sw{position:relative;width:40px;height:22px;border-radius:999px;background:#c9cfd6;border:none;cursor:pointer;flex:none}
  .sw::after{content:"";position:absolute;top:2px;left:2px;width:18px;height:18px;border-radius:50%;background:#fff;
             transition:left .15s}
  .sw.on{background:#0f6cbd}
  .sw.on::after{left:20px}
  .drop{margin:14px 0;border:2px dashed #c7d2df;border-radius:12px;padding:22px;text-align:center;color:#5a6b7f;font-size:13px}
  .drop.on{border-color:#0f6cbd;background:#eef6fd;color:#0f6cbd}
  .empty{color:#6b7280;padding:40px;text-align:center}
  .toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:#2b2b2b;color:#fff;
         padding:8px 16px;border-radius:8px;opacity:0;transition:opacity .2s;font-size:13px;pointer-events:none}
  .toast.on{opacity:1}
  .detail{background:#fff;border:1px solid #e2e6eb;border-radius:12px;padding:18px;margin-bottom:14px}
  .detail h3{margin:0 0 8px;font-size:15px}
  .detail li{font-size:13px;color:#4b5563}
</style>
<body>
<aside>
  <h1>扩展</h1>
  <a class="on" href="#">我的扩展</a>
  <a href="https://microsoftedge.microsoft.com/addons" data-ext="edge">获取 Microsoft Edge 扩展</a>
  <a href="https://chromewebstore.google.com" data-ext="chrome">获取 Chrome 扩展</a>
  <a href="https://www.crxsoso.com/" data-ext="crx">CRX 搜索（crxsoso.com）</a>
</aside>
<main>
  <div class="bar">
    <h2>已安装的扩展</h2>
    <div class="search"><input id="q" placeholder="搜索已安装的扩展" autocomplete="off"></div>
  </div>
  <div class="dev">
    <b>开发人员选项</b>
    <button class="act" id="btnLoadFolder">📁 加载解压缩的扩展</button>
    <button class="act" id="btnLoadCrx">📦 加载 .crx 文件</button>
    <button class="act" id="btnPack">🗜 打包扩展</button>
    <button class="act" id="btnReload">🔄 更新</button>
    <button class="act" id="btnDir">📂 打开扩展目录</button>
  </div>
  <div class="drop" id="drop">将已解压的扩展文件夹或 .crx 文件拖到此处安装</div>
  <div id="detail"></div>
  <div id="list"></div>
  <div class="toast" id="toast"></div>
</main>
<input type="file" id="fileCrx" accept=".crx" hidden>
<input type="file" id="fileDir" webkitdirectory multiple hidden>
<script>
(function(){
  var api=null, exts=[], q='';
  function $(id){ return document.getElementById(id); }
  function toast(t){ var el=$('toast'); el.textContent=t; el.classList.add('on'); clearTimeout(toast._t); toast._t=setTimeout(function(){el.classList.remove('on');},2600); }
  function ready(){
    var p=window.pywebview && window.pywebview.api;
    if(p && typeof p.get_extensions==='function'){ api=p; return true; }
    return false;
  }
  function b64(buf){
    var bytes=new Uint8Array(buf), s='';
    for(var i=0;i<bytes.length;i+=0x8000) s+=String.fromCharCode.apply(null, bytes.subarray(i,i+0x8000));
    return btoa(s);
  }
  function fileToB64(file){
    return new Promise(function(res,rej){ var fr=new FileReader(); fr.onload=function(){ var s=String(fr.result); var i=s.indexOf(','); res(i>=0?s.slice(i+1):''); }; fr.onerror=rej; fr.readAsDataURL(file); });
  }
  async function collectDir(entry, prefix, out){
    if(entry.isFile){ var f=await new Promise(function(res,rej){ entry.file(res,rej); });
      var rel=prefix+entry.name;
      if(rel.split('/').indexOf('node_modules')>=0) return;
      out[rel]=await fileToB64(f); return; }
    var rd=entry.createReader(), done=false;
    while(!done){
      var batch=await new Promise(function(res,rej){ rd.readEntries(res,rej); });
      if(!batch.length) break;
      for(var i=0;i<batch.length;i++) await collectDir(batch[i], prefix+entry.name+'/', out);
    }
  }
  async function refresh(){
    if(!ready()) return;
    try { exts=await api.get_extensions() || []; } catch(e){ exts=[]; }
    render();
  }
  function render(){
    var box=$('list'); box.innerHTML='';
    var list=exts.filter(function(x){ return !q || (x.name||'').toLowerCase().indexOf(q)>=0 || (x.id||'').indexOf(q)>=0; });
    if(!list.length){ var e=document.createElement('div'); e.className='empty'; e.textContent= exts.length? '没有匹配的扩展' : '暂无已安装的扩展'; box.appendChild(e); return; }
    list.forEach(function(x){
      var c=document.createElement('div'); c.className='card';
      if(x.icon){ var im=document.createElement('img'); im.src=x.icon; im.alt=''; c.appendChild(im); }
      else { var ni=document.createElement('div'); ni.className='noicon'; ni.textContent='🧩'; c.appendChild(ni); }
      var info=document.createElement('div'); info.className='info';
      var title=document.createElement('div'); title.className='title';
      var b=document.createElement('b'); b.textContent=x.name||'未知'; title.appendChild(b);
      var ver=document.createElement('span'); ver.textContent='v'+(x.version||''); title.appendChild(ver);
      if(x.pinned){ var pin=document.createElement('span'); pin.textContent='· 已固定到工具栏'; title.appendChild(pin); }
      info.appendChild(title);
      var d=document.createElement('div'); d.className='desc'; d.textContent=x.description||''; info.appendChild(d);
      var meta=document.createElement('div'); meta.className='meta'; meta.textContent='ID: '+(x.id||''); info.appendChild(meta);
      var acts=document.createElement('div'); acts.className='acts';
      var bd=document.createElement('button'); bd.className='act'; bd.textContent='ℹ 详细信息';
      bd.onclick=async function(){
        var det=await api.get_extension_details(x.id); var sa=await api.get_extension_site_access(x.id);
        showDetail(x, det, sa);
      }; acts.appendChild(bd);
      var bp=document.createElement('button'); bp.className='act'; bp.textContent='🗜 打包';
      bp.onclick=async function(){ var out=await api.pack_extension(x.id); toast(out?('已保存：'+out):'打包失败'); }; acts.appendChild(bp);
      var brm=document.createElement('button'); brm.className='act'; brm.textContent='🗑 删除';
      brm.onclick=async function(){ var after=await api.remove_extension(x.id); refresh();
        var still=(Array.isArray(after) && after.some(function(e){return e.id===x.id;}));
        toast(still ? '删除失败：'+x.name : '已删除 '+x.name); }; acts.appendChild(brm);
      info.appendChild(acts);
      c.appendChild(info);
      var right=document.createElement('div'); right.className='right';
      var sw=document.createElement('button'); sw.className='sw'+(x.enabled?' on':''); sw.setAttribute('aria-label', x.enabled?'已启用':'已停用');
      sw.onclick=async function(){ await api.set_extension_enabled(x.id, !x.enabled); refresh(); };
      right.appendChild(sw);
      var pk=document.createElement('button'); pk.className='act'; pk.textContent=x.pinned?'取消固定':'固定';
      pk.onclick=async function(){ await api.set_extension_pinned(x.id, !x.pinned); refresh(); };
      right.appendChild(pk);
      c.appendChild(right);
      box.appendChild(c);
    });
  }
  function showDetail(x, det, sa){
    var d=$('detail'); d.innerHTML='';
    var wrap=document.createElement('div'); wrap.className='detail';
    var h=document.createElement('h3'); h.textContent='扩展详情 · '+(x.name||''); wrap.appendChild(h);
    var lines=[];
    if(det){ lines.push('版本：v'+(det.version||'')+' · MV'+(det.manifest_version||'')); if(det.description) lines.push('描述：'+det.description); if(det.permissions && det.permissions.length) lines.push('权限：'+det.permissions.join(', ')); }
    if(sa){ lines.push('站点访问权限：'+(sa.all_sites?'在所有站点上':((sa.hosts||[]).join('、')||'无'))); }
    lines.push('ID：'+(x.id||''));
    lines.forEach(function(t){ var li=document.createElement('div'); li.style.cssText='font-size:13px;color:#4b5563;margin:3px 0'; li.textContent=t; wrap.appendChild(li); });
    var close=document.createElement('button'); close.className='act'; close.textContent='关闭'; close.style.marginTop='8px';
    close.onclick=function(){ d.innerHTML=''; }; wrap.appendChild(close);
    d.appendChild(wrap);
  }
  // 工具条
  $('q').addEventListener('input', function(e){ q=(e.target.value||'').trim().toLowerCase(); render(); });
  $('btnReload').onclick=async function(){ if(api){ await api.reload_extensions(); refresh(); toast('已刷新'); } };
  $('btnDir').onclick=function(){ if(api && api.open_extensions_dir) api.open_extensions_dir(); };
  $('btnPack').onclick=async function(){ if(!exts.length){ toast('没有可打包的扩展'); return; } var out=await api.pack_extension(exts[0].id); toast(out?('已打包：'+out):'打包失败'); };
  $('btnLoadFolder').onclick=function(){ $('fileDir').click(); };
  $('btnLoadCrx').onclick=function(){ $('fileCrx').click(); };
  $('fileDir').onchange=async function(e){
    var files=[].slice.call(e.target.files||[]); if(!files.length) return;
    var map={};
    for(var i=0;i<files.length;i++){ var f=files[i]; var rel=(f.webkitRelativePath||f.name).split('/').slice(1).join('/'); if(!rel) rel=f.name; if(rel.split('/').indexOf('node_modules')>=0) continue; map[rel]=await fileToB64(f); }
    var out=await api.install_extension_folder_b64(map, 'folder-'+Date.now());
    toast(out && out.length ? '已安装并启用' : '安装失败（缺 manifest.json 或路径非法）');
    refresh(); e.target.value='';
  };
  $('fileCrx').onchange=async function(e){
    var f=(e.target.files||[])[0]; if(!f) return;
    var out=await api.install_extension_file_b64(await fileToB64(f));
    toast(out && out.length ? '已安装并启用' : '安装失败（非 CRX3 或缺少 manifest）');
    refresh(); e.target.value='';
  };
  document.querySelectorAll('aside a[data-ext]').forEach(function(a){
    a.onclick=function(ev){ ev.preventDefault(); if(api && api.new_tab) api.new_tab(a.href); };
  });
  // 拖拽
  var drop=$('drop');
  drop.ondragover=function(e){ e.preventDefault(); drop.classList.add('on'); };
  drop.ondragleave=function(){ drop.classList.remove('on'); };
  drop.ondrop=async function(e){
    e.preventDefault(); drop.classList.remove('on');
    var items=[].slice.call((e.dataTransfer && e.dataTransfer.items)||[]);
    var entries=items.map(function(it){ return it.webkitGetAsEntry && it.webkitGetAsEntry(); }).filter(Boolean);
    if(entries.length===1 && entries[0].isDirectory){
      var map={}; await collectDir(entries[0], '', map);
      var out=await api.install_extension_folder_b64(map, 'folder-'+Date.now());
      toast(out && out.length ? '已安装并启用' : '安装失败（缺 manifest.json 或路径非法）'); refresh(); return;
    }
    var f=(e.dataTransfer && e.dataTransfer.files||[])[0]; if(!f) return;
    if(/\.crx$/i.test(f.name||'')){ var o2=await api.install_extension_file_b64(await fileToB64(f)); toast(o2 && o2.length ? '已安装并启用' : '安装失败'); refresh(); }
    else toast('请拖入已解压的扩展文件夹或 .crx 文件');
  };
  // 等桥就绪
  var tries=0;
  (function wait(){ if(ready()){ refresh(); return; } if(++tries<200) setTimeout(wait, 100); })();
})();
</script>
</body>
</html>
"""
