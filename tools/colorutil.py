"""WCAG 2.x 相对亮度与对比度计算（评测用，纯标准库）。"""
PALETTE = {
    "light": {"bg": "#ffffff", "chrome": "#f3f3f3", "fg": "#1b1b1b", "mut": "#616161", "hi": "#0f6cbd"},
    "dark": {"bg": "#2b2b2b", "chrome": "#202020", "fg": "#f3f3f3", "mut": "#a0a0a0", "hi": "#4da3ff"},
}


def _channel(v: int) -> float:
    c = v / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
    a, b = rel_luminance(fg), rel_luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)
