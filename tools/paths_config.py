"""
Centralna konfiguracja ścieżek dla narzędzi spolszczenia Yakuza: Kenzan! PL.
Obsługuje zarówno tryb źródeł Pythona, jak i samodzielny plik wykonywalny (.exe / PyInstaller).
"""

import os
import sys


IS_FROZEN = getattr(sys, "frozen", False)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

if IS_FROZEN:
    BUNDLED_ROOT = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    REPO_ROOT = os.path.dirname(sys.executable)
    USER_DATA_DIR = os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
        "Yakuza-Kenzan-PL",
    )
else:
    BUNDLED_ROOT = os.path.dirname(SCRIPT_DIR)
    REPO_ROOT = BUNDLED_ROOT
    USER_DATA_DIR = REPO_ROOT


def get_translated_dir() -> str:
    """Preferuje zaktualizowane tłumaczenia pobrane z GitHuba; inaczej używa wbudowanych w EXE."""
    if IS_FROZEN:
        override = os.path.join(USER_DATA_DIR, "translations")
        if os.path.isdir(os.path.join(override, "msg")):
            return override
        return os.path.join(BUNDLED_ROOT, "translations")
    return os.path.join(REPO_ROOT, "translations")


def get_asset_path(rel_path: str) -> str:
    p = os.path.join(BUNDLED_ROOT, rel_path)
    if os.path.exists(p):
        return p
    return os.path.join(REPO_ROOT, rel_path)


def resolve_game_paths(game_dir: str = None):
    """
    Zwraca (patch_root, game_install_root, backup_dir) dla wskazanego folderu gry.
    - patch_root: katalog zawierający bezpośrednio podfolder 'USRDIR'
    - game_install_root: katalog zawierający podfolder 'engine' (EBOOT_60.elf / EBOOT_120.elf)
    - backup_dir: bezpieczny katalog kopii zapasowej oryginału
    """
    raw = (game_dir or os.environ.get("KENZAN_GAME_DIR", "")).strip().strip('"')
    if not raw:
        patch_root = REPO_ROOT
        game_install_root = os.path.dirname(REPO_ROOT)
        backup_dir = os.path.join(REPO_ROOT, "backup")
        return patch_root, game_install_root, backup_dir

    p = os.path.abspath(raw)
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


TRANSLATED_DIR = get_translated_dir()
PATCH_ROOT, GAME_INSTALL_ROOT, BACKUP_DIR = resolve_game_paths()
GAME_SPRITE_DIR = os.path.join(PATCH_ROOT, "USRDIR", "bin", "sprite")


def configure_runtime(game_dir: str):
    """Aktualizuje ścieżki w locie przed uruchomieniem instalacji/przywracania."""
    global TRANSLATED_DIR, PATCH_ROOT, GAME_INSTALL_ROOT, BACKUP_DIR, GAME_SPRITE_DIR
    os.environ["KENZAN_GAME_DIR"] = os.path.abspath(game_dir)
    TRANSLATED_DIR = get_translated_dir()
    PATCH_ROOT, GAME_INSTALL_ROOT, BACKUP_DIR = resolve_game_paths(game_dir)
    GAME_SPRITE_DIR = os.path.join(PATCH_ROOT, "USRDIR", "bin", "sprite")
    return PATCH_ROOT, GAME_INSTALL_ROOT, BACKUP_DIR, TRANSLATED_DIR
