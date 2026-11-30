"""
Nowoczesny, graficzny Instalator Spolszczenia Like a Dragon: Kenzan! PL (HiDPI / CustomTkinter).
Działa jako samodzielny plik Windows (.exe — bez instalacji Pythona!) oraz ze źródeł .py.
"""

import ctypes
import io
import os
import shutil
import sys
import threading
import traceback
import urllib.request
import webbrowser
import zipfile
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw

REPO_SLUG = "wisnia87r/Yakuza-Kenzan-PL"
PAGES_URL = "https://wisnia87r.github.io/Yakuza-Kenzan-PL/"
KOFI_URL = "https://ko-fi.com/wisnia87r"
MAIN_ZIP_URL = f"https://github.com/{REPO_SLUG}/archive/refs/heads/main.zip"

IS_FROZEN = getattr(sys, "frozen", False)
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(BASE_DIR, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

# Jawne importy dla PyInstallera (spakowanie wszystkich modułów patchujących)
import apply_all
import build_font  # noqa: F401
import build_sprite_gfx  # noqa: F401
import build_title_menu_gfx  # noqa: F401
import kenzan_lib  # noqa: F401
import pac_lib  # noqa: F401
import pack  # noqa: F401
import patch_menu  # noqa: F401
import side_lib  # noqa: F401
import tables_lib  # noqa: F401
from paths_config import USER_DATA_DIR, get_asset_path, get_translated_dir, resolve_game_paths


# Wymuś ostrą obsługę HiDPI na Windows 10/11
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class _GuiStream:
    """Przekierowuje stdout/stderr wątku roboczego do okienka logu oraz paska kroków."""

    def __init__(self, emit_fn):
        self.emit_fn = emit_fn

    def write(self, s):
        if s:
            self.emit_fn(s)
        return len(s)

    def flush(self):
        pass


def _make_hero_banner(path: str, width: int = 860, height: int = 215):
    """Kadruje banner.jpg z płynnym ciemnym przejściem u dołu (idealnie wtapia się w okno)."""
    im = Image.open(path).convert("RGBA")
    # Skaluj na szerokość 2x dla krystalicznej ostrości na monitorach 4K/HiDPI
    hi_w, hi_h = width * 2, height * 2
    src_w, src_h = im.size
    target_ratio = hi_w / hi_h
    src_ratio = src_w / src_h
    if src_ratio < target_ratio:
        # Za wysoki — przytnij góra/dół z zachowaniem tytułu i samuraja
        new_h = int(src_w / target_ratio)
        y0 = max(0, int((src_h - new_h) * 0.42))
        im = im.crop((0, y0, src_w, y0 + new_h))
    else:
        new_w = int(src_h * target_ratio)
        x0 = max(0, (src_w - new_w) // 2)
        im = im.crop((x0, 0, x0 + new_w, src_h))
    im = im.resize((hi_w, hi_h), Image.Resampling.LANCZOS)

    # Płynny gradient na dole w kolor tła okna (#0e1118)
    fade = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fade)
    fade_h = int(hi_h * 0.38)
    for dy in range(fade_h):
        t = dy / max(1, fade_h - 1)
        alpha = int((t ** 1.7) * 255)
        y = hi_h - fade_h + dy
        fd.line([(0, y), (hi_w, y)], fill=(14, 17, 24, alpha))
    merged = Image.alpha_composite(im, fade).convert("RGB")
    return ctk.CTkImage(light_image=merged, dark_image=merged, size=(width, height))


class KenzanInstallerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title("Yakuza: Kenzan! PL — Instalator Spolszczenia")
        self.geometry("860x710")
        self.minsize(800, 660)
        self.configure(fg_color="#0e1118")

        ico = get_asset_path(os.path.join("assets", "icon.ico"))
        if os.path.isfile(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

        self.busy = False
        self.game_dir_var = ctk.StringVar(value=self._guess_game_dir())
        self.status_var = ctk.StringVar(value="Gotowy — wskaż folder gry i kliknij Zainstaluj.")
        self.step_labels = []
        self._hero_img = None

        self._build_ui()
        self._validate_game_dir()
        self._center_window()

    def _center_window(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w, h = 860, 710
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _guess_game_dir(self) -> str:
        exe_dir = os.path.dirname(sys.executable) if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))
        candidates = [
            exe_dir,
            os.path.dirname(exe_dir),
            os.path.dirname(os.path.dirname(exe_dir)),
            r"C:\Games\Kenzan",
            r"C:\Games\YakuzaKenzanRecomp",
            r"C:\QuiverLanucher\Apps\RyuGaGotokuKenzan-YakuzaKenzanRecomp",
        ]
        for c in candidates:
            if os.path.isdir(os.path.join(c, "game", "PS3_GAME", "USRDIR", "bin")) or os.path.isdir(
                os.path.join(c, "PS3_GAME", "USRDIR", "bin")
            ):
                return c
        return ""

    def _build_ui(self):
        BG = "#0e1118"
        CARD = "#161b26"
        BORDER = "#283044"
        GOLD = "#e5b961"
        RED = "#d9463e"
        RED_HOVER = "#ef5a52"
        MUTED = "#94a0b8"

        # 1. Hero banner na pełną szerokość
        banner_path = get_asset_path(os.path.join("assets", "banner.jpg"))
        if os.path.isfile(banner_path):
            try:
                self._hero_img = _make_hero_banner(banner_path, width=860, height=205)
                hero_lbl = ctk.CTkLabel(self, text="", image=self._hero_img, fg_color=BG)
                hero_lbl.pack(fill="x", padx=0, pady=0)
            except Exception:
                self._hero_img = None

        if self._hero_img is None:
            hdr = ctk.CTkFrame(self, fg_color="#191318", corner_radius=0, height=76)
            hdr.pack(fill="x")
            ctk.CTkLabel(
                hdr,
                text="龍  Yakuza: Kenzan! — Polskie Spolszczenie",
                font=ctk.CTkFont("Segoe UI", 22, "bold"),
                text_color="#f8f5ee",
            ).pack(anchor="w", padx=24, pady=18)

        # Główny kontener z eleganckimi marginesami
        main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        main.pack(fill="both", expand=True, padx=24, pady=(6, 18))

        # 2. Karta wyboru folderu gry
        dir_card = ctk.CTkFrame(main, fg_color=CARD, border_color=BORDER, border_width=1, corner_radius=12)
        dir_card.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            dir_card,
            text="KROK 1  ·  Wskaż folder gry Yakuza-Kenzan-Recomp (z plikiem Kenzan Launcher.exe)",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color=GOLD,
        ).pack(anchor="w", padx=16, pady=(12, 6))

        dir_row = ctk.CTkFrame(dir_card, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 6))

        self.dir_entry = ctk.CTkEntry(
            dir_row,
            textvariable=self.game_dir_var,
            placeholder_text=r"np. C:\Games\Kenzan",
            font=ctk.CTkFont("Segoe UI", 13),
            height=38,
            fg_color="#0b0e14",
            border_color="#343f56",
            text_color="#f1f5f9",
            corner_radius=8,
        )
        self.dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.dir_entry.bind("<KeyRelease>", lambda _e: self._validate_game_dir())

        ctk.CTkButton(
            dir_row,
            text="Wybierz folder…",
            command=self._browse_dir,
            font=ctk.CTkFont("Segoe UI", 13, "bold"),
            height=38,
            width=145,
            fg_color="#263044",
            hover_color="#34425e",
            border_color="#3b4966",
            border_width=1,
            corner_radius=8,
        ).pack(side="right")

        self.dir_check_lbl = ctk.CTkLabel(
            dir_card,
            text="",
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=MUTED,
        )
        self.dir_check_lbl.pack(anchor="w", padx=16, pady=(0, 11))

        # 3. Główny przycisk instalacji + pasek akcji pobocznych
        self.btn_install = ctk.CTkButton(
            main,
            text="ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE",
            command=self._run_install,
            font=ctk.CTkFont("Segoe UI", 15, "bold"),
            height=48,
            fg_color=RED,
            hover_color=RED_HOVER,
            border_color="#f2c97d",
            border_width=1,
            corner_radius=10,
        )
        self.btn_install.pack(fill="x", pady=(0, 10))

        sub_row = ctk.CTkFrame(main, fg_color="transparent")
        sub_row.pack(fill="x", pady=(0, 12))
        sub_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="btns")

        self.btn_update = ctk.CTkButton(
            sub_row,
            text="Aktualizuj z GitHuba",
            command=self._run_update_from_github,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
            fg_color="#1c2a3e",
            hover_color="#283c59",
            border_color="#314a6e",
            border_width=1,
            text_color="#d6e7ff",
            corner_radius=8,
        )
        self.btn_update.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.btn_web = ctk.CTkButton(
            sub_row,
            text="Edytor poprawek WWW",
            command=lambda: webbrowser.open(PAGES_URL),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
            fg_color="#29231b",
            hover_color="#3c3326",
            border_color="#5c4b31",
            border_width=1,
            text_color=GOLD,
            corner_radius=8,
        )
        self.btn_web.grid(row=0, column=1, sticky="ew", padx=3)

        self.btn_restore = ctk.CTkButton(
            sub_row,
            text="Przywróć oryginał",
            command=self._run_restore,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
            fg_color="#281c22",
            hover_color="#3c2832",
            border_color="#573443",
            border_width=1,
            text_color="#fca5a5",
            corner_radius=8,
        )
        self.btn_restore.grid(row=0, column=2, sticky="ew", padx=3)

        self.btn_kofi = ctk.CTkButton(
            sub_row,
            text="Postaw kawę (Ko-fi)",
            command=lambda: webbrowser.open(KOFI_URL),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
            fg_color="#2c1d23",
            hover_color="#452933",
            border_color="#6e3a48",
            border_width=1,
            text_color="#ffb3b0",
            corner_radius=8,
        )
        self.btn_kofi.grid(row=0, column=3, sticky="ew", padx=(6, 0))

        # 4. Pasek 4 etapów instalacji + progressbar
        steps_card = ctk.CTkFrame(main, fg_color=CARD, border_color=BORDER, border_width=1, corner_radius=12)
        steps_card.pack(fill="both", expand=True)

        pills_row = ctk.CTkFrame(steps_card, fg_color="transparent")
        pills_row.pack(fill="x", padx=14, pady=(12, 8))
        pills_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="steps")

        for i, title in enumerate(["1. Czcionka PL", "2. Grafiki menu", "3. Sprite'y akcji", "4. Teksty i EBOOT"]):
            lbl = ctk.CTkLabel(
                pills_row,
                text=title,
                font=ctk.CTkFont("Segoe UI", 11, "bold"),
                fg_color="#10141e",
                text_color=MUTED,
                corner_radius=7,
                height=28,
            )
            lbl.grid(row=0, column=i, sticky="ew", padx=4)
            self.step_labels.append(lbl)

        self.progress = ctk.CTkProgressBar(
            steps_card,
            height=8,
            corner_radius=4,
            fg_color="#0b0e14",
            progress_color=GOLD,
        )
        self.progress.set(0)
        self.progress.pack(fill="x", padx=16, pady=(0, 6))

        status_row = ctk.CTkFrame(steps_card, fg_color="transparent")
        status_row.pack(fill="x", padx=16, pady=(0, 6))
        ctk.CTkLabel(
            status_row,
            textvariable=self.status_var,
            font=ctk.CTkFont("Segoe UI", 12),
            text_color="#cbd5e1",
        ).pack(side="left")

        self.log = ctk.CTkTextbox(
            steps_card,
            font=ctk.CTkFont("Consolas", 11),
            fg_color="#0a0d12",
            text_color="#cfd9ea",
            border_color="#232b3c",
            border_width=1,
            corner_radius=8,
            wrap="word",
        )
        self.log.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self._log_ui(
            f"Instalator gotowy! Źródło tłumaczeń: {get_translated_dir()}\n"
            "Wskaż folder z Yakuza-Kenzan-Recomp i kliknij „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”.\n"
        )

    def _reset_steps(self):
        for lbl in self.step_labels:
            lbl.configure(fg_color="#10141e", text_color="#94a0b8")
        self.progress.set(0)

    def _set_step_state(self, idx: int, state: str):
        if idx < 0 or idx >= len(self.step_labels):
            return
        if state == "active":
            self.step_labels[idx].configure(fg_color="#382c16", text_color="#f6d280")
        elif state == "done":
            self.step_labels[idx].configure(fg_color="#143322", text_color="#6ee7b7")

    def _log(self, msg: str):
        self.after(0, self._log_ui, msg)

    def _log_ui(self, msg: str):
        self.log.insert("end", msg)
        self.log.see("end")
        # Automatyczna aktualizacja 4 kroków postępu na podstawie komunikatów z apply_all
        if "Krok 1/4" in msg:
            self._set_step_state(0, "active")
            self.progress.set(0.15)
        elif "Krok 2/4" in msg:
            self._set_step_state(0, "done")
            self._set_step_state(1, "active")
            self.progress.set(0.40)
        elif "Krok 3/4" in msg:
            self._set_step_state(1, "done")
            self._set_step_state(2, "active")
            self.progress.set(0.65)
        elif "Krok 4/4" in msg:
            self._set_step_state(2, "done")
            self._set_step_state(3, "active")
            self.progress.set(0.85)
        elif "[SUKCES]" in msg:
            for i in range(4):
                self._set_step_state(i, "done")
            self.progress.set(1.0)

    def _set_busy(self, busy: bool, status: str = "", indeterminate: bool = False):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_install, self.btn_update, self.btn_restore):
            b.configure(state=state)
        if status:
            self.status_var.set(status)
        if busy and indeterminate:
            self.progress.configure(mode="indeterminate")
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate")
            if not busy:
                self._validate_game_dir()

    def _browse_dir(self):
        chosen = filedialog.askdirectory(title="Wybierz folder Yakuza-Kenzan-Recomp")
        if chosen:
            self.game_dir_var.set(chosen)
            self._validate_game_dir()

    def _validate_game_dir(self) -> bool:
        raw = self.game_dir_var.get().strip()
        if not raw:
            self.dir_check_lbl.configure(text="Nie wybrano jeszcze folderu gry — kliknij „Wybierz folder…”.", text_color="#f59e0b")
            return False
        patch_root, game_root, bkp_dir = resolve_game_paths(raw)
        usrdir_bin = os.path.join(patch_root, "USRDIR", "bin")
        has_usr = os.path.isdir(usrdir_bin)
        has_elf = os.path.isfile(os.path.join(game_root, "engine", "EBOOT_60.elf")) or os.path.isfile(
            os.path.join(game_root, "engine", "EBOOT_120.elf")
        )
        has_bkp = os.path.isdir(bkp_dir)
        if has_usr:
            extra = " + silnik Yakuza-Kenzan-Recomp (EBOOT_60/120)" if has_elf else " (tryb PS3_GAME / RPCS3)"
            bkp_info = " · kopia zapasowa gotowa" if has_bkp else " · kopia zapasowa utworzy się automatycznie"
            self.dir_check_lbl.configure(text=f"Wykryto grę: {patch_root}{extra}{bkp_info}", text_color="#4ade80")
            return True
        self.dir_check_lbl.configure(
            text="Nie znaleziono USRDIR/bin w tym folderze — wskaż główny katalog Yakuza-Kenzan-Recomp!",
            text_color="#f87171",
        )
        return False

    def _run_in_thread(self, fn, title: str, done_msg: str, indeterminate: bool = False):
        def worker():
            self._log(f"\n================ {title} ================\n")
            old_out, old_err = sys.stdout, sys.stderr
            stream = _GuiStream(self._log)
            sys.stdout = stream
            sys.stderr = stream
            try:
                fn()
                self._log(f"\n[OK] {done_msg}\n")
                self.after(0, lambda: messagebox.showinfo("Gotowe!", done_msg))
            except Exception as ex:
                tb = traceback.format_exc()
                self._log(f"\n[BŁĄD] {ex}\n{tb}\n")
                self.after(0, lambda e=str(ex): messagebox.showerror("Błąd", f"Wystąpił błąd:\n{e}"))
            finally:
                sys.stdout, sys.stderr = old_out, old_err
                self.after(0, lambda: self._set_busy(False, "Gotowy."))

        if not indeterminate:
            self._reset_steps()
        self._set_busy(True, f"Trwa: {title}…", indeterminate=indeterminate)
        threading.Thread(target=worker, daemon=True).start()

    def _run_install(self):
        if self.busy:
            return
        if not self._validate_game_dir():
            messagebox.showwarning("Nieprawidłowy folder", "Najpierw wybierz poprawny folder gry Yakuza-Kenzan-Recomp!")
            return
        gdir = self.game_dir_var.get().strip()
        self._run_in_thread(
            lambda: apply_all.run_all(gdir, restore=False, dry_run=False),
            "Instalacja spolszczenia Yakuza: Kenzan! PL",
            "Spolszczenie zostało zainstalowane! Możesz odpalić Kenzan Launcher i grać po polsku.",
            indeterminate=False,
        )

    def _run_restore(self):
        if self.busy:
            return
        if not self._validate_game_dir():
            messagebox.showwarning("Nieprawidłowy folder", "Najpierw wybierz poprawny folder gry Yakuza-Kenzan-Recomp!")
            return
        if not messagebox.askyesno("Przywróć oryginał", "Czy na pewno przywrócić oryginalne pliki gry z kopii zapasowej?"):
            return
        gdir = self.game_dir_var.get().strip()
        self._run_in_thread(
            lambda: apply_all.run_all(gdir, restore=True, dry_run=False),
            "Przywracanie oryginalnych plików gry",
            "Przywrócono oryginalne pliki gry z kopii zapasowej.",
            indeterminate=True,
        )

    def _run_update_from_github(self):
        if self.busy:
            return

        def worker():
            self._log(f"\n=== Pobieranie najnowszych tłumaczeń z {REPO_SLUG} ===\n")
            try:
                req = urllib.request.Request(MAIN_ZIP_URL, headers={"User-Agent": "KenzanPL-Installer"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    raw = resp.read()
                self._log(f"Pobrano paczkę ({len(raw) / (1024 * 1024):.1f} MB). Rozpakowywanie translations/…\n")
                target_root = USER_DATA_DIR
                zf = zipfile.ZipFile(io.BytesIO(raw))
                updated = 0
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    parts = member.filename.split("/", 1)
                    if len(parts) < 2:
                        continue
                    rel = parts[1]
                    if rel.startswith("translations/"):
                        dst = os.path.join(target_root, rel.replace("/", os.sep))
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        with zf.open(member) as src_f, open(dst, "wb") as dst_f:
                            shutil.copyfileobj(src_f, dst_f)
                        updated += 1
                self._log(
                    f"[OK] Zaktualizowano {updated} plików tłumaczeń w {os.path.join(target_root, 'translations')}!\n"
                    "Kliknij teraz „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”, aby wgrać je do gry.\n"
                )
                self.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Pobrano aktualizację",
                        f"Pobrano najnowsze tłumaczenia ({updated} plików) z GitHuba!\n\nKliknij teraz „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”, aby wgrać je do gry.",
                    ),
                )
            except Exception as ex:
                self._log(f"[BŁĄD] Nie udało się pobrać z GitHuba: {ex}\n")
                self.after(0, lambda e=str(ex): messagebox.showerror("Błąd aktualizacji", f"Nie udało się pobrać z GitHuba:\n{e}"))
            finally:
                self.after(0, lambda: self._set_busy(False, "Gotowy."))

        self._set_busy(True, "Pobieranie najnowszych tłumaczeń z GitHuba…", indeterminate=True)
        threading.Thread(target=worker, daemon=True).start()


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--cli-dry-run":
        apply_all.run_all(sys.argv[2], restore=False, dry_run=True)
        return
    app = KenzanInstallerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
