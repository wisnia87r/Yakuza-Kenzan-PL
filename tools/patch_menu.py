"""
Patch menu strings and Polish VWF font metrics across ALL Kenzan executables:
  - Translation Patch/USRDIR/EBOOT.BIN         (PS3 SELF, +0xA00 header)
  - Translation Patch/USRDIR/EBOOT RPCS3.BIN   (RPCS3 FSELF, +0xA00 header)
  - ../engine/EBOOT_60.elf                     (YakuzaKenzanRecomp 60 FPS ELF, +0x0 header)
  - ../engine/EBOOT_120.elf                    (YakuzaKenzanRecomp 120 FPS ELF, +0x0 header)

Safe & idempotent: always backs up originals into pl_tools/backup/ on first run and reads from backup.
"""

import json
import os
import shutil
import struct
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from paths_config import BACKUP_DIR, GAME_INSTALL_ROOT, PATCH_ROOT, TRANSLATED_DIR
from kenzan_lib import to_game_text
from build_font import HANKAKU_POLISH_GLYPHS, VWF_TABLE_BASES

_PLAIN_ASCII_TABLE = str.maketrans(
    "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ„”’‘–—…",
    "acelnoszzACELNOSZZ\"\"''--.",
)


def to_plain_ascii(text: str) -> str:
    """Czyste ASCII bez remappingu font.par (dla okien systemowych PS3 / Recomp PARAM.SFO)."""
    return text.translate(_PLAIN_ASCII_TABLE)

MENU_JSON = os.path.join(TRANSLATED_DIR, "menu_eboot.json")

# Wskaźniki (offsety SELF) wypisywane w systemowych oknach PS3 / Yakuza-Kenzan-Recomp
# (cellSaveData / PARAM.SFO / cellMsgDialog), które NIE używają czcionki font.par gry!
# Muszą być w czystym ASCII (bez mapowania 'ł'->'=', 'Ł'->'{'), inaczej w menu Zapisu/Wczytywania
# widać "Rozdzia= 1" i "Poziom: {atwy".
SYSTEM_DIALOG_PTRS = {
    # Tytuły rozdziałów zapisywane do PARAM.SFO (Prolog, Rozdział 1..11, Finał)
    0xE1968C, 0xE19690, 0xE19694, 0xE19698, 0xE1969C, 0xE196A0,
    0xE196A4, 0xE196A8, 0xE196AC, 0xE196B0, 0xE196B4, 0xE196B8, 0xE196BC,
    # Poziomy trudności używane w PARAM.SFO (Easy..Legend; menu w grze używa osobnych 0xe198e0..ec!)
    0xE1972C, 0xE19730, 0xE19734, 0xE19738,
    # Szablony opisu zapisu gry (Czas gry / Czas ukończenia / Poziom) i komunikaty systemowe zapisu
    0xE187A4, 0xE187A8, 0xE187AC,
    0xE187C0, 0xE187C4, 0xE187C8,
    0xE17BD4, 0xE17BD8, 0xE17BDC, 0xE17BE0, 0xE17BE4, 0xE17BE8, 0xE17BEC, 0xE17BF0, 0xE17BF4,
    0xB2AEA4, 0xB2AEB8,
}

# Free zero cave in phdr[8] (SELF offsets; raw ELF offsets are -0xA00)
SELF_CAVE_START = 0xEE4000
SELF_CAVE_END = 0xEEA800
CAVE_VA_BASE = 0x00BF0000
SELF_CAVE_BASE = 0xEE2140


def backup_abs(src_abs: str, bkp_rel: str) -> str:
    dst = os.path.join(BACKUP_DIR, bkp_rel)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src_abs, dst)
    return dst


def va_to_foff(va: int, is_raw_elf: bool):
    shift = -0xA00 if is_raw_elf else 0
    if 0x10000000 <= va < 0x1020EB80:
        return (0xBE0A00 + shift) + (va - 0x10000000)
    if 0x00BF0000 <= va < 0x00C00000:
        return (0xEE2140 + shift) + (va - 0x00BF0000)
    return None


def patch_executable(src_abs: str, bkp_rel: str, menu_entries: list, is_raw_elf: bool, dry_run: bool = False):
    if not os.path.exists(src_abs):
        return 0

    shift = -0xA00 if is_raw_elf else 0
    cave_start = SELF_CAVE_START + shift
    cave_end = SELF_CAVE_END + shift
    cave_base = SELF_CAVE_BASE + shift

    # Jeśli aktualizacja launchera Yakuza-Kenzan-Recomp podmieniła EBOOT na świeżą,
    # niezałataną wersję (pusta strefa cave == same zera), odśwież kopię zapasową,
    # aby nigdy nie cofać nowszego silnika do starszego backupu!
    bkp_dst = os.path.join(BACKUP_DIR, bkp_rel)
    if not dry_run:
        with open(src_abs, "rb") as f:
            cur_raw = f.read()
        if len(cur_raw) >= cave_end and all(b == 0 for b in cur_raw[cave_start:cave_end]):
            os.makedirs(os.path.dirname(bkp_dst), exist_ok=True)
            shutil.copy2(src_abs, bkp_dst)
        bkp_path = backup_abs(src_abs, bkp_rel)
    else:
        bkp_path = bkp_dst if os.path.exists(bkp_dst) else src_abs

    with open(bkp_path, "rb") as f:
        eb = bytearray(f.read())

    assert all(b == 0 for b in eb[cave_start:cave_end]), f"{bkp_rel}: expected zero cave at 0x{cave_start:x}"

    # 1. Copy exact VWF kerning metrics from base ASCII letters into the 12 1-byte Polish hankaku slots
    #    across all 4 VWF tables so Polish letters have 100% native proportional spacing (zero gaps!).
    for base in VWF_TABLE_BASES:
        tbase = base + shift
        for ch, code, base_ch, kind in HANKAKU_POLISH_GLYPHS:
            src_off = tbase + (ord(base_ch) - 0x20) * 24
            dst_off = tbase + (code - 0x20) * 24
            vals = list(struct.unpack(">6f", eb[src_off : src_off + 24]))
            # Give 'ł' a tiny bit more right room than 'l' so the diagonal stroke never touches neighbors
            if kind == "slash_l":
                vals = [v - 0.14 if i % 2 == 1 else v for i, v in enumerate(vals)]
            eb[dst_off : dst_off + 24] = struct.pack(">6f", *vals)

    # 2. Relocate menu strings into zero cave and update 32-bit pointers
    cave_pos = cave_start
    str_cache = {}
    patched_ptrs = 0

    for entry in menu_entries:
        pl = entry.get("pl", "").strip()
        if not pl:
            continue
        expected_en = entry["en"]
        raw_self_ptrs = [(int(p, 16) if isinstance(p, str) else int(p)) for p in entry["ptrs"]]
        for self_p in raw_self_ptrs:
            poff = self_p + shift
            orig_va = struct.unpack(">I", eb[poff : poff + 4])[0]
            orig_foff = va_to_foff(orig_va, is_raw_elf=is_raw_elf)
            assert orig_foff is not None, f"{bkp_rel}: ptr@0x{poff:x} -> invalid va 0x{orig_va:x}"
            end = eb.index(b"\x00", orig_foff)
            actual_en = eb[orig_foff:end].decode("cp932", "replace")
            assert actual_en == expected_en, (
                f"{bkp_rel}: ptr@0x{poff:x} expected {expected_en!r}, got {actual_en!r}"
            )

            enc_text = to_plain_ascii(pl) if self_p in SYSTEM_DIALOG_PTRS else to_game_text(pl)
            encoded = enc_text.encode("cp932") + b"\x00"
            if encoded in str_cache:
                new_va = str_cache[encoded]
            else:
                if cave_pos % 4 != 0:
                    cave_pos += 4 - (cave_pos % 4)
                assert cave_pos + len(encoded) <= cave_end, "Out of cave space!"
                eb[cave_pos : cave_pos + len(encoded)] = encoded
                new_va = CAVE_VA_BASE + (cave_pos - cave_base)
                str_cache[encoded] = new_va
                cave_pos += len(encoded)

            struct.pack_into(">I", eb, poff, new_va)
            patched_ptrs += 1

    if not dry_run:
        with open(src_abs, "wb") as f:
            f.write(eb)

    used_bytes = cave_pos - cave_start
    print(f"[MENU] {bkp_rel}: patched {patched_ptrs} ptrs, {len(str_cache)} unique PL strings ({used_bytes}B)" + (" (DRY RUN)" if dry_run else ""))
    return patched_ptrs


def patch_all_eboots(dry_run: bool = False):
    if not os.path.exists(MENU_JSON):
        print(f"[MENU] {MENU_JSON} not found, skipping.")
        return
    with open(MENU_JSON, "r", encoding="utf-8") as f:
        obj = json.load(f)
    entries = list(obj.get("entries", []))

    # Also merge extended EBOOT UI translations (Pause stats, Completion List, Chapters, Letters, Minigames)
    ext_json = os.path.join(TRANSLATED_DIR, "eboot", "eboot_ui.json")
    if os.path.exists(ext_json):
        with open(ext_json, "r", encoding="utf-8") as f:
            ext_obj = json.load(f)
        seen_ptrs = {int(p, 16) if isinstance(p, str) else int(p) for e in entries for p in e.get("ptrs", [])}
        for e in ext_obj.get("entries", []):
            if not e.get("pl", "").strip():
                continue
            new_ptrs = [p for p in e.get("ptrs", []) if (int(p, 16) if isinstance(p, str) else int(p)) not in seen_ptrs]
            if new_ptrs:
                entries.append({"ptrs": new_ptrs, "en": e["en"], "pl": e["pl"]})
                seen_ptrs.update(int(p, 16) if isinstance(p, str) else int(p) for p in new_ptrs)

    # 1. Translation Patch EBOOTs (PS3 / RPCS3 SELF)
    patch_executable(os.path.join(PATCH_ROOT, "USRDIR", "EBOOT.BIN"), os.path.join("USRDIR", "EBOOT.BIN"), entries, is_raw_elf=False, dry_run=dry_run)
    patch_executable(os.path.join(PATCH_ROOT, "USRDIR", "EBOOT RPCS3.BIN"), os.path.join("USRDIR", "EBOOT RPCS3.BIN"), entries, is_raw_elf=False, dry_run=dry_run)

    # 2. YakuzaKenzanRecomp ELFs in ../engine/
    for elf_name in ("EBOOT_60.elf", "EBOOT_120.elf"):
        elf_abs = os.path.join(GAME_INSTALL_ROOT, "engine", elf_name)
        if os.path.exists(elf_abs):
            patch_executable(elf_abs, os.path.join("engine", elf_name), entries, is_raw_elf=True, dry_run=dry_run)


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    patch_all_eboots(dry_run=dry)
