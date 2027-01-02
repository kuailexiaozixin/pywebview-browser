"""注入式浏览器界面：工具栏/标签(组)/收藏夹栏/菜单面板/查找/缩放/右键与悬停菜单。

pywebview 无原生标签条（见技能审计），故 UI 完全由注入 JS 生成；
本脚本经 WebView2 文档起始钩子（AddScriptToExecuteOnDocumentCreated）每页自动执行。
状态经 js_api.get_state() 现取，故一份脚本通用于所有页面。
"""
_CSS = """
<style>
#pwb{position:fixed;top:0;left:0;right:0;z-index:2147483646;font:13px/1.4 "Segoe UI",system-ui,sans-serif;
--chrome:#f3f3f3;--surface:#ffffff;--fg:#1b1b1b;--mut:#616161;--line:#e0e0e0;--hi:#0f6cbd;--tabhover:#e8e8e8;
background:var(--chrome);color:var(--fg);box-shadow:0 1px 3px rgba(0,0,0,.12);text-align:left}
/* 页面样式隔离：注入外壳与页面同处一 DOM 树，页面的裸元素选择器会污染外壳。
   example.com 的 /s.js 注入 svg{display:block;margin:-2.75em auto 0;opacity:.55} 会把工具栏图标上推 18px。
   #pwb svg 的 ID 级优先级 + !important 压制页面裸 svg 规则；组件自身的 ID 级规则仍可覆盖尺寸。 */
#pwb svg{display:inline-block !important;margin:0 !important;padding:0 !important;opacity:1 !important}
#pwb.dark{--chrome:#202020;--surface:#2b2b2b;--fg:#f3f3f3;--mut:#a0a0a0;--line:#3d3d3d;--hi:#4da3ff;--tabhover:#333333}
#pwb-tabstrip{display:flex;align-items:center;gap:2px;padding:6px 4px 0 8px}
#pwb-tabs{flex:1;min-width:0;display:flex;align-items:center;gap:2px;padding:0 4px;overflow-x:auto}
#pwb-tab{display:inline-flex;align-items:center;gap:6px;max-width:200px;padding:6px 10px;border-radius:8px 8px 0 0;
cursor:default;white-space:nowrap;flex:none}
#pwb-tab:hover{background:var(--tabhover)}
#pwb-tab.on{background:var(--surface);box-shadow:0 -1px 2px rgba(0,0,0,.07);color:var(--fg)}
#pwb-tab span{overflow:hidden;text-overflow:ellipsis}
#pwb-tab b{cursor:pointer;font-weight:400;opacity:0;padding:0 2px;border-radius:4px;transition:opacity .1s}
#pwb-tab:hover b,#pwb-tab.on b{opacity:.7}
#pwb-tab b:hover{background:rgba(0,0,0,.1);opacity:1}
#pwb-tab img{width:14px;height:14px;border-radius:2px;flex:none}
.pwb-g{font-style:normal;font-size:10px;padding:1px 5px;border-radius:8px;color:#fff;margin-right:2px}
.pwb-ghdr{display:inline-flex;align-items:center;gap:4px;padding:4px 9px;border-radius:8px;color:#fff;cursor:pointer;
font-size:11px;flex:none;max-width:160px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;opacity:.92}
.pwb-ghdr:hover{opacity:1;box-shadow:0 1px 4px rgba(0,0,0,.2)}
.pwb-ghdr i{font-style:normal;font-size:9px}
#pwb-new{width:28px;height:28px;border:none;background:none;color:var(--fg);cursor:pointer;font-size:16px;border-radius:6px;flex:none}
#pwb-new:hover{background:var(--tabhover)}
#pwb-bar{display:flex;align-items:center;gap:2px;padding:6px 8px;background:var(--surface)}
#pwb-bar>button{width:32px;height:32px;border:none;background:none;color:var(--fg);cursor:pointer;border-radius:6px;
display:inline-flex;align-items:center;justify-content:center;flex:none;padding:0}
#pwb-bar>button:hover:not(:disabled){background:var(--tabhover)}
#pwb-bar>button:disabled{opacity:.35;cursor:default}
/* 商店「安装此扩展」：仅在 Edge/Chrome 商店详情页显示，宽度自适应（含文字标签） */
#pwb-bar>#pwb-storeinstall{width:auto;max-width:150px;padding:0 8px;gap:5px;font-size:12px;font-weight:500;background:var(--hi);color:#fff}
#pwb-bar>#pwb-storeinstall:hover:not(:disabled){background:var(--hi);filter:brightness(.94)}
#pwb-omni{flex:1;display:flex;align-items:center;gap:6px;background:var(--surface);border:1px solid var(--line);
border-radius:999px;padding:0 8px 0 12px;height:32px;box-sizing:border-box;min-width:0}
#pwb-omni:focus-within{border-color:var(--hi);box-shadow:0 0 0 1px var(--hi)}
#pwb-omni-ic{display:inline-flex;color:var(--mut);align-items:center}
#pwb-omni-ic svg{width:14px;height:14px;flex:none}
#pwb-addr{flex:1;border:none;outline:none;background:transparent;color:var(--fg);font-size:13px;padding:0;min-width:0}
#pwb-addr-clear{display:none;border:none;background:none;color:var(--mut);cursor:pointer;padding:3px;border-radius:50%;flex:none}
#pwb-addr-clear:hover{background:var(--tabhover);color:var(--fg)}
#pwb-addr-clear svg{width:12px;height:12px}
#pwb-star{border:none;background:none;cursor:pointer;display:inline-flex;align-items:center;color:var(--mut);padding:3px;border-radius:50%;flex:none}
#pwb-star:hover{background:var(--tabhover);color:var(--fg)}
#pwb-star.on{color:var(--hi)}
#pwb-star.on svg{fill:currentColor}
#pwb-priv{display:none;font-size:11px;padding:1px 6px;border-radius:8px;background:#5c2d91;color:#fff;flex:none}
#pwb-fav{display:none;gap:4px;padding:3px 8px;border-top:1px solid var(--line);overflow-x:auto;white-space:nowrap;background:var(--surface)}
#pwb-fav b{font-weight:400;cursor:pointer;padding:3px 9px;border-radius:6px;font-size:12px;flex:none}
#pwb-fav b:hover{background:var(--tabhover)}
#pwb-find{position:absolute;right:12px;top:100%;margin-top:6px;display:none;align-items:center;gap:6px;background:var(--surface);
border:1px solid var(--line);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.18);padding:6px 8px;z-index:7}
#pwb-find.on{display:flex}
#pwb-findq{width:240px;border:1px solid var(--line);border-radius:8px;padding:3px 9px;font-size:13px;background:var(--surface);color:var(--fg);outline:none}
#pwb-findq:focus{border-color:var(--hi)}
#pwb-findprev,#pwb-findnext,#pwb-findcs{width:24px;height:24px;border:none;background:transparent;color:var(--fg);border-radius:4px;cursor:pointer;font-size:13px;line-height:1;flex-shrink:0}
#pwb-findprev:hover,#pwb-findnext:hover,#pwb-findcs:hover{background:var(--tabhover)}
#pwb-findcs{font-size:11px;font-weight:600}
#pwb-findcs.on{background:var(--hi);color:#fff}
#pwb-pinbar{display:flex;align-items:center;gap:2px}
.pwb-pin{width:26px;height:26px;border:none;background:transparent;border-radius:6px;cursor:pointer;padding:3px;display:inline-flex;align-items:center;justify-content:center}
.pwb-pin:hover{background:var(--tabhover)}
.pwb-pin img{width:16px;height:16px;object-fit:contain}
#pwb-extdrop{border:2px dashed var(--line);border-radius:10px;padding:14px;text-align:center;color:var(--mut);font-size:13px}
#pwb-extdrop.on{border-color:var(--hi);color:var(--fg);background:var(--tabhover)}
#pwb-extpop{position:fixed;z-index:61;display:none;width:340px;max-height:70vh;overflow:auto;background:var(--surface);
border:1px solid var(--line);border-radius:10px;box-shadow:0 12px 32px rgba(0,0,0,.22);padding:6px 0;font-size:13px}
#pwb-extpop.on{display:block}
.pwb-extpop-hd{padding:8px 14px;font-weight:600;color:var(--fg)}
.pwb-extpop-site{display:flex;align-items:center;gap:8px;padding:6px 14px;color:var(--mut);border-bottom:1px solid var(--line);margin-bottom:4px}
.pwb-extpop-site b{color:var(--fg);font-weight:600;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:inline-block;vertical-align:bottom}
.pwb-extpop-site input{margin-left:auto;accent-color:var(--hi)}
.pwb-extpop-row{display:flex;align-items:center;gap:10px;padding:7px 14px}
.pwb-extpop-row:hover{background:var(--tabhover)}
.pwb-extpop-row img,.pwb-extpop-row .noicon{width:20px;height:20px;border-radius:4px;flex:none;object-fit:contain;background:var(--tabhover)}
.pwb-extpop-row .noicon{display:inline-flex;align-items:center;justify-content:center;font-size:12px}
.pwb-extpop-row .meta{flex:1;min-width:0}
.pwb-extpop-row .meta b{display:block;font-weight:500;color:var(--fg);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pwb-extpop-row .meta small{display:block;color:var(--mut);font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pwb-extpop-row .pin,.pwb-extpop-row .more{width:22px;height:22px;border:none;background:transparent;color:var(--mut);cursor:pointer;border-radius:4px;font-size:12px;flex:none}
.pwb-extpop-row .pin:hover,.pwb-extpop-row .more:hover{background:var(--tabhover);color:var(--fg)}
.pwb-extpop-row .pin.on{color:var(--hi)}
.pwb-extpop-row input[type=checkbox]{accent-color:var(--hi);flex:none}
.pwb-extpop-sep{border-top:1px solid var(--line);margin:4px 0}
.pwb-extpop-act{display:block;padding:7px 14px;color:var(--fg);cursor:pointer;border-radius:6px;margin:0 6px}
.pwb-extpop-act:hover{background:var(--tabhover)}
#pwb-drophl{position:fixed;inset:6px;z-index:60;display:none;align-items:center;justify-content:center;pointer-events:none;
border:2px dashed var(--hi);border-radius:12px;background:rgba(70,120,255,.08);font:600 15px system-ui,"Segoe UI";color:var(--fg)}
#pwb-drophl.on{display:flex}
#pwb-findct{font-size:11px;color:var(--mut);min-width:32px;text-align:center;user-select:none}
#pwb-find.nofound #pwb-findq{border-color:#c42b1c}
#pwb-find.nofound #pwb-findct{color:#c42b1c;font-weight:600}
#pwb-menu{position:absolute;top:100%;right:8px;margin-top:4px;width:296px;background:var(--surface);border:1px solid var(--line);
border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.2);padding:6px;display:none;max-height:78vh;overflow:auto;z-index:8}
#pwb-menu.on{display:block}
#pwb-menu a,#pwb-menu label{display:block;padding:7px 10px;color:var(--fg);cursor:pointer;border-radius:6px;font-size:13px}
#pwb-menu a:hover{background:var(--tabhover)}
#pwb-menu label input{accent-color:var(--hi)}
#pwb-menu hr{border:none;border-top:1px solid var(--line);margin:5px 0}
#pwb-panel{position:absolute;top:100%;left:8px;right:8px;margin-top:4px;background:var(--surface);border:1px solid var(--line);
border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.2);padding:10px;max-height:72vh;overflow:auto;display:none;z-index:8}
.pwb-item{padding:6px 8px;border-radius:6px;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pwb-item:hover{background:var(--tabhover)}
.pwb-item small{color:var(--mut);margin-left:8px}
.pwb-act{margin-left:6px;border:1px solid var(--line);background:none;color:var(--fg);border-radius:6px;cursor:pointer;font-size:12px;padding:1px 6px}
.pwb-act:hover{border-color:var(--hi);color:var(--hi)}
#pwb-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-weight:600;padding:0 4px}
#pwb-x{cursor:pointer;padding:0 6px;font-weight:400;border-radius:4px}
#pwb-x:hover{background:var(--tabhover)}
#pwb-ctx{position:fixed;z-index:2147483647;background:var(--surface);color:var(--fg);border:1px solid var(--line);
border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.22);padding:4px;display:none;min-width:184px}
#pwb-ctx div{padding:6px 10px;border-radius:5px;cursor:pointer;white-space:nowrap;font-size:13px}
#pwb-ctx div:hover{background:var(--tabhover)}
#pwb-hover{position:fixed;z-index:2147483647;background:var(--surface);color:var(--fg);border:1px solid var(--line);
border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.22);padding:8px 10px;display:none;max-width:420px;
font:12px "Segoe UI",system-ui;pointer-events:none}
#pwb-hover b{display:block;margin-bottom:2px}
#pwb-hover small{color:var(--mut);word-break:break-all}
#pwb-addr::placeholder,#pwb-findq::placeholder{color:var(--mut)}
#pwb-sugg{position:absolute;top:100%;left:8px;right:8px;margin-top:2px;display:none;background:var(--surface);border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.18);max-height:260px;overflow:auto;z-index:9}
#pwb-sugg div{padding:6px 10px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}
#pwb-sugg div small{color:var(--mut);margin-left:8px;font-size:11px}
#pwb-sugg div.sel{background:var(--tabhover)}
#pwb mark{background:#ffd54a;color:#1b1b1b;padding:0 1px;border-radius:2px}
#pwb button:focus,#pwb [tabindex]:focus,#pwb a:focus,#pwb input:focus,#pwb select:focus{outline:2px solid var(--hi);outline-offset:1px}
#pwb button:focus-visible,#pwb [tabindex]:focus-visible,#pwb a:focus-visible,#pwb input:focus-visible,#pwb select:focus-visible{outline:2px solid var(--hi);outline-offset:1px}
.pwb-item.sel{background:var(--tabhover);outline:1px solid var(--hi);outline-offset:-1px}
#pwb-main{position:relative}
#pwb.vtabs #pwb-tabs{position:fixed;left:0;top:0;bottom:0;width:196px;padding:8px 6px;flex-direction:column;
align-items:stretch;gap:2px;overflow-y:auto;overflow-x:hidden;background:var(--chrome);border-right:1px solid var(--line);z-index:2147483646}
#pwb-tabs::-webkit-scrollbar{height:5px}
#pwb-tabs::-webkit-scrollbar-thumb{background:var(--mut);border-radius:3px}
#pwb-tabs::-webkit-scrollbar-track{background:transparent}
#pwb.vtabs #pwb-main{margin-left:196px}
#pwb.vtabs #pwb-tab{max-width:none;width:100%;border-radius:6px;padding:7px 9px}
#pwb.vtabs #pwb-tab.on{background:var(--surface);box-shadow:0 1px 2px rgba(0,0,0,.08)}
#pwb.vtabs #pwb-new{width:100%;height:32px;text-align:left;padding:0 9px;border-radius:6px;border:1px dashed var(--line);margin-top:4px;flex:none}
#pwb.vtabs #pwb-new::after{content:'新建标签页';font-size:13px;margin-left:4px}
#pwb-loadbar{position:fixed;top:0;left:0;right:0;height:3px;z-index:2147483647;display:none;background:linear-gradient(90deg,transparent,var(--hi),transparent);background-size:200% 100%;animation:pwbl 1s linear infinite}
#pwb-loadbar.on{display:block}
@keyframes pwbl{0%{background-position:200% 0}100%{background-position:-200% 0}}
#pwb-toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--surface);color:var(--fg);border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);padding:8px 14px;font-size:13px;z-index:2147483647;display:none;max-width:60vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#pwb-toast.on{display:block}
#pwb-tabsearch{width:180px;height:24px;border:1px solid var(--line);border-radius:6px;padding:0 8px;font-size:12px;background:var(--surface);color:var(--fg);outline:none;display:none;margin:0 4px}
#pwb-tabsearch.on{display:block}
#pwb-tabsearchbtn{width:24px;height:24px;border:none;background:none;color:var(--mut);cursor:pointer;border-radius:6px;flex:none}
#pwb-tabsearchbtn:hover{background:var(--tabhover)}
.pwb-ext-panel{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}
.pwb-ext-card{white-space:normal;overflow:visible;text-overflow:clip;display:flex;flex-direction:column;gap:6px;padding:10px;border:1px solid var(--line);border-radius:8px}
.pwb-ext-card:hover{background:var(--tabhover)}
.card-header{display:flex;justify-content:space-between;align-items:center;gap:6px}
.card-title{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.card-version{font-size:12px;color:var(--mut);flex:none}
.card-status{align-self:flex-start;font-size:11px;padding:1px 8px;border-radius:8px;background:var(--tabhover);color:var(--fg)}
.card-status.enabled{background:var(--hi);color:#fff}
.card-status.disabled{background:var(--mut);color:#fff}
.pwb-ext-card small{color:var(--mut);margin:0;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#pwb-sidebar{position:fixed;right:0;top:0;bottom:0;width:44px;background:var(--chrome);border-left:1px solid var(--line);
  display:none;flex-direction:column;align-items:center;gap:4px;padding:10px 0;z-index:2147483646;overflow:hidden;box-shadow:-2px 0 8px rgba(0,0,0,.05)}
#pwb-sidebar.on{display:flex}
#pwb-sidebar button{width:32px;height:32px;border:0;border-radius:6px;background:transparent;color:var(--fg);cursor:pointer;
  font-size:15px;line-height:1;display:flex;align-items:center;justify-content:center}
#pwb-sidebar button:hover{background:var(--tabhover)}
#pwb-sidebar .pwb-sb-sep{width:24px;height:1px;background:var(--line);margin:4px 0}
</style>
"""

# 注入时以 <style> 元素的 textContent 挂载，故剥离标签本身（否则 CSS 解析器把
# "<style>" 当成选择器文本，position:fixed 等规则全部失效 → 工具栏掉进页面流里）。
_CSS = _CSS.replace("<style>", "").replace("</style>", "")

_HTML = """
<div id="pwb">
  <div id="pwb-loadbar"></div>
  <div id="pwb-sidebar">
    <button data-act="sbsearch" title="搜索 (Ctrl+K)" aria-label="侧边栏搜索"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></button>
    <button data-act="bm" title="书签" aria-label="侧边栏书签"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 3l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.8 6.2 20.9l1.1-6.5L2.6 9.8l6.5-.9z"/></svg></button>
    <button data-act="hist" title="历史" aria-label="侧边栏历史"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg></button>
    <button data-act="dl" title="下载" aria-label="侧边栏下载"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0l-4-4m4 4l4-4"/><path d="M4 21h16"/></svg></button>
    <button data-act="ext" title="扩展" aria-label="侧边栏扩展"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M20.5 11H19V7a2 2 0 0 0-2-2h-4V3.5a2.5 2.5 0 0 0-5 0V5H4a2 2 0 0 0-2 2v3.8h1.5a2.7 2.7 0 0 1 0 5.4H2V20a2 2 0 0 0 2 2h3.8v-1.5a2.7 2.7 0 0 1 5.4 0V22H17a2 2 0 0 0 2-2v-4h1.5a2.5 2.5 0 0 0 0-5z"/></svg></button>
    <span class="pwb-sb-sep"></span>
    <button data-act="sbclose" title="关闭侧边栏" aria-label="关闭侧边栏"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
  </div>
  <div id="pwb-tabstrip">
    <div id="pwb-tabs"></div>
  </div>
  <div id="pwb-toast"></div>
  <div id="pwb-main">
  <div id="pwb-bar">
    <button data-act="back" title="后退 (Alt+←)" aria-label="后退"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg></button>
    <button data-act="fwd" title="前进 (Alt+→)" aria-label="前进"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18l6-6-6-6"/></svg></button>
    <button data-act="reload" title="刷新 (F5)" aria-label="刷新"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg></button>
    <button data-act="home" title="主页" aria-label="主页"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/></svg></button>
    <span id="pwb-priv" title="隐私模式：不记录历史">🕶 隐私</span>
    <div id="pwb-omni">
      <span id="pwb-omni-ic" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></span>
      <input id="pwb-addr" data-act="addr" spellcheck="false" placeholder="搜索或输入网址" aria-label="地址栏" autocomplete="off">
      <button id="pwb-addr-clear" data-act="addrclear" aria-label="清除地址"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
    </div>
    <div id="pwb-sugg" role="listbox"></div>
    <button data-act="storeinstall" id="pwb-storeinstall" title="安装此扩展" aria-label="安装此扩展" style="display:none"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M20.5 11H19V7a2 2 0 0 0-2-2h-4V3.5a2.5 2.5 0 0 0-5 0V5H4a2 2 0 0 0-2 2v3.8h1.5a2.7 2.7 0 0 1 0 5.4H2V20a2 2 0 0 0 2 2h3.8v-1.5a2.7 2.7 0 0 1 5.4 0V22H17a2 2 0 0 0 2-2v-4h1.5a2.5 2.5 0 0 0 0-5z"/></svg><span>安装此扩展</span></button>
    <button data-act="star" id="pwb-star" title="收藏此页 (Ctrl+D)" aria-label="收藏此页"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 3l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.8 6.2 20.9l1.1-6.5L2.6 9.8l6.5-.9z"/></svg></button>
    <span id="pwb-pinbar" aria-label="已固定扩展"></span>
    <button data-act="menu" title="菜单" aria-label="菜单"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/></svg></button>
  </div>
  <div id="pwb-fav"></div>
  <div id="pwb-find"><button id="pwb-findprev" aria-label="上一个">↑</button><input id="pwb-findq" aria-label="页内查找" placeholder="在页面中查找"><span id="pwb-findct"></span><button id="pwb-findnext" aria-label="下一个">↓</button><button id="pwb-findcs" aria-label="区分大小写" title="区分大小写">Aa</button></div>
  <div id="pwb-extpop" role="dialog" aria-label="扩展">
    <div class="pwb-extpop-hd">扩展</div>
    <div class="pwb-extpop-site"><span id="pwb-extpop-sitedot"></span><span>允许在 <b id="pwb-extpop-host"></b> 使用扩展</span><input type="checkbox" id="pwb-extpop-siteallow" aria-label="允许在此站点使用扩展" checked></div>
    <div id="pwb-extpop-list"></div>
    <div class="pwb-extpop-sep"></div>
    <a class="pwb-extpop-act" data-act="extmanage">⚙ 管理扩展</a>
    <a class="pwb-extpop-act" data-act="extstoreedge">🏪 获取 Microsoft Edge 扩展</a>
    <a class="pwb-extpop-act" data-act="extstorechrome">🏪 获取 Chrome 扩展</a>
    <a class="pwb-extpop-act" data-act="extcrxsoso">🔎 CRX 搜索（crxsoso.com）</a>
  </div>
  <div id="pwb-drophl" aria-hidden="true">释放以打开</div>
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
    <a data-act="devtools">🛠 开发者工具 (F12)</a>
    <a data-act="split">◫ 分屏</a>
    <a data-act="sidebar">▤ 侧边栏 (Ctrl+Shift+S)</a>
    <a data-act="priv">🕶 隐私模式</a>
    <a data-act="clear">清除历史</a>
    <a data-act="cleardata">🧹 清除 Cookie 与缓存</a>
    <a data-act="reopen">↩ 重新打开关闭的标签页</a>
    <a data-act="keys">⌨ 快捷键一览</a>
    <a data-act="about">关于 PyWebView Browser</a>
    <hr>
    <label><input type="checkbox" data-act="dark" aria-label="深色模式"> 深色模式</label>
    <label><input type="checkbox" id="pwb-favtoggle" aria-label="显示收藏夹栏"> 显示收藏夹栏 (Ctrl+Shift+B)</label>
    <label><input type="checkbox" id="pwb-vtabstoggle" aria-label="垂直标签页"> 垂直标签页</label>
    <label><input type="checkbox" id="pwb-lowmemtoggle" aria-label="低内存模式"> 低内存模式（重启生效）</label>
    <label><input type="checkbox" id="pwb-adblocktoggle" aria-label="广告拦截"> 广告/追踪拦截</label>
    <label><input type="checkbox" id="pwb-pwautosavetoggle" aria-label="密码自动保存"> 密码自动保存</label>
    <label><input type="checkbox" id="pwb-autofilltoggle" aria-label="自动填充"> 表单自动填充</label>
    <label>跟踪防护 <select id="pwb-trackingselect" aria-label="跟踪防护级别">
      <option value="off">关闭</option>
      <option value="basic">基本</option>
      <option value="balanced" selected>平衡（推荐）</option>
      <option value="strict">严格</option>
    </select></label>
    <label>主页 <input type="text" id="pwb-home" aria-label="主页地址" style="width:70%"></label>
    <label>搜索 <select id="pwb-engine" aria-label="搜索引擎"></select></label>
  </div>
  <div id="pwb-panel">
    <div id="pwb-head"><span id="pwb-title"></span><span id="pwb-x" role="button" tabindex="0" aria-label="关闭面板" title="关闭 (Esc)">✕</span></div>
    <div id="pwb-items"></div>
  </div>
  <div id="pwb-ctx"></div>
  <div id="pwb-hover"></div>
  </div>
</div>
"""

_JS = r"""
(async function(){
  if(window.top!==window.self) return;  // 顶层 frame 守卫：iframe/子 frame 不再重复注入外壳（页内 iframe 不被顶开）
  if(window.__pwb_injected) return; window.__pwb_injected=true;
  // Trusted Types 兜底：注册 defaultPolicy，使字符串赋 innerHTML/scriptSrc 等
  // sink 时自动过策略（恒等转换）。修复 pywebview 桥接 api.js 在商店页
  // （require-trusted-types-for）崩溃 → window.pywebview 未定义 → 外壳无状态。
  try{ if(window.trustedTypes&&trustedTypes.defaultPolicy===null){
    trustedTypes.defaultPolicy=trustedTypes.createPolicy('pwb-default',{createHTML:s=>s,createScript:s=>s});
  } }catch(e){}
  // 页面 CSP 可能禁止 defaultPolicy（实测 Chrome 应用商店上 trustedTypes.defaultPolicy 仍为 null），
  // 此时 DOMParser.parseFromString / setHTMLUnsafe 直接传字符串会抛 TypeError: requires 'TrustedHTML'。
  // 用命名策略的 createHTML() 包装即可通过；无 Trusted Types 的页面原样返回字符串。
  var _pwbTTPolicy=null;
  function _pwbTrust(html){
    try{
      if(window.trustedTypes){
        if(!_pwbTTPolicy){ _pwbTTPolicy=trustedTypes.createPolicy('pwb-html',{createHTML:s=>s,createScript:s=>s}); }
        return _pwbTTPolicy.createHTML(html);
      }
    }catch(e){}
    return html;
  }
  // 尽早插入外壳（不等桥接）：head 一出现即注入 CSS，body 一出现即注入工具栏并以 rAF 快轮询
  // 缩短导航/切标签时无工具栏的白屏窗口（闪烁根因）。
  function _pwbMount(el, html, prepend){
    try{
      var tmp=document.createElement('div');
      if(typeof tmp.setHTMLUnsafe==='function'){
        tmp.setHTMLUnsafe(_pwbTrust(html));
        var frag=document.createDocumentFragment();
        while(tmp.firstChild) frag.appendChild(tmp.firstChild);  // appendChild 移动节点（非 importNode 克隆），循环必收敛
        if(prepend) el.insertBefore(frag, el.firstChild); else el.appendChild(frag);
        return;
      }
    }catch(e){}
    var doc=new DOMParser().parseFromString(_pwbTrust('<body>'+html+'</body>'),'text/html');
    var frag2=document.createDocumentFragment();
    [].slice.call(doc.body.childNodes).forEach(function(n){ frag2.appendChild(document.importNode(n,true)); });
    if(prepend) el.insertBefore(frag2, el.firstChild); else el.appendChild(frag2);
  }
  function _pwbSetHTML(el, html){ el.textContent=''; if(!html) return; _pwbMount(el, html, false); }
  // SVG 片段需以 SVG 命名空间解析（HTML 解析器产出的 <rect> 在 SVG 中不生效）
  function _pwbSetSVG(el, html){
    while(el.firstChild) el.removeChild(el.firstChild);
    try{
      var tmp=document.createElement('div');
      if(typeof tmp.setHTMLUnsafe==='function'){
        tmp.setHTMLUnsafe(_pwbTrust('<svg xmlns="http://www.w3.org/2000/svg">'+html+'</svg>'));
        var svg=tmp.firstElementChild;
        if(svg){ while(svg.firstChild) el.appendChild(svg.firstChild); return; }  // 移动节点，循环收敛
      }
    }catch(e){}
    var doc=new DOMParser().parseFromString(_pwbTrust('<svg xmlns="http://www.w3.org/2000/svg">'+html+'</svg>'),'image/svg+xml');
    [].slice.call(doc.documentElement.childNodes).forEach(function(n){ el.appendChild(document.importNode(n,true)); });
  }
  // Shadow DOM 宿主：外壳放进独立 shadow root（页面 CSS 渗不进、CSP style-src 也拦不住 adoptedStyleSheets）
  let de=null;
  for(let i=0;i<100 && !de;i++){ de=document.documentElement; if(!de) await new Promise(r=>setTimeout(r,16)); }
  let host=null, sr=null;
  if(de){
    host=document.createElement('div');
    host.id='pwb-host';
    host.style.cssText='all:initial;position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;overflow:visible';
    de.appendChild(host);
    sr=host.attachShadow({mode:'open'});
    window.__pwbSR=sr;
    try{
      if(typeof CSSStyleSheet==='function' && sr.adoptedStyleSheets!==undefined){
        const sh=new CSSStyleSheet(); sh.replaceSync(`__CSS__`); sr.adoptedStyleSheets=[sh];
      }else throw 0;
    }catch(e){ const st=document.createElement('style'); st.textContent=`__CSS__`; sr.appendChild(st); }
    try{ _pwbMount(sr, `__HTML__`, true); }catch(e){}  // 挂载失败不中止后续初始化（自愈定时器会重挂）
  }
  // 页面让位改用 documentElement 上的 CSS 变量（--pwb-top/--pwb-left），不再抢占 body 的 padding（站点原 padding 原样保留）
  try{
    if(typeof CSSStyleSheet==='function'){ const ds=new CSSStyleSheet(); ds.replaceSync(':root{padding-top:var(--pwb-top,0px);padding-left:var(--pwb-left,0px)}'); document.adoptedStyleSheets=[...document.adoptedStyleSheets, ds]; }
    else { const st=document.createElement('style'); st.textContent=':root{padding-top:var(--pwb-top,0px);padding-left:var(--pwb-left,0px)}'; (document.head||de).appendChild(st); }
  }catch(e){}
  const $=s=>sr.querySelector(s);
  const $id=id=>sr.getElementById(id);
  const _et=e=>{const p=e.composedPath?e.composedPath():[]; return p.length?p[0]:e.target;};
  // 重挂档：SPA 整页重写删掉宿主/外壳时自动重插
  if(host){
    new MutationObserver(()=>{
      if(!host.isConnected && document.documentElement) document.documentElement.appendChild(host);
      if(sr && !$id('pwb')) _pwbMount(sr, `__HTML__`, true);
    }).observe(document.documentElement,{childList:true});
    if(sr) new MutationObserver(()=>{ if(!$id('pwb')) _pwbMount(sr, `__HTML__`, true); }).observe(sr,{childList:true});
    // 兜底自愈：初始挂载失败或被重型 SPA 清空后（空 shadow root 无变更→上面两个 observer 不触发），前 15s 定时重挂
    let heal=0; const h=setInterval(()=>{ if(!host.isConnected&&document.documentElement) document.documentElement.appendChild(host); if(sr&&!$id('pwb')) _pwbMount(sr, `__HTML__`, true); if((sr&&$id('pwb'))||++heal>21) clearInterval(h); }, 700);
  }
  if(sr) try{ document.documentElement.style.setProperty('--pwb-top', Math.ceil($id('pwb').getBoundingClientRect().height+4)+'px'); }catch(e){}
  try{
  let api=null;
  for(let i=0;i<900 && !api;i++){
    const p=window.pywebview&&window.pywebview.api;
    if(p&&typeof p.get_state==='function') api=p;
    if(!api) await new Promise(r=>setTimeout(r,30));
  }
  if(!api) return;
  // 收紧 window.pywebview.api：外部站点拿不到完整桥接面（外壳闭包持有原始引用不受影响），本机内建页保留
  try{
    const _h=location.hostname||'', _p=location.protocol;
    const _internal=_h==='127.0.0.1'||_h==='localhost'||_p==='pwb:'||_p==='about:';
    if(!_internal && window.pywebview && window.pywebview.api===api) window.pywebview.api=Object.create(null);
  }catch(e){}
  const root=$id('pwb');
  const tabsEl=$('#pwb-tabs'), addr=$('#pwb-addr'), menu=$('#pwb-menu'), fav=$('#pwb-fav');
  const panel=$id('pwb-panel'), panelItems=$('#pwb-items'), findBar=$('#pwb-find'), findQ=$('#pwb-findq');
  const ctx=$('#pwb-ctx'), hover=$('#pwb-hover');
  let state={tabs:[],active:0,can_back:false,can_forward:false,url:'',title:'',private:false,favicon:'',audio:false};
  let bookmarks=[]; let hist=[];
  const GCOLORS=['#d13438','#ff8c00','#107c10','#0078d4','#5c2d91','#e3008c','#00b7c3','#8764b8'];
  function favOn(){ try{ return localStorage.getItem('pwb_favbar')!=='0'; }catch(e){ return true; } }
  function syncPad(){
    const vt=root.classList.contains('vtabs');
    const main=$id('pwb-main');
    const h=(vt&&main)?main.getBoundingClientRect().height:root.getBoundingClientRect().height;
    document.documentElement.style.setProperty('--pwb-top', Math.ceil(h+4)+'px');
    document.documentElement.style.setProperty('--pwb-left', vt?'200px':'0px');
  }

  // 商店「直接安装」：识别 Edge/Chrome 商店详情页的扩展 ID（32 位 a-p），供工具栏「安装此扩展」按钮调用。
  // WebView2 无法执行 Edge 内部 ms-edge:addoninstaller，商店「获取」按钮因此显示"不兼容"；
  // 但官方 CRX 端点（edge.microsoft.com / update2/crx）可按 ID 下载 .crx，走既有安装管线即可装入本浏览器。
  function pwbStoreTarget(){
    try{
      var u=location.href, m;
      if(/(^|\.)microsoftedge\.microsoft\.com/i.test(location.hostname)){
        m=/\/addons\/detail\/[^\/]+\/([a-p]{32})/i.exec(u);
        if(m) return {id:m[1], store:'edge'};
      }
      if(/(^|\.)chromewebstore\.google\.com/i.test(location.hostname)){
        m=/\/detail\/[^\/]+\/([a-p]{32})/i.exec(u);
        if(m) return {id:m[1], store:'chrome'};
      }
      return null;
    }catch(e){ return null; }
  }

  function showHover(e, t){
    _pwbSetHTML(hover,'<b></b><small></small>');
    hover.querySelector('b').textContent=t.title||t.url;
    hover.querySelector('small').textContent=t.url;
    const r=e.currentTarget.getBoundingClientRect();
    hover.style.left=Math.max(4,Math.min(r.left,innerWidth-430))+'px';
    hover.style.top=(r.bottom+6)+'px';
    hover.style.display='block';
  }
  function hideHover(){ hover.style.display='none'; }
  function showCtx(x,y,items){
    ctx.textContent='';
    items.forEach(it=>{
      const d=document.createElement('div'); d.textContent=it.label; d.setAttribute('role','menuitem');
      d.onclick=(ev)=>{ ev.stopPropagation(); hideCtx(); it.fn && it.fn(); };
      ctx.appendChild(d);
    });
    ctx.style.left=Math.max(4,Math.min(x,innerWidth-200))+'px';
    ctx.style.top=Math.max(4,Math.min(y,innerHeight-30*items.length-10))+'px';
    ctx.style.display='block';
  }
  function hideCtx(){ ctx.style.display='none'; }
  async function renameActiveTab(){
    const i=state.active, t=state.tabs[i];
    if(!t) return;
    const n=window.prompt('重命名标签', t.title||t.url);
    if(typeof n==='string'){ state=await api.rename_tab(i,n); render(); }
  }

  function renderFav(){
    fav.textContent='';
    const show=favOn() && bookmarks.length>0 && !state.private;
    fav.style.display=show?'flex':'none';
    if(!show) return;
    bookmarks.forEach((b,idx)=>{
      const el=document.createElement('b'); el.textContent=b.title||b.url; el.title=b.url;
      el.draggable=true;
      el.onclick=()=>api.navigate(b.url);
      el.onauxclick=(e)=>{ if(e.button===1){ e.preventDefault(); api.new_tab(b.url).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); } };
      el.ondragstart=(e)=>{ try{ e.dataTransfer.setData('text/plain', String(idx)); e.dataTransfer.effectAllowed='move'; }catch(_){} };
      el.ondragover=(e)=>{ e.preventDefault(); };
      el.ondrop=async (e)=>{
        e.preventDefault();
        let from=-1; try{ from=parseInt(e.dataTransfer.getData('text/plain'),10); }catch(_){}
        if(from>=0 && from!==idx && await api.reorder_bookmark(from, idx)) await refreshBookmarks();
      };
      fav.appendChild(el);
    });
  }
  function nextGroup(){
    const names=[...new Set(state.tabs.map(t=>t.group).filter(Boolean))];
    const n=names.length+1;
    return {name:'组'+n, color:GCOLORS[(n-1)%GCOLORS.length]};
  }
  function render(){
    tabsEl.textContent='';
    const collapsed={}; try{ Object.assign(collapsed, JSON.parse(localStorage.getItem('pwb_tgcollapsed')||'{}')); }catch(e){}
    const seenGroups={};
    [...state.tabs].map((t,i)=>({t,i})).sort((a,b)=>(b.t.pinned?1:0)-(a.t.pinned?1:0)).forEach(({t,i})=>{
      if(t.group && collapsed[t.group] && i===state.active) delete collapsed[t.group];  // 活动标签所在组自动展开
      if(!t.pinned && t.group && !seenGroups[t.group]){
        seenGroups[t.group]=1;
        const hdr=document.createElement('div'); hdr.className='pwb-ghdr';
        hdr.style.background=t.color||'#888';
        const nm=document.createElement('span'); nm.textContent=t.group; hdr.appendChild(nm);
        const ar=document.createElement('i'); ar.textContent=collapsed[t.group]?'▸':'▾'; hdr.appendChild(ar);
        const n=state.tabs.filter(x=>x.group===t.group).length;
        hdr.title=t.group+'（'+n+' 个标签页，点击折叠/展开）';
        hdr.setAttribute('aria-label','标签组 '+t.group+'，'+n+' 个标签页');
        hdr.onclick=()=>{ collapsed[t.group]=!collapsed[t.group]; try{ localStorage.setItem('pwb_tgcollapsed', JSON.stringify(collapsed)); }catch(e){} render(); };
        hdr.oncontextmenu=(e)=>{ e.preventDefault(); e.stopPropagation();
          const gi=state.tabs.map((x,xi)=>({x,xi})).filter(({x})=>x.group===t.group).sort((a,b)=>b.xi-a.xi);
          showCtx(e.clientX,e.clientY,[
            {label:'关闭组“'+t.group+'”', fn:async()=>{ for(const {xi} of gi){ await api.close_tab(xi); } render(); }},
            {label:'取消分组', fn:async()=>{ for(const {x} of gi){ await api.set_group(state.tabs.indexOf(x),'',''); } render(); }},
          ]); };
        tabsEl.appendChild(hdr);
      }
      if(!t.pinned && t.group && collapsed[t.group]) return;
      const el=document.createElement('div');
      el.id='pwb-tab'; el.setAttribute('role','tab'); el.tabIndex=0;
      el.setAttribute('aria-selected', i===state.active?'true':'false');
      if(i===state.active) el.className='on';
      if(t.pinned){ const p=document.createElement('span'); p.textContent='📌'; p.title='已固定'; p.setAttribute('aria-label','已固定'); el.appendChild(p); }
      if(t.group){ const g=document.createElement('i'); g.className='pwb-g'; g.style.background=t.color||'#888'; g.textContent=t.group; el.appendChild(g); }
      if(i===state.active && state.favicon){ const im=document.createElement('img'); im.src=state.favicon; im.alt=''; el.appendChild(im); }
      if(i===state.active && state.audio){ const au=document.createElement('span'); au.textContent='🔊'; au.title='正在播放音频'; el.appendChild(au); }
      if(t.muted){ const mu=document.createElement('span'); mu.textContent='🔇'; mu.title='已静音'; mu.setAttribute('aria-label','已静音'); el.appendChild(mu); }
      const sp=document.createElement('span'); sp.textContent=t.title||t.url; el.appendChild(sp);
      const x=document.createElement('b'); x.textContent='×'; x.setAttribute('aria-label','关闭标签页'); x.title='关闭标签页'; el.appendChild(x);
      sp.onclick=()=>api.activate_tab(i);
      x.onclick=(e)=>{ e.stopPropagation(); api.close_tab(i).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); };
      el.oncontextmenu=(e)=>{
        e.preventDefault(); e.stopPropagation();
        hideHover();  // 收悬停卡片，避免与右键菜单重叠遮挡点击
        const items=[{label:'复制标签页', fn:async()=>{ state=await api.duplicate_tab(i); render(); }},
                     {label:'关闭标签', fn:()=>api.close_tab(i)},
                     {label:'复制标签页地址', fn:()=>copy(t.url)},
                     {label:'关闭其他标签页', fn:()=>api.close_other_tabs(i)},
                     {label:'关闭右侧标签页', fn:async()=>{ state=await api.close_tabs_right(i); render(); }},
                     {label:'向左移动标签', fn:async()=>{ state=await api.move_tab(i,-1); render(); }},
                     {label:'向右移动标签', fn:async()=>{ state=await api.move_tab(i,1); render(); }}];
        if(t.pinned) items.push({label:'取消固定标签', fn:async()=>{ state=await api.set_tab_pinned(i,false); render(); }});
        else items.push({label:'固定标签', fn:async()=>{ state=await api.set_tab_pinned(i,true); render(); }});
        items.push({label:t.muted?'取消静音':'静音标签', fn:async()=>{ state=await api.set_tab_muted(i,!t.muted); render(); }});
        if(t.group) items.push({label:'移出分组“'+t.group+'”', fn:async()=>{ state=await api.set_group(i,'',''); render(); }});
        else items.push({label:'加入新分组', fn:async()=>{ const g=nextGroup(); state=await api.set_group(i,g.name,g.color); render(); }});
        items.push({label:'重命名标签', fn:async()=>{ const n=window.prompt('重命名标签', t.title||t.url); if(typeof n==='string'){ state=await api.rename_tab(i,n); render(); } }});
        showCtx(e.clientX,e.clientY,items);
      };
      el.onmouseenter=(e)=>showHover(e,t);
      el.onmouseleave=hideHover;
      el.onauxclick=(e)=>{ if(e.button===1){ e.preventDefault(); api.close_tab(i).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); } };
      el.draggable=true;
      el.ondragstart=(e)=>{ try{ e.dataTransfer.setData('text/plain','tab:'+i); e.dataTransfer.effectAllowed='move'; }catch(_){} };
      el.ondragover=(e)=>{ e.preventDefault(); };
      el.ondrop=async (e)=>{ e.preventDefault(); let from=-1; try{ const d=e.dataTransfer.getData('text/plain')||''; if(d.indexOf('tab:')===0) from=parseInt(d.slice(4),10); }catch(_){} if(from>=0&&from!==i){ const st=await api.reorder_tab(from,i); if(st){ state=Object.assign(state,st); render(); } } };
      tabsEl.appendChild(el);
    });
    const actEl=tabsEl.querySelector('.on');
    if(actEl&&actEl.scrollIntoView){ try{ actEl.scrollIntoView({block:'nearest',inline:'nearest'}); }catch(e){} }
    const plus=document.createElement('button'); plus.id='pwb-new'; plus.textContent='＋'; plus.title='新建标签 (Ctrl+T)'; plus.setAttribute('aria-label','新建标签页');
    plus.onclick=()=>{ api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); };
    tabsEl.appendChild(plus);
    const tsBtn=document.createElement('button'); tsBtn.id='pwb-tabsearchbtn'; tsBtn.textContent='🔍'; tsBtn.title='搜索标签页'; tsBtn.setAttribute('aria-label','搜索标签页');
    const ts=document.createElement('input'); ts.id='pwb-tabsearch'; ts.type='text'; ts.placeholder='搜索标签页';
    ts.oninput=()=>{ const q=ts.value.trim().toLowerCase(); [...tabsEl.querySelectorAll('#pwb-tab')].forEach((t,i)=>{ const txt=(t.textContent||'').toLowerCase(); t.style.display=(!q||txt.includes(q))?'':'none'; }); };
    ts.onkeydown=(e)=>{ e.stopPropagation();
      if(e.key==='Enter'){ const first=[...tabsEl.querySelectorAll('#pwb-tab')].find(t=>t.style.display!=='none'); if(first) first.querySelector('span').click(); }
      if(e.key==='Escape'){ ts.value=''; ts.classList.remove('on'); tsBtn.style.display='none'; [...tabsEl.querySelectorAll('#pwb-tab')].forEach(t=>t.style.display=''); } };
    tsBtn.onclick=(e)=>{ e.stopPropagation(); const on=ts.classList.toggle('on'); tsBtn.style.display=on?'none':'block'; if(on) ts.focus(); };
    tabsEl.appendChild(tsBtn); tabsEl.appendChild(ts);
    tabsEl.ondblclick=(e)=>{ if(e.target===tabsEl) api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); };
    if(sr.activeElement!==addr) addr.value=state.url;
    const ac=$id('pwb-addr-clear');
    if(ac){ const has=!!addr.value; ac.style.display=(has&&sr.activeElement!==addr)?'inline-flex':'none';
      ac.onclick=(e)=>{ e.preventDefault(); addr.value=''; addr.focus(); sugg.style.display='none'; }; }
    addr.placeholder=(state.start&&state.url===state.start)?'搜索或输入网址':'';
    const ic=$id('pwb-omni-ic');
    if(ic){ const u=state.url||''; const lock=ic.querySelector('svg');
      if(u.startsWith('https://')) _pwbSetSVG(lock,'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/><rect x="9" y="10" width="6" height="5" rx="1"/>');
      else if(u.startsWith('http://')) _pwbSetSVG(lock,'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7-4.2"/><path d="M16 11V7a4 4 0 0 0-7-4.2"/>');
      else _pwbSetSVG(lock,'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>'); }
    $('[data-act=back]').disabled=!state.can_back;
    $('[data-act=fwd]').disabled=!state.can_forward;
    $('#pwb-priv').style.display=state.private?'inline-block':'none';
    const star=$('#pwb-star');
    if(star){ const cur=state.start&&state.url===state.start?'pwb://newtab':state.url; const on=bookmarks.some(b=>b.url===cur); star.classList.toggle('on',on); star.title=on?'取消收藏 (Ctrl+D)':'收藏此页 (Ctrl+D)'; }
    const ft=$('#pwb-favtoggle'); if(ft) ft.checked=favOn();
    renderFav();
    const sinst=$('#pwb-storeinstall');
    if(sinst){ const st=pwbStoreTarget(); sinst.style.display=st?'inline-flex':'none'; if(st) sinst.title='安装「'+(location.hostname||'')+'」扩展到此浏览器'; }
    syncPad();
    const lb=$id('pwb-loadbar'); if(lb) lb.classList.toggle('on', !!state.loading);
    if(sbEl) applySidebar();
  }
  window.__pwb_sync=s=>{Object.assign(state,s);render();};

  let panelSel=-1;
  function movePanelSel(delta){
    const rows=[...panelItems.querySelectorAll('.pwb-row')];
    if(!rows.length) return;
    const clickable=rows.filter(r=>!r.classList.contains('pwb-header'));
    if(!clickable.length) return;
    let idx;
    if(panelSel<0){
      idx = delta>0 ? 0 : clickable.length-1;
    } else {
      const cur = clickable.indexOf(rows[panelSel]);
      idx = cur<0 ? 0 : cur;
      idx = (idx+delta+clickable.length)%clickable.length;
    }
    panelSel=rows.indexOf(clickable[idx]);
    rows.forEach((el,i)=>el.classList.toggle('sel', i===panelSel));
    try{ rows[panelSel].scrollIntoView({block:'nearest'}); }catch(e){}
  }
  function openPanel(title, rows, onPick){
    $('#pwb-title').textContent=title;
    panelSel=-1;
    panelItems.textContent='';
    if(!rows.length){ const d=document.createElement('div'); d.className='pwb-item'; d.textContent='（空）'; panelItems.appendChild(d); }
    rows.forEach(r=>{
      if(r.header){
        const h=document.createElement('div'); h.className='pwb-item pwb-header';
        h.style.cssText='cursor:default;color:var(--mut);font-size:12px;font-weight:600;padding-top:8px';
        h.textContent=r.header; panelItems.appendChild(h); return;
      }
      if(r.file){
        const d=document.createElement('div'); d.className='pwb-item'; d.style.cursor='default';
        const lab=document.createElement('span'); lab.textContent=r.label+' '; d.appendChild(lab);
        const fi=document.createElement('input'); fi.type='file'; fi.accept=r.accept||'.html,.htm,text/html';
        if(r.dir){ fi.webkitdirectory=true; fi.multiple=true; }
        fi.onclick=(ev)=>ev.stopPropagation();
        fi.onchange=async ()=>{
          const fs=[].slice.call(fi.files||[]); if(!fs.length) return;
          if(r.dir){
            const map={}; let pend=fs.length;
            for(const f of fs){ const rd=new FileReader();
              rd.onload=()=>{ let rel=(f.webkitRelativePath||f.name).split('/').slice(1).join('/'); map[rel]=b64(rd.result); if(--pend===0) r.onFile && r.onFile(map); };
              rd.onerror=()=>{ if(--pend===0) r.onFile && r.onFile(map); };
              rd.readAsArrayBuffer(f); }
          } else { const f=fs[0]; const rd=new FileReader();
            if(r.binary){ rd.onload=()=>{ r.onFile && r.onFile(b64(rd.result)); }; rd.readAsArrayBuffer(f); }
            else { rd.onload=()=>{ r.onFile && r.onFile(String(rd.result||'')); }; rd.readAsText(f); } } };
        d.appendChild(fi); panelItems.appendChild(d); return;
      }
      if(r.input){
        const inp=document.createElement('input');
        inp.className='pwb-filter'; if(!$id('pwb-filter')) inp.id='pwb-filter';
        inp.placeholder=r.input; inp.value=r.value||'';
        inp.style.cssText='width:100%;padding:5px 9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);margin-bottom:5px';
        inp.oninput=()=>{ r.onInput && r.onInput(inp.value); };
        inp.onclick=(ev)=>ev.stopPropagation();
        panelItems.appendChild(inp);
        return;
      }
      const d=document.createElement('div'); d.className='pwb-item';
      if(r.labelHtml!=null) _pwbSetHTML(d, r.labelHtml); else d.textContent=r.label;
      if(r.subHtml!=null){ const sh=document.createElement('small'); _pwbSetHTML(sh, r.subHtml); d.appendChild(sh); }
      else if(r.sub){ const s=document.createElement('small'); s.textContent=r.sub; d.appendChild(s); }
      if(r.bar!=null){ const pr=document.createElement('progress'); pr.max=1; pr.value=r.bar; pr.style.cssText='width:90px;margin-left:8px;vertical-align:middle'; d.appendChild(pr); }
      (r.buttons||[]).forEach(b=>{
        const btn=document.createElement('button'); btn.className='pwb-act'; btn.textContent=b.label;
        const label=b.title||b.label; btn.title=label; btn.setAttribute('aria-label', label);
        btn.onclick=(ev)=>{ ev.stopPropagation(); b.fn && b.fn(); };
        d.appendChild(btn);
      });
      d.title=r.value||'';
      d.classList.add('pwb-row');
      d.onclick=()=>{ closePanel(); onPick && onPick(r); };
      panelItems.appendChild(d);
    });
    panel.style.display='block'; menu.classList.remove('on');
  }
  function closePanel(){ panel.style.display='none'; }
  $('#pwb-x').onclick=closePanel;
  $('#pwb-x').onkeydown=(e)=>{ if(e.key==='Enter'||e.key===' '){ e.preventDefault(); closePanel(); } };
  function panelNote(title, text){ openPanel(title, [{label:text}], null); }
  let toastTimer=null;
  function toast(text){ const t=$id('pwb-toast'); t.textContent=text; t.classList.add('on'); clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.classList.remove('on'),3000); }

  async function refreshBookmarks(){ bookmarks=await api.get_bookmarks()||[]; render(); }
  // 异步结果不劫持面板：期间面板已被其他操作打开则改 toast
  function resultPanel(title, p, failText){
    if(p){
      if(panel.style.display==='none') openPanel(title, [{label:'已保存：'+p, sub:'点击打开所在文件夹', value:p}], r=>api.open_in_folder(r.value));
      else toast('已保存：'+p);
    } else if(panel.style.display==='none') panelNote(title, failText||'操作失败');
  }
  function noteOrToast(title, text){
    if(panel.style.display==='none') panelNote(title, text);
    else toast(text);
  }
  async function doScreenshot(){
    try{ resultPanel('网页截图', await api.screenshot(), '截图失败（原生接口不可用）'); }
    catch(e){ resultPanel('网页截图', null, '截图失败：'+e); }
  }
  async function doPdf(){
    try{ resultPanel('另存为 PDF', await api.save_pdf(), '保存失败（原生接口不可用）'); }
    catch(e){ resultPanel('另存为 PDF', null, '保存失败：'+e); }
  }
  async function doMhtml(){
    try{ resultPanel('另存为 MHTML', await api.save_mhtml(), '保存失败（原生接口不可用）'); }
    catch(e){ resultPanel('另存为 MHTML', null, '保存失败：'+e); }
  }
  // Edge 扩展弹层（工具栏扩展按钮下方小窗）：固定到工具栏 / 启用开关 / 删除 / 网站访问权限 / 管理 / 商店
  const extPop=$id('pwb-extpop');
  function closeExtPop(){ extPop.classList.remove('on'); }
  function showExtPop(anchor){
    const r=anchor.getBoundingClientRect();
    extPop.style.left=Math.max(8,Math.min(r.left, window.innerWidth-352))+'px';
    extPop.style.top=(r.bottom+6)+'px';
    extPop.classList.add('on');
    renderExtPop();
  }
  async function renderExtPop(){
    const hostEl=$id('pwb-extpop-host');
    try{ const u=new URL(location.href); hostEl.textContent=u.host||u.protocol; }catch(e){ hostEl.textContent=''; }
    const l=await api.get_extensions()||[];
    const box=$id('pwb-extpop-list'); box.textContent='';
    if(!l.length){ const d=document.createElement('div'); d.className='pwb-extpop-row'; d.style.color='var(--mut)'; d.textContent='（暂无已安装扩展）'; box.appendChild(d); return; }
    l.forEach(x=>{
      const row=document.createElement('div'); row.className='pwb-extpop-row';
      if(x.icon){ const im=document.createElement('img'); im.src=x.icon; im.alt=''; row.appendChild(im); }
      else { const ni=document.createElement('span'); ni.className='noicon'; ni.textContent='🧩'; row.appendChild(ni); }
      const meta=document.createElement('div'); meta.className='meta';
      _pwbSetHTML(meta,'<b></b><small></small>');
      meta.querySelector('b').textContent=x.name;
      meta.querySelector('small').textContent='允许在所有站点上使用';
      row.appendChild(meta);
      const pin=document.createElement('button'); pin.className='pin'+(x.pinned?' on':''); pin.textContent='📌';
      pin.title=x.pinned?'取消固定':'固定到工具栏'; pin.setAttribute('aria-label',pin.title);
      pin.onclick=async()=>{ await api.set_extension_pinned(x.id,!x.pinned); renderExtPop(); renderPinbar(); };
      row.appendChild(pin);
      const sw=document.createElement('input'); sw.type='checkbox'; sw.checked=!!x.enabled; sw.setAttribute('aria-label','启用');
      sw.onchange=async()=>{ await api.set_extension_enabled(x.id,sw.checked); };
      row.appendChild(sw);
      const more=document.createElement('button'); more.className='more'; more.textContent='⋮'; more.setAttribute('aria-label','更多操作');
      more.onclick=(e)=>{ e.stopPropagation(); const r2=more.getBoundingClientRect();
        api.get_extension_site_access(x.id).then(info=>{
          const hosts=(info&&info.hosts)||[];
          showCtx(r2.left-150,r2.bottom+4,[
            {label:'网站访问权限：'+(info&&info.all_sites?'在所有站点上':(hosts.length?hosts.slice(0,3).join('、')+(hosts.length>3?' 等':'')+'（只读）':'无站点权限（只读）')), fn:()=>{}},
            {label:'从浏览器中删除', fn:async()=>{ await api.remove_extension(x.id); renderExtPop(); renderPinbar(); }},
            {label:x.pinned?'取消固定':'固定到工具栏', fn:async()=>{ await api.set_extension_pinned(x.id,!x.pinned); renderExtPop(); renderPinbar(); }},
          ]);
        });
      };
      row.appendChild(more);
      box.appendChild(row);
    });
  }
  function renderPinbar(){
    const bar=$id('pwb-pinbar'); if(!bar) return;
    api.get_extensions().then(l=>{
      bar.textContent='';
      (l||[]).filter(x=>x.pinned&&x.enabled).forEach(x=>{
        const b=document.createElement('button'); b.className='pwb-pin'; b.title=x.name;
        if(x.icon){ const im=document.createElement('img'); im.src=x.icon; im.alt=''; b.appendChild(im); }
        else b.textContent='🧩';
        bar.appendChild(b);
      });
    });
  }
  async function openExtPanel(){
    const l=await api.get_extensions()||[];
    let storeId='';
    // 卡片列表：每个扩展卡片包含名称、版本、状态、操作按钮
    const extCards = l.map(x=>({
      labelHtml:`<div class="card-header"><span class="card-title">${x.name||'未知'}</span><span class="card-version">v${x.version||''}</span></div>
<div class="card-status ${x.enabled?'enabled':'disabled'}">${x.enabled?'启用中':'已停用'}</div>
<div class="card-actions">${x.enabled?'⏸ 停用':'▶ 启用'}${'\u2014'}ℹ 详细信息${'\u2014'}⬇ 移除</div>`,
      subHtml:`${x.description?x.description.slice(0,50):''}`,
      buttons:[
        {label:x.enabled?'⏸ 停用':'▶ 启用', fn:async()=>{ await api.set_extension_enabled(x.id, !x.enabled); openExtPanel(); }},
        {label:'ℹ 详细信息', fn:async()=>{ const d=await api.get_extension_details(x.id); const sa=await api.get_extension_site_access(x.id); if(d) openPanel('扩展详情', [{label:d.name, sub:`v${d.version} · MV${d.manifest_version} · ${d.enabled?'启用中':'已停用'} · ${d.description?d.description.slice(0,50):''}`}].concat((sa&&sa.hosts||[]).map(h=>({label:h, sub:'站点访问权限'}))), null); }},
        {label:'📦 打包扩展', fn:async()=>{ const out=await api.pack_extension(x.id); noteOrToast('打包扩展', out?('已保存：'+out):'打包失败（缺 manifest 或写入失败）'); }},
        {label:'📌 '+(x.pinned?'取消固定':'固定到工具栏'), fn:async()=>{ await api.set_extension_pinned(x.id, !x.pinned); openExtPanel(); }},
        {label:'⬇ 移除', fn:async()=>{ await api.remove_extension(x.id); openExtPanel(); }},
      ]
    }));
    const rows=[{label:'🧩 在标签页中打开扩展管理（Edge 对齐）', act:'openPage'},{label:'📂 打开扩展目录', act:'openDir'},{label:'🔄 重新加载扩展（热刷新）', act:'reload'},
      {label:'🏪 Edge 加载项（微软扩展商店）', act:'storeEdge'},
      {label:'🏪 Chrome 应用商店（谷歌扩展商店）', act:'storeChrome'},
      {label:'🔎 CRX 搜索（crxsoso.com）', act:'storeCrx'},
      {label:'📥 安装本地 .crx 扩展', file:true, binary:true, accept:'.crx,application/octet-stream',
        onFile:async b64=>{ const out=await api.install_extension_file_b64(b64); openExtPanel(); panelNote('安装 .crx', out&&out.length?'已安装并启用':'安装失败（非 CRX3 或缺少 manifest）'); }},
      {label:'📁 从本地文件夹安装（未打包）', file:true, dir:true,
        onFile:async map=>{ const out=await api.install_extension_folder_b64(map, 'folder-'+Date.now()); openExtPanel(); panelNote('文件夹安装', out&&out.length?'已安装并启用':'安装失败（缺 manifest.json 或路径非法）'); }},
      {input:'商店扩展 ID（32 位 a-p），安装后自动启用', value:storeId, onInput:v=>{ storeId=v; }},
      {label:'⬇ 从 Chrome 应用商店按 ID 安装', act:'idChrome'},
      {label:'⬇ 从 Edge 加载项按 ID 安装', act:'idEdge'}].concat(extCards);
    openPanel('扩展管理（data/extensions）', rows, async r=>{
      if(r.act==='openPage'){ api.new_tab('pwb://extensions'); return; }
      if(r.act==='openDir'){ api.open_extensions_dir(); return; }
      if(r.act==='reload'){ await api.reload_extensions(); openExtPanel(); return; }
      if(r.act==='storeEdge'){ api.new_tab('https://microsoftedge.microsoft.com/addons'); return; }
      if(r.act==='storeChrome'){ api.new_tab('https://chromewebstore.google.com'); return; }
      if(r.act==='storeCrx'){ api.new_tab('https://www.crxsoso.com/'); return; }
      if(r.act==='idChrome'||r.act==='idEdge'){ const id=storeId.trim(); if(/^[a-p]{32}$/.test(id)){ openPanel('正在安装…',[{label:id+'（'+(r.act==='idEdge'?'Edge 加载项':'Chrome 商店')+'）'}],null); const out=await api.install_extension_store(id, r.act==='idEdge'?'edge':'chrome'); openExtPanel(); panelNote('商店安装', out&&out.length?'已安装并启用':'下载/安装失败（检查网络与 ID）'); } else panelNote('商店安装','扩展 ID 需为 32 位 a-p 字符'); return; }
      // 卡片按钮通过 fn 处理，无需 act==='remove'
    });
    // 扩展面板容器与卡片类名（Edge 对齐）
    const pitems=$id('pwb-items');
    if(pitems){ pitems.classList.add('pwb-ext-panel'); pitems.querySelectorAll('.pwb-row').forEach(r=>r.classList.add('pwb-ext-card'));
      if(!$id('pwb-extdrop')){
        const dz=document.createElement('div'); dz.id='pwb-extdrop'; dz.textContent='📥 将已解压的扩展文件夹或 .crx 文件拖到此处安装';
        dz.ondragover=e=>{ e.preventDefault(); dz.classList.add('on'); };
        dz.ondragleave=()=>dz.classList.remove('on');
        dz.ondrop=async e=>{
          e.preventDefault(); e.stopPropagation(); dz.classList.remove('on');
          const items=[...(e.dataTransfer&&e.dataTransfer.items||[])];
          const entries=items.map(i=>i.webkitGetAsEntry&&i.webkitGetAsEntry()).filter(Boolean);
          if(entries.length===1&&entries[0].isDirectory){
            const map={};
            await collectExtDir(entries[0],'',map);
            const out=await api.install_extension_folder_b64(map,'folder-'+Date.now());
            openExtPanel(); panelNote('拖拽安装', out&&out.length?'已安装并启用':'安装失败（缺 manifest.json 或路径非法）');
            return;
          }
          const f=[...(e.dataTransfer&&e.dataTransfer.files||[])][0];
          if(!f) return;
          if(/\.crx$/i.test(f.name||'')){ // .crx 拖入（Edge 允许拖 CRX 到扩展页）
            const b64=await fileToB64(f); const out=await api.install_extension_file_b64(b64);
            openExtPanel(); panelNote('拖拽安装', out&&out.length?'已安装并启用':'安装失败（非 CRX3 或缺少 manifest）');
          } else { panelNote('拖拽安装','请拖入已解压的扩展文件夹或 .crx 文件'); }
        };
        pitems.appendChild(dz);
        pitems.classList.remove('pwb-ext-panel'); // 保留卡片网格，drop 区跨列
        pitems.classList.add('pwb-ext-panel');
        dz.style.gridColumn='1 / -1';
      }
    }
    renderPinbar();
  }
  function fileToB64(file){
    return new Promise((res,rej)=>{ const fr=new FileReader(); fr.onload=()=>{ const s=String(fr.result); const i=s.indexOf(','); res(i>=0?s.slice(i+1):''); }; fr.onerror=rej; fr.readAsDataURL(file); });
  }
  async function collectExtDir(entry,prefix,out){
    if(entry.isFile){ const f=await new Promise((res,rej)=>entry.file(res,rej)); const rel=prefix+entry.name;
      if(rel.split('/').includes('node_modules')) return;
      out[rel]=await fileToB64(f); return; }
    const rd=entry.createReader();
    let done=false;
    while(!done){
      const batch=await new Promise((res,rej)=>rd.readEntries(res,rej));
      if(!batch.length){ done=true; break; }
      for(const c of batch) await collectExtDir(c,prefix+entry.name+'/',out);
    }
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
      return {label:baseName(x.path||x.uri), sub:(x.state||'')+' · '+pct+' · '+(x.size_text||'')+' / '+(x.received_text||'')+' · '+(x.ts?fmtTime(x.ts):'')+' · '+(x.uri||''), act:'open', value:x.path, buttons, bar:(x.total>0)?Math.min(1,(x.received||0)/x.total):null};
    }));
  }
  async function openDownloadsPanel(){
    clearInterval(window.__pwb_dl_timer);
    const pick=async r=>{
      if(r.act==='openDir'){ api.open_downloads(); return; }
      if(r.act==='clearFinished'){ await api.clear_finished_downloads(); openDownloadsPanel(); return; }
      api.open_in_folder(r.value);
    };
    const show=async()=>{ const l=await api.get_downloads()||[]; openPanel('下载管理', dlRows(l), pick); return l; };
    let lastShown=await show();
    window.__pwb_dl_timer=setInterval(async ()=>{
      if(panel.style.display!=='block' || $id('pwb-title').textContent!=='下载管理'){ clearInterval(window.__pwb_dl_timer); return; }
      const l=await show();
      if(lastShown){
        for(const d of l){ if(d.state==='completed' && !lastShown.some(x=>x.path===d.path)){ const name=String(d.path||''); const i=Math.max(name.lastIndexOf('/'),name.lastIndexOf(String.fromCharCode(92))); toast('下载完成：'+(i>=0?name.slice(i+1):name)); } }
      }
      lastShown=l;
    }, 1000);
  }
  let bmQuery='';
  async function openBookmarksPanel(){
    await refreshBookmarks();
    const q=bmQuery.trim().toLowerCase();
    const shown=q?bookmarks.filter(x=>((x.title||'')+' '+(x.url||'')).toLowerCase().includes(q)):bookmarks;
    const rows=[
      {input:'搜索书签（标题 / 网址）', value:bmQuery, onInput:(v)=>{ bmQuery=v; openBookmarksPanel(); setTimeout(()=>{ const f=$id('pwb-filter'); if(f){ f.focus(); try{ f.setSelectionRange(f.value.length,f.value.length); }catch(e){} } },0); }},
      {label:'📤 导出书签（Netscape HTML）', act:'export'},
      {label:'📥 导入书签（选择 HTML 文件）', file:true, onFile:async text=>{ const n=await api.import_bookmarks(text); openBookmarksPanel(); toast(n>0?'已导入 '+n+' 个书签':'未导入（文件为空或全部重复）'); }},
    ].concat(shown.map(x=>({label:x.title, sub:x.url, value:x.url,
      buttons:[
        {label:'✎', title:'编辑书签', fn:()=>openEditBookmark(x.url, x.title)},
        {label:'🗑', title:'删除书签', fn:async()=>{ await api.remove_bookmark(x.url); openBookmarksPanel(); }},
      ]})));
    openPanel('书签', rows, async r=>{
      if(r.act==='export'){
        const p=await api.export_bookmarks();
        // 异步期间面板可能已被其他操作占用：已关闭才弹结果面板，否则 toast（不劫持）
        const solo=panel.style.display==='none';
        if(p){ if(solo) openPanel('导出书签', [{label:'已导出：'+p, sub:'点击打开所在文件夹', value:p}], rr=>api.open_in_folder(rr.value)); else toast('已导出书签：'+p); }
        else if(solo) panelNote('导出书签','导出失败');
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
  function dayLabel(ts){
    const d=new Date((ts||0)*1000), n=new Date();
    const sameDay=(a,b)=>a.getFullYear()===b.getFullYear()&&a.getMonth()===b.getMonth()&&a.getDate()===b.getDate();
    if(sameDay(d,n)) return '今天';
    if(sameDay(d,new Date(n.getTime()-86400000))) return '昨天';
    return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
  }
  async function openHistoryPanel(){
    const l=await api.get_history(100, histQuery)||[];
    const rows=[
      {input:'搜索历史（按标题 / 网址筛选）', value:histQuery, onInput:(q)=>{ histQuery=q; openHistoryPanel(); setTimeout(()=>{ const f=$id('pwb-filter'); if(f){ f.focus(); try{ f.setSelectionRange(f.value.length,f.value.length); }catch(e){} } },0); }},
      {label:'🗑 清除全部历史', act:'clear'},
      {label:'🧹 清除浏览数据（Cookie / 缓存 / 站点存储）', act:'clearData'},
    ];
    let lastDay='';
    const hl=histQuery.trim();
    l.forEach(x=>{
      const dl=dayLabel(x.ts);
      if(dl!==lastDay){ rows.push({header:dl}); lastDay=dl; }
      const row={label:x.title, sub:x.url+(x.ts?' · '+fmtTime(x.ts):''), value:x.url, ts:x.ts,
        buttons:[{label:'🗑', title:'删除此条历史', fn:async()=>{ await api.remove_history(x.url, x.ts); openHistoryPanel(); }}]};
      if(hl){ row.labelHtml=markHtml(hl, x.title); row.subHtml=markHtml(hl, x.url); }
      rows.push(row);
    });
    openPanel('历史记录', rows, async r=>{ if(r.act==='clear'){ api.clear_history(); histQuery=''; openHistoryPanel(); } else if(r.act==='clearData'){ const ok=await api.clear_browsing_data(); noteOrToast('清除浏览数据', ok?'已清除 Cookie / 缓存 / 站点存储':'清除失败（原生接口不可用）'); } else api.navigate(r.value); });
  }

  function setZoom(z){
    z=Math.max(0.5,Math.min(3,Math.round(z*100)/100));
    try{ localStorage.setItem('pwb_zoom',String(z)); }catch(e){}
    try{ api.set_zoom && api.set_zoom(z); }catch(e){}
  }
  let cmdQuery='';
  function cmdMatch(t){ const q=cmdQuery.trim().toLowerCase(); return !q||String(t||'').toLowerCase().includes(q); }
  function openCommandBar(){
    const rows=[{input:'搜索：标签 · 书签 · 历史 · 操作', value:cmdQuery,
      onInput:(q)=>{ cmdQuery=q; openCommandBar(); }}];
    const seen=new Set();
    const tabRows=[];
    (state.tabs||[]).forEach((t,i)=>{ if(!cmdMatch((t.title||'')+' '+(t.url||'')))return; tabRows.push({label:(t.title||t.url||'未命名').slice(0,40), sub:(t.url||'').slice(0,60), value:t.url||'', act:'tab', idx:i}); });
    if(tabRows.length) rows.push({header:'正在浏览'});
    tabRows.forEach(r=>rows.push(r));
    const bmRows=bookmarks.filter(b=>{ if(!b.url||seen.has(b.url))return false; if(!cmdMatch((b.title||'')+' '+(b.url||'')))return false; seen.add(b.url); return true; });
    if(bmRows.length) rows.push({header:'书签'});
    bmRows.forEach(b=>rows.push({label:b.title||b.url, sub:(b.url||'').slice(0,60), value:b.url}));
    const histRows=hist.filter(h=>{ if(!h.url||seen.has(h.url))return false; if(!cmdMatch((h.title||'')+' '+(h.url||'')))return false; seen.add(h.url); return true; }).slice(0,20);
    if(histRows.length) rows.push({header:'历史记录'});
    histRows.forEach(h=>rows.push({label:h.title||h.url, sub:(h.url||'').slice(0,60), value:h.url}));
    rows.push({header:'快速操作'});
    [{label:'＋ 新建标签页', act:'cmdNew'},{label:'⟳ 刷新当前页', act:'cmdReload'},{label:'🔖 收藏当前页', act:'cmdFav'},
     {label:'⌫ 后退', act:'cmdBack'},{label:'⌂ 主页', act:'cmdHome'},{label:'⎋ 关闭标签页', act:'cmdClose'},
     {label:'↩ 重新打开关闭的标签页', act:'cmdReopen'}].filter(a=>cmdMatch(a.label)).forEach(a=>rows.push(a));
    openPanel('命令栏  Ctrl+K', rows, async r=>{
      closePanel();
      if(r.act==='cmdNew'){ api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); return; }
      if(r.act==='cmdReload'){ api.reload(); return; }
      if(r.act==='cmdFav'){ await api.toggle_bookmark(); await refreshBookmarks(); return; }
      if(r.act==='cmdBack'){ api.go_back(); return; }
      if(r.act==='cmdHome'){ api.home(); return; }
      if(r.act==='cmdClose'){ api.close_tab(); return; }
      if(r.act==='cmdReopen'){ api.reopen_tab(); return; }
      if(r.act==='tab'){ api.activate_tab(r.idx); return; }
      api.navigate(r.value);
    });
    setTimeout(()=>{ const f=$id('pwb-filter'); if(f){ f.focus(); try{ f.setSelectionRange(f.value.length,f.value.length); }catch(e){} } },0);
  }

  function getZoom(){ try{ return parseFloat(localStorage.getItem('pwb_zoom'))||1; }catch(e){ return 1; } }
  function toggleFav(){ try{ localStorage.setItem('pwb_favbar', favOn()?'0':'1'); }catch(e){} renderFav(); syncPad(); const ft=$('#pwb-favtoggle'); if(ft) ft.checked=favOn(); }
  function vtOn(){ try{ return localStorage.getItem('pwb_vtabs')==='1'; }catch(e){ return false; } }
  function applyVtabs(){ root.classList.toggle('vtabs', vtOn()); const t=$('#pwb-vtabstoggle'); if(t) t.checked=vtOn(); render(); }
  function toggleVtabs(){ try{ localStorage.setItem('pwb_vtabs', vtOn()?'0':'1'); }catch(e){} applyVtabs(); }
  const sbEl=$id('pwb-sidebar');
  function sbOn(){ try{ return localStorage.getItem('pwb_sidebar')==='1'; }catch(e){ return false; } }
  function applySidebar(){ if(sbEl) sbEl.classList.toggle('on', sbOn()); syncPad(); }
  function toggleSidebar(on){ try{ localStorage.setItem('pwb_sidebar', on===undefined?(sbOn()?'0':'1'):(on?'1':'0')); }catch(e){} applySidebar(); }
  function copy(t){
    const fb=()=>{ const ta=document.createElement('textarea'); ta.value=t; ta.style.cssText='position:fixed;left:-999px;top:0'; document.body.appendChild(ta); ta.select(); try{ document.execCommand('copy'); }catch(e){} ta.remove(); };
    if(navigator.clipboard&&navigator.clipboard.writeText) navigator.clipboard.writeText(t).catch(fb); else fb();
  }

  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]'); if(!b) return;
    const a=b.dataset.act;
    if(a==='addr'){b.focus();b.select();return;}
    if(a==='star'){await api.toggle_bookmark(); await refreshBookmarks(); return;}
    if(a==='back')return api.go_back();
    if(a==='fwd')return api.go_forward();
    if(a==='reload')return api.reload();
    if(a==='home')return api.home();
    if(a==='menu'){menu.classList.toggle('on');closePanel();return;}
    if(a==='bm'){await openBookmarksPanel();}
    if(a==='hist')return openHistoryPanel();
    if(a==='dl')return openDownloadsPanel();
    if(a==='ext'){ if(extPop.classList.contains('on')) closeExtPop(); else showExtPop(b); return; }
    if(a==='storeinstall'){
      const t=pwbStoreTarget();
      if(!t){ toast('未识别到扩展 ID'); return; }
      b.disabled=true;
      toast('正在安装扩展 '+t.id+'（'+(t.store==='edge'?'Edge 商店':'Chrome 商店')+'）…');
      let out=[]; try{ out=await api.install_extension_store(t.id, t.store); }catch(_){ out=[]; }
      b.disabled=false;
      if(out&&out.length){ toast('已安装并启用扩展 '+t.id+'，请刷新页面或新标签页使用'); }
      else { toast('安装失败：该扩展无法直接下载。可打开扩展管理页手动加载，或用 CRX 搜索'); }
      render(); return;
    }
    if(a==='extmanage'){ closeExtPop(); api.new_tab('pwb://extensions'); return; }
    if(a==='extstoreedge'){ closeExtPop(); api.new_tab('https://microsoftedge.microsoft.com/addons'); return; }
    if(a==='extstorechrome'){ closeExtPop(); api.new_tab('https://chromewebstore.google.com'); return; }
    if(a==='extcrxsoso'){ closeExtPop(); api.new_tab('https://www.crxsoso.com/'); return; }
    if(a==='translate'){closePanel();menu.classList.remove('on');api.translate_page();}
    if(a==='shot'){closePanel();menu.classList.remove('on');doScreenshot();}
    if(a==='print'){closePanel();menu.classList.remove('on');api.print_page();}
    if(a==='pdf'){closePanel();menu.classList.remove('on');doPdf();}
    if(a==='mhtml'){closePanel();menu.classList.remove('on');doMhtml();}
    if(a==='devtools'){menu.classList.remove('on');api.devtools();return;}
    if(a==='split'){closePanel();menu.classList.remove('on');api.toggle_split();}
    if(a==='clear'){api.clear_history();}
    if(a==='cleardata'){const ok=await api.clear_browsing_data();noteOrToast('清除浏览数据', ok?'已清除 Cookie / 缓存 / 站点存储':'清除失败（原生接口不可用）');}
    if(a==='reopen'){closePanel();menu.classList.remove('on');api.reopen_tab();}
    if(a==='priv'){const s=await api.get_settings();s.private=!s.private;const ns=await api.save_settings(s);state.private=!!ns.private;render();if(ns.private) api.clear_browsing_data();}
    if(a==='dark'){const s=await api.get_settings();s.dark=!s.dark;await api.save_settings(s);root.classList.toggle('dark',s.dark);}
    if(a==='keys'){openPanel('快捷键一览', [
      {label:'Ctrl+T', sub:'新建标签页'},
      {label:'Ctrl+W', sub:'关闭当前标签页'},
      {label:'Ctrl+Shift+T', sub:'重新打开关闭的标签页'},
      {label:'Ctrl+Tab / Ctrl+Shift+Tab', sub:'切换到下一个 / 上一个标签页'},
      {label:'Ctrl+H', sub:'历史记录'},
      {label:'Ctrl+J', sub:'下载管理'},
      {label:'Ctrl+Shift+O', sub:'书签'},
      {label:'Ctrl+Shift+Delete', sub:'清除浏览数据'},
      {label:'Ctrl+Shift+A', sub:'搜索标签页'},
      {label:'Ctrl+Shift+PgUp / PgDn', sub:'标签向左 / 向右移动'},
      {label:'F12 / Ctrl+Shift+I', sub:'开发者工具'},
      {label:'Ctrl+P', sub:'打印'},
      {label:'Ctrl+R', sub:'刷新'},
      {label:'Ctrl+L', sub:'聚焦地址栏'},
      {label:'Ctrl+K', sub:'命令栏（搜索标签 / 书签 / 历史 / 操作）'},
      {label:'Ctrl+F', sub:'页内查找（Enter 下一个 / Shift+Enter 上一个）'},
      {label:'F5', sub:'刷新'},
      {label:'F2', sub:'重命名当前标签页'},
      {label:'Ctrl+D', sub:'收藏当前页面'},
      {label:'Alt+← / Alt+→', sub:'后退 / 前进'},
      {label:'Alt+Home', sub:'主页'},
      {label:'Ctrl+U', sub:'查看源代码'},
      {label:'Ctrl+S', sub:'另存页面（MHTML）'},
      {label:'Ctrl+= / Ctrl+- / Ctrl+0', sub:'放大 / 缩小 / 重置缩放'},
      {label:'Ctrl+Shift+B', sub:'显示/隐藏收藏夹栏'},
      {label:'Ctrl+Shift+S', sub:'显示/隐藏侧边栏'},
      {label:'Enter（查找栏）', sub:'下一个匹配；Shift+Enter 上一个'},
    ], null);}
    if(a==='about')openPanel('关于', [{label:'PyWebView Browser v0.2.0',sub:'pywebview + Edge WebView2'}], null);
    if(a==='sidebar'){closePanel();menu.classList.remove('on');toggleSidebar();}
    if(a==='sbsearch'){closePanel();menu.classList.remove('on');toggleSidebar();openCommandBar();}
    if(a==='sbclose'){toggleSidebar(false);}
  });
  root.querySelectorAll('#pwb-menu a').forEach(a=>{
    a.setAttribute('role','menuitem'); a.tabIndex=0;
    a.onkeydown=(e)=>{ if(e.key==='Enter'||e.key===' '){ e.preventDefault(); a.click(); } };
  });
  $('#pwb-favtoggle').onchange=toggleFav;
  const vtb=$('#pwb-vtabstoggle'); if(vtb){ vtb.checked=vtOn(); vtb.onchange=toggleVtabs; }
  if(vtOn()) root.classList.add('vtabs');

  const sugg=$('#pwb-sugg');
  function renderSugg(q){
    q=(q||'').trim().toLowerCase();
    if(!q){ sugg.style.display='none'; return; }
    const seen=new Set();
    const pool=[...bookmarks.map(b=>({url:b.url,t:b.title||b.url,bm:1})),
                ...hist.map(h=>({url:h.url,t:h.title||h.url,bm:0}))]
      .filter(x=>{ if(!x.url||seen.has(x.url)) return false; seen.add(x.url);
        return x.t.toLowerCase().includes(q)||x.url.toLowerCase().includes(q); })
      .slice(0,8);
    sugg.textContent='';
    pool.forEach(x=>{ const d=document.createElement('div'); d.setAttribute('role','option'); _pwbSetHTML(d, '<span>'+escHtml(x.t)+'</span><small>'+(x.bm?'★ ':'')+escHtml(x.url)+'</small>'); d.onmousedown=(ev)=>{ev.preventDefault(); addr.value=x.url; sugg.style.display='none'; api.navigate(x.url); }; sugg.appendChild(d); });
    sugg._items=pool; sugg._sel=-1;
    sugg.style.display=pool.length?'block':'none';
  }
  addr.addEventListener('input',()=>renderSugg(addr.value));
  addr.addEventListener('keydown',e=>{
    const vis=sugg.style.display==='block'&&sugg._items&&sugg._items.length;
    if(e.key==='ArrowDown'&&vis){e.preventDefault(); sugg._sel=(sugg._sel+1)%sugg._items.length; [...sugg.children].forEach((c,i)=>c.classList.toggle('sel',i===sugg._sel)); return;}
    if(e.key==='ArrowUp'&&vis){e.preventDefault(); sugg._sel=(sugg._sel-1+sugg._items.length)%sugg._items.length; [...sugg.children].forEach((c,i)=>c.classList.toggle('sel',i===sugg._sel)); return;}
    if(e.key==='Enter'){ e.preventDefault();
      if(vis&&sugg._sel>=0){ const x=sugg._items[sugg._sel]; addr.value=x.url; sugg.style.display='none'; api.navigate(x.url); }
      else { addr.blur(); api.navigate(addr.value); }
      e.stopPropagation(); return;
    }
    if(e.key==='Escape'){ sugg.style.display='none'; }
  });
  addr.addEventListener('blur',()=>{ sugg.style.display='none'; });
  document.addEventListener('mousedown',e=>{ var t=_et(e); if(t!==addr&&!sugg.contains(t)) sugg.style.display='none'; },true);
  document.addEventListener('mousedown',e=>{ var t=_et(e); if(!extPop.contains(t)&&!(t.closest&&t.closest('[data-act=ext]'))) closeExtPop(); },true);
  addr.addEventListener('contextmenu',e=>{
    if(e.defaultPrevented) return;
    e.preventDefault();
    const items=[{label:'📋 粘贴并跳转', fn:async()=>{ let t=''; try{ t=await navigator.clipboard.readText(); }catch(_){ return; } addr.value=t.trim(); addr.blur(); api.navigate(t.trim()); }},
      {label:'📋 复制地址', fn:()=>copy(addr.value)}];
    showCtx(e.clientX,e.clientY,items);
  });

  var _findCS=false, _findSession='', _findCntCache={k:'',n:0};
  // Edge 原生 CDP FindInPage（api.find → controller.find）：新词 findFirst 开会话，
  // 续找 findNext/findPrev，空词 stop 清高亮。无会话调 findNext 引擎会报错，故新词必须 start。
  // 会话防抖 _findCdTimer：快速逐键输入不逐键 findFirst（每次全页重扫+高亮），250ms 合并；
  // step（Enter/按钮）时若防抖未落，先 flush 当前会话再跳，避免向无会话发 findNext 报错。
  var _findCdTimer=null;
  function findStart(q){ _findSession=q;
    if(_findCdTimer) clearTimeout(_findCdTimer);
    _findCdTimer=setTimeout(()=>{ _findCdTimer=null; try{ api.find(q, true, true); }catch(e){} },250);
  }
  function findStep(back){ if(!_findSession) return;
    if(_findCdTimer){ clearTimeout(_findCdTimer); _findCdTimer=null; try{ api.find(_findSession, true, true); }catch(e){} return; }
    try{ api.find(_findSession, !back, false); }catch(e){} }
  function findStop(){ if(_findCdTimer) clearTimeout(_findCdTimer); _findSession=''; try{ api.find('', true, false); }catch(e){} }
  function findCount(q){ if(!q) return 0; try{
    var k=q+'\\u0001'+(_findCS?1:0);
    if(_findCntCache.k===k) return _findCntCache.n;
    var t=document.body.innerText||document.body.textContent||'';
    var n=0, i=0;
    if(_findCS){ var lq=q;
      while((i=t.indexOf(lq,i))!==-1){ n++; i+=lq.length; }
    } else { var lo=t.toLowerCase(), lq=q.toLowerCase();
      while((i=lo.indexOf(lq,i))!==-1){ n++; i+=lq.length; }
    }
    _findCntCache={k:k,n:n};
    return n;
  }catch(e){ return 0; } }
  let _findTimer=null;
  function showFindCount(q){
    const ct=$id('pwb-findct');
    ct.textContent='…';
    if(_findTimer) clearTimeout(_findTimer);
    _findTimer=setTimeout(()=>{
      const n=findCount(q);
      ct.textContent=n>0?String(n):'未找到';
      findBar.classList.toggle('nofound',n===0);
    },250);
  }
  function findOnInput(){
    const q=findQ.value;
    if(!q){ findStop(); findBar.classList.remove('nofound'); $id('pwb-findct').textContent=''; return; }
    findStart(q); showFindCount(q);
  }
  function findOnStep(back){
    const q=findQ.value; if(!q||!_findSession) return;
    findStep(back); showFindCount(q);
  }
  const findCs=$id('pwb-findcs');
  findCs.addEventListener('click',()=>{ _findCS=!_findCS; findCs.classList.toggle('on',_findCS); findOnInput(); });
  findQ.addEventListener('keydown',e=>{
    if(e.key==='Enter'){ e.preventDefault(); findOnStep(e.shiftKey); }
    else if(e.key==='Escape'){ findStop(); findBar.classList.remove('on'); findBar.classList.remove('nofound'); findQ.value=''; $id('pwb-findct').textContent=''; }
    else if(e.key==='ArrowLeft'){ e.preventDefault(); findOnStep(true); }
    else if(e.key==='ArrowRight'){ e.preventDefault(); findOnStep(false); }
    e.stopPropagation();
  });
  findQ.addEventListener('input',findOnInput);
  $id('pwb-findprev').addEventListener('click',()=>findOnStep(true));
  $id('pwb-findnext').addEventListener('click',()=>findOnStep(false));
  function openFind(){ findBar.classList.add('on'); findQ.focus(); findQ.select(); }

  // 拖放（Edge 对标）：URL/uri-list/纯文本 URL → 新标签；文件 → file:// 标签（Chromium File.path）。
  // 只拦截含 Files/text/uri-list 的拖拽，内部拖放（标签排序等）不受影响。
  var drophl=$id('pwb-drophl');
  function fileUrl(p){ return 'file:///'+p.split(/[\\/]+/).map(encodeURIComponent).join('/').replace(/%3A/gi,':'); }
  document.addEventListener('dragover',e=>{
    const dt=e.dataTransfer;
    if(!dt||!dt.types||![].concat(dt.types).some(t=>t==='Files'||t==='text/uri-list')) return;
    e.preventDefault(); drophl.classList.add('on');
  });
  document.addEventListener('dragleave',e=>{ if(!e.relatedTarget) drophl.classList.remove('on'); });
  document.addEventListener('drop',e=>{
    const dt=e.dataTransfer; if(!dt) return;
    if(!dt.types||![].concat(dt.types).some(t=>t==='Files'||t==='text/uri-list')) return;
    e.preventDefault(); drophl.classList.remove('on');
    const urls=[];
    (dt.getData('text/uri-list')||'').split(/\\r?\\n/).map(x=>x.trim()).filter(x=>x&&!x.startsWith('#'))
      .forEach(u=>{ if(/^(https?:|file:|about:|view-source:)/i.test(u)) urls.push(u); });
    if(!urls.length){
      (dt.getData('text/plain')||'').split(/\\r?\\n/).map(x=>x.trim()).filter(Boolean)
        .forEach(x=>{ if(/^https?:\/\//i.test(x)) urls.push(x); });
    }
    urls.slice(0,16).forEach(u=>{ api.new_tab(u); });
    [].concat(dt.files||[]).slice(0,8).forEach(f=>{ if(f.path) api.new_tab(fileUrl(f.path)); });
  });

  // target=_blank / Ctrl+点击 / window.open → 应用内新标签（避免 pywebview 默认交给系统浏览器）
  window.open=function(u){ try{ if(u){ api.new_tab(new URL(String(u), location.href).href); } }catch(e){} return null; };
  document.addEventListener('click', function(e){
    if(e.defaultPrevented) return;
    var t=_et(e); var a=t&&t.closest?t.closest('a[href]'):null;
    if(!a) return;
    var t=(a.getAttribute('target')||'').toLowerCase();
    if(!(t==='_blank'||e.ctrlKey||e.metaKey||e.button===1)) return;
    var href=a.href;
    if(!/^https?:/i.test(href)) return;
    e.preventDefault(); e.stopPropagation();
    api.new_tab(href).then(s=>{ if(s){ state=Object.assign(state,s); render(); } });
  }, false);

  function fmtTime(ts){ if(!ts) return ''; const d=new Date(ts*1000), n=new Date();
    const sameDay=(a,b)=>a.getFullYear()===b.getFullYear()&&a.getMonth()===b.getMonth()&&a.getDate()===b.getDate();
    const hh=String(d.getHours()).padStart(2,'0'), mm=String(d.getMinutes()).padStart(2,'0');
    if(sameDay(d,n)) return hh+':'+mm; if(sameDay(d,new Date(n.getTime()-864e5))) return '昨天 '+hh+':'+mm;
    return (d.getMonth()+1)+'-'+d.getDate()+' '+hh+':'+mm; }
  function b64(buf){ const u8=new Uint8Array(buf); let s='';
    for(let i=0;i<u8.length;i+=0x8000) s+=String.fromCharCode.apply(null,u8.subarray(i,i+0x8000)); return btoa(s); }
  function escHtml(v){ return String(v==null?'':v).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  function markHtml(q, v){
    const raw=String(v==null?'':v), lq=String(q||'').toLowerCase();
    if(!lq) return escHtml(raw);
    const low=raw.toLowerCase(); let out='', i=0;
    while(true){ const j=low.indexOf(lq,i); if(j<0){ out+=escHtml(raw.slice(i)); break; }
      out+=escHtml(raw.slice(i,j))+'<mark>'+escHtml(raw.slice(j,j+lq.length))+'</mark>'; i=j+lq.length; }
    return out;
  }
  function openPageInfo(){
    openPanel('页面信息', [
      {label:'标题：'+(state.title||document.title||'')},
      {label:'网址：'+(state.url||location.href||'')},
      {label:'缩放：'+Math.round((state.zoom||1)*100)+'%'},
      {label:'标签页：'+((state.active||0)+1)+' / '+((state.tabs&&state.tabs.length)||1)},
      {label:'隐私模式：'+(state.private?'开启':'关闭')},
    ], null);
  }

  // 页面右键菜单（替代默认菜单）
  document.addEventListener('contextmenu', e=>{
    if(_et(e)){ const t=_et(e); if(t.closest&&t.closest('#pwb')) return; }
    e.preventDefault();
    const items=[];
    const a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
    if(a && /^https?:/i.test(a.href)){
      items.push({label:'在新标签页打开链接', fn:()=>api.new_tab(a.href)});
      items.push({label:'复制链接地址', fn:()=>copy(a.href)});
      items.push({label:'复制为 Markdown 链接', fn:()=>copy('['+String(a.textContent||a.href).trim().slice(0,80)+']('+a.href+')')});
    }
    const sel=String(window.getSelection&&window.getSelection()||'').trim();
    if(sel){ items.push({label:'在必应中搜索所选文本', fn:()=>api.navigate(sel)}); items.push({label:'复制', fn:()=>copy(sel)}); }
    if(state.can_back) items.push({label:'后退', fn:()=>api.go_back()});
    if(state.can_forward) items.push({label:'前进', fn:()=>api.go_forward()});
    items.push({label:'刷新', fn:()=>api.reload()});
    items.push({label:'页内查找', fn:openFind});
    items.push({label:'翻译此页', fn:()=>api.translate_page()});
    items.push({label:'网页截图', fn:doScreenshot});
    items.push({label:'打印', fn:()=>api.print_page()});
    items.push({label:'检查元素（开发者工具）', fn:()=>api.devtools()});
    items.push({label:'页面信息', fn:openPageInfo});
    items.push({label:'复制页面地址', fn:()=>copy(location.href)});
    showCtx(e.clientX, e.clientY, items);
  }, true);
  document.addEventListener('click', e=>{ if(!ctx.contains(_et(e))) hideCtx(); }, true);
  document.addEventListener('scroll', ()=>{ hideCtx(); hideHover(); }, true);

  try{ state=await api.get_state()||state; state.setdefault('zoom', 1); }catch(e){}
  try{ bookmarks=await api.get_bookmarks()||[]; }catch(e){}
  try{ hist=await api.get_history(80)||[]; }catch(e){}
  render();
  renderPinbar();
  if(api.report_injection) api.report_injection({toolbar:!!$id('pwb'),tabs:state.tabs.length});
  if(getZoom()!==1){ try{ api.set_zoom && api.set_zoom(getZoom()); }catch(e){} }

  const s0=await api.get_settings();
  const home=$('#pwb-home'); if(home){home.value=s0.home||''; home.onchange=()=>api.save_settings({home:home.value});}
  const eng=$('#pwb-engine'); if(eng){eng.textContent=''; ['bing','google','baidu','duckduckgo','brave'].forEach(n=>{const o=document.createElement('option');o.value=o.textContent=n;if(n===s0.engine)o.selected=true;eng.appendChild(o);}); eng.onchange=()=>api.save_settings({engine:eng.value});}
  if(s0.dark)root.classList.add('dark');
  const lmt=$('#pwb-lowmemtoggle'); if(lmt){ lmt.checked=!!s0.low_mem; lmt.onchange=()=>api.save_settings({low_mem:lmt.checked}); }
  const abt=$('#pwb-adblocktoggle'); if(abt){ abt.checked=!!s0.adblock; abt.onchange=()=>{ api.set_adblock(abt.checked).then(ok=>toast(ok?(abt.checked?'已开启广告/追踪拦截':'已关闭广告/追踪拦截'):'拦截通道不可用（已保存设置，重启生效）')); }; }
  const pw=$('#pwb-pwautosavetoggle'); if(pw){ pw.checked=s0.password_autosave!==false; pw.onchange=()=>api.set_profile_flag('password_autosave',pw.checked); }
  const af=$('#pwb-autofilltoggle'); if(af){ af.checked=s0.general_autofill!==false; af.onchange=()=>api.set_profile_flag('general_autofill',af.checked); }
  const tr=$('#pwb-trackingselect'); if(tr){ tr.value=s0.tracking_prevention||'balanced'; tr.onchange=()=>api.set_profile_flag('tracking_prevention',tr.value).then(ok=>toast(ok?'跟踪防护已切换':'原生通道不可用（已保存设置）')); }

  document.addEventListener('keydown',e=>{
    const k=e.key.toLowerCase();
    if(panel.style.display==='block'){
      const _t=_et(e); const tag=((_t&&_t.tagName)||'').toUpperCase();
      const typing=(tag==='INPUT'||tag==='TEXTAREA'||tag==='SELECT');
      const cmd=typing&&$id('pwb-title').textContent.startsWith('命令栏');
      if(cmd&&e.key==='ArrowDown'){e.preventDefault();movePanelSel(1);return;}
      if(cmd&&e.key==='ArrowUp'){e.preventDefault();movePanelSel(-1);return;}
      if(cmd&&e.key==='Enter'){
        const rows=[...panelItems.querySelectorAll('.pwb-row')];
        if(panelSel>=0&&rows[panelSel]){e.preventDefault();rows[panelSel].click();return;}
        if(rows[0]){e.preventDefault();rows[0].click();return;}
      }
      if(!typing&&e.key==='ArrowDown'){e.preventDefault();movePanelSel(1);return;}
      if(!typing&&e.key==='ArrowUp'){e.preventDefault();movePanelSel(-1);return;}
      if(!typing&&e.key==='Enter'){
        const rows=[...panelItems.querySelectorAll('.pwb-row')];
        if(panelSel>=0&&rows[panelSel]){e.preventDefault();rows[panelSel].click();return;}
      }
    }
    if(e.ctrlKey&&e.shiftKey&&k==='b'){e.preventDefault();toggleFav();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='s'){e.preventDefault();toggleSidebar();return;}
    if(e.ctrlKey&&k==='l'){e.preventDefault();addr.focus();addr.select();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='a'){e.preventDefault();const ts=$id('pwb-tabsearch'),tb=$id('pwb-tabsearchbtn');if(ts){ts.classList.add('on');ts.style.display='block';if(tb)tb.style.display='none';ts.focus();}return;}
    if(e.ctrlKey&&k==='k'){e.preventDefault();cmdQuery='';openCommandBar();return;}
    if(e.ctrlKey&&k==='f'){e.preventDefault();openFind();return;}
    if(e.ctrlKey&&(k==='='||k==='+')){e.preventDefault();setZoom(getZoom()+0.1);return;}
    if(e.ctrlKey&&k==='-'){e.preventDefault();setZoom(getZoom()-0.1);return;}
    if(e.ctrlKey&&k==='0'){e.preventDefault();setZoom(1);return;}
    if(e.key==='Escape'){hideCtx();closePanel();menu.classList.remove('on');findBar.classList.remove('on');return;}
    if(e.ctrlKey&&k==='p'){e.preventDefault();api.print_page();return;}
    if(e.ctrlKey&&k==='h'){e.preventDefault();openHistoryPanel();return;}
    if(e.ctrlKey&&k==='j'){e.preventDefault();openDownloadsPanel();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='o'){e.preventDefault();openBookmarksPanel();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='delete'){e.preventDefault();api.clear_browsing_data().then(ok=>noteOrToast('清除浏览数据', ok?'已清除 Cookie / 缓存 / 站点存储':'清除失败（原生接口不可用）'));return;}
    if(e.ctrlKey&&k==='r'){e.preventDefault();api.reload();return;}
    if(e.key==='F12'){e.preventDefault();api.devtools();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='i'){e.preventDefault();api.devtools();return;}
    if(e.ctrlKey&&k==='tab'){e.preventDefault(); if(state.tabs.length>1){ const n=(state.active+(e.shiftKey?-1:1)+state.tabs.length)%state.tabs.length; api.activate_tab(n); } return;}
    if(e.ctrlKey&&e.shiftKey&&(e.key==='PageUp'||e.key==='PageDown')){e.preventDefault(); const d=e.key==='PageUp'?-1:1; api.move_tab(state.active,d).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); return;}
    if(e.key==='F11'){e.preventDefault();api.toggle_fullscreen();return;}
    if(e.ctrlKey&&e.shiftKey&&k==='n'){e.preventDefault();api.toggle_private().then(s=>{state=Object.assign(state,s);render();});return;}
    if(e.key==='F5'){e.preventDefault();api.reload();return;}
    if(e.key==='F2'){const _t=_et(e); const tg=((_t&&_t.tagName)||'').toUpperCase();if(tg!=='INPUT'&&tg!=='TEXTAREA'){e.preventDefault();renameActiveTab();return;}}
    if(e.ctrlKey&&e.shiftKey&&k==='t'){e.preventDefault();api.reopen_tab();return;}
    if(e.ctrlKey&&k==='t'){e.preventDefault();api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } });return;}
    if(e.ctrlKey&&k==='w'){e.preventDefault();api.close_tab();return;}
    if(e.ctrlKey&&k==='d'){e.preventDefault();api.toggle_bookmark().then(refreshBookmarks);return;}
    if(e.altKey&&e.key==='ArrowLeft'){api.go_back();return;}
    if(e.altKey&&e.key==='ArrowRight'){api.go_forward();return;}
    if(e.altKey&&e.key==='Home'){api.home();return;}
    if(e.altKey&&k>='1'&&k<='9'){
      const idx=parseInt(k,10)-1;
      if(idx>=0 && idx<state.tabs.length){ e.preventDefault(); api.activate_tab(idx); return; }
    }
    if(e.ctrlKey&&k==='u'){e.preventDefault();api.navigate('view-source:'+location.href);return;}
    if(e.ctrlKey&&k==='s'&&!e.shiftKey){e.preventDefault();doMhtml();return;}
  },true);

  // 真实导航状态轮询（页内点击链接 / 前进后退 / SPA pushState 时同步地址栏与按钮）
  setInterval(async ()=>{
    try{
      if(!api||document.hidden) return;
      const st=await api.get_state();
      if(st){
        const urlChanged=st.url!==state.url;
        const dt=document.title||'';
        let titleChanged=false;
        if(dt && dt!==st.title){
          st.title=dt; titleChanged=true;
          if(st.tabs&&st.tabs[st.active]) st.tabs[st.active].title=dt;
          try{ api.set_title(dt); }catch(e){}
        }
        if(urlChanged||titleChanged||st.private!==state.private||st.can_back!==state.can_back||st.can_forward!==state.can_forward||st.title!==state.title||st.favicon!==state.favicon||st.audio!==state.audio||st.tabs.length!==state.tabs.length||st.active!==state.active){
          state=Object.assign(state,st); render();
          if(urlChanged){ refreshBookmarks(); try{ hist=await api.get_history(80)||[]; }catch(e){} }
        }
      }
    }catch(e){}
  },900);

  }catch(e){ window.__pwbBootError=String((e&&e.stack)||e); }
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

