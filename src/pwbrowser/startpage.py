"""本地新标签页（NTP）：标准库 http.server 托管的瞬时页面，离线可用。

对标 Edge 新标签页：搜索框（走用户所选引擎，经 js_api.navigate）+ 书签快捷方式。
通过 127.0.0.1 随机端口提供，真实 URL 可被地址栏/历史记录正确使用。
"""
import http.server

HTML = """<!doctype html>
<meta charset="utf-8">
<title>新标签页</title>
<style>
  *{box-sizing:border-box}
  body{margin:0;min-height:100vh;font:15px/1.6 system-ui,"Segoe UI",sans-serif;color:#1c2430;
       background:linear-gradient(135deg,#eef4ff 0%,#f7fbff 45%,#fff6ec 100%);
       display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px}
  h1{font-size:30px;margin:0;font-weight:600;letter-spacing:.5px}
  form{display:flex;gap:8px;width:min(560px,86vw)}
  input{flex:1;padding:12px 18px;border-radius:22px;border:1px solid #d7e0ea;font-size:15px;
        outline:none;box-shadow:0 4px 14px rgba(30,50,80,.08)}
  input:focus{border-color:#2f6fd0}
  button{padding:0 22px;border-radius:22px;border:none;background:#2f6fd0;color:#fff;font-size:14px;cursor:pointer}
  #links{display:flex;flex-wrap:wrap;gap:10px;max-width:min(680px,86vw);justify-content:center}
  #links a{background:#fff;border:1px solid #e3e9f0;border-radius:10px;padding:8px 14px;color:#1c2430;
           text-decoration:none;font-size:13px;box-shadow:0 2px 8px rgba(30,50,80,.06)}
  #links a:hover{border-color:#2f6fd0;color:#2f6fd0}
  #recent{display:flex;flex-wrap:wrap;gap:8px;max-width:min(680px,86vw);justify-content:center}
  #recent a{color:#3a4a5c;text-decoration:none;font-size:12px;background:#eef2f7;border-radius:8px;padding:4px 10px;max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #recent a:hover{color:#2f6fd0}
  small{color:#5a6b7f}
</style>
<body>
  <h1>PyWebView Browser</h1>
  <form id="f"><input id="q" placeholder="搜索网页或输入网址" autocomplete="off"><button>搜索</button></form>
  <div id="links"></div>
  <div id="recent"></div>
  <small>本地新标签页 · 离线可用</small>
<script>
(function(){
  function api(){ return window.pywebview && window.pywebview.api && typeof window.pywebview.api.get_state==='function' ? window.pywebview.api : null; }
  document.getElementById('f').addEventListener('submit', function(e){
    e.preventDefault();
    var q = document.getElementById('q').value.trim();
    if(!q) return;
    var a = api(); if(a) a.navigate(q); else location.href = 'https://www.bing.com/search?q=' + encodeURIComponent(q);
  });
  var tries = 0;
  (function load(){
    var a = api();
    if(!a){ if(++tries < 150) setTimeout(load, 100); return; }
    a.get_bookmarks().then(function(list){
      var box = document.getElementById('links');
      (list || []).slice(0, 12).forEach(function(b){
        var el = document.createElement('a');
        el.textContent = b.title || b.url;
        el.title = b.url;
        el.href = '#';
        el.onclick = function(ev){ ev.preventDefault(); a.navigate(b.url); };
        box.appendChild(el);
      });
    }).catch(function(){});
    a.get_history(8).then(function(list){
      var rec = document.getElementById('recent'); rec.innerHTML = '';
      (list || []).forEach(function(h){
        if(!h || !h.url || h.url.indexOf('/newtab') >= 0) return;
        var el = document.createElement('a'); el.textContent = h.title || h.url; el.title = h.url; el.href = '#';
        el.onclick = function(ev){ ev.preventDefault(); a.navigate(h.url); };
        rec.appendChild(el);
      });
    }).catch(function(){});
    if(!window.__ntp_focus){ window.__ntp_focus = true; try{ document.getElementById('q').focus(); }catch(e){} }
  })();
})();
</script>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/newtab") or self.path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(204)
            self.end_headers()

    def log_message(self, *args):
        pass
