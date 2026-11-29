"""
Core binary parsers and builders for Like a Dragon: Kenzan! (PS3 / Recomp)
Handles PARC archives, Auth.bin cutscene subtitles, and .msg dialogue files.
"""

import re
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Text normalization & validation
# ---------------------------------------------------------------------------

# Everyday Polish diacritics (all 9 lowercase + Ł Ś Ż) mapped to 12 zero-collision
# 1-byte ASCII slots in hankaku.dds so Kenzan renders them with 100% native proportional
# VWF kerning, exact matching baseline, and identical font style (zero gaps!).
PL_HANKAKU_SLOTS = {
    "ą": "#",  # 0x23
    "ć": "$",  # 0x24
    "ę": ";",  # 0x3B
    "ł": "=",  # 0x3D
    "ń": "@",  # 0x40
    "ó": "\\", # 0x5C
    "ś": "_",  # 0x5F
    "ź": "[",  # 0x5B
    "ż": "]",  # 0x5D
    "Ł": "{",  # 0x7B
    "Ś": "|",  # 0x7C
    "Ż": "}",  # 0x7D
}

# Rare uppercase Polish diacritics (Ą Ć Ę Ń Ó Ź) mapped to unused 2-byte Shift-JIS slots
# in zenkaku8384.dds so all 18 Polish diacritics are supported with zero ASCII collisions.
PL_ZENKAKU_SJIS = {
    "Ą": b"\x83\xc9",
    "Ć": b"\x83\xca",
    "Ę": b"\x83\xcb",
    "Ń": b"\x83\xcd",
    "Ó": b"\x83\xce",
    "Ź": b"\x83\xd0",
}

# Map literal punctuation that would collide with PL_HANKAKU_SLOTS into safe equivalents
# BEFORE replacing Polish letters (keeps all <Color:...>, <Sign:...>, %s/%d tags untouched!).
COLLIDING_ASCII_SAFE = str.maketrans({
    "#": "＃", "$": "＄", ";": ",", "=": "＝", "@": "＠", "\\": "/",
    "_": "-", "[": "(", "]": ")", "{": "(", "|": "/", "}": ")",
})

PL_TO_CP932_SLOT = dict(PL_HANKAKU_SLOTS)
PL_TO_CP932_SLOT.update({ch: raw.decode("cp932") for ch, raw in PL_ZENKAKU_SJIS.items()})
CP932_SLOT_TO_PL = {v: k for k, v in PL_TO_CP932_SLOT.items()}

PUNCT_NORMALIZE = str.maketrans({
    "—": "^", "–": "-", "…": "...",
    "„": '"', "”": '"', "“": '"', "’": "'", "‘": "'", "«": '"', "»": '"',
    "\u00a0": " ",
})

PL_TO_SLOT_TRANS = str.maketrans(PL_TO_CP932_SLOT)
SLOT_TO_PL_TRANS = str.maketrans(CP932_SLOT_TO_PL)

COLOR_TAG_RE = re.compile(r"<Color:[^>]+>")
SIGN_TAG_RE = re.compile(r"<Sign:[^>]+>")
PRINTF_RE = re.compile(r"%[0-9.\-+]*[sdifuxX]")


def to_game_text(text: str) -> str:
    """Normalize punctuation and map Polish diacritics into Kenzan 1-byte hankaku VWF slots
    (ą..ż, Ł, Ś, Ż) + 2-byte zenkaku slots (Ą, Ć, Ę, Ń, Ó, Ź).
    Preserves valid cp932 game symbols (両, 文, ♪, ⑮, 萬, full-width space) and tags."""
    out = text.translate(PUNCT_NORMALIZE).translate(COLLIDING_ASCII_SAFE).translate(PL_TO_SLOT_TRANS)
    cleaned = []
    for ch in out:
        try:
            ch.encode("cp932")
            cleaned.append(ch)
        except UnicodeEncodeError:
            cleaned.append("?")
    return "".join(cleaned)


def to_game_ascii(text: str) -> str:
    """Backward-compatible alias that now encodes Polish diacritics into custom font slots."""
    return to_game_text(text)


def decode_game_bytes(raw: bytes) -> str:
    """Decode CP932 game bytes, translating custom Polish slots (0xA1..0xB2) back to ą..Ż."""
    return raw.decode("cp932", "replace").translate(SLOT_TO_PL_TRANS)


def visible_char_len(text: str) -> int:
    """Compute visible character count matching Kenzan's .msg property ppos logic:
    <Color:...> = 0 chars, <Sign:...> = 1 char, \\r = 0 chars, other cp932 chars = 1 char."""
    s = COLOR_TAG_RE.sub("", text)
    s = SIGN_TAG_RE.sub("X", s)
    s = s.replace("\r", "")
    return len(s)


def validate_tags(orig: str, trans: str) -> List[str]:
    """Check that critical formatting tags (<Color:...>, <Sign:...>, %s/%d) are preserved."""
    warnings = []
    orig_colors = COLOR_TAG_RE.findall(orig)
    trans_colors = COLOR_TAG_RE.findall(trans)
    if orig_colors != trans_colors:
        warnings.append(f"Color tags mismatch: orig={orig_colors} vs trans={trans_colors}")
    orig_signs = SIGN_TAG_RE.findall(orig)
    trans_signs = SIGN_TAG_RE.findall(trans)
    if orig_signs != trans_signs:
        warnings.append(f"Sign tags mismatch: orig={orig_signs} vs trans={trans_signs}")
    orig_fmt = PRINTF_RE.findall(orig)
    trans_fmt = PRINTF_RE.findall(trans)
    if orig_fmt != trans_fmt:
        warnings.append(f"Format specifiers mismatch: orig={orig_fmt} vs trans={trans_fmt}")
    return warnings


# ---------------------------------------------------------------------------
# PARC Archive Parser & Builder (Big-Endian v2.01 / 0x00010001)
# ---------------------------------------------------------------------------

@dataclass
class ParcFileEntry:
    name: str
    raw_name: bytes
    comp_flag: int
    dec_size: int
    comp_size: int
    base_offset: int
    attrs: int
    ext_offset: int
    timestamp: int
    data: bytes


@dataclass
class ParcArchive:
    plat: int
    endian: int
    ext_size: int
    relocated: int
    version: int
    folder_names: List[bytes]      # raw 64-byte slots
    folder_entries: List[bytes]    # raw 32-byte folder structs
    files: List[ParcFileEntry]
    alignment: int = 0x800


def parse_parc(raw: bytes) -> ParcArchive:
    if len(raw) < 32 or raw[:4] != b"PARC":
        raise ValueError("Not a valid PARC archive")
    (magic, plat, endian, ext_sz, reloc, ver, total_sz,
     fld_cnt, fld_off, file_cnt, file_off) = struct.unpack(">4sBBBBIIIIII", raw[:32])

    folder_names = [raw[32 + i * 64 : 32 + (i + 1) * 64] for i in range(fld_cnt)]
    file_raw_names = [raw[32 + (fld_cnt + i) * 64 : 32 + (fld_cnt + i + 1) * 64] for i in range(file_cnt)]
    folder_entries = [raw[fld_off + i * 32 : fld_off + (i + 1) * 32] for i in range(fld_cnt)]

    files: List[ParcFileEntry] = []
    for i in range(file_cnt):
        off = file_off + i * 32
        comp_flag, dec_sz, comp_sz, base_off, attrs, ext_off, ts = struct.unpack(">IIIIIIQ", raw[off : off + 32])
        name = file_raw_names[i].split(b"\x00", 1)[0].decode("cp932", "replace")
        # Preserve exact payload bytes (comp_sz if compressed or uncompressed)
        payload = raw[base_off : base_off + comp_sz]
        files.append(ParcFileEntry(
            name=name,
            raw_name=file_raw_names[i],
            comp_flag=comp_flag,
            dec_size=dec_sz,
            comp_size=comp_sz,
            base_offset=base_off,
            attrs=attrs,
            ext_offset=ext_off,
            timestamp=ts,
            data=payload,
        ))

    # Detect alignment from first file offset (standard PS3 sector alignment = 0x800)
    align = 0x800
    if files and files[0].base_offset > 0:
        if files[0].base_offset % 0x800 == 0:
            align = 0x800
        elif files[0].base_offset % 0x40 == 0:
            align = 0x40
        else:
            align = 1

    return ParcArchive(
        plat=plat, endian=endian, ext_size=ext_sz, relocated=reloc,
        version=ver, folder_names=folder_names, folder_entries=folder_entries,
        files=files, alignment=align,
    )


def _align_up(val: int, align: int) -> int:
    if align <= 1:
        return val
    rem = val % align
    return val if rem == 0 else val + (align - rem)


def build_parc(arc: ParcArchive) -> bytes:
    fld_cnt = len(arc.folder_names)
    file_cnt = len(arc.files)
    fld_off = 32 + (fld_cnt + file_cnt) * 64
    file_off = fld_off + fld_cnt * 32
    header_end = file_off + file_cnt * 32

    align = arc.alignment
    cur_off = _align_up(header_end, align)

    file_table = bytearray()
    data_chunks: List[Tuple[int, bytes]] = []

    for fe in arc.files:
        payload = fe.data
        comp_sz = len(payload)
        dec_sz = comp_sz if fe.comp_flag == 0 else fe.dec_size
        base_off = cur_off
        data_chunks.append((base_off, payload))
        cur_off = _align_up(base_off + comp_sz, align)
        file_table.extend(struct.pack(
            ">IIIIIIQ",
            fe.comp_flag, dec_sz, comp_sz, base_off,
            fe.attrs, fe.ext_offset, fe.timestamp,
        ))

    # Header size (0x0C) is raw_end (end of last file payload); disk size is padded to alignment (0x800).
    if data_chunks:
        last_off, last_data = data_chunks[-1]
        raw_end = last_off + len(last_data)
    else:
        raw_end = header_end

    disk_size = _align_up(raw_end, align)
    out = bytearray(disk_size)
    out[0:32] = struct.pack(
        ">4sBBBBIIIIII",
        b"PARC", arc.plat, arc.endian, arc.ext_size, arc.relocated,
        arc.version, raw_end, fld_cnt, fld_off, file_cnt, file_off,
    )
    pos = 32
    for fn in arc.folder_names:
        out[pos : pos + 64] = fn
        pos += 64
    for fe in arc.files:
        out[pos : pos + 64] = fe.raw_name
        pos += 64
    for fdir in arc.folder_entries:
        out[pos : pos + 32] = fdir
        pos += 32
    out[file_off : file_off + len(file_table)] = file_table

    for base_off, payload in data_chunks:
        out[base_off : base_off + len(payload)] = payload

    return bytes(out)


def replace_parc_file_in_place(raw_parc: bytes, target_name: str, new_data: bytes) -> bytes:
    """Rebuild a PARC archive with one file's payload replaced (uncompressed)."""
    arc = parse_parc(raw_parc)
    found = False
    for fe in arc.files:
        if fe.name.lower() == target_name.lower():
            fe.data = new_data
            fe.comp_flag = 0
            fe.dec_size = len(new_data)
            fe.comp_size = len(new_data)
            found = True
            break
    if not found:
        raise KeyError(f"File {target_name!r} not found in PARC archive")
    return build_parc(arc)


# ---------------------------------------------------------------------------
# Auth.bin Cutscene Subtitle Parser & Patcher
# ---------------------------------------------------------------------------

@dataclass
class AuthSubtitleEntry:
    track_offset: int
    index: int
    start_frame: int
    end_frame: int
    text: str


@dataclass
class AuthSubtitleTrack:
    header_offset: int
    count: int
    is_japanese: bool
    entries: List[AuthSubtitleEntry]


def parse_auth_subtitles(abin: bytes) -> List[AuthSubtitleTrack]:
    """Find all element type 0x14 subtitle tracks inside Auth.bin."""
    tracks: List[AuthSubtitleTrack] = []
    pos = 0
    while pos <= len(abin) - 16:
        idx = abin.find(b"\x00\x00\x00\x14", pos)
        if idx == -1:
            break
        if idx % 4 == 0 and idx + 16 <= len(abin):
            etype, psize, cnt, zero = struct.unpack(">IIII", abin[idx : idx + 16])
            if 0 < cnt < 5000 and psize == cnt * 0x110 and zero == 0 and idx + 16 + psize <= len(abin):
                e0 = abin[idx + 16 : idx + 16 + 0x110]
                s_fr, e_fr, z1, z2 = struct.unpack("<IIII", e0[:16])
                if e_fr >= s_fr and z1 == 0 and z2 == 0:
                    entries: List[AuthSubtitleEntry] = []
                    nonempty_raw = []
                    for j in range(cnt):
                        eo = idx + 16 + j * 0x110
                        sf, ef = struct.unpack("<II", abin[eo : eo + 8])
                        raw_txt = abin[eo + 16 : eo + 0x110].split(b"\x00", 1)[0]
                        if raw_txt:
                            nonempty_raw.append(raw_txt)
                        entries.append(AuthSubtitleEntry(
                            track_offset=idx,
                            index=j,
                            start_frame=sf,
                            end_frame=ef,
                            text=raw_txt.decode("cp932", "replace"),
                        ))
                    jp_line_cnt = 0
                    for r in nonempty_raw:
                        dec = decode_game_bytes(r)
                        jp_chars = sum(1 for ch in dec if 0x3040 <= ord(ch) <= 0x9FFF)
                        lat_chars = sum(1 for ch in dec if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))
                        if jp_chars > lat_chars:
                            jp_line_cnt += 1
                    is_jp = (jp_line_cnt > len(nonempty_raw) * 0.5) if nonempty_raw else False
                    tracks.append(AuthSubtitleTrack(
                        header_offset=idx,
                        count=cnt,
                        is_japanese=is_jp,
                        entries=entries,
                    ))
                    pos = idx + 16 + psize
                    continue
        pos = idx + 4
    return tracks


def patch_auth_bin(abin: bytes, translations: Dict[Tuple[int, int], str]) -> Tuple[bytes, List[str]]:
    """Patch subtitle entries in-place inside Auth.bin (256-byte null-padded buffers).
    translations maps (track_header_offset, entry_index) -> Polish text.
    Returns (patched_bytes, warnings)."""
    out = bytearray(abin)
    warnings: List[str] = []
    for (track_off, idx), new_text in translations.items():
        eo = track_off + 16 + idx * 0x110
        orig_raw = out[eo + 16 : eo + 0x110].split(b"\x00", 1)[0]
        orig_text = orig_raw.decode("cp932", "replace")
        if orig_text.startswith("<pic>"):
            continue
        cleaned = to_game_ascii(new_text)
        encoded = cleaned.encode("cp932")
        if len(encoded) > 255:
            warnings.append(
                f"Auth.bin @0x{track_off:x}[{idx}] exceeds 255 bytes ({len(encoded)}B), truncating!"
            )
            encoded = encoded[:255]
        # Write null-padded 256-byte buffer
        buf = encoded + b"\x00" * (256 - len(encoded))
        out[eo + 16 : eo + 0x110] = buf
    return bytes(out), warnings


# ---------------------------------------------------------------------------
# .msg Dialogue File Parser & Lossless Builder
# ---------------------------------------------------------------------------

# Property (type, subtype) pairs confirmed to use offset+4 (ppos) as a visible char index
CHAR_POS_PROP_TYPES = {
    (0x01, 0x00),  # End of message
    (0x01, 0x01),
    (0x01, 0x02),
    (0x01, 0x03),
    (0x01, 0x04),
    (0x02, 0x01),  # Text pause at punctuation / end
    (0x02, 0x02),
    (0x02, 0x07),
    (0x02, 0x08),
    (0x02, 0x0e),
    (0x03, 0x02),
    (0x03, 0x09),
    (0x03, 0x0d),
    (0x03, 0x0e),
    (0x03, 0x23),
}


@dataclass
class MsgEntry:
    group_idx: int
    subgroup_idx: int
    msg_idx: int
    entry_offset: int
    str_len: int
    prop_count: int
    pad_byte: int
    str_offset: int
    prop_offset: int
    text: str
    speaker: str = ""


@dataclass
class MsgFile:
    raw: bytes
    name_tbl_off: int
    name_count: int
    names: List[str]
    entries: List[MsgEntry]
    str_pool_start: int


def parse_msg(raw: bytes) -> MsgFile:
    root_off = struct.unpack(">I", raw[0x10:0x14])[0]
    name_tbl_off = struct.unpack(">I", raw[0x3C:0x40])[0]
    name_count = struct.unpack(">H", raw[0x40:0x42])[0]

    # Parse name string table (speaker names & animation IDs)
    names: List[str] = []
    for i in range(name_count):
        ptr = struct.unpack(">I", raw[name_tbl_off + i * 4 : name_tbl_off + (i + 1) * 4])[0]
        end = raw.index(b"\x00", ptr)
        names.append(raw[ptr:end].decode("cp932", "replace"))

    grp_off, grp_cnt = struct.unpack(">IH", raw[root_off : root_off + 6])
    entries: List[MsgEntry] = []
    min_str_off = name_tbl_off

    for g in range(grp_cnt):
        g_id, g_flg, sg_cnt, sg_off = struct.unpack(">HIHI", raw[grp_off + g * 12 : grp_off + (g + 1) * 12])
        for s in range(sg_cnt):
            title_off, msg_off, msg_cnt = struct.unpack(">IIH", raw[sg_off + s * 16 : sg_off + s * 16 + 10])
            if 0 < title_off < min_str_off:
                min_str_off = title_off
            for m in range(msg_cnt):
                mo = msg_off + m * 12
                str_len, prop_cnt, pad_b, str_off, prop_off = struct.unpack(">HBBII", raw[mo : mo + 12])
                if str_off < min_str_off:
                    min_str_off = str_off
                txt = raw[str_off : str_off + str_len].decode("cp932", "replace")

                # Exact speaker identification from (02, 0b) property (+8..+10 = uint16 index into mf.names!)
                speaker = ""
                for p in range(prop_cnt):
                    po = prop_off + p * 16
                    pt, pst = raw[po], raw[po + 1]
                    if (pt, pst) == (0x02, 0x0B):
                        sidx = struct.unpack(">H", raw[po + 8 : po + 10])[0]
                        if sidx < len(names):
                            speaker = names[sidx]
                        break
                entries.append(MsgEntry(
                    group_idx=g,
                    subgroup_idx=s,
                    msg_idx=m,
                    entry_offset=mo,
                    str_len=str_len,
                    prop_count=prop_cnt,
                    pad_byte=pad_b,
                    str_offset=str_off,
                    prop_offset=prop_off,
                    text=txt,
                    speaker=speaker,
                ))

    return MsgFile(
        raw=raw,
        name_tbl_off=name_tbl_off,
        name_count=name_count,
        names=names,
        entries=entries,
        str_pool_start=min_str_off,
    )


def rebuild_msg(
    raw: bytes,
    translations: Dict[Tuple[int, int, int], str],
    name_translations: Optional[Dict[str, str]] = None,
) -> Tuple[bytes, List[str]]:
    """Rebuild a .msg file with updated dialogue strings (and optional whitelisted speaker/title names).
    translations maps (group_idx, subgroup_idx, msg_idx) -> new text string.
    If nothing changes, output is 100% byte-for-byte identical!"""
    mf = parse_msg(raw)
    warnings: List[str] = []

    # Fast-path check: are any strings or names actually changed?
    changes: Dict[int, str] = {}  # old_str_offset -> new_text (cleaned)
    msg_new_texts: Dict[Tuple[int, int, int], str] = {}
    for ent in mf.entries:
        key = (ent.group_idx, ent.subgroup_idx, ent.msg_idx)
        if key in translations:
            new_txt = to_game_ascii(translations[key])
            if new_txt != ent.text:
                warnings.extend(validate_tags(ent.text, new_txt))
                msg_new_texts[key] = new_txt

    name_changed = False
    new_names = list(mf.names)
    if name_translations:
        for i, nm in enumerate(mf.names):
            if nm in name_translations:
                pl_nm = to_game_ascii(name_translations[nm])
                if pl_nm != nm:
                    new_names[i] = pl_nm
                    name_changed = True

    if not msg_new_texts and not name_changed:
        return raw, warnings

    # Prefix before dialogue string pool (header + extra table + groups + subgroups + msgs + props)
    prefix = bytearray(raw[:mf.str_pool_start])

    # Collect all unique original string offsets inside [str_pool_start, name_tbl_off)
    # preserving their exact original order in the pool!
    # Wait: what if two messages share the SAME str_offset, and only one is translated or both are?
    # Better: assign each message entry its own slot if its text changed, while preserving
    # shared offsets for subgroup title_off!
    # Map: list of (old_str_off, raw_bytes_with_null) in original pool order,
    # plus handle per-entry replacement cleanly!

    # First, map every original string offset in the pool to its original bytes
    orig_pool = raw[mf.str_pool_start : mf.name_tbl_off]
    # Walk every referenced str_offset (from both messages and subgroup titles)
    root_off = struct.unpack(">I", raw[0x10:0x14])[0]
    grp_off, grp_cnt = struct.unpack(">IH", raw[root_off : root_off + 6])

    # Check if any two messages with DIFFERENT keys share the same str_offset
    off_to_keys: Dict[int, List[Tuple[int, int, int]]] = {}
    for ent in mf.entries:
        off_to_keys.setdefault(ent.str_offset, []).append((ent.group_idx, ent.subgroup_idx, ent.msg_idx))

    # Build new string pool!
    # Every unique original str_offset keeps a representative new offset (for subgroup title_off),
    # and if two messages sharing an offset got different translations, the second gets appended cleanly.
    new_pool = bytearray()
    old_off_to_new_off: Dict[int, int] = {}
    key_to_new_off: Dict[Tuple[int, int, int], Tuple[int, int]] = {}  # key -> (new_off, new_byte_len)

    # Ensure the empty string at str_pool_start (if present) stays at str_pool_start
    all_orig_offs = sorted(set(off_to_keys.keys()))
    # Also include any subgroup title_off not in msg str_offs (just in case, e.g. empty string)
    for g in range(grp_cnt):
        _, _, sg_cnt, sg_off = struct.unpack(">HIHI", raw[grp_off + g * 12 : grp_off + (g + 1) * 12])
        for s in range(sg_cnt):
            title_off = struct.unpack(">I", raw[sg_off + s * 16 : sg_off + s * 16 + 4])[0]
            if title_off >= mf.str_pool_start and title_off not in off_to_keys:
                all_orig_offs.append(title_off)
    all_orig_offs = sorted(set(all_orig_offs))

    for orig_off in all_orig_offs:
        keys = off_to_keys.get(orig_off, [])
        if not keys:
            # Pure title_off (always empty string in Kenzan)
            end = raw.index(b"\x00", orig_off)
            raw_b = raw[orig_off:end]
            new_off = mf.str_pool_start + len(new_pool)
            new_pool.extend(raw_b + b"\x00")
            old_off_to_new_off[orig_off] = new_off
            continue

        # Check distinct texts among keys sharing orig_off
        seen_texts: Dict[str, int] = {}
        for k in keys:
            # Find original entry
            if k in msg_new_texts:
                txt = msg_new_texts[k]
                enc = txt.encode("cp932")
            else:
                # Preserve exact original bytes!
                end = raw.index(b"\x00", orig_off)
                enc = raw[orig_off:end]
                txt = enc.decode("cp932", "replace")

            if txt in seen_texts:
                new_off = seen_texts[txt]
            else:
                new_off = mf.str_pool_start + len(new_pool)
                new_pool.extend(enc + b"\x00")
                seen_texts[txt] = new_off
                if orig_off not in old_off_to_new_off:
                    old_off_to_new_off[orig_off] = new_off
            key_to_new_off[k] = (new_off, len(enc))

    # Align new_pool end to 4 bytes (name_tbl_off must be 4-byte aligned!)
    new_name_tbl_off = mf.str_pool_start + len(new_pool)
    rem = new_name_tbl_off % 4
    if rem != 0:
        pad = 4 - rem
        new_pool.extend(b"\x00" * pad)
        new_name_tbl_off += pad

    # Update subgroup title_off pointers in prefix
    for g in range(grp_cnt):
        _, _, sg_cnt, sg_off = struct.unpack(">HIHI", prefix[grp_off + g * 12 : grp_off + (g + 1) * 12])
        for s in range(sg_cnt):
            so = sg_off + s * 16
            title_off = struct.unpack(">I", prefix[so : so + 4])[0]
            if title_off in old_off_to_new_off:
                struct.pack_into(">I", prefix, so, old_off_to_new_off[title_off])

    # Update message entries (str_len, str_off) and property ppos values in prefix
    for ent in mf.entries:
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
                # Every 16-byte .msg property stores its trigger char index as uint16 at +6..+8
                # (while +4..+6 holds an independent uint16 flag/param, e.g. 0x0001 on 01:0E choice trigger!).
                old_ppos = struct.unpack(">H", prefix[po + 6 : po + 8])[0]
                if (pt, pst) == (0x01, 0x00):
                    new_ppos = new_vl
                elif (pt, pst) == (0x01, 0x0F):
                    # Choice option label property: only update when it matched old_vl
                    if old_vl > 0 and old_ppos == old_vl:
                        new_ppos = new_vl
                    else:
                        continue
                elif old_ppos == 0:
                    new_ppos = 0
                elif old_vl > 0 and old_ppos >= old_vl:
                    new_ppos = new_vl
                elif old_vl > 0 and new_vl > 0:
                    scaled = round(old_ppos * new_vl / old_vl)
                    new_ppos = max(1, min(new_vl, scaled))
                else:
                    new_ppos = new_vl
                struct.pack_into(">H", prefix, po + 6, new_ppos)

    # Update header name_tbl_off at 0x3C
    struct.pack_into(">I", prefix, 0x3C, new_name_tbl_off)

    # Relocate or rebuild name pointer table + name string pool
    if name_changed:
        ptr_tbl_size = mf.name_count * 4
        name_ptrs = bytearray(ptr_tbl_size)
        name_strs = bytearray()
        for i, nm in enumerate(new_names):
            enc = nm.encode("cp932")
            ptr = new_name_tbl_off + ptr_tbl_size + len(name_strs)
            struct.pack_into(">I", name_ptrs, i * 4, ptr)
            name_strs.extend(enc + b"\x00")
        name_section = bytes(name_ptrs) + bytes(name_strs)
    else:
        delta = new_name_tbl_off - mf.name_tbl_off
        ns = bytearray(raw[mf.name_tbl_off:])
        for i in range(mf.name_count):
            old_ptr = struct.unpack(">I", ns[i * 4 : (i + 1) * 4])[0]
            struct.pack_into(">I", ns, i * 4, old_ptr + delta)
        name_section = bytes(ns)

    return bytes(prefix) + bytes(new_pool) + name_section, warnings
