"""广告/追踪拦截：ABP 规则解析 + 匹配（纯逻辑）。"""
from pwbrowser.adblock import is_blocked, load_hosts, parse_hosts, to_patterns


def test_parse_network_rules():
    hosts, allow = parse_hosts("""
! comment
||doubleclick.net^
||googlesyndication.com^
@@||good.example^
example.com##.ad
banner$image
/plainhost^
""")
    assert "doubleclick.net" in hosts
    assert "googlesyndication.com" in hosts
    assert allow == {"good.example"}
    assert all("##" not in h for h in hosts)


def test_parse_skips_invalid_lines():
    hosts, _ = parse_hosts("not a rule with spaces\n$bad\n!\n[]\n")
    assert hosts == set()


def test_is_blocked_subdomain_match():
    hosts, allow = parse_hosts("||doubleclick.net^\n@@||ok.doubleclick.net^")
    assert is_blocked("https://ad.doubleclick.net/ddm/pixel", hosts, allow)
    assert is_blocked("http://doubleclick.net/x", hosts, allow)
    assert not is_blocked("https://example.com/doubleclick", hosts, allow)
    assert not is_blocked("https://ok.doubleclick.net/x", hosts, allow)


def test_is_blocked_handles_bad_url():
    assert not is_blocked("::not a url::", {"doubleclick.net"}, set())
    assert not is_blocked("", {"doubleclick.net"}, set())


def test_load_hosts_builtin_and_user_file(tmp_path):
    (tmp_path / "easylist.txt").write_text("||mytracker.example^", encoding="utf-8")
    hosts, allow = load_hosts(tmp_path)
    assert "mytracker.example" in hosts
    assert "doubleclick.net" in hosts  # 内置列表仍在
    # 无用户文件时仅内置
    hosts2, _ = load_hosts(tmp_path / "nonexistent")
    assert "doubleclick.net" in hosts2


def test_to_patterns_shape_and_cap():
    hosts = {f"h{i}.example" for i in range(600)}
    pats = to_patterns(hosts, cap=300)
    # cap 按域计：每域两条模式（裸域+子域），截断不产生半覆盖域
    assert len(pats) == 600
    assert all(p.endswith("/*") for p in pats)
    assert "*://h0.example/*" in pats and "*://*.h0.example/*" in pats
    assert to_patterns(set()) == []


def test_to_patterns_cover_apex_and_subdomain():
    """is_blocked 说拦截的 URL，CDP 模式必须也覆盖（裸域 + 子域），否则 setBlockedURLs 漏拦。"""
    hosts, allow = parse_hosts("||doubleclick.net^")
    pats = to_patterns(hosts)
    assert "*://doubleclick.net/*" in pats
    assert "*://*.doubleclick.net/*" in pats
