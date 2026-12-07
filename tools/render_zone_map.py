"""Renders docs/images/zone-map.svg from the MSI 24-zone geometry in the source code.

    python tools/render_zone_map.py
"""
import colorsys
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from keyripple.devices.msi_24zone import U, ZONE_X, ZONE_Y, Msi24Zone  # noqa: E402

LABELS = {
    (0x01, False): "Esc", (0x29, False): "`", (0x0E, False): "Bksp", (0x0F, False): "Tab", (0x3A, False): "Caps",
    (0x1C, False): "Enter", (0x2A, False): "Shift", (0x36, False): "Shift", (0x1D, False): "Ctrl",
    (0x1D, True): "Ctrl", (0x38, False): "Alt", (0x38, True): "AltGr", (0x39, False): "Space",
    (0x5B, True): "Win", (0x48, True): "↑", (0x4B, True): "←", (0x50, True): "↓", (0x4D, True): "→",
    (0x37, True): "PrtSc", (0x52, True): "Ins", (0x53, True): "Del", (0x2B, False): "\\",
    (0x0C, False): "-", (0x0D, False): "=", (0x1A, False): "[", (0x1B, False): "]", (0x27, False): ";",
    (0x28, False): "'", (0x33, False): ",", (0x34, False): ".", (0x35, False): "/",
    (0x37, False): "*", (0x4E, False): "+", (0x35, True): "/", (0x4A, False): "-", (0x45, False): "Num",
    (0x47, False): "7", (0x48, False): "8", (0x49, False): "9", (0x4B, False): "4", (0x4C, False): "5",
    (0x4D, False): "6", (0x4F, False): "1", (0x50, False): "2", (0x51, False): "3", (0x52, False): "0",
    (0x53, False): ".",
}
LABELS.update({(0x3B + i, False): f"F{i + 1}" for i in range(10)})
LABELS.update({(0x57, False): "F11", (0x58, False): "F12"})
LABELS.update({(0x02 + i, False): str((i + 1) % 10) for i in range(10)})
for row, first in (("QWERTYUIOP", 0x10), ("ASDFGHJKL", 0x1E), ("ZXCVBNM", 0x2C)):
    LABELS.update({(first + i, False): ch for i, ch in enumerate(row)})


def main():
    pad, w, h = 20, 935 + 20, 365 + 62
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{85 - pad} {85 - pad - 10} {w - 85 + pad} {h - 85 + pad}" '
           f'font-family="Segoe UI, Helvetica, Arial, sans-serif">',
           f'<rect x="{85 - pad}" y="{75 - pad}" width="{w - 85 + pad}" height="{h - 85 + pad}" rx="14" fill="#16161d"/>']
    for i, (x0, x1) in enumerate(ZONE_X):
        y0, y1 = ZONE_Y["top" if i < 11 else "bottom"]
        r, g, b = (int(c * 255) for c in colorsys.hsv_to_rgb(i / 24, 0.75, 0.85))
        out.append(f'<rect x="{x0 + 1}" y="{y0}" width="{x1 - x0 - 2}" height="{y1 - y0}" rx="6" '
                   f'fill="rgb({r},{g},{b})" fill-opacity="0.28" stroke="rgb({r},{g},{b})" stroke-width="2"/>')
        out.append(f'<text x="{(x0 + x1) / 2}" y="{y1 - 6}" text-anchor="middle" font-size="11" '
                   f'fill="rgb({r},{g},{b})" font-weight="700">{i + 1}</text>')
    for key, (x, y) in Msi24Zone.keys.items():
        label = LABELS.get(key)
        if label and not (key == (0x36, True)):
            out.append(f'<text x="{x * U:.0f}" y="{y * U + 4:.0f}" text-anchor="middle" font-size="12" '
                       f'fill="#e8e8f0">{label}</text>')
    out.append(f'<text x="{85}" y="{h - 22}" font-size="12" fill="#9a9aae">MSI 24-zone keyboard: '
               f'11 zones on the upper half, 13 on the lower half (numbers = zone index)</text>')
    out.append("</svg>")
    dest = ROOT / "docs" / "images" / "zone-map.svg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
