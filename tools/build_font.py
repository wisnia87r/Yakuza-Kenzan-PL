"""
Inject Polish diacritics into USRDIR/bin/fontpar/font.par:
  1. Everyday Polish letters (ą ć ę ł ń ó ś ź ż Ł Ś Ż) -> 12 zero-collision 1-byte
     ASCII slots (# $ ; = @ \ _ [ ] { | }) across ALL FOUR hankak*.dds atlases
     so Kenzan renders them with 100% native proportional VWF kerning, exact matching
     size, exact baseline, and identical font style (HD serif + SD/Helvetica/Myriad)!
  2. Rare uppercase Polish letters (Ą Ć Ę Ń Ó Ź) -> unused 2-byte Shift-JIS slots
     (0x83C9..0x83D0) in BOTH 1024x1024 zenkaku8384.dds atlases.
"""

import os
import shutil
import struct
import sys

from PIL import Image, ImageFilter

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from paths_config import BACKUP_DIR, PATCH_ROOT
from kenzan_lib import build_parc, parse_parc
from build_title_menu_gfx import decompress_sllz_v1, decode_dxt5_to_image

# 12 everyday Polish letters -> 1-byte ASCII slots in hankaku.dds (full VWF kerning!)
HANKAKU_POLISH_GLYPHS = [
    ("ą", 0x23, "a", "ogonek"),       # '#'
    ("ć", 0x24, "c", "acute"),        # '$'
    ("ę", 0x3B, "e", "ogonek"),       # ';'
    ("ł", 0x3D, "l", "slash_l"),      # '='
    ("ń", 0x40, "n", "acute"),        # '@'
    ("ó", 0x5C, "o", "acute"),        # '\'
    ("ś", 0x5F, "s", "acute"),        # '_'
    ("ź", 0x5B, "z", "acute"),        # '['
    ("ż", 0x5D, "z", "dot"),          # ']'
    ("Ł", 0x7B, "L", "slash_L"),      # '{'
    ("Ś", 0x7C, "S", "acute_upper"),  # '|'
    ("Ż", 0x7D, "Z", "dot_upper"),    # '}'
]

# 6 rare uppercase Polish letters -> 2-byte Shift-JIS slots in zenkaku8384.dds
ZENKAKU_POLISH_GLYPHS = [
    ("Ą", 0xC9, "A", "ogonek_upper"),
    ("Ć", 0xCA, "C", "acute_upper"),
    ("Ę", 0xCB, "E", "ogonek_upper"),
    ("Ń", 0xCD, "N", "acute_upper"),
    ("Ó", 0xCE, "O", "acute_upper"),
    ("Ź", 0xD0, "Z", "acute_upper"),
]

VWF_TABLE_BASES = [0xEEC440, 0xEEDC40, 0xEEF440, 0xEF0C40]


def backup_file(rel_path: str) -> str:
    src = os.path.join(PATCH_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, rel_path)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return dst


def encode_white_alpha_dxt5_dds(alpha_img: Image.Image, template_hdr: bytes) -> bytes:
    """Fast DXT5 encoder for pure-white (RGB=255,255,255) alpha-channel font atlases."""
    w, h = alpha_img.size
    raw = alpha_img.tobytes()
    out = bytearray(template_hdr[:128])
    struct.pack_into("<II", out, 12, h, w)
    white_color = struct.pack("<HHI", 0xFFFF, 0xFFFF, 0)
    zero_block = b"\x00" * 8 + white_color
    Q_TO_IDX = (1, 7, 6, 5, 4, 3, 2, 0)

    bw = w // 4
    bh = h // 4
    for by in range(bh):
        r0 = (by * 4) * w
        r1 = r0 + w
        r2 = r1 + w
        r3 = r2 + w
        for bx in range(bw):
            x = bx * 4
            vals = (
                raw[r0 + x], raw[r0 + x + 1], raw[r0 + x + 2], raw[r0 + x + 3],
                raw[r1 + x], raw[r1 + x + 1], raw[r1 + x + 2], raw[r1 + x + 3],
                raw[r2 + x], raw[r2 + x + 1], raw[r2 + x + 2], raw[r2 + x + 3],
                raw[r3 + x], raw[r3 + x + 1], raw[r3 + x + 2], raw[r3 + x + 3],
            )
            mx = max(vals)
            if mx == 0:
                out.extend(zero_block)
                continue
            mn = min(vals)
            if mn == mx:
                out.append(mx)
                out.append(mx)
                out.extend(b"\x00" * 6)
                out.extend(white_color)
                continue
            span = mx - mn
            half = span // 2
            abits = 0
            for i, v in enumerate(vals):
                q = ((v - mn) * 7 + half) // span
                abits |= Q_TO_IDX[q] << (i * 3)
            out.append(mx)
            out.append(mn)
            out.extend(abits.to_bytes(6, "little"))
            out.extend(white_color)
    return bytes(out)


def draw_segment_hi(buf, x0: float, y0: float, x1: float, y1: float, rx: float, ry: float):
    """Anti-aliased elliptical-brush line segment painter."""
    ch, cw = len(buf), len(buf[0])
    nx0, ny0 = x0 / rx, y0 / ry
    nx1, ny1 = x1 / rx, y1 / ry
    ndx, ndy = nx1 - nx0, ny1 - ny0
    seg_len2 = ndx * ndx + ndy * ndy
    ix0 = max(0, int(min(x0, x1) - rx * 2.5))
    ix1 = min(cw - 1, int(max(x0, x1) + rx * 2.5) + 1)
    iy0 = max(0, int(min(y0, y1) - ry * 2.5))
    iy1 = min(ch - 1, int(max(y0, y1) + ry * 2.5) + 1)
    for y in range(iy0, iy1 + 1):
        ny = y / ry
        for x in range(ix0, ix1 + 1):
            nx = x / rx
            if seg_len2 == 0:
                dist = ((nx - nx0) ** 2 + (ny - ny0) ** 2) ** 0.5
            else:
                t = max(0.0, min(1.0, ((nx - nx0) * ndx + (ny - ny0) * ndy) / seg_len2))
                px, py = nx0 + t * ndx, ny0 + t * ndy
                dist = ((nx - px) ** 2 + (ny - py) ** 2) ** 0.5
            if dist <= 1.0:
                a = 255
            elif dist < 1.65:
                a = int(255 * (1.0 - (dist - 1.0) / 0.65))
            else:
                a = 0
            if a > buf[y][x]:
                buf[y][x] = a


def draw_ellipse_hi(buf, cx: float, cy: float, rx: float, ry: float):
    ch, cw = len(buf), len(buf[0])
    ix0 = max(0, int(cx - rx * 2.5))
    ix1 = min(cw - 1, int(cx + rx * 2.5) + 1)
    iy0 = max(0, int(cy - ry * 2.5))
    iy1 = min(ch - 1, int(cy + ry * 2.5) + 1)
    for y in range(iy0, iy1 + 1):
        for x in range(ix0, ix1 + 1):
            dist = (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) ** 0.5
            if dist <= 1.0:
                a = 255
            elif dist < 1.55:
                a = int(255 * (1.0 - (dist - 1.0) / 0.55))
            else:
                a = 0
            if a > buf[y][x]:
                buf[y][x] = a


def build_hankaku_polish_cell(hankaku_alpha: Image.Image, base_ch: str, kind: str, is_serif: bool) -> Image.Image:
    """Create a 16x32 Polish glyph cell cloned directly from base_ch in the same hankaku DDS."""
    code = ord(base_ch)
    r, c = (code - 0x20) // 16, (code - 0x20) % 16
    src = hankaku_alpha.crop((c * 16, r * 32, (c + 1) * 16, (r + 1) * 32))
    spx = src.load()
    buf = [[spx[x, y] for x in range(16)] for y in range(32)]

    xs = [x for y in range(32) for x in range(16) if buf[y][x] >= 50]
    ys = [y for y in range(32) for x in range(16) if buf[y][x] >= 50]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx = (x0 + x1) / 2.0

    def shift_y(dy: int):
        nonlocal buf, x0, x1, y0, y1, cx
        nb = [[0] * 16 for _ in range(32)]
        for y in range(32):
            ny = y + dy
            if 0 <= ny < 32:
                nb[ny] = buf[y][:]
        buf = nb
        xs2 = [x for y in range(32) for x in range(16) if buf[y][x] >= 50]
        ys2 = [y for y in range(32) for x in range(16) if buf[y][x] >= 50]
        x0, x1, y0, y1 = min(xs2), max(xs2), min(ys2), max(ys2)
        cx = (x0 + x1) / 2.0

    if kind == "acute":
        ay_bot = y0 - 2.3
        ay_top = max(2.0, ay_bot - 3.6)
        r_b = 0.85 if is_serif else 0.92
        draw_segment_hi(buf, cx - 0.8, ay_bot, cx + 1.8, ay_top, rx=r_b, ry=r_b)

    elif kind == "acute_upper":
        if y0 <= 4:
            shift_y(1)
        ay_bot = max(2.6, y0 - 1.9)
        ay_top = max(0.4, ay_bot - 2.6)
        r_b = 0.82 if is_serif else 0.88
        draw_segment_hi(buf, cx - 0.8, ay_bot, cx + 1.8, ay_top, rx=r_b, ry=r_b)

    elif kind == "dot":
        r_d = 1.22 if is_serif else 1.28
        draw_ellipse_hi(buf, cx, y0 - 3.4, rx=r_d, ry=r_d)

    elif kind == "dot_upper":
        if y0 <= 4:
            shift_y(1)
        r_d = 1.15 if is_serif else 1.22
        draw_ellipse_hi(buf, cx, max(1.3, y0 - 2.9), rx=r_d, ry=r_d)

    elif kind == "ogonek":
        ax = (x1 - 1.5) if base_ch == "a" else (cx + 1.2)
        y_mid = min(30.2, y1 + 2.2)
        y_end = min(31.0, y1 + 3.4)
        draw_segment_hi(buf, ax, y1 - 0.5, ax - 1.0, y_mid, rx=0.72, ry=0.72)
        draw_segment_hi(buf, ax - 1.0, y_mid, ax + 1.4, y_end, rx=0.72, ry=0.72)

    elif kind == "slash_l":
        mid_y = (y0 + y1) / 2.0
        sx0 = max(0.6, cx - 2.6)
        sx1 = min(14.8, cx + 2.8)
        r_s = 0.82 if is_serif else 0.88
        draw_segment_hi(buf, sx0, mid_y + 1.8, sx1, mid_y - 2.0, rx=r_s, ry=r_s)

    elif kind == "slash_L":
        mid_y = int((y0 + y1) / 2)
        stem_xs = [x for x in range(16) if buf[mid_y][x] >= 80]
        stem_x = sum(stem_xs) / len(stem_xs) if stem_xs else x0 + 2.0
        sx0 = max(0.5, stem_x - 2.5)
        sx1 = min(14.8, stem_x + 4.0)
        r_s = 0.86 if is_serif else 0.92
        draw_segment_hi(buf, sx0, mid_y + 2.2, sx1, mid_y - 2.4, rx=r_s, ry=r_s)

    out = Image.new("L", (16, 32), 0)
    opx = out.load()
    for y in range(32):
        for x in range(16):
            opx[x, y] = buf[y][x]
    return out


def build_zenkaku_polish_cell(hankaku_alpha: Image.Image, base_ch: str, kind: str, cw: int, ch: int) -> Image.Image:
    """Create a 64x43 high-res Polish glyph cell for rare uppercase letters in zenkaku8384.dds."""
    code = ord(base_ch)
    hr, hc = (code - 0x20) // 16, (code - 0x20) % 16
    src_cell = hankaku_alpha.crop((hc * 16, hr * 32, (hc + 1) * 16, (hr + 1) * 32))
    tw, th = 45, 39
    scaled = src_cell.resize((tw, th), Image.Resampling.BICUBIC)
    scaled = scaled.filter(ImageFilter.UnsharpMask(radius=1.1, percent=135, threshold=2))

    spx = scaled.load()
    sxs = [x for y in range(th) for x in range(tw) if spx[x, y] >= 55]
    sx0, sx1 = min(sxs), max(sxs)
    gw = sx1 - sx0 + 1
    dx = (cw - gw) // 2 - sx0
    dy = 1 if kind in ("acute_upper", "dot_upper") else 0

    buf = [[0] * cw for _ in range(ch)]
    for y in range(th):
        ny = y + dy
        if 0 <= ny < ch:
            for x in range(tw):
                nx = x + dx
                if 0 <= nx < cw:
                    buf[ny][nx] = spx[x, y]

    xs = [x for y in range(ch) for x in range(cw) if buf[y][x] >= 60]
    ys = [y for y in range(ch) for x in range(cw) if buf[y][x] >= 60]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx = (x0 + x1) / 2.0

    if kind == "acute_upper":
        ay_bot = max(3.6, y0 - 1.4)
        ay_top = max(0.6, ay_bot - 3.6)
        draw_segment_hi(buf, cx - 2.2, ay_bot, cx + 4.8, ay_top, rx=2.1, ry=1.25)
    elif kind == "ogonek_upper":
        ax = (x1 - 3.5) if base_ch == "A" else (x1 - 5.0)
        y_mid = min(ch - 4.2, y1 + 3.6)
        y_end = min(ch - 1.8, y1 + 5.8)
        draw_segment_hi(buf, ax, y1 - 0.6, ax - 3.4, y_mid, rx=2.0, ry=1.3)
        draw_segment_hi(buf, ax - 3.4, y_mid, ax + 3.8, y_end, rx=1.9, ry=1.25)

    out = Image.new("L", (cw, ch), 0)
    opx = out.load()
    for y in range(ch):
        for x in range(cw):
            opx[x, y] = buf[y][x]
    return out


def render_preview(hankaku_alpha: Image.Image, out_path: str):
    """Render a 3x proof sheet showing native hankaku Polish letters side-by-side with ASCII."""
    pl_code = {ch: code for ch, code, _, _ in HANKAKU_POLISH_GLYPHS}
    lines = [
        "aą cć eę lł nń oó sś zźż",
        "LŁ SŚ ZŻ - Menu główne",
        "Odwrócone - Stała - Wł. / Wył.",
        "Jasność ekranu - Naprzód!",
        "płynniejszą rozgrywkę.",
        "Zażółć gęślą jaźń! Światem rządził miecz.",
    ]
    scale = 2
    cw, ch = 16 * scale, 32 * scale
    pad_x, pad_y = 20, 14
    pw = max(len(ln) for ln in lines) * 26 + pad_x * 2
    ph = len(lines) * (ch + 10) + pad_y * 2
    canvas = Image.new("RGBA", (pw, ph), (22, 22, 32, 255))

    for li, ln in enumerate(lines):
        cy = pad_y + li * (ch + 10)
        cx = pad_x
        for ch_s in ln:
            code = pl_code.get(ch_s, ord(ch_s))
            r, c = (code - 0x20) // 16, (code - 0x20) % 16
            cell = hankaku_alpha.crop((c * 16, r * 32, (c + 1) * 16, (r + 1) * 32))
            ga = cell.resize((cw, ch), Image.Resampling.NEAREST)
            rgba = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
            rgba.putalpha(ga)
            canvas.alpha_composite(rgba, (cx, cy))
            cx += 18 if ch_s in "ilłI.,!' " else 25

    canvas.convert("RGB").save(out_path)


def patch_font_par(preview_path: str = None):
    font_rel = os.path.join("USRDIR", "bin", "fontpar", "font.par")
    bkp_path = backup_file(font_rel)
    with open(bkp_path, "rb") as f:
        raw_par = f.read()

    arc = parse_parc(raw_par)
    han_hd_orig = decode_dxt5_to_image(arc.files[0].data).split()[3]
    han_sd_orig = decode_dxt5_to_image(arc.files[66].data).split()[3]
    template_1024_hdr = arc.files[76].data[:128]

    patched_han = 0
    patched_zen = 0

    for idx, fe in enumerate(arc.files):
        name_l = fe.name.lower()
        # 1. Patch ALL FOUR hankak*.dds atlases with 12 everyday 1-byte VWF Polish letters
        if "hankak" in name_l and name_l.endswith(".dds") and fe.comp_flag == 0:
            is_serif = (idx == 0)
            orig_alpha = decode_dxt5_to_image(fe.data).split()[3]
            atlas = orig_alpha.copy()
            for ch, code, base_ch, kind in HANKAKU_POLISH_GLYPHS:
                cell = build_hankaku_polish_cell(orig_alpha, base_ch, kind, is_serif=is_serif)
                r, c = (code - 0x20) // 16, (code - 0x20) % 16
                atlas.paste(cell, (c * 16, r * 32))
            new_dds = encode_white_alpha_dxt5_dds(atlas, fe.data[:128])
            assert len(new_dds) == len(fe.data)
            fe.data = new_dds
            fe.dec_size = len(new_dds)
            fe.comp_size = len(new_dds)
            patched_han += 1
            if idx == 0 and preview_path:
                render_preview(atlas, preview_path)

        # 2. Patch BOTH zenkaku8384.dds atlases with 6 rare uppercase 2-byte Polish letters
        elif name_l == "zenkaku8384.dds":
            is_hd = (idx < 64)
            base_han = han_hd_orig if is_hd else han_sd_orig
            orig_raw = decompress_sllz_v1(fe.data) if fe.comp_flag else fe.data
            orig_alpha = decode_dxt5_to_image(orig_raw).split()[3]
            atlas = orig_alpha.resize((1024, 1024), Image.Resampling.LANCZOS)
            for ch, trail, base_ch, kind in ZENKAKU_POLISH_GLYPHS:
                cell_idx = trail - 0x40
                row, col = cell_idx // 16, cell_idx % 16
                y0 = int(round(row * 1024 / 24))
                y1 = int(round((row + 1) * 1024 / 24))
                glyph_cell = build_zenkaku_polish_cell(base_han, base_ch, kind, 64, y1 - y0)
                atlas.paste(glyph_cell, (col * 64, y0))
            new_dds = encode_white_alpha_dxt5_dds(atlas, template_1024_hdr)
            assert len(new_dds) == 1048704
            fe.data = new_dds
            fe.comp_flag = 0
            fe.dec_size = len(new_dds)
            fe.comp_size = len(new_dds)
            patched_zen += 1

    assert patched_han == 4 and patched_zen == 2
    new_par = build_parc(arc)
    with open(os.path.join(PATCH_ROOT, font_rel), "wb") as f:
        f.write(new_par)
    print(f"[FONT] Patched {patched_han} hankak*.dds + {patched_zen} zenkaku8384.dds inside font.par ({len(new_par):,} bytes)")


if __name__ == "__main__":
    preview = os.path.join(SCRIPT_DIR, "polish_font_preview.png")
    patch_font_par(preview_path=preview)
    print(f"[PREVIEW] Saved Polish font proof sheet -> {preview}")
