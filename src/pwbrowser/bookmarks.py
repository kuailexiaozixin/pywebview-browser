"""书签导入/导出：Netscape Bookmark HTML（Edge/Chrome/Firefox 通用格式），纯标准库实现。"""
from html import escape
from html.parser import HTMLParser


def to_netscape_html(bookmarks: list, title: str = "PyWebView Browser Bookmarks") -> str:
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        f"<TITLE>{escape(title)}</TITLE>",
        f"<H1>{escape(title)}</H1>",
        "<DL><p>",
    ]
    for b in bookmarks:
        if not isinstance(b, dict):
            continue
        url = str(b.get("url") or "").strip()
        if not url:
            continue
        t = escape(str(b.get("title") or url))
        ts = int(b.get("ts") or 0)
        lines.append(f'    <DT><A HREF="{escape(url, quote=True)}" ADD_DATE="{ts}">{t}</A>')
    lines.append("</DL><p>")
    return "\n".join(lines) + "\n"


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._href: str | None = None
        self._title: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            self._href = href
            self._title = []

    def handle_data(self, data):
        if self._href is not None:
            self._title.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            url = self._href.strip()
            if url and not url.lower().startswith(("javascript:", "data:", "vbscript:")):
                title = "".join(self._title).strip() or url
                self.items.append({"url": url, "title": title})
            self._href = None
            self._title = []


def parse_netscape_html(html: str) -> list[dict]:
    """解析书签 HTML（含 Chrome/Edge 导出的嵌套 DL），返回 [{url,title}]；坏输入返回空列表。"""
    if not html or not isinstance(html, str):
        return []
    p = _Parser()
    try:
        p.feed(html)
        p.close()
    except Exception:
        return []
    return p.items
