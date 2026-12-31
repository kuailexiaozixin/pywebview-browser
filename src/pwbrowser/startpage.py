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
       background:linear-gradient(160deg,#eef3fb 0%,#f7f9fc 50%,#f3f2f1 100%);
       display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px}
  h1{font-size:24px;margin:0;font-weight:600;letter-spacing:.3px;color:#1b1b1b}
  form{display:flex;gap:8px;width:min(560px,86vw)}
  input{flex:1;padding:12px 20px;border-radius:999px;border:1px solid #d5dde6;font-size:15px;
        outline:none;box-shadow:0 4px 16px rgba(30,50,80,.09);background:#fff}
  input:focus{border-color:#0f6cbd;box-shadow:0 4px 16px rgba(15,108,189,.16)}
  button{padding:0 22px;border-radius:999px;border:none;background:#0f6cbd;color:#fff;font-size:14px;cursor:pointer}
  button:hover{background:#0c5da4}
  #links{display:flex;flex-wrap:wrap;gap:12px;max-width:min(660px,86vw);justify-content:center}
  #links a{background:#fff;border:1px solid #e3e9f0;border-radius:12px;padding:12px 16px;color:#1c2430;
           text-decoration:none;font-size:12px;box-shadow:0 2px 10px rgba(30,50,80,.07);min-width:104px;
           text-align:center;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #links a:hover{border-color:#0f6cbd;color:#0f6cbd;box-shadow:0 4px 14px rgba(15,108,189,.15)}
  #recent{display:flex;flex-wrap:wrap;gap:8px;max-width:min(680px,86vw);justify-content:center}
  #recent a{color:#3a4a5c;text-decoration:none;font-size:12px;background:#eef2f7;border-radius:8px;padding:4px 10px;max-width:200px;overflow:hidden;display:flex;flex-direction:column;gap:1px}
  #recent small{color:#5a6b7f;font-size:10px}
  #recent a:hover{color:#2f6fd0}
  small{color:#5a6b7f}
</style>
<body>
  <h1>PyWebView Browser</h1>
  <form id="f"><input id="q" placeholder="搜索网页或输入网址" autocomplete="off"><button>搜索</button></form>
  <div id="links"></div>
  <div id="recent"></div>
  <div id="recent-closed" style="display:none;flex-wrap:wrap;gap:8px;max-width:min(680px,86vw);justify-content:center"></div>
  <small id="recent-label" style="display:none">最近关闭</small>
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
    a.get_recent_closed().then(function(closed){
      var rec2 = document.getElementById('recent-closed'); rec2.innerHTML = '';
      (closed || []).slice(0,6).forEach(function(c){
        var el = document.createElement('a'); el.href = '#';
        var t = document.createElement('span'); t.textContent = (c[1]||c[0]).slice(0,24); t.style.cssText='overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:160px'; el.appendChild(t);
        el.title = c[0];
        el.onclick = function(ev){ ev.preventDefault(); a.navigate(c[0]); };
        rec2.appendChild(el);
      });
      rec2.style.display = closed && closed.length ? 'flex' : 'none';
    });
    a.get_history(200).then(function(list){
      var rec = document.getElementById('recent'); rec.innerHTML = '';
      var counts = {}, last = {}, titles = {}, order = [];
      (list || []).forEach(function(h){
        if(!h || !h.url || h.url.indexOf('/newtab') >= 0) return;
        if(!counts[h.url]){ counts[h.url]=0; order.push(h.url); }
        counts[h.url]++; last[h.url]=h.ts||0; titles[h.url]=h.title||titles[h.url]||'';
      });
      order.sort(function(u1,u2){ return (counts[u2]-counts[u1]) || ((last[u2]||0)-(last[u1]||0)); });
      var n = 0;
      order.slice(0,8).forEach(function(u){
        if(n>=8) return; n++;
        var el = document.createElement('a'); el.href = '#';
        var t = document.createElement('span'); t.textContent = titles[u] || u; t.style.cssText='overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:180px'; el.appendChild(t);
        if(last[u]){ var tm = document.createElement('small'); var d=new Date(last[u]*1000), n=new Date(); var same=d.getFullYear()===n.getFullYear()&&d.getMonth()===n.getMonth()&&d.getDate()===n.getDate(); tm.textContent = same ? (String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')) : ((d.getMonth()+1)+'-'+d.getDate()); el.appendChild(tm); }
        el.title = u;
        el.onclick = function(ev){ ev.preventDefault(); a.navigate(u); };
        rec.appendChild(el);
      });
      rec.style.display = n ? 'flex' : 'none';
    }).catch(function(){});
    if(!window.__ntp_focus){ window.__ntp_focus = true; try{ document.getElementById('q').focus(); }catch(e){} }
  })();
})();
</script>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        from pwbrowser import extpage

        if self.path.startswith("/newtab") or self.path == "/":
            page = HTML
        elif self.path.startswith("/extensions"):
            page = extpage.HTML
        else:
            self.send_response(204)
            self.end_headers()
            return
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass
