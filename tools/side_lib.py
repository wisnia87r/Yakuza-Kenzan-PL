"""
Lossless extractors and rebuilders for ALL remaining side-content text files in Like a Dragon: Kenzan!:
  1. USRDIR/bin/item/shop/*.bin (55 shop/blacksmith/gennai/sale/present/send/throw/wanted files)
  2. USRDIR/bin/scenario/ultimate.bin (33 Ultimate Battles / Walki Mistrzów)
  3. USRDIR/bin/scenario/scenario.bin (140 chapter/scene titles)
  4. USRDIR/bin/scenario/coinlocker.bin (50 shrine offering / locker items)
  5. USRDIR/bin/kame/jikkyou.bin (417 Turtle Racing announcer lines, 20070319 table)
  6. USRDIR/bin/minigame/karuta/karuta_fuda.bin (48 KRTA fixed 0x300-byte cards)
  7. USRDIR/bin/minigame/shogi/taikyoku.bin (31 fixed 1300-byte Shogi opponent descriptions)
  8. USRDIR/bin/yact/yactplaydata.par -> yactplaydata.bin (54 Revelations captions)
"""

import glob
import json
import os
import re
import struct
from typing import Dict, List, Tuple

from build_title_menu_gfx import decompress_sllz_v1
from kenzan_lib import build_parc, parse_parc, to_game_text
from tables_lib import parse_table_20070319, rebuild_table_20070319

from paths_config import PATCH_ROOT, TRANSLATED_DIR

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXTRACTED_SIDE_DIR = os.path.join(SCRIPT_DIR, "extracted", "side")
TRANSLATED_SIDE_DIR = os.path.join(TRANSLATED_DIR, "side")

# ---------------------------------------------------------------------------
# Generic safe uint32 big-endian pointer-pool helpers
# ---------------------------------------------------------------------------

def _find_4byte_ptr_refs(data: bytes, target_off: int, limit_off: int) -> List[int]:
    """Find all 4-byte aligned uint32 big-endian pointers in [0, limit_off) equal to target_off."""
    needle = struct.pack(">I", target_off)
    refs = []
    pos = 0
    while True:
        idx = data.find(needle, pos, limit_off)
        if idx < 0:
            break
        if idx % 4 == 0:
            refs.append(idx)
        pos = idx + 4
    return refs


def _extract_shop_ptrs(data: bytes) -> List[Tuple[int, str]]:
    """Return list of (ptr_offset, en_text) for one shop/*.bin file."""
    fname_ptrs: List[Tuple[int, str]] = []
    if len(data) < 0x18:
        return fname_ptrs

    # Standard shop*.bin: items_off == 0x2c at offset 8
    if len(data) >= 0x2c and struct.unpack(">I", data[8:12])[0] == 0x2c:
        icnt = struct.unpack(">I", data[4:8])[0]
        pool_start = 0x2c + icnt * 16
        # 8 header dialogue ptrs at 0x0c..0x2c
        for po in range(0x0C, 0x2C, 4):
            val = struct.unpack(">I", data[po : po + 4])[0]
            if pool_start <= val < len(data):
                end = data.find(b"\x00", val)
                if end > val:
                    s = data[val:end].decode("cp932", "replace")
                    if s.strip() and any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
                        fname_ptrs.append((po, s))
        # Item description ptrs at 0x2c + i*16 + 12
        for i in range(icnt):
            po = 0x2C + i * 16 + 12
            if po + 4 > len(data):
                break
            val = struct.unpack(">I", data[po : po + 4])[0]
            if pool_start <= val < len(data):
                end = data.find(b"\x00", val)
                if end > val:
                    s = data[val:end].decode("cp932", "replace")
                    if s.strip() and any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
                        fname_ptrs.append((po, s))
        return fname_ptrs

    # Other shop-folder files (gennai, blacksmith, present, sale*, send, throw, wanted):
    # Find every null-terminated printable ASCII/English string with at least one 4-byte aligned uint32 ptr before it!
    for m in re.finditer(rb"[\x20-\x7e\n]{3,}\x00", data):
        off = m.start()
        s = m.group(0)[:-1].decode("cp932", "replace")
        if not any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
            continue
        refs = _find_4byte_ptr_refs(data, off, off)
        for po in refs:
            fname_ptrs.append((po, s))
    return fname_ptrs


def rebuild_ptr_file(data: bytes, ptr_updates: List[Tuple[int, str]]) -> Tuple[bytes, int]:
    """Append translated CP932 strings at 4-byte aligned end of file and update specified uint32 ptr offsets."""
    if not ptr_updates:
        return data, 0
    out = bytearray(data)
    while len(out) % 4 != 0:
        out.append(0)
    cache: Dict[str, int] = {}
    patched = 0
    for po, pl in ptr_updates:
        if pl not in cache:
            cache[pl] = len(out)
            out.extend(to_game_text(pl).encode("cp932") + b"\x00")
        struct.pack_into(">I", out, po, cache[pl])
        patched += 1
    return bytes(out), patched


# ---------------------------------------------------------------------------
# Per-format extractors
# ---------------------------------------------------------------------------

def extract_all_side(backup_dir: str) -> Dict[str, int]:
    """Extract all 8 remaining side-content categories into pl_tools/extracted/side/*.json."""
    os.makedirs(EXTRACTED_SIDE_DIR, exist_ok=True)
    summary: Dict[str, int] = {}

    def read_orig(rel: str) -> bytes:
        bkp = os.path.join(backup_dir, rel)
        return open(bkp if os.path.exists(bkp) else os.path.join(PATCH_ROOT, rel), "rb").read()

    # 1. All shop/*.bin files (deduplicated unique strings!)
    shop_files = sorted(glob.glob(os.path.join(PATCH_ROOT, "USRDIR", "bin", "item", "shop", "*.bin")))
    unique_shop_en: List[str] = []
    seen_shop = set()
    for sp in shop_files:
        rel = os.path.relpath(sp, PATCH_ROOT)
        raw = read_orig(rel)
        for _, s in _extract_shop_ptrs(raw):
            if s not in seen_shop:
                seen_shop.add(s)
                unique_shop_en.append(s)
    shop_entries = [{"id": i, "en": s, "pl": ""} for i, s in enumerate(unique_shop_en)]
    with open(os.path.join(EXTRACTED_SIDE_DIR, "shops.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "shops", "count": len(shop_entries), "entries": shop_entries}, f, ensure_ascii=False, indent=2)
    summary["shops"] = len(shop_entries)

    # 2. scenario/ultimate.bin (33 Ultimate Battles: +0x24 title, +0x28 desc)
    ud = read_orig(os.path.join("USRDIR", "bin", "scenario", "ultimate.bin"))
    tbl_off, cnt = struct.unpack(">II", ud[:8])
    ult_entries = []
    for i in range(cnt):
        ro = tbl_off + i * 0x30
        for foff in (0x24, 0x28):
            val = struct.unpack(">I", ud[ro + foff : ro + foff + 4])[0]
            if tbl_off + cnt * 0x30 <= val < len(ud):
                end = ud.index(b"\x00", val)
                s = ud[val:end].decode("cp932", "replace")
                if s.strip():
                    ult_entries.append({"rec": i, "po": ro + foff, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "ultimate.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "ultimate", "file": "USRDIR/bin/scenario/ultimate.bin", "count": len(ult_entries), "entries": ult_entries}, f, ensure_ascii=False, indent=2)
    summary["ultimate"] = len(ult_entries)

    # 3. scenario/scenario.bin (chapter/scene titles pointed to by uint32 offsets)
    sd = read_orig(os.path.join("USRDIR", "bin", "scenario", "scenario.bin"))
    scen_entries = []
    seen_sc = set()
    # Scene titles sit in the string pool at the end (>= 0x2aa00)
    pool_start = sd.find(b"The Pleasure District Gion")
    if pool_start > 0:
        # Walk back slightly to catch any earlier English title in that pool
        scan_start = max(0x28000, pool_start - 0x400)
        for m in re.finditer(rb"[A-Za-z0-9][A-Za-z0-9 ',.!?\-:\(\)&]{2,}\x00", sd[scan_start:]):
            off = scan_start + m.start()
            s = m.group(0)[:-1].decode("cp932", "replace")
            if not any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
                continue
            if s.startswith(("ST_", "EV_", "adv_", "BT_")) or "_" in s:
                continue
            refs = _find_4byte_ptr_refs(sd, off, scan_start)
            if refs and off not in seen_sc:
                seen_sc.add(off)
                scen_entries.append({"off": off, "ptrs": refs, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "scenario.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "scenario", "file": "USRDIR/bin/scenario/scenario.bin", "count": len(scen_entries), "entries": scen_entries}, f, ensure_ascii=False, indent=2)
    summary["scenario"] = len(scen_entries)

    # 4. scenario/coinlocker.bin (50 shrine offering/locker strings)
    cd = read_orig(os.path.join("USRDIR", "bin", "scenario", "coinlocker.bin"))
    ctbl_off, ccnt = struct.unpack(">II", cd[:8])
    coin_entries = []
    for i in range(ccnt):
        po = ctbl_off + i * 4
        val = struct.unpack(">I", cd[po : po + 4])[0]
        if ctbl_off + ccnt * 4 <= val < len(cd):
            end = cd.index(b"\x00", val)
            s = cd[val:end].decode("cp932", "replace")
            if s.strip() and any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
                coin_entries.append({"idx": i, "po": po, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "coinlocker.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "coinlocker", "file": "USRDIR/bin/scenario/coinlocker.bin", "count": len(coin_entries), "entries": coin_entries}, f, ensure_ascii=False, indent=2)
    summary["coinlocker"] = len(coin_entries)

    # 5. kame/jikkyou.bin (417 Turtle Racing announcer lines, 20070319 table col 1)
    jk = read_orig(os.path.join("USRDIR", "bin", "kame", "jikkyou.bin"))
    nrows, hdr, meta, chunks = parse_table_20070319(jk)
    _, cname, _, flg, cnt_j, _ = meta[1]
    raw_strs = chunks[1].split(b"\x00", cnt_j)[:cnt_j]
    jk_entries = []
    for idx, rb in enumerate(raw_strs):
        s = rb.decode("cp932", "replace")
        if s.strip() and any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
            jk_entries.append({"col": 1, "idx": idx, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "jikkyou.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "jikkyou", "file": "USRDIR/bin/kame/jikkyou.bin", "count": len(jk_entries), "entries": jk_entries}, f, ensure_ascii=False, indent=2)
    summary["jikkyou"] = len(jk_entries)

    # 6. minigame/karuta/karuta_fuda.bin (48 fixed 0x300-byte cards)
    kd = read_orig(os.path.join("USRDIR", "bin", "minigame", "karuta", "karuta_fuda.bin"))
    ncards = (len(kd) - 0x20) // 0x300
    kar_entries = []
    for i in range(ncards):
        ro = 0x20 + i * 0x300
        cid, clen = struct.unpack(">II", kd[ro : ro + 8])
        s = kd[ro + 8 : ro + 8 + clen].rstrip(b"\x00").decode("cp932", "replace")
        if s.strip():
            kar_entries.append({"card": i, "cid": cid, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "karuta.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "karuta", "file": "USRDIR/bin/minigame/karuta/karuta_fuda.bin", "count": len(kar_entries), "entries": kar_entries}, f, ensure_ascii=False, indent=2)
    summary["karuta"] = len(kar_entries)

    # 7. minigame/shogi/taikyoku.bin (31 fixed 1300-byte opponent records, desc at +1040)
    td = read_orig(os.path.join("USRDIR", "bin", "minigame", "shogi", "taikyoku.bin"))
    nopp = len(td) // 1300
    shogi_entries = []
    for i in range(nopp):
        off = i * 1300 + 1040
        end = td.index(b"\x00", off)
        s = td[off:end].decode("cp932", "replace")
        if s.strip() and any("A" <= c <= "Z" or "a" <= c <= "z" for c in s):
            shogi_entries.append({"opp": i, "off": off, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "shogi.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "shogi", "file": "USRDIR/bin/minigame/shogi/taikyoku.bin", "count": len(shogi_entries), "entries": shogi_entries}, f, ensure_ascii=False, indent=2)
    summary["shogi"] = len(shogi_entries)

    # 8. yact/yactplaydata.par -> yactplaydata.bin (54 Revelations captions with uint32 ptrs)
    yp = parse_parc(read_orig(os.path.join("USRDIR", "bin", "yact", "yactplaydata.par")))
    yd = decompress_sllz_v1(yp.files[0].data) if yp.files[0].comp_flag else yp.files[0].data
    yact_entries = []
    y_start = yd.find(b"That fish would taste")
    if y_start > 0:
        for m in re.finditer(rb"[A-Za-z][A-Za-z0-9 ',.!?\-\n]{8,}\x00", yd[y_start:]):
            off = y_start + m.start()
            s = m.group(0)[:-1].decode("cp932", "replace")
            refs = _find_4byte_ptr_refs(yd, off, y_start)
            if refs:
                yact_entries.append({"off": off, "ptrs": refs, "en": s, "pl": ""})
    with open(os.path.join(EXTRACTED_SIDE_DIR, "yact.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "yact", "file": "USRDIR/bin/yact/yactplaydata.par", "count": len(yact_entries), "entries": yact_entries}, f, ensure_ascii=False, indent=2)
    summary["yact"] = len(yact_entries)

    return summary


# ---------------------------------------------------------------------------
# Packing ALL translated side-content files back into USRDIR/ (with backup!)
# ---------------------------------------------------------------------------

def pack_all_side(backup_fn, dry_run: bool = False) -> int:
    if not os.path.isdir(TRANSLATED_SIDE_DIR):
        return 0
    total_patched = 0

    def get_orig(rel: str) -> bytes:
        bkp = backup_fn(rel) if not dry_run else os.path.join(PATCH_ROOT, rel)
        return open(bkp, "rb").read()

    def write_out(rel: str, data: bytes):
        if not dry_run:
            with open(os.path.join(PATCH_ROOT, rel), "wb") as f:
                f.write(data)

    # 1. Shops (55 files)
    sp_json = os.path.join(TRANSLATED_SIDE_DIR, "shops.json")
    if os.path.exists(sp_json):
        obj = json.load(open(sp_json, "r", encoding="utf-8"))
        en2pl = {e["en"]: e["pl"] for e in obj.get("entries", []) if e.get("pl", "").strip()}
        if en2pl:
            s_files = sorted(glob.glob(os.path.join(PATCH_ROOT, "USRDIR", "bin", "item", "shop", "*.bin")))
            s_cnt = 0
            s_strs = 0
            for sp in s_files:
                rel = os.path.relpath(sp, PATCH_ROOT)
                raw = get_orig(rel)
                updates = [(po, en2pl[s]) for po, s in _extract_shop_ptrs(raw) if s in en2pl]
                if updates:
                    new_raw, n = rebuild_ptr_file(raw, updates)
                    write_out(rel, new_raw)
                    s_cnt += 1
                    s_strs += n
            print(f"[SIDE] Patched {s_cnt} shop file(s) ({s_strs} ptrs, {len(en2pl)} unique PL strings)")
            total_patched += s_strs

    # 2. ultimate.bin
    ult_json = os.path.join(TRANSLATED_SIDE_DIR, "ultimate.json")
    if os.path.exists(ult_json):
        obj = json.load(open(ult_json, "r", encoding="utf-8"))
        updates = [(e["po"], e["pl"]) for e in obj.get("entries", []) if e.get("pl", "").strip()]
        if updates:
            rel = os.path.join("USRDIR", "bin", "scenario", "ultimate.bin")
            new_raw, n = rebuild_ptr_file(get_orig(rel), updates)
            write_out(rel, new_raw)
            print(f"[SIDE] Patched scenario/ultimate.bin ({n} strings, {len(new_raw):,} B)")
            total_patched += n

    # 3. scenario.bin
    sc_json = os.path.join(TRANSLATED_SIDE_DIR, "scenario.json")
    if os.path.exists(sc_json):
        obj = json.load(open(sc_json, "r", encoding="utf-8"))
        updates = []
        for e in obj.get("entries", []):
            pl = e.get("pl", "").strip()
            if pl:
                for po in e["ptrs"]:
                    updates.append((po, pl))
        if updates:
            rel = os.path.join("USRDIR", "bin", "scenario", "scenario.bin")
            new_raw, n = rebuild_ptr_file(get_orig(rel), updates)
            write_out(rel, new_raw)
            print(f"[SIDE] Patched scenario/scenario.bin ({n} ptrs, {len(new_raw):,} B)")
            total_patched += n

    # 4. Sync ALL item-display-name lookup tables 100% byte-for-byte with item.bin:7 & item_s.bin:1!
    #    Kenzan looks up rewards in coinlocker.bin, random_battle.bin, scenario_select*.bin by matching
    #    their string against item.bin col 7 / item_s.bin col 1! Any mismatch breaks quest rewards (e.g. J1)!
    item_en2pl: Dict[str, str] = {}
    for tbl_fn, target_col in [("item.bin.json", 7), ("item_s.bin.json", 1)]:
        tp = os.path.join(TRANSLATED_DIR, "tables", tbl_fn)
        if os.path.exists(tp):
            tobj = json.load(open(tp, "r", encoding="utf-8"))
            for ent in tobj.get("entries", []):
                if ent.get("col") == target_col and ent.get("en", "").strip() and ent.get("pl", "").strip():
                    item_en2pl[ent["en"]] = ent["pl"]

    if item_en2pl:
        # 4a. coinlocker.bin (50 locker pointers at 0x10..0xd8)
        cl_rel = os.path.join("USRDIR", "bin", "scenario", "coinlocker.bin")
        cd = get_orig(cl_rel)
        ctbl_off, ccnt = struct.unpack(">II", cd[:8])
        cl_updates = []
        for i in range(ccnt):
            po = ctbl_off + i * 4
            val = struct.unpack(">I", cd[po : po + 4])[0]
            if ctbl_off + ccnt * 4 <= val < len(cd):
                end = cd.index(b"\x00", val)
                en = cd[val:end].decode("cp932", "replace")
                if en in item_en2pl:
                    cl_updates.append((po, item_en2pl[en]))
        if cl_updates:
            new_raw, n = rebuild_ptr_file(cd, cl_updates)
            write_out(cl_rel, new_raw)
            print(f"[SIDE] Synced scenario/coinlocker.bin with item/item_s ({n}/50 ptrs, {len(new_raw):,} B)")
            total_patched += n

        # 4b. random_battle.bin, scenario_select.bin, scenario_select_t.bin
        for rel_name in ["random_battle.bin", "scenario_select.bin", "scenario_select_t.bin"]:
            srel = os.path.join("USRDIR", "bin", "scenario", rel_name)
            if not os.path.exists(os.path.join(PATCH_ROOT, srel)):
                continue
            raw_s = get_orig(srel)
            s_updates = []
            for m in re.finditer(rb"[\x20-\x7e]{4,60}\x00", raw_s):
                en = m.group(0)[:-1].decode("ascii", "ignore")
                if en in item_en2pl:
                    off = m.start()
                    for po in _find_4byte_ptr_refs(raw_s, off, off):
                        s_updates.append((po, item_en2pl[en]))
            if s_updates:
                new_raw, n = rebuild_ptr_file(raw_s, s_updates)
                write_out(srel, new_raw)
                print(f"[SIDE] Synced scenario/{rel_name} with item/item_s ({n} ptrs, {len(new_raw):,} B)")
                total_patched += n

    # 5. kame/jikkyou.bin (20070319 table)
    jk_json = os.path.join(TRANSLATED_SIDE_DIR, "jikkyou.json")
    if os.path.exists(jk_json):
        obj = json.load(open(jk_json, "r", encoding="utf-8"))
        tmap = {(e["col"], e["idx"]): e["pl"] for e in obj.get("entries", []) if e.get("pl", "").strip()}
        if tmap:
            rel = os.path.join("USRDIR", "bin", "kame", "jikkyou.bin")
            new_raw = rebuild_table_20070319(get_orig(rel), tmap)
            write_out(rel, new_raw)
            print(f"[SIDE] Patched kame/jikkyou.bin ({len(tmap)} strings, {len(new_raw):,} B)")
            total_patched += len(tmap)

    # 6. minigame/karuta/karuta_fuda.bin (48 fixed 0x300-byte cards)
    kar_json = os.path.join(TRANSLATED_SIDE_DIR, "karuta.json")
    if os.path.exists(kar_json):
        obj = json.load(open(kar_json, "r", encoding="utf-8"))
        kmap = {e["card"]: e["pl"] for e in obj.get("entries", []) if e.get("pl", "").strip()}
        if kmap:
            rel = os.path.join("USRDIR", "bin", "minigame", "karuta", "karuta_fuda.bin")
            out = bytearray(get_orig(rel))
            for card_idx, pl in kmap.items():
                ro = 0x20 + card_idx * 0x300
                enc = to_game_text(pl).encode("cp932")[: 0x2F0]
                struct.pack_into(">I", out, ro + 4, len(enc))
                out[ro + 8 : ro + 0x300] = b"\x00" * (0x300 - 8)
                out[ro + 8 : ro + 8 + len(enc)] = enc
            write_out(rel, bytes(out))
            print(f"[SIDE] Patched karuta_fuda.bin ({len(kmap)} cards, {len(out):,} B)")
            total_patched += len(kmap)

    # 7. minigame/shogi/taikyoku.bin (31 fixed 1300-byte structs, desc at +1040, max 250B)
    sh_json = os.path.join(TRANSLATED_SIDE_DIR, "shogi.json")
    if os.path.exists(sh_json):
        obj = json.load(open(sh_json, "r", encoding="utf-8"))
        smap = {e["off"]: e["pl"] for e in obj.get("entries", []) if e.get("pl", "").strip()}
        if smap:
            rel = os.path.join("USRDIR", "bin", "minigame", "shogi", "taikyoku.bin")
            out = bytearray(get_orig(rel))
            for off, pl in smap.items():
                enc = to_game_text(pl).encode("cp932")[:240]
                out[off : off + 256] = b"\x00" * 256
                out[off : off + len(enc)] = enc
            write_out(rel, bytes(out))
            print(f"[SIDE] Patched shogi/taikyoku.bin ({len(smap)} opponents, {len(out):,} B)")
            total_patched += len(smap)

    # 8. yact/yactplaydata.par -> yactplaydata.bin (54 Revelations captions)
    ya_json = os.path.join(TRANSLATED_SIDE_DIR, "yact.json")
    if os.path.exists(ya_json):
        obj = json.load(open(ya_json, "r", encoding="utf-8"))
        updates = []
        for e in obj.get("entries", []):
            pl = e.get("pl", "").strip()
            if pl:
                for po in e["ptrs"]:
                    updates.append((po, pl))
        if updates:
            rel = os.path.join("USRDIR", "bin", "yact", "yactplaydata.par")
            arc = parse_parc(get_orig(rel))
            fe = arc.files[0]
            orig_yd = decompress_sllz_v1(fe.data) if fe.comp_flag else fe.data
            new_yd, n = rebuild_ptr_file(orig_yd, updates)
            fe.data = new_yd
            fe.comp_flag = 0
            fe.dec_size = len(new_yd)
            fe.comp_size = len(new_yd)
            new_par = build_parc(arc)
            write_out(rel, new_par)
            print(f"[SIDE] Patched yactplaydata.par ({n} ptrs, {len(new_par):,} B)")
            total_patched += n

    return total_patched
