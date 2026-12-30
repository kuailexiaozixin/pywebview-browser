"""标签页状态机（纯数据结构，无 GUI 依赖）。

每个标签持有独立的前进/后退栈；导航在入口处统一走 navigate()，
使非法状态（forward 非空时导航）不可构造。
"""
from dataclasses import dataclass, field

STACK_CAP = 200


@dataclass(slots=True)
class Tab:
    url: str
    title: str = ""
    back: list = field(default_factory=list)
    forward: list = field(default_factory=list)
    group: str = ""
    color: str = ""
    pinned: bool = False
    pinned_url: str = ""  # 固定瞬间记录的 URL（关闭固定标签=重置回该 URL，Edge/dsurf 对标）
    muted: bool = False
    custom_title: str = ""  # 用户重命名（页面标题同步不覆盖；空串=未重命名）


class TabManager:
    def __init__(self, tabs: list[Tab] | None = None, index: int = 0):
        self.tabs: list[Tab] = tabs or []
        self.index = index

    def add(self, url: str, title: str = "") -> Tab:
        tab = Tab(url, title)
        self.tabs.append(tab)
        self.index = len(self.tabs) - 1
        return tab

    def activate(self, i: int) -> None:
        if 0 <= i < len(self.tabs):
            self.index = i

    def active(self) -> Tab | None:
        return self.tabs[self.index] if self.tabs else None

    def can_back(self) -> bool:
        return bool(self.active() and self.active().back)

    def can_forward(self) -> bool:
        return bool(self.active() and self.active().forward)

    def close(self, i: int | None = None) -> None:
        i = self.index if i is None else i
        if not 0 <= i < len(self.tabs):
            return
        active = self.tabs[self.index]
        del self.tabs[i]
        # 保持活动标签不变（Edge 对齐）；关活动标签则提拔右侧邻页。
        # 用对象同一性定位（dataclass 值相等的标签必须区分）：
        if not self.tabs:
            self.index = -1
        elif i == self.index:
            self.index = min(i, len(self.tabs) - 1)
        else:
            self.index = next((k for k, t in enumerate(self.tabs) if t is active), self.index)

    def reorder(self, old: int, new: int) -> None:
        if not (0 <= old < len(self.tabs)) or not (0 <= new < len(self.tabs)) or old == new:
            return
        tab = self.tabs[old]
        # 固定标签恒在最左（Edge 语义）：非固定不能插到固定之前，固定不能插到非固定之后
        npin = sum(1 for t in self.tabs if t.pinned)
        if tab.pinned:
            new = min(new, max(npin - 1, 0))
        else:
            new = max(new, npin)
        if new == old:
            return
        active_tab = self.active()
        self.tabs.pop(old)
        self.tabs.insert(new, tab)
        if active_tab is not None:
            self.index = next((k for k, t in enumerate(self.tabs) if t is active_tab), 0)

    def move(self, i: int, delta: int) -> None:
        """相邻移动一步（Ctrl+Shift+PgUp/PgDn）；固定/非固定区之间不跨界。"""
        if not 0 <= i < len(self.tabs) or delta == 0:
            return
        j = i + (1 if delta > 0 else -1)
        if not 0 <= j < len(self.tabs):
            return
        if self.tabs[i].pinned != self.tabs[j].pinned:
            return
        active_tab = self.active()
        tab = self.tabs.pop(i)
        self.tabs.insert(j, tab)
        if active_tab is not None:
            self.index = next((k for k, t in enumerate(self.tabs) if t is active_tab), 0)

    def navigate(self, url: str) -> None:
        tab = self.active()
        if not tab:
            return
        tab.back.append(tab.url)
        if len(tab.back) > STACK_CAP:
            del tab.back[: len(tab.back) - STACK_CAP]
        tab.forward.clear()
        tab.url = url

    def set_group(self, i: int, name: str, color: str = "") -> None:
        if 0 <= i < len(self.tabs):
            self.tabs[i].group = name
            self.tabs[i].color = color if name else ""

    def set_pinned(self, i: int, pinned: bool) -> None:
        """固定/取消固定并把标签归位（Edge：固定标签恒在最左，取消固定移到固定区之后）。"""
        if not 0 <= i < len(self.tabs):
            return
        tab = self.tabs[i]
        tab.pinned = bool(pinned)
        active_tab = self.active()
        self.tabs.pop(i)
        if pinned:
            pos = sum(1 for t in self.tabs if t.pinned)
            self.tabs.insert(pos, tab)
        else:
            pos = sum(1 for t in self.tabs if t.pinned)
            self.tabs.insert(pos, tab)
        if active_tab is not None:
            self.index = next((k for k, t in enumerate(self.tabs) if t is active_tab), 0)

    def set_title(self, i: int, title: str) -> None:
        """重命名标签：设 custom_title；空串清除（回退页面真实标题）。"""
        if 0 <= i < len(self.tabs):
            self.tabs[i].custom_title = str(title or "")

    def effective_title(self, i: int) -> str:
        """标签显示标题：custom_title 优先，否则页面 title/url。"""
        if 0 <= i < len(self.tabs):
            t = self.tabs[i]
            return t.custom_title or t.title or t.url
        return ""

    def reload(self) -> None:
        tab = self.active()
        if tab:
            tab.forward.clear()

    def go_back(self) -> Tab | None:
        tab = self.active()
        if tab and tab.back:
            tab.forward.insert(0, tab.url)
            tab.url = tab.back.pop()
            return tab
        return None

    def go_forward(self) -> Tab | None:
        tab = self.active()
        if tab and tab.forward:
            tab.url = tab.forward.pop(0)
            return tab
        return None

    def state(self) -> dict:
        return {
            "tabs": [
                {"url": t.url, "title": t.title, "back": t.back, "forward": t.forward,
                 "group": t.group, "color": t.color, "pinned": t.pinned, "pinned_url": t.pinned_url, "muted": t.muted,
                 "custom_title": t.custom_title}
                for t in self.tabs
            ],
            "index": self.index,
        }

    @classmethod
    def from_state(cls, s: dict) -> "TabManager":
        tabs = []
        for t in s.get("tabs", []) or []:
            if not isinstance(t, dict) or not t.get("url"):
                continue
            tabs.append(Tab(t["url"], t.get("title", ""), list(t.get("back", [])), list(t.get("forward", [])),
                         t.get("group", ""), t.get("color", ""), bool(t.get("pinned", False)), str(t.get("pinned_url", "")), bool(t.get("muted", False)),
                         str(t.get("custom_title", ""))))
        idx = min(max(int(s.get("index", 0)), 0), len(tabs) - 1) if tabs else 0
        return cls(tabs, idx)
