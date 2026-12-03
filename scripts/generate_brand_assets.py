"""Render the RegForge logo (logo-transparent.svg) into every app icon size.

    python scripts/generate_brand_assets.py

Uses headless Chrome to rasterise the SVG exactly (gradients, shadows) with
a transparent background, then writes:
  * web:     public/logo.svg, src/app/icon.svg, src/app/apple-icon.png,
             src/app/favicon.ico (32 + 48 px PNG-in-ICO)
  * mobile:  assets/images/logo.png (in-app), Android launcher icons
             (legacy mipmaps + adaptive foreground on a white background)
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "logo-transparent.svg"
WEB = ROOT / "frontend/web_app"
MOBILE = ROOT / "frontend/mobile_app"
RES = MOBILE / "android/app/src/main/res"

CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe",
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
]


def chrome() -> str:
    for c in CHROME_CANDIDATES:
        if c.exists():
            return str(c)
    raise SystemExit("Google Chrome is needed to render the logo.")


def render(out: Path, canvas: int, logo: int, background: str = "transparent") -> None:
    """Render the logo `logo` px tall, centred on a `canvas` px square."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        shutil.copy(SOURCE, tmpdir / "logo.svg")
        html = tmpdir / "page.html"
        html.write_text(
            "<!doctype html><html><body style='margin:0;"
            f"width:{canvas}px;height:{canvas}px;background:{background};"
            "display:flex;align-items:center;justify-content:center;overflow:hidden'>"
            f"<img src='logo.svg' style='height:{logo}px;width:auto'></body></html>",
            encoding="utf-8",
        )
        shot = tmpdir / "shot.png"
        subprocess.run(
            [chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
             "--force-device-scale-factor=1", "--default-background-color=00000000",
             f"--window-size={canvas},{canvas}", f"--screenshot={shot}", html.as_uri()],
            check=True, capture_output=True, timeout=60,
        )
        shutil.copy(shot, out)


def write_ico(out: Path, pngs: list[Path]) -> None:
    """ICO container holding PNG images (supported by all modern browsers)."""
    datas = [p.read_bytes() for p in pngs]
    header = struct.pack("<HHH", 0, 1, len(datas))
    offset = 6 + 16 * len(datas)
    entries = b""
    for p, data in zip(pngs, datas):
        w, h = struct.unpack(">II", data[16:24])
        entries += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    out.write_bytes(header + entries + b"".join(datas))


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"Missing {SOURCE}")

    # ---------------------------------------------------------------- web
    (WEB / "public").mkdir(exist_ok=True)
    shutil.copy(SOURCE, WEB / "public/logo.svg")
    shutil.copy(SOURCE, WEB / "src/app/icon.svg")
    render(WEB / "src/app/apple-icon.png", 180, 150, background="#FFFFFF")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        render(t / "32.png", 32, 30)
        render(t / "48.png", 48, 46)
        write_ico(WEB / "src/app/favicon.ico", [t / "32.png", t / "48.png"])

    # ------------------------------------------------------------- mobile
    render(MOBILE / "assets/images/logo.png", 512, 500)

    densities = {"mdpi": 1.0, "hdpi": 1.5, "xhdpi": 2.0, "xxhdpi": 3.0, "xxxhdpi": 4.0}
    for name, scale in densities.items():
        # Legacy launcher icon (48dp), used by Android < 8.
        size = round(48 * scale)
        render(RES / f"mipmap-{name}/ic_launcher.png", size, round(size * 0.92))
        # Adaptive foreground (108dp canvas; launchers mask to ~66dp, so the
        # logo is kept inside the central safe zone).
        fg = round(108 * scale)
        render(RES / f"mipmap-{name}/ic_launcher_foreground.png", fg, round(fg * 0.58))

    anydpi = RES / "mipmap-anydpi-v26"
    anydpi.mkdir(exist_ok=True)
    (anydpi / "ic_launcher.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background" />\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
        "</adaptive-icon>\n",
        encoding="utf-8",
    )
    print("Brand assets written.")


if __name__ == "__main__":
    main()
