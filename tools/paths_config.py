"""
Centralna konfiguracja ścieżek dla narzędzi spolszczenia Yakuza: Kenzan! PL.
Automatycznie rozpoznaje strukturę folderu YakuzaKenzanRecomp lub RPCS3 (PS3_GAME/USRDIR)
na podstawie zmiennej środowiskowej KENZAN_GAME_DIR.
"""

import os


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
TRANSLATED_DIR = os.path.join(REPO_ROOT, "translations")


def resolve_game_paths(game_dir: str = None):
    """
    Zwraca (patch_root, game_install_root, backup_dir) dla wskazanego folderu gry.
    - patch_root: katalog zawierający bezpośrednio podfolder 'USRDIR'
    - game_install_root: katalog zawierający podfolder 'engine' (EBOOT_60.elf / EBOOT_120.elf)
    - backup_dir: bezpieczny katalog kopii zapasowej oryginału
    """
    raw = (game_dir or os.environ.get("KENZAN_GAME_DIR", "")).strip().strip('"')
    if not raw:
        # Tryb domyślny (kiedy tools/ uruchamiane w strukturze Translation Patch)
        patch_root = REPO_ROOT
        game_install_root = os.path.dirname(REPO_ROOT)
        backup_dir = os.path.join(REPO_ROOT, "backup")
        return patch_root, game_install_root, backup_dir

    p = os.path.abspath(raw)
    # Normalizuj: użytkownik mógł wskazać główny folder YakuzaKenzanRecomp,
    # podfolder 'game', podfolder 'PS3_GAME' albo bezpośrednio 'USRDIR'.
    candidates_patch = [
        os.path.join(p, "game", "PS3_GAME"),
        os.path.join(p, "PS3_GAME"),
        p,
        os.path.dirname(p),
    ]
    patch_root = None
    for c in candidates_patch:
        if os.path.isdir(os.path.join(c, "USRDIR", "bin")):
            patch_root = c
            break
    if patch_root is None:
        patch_root = os.path.join(p, "game", "PS3_GAME")

    # Szukaj katalogu engine/ (EBOOT_60.elf / EBOOT_120.elf)
    candidates_engine = [
        p,
        os.path.dirname(p),
        os.path.dirname(os.path.dirname(p)),
        os.path.dirname(patch_root),
        os.path.dirname(os.path.dirname(patch_root)),
    ]
    game_install_root = p
    for c in candidates_engine:
        if os.path.isdir(os.path.join(c, "engine")):
            game_install_root = c
            break

    backup_dir = os.path.join(game_install_root, "_kopia_oryginalu_Kenzan_PL")
    return patch_root, game_install_root, backup_dir


PATCH_ROOT, GAME_INSTALL_ROOT, BACKUP_DIR = resolve_game_paths()
GAME_SPRITE_DIR = os.path.join(PATCH_ROOT, "USRDIR", "bin", "sprite")
