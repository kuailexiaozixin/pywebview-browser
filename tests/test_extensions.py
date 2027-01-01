"""扩展发现/校验测试。"""
import json

from pwbrowser.extensions import extensions_dir, read_manifest, scan_extensions


def _ext(root, name, manifest):
    d = root / "extensions" / name
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        manifest if isinstance(manifest, str) else json.dumps(manifest), encoding="utf-8"
    )
    return d


def test_extensions_dir(tmp_path):
    assert extensions_dir(tmp_path) == tmp_path / "extensions"


def test_scan_missing_dir_returns_empty(tmp_path):
    assert scan_extensions(tmp_path / "nope") == []


def test_scan_valid_and_invalid(tmp_path):
    _ext(tmp_path, "a", {"manifest_version": 3, "name": "Alpha", "version": "1.0"})
    _ext(tmp_path, "b", {"manifest_version": 3, "name": "Beta", "version": "2.0"})
    bad = tmp_path / "extensions" / "c"
    bad.mkdir(parents=True)
    (bad / "manifest.json").write_text("{not json", encoding="utf-8")
    _ext(tmp_path, "d", {"name": "NoVersionManifestField"})
    _ext(tmp_path, "e", {"manifest_version": 3, "version": "1.0"})  # 缺 name
    out = scan_extensions(tmp_path / "extensions")
    assert [e["name"] for e in out] == ["Alpha", "Beta"]
    assert out[0]["version"] == "1.0"
    assert out[0]["manifest_version"] == 3
    assert out[0]["dir"].endswith("a")


def test_read_manifest_rejects_non_dict(tmp_path):
    p = tmp_path / "m.json"
    p.write_text("[1,2]", encoding="utf-8")
    assert read_manifest(p) is None
    assert read_manifest(tmp_path / "missing.json") is None


import io
import zipfile


def _make_crx3(files: dict) -> bytes:
    """构造最小 CRX3：Cr24 + 版本3 + header 长度 + 假 header + zip 载荷。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    header = b"\x12\x02id"  # 任意 2 字节 proto 片段
    return b"Cr24\x03\x00\x00\x00" + len(header).to_bytes(4, "little") + header + buf.getvalue()


def test_unpack_crx_extracts_and_validates_manifest(tmp_path):
    from pwbrowser.extensions import unpack_crx

    crx = tmp_path / "demo.crx"
    crx.write_bytes(_make_crx3({"manifest.json": '{"manifest_version":3,"name":"D","version":"1"}',
                                "bg.js": "x"}))
    dest = tmp_path / "out"
    assert unpack_crx(crx, dest) is True
    assert (dest / "manifest.json").is_file() and (dest / "bg.js").read_text(encoding="utf-8") == "x"


def test_unpack_crx_rejects_bad_file(tmp_path):
    from pwbrowser.extensions import unpack_crx

    bad = tmp_path / "bad.crx"
    bad.write_bytes(b"NOPE" * 8)
    assert unpack_crx(bad, tmp_path / "o") is False
    empty = tmp_path / "empty.crx"
    empty.write_bytes(b"Cr24\x03\x00\x00\x00" + (0).to_bytes(4, "little"))
    assert unpack_crx(empty, tmp_path / "o2") is False  # 无 zip 载荷 → BadZipFile → False


def test_valid_store_id_and_url():
    from pwbrowser.extensions import store_crx_url, valid_store_id

    good = "a" * 32
    assert valid_store_id(good) is True
    assert valid_store_id("b" * 31) is False
    assert valid_store_id("q" * 32) is False  # q-p 之外
    u = store_crx_url(good, "chrome")
    assert "clients2.google.com" in u and good in u
    assert "edge.microsoft.com" in store_crx_url(good, "edge")


def test_scan_includes_description(tmp_path):
    d = tmp_path / "exts" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        '{"manifest_version": 3, "name": "D", "version": "1", "description": "desc text"}',
        encoding="utf-8")
    e = scan_extensions(tmp_path / "exts")[0]
    assert e["description"] == "desc text"


def test_read_manifest_resolves_i18n_name(tmp_path):
    """商店扩展 manifest 常写 __MSG_key__，名称存于 _locales/<locale>/messages.json，
    read_manifest 需解析为真实名称（否则界面显示 __MSG_extension_name__）。"""
    d = tmp_path / "ext"
    (d / "_locales" / "zh_CN").mkdir(parents=True)
    (d / "manifest.json").write_text(
        '{"manifest_version": 3, "name": "__MSG_extension_name__", "version": "1",'
        ' "default_locale": "zh_CN", "description": "__MSG_extension_desc__"}',
        encoding="utf-8")
    (d / "_locales" / "zh_CN" / "messages.json").write_text(
        '{"extension_name": {"message": "WeTab\\u65b0\\u6807\\u7b7e\\u9875"},'
        ' "extension_desc": {"message": "desc"}}',
        encoding="utf-8")
    m = read_manifest(d / "manifest.json")
    assert m["name"] == "WeTab新标签页"
    assert m["description"] == "desc"


def test_read_manifest_i18n_falls_back_to_any_locale(tmp_path):
    """无 default_locale 且无 en 时，退回任一可用 _locales 目录；完全没有则保留占位符。"""
    d = tmp_path / "ext2"
    (d / "_locales" / "ja").mkdir(parents=True)
    (d / "manifest.json").write_text(
        '{"manifest_version": 3, "name": "__MSG_extension_name__", "version": "1"}',
        encoding="utf-8")
    (d / "_locales" / "ja" / "messages.json").write_text(
        '{"extension_name": {"message": "Tab"}}', encoding="utf-8")
    assert read_manifest(d / "manifest.json")["name"] == "Tab"
    # 无任何本地化：保留占位符（不臆造）
    d2 = tmp_path / "ext3"
    d2.mkdir()
    (d2 / "manifest.json").write_text(
        '{"manifest_version": 3, "name": "__MSG_extension_name__", "version": "1"}',
        encoding="utf-8")
    assert read_manifest(d2 / "manifest.json")["name"] == "__MSG_extension_name__"


# Controller install_extension_* tests (TDD coverage)
def _ctl(tmp_path):
    from pwbrowser import controller as C
    from tests.test_native_chrome import FakeWindow
    return C.Controller(FakeWindow(), tmp_path / "data.json")


def test_install_extension_file_unpacks_and_registers(tmp_path):
    from pwbrowser.extensions import unpack_crx
    import io, zipfile, os

    ctl = _ctl(tmp_path)
    # build a minimal valid CRX3 in memory
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", '{"manifest_version":3,"name":"Test","version":"1"}')
    crx = b"Cr24\x03\x00\x00\x00" + (4).to_bytes(4, "little") + b"head" + buf.getvalue()
    crx_path = tmp_path / "test.crx"
    crx_path.write_bytes(crx)

    out = ctl.install_extension_file(str(crx_path))
    assert out
    assert out[0]["name"] == "Test"
    # file exists in extensions dir
    ext_dir = os.path.join(str(extensions_dir(os.path.dirname(ctl.data_path))), "test")
    assert os.path.isdir(ext_dir)
    assert os.path.isfile(os.path.join(ext_dir, "manifest.json"))


def test_install_extension_file_rejects_bad_crx(tmp_path):
    ctl = _ctl(tmp_path)
    crx_path = tmp_path / "bad.crx"
    crx_path.write_bytes(b"not a crx")
    out = ctl.install_extension_file(str(crx_path))
    assert out == []


def test_install_extension_store_validates_id(tmp_path):
    ctl = _ctl(tmp_path)
    # invalid ID (wrong length/charset)
    assert ctl.install_extension_store("invalid") == []
    # valid 32-char a-p ID (network may fail, but returns [] gracefully)
    # not calling actual network; logic only
