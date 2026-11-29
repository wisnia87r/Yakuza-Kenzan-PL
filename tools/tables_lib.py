"""
Lossless parsers and rebuilders for Kenzan's extra text formats:
  1. 20070319 column tables inside USRDIR/bin/pausepar/pause.par (and nested pause_boot.par!)
     Supports both flg=0 (plain string[]) and flg=2 (string_idx[] with uint16 row index).
  2. USRDIR/bin/scenario/mail.bin (Letters: sender, subject, body)
  3. USRDIR/bin/scenario/ultimate.bin (Ultimate Battles: title, description)
"""

import struct
from typing import Dict, List, Tuple

from kenzan_lib import to_game_text

# Exact translatable columns per 20070319 table inside pause.par
# (excludes internal IDs, asset filenames, kanji display tags, and romaji trigger terms!)
PAUSE_TABLE_COLS: Dict[str, List[int]] = {
    "complete_arms.bin": [0, 1],
    "complete_heat.bin": [0, 1, 3],
    "complete_skill.bin": [0, 1, 3],
    "correlation_group.bin": [0, 2],
    "correlation_person.bin": [0, 1, 4],
    "explanation.bin": [0, 2, 6, 7],
    "item.bin": [7, 9],
    "item_s.bin": [1, 2, 5, 6, 7, 8, 9],
    "kakemawari.bin": [0, 2, 6, 7, 9],
    "otazunemono.bin": [0, 2, 7],
    "ougi.bin": [1, 3, 4],
    "shuren.bin": [0, 1, 3],
    "substory.bin": [0, 2],
    "toranomaki.bin": [0, 2],
    "tougijyo.bin": [0, 1, 12],
    "tougijyo_t.bin": [0, 1, 2, 3, 4, 5, 6, 7, 8],
}

# Tables that also exist inside pause.par -> pause_boot.par (MUST patch both copies!)
PAUSE_BOOT_TABLES = {
    "complete_arms.bin",
    "complete_heat.bin",
    "complete_skill.bin",
    "dictionary.bin",
    "explanation.bin",
    "item.bin",
    "item_s.bin",
}


def parse_table_20070319(data: bytes):
    """Parse a 20070319 binary table into (header_bytes, columns_meta, col_chunks)."""
    assert data[:4] == b"\x20\x07\x03\x19", "Not a 20070319 table"
    ncols, nrows = struct.unpack(">II", data[4:12])
    hdr_end = 0x10 + ncols * 0x40
    hdr = bytearray(data[:hdr_end])
    pos = hdr_end
    meta = []
    chunks = []
    for c in range(ncols):
        co = 0x10 + c * 0x40
        parts = hdr[co : co + 0x30].split(b"\x00")
        cname = parts[0].decode("cp932", "replace")
        ctype = parts[1].decode("ascii", "ignore") if len(parts) > 1 else ""
        flg, cnt, sz = struct.unpack(">III", hdr[co + 0x30 : co + 0x3C])
        meta.append((c, cname, ctype, flg, cnt, sz))
        chunks.append(data[pos : pos + sz])
        pos += sz
    assert pos == len(data), f"Table size mismatch: {pos} != {len(data)}"
    return nrows, hdr, meta, chunks


def extract_table_entries(table_name: str, data: bytes) -> List[dict]:
    """Extract all translatable strings from a 20070319 table."""
    target_cols = PAUSE_TABLE_COLS.get(table_name.lower(), [])
    nrows, hdr, meta, chunks = parse_table_20070319(data)
    entries = []
    for c in target_cols:
        _, cname, ctype, flg, cnt, sz = meta[c]
        chunk = chunks[c]
        if flg in (0, 1):
            raw_strs = chunk.split(b"\x00", cnt)[:cnt]
            for idx, rb in enumerate(raw_strs):
                txt = rb.decode("cp932", "replace")
                if txt.strip() and any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in txt):
                    entries.append({"col": c, "col_name": cname, "idx": idx, "flg": flg, "en": txt, "pl": ""})
        elif flg == 2:
            p = 0
            for idx in range(cnt):
                row_id = struct.unpack(">H", chunk[p : p + 2])[0]
                p += 2
                end = chunk.index(b"\x00", p)
                txt = chunk[p:end].decode("cp932", "replace")
                p = end + 1
                if txt.strip() and any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in txt):
                    entries.append({"col": c, "col_name": cname, "idx": idx, "row_id": row_id, "flg": 2, "en": txt, "pl": ""})
    return entries


def rebuild_table_20070319(data: bytes, translations: Dict[Tuple[int, int], str]) -> bytes:
    """Rebuild a 20070319 table with (col, idx) -> Polish text replaced losslessly."""
    if not translations:
        return data
    nrows, hdr, meta, chunks = parse_table_20070319(data)
    changed_cols = {c for c, _ in translations.keys()}
    for c in changed_cols:
        _, cname, ctype, flg, cnt, sz = meta[c]
        chunk = chunks[c]
        new_chunk = bytearray()
        if flg in (0, 1):
            parts = chunk.split(b"\x00", cnt)
            raw_strs = parts[:cnt]
            tail = parts[cnt] if len(parts) > cnt else b""
            for idx, rb in enumerate(raw_strs):
                if (c, idx) in translations:
                    new_chunk.extend(to_game_text(translations[(c, idx)]).encode("cp932") + b"\x00")
                else:
                    new_chunk.extend(rb + b"\x00")
            if tail:
                new_chunk.extend(tail)
        elif flg == 2:
            p = 0
            for idx in range(cnt):
                row_hdr = chunk[p : p + 2]
                p += 2
                end = chunk.index(b"\x00", p)
                orig_rb = chunk[p:end]
                p = end + 1
                new_chunk.extend(row_hdr)
                if (c, idx) in translations:
                    new_chunk.extend(to_game_text(translations[(c, idx)]).encode("cp932") + b"\x00")
                else:
                    new_chunk.extend(orig_rb + b"\x00")
            assert p == len(chunk), f"string_idx parse mismatch on col {c}: {p} != {len(chunk)}"
        struct.pack_into(">I", hdr, 0x10 + c * 0x40 + 0x38, len(new_chunk))
        chunks[c] = bytes(new_chunk)
    return bytes(hdr) + b"".join(chunks)


def parse_mail_bin(data: bytes):
    """Parse scenario/mail.bin (113 letters: sender, subject, + array of uint32 body-line ptrs)."""
    tbl_off, cnt = struct.unpack(">II", data[0:8])
    assert tbl_off == 0x10
    max_ptr_end = tbl_off + cnt * 0x20
    for i in range(cnt):
        ro = tbl_off + i * 0x20
        _, _, arr_off, nlines = struct.unpack(">IIII", data[ro : ro + 16])
        if arr_off + nlines * 4 > max_ptr_end:
            max_ptr_end = arr_off + nlines * 4
    str_start = max_ptr_end
    entries = []
    for i in range(cnt):
        ro = tbl_off + i * 0x20
        s_off, sub_off, arr_off, nlines = struct.unpack(">IIII", data[ro : ro + 16])
        for field_idx, off in ((0, s_off), (1, sub_off)):
            if str_start <= off < len(data):
                end = data.index(b"\x00", off)
                txt = data[off:end].decode("cp932", "replace")
                if txt.strip():
                    entries.append({"rec": i, "field": field_idx, "orig_off": off, "en": txt, "pl": ""})
        for j in range(nlines):
            lp = struct.unpack(">I", data[arr_off + j * 4 : arr_off + (j + 1) * 4])[0]
            if str_start <= lp < len(data):
                end = data.index(b"\x00", lp)
                txt = data[lp:end].decode("cp932", "replace")
                if txt.strip():
                    entries.append({"rec": i, "field": 2 + j, "orig_off": lp, "en": txt, "pl": ""})
    return tbl_off, cnt, str_start, entries


def rebuild_mail_bin(data: bytes, translations: Dict[Tuple[int, int], str]) -> bytes:
    """Losslessly rebuild scenario/mail.bin preserving the full header, records, and body-line ptr arrays."""
    if not translations:
        return data
    tbl_off, cnt, str_start, _ = parse_mail_bin(data)
    prefix = bytearray(data[:str_start])
    pool = bytearray()
    cache: Dict[bytes, int] = {}

    def put_str(raw_b: bytes) -> int:
        if raw_b in cache:
            return cache[raw_b]
        off = str_start + len(pool)
        pool.extend(raw_b + b"\x00")
        cache[raw_b] = off
        return off

    for i in range(cnt):
        ro = tbl_off + i * 0x20
        s_off, sub_off, arr_off, nlines = struct.unpack(">IIII", prefix[ro : ro + 16])
        # Sender (field 0) and Subject (field 1)
        for field_idx, orig_off in ((0, s_off), (1, sub_off)):
            if str_start <= orig_off < len(data):
                if (i, field_idx) in translations:
                    enc = to_game_text(translations[(i, field_idx)]).encode("cp932")
                else:
                    end = data.index(b"\x00", orig_off)
                    enc = data[orig_off:end]
                struct.pack_into(">I", prefix, ro + field_idx * 4, put_str(enc))
        # Body lines (field 2 + j)
        for j in range(nlines):
            po = arr_off + j * 4
            orig_off = struct.unpack(">I", prefix[po : po + 4])[0]
            if str_start <= orig_off < len(data):
                if (i, 2 + j) in translations:
                    enc = to_game_text(translations[(i, 2 + j)]).encode("cp932")
                else:
                    end = data.index(b"\x00", orig_off)
                    enc = data[orig_off:end]
                struct.pack_into(">I", prefix, po, put_str(enc))
    return bytes(prefix) + bytes(pool)


# All 34 battle tutorial instructions & counters in USRDIR/bin/scenario/tutorial.bin
# Every <Color:...>, <Sign:...>, %2d, %3d tag is preserved 100% identically!
TUTORIAL_PL: Dict[str, str] = {
    "%2d more time(s)":
        "Jeszcze %2d raz(y)",
    "%2d more item(s)":
        "Jeszcze %2d szt.",
    "%2d more second(s)":
        "Jeszcze %2d sek.",
    "%2d opponent(s) remaining":
        "Pozostało wrogów: %2d",
    "%3d opponent(s) remaining":
        "Pozostało wrogów: %3d",
    "Defeat all enemies":
        "Pokonaj wszystkich wrogów",
    "<Color:255,255,0,255>Attack<Color:Default> with <Sign:2> or <Sign:1>":
        "<Color:255,255,0,255>Atakuj<Color:Default> za pomocą <Sign:2> lub <Sign:1>",
    "<Color:255,255,0,255>Grab<Color:Default> enemies with <Sign:0>, then <Color:255,255,0,255>attack<Color:Default> with <Sign:2>, <Sign:1>, or <Sign:0>":
        "<Color:255,255,0,255>Chwyć<Color:Default> wroga przez <Sign:0>, potem <Color:255,255,0,255>atakuj<Color:Default> przez <Sign:2>, <Sign:1> lub <Sign:0>",
    "Pick up weapon with <Sign:0>, then <Color:255,255,0,255>attack<Color:Default> with <Sign:2>, <Sign:1>, or <Sign:0>":
        "Podnieś broń przez <Sign:0>, potem <Color:255,255,0,255>atakuj<Color:Default> przez <Sign:2>, <Sign:1> lub <Sign:0>",
    "<Color:255,255,0,255>Attack<Color:Default> or <Color:255,255,0,255>taunt<Color:Default>(<Sign:5>) to fill up <Color:109,193,240,255>Heat Gauge<Color:Default> at top-left of screen":
        "<Color:255,255,0,255>Atakuj<Color:Default> lub <Color:255,255,0,255>prowokuj<Color:Default>(<Sign:5>), by napełnić <Color:109,193,240,255>pasek Heat<Color:Default> w lewym górnym rogu",
    "Grab opponent or hold weapon and press <Sign:1> to execute a <Color:85,195,195,255>Heat Action<Color:Default>":
        "Chwyć wroga lub trzymaj broń i wciśnij <Sign:1>, by wykonać <Color:85,195,195,255>Heat Action<Color:Default>",
    "Defeat enemies to obtain <Color:0,255,100,255>items<Color:Default> or <Color:0,255,100,255>money<Color:Default>":
        "Pokonuj wrogów, aby zdobyć <Color:0,255,100,255>przedmioty<Color:Default> lub <Color:0,255,100,255>pieniądze<Color:Default>",
    "<Color:255,255,0,255>Guard<Color:Default> against attacks from the front with <Sign:6>":
        "<Color:255,255,0,255>Blokuj<Color:Default> ataki z przodu za pomocą <Sign:6>",
    "Tilt <Sign:37> while tilting <Sign:4> to move in <Color:255,255,0,255>Fighting Stance<Color:Default>":
        "Wychyl <Sign:37> trzymając <Sign:4>, aby poruszać się w <Color:255,255,0,255>postawie bojowej<Color:Default>",
    "<Sign:3> to quickstep, press it again to roll":
        "<Sign:3> aby wykonać unik, wciśnij ponownie, by przeturlać się",
    "Press <Sign:34> to <Color:255,255,0,255>draw<Color:Default> your sword, press <Sign:35> to <Color:255,255,0,255>sheathe<Color:Default> it":
        "Wciśnij <Sign:34>, by <Color:255,255,0,255>dobyć<Color:Default> miecza, i <Sign:35>, by go <Color:255,255,0,255>schować<Color:Default>",
    "Press <Sign:2> repeatedly to execute a <Color:255,255,0,255>combo attack<Color:Default>":
        "Wciskaj <Sign:2>, aby wykonać <Color:255,255,0,255>serię ciosów<Color:Default>",
    "Press <Sign:1> while attacking with <Sign:2> to perform a <Color:255,255,0,255>finishing blow<Color:Default>":
        "Wciśnij <Sign:1> podczas ataku <Sign:2>, aby wykonać <Color:255,255,0,255>cios kończący<Color:Default>",
    "<Color:255,255,0,255>Kick<Color:Default> with <Sign:0> to <Color:255,255,0,255>break guard<Color:Default>":
        "<Color:255,255,0,255>Kopnij<Color:Default> przez <Sign:0>, aby <Color:255,255,0,255>przełamać gardę<Color:Default>",
    "Hold <Sign:1> after a finishing blow to perform <Color:255,255,0,255>Zanshin<Color:Default>":
        "Przytrzymaj <Sign:1> po ciosie kończącym, aby wykonać <Color:255,255,0,255>Zanshin<Color:Default>",
    "<Color:255,255,0,255>Guard<Color:Default> against attacks with <Sign:6>":
        "<Color:255,255,0,255>Blokuj<Color:Default> ataki za pomocą <Sign:6>",
    "<Color:255,255,0,255>Guard<Color:Default> against gun attacks from the front with <Sign:6>":
        "<Color:255,255,0,255>Blokuj<Color:Default> strzały z przodu za pomocą <Sign:6>",
    "<Color:255,255,0,255>Attack<Color:Default> with <Sign:2> or <Sign:1> and defeat all enemies":
        "<Color:255,255,0,255>Atakuj<Color:Default> przez <Sign:2> lub <Sign:1> i pokonaj wszystkich wrogów",
    "Press <Sign:3> when sent flying to perform <Color:255,255,0,255>Cat Flip<Color:Default>":
        "Wciśnij <Sign:3> podczas odrzucenia, aby wykonać <Color:255,255,0,255>Koci Przewrót<Color:Default>",
    "When grabbed by an enemy, repeatedly press <Sign:0> to perform <Color:255,255,0,255>Breaking Throw<Color:Default>":
        "Gdy wróg cię chwyci, wciskaj <Sign:0>, aby wykonać <Color:255,255,0,255>Rzut Uwalniający<Color:Default>",
    "Press <Sign:1> when sent flying to perform <Color:255,255,0,255>Surviving Fist<Color:Default>":
        "Wciśnij <Sign:1> podczas odrzucenia, aby wykonać <Color:255,255,0,255>Pięść Przetrwania<Color:Default>",
    "Hold <Sign:1> to build up power and release to perform <Color:255,255,0,255>Purgatory Palm<Color:Default>":
        "Przytrzymaj <Sign:1>, by skupić moc, i puść, by wykonać <Color:255,255,0,255>Dłoń Czyśćca<Color:Default>",
    "Press <Sign:1> while holding <Sign:4> and <Sign:37> forwards to perform <Color:255,255,0,255>Rock Cutter<Color:Default>":
        "Wciśnij <Sign:1> trzymając <Sign:4> i <Sign:37> do przodu, by wykonać <Color:255,255,0,255>Rozcinacz Skał<Color:Default>",
    "When your guard is broken, press <Sign:6> to perform <Color:255,255,0,255>Serene Soul<Color:Default> and guard the next attack":
        "Po przełamaniu gardy wciśnij <Sign:6>, by wykonać <Color:255,255,0,255>Spokój Ducha<Color:Default> i zablokować kolejny cios",
    "Press <Sign:1> while running to perform <Color:255,255,0,255>Chasing Slice<Color:Default>":
        "Wciśnij <Sign:1> w biegu, aby wykonać <Color:255,255,0,255>Cięcie w Biegu<Color:Default>",
    "Press <Sign:1> while holding <Sign:4> and <Sign:37> backwards to perform <Color:255,255,0,255>Whirlwind Slash<Color:Default>":
        "Wciśnij <Sign:1> trzymając <Sign:4> i <Sign:37> do tyłu, by wykonać <Color:255,255,0,255>Wirujące Cięcie<Color:Default>",
    "Press <Sign:6> to guard the moment before an attack connects, then press <Sign:1> to perform <Color:255,255,0,255>Riposte<Color:Default>":
        "Zablokuj przez <Sign:6> tuż przed ciosem, a potem wciśnij <Sign:1>, by wykonać <Color:255,255,0,255>Ripostę<Color:Default>",
}


def rebuild_tutorial_bin(data: bytes) -> Tuple[bytes, int]:
    """Losslessly patch USRDIR/bin/scenario/tutorial.bin by appending Polish strings and updating +0x18/+0x2C ptrs."""
    ver, tbl_off, cnt, _ = struct.unpack(">IIII", data[:16])
    assert tbl_off == 0x10 and cnt > 0
    out = bytearray(data)
    # Align append pool to 4 bytes
    while len(out) % 4 != 0:
        out.append(0)
    cache: Dict[str, int] = {}
    patched = 0
    for i in range(cnt):
        ro = tbl_off + i * 0x40
        for foff in (0x18, 0x2C):
            ptr = struct.unpack(">I", out[ro + foff : ro + foff + 4])[0]
            if tbl_off + cnt * 0x40 <= ptr < len(data):
                end = data.index(b"\x00", ptr)
                en = data[ptr:end].decode("cp932", "replace")
                if en in TUTORIAL_PL:
                    pl = TUTORIAL_PL[en]
                    if pl not in cache:
                        cache[pl] = len(out)
                        out.extend(to_game_text(pl).encode("cp932") + b"\x00")
                    struct.pack_into(">I", out, ro + foff, cache[pl])
                    patched += 1
    return bytes(out), patched


# Safe whitelist of player-visible tutorial/minigame popup titles & generic NPC speaker names in wdr.par .msg files
# (Never touches internal script/event/animation IDs or Japanese character names!)
MSG_NAME_PL: Dict[str, str] = {
    # Tutorial & Minigame Popup Titles
    "Tutorial Complete": "Trening ukończony",
    "Brawling 1: Unarmed Attacks": "Walka wręcz 1: Ataki bez broni",
    "Brawling 2: Grapple Attacks": "Walka wręcz 2: Chwyty",
    "Brawling 3: Grabbing Objects": "Walka wręcz 3: Podnoszenie przedmiotów",
    "Brawling 4: The Heat Gauge": "Walka wręcz 4: Pasek Heat",
    "Brawling 5: Heat Actions": "Walka wręcz 5: Heat Action",
    "Brawling 6: Enemy Items": "Walka wręcz 6: Łupy z wrogów",
    "Brawling 7: Defense": "Walka wręcz 7: Obrona",
    "Brawling 8: Fighting Stance": "Walka wręcz 8: Postawa bojowa",
    "Brawling 9: Evasion": "Walka wręcz 9: Uniki",
    "Swordsmanship 1: Drawing and Sheathing Swords": "Szermierka 1: Dobywanie i chowanie miecza",
    "Swordsmanship 2: Combo Attacks": "Szermierka 2: Serie ciosów",
    "Swordsmanship 3: Finishing Blows": "Szermierka 3: Ciosy kończące",
    "Swordsmanship 4: Defense": "Szermierka 4: Obrona",
    "Swordsmanship 5: Guard Breaking": "Szermierka 5: Przełamywanie gardy",
    "Swordsmanship 6: Zanshin": "Szermierka 6: Zanshin",
    "Dual Sword 1: Defense": "Dwa miecze 1: Obrona",
    "Dual Sword 2: Combo Attacks": "Dwa miecze 2: Serie ciosów",
    "Dual Sword - Cartwheel Slash": "Dwa miecze - Cięcie z Przewrotem",
    "Dual Sword - Onmyo Reversal": "Dwa miecze - Kontra Onmyo",
    "Dual Sword - Tengu Drop": "Dwa miecze - Rzut Tengu",
    "Odachi 1: Defense": "Odachi 1: Obrona",
    "Odachi 2: Attack": "Odachi 2: Atak",
    "Odachi Tutorial: Equipping": "Trening Odachi: Wyposażenie",
    "Zanki Style - Chasing Slice": "Styl Zanki - Cięcie w Biegu",
    "Zanki Style - Riposte": "Styl Zanki - Riposta",
    "Zanki Style - Rock Cutter": "Styl Zanki - Rozcinacz Skał",
    "Zanki Style - Serene Soul": "Styl Zanki - Spokój Ducha",
    "Zanki Style - Whirlwind Slash": "Styl Zanki - Wirujące Cięcie",
    "Blacksmith Guide: Services": "Poradnik kowala: Usługi",
    "Cee-lo: Introduction": "Cee-lo: Wprowadzenie",
    "Cee-lo: Game Play": "Cee-lo: Przebieg gry",
    "Cee-lo: Points": "Cee-lo: Punktacja",
    "Cee-lo: Special Combinations": "Cee-lo: Specjalne układy",
    "Koi-koi: Introduction": "Koi-koi: Wprowadzenie",
    "Koi-koi: Deciding the Dealer": "Koi-koi: Wybór rozdającego",
    "Koi-koi: Dealing the Cards": "Koi-koi: Rozdawanie kart",
    "Koi-koi: Revealing and Collecting Cards": "Koi-koi: Odkrywanie i zbieranie kart",
    "Koi-koi: Acquired Cards": "Koi-koi: Zdobyte karty",
    "Koi-koi: Forming Yaku": "Koi-koi: Układanie Yaku",
    "Koi-koi: Calling Koi": "Koi-koi: Ogłaszanie Koi",
    "Koi-koi: Final Tally": "Koi-koi: Podliczenie punktów",
    "Turtle Racing: Introduction": "Wyścigi żółwi: Wprowadzenie",
    "Turtle Racing: Acquisition": "Wyścigi żółwi: Zdobywanie żółwi",
    "Turtle Racing: Betting": "Wyścigi żółwi: Zakłady",
    "Turtle Racing: Betting 2": "Wyścigi żółwi: Zakłady 2",
    "Turtle Racing: Betting 3": "Wyścigi żółwi: Zakłady 3",
    "Turtle Racing: Care": "Wyścigi żółwi: Opieka",
    "Turtle Racing: Conclusion": "Wyścigi żółwi: Podsumowanie",
    "Turtle Racing: Development": "Wyścigi żółwi: Rozwój",
    "Turtle Racing: Evaluation": "Wyścigi żółwi: Ocena",
    "Turtle Racing: Feeding": "Wyścigi żółwi: Karmienie",
    "Turtle Racing: Lifespan": "Wyścigi żółwi: Długość życia",
    "Turtle Racing: Mood, Personality, and Desertion": "Wyścigi żółwi: Nastrój, charakter i ucieczka",
    "Turtle Racing: Payout": "Wyścigi żółwi: Wygrane",
    "Turtle Racing: Ranks": "Wyścigi żółwi: Rangi",
    "Turtle Racing: Ranks 2": "Wyścigi żółwi: Rangi 2",
    "Turtle Racing: Showtime": "Wyścigi żółwi: Czas na wyścig",
    "Yabusame: Introduction": "Yabusame: Wprowadzenie",
    "Yabusame: Aiming at Targets": "Yabusame: Celowanie",
    "Yabusame: Drawing and Firing Arrows": "Yabusame: Naciąganie i strzelanie",
    "Yabusame: Obstacles": "Yabusame: Przeszkody",
    "Yabusame: Scoring": "Yabusame: Punktacja",
    "Yabusame: Targets": "Yabusame: Cele",
    # Common generic speaker names (e.g. 'Man', 'Little Girl' in dialogue box!)
    "Man": "Mężczyzna",
    "Woman": "Kobieta",
    "Old Man": "Starzec",
    "Old Woman": "Staruszka",
    "Elderly Man": "Starszy mężczyzna",
    "Middle-Aged Man": "Mężczyzna w średnim wieku",
    "Exhausted Man": "Wyczerpany mężczyzna",
    "Anxious Man": "Zaniepokojony mężczyzna",
    "Anxious Man's Wife": "Żona zaniepokojonego",
    "Shady Man": "Podejrzany typ",
    "Menacing Man": "Groźny mężczyzna",
    "Burly Man": "Barczysty mężczyzna",
    "Rough-Looking Man": "Opryszek",
    "Very Wealthy Man": "Bogacz",
    "Fallen Man": "Upadły mężczyzna",
    "Immovable Man": "Niewzruszony mężczyzna",
    "Young Man": "Młodzieniec",
    "Young Woman": "Młoda kobieta",
    "Young Girl": "Dziewczynka",
    "Little Girl": "Mała dziewczynka",
    "Girl": "Dziewczyna",
    "Boy": "Chłopiec",
    "Young Boy": "Chłopczyk",
    "Poor Boy": "Biedny chłopiec",
    "Mother": "Matka",
    "Grandmother": "Babcia",
    "Noble Lady": "Szlachcianka",
    "Innkeeper": "Karczmarz",
    "Innkeeper's Daughter": "Córka karczmarza",
    "Cat-Owning Girl": "Dziewczyna z kotem",
    "Ailing Man's Daughter": "Córka chorego",
    "Togarashi Girl": "Sprzedawczyni chili",
    "Togarashi Girl's Father": "Ojciec sprzedawczyni chili",
    "Okiku's Father": "Ojciec Okiku",
    "Hanamaru's Father": "Ojciec Hanamaru",
    "Suzukaze's Father": "Ojciec Suzukaze",
    "Gonbei's Wife": "Żona Gonbeia",
    "Hikobei's Wife": "Żona Hikobeia",
    "Gonza's Mother": "Matka Gonzy",
    "Shopkeeper": "Sklepikarz",
    "Head Clerk": "Starszy subiekt",
    "Pawn Shop Owner": "Właściciel lombardu",
    "Pharmacy Owner": "Aptekarz",
    "Antique Dealer": "Antykwariusz",
    "Merchant": "Kupiec",
    "Nouveau Riche Merchant": "Nowobogacki kupiec",
    "Farmer": "Chłop",
    "Official": "Urzędnik",
    "Warden": "Strażnik",
    "Samurai": "Samuraj",
    "Swordsman": "Szermierz",
    "Thief": "Złodziej",
    "Chef": "Kucharz",
    "Blacksmith": "Kowal",
    "Commoner": "Mieszczanin",
    "Dog": "Pies",
    "Monk": "Mnich",
    "Head Priest": "Przeor",
    "Mysterious Monk": "Tajemniczy mnich",
    "Mysterious Old Man": "Tajemniczy starzec",
    "Tenkai Army Soldier": "Żołnierz armii Tenkaia",
    "Gambler": "Hazardzista",
    "Guide": "Przewodnik",
    "Informant": "Informator",
    "Receptionist": "Recepcjonista",
    "Ticket Taker": "Bileter",
    "Palanquin Carrier": "Tragarz lektyki",
    "Loan Shark": "Lichwiarz",
    "Exchanger": "Wekslarz",
    "Fortune Teller": "Wróżbita",
    "Inventor": "Wynalazca",
    "Craftsman": "Rzemieślnik",
    "Master Craftsman": "Mistrz rzemiosła",
    "Potter": "Garncarz",
    "Apprentice": "Czeladnik",
    "Student": "Uczeń",
    "Actor": "Aktor",
    "Host": "Gospodarz",
    "Smoker": "Palacz",
    "Foreigner": "Cudzoziemiec",
    "Ninja Chief": "Przywódca ninja",
}
