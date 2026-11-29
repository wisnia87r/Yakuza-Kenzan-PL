"""
Tag-aware Polish line wrapper + leftover English item-name fixer for Like a Dragon: Kenzan!
Kenzan's text renderer does NOT auto-wrap lines inside .msg dialogue/tutorial boxes or pac bubbles.
This script:
  1. Replaces any leftover English item names inside <Color:255,255,200,255>...<Color:Default>
     in msg/*.json with their exact Polish names from tables/item.bin.json & item_s.bin.json!
  2. Cleanly word-wraps any Polish line in msg/ (>56 visible chars), pac/ (>52 visible chars),
     and auth/ (>66 visible chars) while NEVER breaking <Color:...> or <Sign:...> tags and
     preserving explicit paragraph breaks & Polish typography (no orphan 1-letter prepositions).
"""

import glob
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from kenzan_lib import COLOR_TAG_RE, SIGN_TAG_RE, to_game_text

from paths_config import TRANSLATED_DIR
TOKEN_RE = re.compile(r"<(?:Color|Sign):[^>]+>|\S+")
ORPHAN_WORDS = {"w", "z", "i", "a", "o", "u", "W", "Z", "I", "A", "O", "U"}


def token_vis_len(tok: str) -> int:
    if tok.startswith("<Color:"):
        return 0
    if tok.startswith("<Sign:"):
        return 2  # Controller button icon width ~ 2 Latin characters
    return len(tok)


def line_vis_len(line: str) -> int:
    s = COLOR_TAG_RE.sub("", line)
    s = SIGN_TAG_RE.sub("XX", s)
    return len(s)


def wrap_single_line(line: str, max_chars: int) -> str:
    """Wrap one single line (no newlines) to <= max_chars visible width, tag-safe."""
    if line_vis_len(line) <= max_chars:
        return line

    # Preserve leading indentation if any
    lead = len(line) - len(line.lstrip(" \t"))
    prefix = line[:lead]
    body = line[lead:]

    # Split into whitespace-separated chunks while keeping attached <Color:...> tags glued to their word!
    raw_chunks = body.split(" ")
    # Glue standalone <Color:...> tags to adjacent word so we don't put extra spaces around them
    words = []
    for ch in raw_chunks:
        if not ch:
            continue
        words.append(ch)

    if len(words) <= 1:
        return line

    lines = []
    cur = []
    cur_len = len(prefix)
    for idx, w in enumerate(words):
        wlen = line_vis_len(w)
        sep = 1 if cur else 0
        # Avoid leaving a 1-letter Polish orphan at the very end of a wrapped line
        next_wlen = line_vis_len(words[idx + 1]) if idx + 1 < len(words) else 0
        plain_w = COLOR_TAG_RE.sub("", w)
        if cur and (cur_len + sep + wlen > max_chars):
            lines.append(prefix + " ".join(cur))
            cur = [w]
            cur_len = len(prefix) + wlen
        elif cur and plain_w in ORPHAN_WORDS and idx + 1 < len(words) and (cur_len + sep + wlen + 1 + next_wlen > max_chars):
            lines.append(prefix + " ".join(cur))
            cur = [w]
            cur_len = len(prefix) + wlen
        else:
            cur.append(w)
            cur_len += sep + wlen
    if cur:
        lines.append(prefix + " ".join(cur))
    return "\n".join(lines)


def wrap_text(text: str, max_chars: int, max_bytes: int = 0, target_max_lines: int = 0) -> str:
    """Wrap text cleanly so lines stay <= max_chars AND (for <=3-line dialogue boxes)
    reflow cleanly into <=3 lines so text NEVER pokes out below the 3-line dialogue frame!"""
    orig_lines = text.split("\n")
    needs_wrap = any(line_vis_len(ln) > max_chars for ln in orig_lines)
    too_many_lines = (target_max_lines > 0 and len(orig_lines) > target_max_lines)
    if not needs_wrap and not too_many_lines:
        return text

    # For 3-line dialogue boxes: if reflowing as one paragraph fits cleanly in <=3 lines at max_chars..max_chars+4,
    # do that so we don't leave a 4th orphan line hanging outside the bottom border!
    if target_max_lines > 0 and target_max_lines <= 3 and not any(ln.strip() == "" for ln in orig_lines):
        # Don't merge bullet/numbered lists or speaker-prefixed lines
        if not any(re.match(r"^\s*([0-9]+\.|[-•・])", ln) for ln in orig_lines):
            joined = " ".join(ln.strip() for ln in orig_lines if ln.strip())
            for width in (max_chars, max_chars + 2, max_chars + 4):
                cand = wrap_single_line(joined, width)
                if len(cand.split("\n")) <= target_max_lines:
                    if max_bytes <= 0 or len(to_game_text(cand).encode("cp932")) <= max_bytes:
                        return cand

    out_lines = []
    for ln in orig_lines:
        if line_vis_len(ln) > max_chars:
            out_lines.append(wrap_single_line(ln, max_chars))
        else:
            out_lines.append(ln)
    res = "\n".join(out_lines)

    if max_bytes > 0 and len(to_game_text(res).encode("cp932")) > max_bytes:
        return text
    return res


def load_item_en2pl():
    item_en2pl = {}
    for tbl_fn, target_col in [("item.bin.json", 7), ("item_s.bin.json", 1)]:
        tp = os.path.join(TRANSLATED_DIR, "tables", tbl_fn)
        if os.path.exists(tp):
            tobj = json.load(open(tp, "r", encoding="utf-8"))
            for ent in tobj.get("entries", []):
                en = ent.get("en", "").strip()
                pl = ent.get("pl", "").strip()
                if ent.get("col") == target_col and en and pl and len(en) >= 5 and en != pl:
                    item_en2pl[en] = pl
    return item_en2pl


def main():
    item_en2pl = load_item_en2pl()
    # Build regex to match <Color:255,255,200,255>(ENGLISH ITEM NAME)<Color:Default>
    color_item_re = re.compile(r"(<Color:255,255,200,255>)([^<]+)(<Color:Default>)")

    wrapped_lines = 0
    item_fixes = 0
    touched_files = 0

    specs = [
        (os.path.join(TRANSLATED_DIR, "msg", "*.json"), 56, 0, True),
        (os.path.join(TRANSLATED_DIR, "pac", "*.json"), 50, 0, False),
        (os.path.join(TRANSLATED_DIR, "auth", "*.json"), 66, 245, False),
        (os.path.join(TRANSLATED_DIR, "dictionary.json"), 60, 0, False),
    ]

    for pattern, max_ch, max_b, fix_items in specs:
        for fp in sorted(glob.glob(pattern)):
            obj = json.load(open(fp, "r", encoding="utf-8"))
            mod = False
            for e in obj.get("entries", []):
                pl = e.get("pl", "")
                if not pl.strip():
                    continue
                new_pl = pl

                # 1. Replace leftover English item names in yellow/gold item-pickup tags
                if fix_items and "<Color:255,255,200,255>" in new_pl:
                    def _repl(m):
                        nonlocal item_fixes
                        inner = m.group(2)
                        if inner in item_en2pl:
                            item_fixes += 1
                            return m.group(1) + item_en2pl[inner] + m.group(3)
                        return m.group(0)
                    new_pl = color_item_re.sub(_repl, new_pl)

                # 2. Wrap any overlong line cleanly (62 chars for .msg dialogues, strictly <=3 lines when EN <=3 lines!)
                en = e.get("en", "")
                en_lines = en.split("\n") if en else []
                en_max = max((line_vis_len(x) for x in en_lines), default=0)
                limit = max_ch
                t_max_lines = 0
                if pattern.endswith(os.sep + "msg" + os.sep + "*.json"):
                    limit = 62 if en_max >= 58 else 60
                    if 1 <= len(en_lines) <= 3:
                        t_max_lines = 3
                wrapped = wrap_text(new_pl, limit, max_bytes=max_b, target_max_lines=t_max_lines)
                if wrapped != new_pl:
                    wrapped_lines += 1
                    new_pl = wrapped

                if new_pl != pl:
                    e["pl"] = new_pl
                    mod = True

            if mod:
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(obj, f, ensure_ascii=False, indent=2)
                touched_files += 1

    print(f"[WRAP] Updated {touched_files} file(s): wrapped {wrapped_lines:,} overlong entries, translated {item_fixes} leftover EN item names in msg/")


if __name__ == "__main__":
    main()
