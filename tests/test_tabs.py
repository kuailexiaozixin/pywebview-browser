"""标签页状态机测试。"""
import pytest

from pwbrowser.tabs import TabManager


def test_new_tab_is_active():
    m = TabManager()
    assert len(m.tabs) == 0
    m.add("https://a.com")
    assert len(m.tabs) == 1
    assert m.active() is m.tabs[0]
    assert m.tabs[0].url == "https://a.com"


def test_add_sets_title():
    m = TabManager()
    m.add("https://a.com", "A")
    assert m.tabs[0].title == "A"


def test_close_active_promotes_neighbor():
    m = TabManager()
    m.add("https://a.com")
    m.add("https://b.com")
    m.add("https://c.com")
    m.activate(1)
    m.close(1)
    assert m.active().url == "https://c.com"
    assert [t.url for t in m.tabs] == ["https://a.com", "https://c.com"]


def test_close_last_tab_falls_back():
    m = TabManager()
    m.add("https://a.com")
    m.close(0)
    assert len(m.tabs) == 0
    assert m.active() is None


def test_close_background_tab_keeps_active():
    """关闭非活动标签不得切换活动标签（Edge 对齐：用户浏览的页面不应跳变）。"""
    m = TabManager()
    m.add("https://a.com")
    m.add("https://b.com")
    m.add("https://c.com")
    m.activate(0)
    m.close(2)
    assert m.active().url == "https://a.com"
    m.close(1)
    assert m.active().url == "https://a.com"
    assert len(m.tabs) == 1


def test_close_background_keeps_active_among_identical_tabs():
    """回归：活动标签定位必须按对象同一性，不得用 dataclass 值相等——
    多枚同字段标签（如多个同 URL 新建标签）下，关左侧标签会把活动误切到值相等的前邻。"""
    m = TabManager()
    m.add("https://x.example")
    b = m.add("https://x.example")
    c = m.add("https://x.example")
    m.activate(2)
    m.close(0)
    assert m.index == 1 and m.active() is c  # 修复前 list.index() 值相等误命中 b


def test_activate_out_of_range_is_noop():
    m = TabManager()
    m.add("https://a.com")
    m.activate(5)
    assert m.active().url == "https://a.com"


def test_navigate_records_back_stack():
    m = TabManager()
    m.add("https://a.com")
    m.navigate("https://b.com")
    assert m.active().url == "https://b.com"
    assert m.active().back == ["https://a.com"]
    assert m.active().forward == []


def test_navigate_clears_forward():
    m = TabManager()
    m.add("https://a.com")
    m.navigate("https://b.com")
    m.go_back()
    assert m.active().url == "https://a.com"
    m.navigate("https://b.com")
    m.navigate("https://c.com")
    assert m.active().forward == []


def test_go_back_and_forward():
    m = TabManager()
    m.add("https://a.com")
    m.navigate("https://b.com")
    m.navigate("https://c.com")
    assert m.go_back().url == "https://b.com"
    assert m.go_back().url == "https://a.com"
    assert m.go_back() is None
    assert m.go_forward().url == "https://b.com"
    assert m.go_forward().url == "https://c.com"
    assert m.go_forward() is None


def test_reload_keeps_history():
    m = TabManager()
    m.add("https://a.com")
    m.navigate("https://b.com")
    m.reload()
    assert m.active().url == "https://b.com"
    assert m.active().back == ["https://a.com"]


def test_go_back_restores_url():
    m = TabManager()
    m.add("https://a.com")
    m.navigate("https://b.com")
    m.go_back()
    assert m.active().url == "https://a.com"


def test_state_roundtrip():
    m = TabManager()
    m.add("https://a.com", "A")
    m.add("https://b.com", "B")
    m.navigate("https://c.com")
    m.go_back()
    m.activate(0)
    s = m.state()
    m2 = TabManager.from_state(s)
    assert [t.url for t in m2.tabs] == ["https://a.com", "https://b.com"]
    assert m2.active().url == "https://a.com"
    assert m2.tabs[1].back == []
    assert m2.tabs[1].forward == ["https://c.com"]


def test_can_go_back_forward():
    m = TabManager()
    m.add("https://a.com")
    assert not m.can_back()
    assert not m.can_forward()
    m.navigate("https://b.com")
    assert m.can_back()
    assert not m.can_forward()
    m.go_back()
    assert m.can_forward()
    assert not m.can_back()


def test_set_group_and_roundtrip():
    m = TabManager()
    m.add("https://a.com")
    m.add("https://b.com")
    m.set_group(1, "组1", "#d13438")
    assert m.tabs[1].group == "组1" and m.tabs[1].color == "#d13438"
    m.set_group(5, "x")  # 越界 no-op
    assert m.tabs[0].group == ""
    m2 = TabManager.from_state(m.state())
    assert m2.tabs[1].group == "组1" and m2.tabs[1].color == "#d13438"


def test_set_group_empty_clears_color():
    m = TabManager()
    m.add("https://a.com")
    m.set_group(0, "组1", "#ff8c00")
    m.set_group(0, "", "#ff8c00")
    assert m.tabs[0].group == "" and m.tabs[0].color == ""


def test_pinned_and_muted_roundtrip():
    m = TabManager()
    m.add("https://a.com")
    m.tabs[0].pinned = True
    m.tabs[0].muted = True
    m2 = TabManager.from_state(m.state())
    assert m2.tabs[0].pinned is True and m2.tabs[0].muted is True


def test_back_stack_is_capped():
    from pwbrowser.tabs import STACK_CAP

    m = TabManager()
    m.add("https://e0.example")
    for i in range(1, STACK_CAP + 60):
        m.navigate(f"https://e{i}.example")
    assert len(m.tabs[0].back) == STACK_CAP
    assert m.tabs[0].back[-1] == f"https://e{STACK_CAP + 58}.example"
    assert m.tabs[0].back[0] == "https://e59.example"


def test_reorder_tabs_keeps_active():
    m = TabManager()
    m.add("https://a.com")
    m.add("https://b.com")
    m.add("https://c.com")
    m.activate(1)  # active b
    m.reorder(1, 2)  # -> [a, c, b]
    assert [t.url for t in m.tabs] == ["https://a.com", "https://c.com", "https://b.com"]
    assert m.active().url == "https://b.com" and m.index == 2
    m.reorder(0, 0)
    m.reorder(0, 9)
    m.reorder(-1, 0)
    assert [t.url for t in m.tabs] == ["https://a.com", "https://c.com", "https://b.com"]
    assert m.active().url == "https://b.com"


def test_reorder_keeps_active_among_identical_tabs():
    """回归：拖动排序后按对象同一性解析活动标签——
    两枚同字段标签下 reorder 会把活动误切到值相等的那枚。"""
    m = TabManager()
    a = m.add("https://x.example")
    m.add("https://x.example")  # b（字段与 a 完全相同）
    m.activate(0)  # active = a
    m.reorder(1, 0)  # [b, a]
    assert [t.url for t in m.tabs] == ["https://x.example", "https://x.example"]
    assert m.index == 1 and m.active() is a  # 修复前 list.index() 值相等误命中 b（index 0）


def test_from_state_skips_malformed_tab_entries():
    m = TabManager.from_state({"tabs": [{"title": "no url"}, "garbage", None,
                                          {"url": "https://ok.example", "title": "OK"}], "index": 2})
    assert [t.url for t in m.tabs] == ["https://ok.example"]
    assert m.index == 0  # 有效条目重排后 clamp


def test_move_tab_within_bounds_and_pinned_block():
    """move(i, delta)：左/右移一步；固定标签与非固定标签之间不跨界（Edge 固定标签恒在最左）。"""
    m = TabManager()
    a = m.add("a"); b = m.add("b"); c = m.add("c")
    m.activate(1)
    m.move(1, 1)
    assert [t.url for t in m.tabs] == ["a", "c", "b"]
    assert m.active().url == "b"  # 活动标签跟随移动
    m.move(2, -1)
    assert [t.url for t in m.tabs] == ["a", "b", "c"]
    # 边界：越界不改变顺序
    m.move(0, -1)
    assert [t.url for t in m.tabs] == ["a", "b", "c"]
    m.move(2, 1)
    assert [t.url for t in m.tabs] == ["a", "b", "c"]
    # 固定标签不许右移跨入非固定区；非固定不许左移跨入固定区
    a.pinned = True
    m.move(0, 1)
    assert [t.url for t in m.tabs] == ["a", "b", "c"]
    m.move(1, -1)
    assert [t.url for t in m.tabs] == ["a", "b", "c"]


def test_reorder_pinned_stays_first():
    """拖拽重排后固定标签仍排在非固定之前（Edge 语义）。"""
    m = TabManager()
    a = m.add("a"); b = m.add("b"); c = m.add("c")
    m.set_pinned(1, True)  # Edge 语义：固定即归位到最左
    assert [t.url for t in m.tabs] == ["b", "a", "c"]
    m.reorder(2, 0)  # 非固定 c 拖到最左 → 不允许越过固定区
    assert [t.url for t in m.tabs][0] == "b"
