"""
Jedno polecenie nakładające CAŁE spolszczenie Like a Dragon: Kenzan! PL na wskazany folder gry:
  1. Polska czcionka (hankaku.dds VWF + zenkaku8384.dds) w font.par
  2. Polskie grafiki ekranu tytułowego, menu pauzy, słownika i ekwipunku w cse.par
  3. 49 polskich sprite'ów akcji i dolnego paska w sprite.par (+ luźne .dds)
  4. Wszystkie teksty fabuły, dialogów, tabel, listów, samouczków, minigier i EBOOT_60/120.elf

Wszystkie oryginalne pliki są automatycznie archiwizowane do _kopia_oryginalu_Kenzan_PL/.
"""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="Instalator spolszczenia Yakuza: Kenzan! PL")
    parser.add_argument("--game-dir", required=True, help="Ścieżka do folderu YakuzaKenzanRecomp (lub PS3_GAME)")
    parser.add_argument("--restore", action="store_true", help="Przywróć oryginalne pliki gry z kopii zapasowej")
    parser.add_argument("--dry-run", action="store_true", help="Tryb testowy — bez zapisywania plików gry")
    args = parser.parse_args()

    os.environ["KENZAN_GAME_DIR"] = os.path.abspath(args.game_dir)
    tools_dir = os.path.dirname(os.path.abspath(__file__))
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)

    from paths_config import BACKUP_DIR, GAME_INSTALL_ROOT, PATCH_ROOT, TRANSLATED_DIR

    usrdir = os.path.join(PATCH_ROOT, "USRDIR")
    if not os.path.isdir(os.path.join(usrdir, "bin")):
        print(f"[BŁĄD] Nie znaleziono folderu gry USRDIR/bin w: {args.game_dir}")
        print("Wskaż główny folder YakuzaKenzanRecomp (zawierający podfoldery 'game' i 'engine').")
        sys.exit(2)

    print(f"[INFO] Folder gry (USRDIR): {usrdir}")
    print(f"[INFO] Folder silnika     : {GAME_INSTALL_ROOT}")
    print(f"[INFO] Kopia zapasowa     : {BACKUP_DIR}")
    print(f"[INFO] Tłumaczenia JSON   : {TRANSLATED_DIR}")

    import pack

    if args.restore:
        print("\n=== Przywracanie oryginalnych plików gry z kopii zapasowej ===")
        pack.restore_backups()
        print("\n[OK] Oryginalne pliki zostały przywrócone!")
        return

    if not args.dry_run:
        print("\n=== Krok 1/4: Generowanie polskiej czcionki (font.par) ===")
        import build_font
        build_font.patch_font_par(preview_path=None)

        print("\n=== Krok 2/4: Generowanie polskich grafik menu i słownika (cse.par) ===")
        import build_title_menu_gfx
        build_title_menu_gfx.build_title_graphics()

        print("\n=== Krok 3/4: Generowanie 49 polskich sprite'ów akcji i menu (sprite.par) ===")
        import build_sprite_gfx
        build_sprite_gfx.build_sprite_graphics()

    print("\n=== Krok 4/4: Pakowanie polskich tekstów i łatanie EBOOT ===")
    pack.pack_auth(dry_run=args.dry_run)
    pack.pack_msg(dry_run=args.dry_run)
    pack.pack_pause_tables(dry_run=args.dry_run)
    pack.pack_scenario(dry_run=args.dry_run)
    from side_lib import pack_all_side
    pack_all_side(pack.backup_file, dry_run=args.dry_run)
    from patch_menu import patch_all_eboots
    patch_all_eboots(dry_run=args.dry_run)

    print("\n============================================================")
    print("  [SUKCES] Spolszczenie Yakuza: Kenzan! PL zainstalowane!")
    print("============================================================")


if __name__ == "__main__":
    main()
