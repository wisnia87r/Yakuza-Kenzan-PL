"""
Translate Title Screen graphic textures inside USRDIR/bin/csepar/cse.par:
  1. pj_title_sel.par -> 2d_cf_title_sel.dds (12 main menu & difficulty buttons)
  2. pj_title.par     -> 2d_mn_firststart_button.dds ("PRESS START BUTTON")

Renders crisp Georgia Bold Polish text with matching black drop-shadow/glow,
encodes DXT5 with full mipmap chain, and repacks into cse.par (with automatic backup).
"""

import os
import shutil
import struct
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from paths_config import BACKUP_DIR, PATCH_ROOT
from kenzan_lib import build_parc, parse_parc, replace_parc_file_in_place
FONT_PATH = r"C:\Windows\Fonts\georgiab.ttf"
if not os.path.exists(FONT_PATH):
    FONT_PATH = r"C:\Windows\Fonts\palab.ttf"
FONT_ITALIC_PATH = r"C:\Windows\Fonts\georgiaz.ttf"
if not os.path.exists(FONT_ITALIC_PATH):
    FONT_ITALIC_PATH = FONT_PATH

# 10 white-italic Pause Menu buttons on 2d_cf_menu.dds (1024x1024)
# All 10 left-aligned cleanly inside their exact UV rects with zero clipping and zero neighbor bleed!
# (clear_x0, clear_y0, clear_x1, clear_y1, draw_x0, draw_x1, baseline_y, target_size, polish_text)
PAUSE_MENU_LABELS = [
    (2,   726, 126, 773,  5,   122, 761, 30, "Ustawienia"),
    (2,   776, 128, 822,  5,   124, 810, 30, "Słownik"),
    (2,   824, 145, 868,  5,   138, 857, 30, "Przedmioty"),
    (2,   871, 155, 916,  5,   146, 905, 30, "Ekwipunek"),
    (2,   922, 208, 964,  5,   204, 954, 30, "Umiejętności"),
    (2,   970, 229, 1017, 5,   220, 1004, 30, "Postępy"),
    (390, 936, 502, 976,  395, 498, 970, 30, "Listy"),
    (616, 922, 684, 974,  621, 681, 961, 30, "Mapa"),
    (390, 977, 554, 1018, 395, 544, 1007, 30, "Postacie"),
    (555, 977, 704, 1018, 564, 700, 1007, 30, "Notatnik"),
]

# Small white-italic Equipment & Pause sub-labels on 2d_cf_menu.dds (1024x1024)
# EVERY draw box strictly matches the EXACT original English pixel bounds (zero UV clipping & zero neighbor bleed!)
# (clear_x0, clear_y0, clear_x1, clear_y1, draw_x0, draw_x1, baseline_y, target_size, polish_text)
SMALL_MENU_LABELS = [
    # Left column weapon/slot icons (exact orig bounds: x=34..78)
    (30,  534, 82,  560,  36,  76,  554, 17, "Inne"),
    (30,  584, 82,  611,  36,  76,  605, 17, "Miecz"),
    (28,  624, 84,  648,  36,  74,  644, 16, "Dwa"),
    (28,  649, 84,  672,  31,  80,  666, 16, "miecze"),
    (30,  687, 82,  713,  36,  76,  707, 17, "Inne"),
    # Bottom-middle & right Equipment / Pause sub-labels — strictly inside original English white pixel bounds!
    # Keep x<=145 clear for Inventory_main (Przedmioty) and x<=155 clear for Equipment_main (Ekwipunek)!
    (146, 820, 194, 844,  149, 191, 840, 16, "Drugi"),
    (156, 869, 194, 894,  158, 192, 888, 15, "Pierwszy"),
    (156, 895, 195, 920,  158, 192, 914, 16, "Ciało"),
    (196, 820, 254, 844,  198, 249, 840, 16, "Grupa"),
    (197, 845, 255, 869,  198, 252, 864, 16, "Miecze"),
    (200, 871, 281, 896,  207, 269, 890, 16, "Słownik"),
    (208, 906, 260, 930,  217, 257, 926, 16, "Miecz"),
    (282, 872, 310, 896,  283, 308, 890, 13, "Całość"),
    (238, 940, 344, 967,  243, 343, 961, 17, "Cały ekwipunek"),
    (315, 868, 358, 888,  319, 356, 885, 16, "Moc"),
    (316, 891, 366, 914,  321, 365, 909, 16, "Atak"),
    (358, 946, 381, 968,  360, 379, 965, 14, "Góra"),
    (412, 860, 458, 884,  413, 457, 880, 16, "Użycie"),
    (374, 886, 449, 909,  377, 444, 905, 16, "Akcesorium"),
    (374, 914, 450, 935,  378, 446, 932, 16, "Akcesorium"),
    (459, 860, 504, 883,  460, 499, 880, 16, "Szybk."),
    (459, 888, 504, 909,  460, 498, 905, 16, "Zbroja"),
    (459, 915, 504, 935,  460, 498, 932, 16, "Zbroja"),
    (506, 858, 540, 879,  506, 536, 876, 15, "Nazwa"),
    (508, 882, 566, 904,  509, 559, 901, 16, "Obrona"),
    (512, 905, 598, 930,  514, 592, 924, 16, "Leczenie"),
    (514, 941, 610, 965,  516, 603, 960, 17, "Dwa miecze"),
    (614, 902, 684, 922,  617, 682, 919, 15, "Kategoria"),
    (685, 884, 766, 909,  687, 760, 904, 16, "Materiały"),
    (721, 923, 756, 945,  724, 752, 941, 15, "Lewo"),
    (702, 963, 827, 986,  705, 822, 982, 16, "Zapiski trening."),
    (737, 990, 813, 1017, 739, 808, 1011, 16, "Przedmioty"),
    (768, 884, 838, 908,  770, 835, 903, 16, "Bez broni"),
    (800, 924, 845, 946,  803, 841, 942, 16, "Inne"),
    (839, 884, 901, 907,  840, 895, 902, 16, "Skrzynia"),
    (869, 963, 912, 985,  872, 908, 980, 15, "Notatki"),
    (855, 990, 974, 1017, 857, 970, 1011, 16, "Ekwipunek Gion"),
    (907, 871, 974, 897,  909, 972, 892, 16, "Osoba"),
    (905, 898, 1009, 922, 907, 1007, 917, 16, "Opis"),
    (960, 963, 1002, 986, 963, 997, 982, 15, "Prawo"),
    (988, 993, 1018, 1016, 989, 1015, 1012, 14, "Lista"),
]

# Exact measured English label bounding boxes on 2d_cf_title_sel.dds (4096x128)
# (x0, x1, clear_x0, clear_x1, polish_text)
TITLE_LABELS = [
    (15,   494,  4,    508,  "NOWA GRA+"),
    (521,  993,  510,  1006, "PRZYGODA W KIOTO"),
    (1019, 1449, 1008, 1463, "WALKI MISTRZÓW"),
    (1477, 1753, 1465, 1767, "WCZYTAJ GRĘ"),
    (1781, 2030, 1769, 2044, "NOWA GRA"),
    (2058, 2304, 2046, 2318, "WSPOMNIENIA"),
    (2332, 2559, 2320, 2573, "USTAWIENIA"),
    (2587, 2783, 2575, 2796, "NORMALNY"),
    (2809, 3007, 2798, 3020, "INSTALACJA"),
    (3034, 3219, 3022, 3233, "LEGENDA"),
    (3247, 3379, 3235, 3393, "TRUDNY"),
    (3407, 3524, 3395, 3530, "ŁATWY"),  # Stops before flower emblem at x=3534..3568!
]


def backup_file(rel_path: str) -> str:
    src = os.path.join(PATCH_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, rel_path)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return dst


def decompress_sllz_v1(data: bytes) -> bytes:
    if data[:4] != b"SLLZ":
        return data
    endian = data[4]
    ver = data[5]
    assert ver == 1, f"Unsupported SLLZ version {ver}"
    hdr_size = struct.unpack(">H" if endian else "<H", data[6:8])[0]
    dec_size, _ = struct.unpack(">II" if endian else "<II", data[8:16])
    out = bytearray()
    pos = hdr_size
    flag = data[pos]
    pos += 1
    bits = 8
    while len(out) < dec_size:
        is_match = (flag & 0x80) != 0
        flag = (flag << 1) & 0xFF
        bits -= 1
        if bits == 0:
            flag = data[pos]
            pos += 1
            bits = 8
        if is_match:
            b0, b1 = data[pos], data[pos + 1]
            pos += 2
            tok = (b0 << 8) | b1 if endian else (b0 | (b1 << 8))
            dist = (tok >> 4) + 1
            length = (tok & 0x0F) + 3
            for _ in range(length):
                out.append(out[-dist])
        else:
            out.append(data[pos])
            pos += 1
    return bytes(out)


def decode_dxt5_to_image(dds_data: bytes) -> Image.Image:
    h, w = struct.unpack("<II", dds_data[12:20])
    assert dds_data[:4] == b"DDS " and dds_data[84:88] == b"DXT5"
    src = dds_data[128:]
    rgba = bytearray(w * h * 4)
    pos = 0
    for by in range(h // 4):
        for bx in range(w // 4):
            a0, a1 = src[pos], src[pos + 1]
            abits = int.from_bytes(src[pos + 2 : pos + 8], "little")
            pos += 8
            alphas = [a0, a1, 0, 0, 0, 0, 0, 0]
            if a0 > a1:
                for i in range(6):
                    alphas[i + 2] = ((6 - i) * a0 + (i + 1) * a1) // 7
            else:
                for i in range(4):
                    alphas[i + 2] = ((4 - i) * a0 + (i + 1) * a1) // 5
                alphas[6], alphas[7] = 0, 255
            c0, c1, cbits = struct.unpack("<HHI", src[pos : pos + 8])
            pos += 8
            def rgb565(c):
                return (((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)
            cols = [rgb565(c0), rgb565(c1), (0, 0, 0), (0, 0, 0)]
            if c0 > c1:
                cols[2] = tuple((2 * cols[0][k] + cols[1][k]) // 3 for k in range(3))
                cols[3] = tuple((cols[0][k] + 2 * cols[1][k]) // 3 for k in range(3))
            else:
                cols[2] = tuple((cols[0][k] + cols[1][k]) // 2 for k in range(3))
            for py in range(4):
                for px in range(4):
                    idx = py * 4 + px
                    a = alphas[(abits >> (idx * 3)) & 7]
                    r, g, b = cols[(cbits >> (idx * 2)) & 3]
                    oi = ((by * 4 + py) * w + (bx * 4 + px)) * 4
                    rgba[oi : oi + 4] = bytes((r, g, b, a))
    return Image.frombytes("RGBA", (w, h), bytes(rgba))


def _to_rgb565(r: int, g: int, b: int) -> int:
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def _from_rgb565(c: int):
    return (((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)


def encode_dxt5_block_rgba(pixels) -> bytes:
    """Encode 16 (r,g,b,a) tuples into a 16-byte DXT5 block."""
    # Alpha block
    als = [p[3] for p in pixels]
    mn_a, mx_a = min(als), max(als)
    if mx_a == 0:
        return b"\x00" * 16
    if mn_a == mx_a:
        alpha_bytes = bytes((mx_a, mx_a)) + b"\x00" * 6
    else:
        a0, a1 = mx_a, mn_a
        lut = [a0, a1] + [((6 - i) * a0 + (i + 1) * a1) // 7 for i in range(6)]
        abits = 0
        for i, val in enumerate(als):
            best = min(range(8), key=lambda k: abs(lut[k] - val))
            abits |= best << (i * 3)
        alpha_bytes = bytes((a0, a1)) + abits.to_bytes(6, "little")

    # Color block (weight only visible pixels so transparent background doesn't muddy colors!)
    vis = [p[:3] for p in pixels if p[3] > 8]
    if not vis:
        return alpha_bytes + b"\x00" * 8

    # Find min/max luminance endpoints (ideal for grayscale/white+shadow UI sprites!)
    lums = [(0.299 * r + 0.587 * g + 0.114 * b, (r, g, b)) for r, g, b in vis]
    _, dark = min(lums, key=lambda x: x[0])
    _, bright = max(lums, key=lambda x: x[0])
    c0 = _to_rgb565(*bright)
    c1 = _to_rgb565(*dark)
    if c0 == c1:
        return alpha_bytes + struct.pack("<HHI", c0, c1, 0)
    if c0 < c1:
        c0, c1 = c1, c0
    p0 = _from_rgb565(c0)
    p1 = _from_rgb565(c1)
    p2 = tuple((2 * p0[k] + p1[k]) // 3 for k in range(3))
    p3 = tuple((p0[k] + 2 * p1[k]) // 3 for k in range(3))
    pal = (p0, p1, p2, p3)
    cbits = 0
    for i, (r, g, b, a) in enumerate(pixels):
        best = min(
            range(4),
            key=lambda k: (pal[k][0] - r) ** 2 + (pal[k][1] - g) ** 2 + (pal[k][2] - b) ** 2,
        )
        cbits |= best << (i * 2)
    return alpha_bytes + struct.pack("<HHI", c0, c1, cbits)


def encode_image_to_dxt5_dds(img: Image.Image, template_header: bytes) -> bytes:
    """Encode RGBA image to DXT5 DDS preserving the exact mipmap count & header flags."""
    w, h = img.size
    mipcnt = struct.unpack("<I", template_header[28:32])[0]
    if mipcnt < 1:
        mipcnt = 1

    out = bytearray(template_header[:128])
    cur_img = img
    cw, ch = w, h
    for level in range(mipcnt):
        raw = cur_img.tobytes()
        bw = max(1, (cw + 3) // 4)
        bh = max(1, (ch + 3) // 4)
        for by in range(bh):
            for bx in range(bw):
                blk = []
                for py in range(4):
                    sy = min(ch - 1, by * 4 + py)
                    for px in range(4):
                        sx = min(cw - 1, bx * 4 + px)
                        oi = (sy * cw + sx) * 4
                        blk.append((raw[oi], raw[oi + 1], raw[oi + 2], raw[oi + 3]))
                out.extend(encode_dxt5_block_rgba(blk))
        if level + 1 < mipcnt:
            cw = max(1, cw // 2)
            ch = max(1, ch // 2)
            cur_img = img.resize((cw, ch), Image.Resampling.LANCZOS)
    return bytes(out)


def draw_styled_label(
    canvas: Image.Image,
    text: str,
    box_x0: int,
    box_x1: int,
    baseline_y: int,
    target_size: int = 38,
    min_hscale: float = 0.72,
    font_path: str = None,
    align: str = "center",
):
    """Draw crisp white serif label with uniform cap-height, true baseline, and soft black shadow."""
    fpath = font_path or FONT_PATH
    avail_w = box_x1 - box_x0
    size = target_size
    dummy = ImageDraw.Draw(canvas)

    # Keep uniform cap-height; condense horizontally up to min_hscale before shrinking font size
    while True:
        font = ImageFont.truetype(fpath, size)
        bbox = dummy.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        if tw <= avail_w / min_hscale or size <= 11:
            break
        size -= 1

    ref_bbox = dummy.textbbox((0, 0), "A", font=font)
    hscale = min(1.0, avail_w / max(1, tw))
    final_w = max(1, int(round(tw * hscale)))

    # Render unscaled text + drop shadow onto a clean RGBA buffer, then apply horizontal condense if needed
    pad = 12
    raw_w = tw + pad * 2
    raw_h = (bbox[3] - bbox[1]) + pad * 2
    ox_base = pad - bbox[0]
    oy_base = pad - bbox[1]

    shadow = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for ox, oy in [(-2, -1), (2, -1), (-2, 2), (2, 2), (0, 2), (1, 1), (-1, 1), (0, -2)]:
        sd.text((ox_base + ox, oy_base + oy), text, font=font, fill=(0, 0, 0, 225))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=1.5))

    fg = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.text((ox_base, oy_base), text, font=font, fill=(255, 255, 255, 255))

    layer = Image.alpha_composite(shadow, fg)
    if hscale < 0.995:
        scaled_w = max(1, int(round(raw_w * hscale)))
        layer = layer.resize((scaled_w, raw_h), Image.Resampling.LANCZOS)
        scaled_pad = int(round(pad * hscale))
    else:
        scaled_pad = pad

    # Place centered or left-aligned in [box_x0, box_x1], with true typographic baseline ("A" bottom) at baseline_y
    if align == "left":
        dest_x = box_x0 - scaled_pad
    else:
        dest_x = box_x0 + (avail_w - final_w) // 2 - scaled_pad
    dest_y = baseline_y - ref_bbox[3] + bbox[1] - pad
    canvas.alpha_composite(layer, (dest_x, dest_y))


def build_title_graphics():
    cse_rel = os.path.join("USRDIR", "bin", "csepar", "cse.par")
    bkp_path = backup_file(cse_rel)
    with open(bkp_path, "rb") as f:
        raw_cse = f.read()

    cse_arc = parse_parc(raw_cse)

    # 1. Patch pj_title_sel.par -> 2d_cf_title_sel.dds
    pjt_fe = next(fe for fe in cse_arc.files if fe.name.lower() == "pj_title_sel.par")
    pjt_raw = decompress_sllz_v1(pjt_fe.data) if pjt_fe.comp_flag else pjt_fe.data
    pjt_arc = parse_parc(pjt_raw)
    tdds_fe = next(fe for fe in pjt_arc.files if fe.name.lower() == "2d_cf_title_sel.dds")
    tdds_raw = decompress_sllz_v1(tdds_fe.data) if tdds_fe.comp_flag else tdds_fe.data

    img = decode_dxt5_to_image(tdds_raw)
    px = img.load()
    # Clear only the 12 English text regions (y=25..90), leaving top bar (y=0..24) and flower emblem (x>=3534) intact!
    for x0, x1, cx0, cx1, pl_text in TITLE_LABELS:
        for y in range(24, 92):
            for x in range(cx0, cx1 + 1):
                px[x, y] = (0, 0, 0, 0)
        draw_styled_label(img, pl_text, x0, x1, baseline_y=65, target_size=38, min_hscale=0.72)

    new_tdds = encode_image_to_dxt5_dds(img, tdds_raw)
    assert len(new_tdds) == len(tdds_raw), f"DDS size mismatch: {len(tdds_raw)} vs {len(new_tdds)}"
    new_pjt = replace_parc_file_in_place(pjt_raw, "2d_cf_title_sel.dds", new_tdds)
    pjt_fe.data = new_pjt
    pjt_fe.comp_flag = 0
    pjt_fe.dec_size = len(new_pjt)
    pjt_fe.comp_size = len(new_pjt)

    # Save stacked preview of 2d_cf_title_sel.dds
    bg = Image.new("RGBA", img.size, (20, 20, 30, 255))
    bg.alpha_composite(img)
    stacked = Image.new("RGB", (1024, 512), (20, 20, 30))
    rgb_img = bg.convert("RGB")
    for i in range(4):
        stacked.paste(rgb_img.crop((i * 1024, 0, (i + 1) * 1024, 128)), (0, i * 128))
    if not getattr(sys, "frozen", False):
        preview_sel = os.path.join(SCRIPT_DIR, "title_menu_preview.png")
        stacked.save(preview_sel)

    # 2. Patch pj_title.par -> 2d_mn_firststart_button.dds ("PRESS START BUTTON" -> "NACIŚNIJ PRZYCISK START")
    pt_fe = next(fe for fe in cse_arc.files if fe.name.lower() == "pj_title.par")
    pt_raw = decompress_sllz_v1(pt_fe.data) if pt_fe.comp_flag else pt_fe.data
    pt_arc = parse_parc(pt_raw)
    fsb_fe = next(fe for fe in pt_arc.files if fe.name.lower() == "2d_mn_firststart_button.dds")
    fsb_raw = decompress_sllz_v1(fsb_fe.data) if fsb_fe.comp_flag else fsb_fe.data

    fimg = decode_dxt5_to_image(fsb_raw)
    fpx = fimg.load()
    # Clear PRESS START BUTTON band (y=340..425), keeping calligraphy above and black glow bar below!
    for y in range(340, 425):
        for x in range(0, fimg.width):
            fpx[x, y] = (0, 0, 0, 0)
    draw_styled_label(fimg, "NACIŚNIJ PRZYCISK START", 24, 488, baseline_y=396, target_size=34)

    new_fsb = encode_image_to_dxt5_dds(fimg, fsb_raw)
    assert len(new_fsb) == len(fsb_raw), f"FSB DDS size mismatch: {len(fsb_raw)} vs {len(new_fsb)}"
    new_pt = replace_parc_file_in_place(pt_raw, "2d_mn_firststart_button.dds", new_fsb)
    pt_fe.data = new_pt
    pt_fe.comp_flag = 0
    pt_fe.dec_size = len(new_pt)
    pt_fe.comp_size = len(new_pt)

    fbg = Image.new("RGBA", fimg.size, (20, 20, 30, 255))
    fbg.alpha_composite(fimg)
    if not getattr(sys, "frozen", False):
        preview_fsb = os.path.join(SCRIPT_DIR, "press_start_preview.png")
        fbg.convert("RGB").save(preview_fsb)

    # 3. Patch 2d_cf_menu.dds (Pause Menu main buttons + Equipment/Pause sub-labels + red MAP banner!)
    menu_fe = next(fe for fe in cse_arc.files if fe.name.lower() == "2d_cf_menu.dds")
    menu_raw = decompress_sllz_v1(menu_fe.data) if menu_fe.comp_flag else menu_fe.data
    mimg = decode_dxt5_to_image(menu_raw)
    mpx = mimg.load()

    # Draw small Equipment/Pause sub-labels FIRST (so main button drop shadows sit cleanly if near border)
    for cx0, cy0, cx1, cy1, dx0, dx1, by, tsz, pl_txt in SMALL_MENU_LABELS:
        for y in range(cy0, cy1 + 1):
            for x in range(cx0, cx1 + 1):
                mpx[x, y] = (0, 0, 0, 0)
        # Render onto clipped temp patch with tighter min_hscale so narrow original UV slots (Up/Name/Armor) never clip!
        sub_w = cx1 - cx0 + 1
        sub_h = cy1 - cy0 + 1
        tmp = Image.new("RGBA", (sub_w, sub_h), (0, 0, 0, 0))
        draw_styled_label(
            tmp, pl_txt, dx0 - cx0, dx1 - cx0, baseline_y=by - cy0, target_size=tsz,
            min_hscale=0.45, font_path=FONT_ITALIC_PATH, align="center"
        )
        mimg.alpha_composite(tmp, (cx0, cy0))

    # Red "Complete" stamp (x=914..1001, y=928..953 inside red border x=910..1006, y=923..957)
    for y in range(928, 954):
        for x in range(914, 1002):
            mpx[x, y] = (0, 0, 0, 0)
    st_draw = ImageDraw.Draw(mimg)
    st_font = ImageFont.truetype(FONT_ITALIC_PATH, 19)
    sb = st_draw.textbbox((0, 0), "Komplet", font=st_font)
    sw = sb[2] - sb[0]
    st_draw.text((914 + (88 - sw) // 2 - sb[0], 947 - sb[3]), "Komplet", font=st_font, fill=(215, 58, 22, 255))

    for cx0, cy0, cx1, cy1, dx0, dx1, by, tsz, pl_txt in PAUSE_MENU_LABELS:
        for y in range(cy0, cy1 + 1):
            for x in range(cx0, cx1 + 1):
                mpx[x, y] = (0, 0, 0, 0)
        # Clip each main button cleanly to its own clear rect so drop-shadow never bleeds into neighbors!
        sub_w = cx1 - cx0 + 1
        sub_h = cy1 - cy0 + 1
        tmp = Image.new("RGBA", (sub_w, sub_h), (0, 0, 0, 0))
        draw_styled_label(
            tmp, pl_txt, dx0 - cx0, dx1 - cx0, baseline_y=by - cy0, target_size=tsz,
            min_hscale=0.65, font_path=FONT_ITALIC_PATH, align="left"
        )
        mimg.alpha_composite(tmp, (cx0, cy0))

    # Patch red MAP banner (x=270..356, y=980..1011): copy clean red parchment texture from x=242..268, draw dark-ink MAPA
    for y in range(980, 1013):
        for x in range(270, 360):
            src_x = 244 + ((x - 270) % 24)
            mpx[x, y] = mpx[src_x, y]
    mdraw = ImageDraw.Draw(mimg)
    mfont = ImageFont.truetype(FONT_ITALIC_PATH, 26)
    mb = mdraw.textbbox((0, 0), "MAPA", font=mfont)
    mw = mb[2] - mb[0]
    mdraw.text((232 + (163 - mw) // 2 - mb[0], 1006 - mb[3]), "MAPA", font=mfont, fill=(28, 12, 12, 245))

    new_menu = encode_image_to_dxt5_dds(mimg, menu_raw)
    assert len(new_menu) == len(menu_raw), f"2d_cf_menu DDS size mismatch: {len(menu_raw)} vs {len(new_menu)}"
    menu_fe.data = new_menu
    menu_fe.comp_flag = 0
    menu_fe.dec_size = len(new_menu)
    menu_fe.comp_size = len(new_menu)

    if not getattr(sys, "frozen", False):
        mbg = Image.new("RGBA", (1024, 512), (20, 20, 30, 255))
        mbg.alpha_composite(mimg.crop((0, 512, 1024, 1024)))
        preview_pause = os.path.join(SCRIPT_DIR, "pause_menu_preview.png")
        mbg.convert("RGB").save(preview_pause)

    # Rebuild cse.par!
    new_cse = build_parc(cse_arc)
    with open(os.path.join(PATCH_ROOT, cse_rel), "wb") as f:
        f.write(new_cse)
    print(f"[GFX] Patched title + press_start + pause menu inside cse.par ({len(new_cse):,} bytes)")


if __name__ == "__main__":
    build_title_graphics()
