"""
Generuje lekkie, szybkie paczki JSON (docs/data/) z folderu translations/
dla społecznościowego edytora spolszczenia na GitHub Pages.
"""

import datetime
import json
import os
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
TRANSLATED_DIR = REPO_ROOT / "translations"
OUT_DIR = REPO_ROOT / "docs" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def iter_category_files(cat: str):
    if cat == "auth":
        return sorted((TRANSLATED_DIR / "auth").glob("*.json"))
    if cat == "msg":
        return sorted((TRANSLATED_DIR / "msg").glob("*.json"))
    if cat == "tables":
        return sorted((TRANSLATED_DIR / "tables").glob("*.json"))
    if cat == "misc":
        files = []
        for sub in ("scenario", "pac", "side", "eboot"):
            d = TRANSLATED_DIR / sub
            if d.is_dir():
                files.extend(sorted(d.glob("*.json")))
        for top in ("menu_eboot.json", "dictionary.json"):
            p = TRANSLATED_DIR / top
            if p.is_file():
                files.append(p)
        return files
    return []


def collect_records(files):
    # Compact array format per record to keep download size tiny:
    # [rel_path, entry_idx, speaker_or_ctx, en, pl]
    rows = []
    for p in files:
        rel = p.relative_to(TRANSLATED_DIR).as_posix()
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(obj, dict) or not isinstance(obj.get("entries"), list):
            continue
        speakers_hint = obj.get("speakers_hint") or []
        hint_str = ", ".join(str(x) for x in speakers_hint[:5]) if isinstance(speakers_hint, list) else ""
        for idx, ent in enumerate(obj["entries"]):
            if not isinstance(ent, dict):
                continue
            en = ent.get("en", "")
            pl = ent.get("pl", "")
            if not isinstance(en, str) or not isinstance(pl, str):
                continue
            if not en.strip() and not pl.strip():
                continue
            ctx = ent.get("speaker") or ent.get("group") or ent.get("col_name") or hint_str
            rows.append([rel, idx, str(ctx or ""), en, pl])
    return rows


def main():
    # Clean old bundle files
    for old in OUT_DIR.glob("*.json"):
        old.unlink()

    bundles = []
    stats = {"total_lines": 0, "total_files": 0, "categories": {}}

    # 1. auth, tables, misc (1 bundle each)
    for cat, label in [
        ("auth", "Przerywniki filmowe (Cutscenki)"),
        ("tables", "Przedmioty, umiejętności, słownik i tabele"),
        ("misc", "Menu, listy, sklepy, chmurki NPC i minigry"),
    ]:
        files = iter_category_files(cat)
        rows = collect_records(files)
        fname = f"{cat}.json"
        (OUT_DIR / fname).write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        bundles.append({"id": cat, "file": fname, "category": cat, "label": label, "count": len(rows)})
        stats["categories"][cat] = {"label": label, "lines": len(rows), "files": len(files)}
        stats["total_lines"] += len(rows)
        stats["total_files"] += len(files)

    # 2. msg split into 4 fast-loading chunks (~7.7k lines each)
    msg_files = iter_category_files("msg")
    msg_rows = collect_records(msg_files)
    chunks = 4
    chunk_size = (len(msg_rows) + chunks - 1) // chunks
    for ci in range(chunks):
        part = msg_rows[ci * chunk_size : (ci + 1) * chunk_size]
        fname = f"msg_{ci}.json"
        (OUT_DIR / fname).write_text(json.dumps(part, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        bundles.append({
            "id": f"msg_{ci}",
            "file": fname,
            "category": "msg",
            "label": f"Dialogi fabularne i zadania (cz. {ci+1}/{chunks})",
            "count": len(part),
        })
    stats["categories"]["msg"] = {"label": "Dialogi fabularne i zadania", "lines": len(msg_rows), "files": len(msg_files)}
    stats["total_lines"] += len(msg_rows)
    stats["total_files"] += len(msg_files)

    manifest = {
        "repo": "wisnia87r/Yakuza-Kenzan-PL",
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "stats": stats,
        "bundles": bundles,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total_kb = sum(p.stat().st_size for p in OUT_DIR.glob("*.json")) / 1024
    print(f"[WEB] Generated {len(bundles)} data bundles ({stats['total_lines']:,} lines across {stats['total_files']:,} files, {total_kb:.1f} KB raw)")


if __name__ == "__main__":
    main()
