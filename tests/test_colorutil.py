"""WCAG 对比度：调色板与注入 UI 一致性 + AA 阈值测试。"""
import pytest

from colorutil import PALETTE, contrast_ratio
from pwbrowser import ui


def test_known_contrast_values():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)
    assert contrast_ratio("#ffffff", "#ffffff") == pytest.approx(1.0, abs=0.001)


def test_palette_colors_exist_in_injected_css():
    css = ui._CSS.lower()
    for theme, colors in PALETTE.items():
        for name, value in colors.items():
            assert value.lower() in css, f"{theme}.{name}={value} 不在注入 CSS 中"


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("text_key", ["fg", "mut"])
@pytest.mark.parametrize("bg_key", ["bg", "chrome"])
def test_text_pairs_meet_wcag_aa(theme, text_key, bg_key):
    c = PALETTE[theme]
    assert contrast_ratio(c[text_key], c[bg_key]) >= 4.5, f"{theme} {text_key} on {bg_key}"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_mark_highlight_contrast(theme):
    assert contrast_ratio("#1b1b1b", "#ffd54a") >= 7.0
