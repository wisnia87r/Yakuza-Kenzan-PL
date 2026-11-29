"""
Skrypt uruchamiany automatycznie przez GitHub Action po zaakceptowaniu Issue
przez opiekuna repozytorium (etykieta 'zaakceptowane' lub komentarz '/akceptuj').

Parsuje blok JSON `KENZAN_PL_PATCH_V1` z treści zgłoszenia, waliduje:
  - brak ścieżek spoza translations/ (ochrona przed path traversal)
  - zgodność tagów technicznych (<Color:...>, <Sign:...>, %s, %d)
  - brak cyrylicy
  - limit 250 bajtów dla napisów w przerywnikach auth/
  - opcjonalny check spójności z oryginalną wersją

Następnie nanosi zaakceptowane poprawki w translations/ i przebudowuje indeks WWW (docs/data/).
"""

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
TRANSLATED_DIR = REPO_ROOT / "translations"

TAG_RE = re.compile(r"<[^>]+>")
FMT_RE = re.compile(r"%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?[diuxXfFeEgGsScp%]")
CYR_RE = re.compile(r"[\u0400-\u04FF]")
BLOCK_RE = re.compile(r"```json\s*(\{[\s\S]*?\"format\"\s*:\s*\"KENZAN_PL_PATCH_V1\"[\s\S]*?\})\s*```", re.MULTILINE)


def validate_change(rel_path: str, en: str, new_pl: str):
    errs = []
    if not new_pl.strip():
        errs.append("Pusty tekst tłumaczenia.")
    if CYR_RE.search(new_pl):
        errs.append("Wykryto niedozwolone znaki cyrylicy.")
    if sorted(TAG_RE.findall(en)) != sorted(TAG_RE.findall(new_pl)):
        errs.append(f"Niezgodne tagi gry! Oczekiwano: {TAG_RE.findall(en)}, otrzymano: {TAG_RE.findall(new_pl)}")
    if sorted(FMT_RE.findall(en)) != sorted(FMT_RE.findall(new_pl)):
        errs.append(f"Niezgodne znaczniki formatujące (%s/%d)! Oczekiwano: {FMT_RE.findall(en)}, otrzymano: {FMT_RE.findall(new_pl)}")
    if rel_path.startswith("auth/"):
        b = len(new_pl.encode("utf-8"))
        if b > 245:
            errs.append(f"Napis w przerywniku auth/ przekracza bezpieczny limit bufora ({b} > 245 B).")
    return errs


def apply_patch_from_text(issue_body: str, dry_run: bool = False):
    m = BLOCK_RE.search(issue_body)
    if not m:
        raise ValueError("Nie znaleziono poprawnego bloku JSON `KENZAN_PL_PATCH_V1` w treści zgłoszenia.")

    payload = json.loads(m.group(1))
    changes = payload.get("changes", [])
    if not isinstance(changes, list) or not changes:
        raise ValueError("Lista zmian (`changes`) w zgłoszeniu jest pusta.")

    touched_files = {}
    applied = []
    errors = []

    for i, ch in enumerate(changes, 1):
        rel = str(ch.get("file", "")).replace("\\", "/").lstrip("/")
        idx = ch.get("idx")
        new_pl = ch.get("new")
        if not rel or not isinstance(idx, int) or not isinstance(new_pl, str):
            errors.append(f"Zmiana #{i}: nieprawidłowy format pól (file/idx/new).")
            continue

        target = (TRANSLATED_DIR / rel).resolve()
        try:
            target.relative_to(TRANSLATED_DIR.resolve())
        except ValueError:
            errors.append(f"Zmiana #{i}: niedozwolona ścieżka pliku: {rel}")
            continue

        if not target.is_file():
            errors.append(f"Zmiana #{i}: plik nie istnieje: {rel}")
            continue

        if rel not in touched_files:
            touched_files[rel] = json.loads(target.read_text(encoding="utf-8"))

        entries = touched_files[rel].get("entries", [])
        if idx < 0 or idx >= len(entries):
            errors.append(f"Zmiana #{i}: indeks {idx} poza zakresem pliku {rel} (max {len(entries)-1}).")
            continue

        ent = entries[idx]
        en = ent.get("en", "")
        old_current = ent.get("pl", "")
        v_errs = validate_change(rel, en, new_pl)
        if v_errs:
            errors.append(f"Zmiana #{i} ({rel}#{idx}): " + " ".join(v_errs))
            continue

        if old_current != new_pl:
            ent["pl"] = new_pl
            applied.append({"file": rel, "idx": idx, "old": old_current, "new": new_pl})

    if errors:
        raise ValueError("Walidacja poprawek nie powiodła się:\n- " + "\n- ".join(errors))

    if not applied:
        print("[PATCH] Wszystkie zgłoszone linie mają już dokładnie taką samą treść — brak zmian do zapisania.")
        return 0

    if not dry_run:
        for rel, data in touched_files.items():
            target = TRANSLATED_DIR / rel
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        # Rebuild web editor data bundles immediately
        sys.path.insert(0, str(SCRIPT_DIR))
        import build_web_data
        build_web_data.main()

    print(f"[PATCH] Zastosowano {len(applied)} poprawek w {len(touched_files)} plikach" + (" (DRY RUN)" if dry_run else "") + ":")
    for a in applied:
        print(f"  - {a['file']}#{a['idx']}: {a['old']!r} -> {a['new']!r}")
    return len(applied)


def main():
    ap = argparse.ArgumentParser(description="Zastosuj zaakceptowane poprawki z GitHub Issue")
    ap.add_argument("--body-file", required=True, help="Plik z treścią zgłoszenia GitHub Issue")
    ap.add_argument("--dry-run", action="store_true", help="Tylko walidacja bez zapisu")
    args = ap.parse_args()

    body = Path(args.body_file).read_text(encoding="utf-8")
    try:
        apply_patch_from_text(body, dry_run=args.dry_run)
    except Exception as ex:
        print(f"[BŁĄD] {ex}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
