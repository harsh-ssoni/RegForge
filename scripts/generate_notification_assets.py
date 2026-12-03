"""Generate RegForge notification assets (no third-party files, no licensing).

    python scripts/generate_notification_assets.py

Writes:
  * Android res/raw/regforge_ready.wav, regforge_failed.wav   (channel sounds)
  * Android res/drawable-*/ic_stat_regforge.png              (status-bar icon)
  * Android res/drawable-nodpi/notif_status_{ready,failed}.png (large icon, foreground)
  * backend/app/static/notifications/{ready,failed}.png       (FCM image, background)

Pure standard library: PNGs are rasterised with signed-distance shapes and
supersampling; sounds are synthesised sine chimes with soft envelopes.
"""

from __future__ import annotations

import math
import struct
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_RES = ROOT / "frontend/mobile_app/android/app/src/main/res"
BACKEND_STATIC = ROOT / "backend/app/static/notifications"

GREEN = (22, 163, 74)     # AppColors.success
RED = (217, 74, 74)       # AppColors.error
WHITE = (255, 255, 255)


# --------------------------------------------------------------------- PNG
def write_png(path: Path, width: int, height: int, rgba: list[tuple[int, int, int, int]]) -> None:
    raw = b"".join(
        b"\x00" + b"".join(struct.pack("BBBB", *rgba[y * width + x]) for x in range(width))
        for y in range(height)
    )

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def seg_dist(px, py, ax, ay, bx, by) -> float:
    """Distance from point to segment AB."""
    abx, aby = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / (abx * abx + aby * aby)))
    return math.hypot(px - (ax + t * abx), py - (ay + t * aby))


def render(size: int, shade, ss: int = 4) -> list[tuple[int, int, int, int]]:
    """shade(u, v) -> (r, g, b, a) for u, v in [0, 1]; supersampled."""
    out = []
    for y in range(size):
        for x in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(ss):
                for sx in range(ss):
                    u = (x + (sx + 0.5) / ss) / size
                    v = (y + (sy + 0.5) / ss) / size
                    r, g, b, a = shade(u, v)
                    acc[0] += r * a
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            n = ss * ss
            a = acc[3] / n
            if a <= 0:
                out.append((0, 0, 0, 0))
            else:
                out.append((round(acc[0] / acc[3]), round(acc[1] / acc[3]), round(acc[2] / acc[3]), round(a * 255)))
    return out


def status_badge(kind: str):
    """Filled circle with a white check (ready) or exclamation (failed)."""
    base = GREEN if kind == "ready" else RED

    def shade(u, v):
        d = math.hypot(u - 0.5, v - 0.5)
        if d > 0.46:
            return (0, 0, 0, 0.0)
        # subtle top-left highlight for depth
        light = 1.0 + 0.10 * max(0.0, 0.5 - math.hypot(u - 0.35, v - 0.3))
        col = tuple(min(255, int(c * light)) for c in base)
        if kind == "ready":
            stroke = min(
                seg_dist(u, v, 0.30, 0.52, 0.44, 0.66),
                seg_dist(u, v, 0.44, 0.66, 0.71, 0.37),
            )
            if stroke < 0.055:
                return (*WHITE, 1.0)
        else:
            bar = seg_dist(u, v, 0.5, 0.27, 0.5, 0.56)
            dot = math.hypot(u - 0.5, v - 0.71)
            if bar < 0.055 or dot < 0.062:
                return (*WHITE, 1.0)
        return (*col, 1.0)

    return shade


def stat_icon(u, v):
    """Monochrome status-bar glyph: a document page with a folded corner and
    text lines cut out. Android renders only the alpha channel, tinted."""
    left, right, top, bottom, r, fold = 0.2, 0.8, 0.1, 0.9, 0.06, 0.2
    # rounded-rect page (corner radius r), minus the folded top-right corner
    qx = max(left + r - u, 0.0, u - (right - r))
    qy = max(top + r - v, 0.0, v - (bottom - r))
    inside = math.hypot(qx, qy) <= r and left <= u <= right and top <= v <= bottom
    if not inside or (u - (right - fold)) + (top + fold - v) > fold:
        return (0, 0, 0, 0.0)
    # fold triangle outline gap + three text lines as transparent cut-outs
    if abs((u - (right - fold)) + (top + fold - v) - fold) < 0.035:
        return (0, 0, 0, 0.0)
    for line_y, line_end in ((0.45, 0.68), (0.6, 0.68), (0.75, 0.55)):
        if abs(v - line_y) < 0.035 and 0.32 <= u <= line_end:
            return (0, 0, 0, 0.0)
    return (*WHITE, 1.0)


# --------------------------------------------------------------------- WAV
def write_chime(path: Path, notes: list[tuple[float, float]], total: float, volume: float) -> None:
    """notes: (frequency_hz, start_seconds). Bell-like partials, soft decay."""
    rate = 22050
    n = int(total * rate)
    samples = [0.0] * n
    for freq, start in notes:
        s0 = int(start * rate)
        for i in range(s0, n):
            t = (i - s0) / rate
            attack = min(1.0, t / 0.008)
            env = attack * math.exp(-t * 5.0)
            tone = (
                math.sin(2 * math.pi * freq * t)
                + 0.35 * math.sin(2 * math.pi * freq * 2 * t) * math.exp(-t * 3)
                + 0.12 * math.sin(2 * math.pi * freq * 3 * t) * math.exp(-t * 6)
            )
            samples[i] += env * tone
    peak = max(abs(x) for x in samples) or 1.0
    fade = int(0.04 * rate)
    frames = bytearray()
    for i, x in enumerate(samples):
        if i > n - fade:
            x *= (n - i) / fade
        frames += struct.pack("<h", int(x / peak * volume * 32767))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def main() -> None:
    # Sounds: bright ascending major arpeggio (C6-E6-G6) / soft descending minor third (E5-C5).
    write_chime(ANDROID_RES / "raw/regforge_ready.wav", [(1046.5, 0.0), (1318.5, 0.11), (1568.0, 0.22)], 1.1, 0.8)
    write_chime(ANDROID_RES / "raw/regforge_failed.wav", [(659.3, 0.0), (523.3, 0.18)], 0.9, 0.7)

    # Status-bar icon at each density (24dp).
    for folder, px in (("mdpi", 24), ("hdpi", 36), ("xhdpi", 48), ("xxhdpi", 72), ("xxxhdpi", 96)):
        write_png(ANDROID_RES / f"drawable-{folder}/ic_stat_regforge.png", px, px, render(px, stat_icon))

    # Large status icons: Android (foreground notifications) + backend (FCM image).
    for kind in ("ready", "failed"):
        pixels = render(192, status_badge(kind), ss=3)
        write_png(ANDROID_RES / f"drawable-nodpi/notif_status_{kind}.png", 192, 192, pixels)
        write_png(BACKEND_STATIC / f"{kind}.png", 192, 192, pixels)

    print("Notification assets written.")


if __name__ == "__main__":
    main()
