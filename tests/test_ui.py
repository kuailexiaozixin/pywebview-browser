"""注入外壳 JS 的结构与语法守护（纯字符串检查 + node --check）。"""
import shutil
import subprocess

from pwbrowser import ui


def test_chrome_js_parses_with_node(tmp_path):
    node = shutil.which("node")
    if not node:
        return
    js = ui.chrome_js()
    f = tmp_path / "chrome.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]


def test_bootstrap_never_calls_raf_without_callback():
    """无参 requestAnimationFrame() 会在 Promise executor 里抛 TypeError，
    杀死整个外壳 bootstrap（Edge 商店页 body 未就绪时必现 → 无工具栏）。"""
    import re
    js = ui.chrome_js()
    assert not re.search(r"requestAnimationFrame\(\s*\)", js), "requestAnimationFrame 必须传回调"


def test_bootstrap_is_trusted_types_safe():
    """Edge 扩展商店等页启用 require-trusted-types-for：innerHTML / insertAdjacentHTML
    赋值会抛 TypeError，整个外壳不渲染。统一走 setHTMLUnsafe（回退 DOMParser）+ importNode。"""
    import re
    js = ui.chrome_js()
    code = "\n".join(l for l in js.splitlines() if not l.strip().startswith("//"))
    assert "insertAdjacentHTML" not in code
    assert not re.search(r"\.innerHTML\s*=", code), "外壳不得直接赋值 innerHTML"
    # Chrome Web Store 拒绝 defaultPolicy（保持 null）时 DOMParser 也要 TrustedHTML；
    # 用 setHTMLUnsafe（不受 TT 约束）挂载，DOMParser 仅作旧版回退。
    assert "setHTMLUnsafe" in js
    assert "DOMParser" in js


def test_shell_is_top_frame_only():
    """顶层 frame 守卫：iframe 内不再注入外壳（实测 iframe 曾被重复注入并顶开内容）。"""
    js = ui.chrome_js()
    head = js[js.index("(async function(){"):js.index("(async function(){")+200]
    assert "window.top!==window.self" in head and "return;" in head


def test_shell_mounts_in_shadow_dom_with_constructable_stylesheet():
    """外壳必须挂进 open shadow root（页面 CSS 渗不进）+ constructable stylesheet（绕 CSP style-src），失败回退 <style>。"""
    js = ui.chrome_js()
    assert "attachShadow({mode:'open'})" in js
    assert "new CSSStyleSheet()" in js and "replaceSync(" in js and "adoptedStyleSheets" in js
    # 内部查询走 shadow root，不再 document.getElementById('pwb...')
    assert "document.getElementById('pwb" not in js
    assert "$id('pwb" in js


def test_shell_watchdog_reinserts_host_and_shell():
    """SPA 整页重写删掉宿主/外壳时，MutationObserver 自动重插。"""
    js = ui.chrome_js()
    assert "MutationObserver" in js
    assert "isConnected" in js and "appendChild(host)" in js
    assert "!$id('pwb')" in js
    # 空 shadow root（重型 SPA 清空后无 mutation）也能被有界自愈定时器重挂
    assert "setInterval" in js and "clearInterval(h)" in js


def test_shell_padding_uses_css_vars_not_body_padding():
    """不抢站点 body.paddingTop：用 documentElement 的 --pwb-top/--pwb-left + 文档级样式表让位。"""
    js = ui.chrome_js()
    assert "body.style.paddingTop" not in js
    assert "--pwb-top" in js and "--pwb-left" in js
    assert "setProperty('--pwb-top'" in js


def test_shell_tightens_webview_api_for_external_origins():
    """外部站点不得拥有完整 window.pywebview.api（壳持闭包引用不受影响）；本机内建页保留。"""
    js = ui.chrome_js()
    assert "window.pywebview.api===api" in js and "Object.create(null)" in js
    assert "127.0.0.1" in js and "localhost" in js


def test_mount_loops_terminate():
    """setHTMLUnsafe 挂载用 while(firstChild) 移动节点；若里面用 importNode（克隆不删原节点）
    会死循环，导致整个外壳（标签栏/工具栏）永远挂不上、页面主线程卡死。"""
    import re
    js = ui.chrome_js()
    # 不允许 while(...firstChild) ... importNode 的组合（importNode 不移动节点）
    bad = re.search(r"while\([^)]*firstChild[^)]*\)[^;{]*importNode", js)
    assert not bad, "while(firstChild)+importNode 会死循环：应直接 appendChild(firstChild) 移动节点"
    # 必须有移动节点的写法
    assert "appendChild(tmp.firstChild)" in js


def test_html_parse_sinks_go_through_trusted_types_policy():
    """Chrome 应用商店等页 CSP 拒绝 defaultPolicy（trustedTypes.defaultPolicy 保持 null）时，
    直接把字符串喂给 setHTMLUnsafe / DOMParser.parseFromString 会抛 requires 'TrustedHTML'。
    所有 HTML 解析入口必须先经命名策略 createHTML() 包装。"""
    import re
    js = ui.chrome_js()
    # 存在策略包装函数
    assert "function _pwbTrust(" in js
    assert "createPolicy('pwb-html'" in js
    # 所有解析 sink 都经过 _pwbTrust
    assert "setHTMLUnsafe(_pwbTrust(" in js
    assert "parseFromString(_pwbTrust(" in js
    # 不允许把未包装的字符串直接 feeding parseFromString
    raw = re.findall(r"parseFromString\((?!_pwbTrust)", js)
    assert not raw, "parseFromString 的入参必须经 _pwbTrust 包装"



def test_refresh_bookmarks_rerenders_star():
    js = ui.chrome_js()
    assert "async function refreshBookmarks(){ bookmarks=await api.get_bookmarks()||[]; render(); }" in js


def test_drag_drop_urls_and_files():
    """拖放（Edge 对标）：URL/uri-list/纯文本 URL → 新标签；文件 → file:// 标签；整窗高亮提示。"""
    js = ui.chrome_js()
    assert "addEventListener('dragover'" in js
    assert "addEventListener('drop'" in js
    assert "text/uri-list" in js
    assert "pwb-drophl" in ui._HTML
    assert "#pwb-drophl" in ui._CSS
    # 文件路径 → file:// URL 编码（encodeURIComponent 后还原冒号，Windows 盘符可用）
    assert "encodeURIComponent" in js


def test_ctrl_d_updates_star():
    js = ui.chrome_js()
    assert "api.toggle_bookmark().then(refreshBookmarks)" in js


def test_svg_isolation_from_page_css():
    """页面裸元素选择器隔离：注入外壳与页面同处一 DOM 树，页面对裸 svg 的样式会污染工具栏图标。
    example.com 的 /s.js 注入 svg{display:block;margin:-2.75em auto 0;opacity:.55}，
    曾把导航按钮图标上推 ~18px（仅 example.com 错位）。#pwb svg 的 ID 级优先级必须压制该规则。"""
    css = ui._CSS
    assert "#pwb svg{" in css
    # 必须重置被页面泄露的属性
    seg = css[css.index("#pwb svg{"):]
    seg = seg[: seg.index("}") + 1]
    assert "margin:0" in seg and "padding:0" in seg and "opacity:1" in seg


def test_toolbar_omni_fixed_height_matches_buttons():
    """药丸高度必须与工具栏按钮严格等高（32px），杜绝字体度量差异导致药丸撑高而按钮显得靠上。"""
    css = ui._CSS
    seg = css[css.index("#pwb-omni{"):]
    seg = seg[: seg.index("}") + 1]
    assert "height:32px" in seg
    assert "min-height" not in seg
    assert "box-sizing:border-box" in seg


def test_star_handler_awaits_refresh():
    js = ui.chrome_js()
    assert "if(a==='star'){await api.toggle_bookmark(); await refreshBookmarks(); return;}" in js


def test_star_on_uses_strict_url_match():
    js = ui.chrome_js()
    assert "cur=state.start&&state.url===state.start?" in js
    assert "bookmarks.some(b=>b.url===cur)" in js
    assert "star.classList.toggle('on',on)" in js


def test_doc_start_js_includes_user_scripts():
    out = ui.doc_start_js(["console.log(1)", "window.x=2"])
    assert out.startswith(ui.chrome_js())
    assert "(function(){console.log(1)})()" in out
    assert "(function(){window.x=2})()" in out


def test_css_has_focus_visible_and_contrast_vars():
    css = ui._CSS
    assert ":focus-visible" in css and "outline:2px solid var(--hi)" in css
    assert "#pwb.dark{" in css


def test_find_bar_html_has_match_counter_and_buttons():
    css = ui._CSS
    assert "#pwb-findprev" in css
    assert "#pwb-findnext" in css
    assert "#pwb-findct" in css
    assert "border-radius:4px" in css
    assert "font-size:11px" in css

    html = ui._HTML
    assert 'id="pwb-findprev"' in html
    assert 'id="pwb-findnext"' in html
    assert 'id="pwb-findct"' in html


def test_find_js_uses_native_cdp_find_session():
    js = ui.chrome_js()
    assert "api.find(q, true, true)" in js      # findStart：新词 findFirst 开会话
    assert "api.find(_findSession, !back, false)" in js  # findStep：续会话
    assert "api.find('', true, false)" in js    # findStop：空词结束会话清高亮
    assert "function findCount(q)" in js
    assert "ct.textContent=n>0?String(n):'未找到'" in js
    assert "findBar.classList.toggle('nofound'" in js
    assert "_findTimer" in js
    assert "ArrowLeft" in js
    assert "ArrowRight" in js
    assert "findQ.addEventListener('input'" in js
    assert "$id('pwb-findprev').addEventListener" in js
    assert "$id('pwb-findnext').addEventListener" in js
    assert "window.find(" not in js  # 旧 Web API window.find 在 WebView2 无效，禁用
    # CDP 会话防抖：快速连击输入不逐键 findFirst；step 时若防抖未落则先 flush 再跳
    assert "_findCdTimer=setTimeout(" in js
    assert "if(_findCdTimer) clearTimeout(_findCdTimer)" in js
    # 计数缓存：同词同 Aa 态不重复扫 innerText（文档起始脚本每页重建，导航自动失效）
    assert "_findCntCache" in js


def test_find_case_sensitivity_toggle():
    js = ui.chrome_js()
    assert "pwb-findcs" in js
    assert "_findCS=!_findCS" in js
    assert "findCs.classList.toggle('on',_findCS)" in js
    html = ui._HTML
    assert 'id="pwb-findcs"' in html


def test_bookmark_export_result_does_not_hijack_panel():
    js = ui.chrome_js()
    assert "resultPanel" in js and "noteOrToast" in js
    assert "else toast('已保存：'+p)" in js
    assert "noteOrToast('清除浏览数据'" in js


def test_adblock_toggle_in_menu():
    js = ui.chrome_js()
    html = ui._HTML
    assert 'id="pwb-adblocktoggle"' in html
    assert "api.set_adblock(abt.checked)" in js
    assert "已开启广告/追踪拦截" in js


def test_find_bar_nofound_css():
    css = ui._CSS
    assert "#pwb-find.nofound #pwb-findq" in css
    assert "#c42b1c" in css


def test_tab_middle_click_close():
    js = ui.chrome_js()
    assert "el.onauxclick=(e)=>{ if(e.button===1){ e.preventDefault(); api.close_tab(i).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); } };" in js


def test_tab_close_button_refreshes_state():
    """关闭标签后端返回 state → 前端立即重渲染（修复：关后台标签 UI 不刷新，靠误切活动标签掩盖）。"""
    js = ui.chrome_js()
    assert "api.close_tab(i).then(s=>{ if(s){ state=Object.assign(state,s); render(); } })" in js


def test_pinned_tab_close_resets_not_removes():
    """固定标签关闭 = 重置到固定 URL 并保留（Edge/dsurf ZenPinnedTabManager 对标）。"""
    js = ui.chrome_js()
    # close_tab 对 pinned 标签走 reset 分支（controller 层已测）；UI 关闭按钮统一走 close_tab
    assert "api.close_tab(i).then(s=>{ if(s){ state=Object.assign(state,s); render(); } })" in js


def test_state_poll_watches_tab_changes():
    """轮询条件含标签数/活动索引变化：关标签（URL 不变）时也能重渲染（修复：close 后轮询盲区）。"""
    js = ui.chrome_js()
    assert "st.tabs.length!==state.tabs.length||st.active!==state.active" in js


def test_tab_context_menu_hides_hover():
    """右键标签先收悬停卡片：避免 hover 卡片与右键菜单重叠遮挡菜单项点击（真实 UX 修复）。"""
    js = ui.chrome_js()
    assert "hideHover();  // 收悬停卡片" in js


def test_tab_close_right_menu_item():
    """关闭右侧标签页（Edge/Chrome 右键菜单）：菜单项 + close_tabs_right 回传 state 重渲染。"""
    js = ui.chrome_js()
    assert "'关闭右侧标签页'" in js
    assert "api.close_tabs_right(i)" in js


def test_new_tab_immediate_render():
    """新建标签后端返回 state → 前端立即重渲染（同 URL 跳过加载时不再等 900ms 轮询；perf new_tab_ms 回归守护）。"""
    js = ui.chrome_js()
    assert "api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } })" in js
    assert "api.new_tab(b.url).then(s=>{ if(s){ state=Object.assign(state,s); render(); } })" in js
    assert "api.new_tab(href).then(s=>{ if(s){ state=Object.assign(state,s); render(); } })" in js



def test_tabstrip_dblclick_new_tab():
    js = ui.chrome_js()
    assert "tabsEl.ondblclick=(e)=>{ if(e.target===tabsEl) api.new_tab().then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); };" in js


def test_fav_bookmark_middle_click_opens_new_tab():
    js = ui.chrome_js()
    assert "el.onauxclick=(e)=>{ if(e.button===1){ e.preventDefault(); api.new_tab(b.url).then(s=>{ if(s){ state=Object.assign(state,s); render(); } }); } };" in js


def test_poll_rerenders_on_private_change():
    js = ui.chrome_js()
    assert "st.private!==state.private" in js


def test_addr_autocomplete_suggestions():
    js = ui.chrome_js()
    assert "renderSugg" in js and "#pwb-sugg" in js
    assert "api.get_history(80)" in js
    assert "role='option'" in js or 'role="option"' in js or "setAttribute('role','option')" in js


def test_fullscreen_and_private_shortcuts():
    js = ui.chrome_js()
    assert "e.key==='F11'" in js and "api.toggle_fullscreen()" in js
    assert "e.shiftKey&&k==='n'" in js and "api.toggle_private()" in js
    assert "e.shiftKey&&k==='delete'" in js and "api.clear_browsing_data()" in js
    assert "e.shiftKey&&k==='a'" in js and "pwb-tabsearch" in js
    assert "e.altKey&&e.key==='Home'" in js and "api.home()" in js
    assert "k==='u'" in js and "view-source:" in js


def test_ctrl_s_save_page_shortcut():
    """Ctrl+S → doMhtml()（与菜单同入口：弹结果面板；Edge 另存为 / dsurf Ctrl+S 对齐）。"""
    js = ui.chrome_js()
    assert "e.ctrlKey&&k==='s'" in js and "doMhtml();return" in js


def test_tab_scroll_native_only():
    """标签溢出滚动只用原生滚动条（用户反馈：自定义大 ‹/› 与原生滚动条端钮功能重复）。
    flex 容器 + min-width:0 使 #pwb-tabs 可横向滚动；无 pwb-tabscroll 按钮。"""
    js = ui.chrome_js()
    html = ui._HTML
    css = ui._CSS
    assert 'id="pwb-tabstrip"' in html
    assert "pwb-tabscroll" not in html and "pwb-tabscroll" not in js
    assert "#pwb-tabstrip{display:flex;align-items:center" in css
    assert "#pwb-tabs{flex:1;min-width:0;" in css and "overflow-x:auto" in css
    assert "::-webkit-scrollbar" in css  # 细滚动条（Edge 风格）
    assert "opacity:0;padding:0 2px" in css and "#pwb-tab.on b{opacity:.7" in css  # 关闭按钮 hover 显示


def test_tab_group_rendered_in_header():
    js = ui.chrome_js()
    assert "pwb-ghdr" in js
    assert "标签组" in js
    assert "移出分组" in js
    assert "加入新分组" in js

def test_tab_group_collapse_context_menu():
    js = ui.chrome_js()
    assert "关闭组" in js and "取消分组" in js


def test_alt_number_jumps_tab():
    js = ui.chrome_js()
    assert "e.altKey&&k>='1'&&k<='9'" in js


def test_ctrl_tab_cycles_tabs():
    js = ui.chrome_js()
    assert "k==='tab'" in js and "activate_tab" in js


def test_middle_click_link_opens_new_tab():
    js = ui.chrome_js()
    assert "e.button===1" in js and "api.new_tab(href)" in js


def test_tab_duplicate_context_menu():
    js = ui.chrome_js()
    assert "复制标签页" in js and "api.duplicate_tab(i)" in js


def test_tab_pin_and_mute_ui():
    js = ui.chrome_js()
    assert "t.pinned" in js and "t.muted" in js
    assert "set_tab_pinned" in js and "set_tab_muted" in js
    assert "固定标签" in js and "静音标签" in js
    assert "b.t.pinned?1:0" in js  # 固定标签排前


def test_addr_suggest_hides_on_outside_click():
    js = ui.chrome_js()
    assert "document.addEventListener('mousedown'" in js


def test_sidebar_html_includes_pwb_sidebar():
    """侧边栏 HTML 结构存在（打开/关闭 + 快捷入口）。"""
    html = ui._HTML
    assert 'id="pwb-sidebar"' in html or 'data-act="sbsearch"' in html


def test_sidebar_toggle_buttons_exist():
    """侧边栏开关按钮在菜单中存在。"""
    html = ui._HTML
    assert 'data-act="sidebar"' in html or '侧边栏' in html
    html = ui._HTML
    assert 'data-act="sbsearch"' in html
    assert 'data-act="bm"' in html
    assert 'data-act="hist"' in html
    assert 'data-act="dl"' in html
    assert 'data-act="ext"' in html
    assert 'data-act="sbclose"' in html

def test_addr_autocomplete_dedupes_by_url():
    js = ui.chrome_js()
    assert "const seen=new Set()" in js
    assert "if(!x.url||seen.has(x.url)) return false; seen.add(x.url);" in js


def test_ext_panel_folder_install_and_description():
    js = ui.chrome_js()
    assert "从本地文件夹安装（未打包）" in js and "webkitdirectory" in js
    assert "install_extension_folder_b64" in js
    assert "function b64(buf)" in js
    assert "x.description" in js  # 卡片显示描述（Edge 对齐）


def test_ext_panel_card_click():
    """点击扩展卡片打开详情面板（Edge 对齐行为）。"""
    js = ui.chrome_js()
    # 卡片存在于面板中，且面板有卡片结构
    assert "pwb-ext-panel" in js
    assert "pwb-ext-card" in js
    # 卡片详情交互结构：头部、状态、操作按钮
    assert "card-header" in js
    assert "card-status" in js
    assert "card-actions" in js


def test_addr_security_icon_switches():
    js = ui.chrome_js()
    assert "u.startsWith('https://')" in js
    assert "u.startsWith('http://')" in js
    assert "pwb-omni-ic" in js


def test_tab_search_input():
    js = ui.chrome_js()
    assert "pwb-tabsearch" in js and "搜索标签页" in js
    assert "ts.classList.toggle('on')" in js
    assert "t.style.display!=='none'" in js  # 过滤隐藏


def test_loadbar_and_history_clear_data():
    js = ui.chrome_js()
    assert "pwb-loadbar" in js and "state.loading" in js
    assert "清除浏览数据（Cookie / 缓存 / 站点存储）" in js
    assert "r.act==='clearData'" in js


def test_toast_and_addr_paste_go():
    js = ui.chrome_js()
    assert "function toast(text)" in js and "pwb-toast" in js
    assert "粘贴并跳转" in js
    assert "navigator.clipboard.readText" in js
    assert "下载完成" in js  # 下载完成 toast


def test_addr_clear_button_and_bookmark_import_toast():
    js = ui.chrome_js()
    assert "pwb-addr-clear" in js
    assert "ac.onclick" in js  # 清除点击
    assert "已导入" in js and "toast(n>0" in js


def test_ext_panel_card_layout():
    """扩展面板采用 Edge 对齐的卡片布局。"""
    js = ui.chrome_js()
    assert "pwb-ext-panel" in js          # Grid 容器
    assert "pwb-ext-card" in js           # 卡片
    assert "card-header" in js            # 卡片头部
    assert "card-status" in js            # 启用/停用状态标记
    assert "card-actions" in js           # 操作按钮区域
    assert "enabled" in js and "disabled" in js  # 状态类名
    assert "从本地文件夹安装（未打包）" in js and "webkitdirectory" in js


def test_ext_panel_detail_panel():
    js = ui.chrome_js()
    assert "ℹ 详细信息" in js
    assert "扩展详情" in js


def test_command_bar_opens_with_ctrl_k():
    js = ui.chrome_js()
    assert "openCommandBar" in js
    assert "ctrlKey&&k==='k'" in js or "ctrlKey&&k==='K'" in js


def test_command_bar_ranks_tabs_bookmarks_history():
    js = ui.chrome_js()
    assert "pwb-cmd" in js or "openCommandBar" in js
    assert "正在浏览" in js
    assert "书签" in js
    assert "历史记录" in js


def test_command_bar_actions_section():
    js = ui.chrome_js()
    assert "快速操作" in js or "cmdActions" in js
    assert "cmdReopen" in js and "api.reopen_tab()" in js


def test_command_bar_match_executes_in_javascript():
    node = shutil.which("node")
    if not node:
        return
    js = ui.chrome_js()
    fn = js[js.index("function cmdMatch(t){"):js.index("\n  function openCommandBar()")]
    script = "let cmdQuery='exa'; " + fn + " if(!cmdMatch('Example')||cmdMatch('Other'))process.exit(1);"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_command_bar_preserves_original_tab_indices():
    js = ui.chrome_js()
    assert ".map((t,i)=>({" not in js[js.index("function openCommandBar()"):js.index("\n  function getZoom()")]
    assert "idx:i" in js


def test_command_bar_input_uses_arrow_and_enter():
    js = ui.chrome_js()
    assert "panel.style.display==='block'" in js
    assert "typing&&$id('pwb-title').textContent.startsWith('命令栏')" in js


def test_command_bar_focuses_filter_and_matches_tab_url():
    js = ui.chrome_js()
    assert "cmdMatch((t.title||'')+' '+(t.url||''))" in js
    body = js[js.index("function openCommandBar()"):js.index("\n  function getZoom()")]
    assert "f.focus()" in body
    assert ".filter(a=>cmdMatch(a.label))" in body


def test_sidebar_css_exists():
    css = ui._CSS
    assert "#pwb-sidebar" in css


def test_sidebar_menu_toggle_option():
    html = ui._HTML
    assert 'data-act="sbsearch"' in html


def test_sidebar_menu_options_exist():
    html = ui._HTML
    assert 'data-act="sbsearch"' in html
    assert 'data-act="bm"' in html
    assert 'data-act="hist"' in html
    assert 'data-act="dl"' in html
    assert 'data-act="ext"' in html
    assert 'data-act="sbclose"' in html


def test_sidebar_js_toggle_and_shortcut():
    js = ui.chrome_js()
    assert "function toggleSidebar" in js
    assert "pwb_sidebar" in js
    assert "e.shiftKey&&k==='s'" in js
    assert "applySidebar" in js
    assert "sbclose" in js


def test_sidebar_menu_entry_exists():
    html = ui._HTML
    assert 'data-act="sidebar"' in html
    assert '侧边栏' in html


def test_settings_menu_profile_flags():
    html = ui._HTML
    assert 'id="pwb-pwautosavetoggle"' in html
    assert 'id="pwb-autofilltoggle"' in html
    assert 'id="pwb-trackingselect"' in html


def test_profile_flag_js_wiring():
    js = ui.chrome_js()
    assert "pwb-pwautosavetoggle" in js
    assert "pwb-autofilltoggle" in js
    assert "pwb-trackingselect" in js
    assert "api.set_profile_flag" in js

def test_tab_rename_context_menu_and_prompt():
    """重命名标签（dsurf ZenTabRenamer / Edge 对标）：右键菜单项 + prompt 回传 + 空串取消不改名。"""
    js = ui.chrome_js()
    assert "'重命名标签'" in js
    assert "window.prompt('重命名标签', t.title||t.url)" in js
    assert "typeof n==='string'" in js
    assert "api.rename_tab(i,n)" in js


def test_tab_rename_f2_shortcut():
    """F2 重命名当前标签页；输入框聚焦时不触发。"""
    js = ui.chrome_js()
    assert "renameActiveTab" in js
    assert "if(e.key==='F2')" in js
    assert "tg!=='INPUT'&&tg!=='TEXTAREA'" in js
    html = ui._HTML
    assert "F2" in js  # 快捷键一览含 F2 条目


def test_ext_popover_toolbar_markup_and_actions():
    """Edge 扩展弹层：工具栏扩展按钮 → 小窗（固定到工具栏/启用开关/删除/网站访问权限/管理/商店/CRX 搜索）。"""
    js = ui.chrome_js()
    html = ui._HTML
    css = ui._CSS
    assert 'id="pwb-extpop"' in html
    assert "pwb-extpop" in js
    assert "showExtPop" in js
    assert "固定到工具栏" in js and "取消固定" in js
    assert "网站访问权限" in js
    assert "管理扩展" in js
    assert "获取 Microsoft Edge 扩展" in js
    assert "获取 Chrome 扩展" in js
    assert "crxsoso" in js
    assert ".pwb-extpop-row" in css
    assert "set_extension_pinned" in js


def test_store_install_button_and_target_detection():
    """Edge/Chrome 商店详情页「安装此扩展」：解析 32 位扩展 ID → install_extension_store 直接装入。
    WebView2 无法执行 Edge 内部 ms-edge:addoninstaller，商店原生「获取」因 Sec-CH-UA 含
    "Microsoft Edge WebView2" 而被判定不兼容；本按钮走官方 CRX 端点绕过该限制。"""
    html = ui._HTML
    js = ui.chrome_js()
    css = ui._CSS
    assert 'id="pwb-storeinstall"' in html and 'data-act="storeinstall"' in html
    assert "pwbStoreTarget" in js
    # Edge 加载项详情 URL：/addons/detail/<slug>/<32 位 a-p ID>（JS 中斜杠转义为 \/）
    assert "addons\\/detail" in js and "microsoftedge" in js
    assert "chromewebstore.google.com" in js
    assert "install_extension_store(t.id, t.store)" in js
    assert "#pwb-storeinstall" in css or "#pwb-bar>#pwb-storeinstall" in css


def test_ext_panel_pack_and_dnd_install():
    """扩展管理面板：打包扩展按钮 + 拖拽文件夹/CRX 到面板安装。"""
    js = ui.chrome_js()
    assert "打包扩展" in js
    assert "pack_extension" in js
    assert "webkitGetAsEntry" in js
    assert "install_extension_folder_b64" in js


def test_tab_move_shortcut_and_menu():
    """标签移动：Ctrl+Shift+PgUp/PgDn 左/右移（Chromium 对齐）+ 右键菜单项。"""
    js = ui.chrome_js()
    assert "PageUp" in js and "PageDown" in js and "shiftKey" in js
    assert "move_tab" in js
    assert "向左移动标签" in js or "向右移动标签" in js


def test_devtools_shortcuts_and_menu():
    """Edge 对齐：F12 / Ctrl+Shift+I 打开开发者工具，页面右键/菜单含入口。"""
    js = ui.chrome_js()
    assert "e.key==='F12'" in js and "api.devtools()" in js
    assert "e.ctrlKey&&e.shiftKey&&k==='i'" in js
    assert "检查元素" in js
    assert "开发者工具" in js
