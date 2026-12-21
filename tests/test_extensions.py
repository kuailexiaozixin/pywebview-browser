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
