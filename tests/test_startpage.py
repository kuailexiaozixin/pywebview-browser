"""本地新标签页（NTP）服务测试。"""
import http.server
import threading
import urllib.request

from pwbrowser import startpage


def test_html_has_search_and_bridge():
    assert "搜索网页或输入网址" in startpage.HTML
    assert "pywebview.api" in startpage.HTML
    assert "get_bookmarks" in startpage.HTML


def test_handler_serves_newtab_and_204_else():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), startpage.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        with urllib.request.urlopen(base + "/newtab", timeout=3) as r:
            assert r.status == 200
            assert "PyWebView Browser" in r.read().decode("utf-8")
        with urllib.request.urlopen(base + "/favicon.ico", timeout=3) as r:
            assert r.status == 204
    finally:
        srv.shutdown()
        srv.server_close()


def test_html_has_recent_history_section():
    assert "id=\"recent\"" in startpage.HTML
    assert "get_history" in startpage.HTML
    assert "counts[" in startpage.HTML  # 按频次排序
    assert "counts[u2]-counts[u1]" in startpage.HTML  # 频次优先、其次时间
    assert "list.filter" not in startpage.HTML  # 单遍建表，禁止循环内 O(n) 回扫


def test_html_has_recent_closed_and_time():
    assert "recent-closed" in startpage.HTML
    assert "get_recent_closed" in startpage.HTML
    assert "padStart(2,'0')" in startpage.HTML  # 时间显示
