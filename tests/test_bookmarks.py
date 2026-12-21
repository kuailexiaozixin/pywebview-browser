"""书签 Netscape HTML 导入/导出测试。"""
from pwbrowser.bookmarks import parse_netscape_html, to_netscape_html


def test_roundtrip():
    marks = [{"url": "https://a.com/x?a=1&b=2", "title": "A & B", "ts": 1700000000},
             {"url": "https://b.example/", "title": "B 页", "ts": 0}]
    html = to_netscape_html(marks)
    assert html.startswith("<!DOCTYPE NETSCAPE-Bookmark-file-1>")
    out = parse_netscape_html(html)
    assert [x["url"] for x in out] == ["https://a.com/x?a=1&b=2", "https://b.example/"]
    assert out[0]["title"] == "A & B" and out[1]["title"] == "B 页"


def test_parse_chrome_export_nested_and_skips_bad_schemes():
    html = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
    <DL><p>
      <DT><H3>Folder</H3>
      <DL><p>
        <DT><A HREF="https://nested.example/" ADD_DATE="1">Nested</A>
        <DT><A HREF="javascript:alert(1)">XSS</A>
        <DT><A HREF="data:text/html,x">Data</A>
        <DT><A HREF="https://untitled.example/"></A>
      </DL><p>
      <DT><A HREF="https://top.example/">Top &amp; Title</A>
    </DL><p>"""
    out = parse_netscape_html(html)
    assert [x["url"] for x in out] == ["https://nested.example/", "https://untitled.example/", "https://top.example/"]
    assert out[0]["title"] == "Nested"
    assert out[1]["title"] == "https://untitled.example/"
    assert out[2]["title"] == "Top & Title"


def test_parse_bad_input_returns_empty():
    assert parse_netscape_html("") == []
    assert parse_netscape_html(None) == []
    assert parse_netscape_html("<not html") == []


def test_to_html_skips_empty_urls():
    html = to_netscape_html([{"url": "", "title": "x"}, {"url": "https://ok.example", "title": "OK"}])
    assert "https://ok.example" in html and 'x</A>' not in html


def test_to_netscape_html_skips_malformed_entries():
    out = to_netscape_html([{"url": "https://a.com", "title": "A"}, "garbage", {"title": "no url"}])
    assert "https://a.com" in out
    assert "garbage" not in out.split("A")[0]
