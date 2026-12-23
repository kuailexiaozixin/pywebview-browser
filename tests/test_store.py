"""JSON 持久化与纯数据操作测试。"""
import pytest

from pwbrowser.store import (
    HISTORY_CAP,
    DEFAULTS,
    load_data,
    record_history,
    save_data,
    toggle_bookmark,
    merge_bookmarks,
    record_download,
    update_download,
    clear_finished_downloads,
    update_bookmark,
    remove_bookmark,
    remove_history,
    reorder_bookmark,
    save_window_size,
)


def test_load_missing_returns_defaults(tmp_path):
    assert load_data(tmp_path / "data.json") == DEFAULTS


def test_save_load_roundtrip(tmp_path):
    p = tmp_path / "data.json"
    data = load_data(p)
    data["settings"]["home"] = "https://example.com"
    save_data(p, data)
    assert load_data(p)["settings"]["home"] == "https://example.com"


def test_load_partial_file_merges_defaults(tmp_path):
    p = tmp_path / "data.json"
    p.write_text('{"settings": {"home": "https://example.com"}}', encoding="utf-8")
    data = load_data(p)
    assert data["settings"]["home"] == "https://example.com"
    assert data["settings"]["engine"] == DEFAULTS["settings"]["engine"]
    assert data["bookmarks"] == []
    assert data["history"] == []


def test_load_corrupt_file_falls_back_to_defaults(tmp_path):
    p = tmp_path / "data.json"
    p.write_text("{not json", encoding="utf-8")
    assert load_data(p) == DEFAULTS


def test_load_non_dict_root_falls_back_to_defaults(tmp_path):
    p = tmp_path / "data.json"
    for bad in ("[1,2]", "null", "\"just a string\"", "42"):
        p.write_text(bad, encoding="utf-8")
        assert load_data(p) == DEFAULTS


def test_load_malformed_coerced_to_defaults(tmp_path):
    p = tmp_path / "data.json"
    p.write_text(
        '{"settings": "not a dict", "session": [1,2], "bookmarks": null,'
        '"history": {"x": 1}, "downloads": 123}', encoding="utf-8")
    data = load_data(p)
    assert data["settings"] == DEFAULTS["settings"]
    assert data["session"] == DEFAULTS["session"]
    assert data["bookmarks"] == data["history"] == data["downloads"] == []


def test_record_history_dedupes_consecutive(tmp_path):
    data = load_data(tmp_path / "data.json")
    record_history(data, "https://a.com", "A")
    record_history(data, "https://b.com", "B")
    record_history(data, "https://a.com", "A")
    assert [e["url"] for e in data["history"]] == ["https://a.com", "https://b.com", "https://a.com"]


def test_record_history_tolerates_malformed_last_entry(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["history"] = [{"title": "no url key"}]
    record_history(data, "https://a.com", "A")  # 不抛 KeyError
    record_history(data, "https://a.com", "A")   # 与末条 url 相同 → 去重
    assert len(data["history"]) == 2
    assert data["history"][-1]["url"] == "https://a.com"


def test_record_history_recovers_non_list_history(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["history"] = {"oops": True}
    record_history(data, "https://a.com", "A")
    assert isinstance(data["history"], list)
    assert data["history"][-1]["url"] == "https://a.com"


def test_record_history_caps(tmp_path):
    data = load_data(tmp_path / "data.json")
    for i in range(HISTORY_CAP + 5):
        record_history(data, f"https://h{i}.com", str(i))
    assert len(data["history"]) == HISTORY_CAP
    assert data["history"][-1]["url"] == f"https://h{HISTORY_CAP + 4}.com"


def test_toggle_bookmark_add_and_remove(tmp_path):
    data = load_data(tmp_path / "data.json")
    toggle_bookmark(data, "https://a.com", "A")
    assert [b["url"] for b in data["bookmarks"]] == ["https://a.com"]
    toggle_bookmark(data, "https://a.com", "A")
    assert data["bookmarks"] == []
    toggle_bookmark(data, "https://a.com", "A")
    assert [b["url"] for b in data["bookmarks"]] == ["https://a.com"]
    assert data["bookmarks"][0]["title"] == "A"


def test_record_and_update_download(tmp_path):
    from pwbrowser.store import DOWNLOADS_CAP, record_download, update_download

    data = load_data(tmp_path / "data.json")
    record_download(data, "https://a.com/x.zip", "C:/dl/x.zip")
    record_download(data, "https://a.com/x.zip", "C:/dl/x.zip", "completed")  # 同 path 更新
    assert len(data["downloads"]) == 1
    assert data["downloads"][0]["state"] == "completed"
    assert update_download(data, "C:/dl/x.zip", "interrupted") is True
    assert update_download(data, "C:/dl/none.zip", "x") is False
    for i in range(DOWNLOADS_CAP + 5):
        record_download(data, f"https://e/{i}", f"C:/dl/{i}")
    assert len(data["downloads"]) == DOWNLOADS_CAP


def test_downloads_dir_returns_string_and_fallback(monkeypatch):
    import pwbrowser.store as st

    assert isinstance(st.downloads_dir(), str) and st.downloads_dir()
    monkeypatch.setattr("winreg.OpenKey", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    assert st.downloads_dir().endswith("Downloads")


def test_download_progress_fields(tmp_path):
    from pwbrowser.store import record_download, update_download_progress

    data = load_data(tmp_path / "data.json")
    record_download(data, "https://a/b.zip", "C:/dl/b.zip", received=10, total=100)
    assert data["downloads"][0]["received"] == 10 and data["downloads"][0]["total"] == 100
    assert update_download_progress(data, "C:/dl/b.zip", 55, 100) is True
    assert data["downloads"][0]["received"] == 55
    assert update_download_progress(data, "C:/dl/none.zip", 1, 2) is False


def test_remove_history_single_and_by_url(tmp_path):
    from pwbrowser.store import record_history, remove_history

    data = load_data(tmp_path / "data.json")
    record_history(data, "https://a.com", "A")
    record_history(data, "https://b.com", "B")
    record_history(data, "https://a.com", "A")
    a_ts = [h["ts"] for h in data["history"] if h["url"] == "https://a.com"]
    assert remove_history(data, "https://a.com", a_ts[0]) is True
    assert len([h for h in data["history"] if h["url"] == "https://a.com"]) == 1
    assert remove_history(data, "https://a.com") is True
    assert [h["url"] for h in data["history"]] == ["https://b.com"]
    assert remove_history(data, "https://none.com") is False


def test_merge_bookmarks_dedupe_and_count(tmp_path):
    from pwbrowser.store import merge_bookmarks

    data = load_data(tmp_path / "data.json")
    merge_bookmarks(data, [{"url": "https://a.com", "title": "A"}])
    added = merge_bookmarks(data, [
        {"url": "https://a.com", "title": "A2"},
        {"url": "https://b.com", "title": "B"},
        {"url": "", "title": "bad"},
    ])
    assert added == 1
    assert [b["url"] for b in data["bookmarks"]] == ["https://a.com", "https://b.com"]
    assert data["bookmarks"][0]["title"] == "A"


def test_update_bookmark_cases(tmp_path):
    from pwbrowser.store import toggle_bookmark, update_bookmark

    data = load_data(tmp_path / "data.json")
    toggle_bookmark(data, "https://a.com", "A")
    toggle_bookmark(data, "https://b.com", "B")
    assert update_bookmark(data, "https://a.com", "https://a.com", "A2") is True
    assert data["bookmarks"][0]["title"] == "A2"
    assert update_bookmark(data, "https://a.com", "https://c.com", "C") is True
    assert data["bookmarks"][0]["url"] == "https://c.com"
    assert update_bookmark(data, "https://c.com", "https://b.com", "dup") is False
    assert update_bookmark(data, "https://c.com", "   ", "x") is False
    assert update_bookmark(data, "https://missing.com", "https://d.com", "D") is False
    assert update_bookmark(data, "https://c.com", "https://e.com", "") is True
    assert data["bookmarks"][0]["title"] == "https://e.com"


def test_clear_finished_downloads(tmp_path):
    from pwbrowser.store import clear_finished_downloads, record_download, update_download

    data = load_data(tmp_path / "data.json")
    record_download(data, "https://a/1.zip", "C:/dl/1.zip", "in_progress")
    record_download(data, "https://a/2.zip", "C:/dl/2.zip", "in_progress")
    record_download(data, "https://a/3.zip", "C:/dl/3.zip", "in_progress")
    update_download(data, "C:/dl/2.zip", "completed")
    update_download(data, "C:/dl/3.zip", "interrupted")
    assert clear_finished_downloads(data) == 2
    assert [d["path"] for d in data["downloads"]] == ["C:/dl/1.zip"]
    assert clear_finished_downloads(data) == 0


def test_save_data_is_compact(tmp_path):
    from pwbrowser.store import save_data

    p = tmp_path / "d.json"
    save_data(p, load_data(p))
    text = p.read_text(encoding="utf-8")
    assert "\n" not in text.strip()
    assert "settings" in text


def test_reorder_bookmark(tmp_path):
    from pwbrowser.store import reorder_bookmark, toggle_bookmark

    data = load_data(tmp_path / "data.json")
    for u in ("https://a.com", "https://b.com", "https://c.com"):
        toggle_bookmark(data, u, u)
    assert reorder_bookmark(data, 2, 0) is True
    assert [b["url"] for b in data["bookmarks"]] == ["https://c.com", "https://a.com", "https://b.com"]
    assert reorder_bookmark(data, 0, 2) is True
    assert [b["url"] for b in data["bookmarks"]] == ["https://a.com", "https://b.com", "https://c.com"]
    assert reorder_bookmark(data, 0, 0) is False
    assert reorder_bookmark(data, -1, 0) is False
    assert reorder_bookmark(data, 0, 9) is False


def test_merge_bookmarks_skips_malformed_items(tmp_path):
    data = load_data(tmp_path / "data.json")
    n = merge_bookmarks(data, [{"url": "https://a.com"}, "garbage", None, {"url": ""}])
    assert n == 1
    assert [b["url"] for b in data["bookmarks"]] == ["https://a.com"]


def test_record_download_recovers_non_list_downloads(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["downloads"] = {"oops": True}
    record_download(data, "https://e/x.zip", "C:/x.zip")
    assert isinstance(data["downloads"], list)
    assert data["downloads"][0]["path"] == "C:/x.zip"


def test_clear_finished_downloads_skips_malformed(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["downloads"] = [{"path": "C:/a.zip", "state": "in_progress"}, "garbage", {"state": "completed"}]
    n = clear_finished_downloads(data)
    assert n == 2  # garbage + completed 被清除
    assert [d["path"] for d in data["downloads"]] == ["C:/a.zip"]


def test_update_download_skips_malformed(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["downloads"] = [{"path": "C:/a.zip"}, "garbage"]
    assert update_download(data, "C:/a.zip", "completed") is True
    assert data["downloads"][0]["state"] == "completed"


def test_update_bookmark_skips_malformed(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["bookmarks"] = [{"url": "https://a.com"}, "garbage"]
    assert update_bookmark(data, "https://a.com", "https://b.com", "B") is True
    assert data["bookmarks"][0]["url"] == "https://b.com"


def test_remove_history_skips_malformed(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["history"] = [{"url": "https://h.com", "ts": 1}, "garbage"]
    assert remove_history(data, "https://h.com", 1) is True
    assert data["history"] == []


def test_toggle_bookmark_recovers_non_list(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["bookmarks"] = "notalist"
    assert toggle_bookmark(data, "https://a.com", "A") is True
    assert data["bookmarks"] == [{"url": "https://a.com", "title": "A", "ts": data["bookmarks"][0]["ts"]}]


def test_load_data_coerces_settings_window(tmp_path):
    p = tmp_path / "data.json"
    p.write_text('{"settings": {"window": "bad"}}', encoding="utf-8")
    assert load_data(p)["settings"]["window"] == {}
    p.write_text('{"settings": {"window": {"width": 800}}}', encoding="utf-8")
    assert load_data(p)["settings"]["window"]["width"] == 800
    assert load_data(p)["settings"]["window"]["height"] == 760  # 默认合并


def test_save_window_size_basic(tmp_path):
    data = load_data(tmp_path / "data.json")
    out = save_window_size(data, 1280, 900)
    assert out["settings"]["window"] == {"width": 1280, "height": 900}
    save_data(tmp_path / "data.json", out)
    assert load_data(tmp_path / "data.json")["settings"]["window"] == {"width": 1280, "height": 900}


def test_save_window_size_same_memory(tmp_path):
    data = load_data(tmp_path / "data.json")
    assert save_window_size(data, 1200, 800) is data


def test_save_window_size_rejects_invalid(tmp_path):
    data = load_data(tmp_path / "data.json")
    save_window_size(data, 1, 2)  # 过小 → 默认
    assert data["settings"]["window"] == {"width": 1100, "height": 760}
    save_window_size(data, "big", 800)  # 非整数 → 默认
    assert data["settings"]["window"] == {"width": 1100, "height": 760}
    save_window_size(data, 8000, 800)  # 过大 → 默认
    assert data["settings"]["window"] == {"width": 1100, "height": 760}


def test_save_window_size_non_dict_data(tmp_path):
    assert save_window_size("not a dict", 800, 600) == "not a dict"
    assert save_window_size(None, 800, 600) is None


def test_save_window_size_missing_window_key(tmp_path):
    data = {"settings": {}}
    save_window_size(data, 1024, 768)
    assert data["settings"]["window"] == {"width": 1024, "height": 768}


def test_remove_bookmark_filters_malformed(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["bookmarks"] = [{"url": "https://a.com"}, "garbage", {"url": "https://b.com"}]
    assert remove_bookmark(data, "https://a.com") is True
    assert data["bookmarks"] == [{"url": "https://b.com"}]


def test_update_bookmark_writes_back(tmp_path):
    data = load_data(tmp_path / "data.json")
    data["bookmarks"] = [{"url": "https://a.com", "title": "A"}, "garbage"]
    assert update_bookmark(data, "https://a.com", "https://b.com", "B") is True
    assert data["bookmarks"] == [{"url": "https://b.com", "title": "B"}]


def test_all_mutation_writers_persist(tmp_path):
    """防御：写回类函数在过滤畸形条目后必须回写 data（防静默 no-op）。"""
    data = load_data(tmp_path / "data.json")
    data["bookmarks"] = [{"url": "https://a.com", "title": "A"}, "garbage"]
    update_bookmark(data, "https://a.com", "https://b.com", "B")
    assert data["bookmarks"] == [{"url": "https://b.com", "title": "B"}]
    data["history"] = [{"url": "https://h.com", "ts": 1}, "garbage"]
    remove_history(data, "https://h.com", 1)
    assert data["history"] == []
    data["bookmarks"] = [{"url": "https://a.com"}, {"url": "https://b.com"}]
    reorder_bookmark(data, 1, 0)
    assert [b["url"] for b in data["bookmarks"]] == ["https://b.com", "https://a.com"]
