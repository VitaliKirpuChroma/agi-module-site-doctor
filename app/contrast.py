"""Colour contrast as WCAG 2 defines it, for inline styles where both the text and background colour are known."""

import re
from typing import Optional, Tuple

RGB = Tuple[int, int, int]
NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
    "yellow": (255, 255, 0), "orange": (255, 165, 0), "purple": (128, 0, 128), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211),
    "darkgray": (169, 169, 169), "darkgrey": (169, 169, 169), "gainsboro": (220, 220, 220),
    "whitesmoke": (245, 245, 245), "navy": (0, 0, 128), "maroon": (128, 0, 0), "olive": (128, 128, 0),
    "teal": (0, 128, 128), "aqua": (0, 255, 255), "cyan": (0, 255, 255), "fuchsia": (255, 0, 255),
    "magenta": (255, 0, 255), "lime": (0, 255, 0), "pink": (255, 192, 203), "beige": (245, 245, 220),
    "ivory": (255, 255, 240), "khaki": (240, 230, 140), "lightyellow": (255, 255, 224), "lightblue": (173, 216, 230),
    "darkblue": (0, 0, 139), "darkred": (139, 0, 0), "darkgreen": (0, 100, 0), "brown": (165, 42, 42),
    "gold": (255, 215, 0), "tomato": (255, 99, 71), "coral": (255, 127, 80), "salmon": (250, 128, 114),
}
DECL = re.compile(r"(?:^|;)\s*(color|background-color|background)\s*:\s*([^;]+)", re.I)


def parse_color(value: str) -> Optional[RGB]:
    value = (value or "").strip().lower().replace("!important", "").strip()
    if value in NAMED:
        return NAMED[value]
    if value.startswith("#"):
        hexa = value[1:]
        if len(hexa) in (3, 4) and all(c in "0123456789abcdef" for c in hexa):
            if len(hexa) == 4 and hexa[3] != "f":
                return None
            return tuple(int(c * 2, 16) for c in hexa[:3])
        if len(hexa) in (6, 8) and all(c in "0123456789abcdef" for c in hexa):
            if len(hexa) == 8 and hexa[6:] != "ff":
                return None
            return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))
        return None
    match = re.fullmatch(r"rgba?\(\s*([^)]*)\)", value)
    if match:
        parts = [p for p in re.split(r"[\s,/]+", match.group(1)) if p]
        if len(parts) not in (3, 4):
            return None
        if len(parts) == 4:
            alpha = parts[3]
            try:
                a = float(alpha[:-1]) / 100 if alpha.endswith("%") else float(alpha)
            except ValueError:
                return None
            if a < 1:
                return None
        out = []
        for p in parts[:3]:
            try:
                n = float(p[:-1]) * 2.55 if p.endswith("%") else float(p)
            except ValueError:
                return None
            out.append(max(0, min(255, round(n))))
        return tuple(out)
    return None


def luminance(rgb: RGB) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg: RGB, bg: RGB) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def inline_pair(style: str) -> Optional[Tuple[str, str, float]]:
    fg = bg = None
    fg_text = bg_text = ""
    for prop, value in DECL.findall(style or ""):
        prop = prop.lower()
        if prop == "color":
            fg, fg_text = parse_color(value), value.strip()
        else:
            got = parse_color(value)
            if got is not None or prop == "background-color":
                bg, bg_text = got, value.strip()
    if fg is None or bg is None:
        return None
    return fg_text, bg_text, ratio(fg, bg)
