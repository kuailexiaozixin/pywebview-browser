"""URL 规范化与搜索回退（纯函数）。

规则（scheme 缺失时）：
  - 形如 host[:port] 且端口存在 → http://
  - 其他可识别为 URL 的输入 → https://
  - 其余 → 交给搜索引擎模板 {q} 编码
"""
import re
from urllib.parse import quote, quote_plus

ENGINES = {
    "bing": "https://www.bing.com/search?q={q}",
    "google": "https://www.google.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
    "baidu": "https://www.baidu.com/s?wd={q}",
    "brave": "https://search.brave.com/search?q={q}",
}

DEFAULT_ENGINE = "bing"


def engine_url(name: str, query: str) -> str:
    return ENGINES.get(name, ENGINES[DEFAULT_ENGINE]).format(q=quote_plus(query))

_URL_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?//|^[\w.-]+(?:[/:?@#&=.,%~+\-]|$)")


def looks_like_url(raw: str) -> bool:
    if not raw:
        return False
    if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I):
        return True
    head, sep, tail = raw.partition("/")
    if sep:
        return bool(tail.strip(":/?@#&=.,%~+-_")) or True
    return bool(head) and ("." in head or ":" in head)


def normalize_url(raw: str, engine: str) -> str | None:
    """把地址栏输入归一化为 URL；识别失败时回退到搜索引擎模板。危险 scheme 拒绝（防页内自 XSS）。"""
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw.lower().startswith(("javascript:", "data:", "vbscript:")):
        return None
    if looks_like_url(raw):
        if "://" in raw:
            return raw
        return ("http://" if ":" in raw else "https://") + raw
    encoded = quote_plus(raw)
    return engine.format(q=encoded)


_TRANSLATE = "https://www.translatetheweb.com/?from=&to={to}&a={url}"


def translate_url(url: str, to: str = "zh-CHS") -> str | None:
    """生成整页翻译 URL（Bing 网页翻译代理）；仅 http/https 可用。"""
    if not url or not url.lower().startswith(("http://", "https://")):
        return None
    return _TRANSLATE.format(to=to, url=quote(url, safe=""))
