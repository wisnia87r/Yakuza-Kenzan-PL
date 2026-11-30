"""
Jedno polecenie / funkcja nakładająca CAŁE spolszczenie Like a Dragon: Kenzan! PL
na wskazany folder gry (działa zarówno z Pythona, jak i z samodzielnego pliku .exe):
  1. Polska czcionka (hankaku.dds VWF + zenkaku8384.dds) w font.par
  2. Polskie grafiki ekranu tytułowego, menu pauzy, słownika i ekwipunku w cse.par
  3. 49 polskich sprite'ów akcji i dolnego paska w sprite.par (+ luźne .dds)
  4. Wszystkie teksty fabuły, dialogów, tabel, listów, samouczków, minigier i EBOOT_60/120.elf

Wszystkie oryginalne pliki są automatycznie archiwizowane do _kopia_oryginalu_Kenzan_PL/.
"""

import argparse
import importlib
import os
import sys


def _ensure_tools_on_path():
    tools_dir = os.path.dirname(os.path.abspath(__file__))
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)


def _reload_if_loaded(mod_name: str):
    if mod_name in sys.modules:
        return importlib.reload(sys.modules[mod_name])
    return importlib.import_module(mod_name)


def run_all(game_dir: str, restore: bool = False, dry_run: bool = False):
    _ensure_tools_on_path()
    import paths_config

    patch_root, game_install_root, backup_dir, translated_dir = paths_config.configure_runtime(game_dir)
    usrdir = os.path.join(patch_root, "USRDIR")
    if not os.path.isdir(os.path.join(usrdir, "bin")):
        raise FileNotFoundError(
            f"Nie znaleziono folderu gry USRDIR/bin w: {game_dir}\n"
            "Wskaż główny folder Yakuza-Kenzan-Recomp (zawierający podfoldery 'game' i 'engine')."
        )

    print(f"[INFO] Folder gry (USRDIR): {usrdir}")
    print(f"[INFO] Folder silnika     : {game_install_root}")
    print(f"[INFO] Kopia zapasowa     : {backup_dir}")
    print(f"[INFO] Tłumaczenia JSON   : {translated_dir}")

    # Przeładuj moduły patchujące, żeby zawsze widziały aktualne ścieżki z paths_config
    build_title_menu_gfx = _reload_if_loaded("build_title_menu_gfx")
    build_font = _reload_if_loaded("build_font")
    build_sprite_gfx = _reload_if_loaded("build_sprite_gfx")
    side_lib = _reload_if_loaded("side_lib")
    patch_menu = _reload_if_loaded("patch_menu")
    pack = _reload_if_loaded("pack")

    if restore:
        print("\n=== Przywracanie oryginalnych plików gry z kopii zapasowej ===")
        pack.restore_backups()
        print("\n[OK] Oryginalne pliki zostały przywrócone!")
        return

    if not dry_run:
        print("\n=== Krok 1/4: Generowanie polskiej czcionki (font.par) ===")
        build_font.patch_font_par(preview_path=None)

        print("\n=== Krok 2/4: Generowanie polskich grafik menu i słownika (cse.par) ===")
        build_title_menu_gfx.build_title_graphics()

        print("\n=== Krok 3/4: Generowanie 49 polskich sprite'ów akcji i menu (sprite.par) ===")
        build_sprite_gfx.build_sprite_graphics()

    print("\n=== Krok 4/4: Pakowanie polskich tekstów i łatanie EBOOT ===")
    pack.pack_auth(dry_run=dry_run)
    pack.pack_msg(dry_run=dry_run)
    pack.pack_pause_tables(dry_run=dry_run)
    pack.pack_scenario(dry_run=dry_run)
    side_lib.pack_all_side(pack.backup_file, dry_run=dry_run)
    patch_menu.patch_all_eboots(dry_run=dry_run)

    print("\n============================================================")
    print("  [SUKCES] Spolszczenie Yakuza: Kenzan! PL zainstalowane!")
    print("============================================================")


def main():
    parser = argparse.ArgumentParser(description="Instalator spolszczenia Yakuza: Kenzan! PL")
    parser.add_argument("--game-dir", required=True, help="Ścieżka do folderu YakuzaKenzanRecomp (lub PS3_GAME)")
    parser.add_argument("--restore", action="store_true", help="Przywróć oryginalne pliki gry z kopii zapasowej")
    parser.add_argument("--dry-run", action="store_true", help="Tryb testowy — bez zapisywania plików gry")
    args = parser.parse_args()
    try:
        run_all(args.game_dir, restore=args.restore, dry_run=args.dry_run)
    except Exception as ex:
        print(f"[BŁĄD] {ex}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
