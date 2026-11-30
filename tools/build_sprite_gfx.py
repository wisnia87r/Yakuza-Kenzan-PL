"""
Translate ALL 49 UI action/menu prompt DDS sprites inside USRDIR/bin/sprite/sprite.par
(and sync loose copies in ../game/PS3_GAME/USRDIR/bin/sprite/):
  1. 18 glowing cyan-white italic action prompts (2d_cf_action_asc_*.dds, 256x64 DXT5)
  2. 30 white-serif bottom-bar menu prompts (2d_cf_menu_asc_*.dds, 256x32 DXT5)
  3. 1 cutscene skip icon (2d_cf_icon_skip.dds, 128x64 DXT5: START POMIŃ)

Preserves exact DXT5 headers, mipmap counts, alignment (left vs right for kaeru.dds),
and automatically backs up sprite.par before modifying.
"""

import os
import shutil
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from paths_config import BACKUP_DIR, GAME_SPRITE_DIR, PATCH_ROOT
from kenzan_lib import build_parc, parse_parc
from build_title_menu_gfx import (
    backup_file,
    decode_dxt5_to_image,
    decompress_sllz_v1,
    encode_image_to_dxt5_dds,
)

SANS_ITALIC_FONT = r"C:\Windows\Fonts\segoeuiz.ttf"
if not os.path.exists(SANS_ITALIC_FONT):
    SANS_ITALIC_FONT = r"C:\Windows\Fonts\arialbi.ttf"

SERIF_BOLD_FONT = r"C:\Windows\Fonts\georgiab.ttf"
if not os.path.exists(SERIF_BOLD_FONT):
    SERIF_BOLD_FONT = r"C:\Windows\Fonts\palab.ttf"

# 18 glowing cyan-white italic world action prompts (256x64)
# Fitted STRICTLY inside each original English sprite's measured [x0, x1] so text NEVER touches the X button!
# name -> (polish_text, align, orig_x0, orig_x1)
ACTION_PROMPTS = {
    "2d_cf_action_asc_akeru.dds":    ("Otwórz",   "left",  10, 104),
    "2d_cf_action_asc_deru.dds":     ("Wyjdź",    "left",  10,  74),
    "2d_cf_action_asc_hairu.dds":    ("Wejdź",    "left",  10, 102),
    "2d_cf_action_asc_hanasu.dds":   ("Mów",      "left",  11,  82),
    "2d_cf_action_asc_hirou.dds":    ("Podnieś",  "left",  10, 146),
    "2d_cf_action_asc_kaeru.dds":    ("Zmień",    "right", 104, 223),
    "2d_cf_action_asc_kau.dds":      ("Kup",      "left",  10,  78),
    "2d_cf_action_asc_kiku.dds":     ("Słuchaj",  "left",  10, 115),
    "2d_cf_action_asc_kimeru.dds":   ("OK",       "left",  10,  63),
    "2d_cf_action_asc_kuzusu.dds":   ("Zniszcz",  "left",  10, 112),
    "2d_cf_action_asc_miru.dds":     ("Spójrz",   "left",  10,  97),
    "2d_cf_action_asc_modoru.dds":   ("Wróć",     "left",  10,  96),
    "2d_cf_action_asc_nageru.dds":   ("Rzuć",     "left",  11, 120),
    "2d_cf_action_asc_owaru.dds":    ("Koniec",   "left",  10,  80),
    "2d_cf_action_asc_siraberu.dds": ("Sprawdź",  "left",  10, 158),
    "2d_cf_action_asc_tanomu.dds":   ("Spytaj",   "left",   6,  75),
    "2d_cf_action_asc_tsukamu.dds":  ("Chwyć",    "left",  10,  94),
    "2d_cf_action_asc_tsukau.dds":   ("Użyj",     "left",  11,  77),
}

# 30 white-serif bottom-bar menu prompts (256x32)
# Fitted STRICTLY inside each original English sprite's measured [x0, x1] so bottom-bar prompts NEVER clip!
# name -> (polish_text, orig_x0, orig_x1)
MENU_ASC_PROMPTS = {
    "2d_cf_menu_asc_dougubako.dds":   ("Skrzynia",         4,  91),
    "2d_cf_menu_asc_gionnai.dds":     ("Ekwipunek w Gion", 3, 196),
    "2d_cf_menu_asc_hazusu.dds":      ("Zdejmij",          3,  94),
    "2d_cf_menu_asc_hyouji_hyou.dds": ("Domyślnie",        4, 187),
    "2d_cf_menu_asc_hyouji_kou.dds":  ("Malejąco",         3, 218),
    "2d_cf_menu_asc_hyouji_shou.dds": ("Rosnąco",          2, 203),
    "2d_cf_menu_asc_ichiran.dds":     ("Lista",            3,  45),
    "2d_cf_menu_asc_kaeru.dds":       ("Wymiana",          2,  69),
    "2d_cf_menu_asc_kakudai.dds":     ("Przybliż",         2,  99),
    "2d_cf_menu_asc_kakunin.dds":     ("Sprawdź",          3,  74),
    "2d_cf_menu_asc_kakutei.dds":     ("Zatwierdź",        3,  97),
    "2d_cf_menu_asc_kanzen.dds":      ("Cały ekwipunek",   2, 173),
    "2d_cf_menu_asc_karikae.dds":     ("Zamień",           4,  63),
    "2d_cf_menu_asc_kau.dds":         ("Kup",              3,  45),
    "2d_cf_menu_asc_kettei.dds":      ("OK",               3,  40),
    "2d_cf_menu_asc_kichouhin.dds":   ("Kosztowności",     2, 116),
    "2d_cf_menu_asc_kyouzenzu.dds":   ("Mapa Kioto",       2, 136),
    "2d_cf_menu_asc_miru.dds":        ("Zobacz",           3,  60),
    "2d_cf_menu_asc_mochimono.dds":   ("Przedmioty",       3, 117),
    "2d_cf_menu_asc_modoru.dds":      ("Wróć",             3,  57),
    "2d_cf_menu_asc_naraberu.dds":    ("Ułóż",             2,  64),
    "2d_cf_menu_asc_narabikae.dds":   ("Sortuj",           4,  52),
    "2d_cf_menu_asc_nigasu.dds":      ("Wypuść",           3,  79),
    "2d_cf_menu_asc_shoji.dds":       ("Przedmioty",       3, 117),
    "2d_cf_menu_asc_shukushou.dds":   ("Oddal",            2, 122),
    "2d_cf_menu_asc_suteru.dds":      ("Wyrzuć",           3,  91),
    "2d_cf_menu_asc_taberu.dds":      ("Zjedz",            3,  40),
    "2d_cf_menu_asc_tsukau.dds":      ("Użyj",             3,  43),
    "2d_cf_menu_asc_uru.dds":         ("Sprzedaj",         4,  45),
    "2d_cf_menu_asc_utsusu.dds":      ("Przenieś",         2,  65),
}


def render_action_sprite(text: str, align: str = "left", x0: int = 10, x1: int = 104, w: int = 256, h: int = 64) -> Image.Image:
    """Render glowing white-italic + cyan aura action prompt fitted strictly inside [x0, x1]."""
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dummy = ImageDraw.Draw(canvas)
    avail_w = max(24, x1 - x0)
    size = 38
    while True:
        font = ImageFont.truetype(SANS_ITALIC_FONT, size)
        bbox = dummy.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        if tw <= avail_w / 0.68 or size <= 24:
            break
        size -= 1

    ref_bbox = dummy.textbbox((0, 0), "A", font=font)
    hscale = min(1.0, avail_w / max(1, tw))
    final_w = max(1, int(round(tw * hscale)))

    pad = 12
    raw_w = tw + pad * 2
    raw_h = (bbox[3] - bbox[1]) + pad * 2
    ox = pad - bbox[0]
    oy = pad - bbox[1]

    glow_outer = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    go_d = ImageDraw.Draw(glow_outer)
    for dx, dy in [(-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, -2), (-2, 2), (2, 2)]:
        go_d.text((ox + dx, oy + dy), text, font=font, fill=(45, 220, 215, 200))
    glow_outer = glow_outer.filter(ImageFilter.GaussianBlur(radius=3.5))

    glow_inner = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    gi_d = ImageDraw.Draw(glow_inner)
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        gi_d.text((ox + dx, oy + dy), text, font=font, fill=(110, 250, 245, 225))
    glow_inner = glow_inner.filter(ImageFilter.GaussianBlur(radius=1.4))

    fg = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.text((ox, oy), text, font=font, fill=(252, 255, 255, 255))

    layer = Image.alpha_composite(Image.alpha_composite(glow_outer, glow_inner), fg)
    if hscale < 0.995:
        layer = layer.resize((max(1, int(round(raw_w * hscale))), raw_h), Image.Resampling.LANCZOS)
        spad = int(round(pad * hscale))
    else:
        spad = pad

    if align == "right":
        dest_x = x1 - final_w - spad
    else:
        dest_x = x0 - spad
    dest_y = 45 - ref_bbox[3] + bbox[1] - pad
    canvas.alpha_composite(layer, (dest_x, dest_y))
    return canvas


def render_menu_asc_sprite(text: str, x0: int = 3, x1: int = 120, w: int = 256, h: int = 32) -> Image.Image:
    """Render crisp white Georgia Bold bottom-bar prompt fitted strictly inside [x0, x1]."""
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dummy = ImageDraw.Draw(canvas)
    avail_w = max(24, x1 - x0)
    size = 20
    while True:
        font = ImageFont.truetype(SERIF_BOLD_FONT, size)
        bbox = dummy.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        if tw <= avail_w / 0.62 or size <= 14:
            break
        size -= 1

    ref_bbox = dummy.textbbox((0, 0), "A", font=font)
    hscale = min(1.0, avail_w / max(1, tw))

    pad = 5
    raw_w = tw + pad * 2
    raw_h = (bbox[3] - bbox[1]) + pad * 2
    ox = pad - bbox[0]
    oy = pad - bbox[1]

    shadow = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for dx, dy in [(-1, -1), (1, -1), (-1, 1), (1, 1), (0, 2), (2, 1)]:
        sd.text((ox + dx, oy + dy), text, font=font, fill=(0, 0, 0, 210))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=0.9))

    fg = Image.new("RGBA", (raw_w, raw_h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.text((ox, oy), text, font=font, fill=(255, 255, 255, 255))

    layer = Image.alpha_composite(shadow, fg)
    if hscale < 0.995:
        layer = layer.resize((max(1, int(round(raw_w * hscale))), raw_h), Image.Resampling.LANCZOS)
        spad = int(round(pad * hscale))
    else:
        spad = pad

    dest_x = x0 - spad
    dest_y = 23 - ref_bbox[3] + bbox[1] - pad
    canvas.alpha_composite(layer, (dest_x, dest_y))
    return canvas


def patch_skip_icon(raw_dds: bytes) -> Image.Image:
    """Keep START triangle icon on left (x=0..71), replace SKIP with POMIŃ on right."""
    img = decode_dxt5_to_image(raw_dds)
    px = img.load()
    for y in range(0, img.height):
        for x in range(72, img.width):
            px[x, y] = (0, 0, 0, 0)
    # Also clear the left edge of 'S' in SKIP below START (y>=30, x=64..71) without touching START (y<28)!
    for y in range(30, img.height):
        for x in range(64, 72):
            px[x, y] = (0, 0, 0, 0)
    dummy = ImageDraw.Draw(img)
    font = ImageFont.truetype(SERIF_BOLD_FONT, 16)
    bbox = dummy.textbbox((0, 0), "POMIŃ", font=font)
    tw = bbox[2] - bbox[0]
    pad = 4
    tmp = Image.new("RGBA", (tw + pad * 2, (bbox[3] - bbox[1]) + pad * 2), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    ox, oy = pad - bbox[0], pad - bbox[1]
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)]:
        td.text((ox + dx, oy + dy), "POMIŃ", font=font, fill=(0, 0, 0, 220))
    td.text((ox, oy), "POMIŃ", font=font, fill=(255, 255, 255, 255))
    avail_w = 58
    if tw > avail_w:
        tmp = tmp.resize((int(round(tmp.width * avail_w / tw)), tmp.height), Image.Resampling.LANCZOS)
    img.alpha_composite(tmp, (66, 36 - pad))
    return img


def build_sprite_graphics():
    sp_rel = os.path.join("USRDIR", "bin", "sprite", "sprite.par")
    bkp_path = backup_file(sp_rel)
    with open(bkp_path, "rb") as f:
        raw_sp = f.read()

    arc = parse_parc(raw_sp)
    act_previews = []
    menu_previews = []
    patched_dds = {}

    for fe in arc.files:
        low = fe.name.lower()
        orig_dds = decompress_sllz_v1(fe.data) if fe.comp_flag else fe.data
        if low in ACTION_PROMPTS:
            pl_txt, align, ax0, ax1 = ACTION_PROMPTS[low]
            im = render_action_sprite(pl_txt, align=align, x0=ax0, x1=ax1)
            new_dds = encode_image_to_dxt5_dds(im, orig_dds)
            assert len(new_dds) == len(orig_dds), f"{fe.name} size mismatch"
            fe.data = new_dds
            fe.comp_flag = 0
            fe.dec_size = len(new_dds)
            fe.comp_size = len(new_dds)
            patched_dds[fe.name] = new_dds
            act_previews.append((fe.name, im))
        elif low in MENU_ASC_PROMPTS:
            pl_txt, mx0, mx1 = MENU_ASC_PROMPTS[low]
            im = render_menu_asc_sprite(pl_txt, x0=mx0, x1=mx1)
            new_dds = encode_image_to_dxt5_dds(im, orig_dds)
            assert len(new_dds) == len(orig_dds), f"{fe.name} size mismatch"
            fe.data = new_dds
            fe.comp_flag = 0
            fe.dec_size = len(new_dds)
            fe.comp_size = len(new_dds)
            patched_dds[fe.name] = new_dds
            menu_previews.append((fe.name, im))
        elif low == "2d_cf_icon_skip.dds":
            im = patch_skip_icon(orig_dds)
            new_dds = encode_image_to_dxt5_dds(im, orig_dds)
            assert len(new_dds) == len(orig_dds), f"{fe.name} size mismatch"
            fe.data = new_dds
            fe.comp_flag = 0
            fe.dec_size = len(new_dds)
            fe.comp_size = len(new_dds)
            patched_dds[fe.name] = new_dds
            menu_previews.insert(0, (fe.name, im))

    new_sp = build_parc(arc)
    out_sp = os.path.join(PATCH_ROOT, sp_rel)
    with open(out_sp, "wb") as f:
        f.write(new_sp)

    # Sync BOTH sprite.par AND loose .dds files to installed game directory (with backup)!
    synced_loose = 0
    if os.path.isdir(GAME_SPRITE_DIR):
        sp_dst = os.path.join(GAME_SPRITE_DIR, "sprite.par")
        if os.path.abspath(out_sp) != os.path.abspath(sp_dst):
            shutil.copy2(out_sp, sp_dst)
        for name, dds_bytes in patched_dds.items():
            loose_dst = os.path.join(GAME_SPRITE_DIR, name)
            if os.path.exists(loose_dst):
                backup_file(os.path.join("USRDIR", "bin", "sprite", name))
                with open(loose_dst, "wb") as f:
                    f.write(dds_bytes)
                synced_loose += 1

    if not getattr(sys, "frozen", False):
        cols = 3
        rows = (len(act_previews) + cols - 1) // cols
        sheet1 = Image.new("RGB", (cols * 270, rows * 84), (25, 25, 35))
        dr1 = ImageDraw.Draw(sheet1)
        for i, (name, im) in enumerate(act_previews):
            r, c = divmod(i, cols)
            x, y = c * 270 + 4, r * 84 + 16
            bg = Image.new("RGBA", im.size, (25, 25, 35, 255))
            bg.alpha_composite(im)
            sheet1.paste(bg.convert("RGB"), (x, y))
            dr1.text((x, r * 84 + 2), name.replace("2d_cf_action_asc_", ""), fill=(200, 220, 255))
        p1 = os.path.join(SCRIPT_DIR, "pl_action_sprites_preview.png")
        sheet1.save(p1)

        rows2 = (len(menu_previews) + cols - 1) // cols
        sheet2 = Image.new("RGB", (cols * 270, rows2 * 56), (25, 25, 35))
        dr2 = ImageDraw.Draw(sheet2)
        for i, (name, im) in enumerate(menu_previews):
            r, c = divmod(i, cols)
            x, y = c * 270 + 4, r * 56 + 16
            bg = Image.new("RGBA", im.size, (25, 25, 35, 255))
            bg.alpha_composite(im)
            sheet2.paste(bg.convert("RGB"), (x, y))
            dr2.text((x, r * 56 + 2), name.replace("2d_cf_menu_asc_", ""), fill=(200, 220, 255))
        p2 = os.path.join(SCRIPT_DIR, "pl_menu_asc_sprites_preview.png")
        sheet2.save(p2)

    print(f"[SPRITE] Patched {len(patched_dds)} sprites in sprite.par ({len(new_sp):,} B), synced {synced_loose} loose DDS to game/")


if __name__ == "__main__":
    build_sprite_graphics()
