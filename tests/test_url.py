"""URL 规范化与搜索回退测试。"""
import pytest

from pwbrowser.url import ENGINES, engine_url, normalize_url

SEARCH = "https://www.bing.com/search?q={q}"


def test_plain_domain_gets_scheme():
    assert normalize_url("example.com", SEARCH) == "https://example.com"
    assert normalize_url("example.com/path?x=1", SEARCH) == "https://example.com/path?x=1"


def test_scheme_preserved():
    assert normalize_url("http://a.com", SEARCH) == "http://a.com"
    assert normalize_url("file:///C:/x/y.html", SEARCH) == "file:///C:/x/y.html"
    assert normalize_url("https://a.com", SEARCH) == "https://a.com"


def test_search_engine_fallback_encoding():
    assert normalize_url("hello world", SEARCH) == "https://www.bing.com/search?q=hello+world"
    assert normalize_url("中文 搜索", SEARCH) == "https://www.bing.com/search?q=%E4%B8%AD%E6%96%87+%E6%90%9C%E7%B4%A2"


def test_empty_and_whitespace():
    assert normalize_url("", SEARCH) is None
    assert normalize_url("   ", SEARCH) is None


def test_ip_and_ipv6():
    assert normalize_url("192.168.1.1:8080/x", SEARCH) == "http://192.168.1.1:8080/x"
    assert normalize_url("localhost:3000", SEARCH) == "http://localhost:3000"


def test_localhost_without_port():
    assert normalize_url("localhost/x", SEARCH) == "https://localhost/x"


@pytest.mark.parametrize(
    "raw",
    ["localhost/x", "127.0.0.1:8080", "a.b.c", "a/b/c", "http://a", "https://a.com:443/p"],
)
def test_is_url_cases(raw):
    assert normalize_url(raw, SEARCH) is not None


def test_engine_url_uses_engine():
    assert engine_url("bing", "python") == "https://www.bing.com/search?q=python"
    assert engine_url("baidu", "python") == "https://www.baidu.com/s?wd=python"


def test_engine_url_unknown_falls_back_to_bing():
    assert engine_url("nope", "python") == ENGINES["bing"].format(q="python")


@pytest.mark.parametrize(
    "raw",
    ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,<h1>x</h1>", "vbscript:msgbox(1)"],
)
def test_dangerous_schemes_rejected(raw):
    assert normalize_url(raw, SEARCH) is None




def test_translate_url_only_http():
    from pwbrowser.url import translate_url

    out = translate_url("https://example.com/a?b=1")
    assert out.startswith("https://www.translatetheweb.com/?")
    assert "to=zh-CHS" in out and "example.com" in out
    assert translate_url("javascript:alert(1)") is None
    assert translate_url("") is None
