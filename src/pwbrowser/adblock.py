"""广告/追踪拦截（Edge 对齐）：ABP 语法子集解析 + URL 匹配（纯标准库）。

规则来源：
  - 内置极简主机黑名单（默认开启，可关闭）
  - data/adblock/*.txt：EasyList 等文本规则，仅解析 ||domain^ 与 @@||domain^ 例外
实现通道：WebView2 原生 CDP Network.setBlockedURLs（app.py 装配，零第三方依赖）。
"""
import re
from pathlib import Path

_LINE_RE = re.compile(r"^\|\|([A-Za-z0-9._-]+)\^?\s*$")
_ALLOW_RE = re.compile(r"^@@\|\|([A-Za-z0-9._-]+)\^?\s*$")
_HOST_RE = re.compile(r"^https?://([^/?#]+)/", re.I)

# 内置：主流追踪域（评分口径可复现，非商业黑名单）
BUILTIN_HOSTS = [
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "google-analytics.com", "googletagmanager.com", "adservice.google.com",
    "scorecardresearch.com", "quantserve.com", "adnxs.com", "criteo.com",
    "taboola.com", "outbrain.com", "zedo.com", "advertising.com",
]


def parse_hosts(text: str) -> tuple[set[str], set[str]]:
    """解析 EasyList 文本：||domain^ 入黑名单，@@||domain^ 入例外；其余行忽略。"""
    hosts: set[str] = set()
    allow: set[str] = set()
    for line in (text or "").splitlines():
        line = line.strip()
        m = _ALLOW_RE.match(line)
        if m:
            allow.add(m.group(1).lower())
            continue
        m = _LINE_RE.match(line)
        if m:
            hosts.add(m.group(1).lower())
    return hosts, allow


def load_hosts(rules_dir) -> tuple[set[str], set[str]]:
    """内置黑名单 + 目录下 *.txt 规则合并（存在性宽容）。"""
    hosts = {h.lower() for h in BUILTIN_HOSTS}
    allow: set[str] = set()
    d = Path(rules_dir) if rules_dir else None
    if d and d.is_dir():
        for f in sorted(d.glob("*.txt")):
            try:
                h, a = parse_hosts(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            hosts |= h
            allow |= a
    return hosts - allow, allow


def is_blocked(url: str, hosts: set[str], allow: set[str]) -> bool:
    """URL 的 host 等于黑名单域或为其子域且不在例外中 → 拦截。"""
    m = _HOST_RE.match(url or "")
    if not m:
        return False
    host = m.group(1).lower()
    if host in allow:
        return False
    if host in hosts:
        return True
    parts = host.split(".")
    for i in range(len(parts) - 1):
        cand = ".".join(parts[i:])
        if cand in allow:
            return False
        if cand in hosts:
            return True
    return False


def to_patterns(hosts: set[str], cap: int = 1000) -> list[str]:
    """黑名单域 → CDP Network.setBlockedURLs 模式：每域两条（裸域 + 子域），
    与 is_blocked 的拦截判定一致（否则裸域请求漏拦）；按字符序取前 cap 个域。"""
    out = [f"*://{k}{h}/*" for h in sorted(hosts)[:cap] for k in ("", "*.")]
    return out
