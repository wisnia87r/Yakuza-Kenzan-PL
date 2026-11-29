"""
Lossless parser, extractor, and rebuilder for Kenzan pac_*.bin files inside wdr.par.
Handles BOTH:
  1. Embedded .msg NPC ambient speech bubbles (including subgroups with cond_cnt at +8 and msg_cnt at +9)
  2. Whitelisted 3D floating world object labels inside name_tbl (e.g. 'Letters' -> 'Listy')
"""

import struct
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from kenzan_lib import to_game_ascii, validate_tags, visible_char_len

# Whitelist of safe, player-visible 3D floating hotspot labels in pac_*.bin name_tbl
# (Never touch internal animation/script/event identifiers!)
HOTSPOT_NAME_PL: Dict[str, str] = {
    "Letters":                 "Listy",
    "Turtle Bucket":           "Wiadro żółwi",
    "Turtle Racing Reception": "Wyścigi żółwi",
    "Buy Wooden Sticks":       "Kup patyczki",
    "Buy Wooden Tags":         "Kup żetony",
    "Prize Exchange":          "Wymiana nagród",
    "Easy Table":              "Łatwy stół",
    "Medium Table":            "Średni stół",
    "Hard Table":              "Trudny stół",
    "Old Man":                 "Starzec",
}


@dataclass
class PacMsgEntry:
    group_idx: int
    subgroup_idx: int
    msg_idx: int
    entry_offset: int
    str_len: int
    prop_count: int
    str_offset: int
    prop_offset: int
    text: str


@dataclass
class PacMsgBlob:
    raw: bytes
    root_off: int
    name_tbl_off: int
    name_count: int
    names: List[str]
    entries: List[PacMsgEntry]
    str_pool_start: int


def parse_pac_msg(raw: bytes) -> Optional[PacMsgBlob]:
    """Parse an embedded .msg blob inside pac_*.bin (supports cond_cnt at +8, msg_cnt at +9)."""
    if len(raw) < 0x50:
        return None
    root_off = struct.unpack(">I", raw[0x10:0x14])[0]
    name_tbl_off = struct.unpack(">I", raw[0x3C:0x40])[0]
    name_count = struct.unpack(">H", raw[0x40:0x42])[0]
    if root_off < 0x44 or root_off + 6 > len(raw) or name_tbl_off > len(raw):
        return None
    if name_tbl_off + name_count * 4 > len(raw):
        return None

    names: List[str] = []
    for i in range(name_count):
        ptr = struct.unpack(">I", raw[name_tbl_off + i * 4 : name_tbl_off + (i + 1) * 4])[0]
        if ptr >= len(raw):
            return None
        end = raw.find(b"\x00", ptr)
        if end < 0:
            return None
        names.append(raw[ptr:end].decode("cp932", "replace"))

    grp_off, grp_cnt = struct.unpack(">IH", raw[root_off : root_off + 6])
    if grp_off + grp_cnt * 12 > len(raw):
        return None

    entries: List[PacMsgEntry] = []
    min_str_off = name_tbl_off
    for g in range(grp_cnt):
        g_id, g_flg, sg_cnt, sg_off = struct.unpack(">HIHI", raw[grp_off + g * 12 : grp_off + (g + 1) * 12])
        if sg_off + sg_cnt * 16 > len(raw):
            return None
        for s in range(sg_cnt):
            so = sg_off + s * 16
            cond_off, msg_off, cond_cnt, msg_cnt = struct.unpack(">IIBB", raw[so : so + 10])
            if msg_off + msg_cnt * 12 > len(raw):
                return None
            for m in range(msg_cnt):
                mo = msg_off + m * 12
                str_len, prop_cnt, pad_b, str_off, prop_off = struct.unpack(">HBBII", raw[mo : mo + 12])
                if str_off + str_len > len(raw):
                    return None
                if prop_off + prop_cnt * 16 > len(raw):
                    return None
                if str_off < min_str_off:
                    min_str_off = str_off
                txt = raw[str_off : str_off + str_len].decode("cp932", "replace")
                entries.append(PacMsgEntry(
                    group_idx=g, subgroup_idx=s, msg_idx=m,
                    entry_offset=mo, str_len=str_len, prop_count=prop_cnt,
                    str_offset=str_off, prop_offset=prop_off, text=txt,
                ))

    return PacMsgBlob(
        raw=raw, root_off=root_off, name_tbl_off=name_tbl_off,
        name_count=name_count, names=names, entries=entries,
        str_pool_start=min_str_off,
    )


def rebuild_pac_msg(
    raw: bytes,
    msg_translations: Dict[Tuple[int, int, int], str],
    name_translations: Optional[Dict[str, str]] = None,
) -> Tuple[bytes, List[str]]:
    """Rebuild an embedded pac .msg blob losslessly (dialogue strings + optional hotspot names)."""
    pm = parse_pac_msg(raw)
    if pm is None:
        return raw, []
    warnings: List[str] = []

    msg_new_texts: Dict[Tuple[int, int, int], str] = {}
    for ent in pm.entries:
        key = (ent.group_idx, ent.subgroup_idx, ent.msg_idx)
        if key in msg_translations:
            new_txt = to_game_ascii(msg_translations[key])
            if new_txt != ent.text:
                warnings.extend(validate_tags(ent.text, new_txt))
                msg_new_texts[key] = new_txt

    name_changed = False
    new_names = list(pm.names)
    if name_translations:
        for i, nm in enumerate(pm.names):
            if nm in name_translations:
                pl_nm = to_game_ascii(name_translations[nm])
                if pl_nm != nm:
                    new_names[i] = pl_nm
                    name_changed = True

    if not msg_new_texts and not name_changed:
        return raw, warnings

    prefix = bytearray(raw[: pm.str_pool_start])

    # Rebuild dialogue string pool ONLY if msg_new_texts has changes; otherwise keep raw pool untouched!
    if msg_new_texts:
        off_to_keys: Dict[int, List[Tuple[int, int, int]]] = {}
        for ent in pm.entries:
            off_to_keys.setdefault(ent.str_offset, []).append((ent.group_idx, ent.subgroup_idx, ent.msg_idx))

        new_pool = bytearray()
        key_to_new_off: Dict[Tuple[int, int, int], Tuple[int, int]] = {}
        for orig_off in sorted(off_to_keys.keys()):
            seen_texts: Dict[str, int] = {}
            for k in off_to_keys[orig_off]:
                if k in msg_new_texts:
                    txt = msg_new_texts[k]
                    enc = txt.encode("cp932")
                else:
                    end = raw.index(b"\x00", orig_off)
                    enc = raw[orig_off:end]
                    txt = enc.decode("cp932", "replace")
                if txt in seen_texts:
                    new_off = seen_texts[txt]
                else:
                    new_off = pm.str_pool_start + len(new_pool)
                    new_pool.extend(enc + b"\x00")
                    seen_texts[txt] = new_off
                key_to_new_off[k] = (new_off, len(enc))

        new_name_tbl_off = pm.str_pool_start + len(new_pool)
        rem = new_name_tbl_off % 4
        if rem != 0:
            pad = 4 - rem
            new_pool.extend(b"\x00" * pad)
            new_name_tbl_off += pad

        # Update message entry headers + property ppos
        for ent in pm.entries:
            k = (ent.group_idx, ent.subgroup_idx, ent.msg_idx)
            new_off, new_byte_len = key_to_new_off[k]
            struct.pack_into(">H", prefix, ent.entry_offset, new_byte_len)
            struct.pack_into(">I", prefix, ent.entry_offset + 4, new_off)
            if k in msg_new_texts:
                old_vl = visible_char_len(ent.text)
                new_vl = visible_char_len(msg_new_texts[k])
                for p in range(ent.prop_count):
                    po = ent.prop_offset + p * 16
                    pt, pst = prefix[po], prefix[po + 1]
                    old_ppos = struct.unpack(">H", prefix[po + 6 : po + 8])[0]
                    if (pt, pst) == (0x01, 0x00):
                        new_ppos = new_vl
                    elif (pt, pst) == (0x01, 0x0F):
                        if old_vl > 0 and old_ppos == old_vl:
                            new_ppos = new_vl
                        else:
                            continue
                    elif old_ppos == 0:
                        new_ppos = 0
                    elif old_vl > 0 and old_ppos >= old_vl:
                        new_ppos = new_vl
                    elif old_vl > 0 and new_vl > 0:
                        new_ppos = max(1, min(new_vl, round(old_ppos * new_vl / old_vl)))
                    else:
                        new_ppos = new_vl
                    struct.pack_into(">H", prefix, po + 6, new_ppos)
    else:
        new_pool = bytearray(raw[pm.str_pool_start : pm.name_tbl_off])
        new_name_tbl_off = pm.name_tbl_off

    struct.pack_into(">I", prefix, 0x3C, new_name_tbl_off)

    # Rebuild name_tbl section
    if name_changed:
        ptr_tbl_size = pm.name_count * 4
        name_ptrs = bytearray(ptr_tbl_size)
        name_strs = bytearray()
        for i, nm in enumerate(new_names):
            enc = nm.encode("cp932")
            ptr = new_name_tbl_off + ptr_tbl_size + len(name_strs)
            struct.pack_into(">I", name_ptrs, i * 4, ptr)
            name_strs.extend(enc + b"\x00")
        name_section = bytes(name_ptrs) + bytes(name_strs)
    else:
        delta = new_name_tbl_off - pm.name_tbl_off
        ns = bytearray(raw[pm.name_tbl_off:])
        for i in range(pm.name_count):
            old_ptr = struct.unpack(">I", ns[i * 4 : (i + 1) * 4])[0]
            struct.pack_into(">I", ns, i * 4, old_ptr + delta)
        name_section = bytes(ns)

    out = bytes(prefix) + bytes(new_pool) + name_section
    # Pad to 4-byte boundary just like original .msg blobs
    rem = len(out) % 4
    if rem:
        out += b"\x00" * (4 - rem)
    return out, warnings


def _align16(v: int) -> int:
    return (v + 15) & ~15


def extract_pac_strings(raw_pac: bytes) -> List[dict]:
    """Extract all translatable ambient NPC speech bubbles from one pac_*.bin file."""
    if len(raw_pac) < 4:
        return []
    cnt = struct.unpack(">I", raw_pac[:4])[0]
    if 4 + cnt * 20 > len(raw_pac):
        return []
    # Skip pac_encount.bin if it has an appended non-header data section after max_end
    max_end = 4 + cnt * 20
    for i in range(cnt):
        a, b, s1, s2, o1, o2 = struct.unpack(">HHIIII", raw_pac[4 + i * 20 : 24 + i * 20])
        max_end = max(max_end, o1 + s1, o2 + s2)
    if _align16(max_end) != len(raw_pac) and max_end != len(raw_pac):
        return []

    rows = []
    for i in range(cnt):
        a, b, s1, s2, o1, o2 = struct.unpack(">HHIIII", raw_pac[4 + i * 20 : 24 + i * 20])
        blob1 = raw_pac[o1 : o1 + s1]
        pm = parse_pac_msg(blob1)
        if pm is None:
            continue
        for ent in pm.entries:
            if ent.text.strip():
                rows.append({
                    "entry_idx": i,
                    "group": ent.group_idx,
                    "subgroup": ent.subgroup_idx,
                    "msg": ent.msg_idx,
                    "en": ent.text,
                    "pl": "",
                })
    return rows


def rebuild_pac_file(
    raw_pac: bytes,
    translations_by_entry: Dict[int, Dict[Tuple[int, int, int], str]],
    translate_hotspots: bool = True,
) -> Tuple[bytes, int, int, List[str]]:
    """Rebuild one pac_*.bin file with updated embedded .msg blobs and 3D hotspot labels.
    Returns (new_bytes, msgs_patched, hotspots_patched, warnings)."""
    cnt = struct.unpack(">I", raw_pac[:4])[0]
    if 4 + cnt * 20 > len(raw_pac):
        return raw_pac, 0, 0, []

    max_end = 4 + cnt * 20
    records = []
    for i in range(cnt):
        a, b, s1, s2, o1, o2 = struct.unpack(">HHIIII", raw_pac[4 + i * 20 : 24 + i * 20])
        max_end = max(max_end, o1 + s1, o2 + s2)
        records.append((a, b, s1, s2, o1, o2))

    # Safety guard: only rebuild standard pac_*.bin without unexpected extra tail
    if _align16(max_end) != len(raw_pac) and max_end != len(raw_pac):
        return raw_pac, 0, 0, []

    new_blobs: List[Tuple[int, int, bytes, bytes]] = []
    changed = False
    msgs_patched = 0
    hotspots_patched = 0
    all_warnings: List[str] = []

    for i, (a, b, s1, s2, o1, o2) in enumerate(records):
        b1 = raw_pac[o1 : o1 + s1]
        b2 = raw_pac[o2 : o2 + s2]
        tmap = translations_by_entry.get(i, {})
        pm = parse_pac_msg(b1)
        has_hotspot = bool(translate_hotspots and pm and any(nm in HOTSPOT_NAME_PL for nm in pm.names))

        if tmap or has_hotspot:
            nb1, warns = rebuild_pac_msg(b1, tmap, HOTSPOT_NAME_PL if translate_hotspots else None)
            all_warnings.extend(warns)
            if nb1 != b1:
                changed = True
                if tmap:
                    msgs_patched += len(tmap)
                if has_hotspot:
                    hotspots_patched += sum(1 for nm in pm.names if nm in HOTSPOT_NAME_PL)
            b1 = nb1
        new_blobs.append((a, b, b1, b2))

    if not changed:
        return raw_pac, 0, 0, all_warnings

    # Repack header + 16-byte aligned (blob1, blob2) chunks
    header_size = _align16(4 + cnt * 20)
    # Preserve exact original start offset of entry 0 if larger than header_size
    first_off = min(records[0][4], records[0][5]) if records else header_size
    cur_off = max(header_size, first_off)

    header = bytearray(cur_off)
    struct.pack_into(">I", header, 0, cnt)
    body = bytearray()

    for i, (a, b, b1, b2) in enumerate(new_blobs):
        o1 = cur_off
        s1 = len(b1)
        body.extend(b1)
        pad1 = _align16(s1) - s1
        if pad1:
            body.extend(b"\x00" * pad1)
        cur_off += s1 + pad1

        o2 = cur_off
        s2 = len(b2)
        body.extend(b2)
        pad2 = _align16(s2) - s2
        if pad2:
            body.extend(b"\x00" * pad2)
        cur_off += s2 + pad2

        struct.pack_into(">HHIIII", header, 4 + i * 20, a, b, s1, s2, o1, o2)

    return bytes(header) + bytes(body), msgs_patched, hotspots_patched, all_warnings
