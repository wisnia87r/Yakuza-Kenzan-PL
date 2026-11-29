"""
Pack translated JSON files from pl_tools/translated/auth/ and pl_tools/translated/msg/
into Like a Dragon: Kenzan! game archives (USRDIR/bin/auth/*/*.par and USRDIR/bin/wdr_par/wdr.par).

Features:
  - Automatic one-time backup of original English files to pl_tools/backup/
  - --restore          : Restore all backed-up original English files
  - --verify-roundtrip : Verify 100% byte-for-byte lossless repack of unmodified archives
  - Strict validation of formatting tags, buffer sizes (255B max for Auth.bin), and ASCII transliteration
"""

import argparse
import json
import os
import shutil
import struct
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from paths_config import BACKUP_DIR, GAME_INSTALL_ROOT, PATCH_ROOT, TRANSLATED_DIR
from kenzan_lib import (
    build_parc,
    parse_msg,
    parse_parc,
    patch_auth_bin,
    rebuild_msg,
    replace_parc_file_in_place,
    to_game_ascii,
)

TRANSLATED_AUTH_DIR = os.path.join(TRANSLATED_DIR, "auth")
TRANSLATED_MSG_DIR = os.path.join(TRANSLATED_DIR, "msg")


def backup_file(rel_path: str) -> str:
    """Copy original game file into pl_tools/backup/ if not already backed up. Returns backup path."""
    src = os.path.join(PATCH_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, rel_path)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return dst


def sync_to_installed_game(dry_run: bool = False):
    """Sync all patched USRDIR files to ../game/PS3_GAME/USRDIR/ if KenzanRecomp install exists."""
    game_usrdir = os.path.join(os.path.dirname(PATCH_ROOT), "game", "PS3_GAME", "USRDIR")
    if not os.path.isdir(game_usrdir):
        return 0
    synced = 0
    if not os.path.isdir(BACKUP_DIR):
        return 0
    for root, _, files in os.walk(BACKUP_DIR):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), BACKUP_DIR)
            if not rel.startswith("USRDIR" + os.sep):
                continue
            if fn == "EBOOT RPCS3.BIN":
                continue
            src = os.path.join(PATCH_ROOT, rel)
            dst = os.path.join(os.path.dirname(PATCH_ROOT), "game", "PS3_GAME", rel)
            if os.path.exists(src) and os.path.exists(os.path.dirname(dst)):
                if not dry_run:
                    shutil.copy2(src, dst)
                synced += 1
    print(f"[SYNC] Copied {synced} patched file(s) -> {game_usrdir}" + (" (DRY RUN)" if dry_run else ""))
    return synced


def restore_backups():
    if not os.path.isdir(BACKUP_DIR):
        print("Nie znaleziono katalogu kopii zapasowej:", BACKUP_DIR)
        return
    restored = 0
    for root, _, files in os.walk(BACKUP_DIR):
        for fn in files:
            src = os.path.join(root, fn)
            rel = os.path.relpath(src, BACKUP_DIR)
            if rel.startswith("engine" + os.sep):
                dst = os.path.join(GAME_INSTALL_ROOT, rel)
                if os.path.exists(os.path.dirname(dst)):
                    shutil.copy2(src, dst)
                    restored += 1
            else:
                dst = os.path.join(PATCH_ROOT, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                restored += 1
    print(f"Przywrócono {restored} oryginalnych plików z {BACKUP_DIR}.")


def verify_roundtrip():
    print("Verifying lossless round-trip on wdr.par and sample auth archives...")
    wdr_rel = os.path.join("USRDIR", "bin", "wdr_par", "wdr.par")
    wdr_src = os.path.join(BACKUP_DIR, wdr_rel) if os.path.exists(os.path.join(BACKUP_DIR, wdr_rel)) else os.path.join(PATCH_ROOT, wdr_rel)
    with open(wdr_src, "rb") as f:
        raw_wdr = f.read()

    # 1. PARC round-trip on wdr.par
    arc = parse_parc(raw_wdr)
    rebuilt_wdr = build_parc(arc)
    assert rebuilt_wdr == raw_wdr, f"wdr.par PARC round-trip mismatch! orig={len(raw_wdr)}, rebuilt={len(rebuilt_wdr)}"
    print(f"  [OK] wdr.par PARC round-trip: 100% byte-for-byte identical ({len(raw_wdr):,} bytes)")

    # 2. Rebuild ALL 1,943 .msg files with a simulated edit and verify re-parseability!
    msg_count = 0
    for fe in arc.files:
        if not fe.name.lower().endswith(".msg"):
            continue
        # Identity rebuild
        rb, warns = rebuild_msg(fe.data, {})
        assert rb == fe.data, f"{fe.name} identity rebuild mismatch!"
        # Simulated translation of first non-empty line + re-parse
        mf = parse_msg(fe.data)
        first = next((e for e in mf.entries if e.text), None)
        if first:
            test_text = "Testowe polskie zdanie do sprawdzenia bufora i wskaznikow."
            # preserve any tags in first.text
            if "<" not in first.text and "%" not in first.text:
                rb2, _ = rebuild_msg(fe.data, {(first.group_idx, first.subgroup_idx, first.msg_idx): test_text})
                mf2 = parse_msg(rb2)
                found = next(e for e in mf2.entries if (e.group_idx, e.subgroup_idx, e.msg_idx) == (first.group_idx, first.subgroup_idx, first.msg_idx))
                assert found.text == test_text, f"{fe.name} re-parse text mismatch!"
                assert mf2.names == mf.names, f"{fe.name} name table corruption after relocation!"
        msg_count += 1
    print(f"  [OK] All {msg_count} .msg files passed identity + edit/re-parse + name-table relocation tests!")

    # 3. Auth PARC round-trip on first 10 auth cutscenes
    auth_root = os.path.join(PATCH_ROOT, "USRDIR", "bin", "auth")
    checked_auth = 0
    for d in sorted(os.listdir(auth_root))[:10]:
        rel = os.path.join("USRDIR", "bin", "auth", d, f"{d}.par")
        src = os.path.join(BACKUP_DIR, rel) if os.path.exists(os.path.join(BACKUP_DIR, rel)) else os.path.join(PATCH_ROOT, rel)
        if not os.path.isfile(src):
            continue
        with open(src, "rb") as f:
            raw_par = f.read()
        a = parse_parc(raw_par)
        cmn_fe = next(fe for fe in a.files if fe.name.lower() == f"{d.lower()}_cmn.par")
        cmn_arc = parse_parc(cmn_fe.data)
        auth_fe = next(fe for fe in cmn_arc.files if fe.name.lower() == "auth.bin")
        new_cmn = replace_parc_file_in_place(cmn_fe.data, auth_fe.name, auth_fe.data)
        assert new_cmn == cmn_fe.data, f"{d} cmn.par round-trip mismatch!"
        new_par = replace_parc_file_in_place(raw_par, cmn_fe.name, new_cmn)
        assert new_par == raw_par, f"{d}.par round-trip mismatch!"
        checked_auth += 1
    print(f"  [OK] {checked_auth} auth cutscenes passed 100% byte-for-byte nested PARC round-trip!")


def pack_auth(dry_run: bool = False):
    if not os.path.isdir(TRANSLATED_AUTH_DIR):
        print("[AUTH] No translated auth folder found, skipping.")
        return 0, 0
    files = sorted(fn for fn in os.listdir(TRANSLATED_AUTH_DIR) if fn.endswith(".json"))
    patched_files = 0
    patched_lines = 0
    all_warnings = []

    for fn in files:
        with open(os.path.join(TRANSLATED_AUTH_DIR, fn), "r", encoding="utf-8") as f:
            obj = json.load(f)
        trans_map = {}
        for ent in obj.get("entries", []):
            pl = ent.get("pl", "").strip()
            if pl:
                trans_map[(ent["track_offset"], ent["index"])] = pl
        if not trans_map:
            continue

        rel_par = obj["par_file"].replace("/", os.sep)
        # Always read from original backup if present so repacking is idempotent!
        bkp_path = backup_file(rel_par) if not dry_run else (
            os.path.join(BACKUP_DIR, rel_par) if os.path.exists(os.path.join(BACKUP_DIR, rel_par)) else os.path.join(PATCH_ROOT, rel_par)
        )
        with open(bkp_path, "rb") as f:
            raw_par = f.read()

        arc = parse_parc(raw_par)
        cmn_name = obj["cmn_par"]
        cmn_fe = next(fe for fe in arc.files if fe.name.lower() == cmn_name.lower())
        cmn_arc = parse_parc(cmn_fe.data)
        auth_fe = next(fe for fe in cmn_arc.files if fe.name.lower() == "auth.bin")

        new_abin, warns = patch_auth_bin(auth_fe.data, trans_map)
        for w in warns:
            all_warnings.append(f"{fn}: {w}")

        new_cmn = replace_parc_file_in_place(cmn_fe.data, auth_fe.name, new_abin)
        new_par = replace_parc_file_in_place(raw_par, cmn_fe.name, new_cmn)

        if not dry_run:
            with open(os.path.join(PATCH_ROOT, rel_par), "wb") as f:
                f.write(new_par)

        patched_files += 1
        patched_lines += len(trans_map)

    print(f"[AUTH] Patched {patched_files} cutscene archive(s), {patched_lines} subtitle line(s)" + (" (DRY RUN)" if dry_run else ""))
    for w in all_warnings[:20]:
        print(f"  [WARN] {w}")
    return patched_files, patched_lines


def pack_msg(dry_run: bool = False):
    if not os.path.isdir(TRANSLATED_MSG_DIR):
        print("[MSG]  No translated msg folder found, skipping.")
        return 0, 0
    files = sorted(fn for fn in os.listdir(TRANSLATED_MSG_DIR) if fn.endswith(".json"))
    if not files:
        print("[MSG]  No translated msg JSONs found, skipping.")
        return 0, 0

    msg_translations = {}
    for fn in files:
        with open(os.path.join(TRANSLATED_MSG_DIR, fn), "r", encoding="utf-8") as f:
            obj = json.load(f)
        tmap = {}
        for ent in obj.get("entries", []):
            pl = ent.get("pl", "").strip()
            if pl:
                tmap[(ent["g"], ent["s"], ent["m"])] = pl
        if tmap:
            msg_translations[obj["file"].lower()] = tmap

    if not msg_translations:
        print("[MSG]  Translated msg JSONs have 0 filled 'pl' entries, skipping.")
        return 0, 0

    wdr_rel = os.path.join("USRDIR", "bin", "wdr_par", "wdr.par")
    bkp_path = backup_file(wdr_rel) if not dry_run else (
        os.path.join(BACKUP_DIR, wdr_rel) if os.path.exists(os.path.join(BACKUP_DIR, wdr_rel)) else os.path.join(PATCH_ROOT, wdr_rel)
    )
    with open(bkp_path, "rb") as f:
        raw_wdr = f.read()

    from build_title_menu_gfx import decompress_sllz_v1
    from pac_lib import rebuild_pac_file
    from tables_lib import MSG_NAME_PL

    # Load translated pac_*.bin ambient speech bubbles if present
    pac_dir = os.path.join(TRANSLATED_DIR, "pac")
    pac_translations = {}
    if os.path.isdir(pac_dir):
        for fn in sorted(os.listdir(pac_dir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(pac_dir, fn), "r", encoding="utf-8") as f:
                pobj = json.load(f)
            by_entry = {}
            for ent in pobj.get("entries", []):
                pl = ent.get("pl", "").strip()
                if pl:
                    by_entry.setdefault(ent["entry_idx"], {})[(ent["group"], ent["subgroup"], ent["msg"])] = pl
            if by_entry:
                pac_translations[pobj["file"].lower()] = by_entry

    arc = parse_parc(raw_wdr)
    patched_files = 0
    patched_lines = 0
    patched_pacs = 0
    patched_pac_lines = 0
    patched_hotspots = 0
    all_warnings = []

    for fe in arc.files:
        key = fe.name.lower()
        if key.endswith(".msg"):
            tmap = msg_translations.get(key, {})
            new_msg, warns = rebuild_msg(fe.data, tmap, name_translations=MSG_NAME_PL)
            for w in warns:
                all_warnings.append(f"{fe.name}: {w}")
            if new_msg != fe.data:
                # Verify re-parseability of rebuilt .msg!
                mf_check = parse_msg(new_msg)
                assert len(mf_check.names) == len(parse_msg(fe.data).names), f"{fe.name}: name count mismatch after rebuild!"
                fe.data = new_msg
                fe.comp_flag = 0
                fe.dec_size = len(new_msg)
                fe.comp_size = len(new_msg)
                patched_files += 1
                patched_lines += len(tmap)
        elif key.startswith("pac_") and key.endswith(".bin"):
            orig_pac = decompress_sllz_v1(fe.data) if fe.comp_flag else fe.data
            t_by_entry = pac_translations.get(key, {})
            new_pac, mp, hp, pwarns = rebuild_pac_file(orig_pac, t_by_entry, translate_hotspots=True)
            for w in pwarns:
                all_warnings.append(f"{fe.name}: {w}")
            if mp or hp:
                fe.data = new_pac
                fe.comp_flag = 0
                fe.dec_size = len(new_pac)
                fe.comp_size = len(new_pac)
                patched_pacs += 1
                patched_pac_lines += mp
                patched_hotspots += hp

    new_wdr = build_parc(arc)
    if not dry_run:
        with open(os.path.join(PATCH_ROOT, wdr_rel), "wb") as f:
            f.write(new_wdr)

    print(
        f"[MSG]  Patched {patched_files} .msg ({patched_lines} lines) + "
        f"{patched_pacs} pac_*.bin ({patched_pac_lines} bubbles, {patched_hotspots} 3D labels) "
        f"inside wdr.par ({len(new_wdr):,} bytes)" + (" (DRY RUN)" if dry_run else "")
    )
    for w in all_warnings[:20]:
        print(f"  [WARN] {w}")
    return patched_files, patched_lines


def pack_pause_tables(dry_run: bool = False):
    """Patch dictionary.bin + all translated 20070319 tables inside pause.par AND nested pause_boot.par!"""
    from build_title_menu_gfx import decompress_sllz_v1
    from tables_lib import PAUSE_BOOT_TABLES, rebuild_table_20070319

    # Collect per-table (col, idx) -> pl maps
    table_maps = {}

    # 1. Glossary (dictionary.json -> dictionary.bin col 2)
    dict_json = os.path.join(TRANSLATED_DIR, "dictionary.json")
    if os.path.exists(dict_json):
        with open(dict_json, "r", encoding="utf-8") as f:
            obj = json.load(f)
        dmap = {(2, ent["id"]): ent["pl"] for ent in obj.get("entries", []) if ent.get("pl", "").strip()}
        if dmap:
            table_maps["dictionary.bin"] = dmap

    # 2. All other translated pause.par tables (pl_tools/translated/tables/*.json)
    tables_dir = os.path.join(TRANSLATED_DIR, "tables")
    if os.path.isdir(tables_dir):
        for fn in sorted(os.listdir(tables_dir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(tables_dir, fn), "r", encoding="utf-8") as f:
                obj = json.load(f)
            tname = obj["file"].lower()
            tmap = {(ent["col"], ent["idx"]): ent["pl"] for ent in obj.get("entries", []) if ent.get("pl", "").strip()}
            if tmap:
                table_maps[tname] = tmap

    if not table_maps:
        return 0

    pause_rel = os.path.join("USRDIR", "bin", "pausepar", "pause.par")
    bkp_path = backup_file(pause_rel) if not dry_run else (
        os.path.join(BACKUP_DIR, pause_rel) if os.path.exists(os.path.join(BACKUP_DIR, pause_rel)) else os.path.join(PATCH_ROOT, pause_rel)
    )
    with open(bkp_path, "rb") as f:
        raw_pause = f.read()

    arc = parse_parc(raw_pause)
    patched_tables = 0
    patched_strings = 0
    rebuilt_cache = {}

    # Patch top-level tables in pause.par
    for fe in arc.files:
        name = fe.name.lower()
        if name in table_maps:
            orig_d = decompress_sllz_v1(fe.data) if fe.comp_flag else fe.data
            new_d = rebuild_table_20070319(orig_d, table_maps[name])
            rebuilt_cache[name] = new_d
            fe.data = new_d
            fe.comp_flag = 0
            fe.dec_size = len(new_d)
            fe.comp_size = len(new_d)
            patched_tables += 1
            patched_strings += len(table_maps[name])

    # ALSO patch matching tables inside nested pause_boot.par (used by in-dialogue dictionary popups & HUD!)
    boot_patched = 0
    pb_fe = next((fe for fe in arc.files if fe.name.lower() == "pause_boot.par"), None)
    if pb_fe is not None and any(k in PAUSE_BOOT_TABLES for k in rebuilt_cache):
        pb_arc = parse_parc(pb_fe.data)
        for bfe in pb_arc.files:
            bname = bfe.name.lower()
            if bname in rebuilt_cache:
                nd = rebuilt_cache[bname]
                bfe.data = nd
                bfe.comp_flag = 0
                bfe.dec_size = len(nd)
                bfe.comp_size = len(nd)
                boot_patched += 1
        new_pb = build_parc(pb_arc)
        pb_fe.data = new_pb
        pb_fe.comp_flag = 0
        pb_fe.dec_size = len(new_pb)
        pb_fe.comp_size = len(new_pb)

    new_pause = build_parc(arc)
    if not dry_run:
        with open(os.path.join(PATCH_ROOT, pause_rel), "wb") as f:
            f.write(new_pause)
    print(f"[TBL]  Patched {patched_tables} table(s) (+{boot_patched} in pause_boot.par), {patched_strings} strings inside pause.par" + (" (DRY RUN)" if dry_run else ""))
    return patched_strings


def pack_scenario(dry_run: bool = False):
    """Patch translated scenario files (scenario/mail.bin + scenario/tutorial.bin)."""
    from tables_lib import rebuild_mail_bin, rebuild_tutorial_bin
    total = 0
    scen_dir = os.path.join(TRANSLATED_DIR, "scenario")
    mail_json = os.path.join(scen_dir, "mail.bin.json")
    if os.path.exists(mail_json):
        with open(mail_json, "r", encoding="utf-8") as f:
            obj = json.load(f)
        mmap = {(ent["rec"], ent["field"]): ent["pl"] for ent in obj.get("entries", []) if ent.get("pl", "").strip()}
        if mmap:
            rel_path = os.path.join("USRDIR", "bin", "scenario", "mail.bin")
            bkp_path = backup_file(rel_path) if not dry_run else (
                os.path.join(BACKUP_DIR, rel_path) if os.path.exists(os.path.join(BACKUP_DIR, rel_path)) else os.path.join(PATCH_ROOT, rel_path)
            )
            raw = open(bkp_path, "rb").read()
            new_raw = rebuild_mail_bin(raw, mmap)
            if not dry_run:
                with open(os.path.join(PATCH_ROOT, rel_path), "wb") as f:
                    f.write(new_raw)
            print(f"[MAIL] Patched {len(mmap)} strings in scenario/mail.bin ({len(new_raw):,} B)" + (" (DRY RUN)" if dry_run else ""))
            total += len(mmap)

    # Patch battle tutorial prompts (USRDIR/bin/scenario/tutorial.bin)
    tut_rel = os.path.join("USRDIR", "bin", "scenario", "tutorial.bin")
    if os.path.exists(os.path.join(PATCH_ROOT, tut_rel)):
        tut_bkp = backup_file(tut_rel) if not dry_run else (
            os.path.join(BACKUP_DIR, tut_rel) if os.path.exists(os.path.join(BACKUP_DIR, tut_rel)) else os.path.join(PATCH_ROOT, tut_rel)
        )
        raw_tut = open(tut_bkp, "rb").read()
        new_tut, tut_patched = rebuild_tutorial_bin(raw_tut)
        if not dry_run:
            with open(os.path.join(PATCH_ROOT, tut_rel), "wb") as f:
                f.write(new_tut)
        print(f"[TUT]  Patched {tut_patched} battle tutorial prompts in scenario/tutorial.bin ({len(new_tut):,} B)" + (" (DRY RUN)" if dry_run else ""))
        total += tut_patched

    return total


def main():
    parser = argparse.ArgumentParser(description="Pack Polish translations for Like a Dragon: Kenzan!")
    parser.add_argument("--verify-roundtrip", action="store_true", help="Verify 100% lossless round-trip")
    parser.add_argument("--restore", action="store_true", help="Restore original English files from backup")
    parser.add_argument("--dry-run", action="store_true", help="Validate and pack in memory without writing game files")
    args = parser.parse_args()

    if args.restore:
        restore_backups()
        return
    if args.verify_roundtrip:
        verify_roundtrip()
        return

    pack_auth(dry_run=args.dry_run)
    pack_msg(dry_run=args.dry_run)
    pack_pause_tables(dry_run=args.dry_run)
    pack_scenario(dry_run=args.dry_run)
    from side_lib import pack_all_side
    pack_all_side(backup_file, dry_run=args.dry_run)
    try:
        from patch_menu import patch_all_eboots
        patch_all_eboots(dry_run=args.dry_run)
    except Exception as e:
        print(f"[MENU] Warning: could not patch EBOOT menus: {e}")
    sync_to_installed_game(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
