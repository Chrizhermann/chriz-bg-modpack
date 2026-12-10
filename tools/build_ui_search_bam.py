"""Build or verify the clean-room 50x52 carved-stone Search Button BAM (CZSRCSB.BAM).

Outputs a compressed BAMC V1 (BAM V1) sprite with 4 frames matching the engine
button state order (0=normal, 1=pressed, 2=highlighted/active, 3=disabled).
Zero external asset dependencies; safe for clean-room distribution and CI.
"""
from __future__ import annotations

import argparse
import pathlib
import random
import struct
import sys
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "chriz-bg-modpack" / "ui-search" / "czsrcsb.bam"

WIDTH = 50
HEIGHT = 52


def _build_palette() -> list[tuple[int, int, int, int]]:
    """Build a 256-entry RGBA palette (index 0 = transparent RGB(0,255,0))."""
    pal: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)] * 256
    pal[0] = (0, 255, 0, 0)  # IE BAM V1 transparent key

    def set_ramp(start: int, count: int, c0: tuple[int, int, int], c1: tuple[int, int, int]) -> None:
        for i in range(count):
            t = i / max(1, count - 1)
            r = int(round(c0[0] + (c1[0] - c0[0]) * t))
            g = int(round(c0[1] + (c1[1] - c0[1]) * t))
            b = int(round(c0[2] + (c1[2] - c0[2]) * t))
            pal[start + i] = (r, g, b, 255)

    # 1..64: Warm weathered stone & dark obsidian shadow ramp
    set_ramp(1, 64, (8, 6, 4), (118, 100, 76))
    # 65..128: Antique engraved brass / bone-ivory magnifier ramp
    set_ramp(65, 64, (58, 44, 22), (252, 232, 174))
    # 129..176: Warm STONSLOT-style gold rim ramp (for frame 2 active glow)
    set_ramp(129, 48, (96, 66, 20), (255, 222, 112))
    # 177..224: Muted desaturated stone ramp (for frame 3 disabled)
    set_ramp(177, 48, (24, 22, 20), (112, 106, 98))
    # 225..255: Lens glass tint (subtle dark slate-blue/amber reflection)
    set_ramp(225, 31, (14, 15, 18), (64, 68, 76))
    return pal


def _stone_idx(tone: float, disabled: bool = False) -> int:
    t = max(0.0, min(1.0, tone))
    if disabled:
        return 177 + int(round(t * 47))
    return 1 + int(round(t * 63))


def _brass_idx(tone: float, disabled: bool = False) -> int:
    t = max(0.0, min(1.0, tone))
    if disabled:
        return 177 + int(round((0.35 + 0.55 * t) * 47))
    return 65 + int(round(t * 63))


def _gold_idx(tone: float) -> int:
    t = max(0.0, min(1.0, tone))
    return 129 + int(round(t * 47))


def _render_frame(state: int) -> list[bytearray]:
    """Render one 50x52 indexed frame: 0=normal, 1=pressed, 2=active, 3=disabled."""
    pressed = state == 1
    active = state == 2
    disabled = state == 3
    img = [bytearray(WIDTH) for _ in range(HEIGHT)]

    # Deterministic micro-grain for authentic weathered BG2 stone surface
    rng = random.Random(2026 + state * 17)
    grain = [[rng.uniform(-0.045, 0.045) for _ in range(WIDTH)] for _ in range(HEIGHT)]

    # 1. Outer stone plate (1 px dark mortar border at perimeter, corner bevels)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if (x in (0, WIDTH - 1)) and (y in (0, HEIGHT - 1)):
                img[y][x] = _stone_idx(0.04, disabled)
                continue
            if x == 0 or y == 0 or x == WIDTH - 1 or y == HEIGHT - 1:
                img[y][x] = _stone_idx(0.08, disabled)
                continue

            # Outer raised stone bevel (2..5 px from edges)
            d_top = y - 1
            d_left = x - 1
            d_bot = (HEIGHT - 2) - y
            d_right = (WIDTH - 2) - x
            edge_dist = min(d_top, d_left, d_bot, d_right)

            if edge_dist < 8:
                if active and edge_dist in (1, 2):
                    # Subtle warm gold highlight rim matching STONSLOT active state
                    gold_t = 0.88 if (d_top <= 2 or d_left <= 2) else 0.52
                    img[y][x] = _gold_idx(gold_t)
                    continue
                if d_top <= 2 or d_left <= 2:
                    tone = (0.34 if pressed else 0.62) + grain[y][x]
                elif d_bot <= 2 or d_right <= 2:
                    tone = (0.50 if pressed else 0.20) + grain[y][x]
                else:
                    tone = (0.36 if active else 0.30) + grain[y][x]
                img[y][x] = _stone_idx(tone, disabled)
                continue

            # Inner sunken recessed well (x=9..40, y=9..42)
            in_top = y - 9
            in_left = x - 9
            in_bot = (HEIGHT - 10) - y
            in_right = (WIDTH - 10) - x
            if in_top == 0 or in_left == 0:
                tone = 0.07
            elif in_top == 1 or in_left == 1:
                tone = 0.14
            elif in_bot == 0 or in_right == 0:
                tone = 0.56 if not pressed else 0.42
            elif in_bot == 1 or in_right == 1:
                tone = 0.40 if not pressed else 0.30
            else:
                base = 0.24 if pressed else (0.31 if active else 0.28)
                tone = base + grain[y][x] * 0.85
            img[y][x] = _stone_idx(tone, disabled)

    # 2. Engraved antique brass/bone magnifying glass in the sunken stone well
    ox = 1 if pressed else 0
    oy = 1 if pressed else 0
    cx, cy = 22.0 + ox, 22.5 + oy
    r_inner, r_outer = 5.6, 8.2

    # First pass: dark carved drop shadow (+1.2, +1.3) and subtle lens tint
    for y in range(11, HEIGHT - 11):
        for x in range(11, WIDTH - 11):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist < r_inner - 0.3:
                # Subtle concave lens glass shading
                glass_t = max(0.0, min(1.0, 0.35 - 0.18 * (dx + dy) / r_inner))
                img[y][x] = 225 + int(round(glass_t * 30))

            # Shadow behind ring & handle
            sdx = (x - 1.2) - cx
            sdy = (y - 1.3) - cy
            sdist = (sdx * sdx + sdy * sdy) ** 0.5
            in_shadow_ring = (r_inner - 0.2) <= sdist <= (r_outer + 0.4)
            # Shadow handle from (27.2, 27.7) to (35.8, 36.3)
            hx = x - 1.2 - cx
            hy = y - 1.3 - cy
            proj = (hx + hy) * 0.7071
            perp = abs(hx - hy) * 0.7071
            in_shadow_handle = (r_outer - 1.0) <= proj <= 19.2 and perp <= 1.85
            if in_shadow_ring or in_shadow_handle:
                img[y][x] = _stone_idx(0.06, disabled)

    # Second pass: antique engraved brass ring + handle with specular top-left arc
    for y in range(11, HEIGHT - 11):
        for x in range(11, WIDTH - 11):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if r_inner <= dist <= r_outer:
                # Top-left highlight, bottom-right warm bronze
                light = (-dx - dy) / (2.0 * r_outer)
                radial = 1.0 - abs(dist - (r_inner + r_outer) * 0.5) / ((r_outer - r_inner) * 0.55)
                tone = 0.42 + 0.36 * light + 0.22 * radial + (0.10 if active else 0.0)
                img[y][x] = _brass_idx(tone, disabled)
                continue

            proj = (dx + dy) * 0.7071
            perp_signed = (dx - dy) * 0.7071
            if (r_outer - 1.0) <= proj <= 18.8 and abs(perp_signed) <= 1.7:
                # Top-left ridge of handle brighter than bottom-right edge
                ridge = 1.0 - (abs(perp_signed) / 1.8)
                bevel = -0.18 if perp_signed > 0.2 else 0.16
                tone = 0.42 + 0.34 * ridge + bevel + (0.08 if active else 0.0)
                img[y][x] = _brass_idx(tone, disabled)

    return img


def _rle_encode(flat: bytes, rle_index: int = 0) -> bytes:
    out = bytearray()
    i, n = 0, len(flat)
    while i < n:
        v = flat[i]
        if v == rle_index:
            j = i
            while j < n and flat[j] == rle_index and (j - i) < 256:
                j += 1
            out += bytes((v, j - i - 1))
            i = j
        else:
            out.append(v)
            i += 1
    return bytes(out)


def build_bam_bytes() -> bytes:
    pal = _build_palette()
    frames = [_render_frame(s) for s in range(4)]
    nfr = len(frames)
    ncy = 1
    flt = [0, 1, 2, 3]
    off_fr = 0x18
    off_cy = off_fr + 12 * nfr
    off_pal = off_cy + 4 * ncy
    off_flt = off_pal + 1024
    off_data = off_flt + 2 * len(flt)

    blobs: list[bytes] = []
    entries: list[bytes] = []
    cur = off_data
    for fr in frames:
        raw_blob = b"".join(fr)
        rle_blob = _rle_encode(raw_blob, 0)
        if len(rle_blob) < len(raw_blob):
            blob, flag = rle_blob, 0
        else:
            blob, flag = raw_blob, 0x80000000
        entries.append(struct.pack("<HHhhI", WIDTH, HEIGHT, 0, 0, cur | flag))
        blobs.append(blob)
        cur += len(blob)

    raw_bam = bytearray(
        struct.pack("<4s4sHBBIII", b"BAM ", b"V1  ", nfr, ncy, 0, off_fr, off_pal, off_flt)
    )
    raw_bam += b"".join(entries)
    raw_bam += struct.pack("<HH", len(flt), 0)
    raw_bam += b"".join(bytes((b, g, r, a)) for (r, g, b, a) in pal)
    raw_bam += struct.pack(f"<{len(flt)}H", *flt)
    raw_bam += b"".join(blobs)

    return struct.pack("<4s4sI", b"BAMC", b"V1  ", len(raw_bam)) + zlib.compress(bytes(raw_bam), 9)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="Verify committed CZSRCSB.BAM matches deterministic output.")
    args = ap.parse_args()

    payload = build_bam_bytes()
    if args.check:
        if not OUT_PATH.exists():
            print(f"MISSING: {OUT_PATH}", file=sys.stderr)
            return 1
        existing = OUT_PATH.read_bytes()
        if existing != payload:
            print(f"DRIFT: {OUT_PATH} ({len(existing)} bytes) != generated ({len(payload)} bytes)", file=sys.stderr)
            return 1
        print(f"OK: {OUT_PATH} matches ({len(payload)} bytes).")
        return 0

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_bytes(payload)
    print(f"Wrote {OUT_PATH} ({len(payload)} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
