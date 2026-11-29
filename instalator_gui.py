"""
Graficzny Instalator Spolszczenia Like a Dragon: Kenzan! PL (YakuzaKenzanRecomp / RPCS3).
Prosty interfejs po polsku dla każdego gracza:
  - Wybór folderu z grą (z automatycznym wykrywaniem YakuzaKenzanRecomp)
  - 1-klikowa instalacja spolszczenia (czcionka PL + grafiki UI + teksty + EBOOT)
  - Automatyczna kopia zapasowa oryginału i 1-klikowe przywracanie
  - Pobieranie najnowszych zaakceptowanych poprawek prosto z GitHuba (bez git)
  - Szybki skrót do przeglądarkowego edytora poprawek społeczności
"""

import io
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser
import zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

REPO_SLUG = "wisnia87r/Yakuza-Kenzan-PL"
PAGES_URL = "https://wisnia87r.github.io/Yakuza-Kenzan-PL/"
MAIN_ZIP_URL = f"https://github.com/{REPO_SLUG}/archive/refs/heads/main.zip"

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
sys.path.insert(0, TOOLS_DIR)

from paths_config import resolve_game_paths


class KenzanInstallerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Yakuza: Kenzan! PL — Instalator Spolszczenia")
        self.root.geometry("760x600")
        self.root.minsize(680, 520)
        self.root.configure(bg="#13161e")

        self.busy = False
        self.game_dir_var = tk.StringVar(value=self._guess_game_dir())
        self.status_var = tk.StringVar(value="Wybierz folder gry YakuzaKenzanRecomp, a następnie kliknij Zainstaluj.")

        self._build_ui()
        self._validate_game_dir()

    def _guess_game_dir(self) -> str:
        # Sprawdź czy instalator jest w pobliżu folderu gry
        candidates = [
            os.path.dirname(REPO_ROOT),
            os.path.dirname(os.path.dirname(REPO_ROOT)),
            r"C:\QuiverLanucher\Apps\RyuGaGotokuKenzan-YakuzaKenzanRecomp",
            r"C:\Games\YakuzaKenzanRecomp",
        ]
        for c in candidates:
            if os.path.isdir(os.path.join(c, "game", "PS3_GAME", "USRDIR", "bin")) or os.path.isdir(
                os.path.join(c, "PS3_GAME", "USRDIR", "bin")
            ):
                return c
        return ""

    def _build_ui(self):
        bg = "#13161e"
        card = "#1b202b"
        fg = "#eef1f7"
        muted = "#9ba5ba"
        gold = "#e5b961"
        accent = "#d9463e"

        # Nagłówek
        head = tk.Frame(self.root, bg="#191318", padx=20, pady=14)
        head.pack(fill="x")
        tk.Label(
            head,
            text="龍  Yakuza: Kenzan! — Polskie Spolszczenie",
            font=("Segoe UI", 16, "bold"),
            bg="#191318",
            fg=fg,
        ).pack(anchor="w")
        tk.Label(
            head,
            text="Instalator dla projektu YakuzaKenzanRecomp (PC) oraz RPCS3 · 100% automatyczna kopia zapasowa oryginału",
            font=("Segoe UI", 9),
            bg="#191318",
            fg=muted,
        ).pack(anchor="w", pady=(2, 0))

        body = tk.Frame(self.root, bg=bg, padx=20, pady=14)
        body.pack(fill="both", expand=True)

        # Krok 1: Wybór folderu gry
        dir_card = tk.Frame(body, bg=card, padx=14, pady=12, highlightbackground="#2e3547", highlightthickness=1)
        dir_card.pack(fill="x", pady=(0, 12))

        tk.Label(
            dir_card,
            text="KROK 1: Wskaż folder z zainstalowanym YakuzaKenzanRecomp (zawierający foldery 'game' i 'engine'):",
            font=("Segoe UI", 9, "bold"),
            bg=card,
            fg=gold,
        ).pack(anchor="w", pady=(0, 6))

        row = tk.Frame(dir_card, bg=card)
        row.pack(fill="x")
        entry = tk.Entry(
            row,
            textvariable=self.game_dir_var,
            font=("Segoe UI", 10),
            bg="#0e1016",
            fg=fg,
            insertbackground=fg,
            relief="flat",
            highlightbackground="#394257",
            highlightthickness=1,
        )
        entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        entry.bind("<KeyRelease>", lambda _e: self._validate_game_dir())

        tk.Button(
            row,
            text="📂 Wybierz folder…",
            command=self._browse_dir,
            font=("Segoe UI", 9, "bold"),
            bg="#2b3346",
            fg=fg,
            activebackground="#3b455e",
            activeforeground="#fff",
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side="right")

        self.dir_check_lbl = tk.Label(dir_card, text="", font=("Segoe UI", 9), bg=card, fg=muted)
        self.dir_check_lbl.pack(anchor="w", pady=(6, 0))

        # Krok 2: Przyciski akcji
        btn_card = tk.Frame(body, bg=bg)
        btn_card.pack(fill="x", pady=(0, 12))

        self.btn_install = tk.Button(
            btn_card,
            text="🇵🇱  ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE",
            command=self._run_install,
            font=("Segoe UI", 11, "bold"),
            bg=accent,
            fg="#ffffff",
            activebackground="#ef574f",
            activeforeground="#ffffff",
            relief="flat",
            pady=11,
            cursor="hand2",
        )
        self.btn_install.pack(fill="x", pady=(0, 8))

        sub_row = tk.Frame(btn_card, bg=bg)
        sub_row.pack(fill="x")

        self.btn_update = tk.Button(
            sub_row,
            text="🔄 Pobierz najnowsze tłumaczenia z GitHuba",
            command=self._run_update_from_github,
            font=("Segoe UI", 9, "bold"),
            bg="#233044",
            fg="#cfe4ff",
            activebackground="#2f415c",
            activeforeground="#fff",
            relief="flat",
            pady=8,
            cursor="hand2",
        )
        self.btn_update.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_web = tk.Button(
            sub_row,
            text="🌐 Popraw tłumaczenie (Edytor WWW)",
            command=lambda: webbrowser.open(PAGES_URL),
            font=("Segoe UI", 9, "bold"),
            bg="#2b2720",
            fg=gold,
            activebackground="#3e3729",
            activeforeground="#fff",
            relief="flat",
            pady=8,
            cursor="hand2",
        )
        self.btn_web.pack(side="left", fill="x", expand=True, padx=3)

        self.btn_restore = tk.Button(
            sub_row,
            text="↺ Przywróć oryginał",
            command=self._run_restore,
            font=("Segoe UI", 9),
            bg="#2a1f24",
            fg="#fca5a5",
            activebackground="#3d2a32",
            activeforeground="#fff",
            relief="flat",
            pady=8,
            padx=12,
            cursor="hand2",
        )
        self.btn_restore.pack(side="right", padx=(6, 0))

        # Pasek postępu i log
        self.progress = ttk.Progressbar(body, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 6))

        tk.Label(body, textvariable=self.status_var, font=("Segoe UI", 9), bg=bg, fg=muted).pack(anchor="w", pady=(0, 4))

        self.log = scrolledtext.ScrolledText(
            body,
            font=("Consolas", 9),
            bg="#0c0e13",
            fg="#d8e0ef",
            insertbackground="#fff",
            relief="flat",
            highlightbackground="#2c3345",
            highlightthickness=1,
            height=13,
        )
        self.log.pack(fill="both", expand=True)
        self._log("Gotowy! Wskaż folder z YakuzaKenzanRecomp i kliknij „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”.\n")

    def _log(self, msg: str):
        self.root.after(0, self._log_ui, msg)

    def _log_ui(self, msg: str):
        self.log.insert("end", msg)
        self.log.see("end")

    def _set_busy(self, busy: bool, status: str = ""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_install, self.btn_update, self.btn_restore):
            b.configure(state=state)
        if status:
            self.status_var.set(status)
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()
            self._validate_game_dir()

    def _browse_dir(self):
        chosen = filedialog.askdirectory(title="Wybierz folder YakuzaKenzanRecomp")
        if chosen:
            self.game_dir_var.set(chosen)
            self._validate_game_dir()

    def _validate_game_dir(self) -> bool:
        raw = self.game_dir_var.get().strip()
        if not raw:
            self.dir_check_lbl.configure(text="⚠ Nie wybrano jeszcze folderu gry.", fg="#f59e0b")
            return False
        patch_root, game_root, bkp_dir = resolve_game_paths(raw)
        usrdir_bin = os.path.join(patch_root, "USRDIR", "bin")
        has_usr = os.path.isdir(usrdir_bin)
        has_elf = os.path.isfile(os.path.join(game_root, "engine", "EBOOT_60.elf")) or os.path.isfile(
            os.path.join(game_root, "engine", "EBOOT_120.elf")
        )
        has_bkp = os.path.isdir(bkp_dir)
        if has_usr:
            extra = " + wykryto silnik YakuzaKenzanRecomp (EBOOT_60/120)" if has_elf else " (tryb PS3_GAME / RPCS3)"
            bkp_info = " · kopia zapasowa istnieje ✓" if has_bkp else " · kopia utworzy się automatycznie"
            self.dir_check_lbl.configure(text=f"✅ Wykryto grę w: {patch_root}{extra}{bkp_info}", fg="#4ade80")
            return True
        self.dir_check_lbl.configure(
            text="❌ W tym folderze nie ma podfolderu USRDIR/bin. Wybierz główny folder YakuzaKenzanRecomp!",
            fg="#f87171",
        )
        return False

    def _run_subprocess(self, args: list, title: str, done_msg: str):
        def worker():
            self._log(f"\n================ {title} ================\n")
            try:
                proc = subprocess.Popen(
                    args,
                    cwd=REPO_ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                for line in proc.stdout:
                    self._log(line)
                rc = proc.wait()
                if rc == 0:
                    self._log(f"\n✅ {done_msg}\n")
                    self.root.after(0, lambda: messagebox.showinfo("Sukces", done_msg))
                else:
                    self._log(f"\n❌ Operacja zakończyła się błędem (kod {rc}).\n")
                    self.root.after(0, lambda: messagebox.showerror("Błąd", f"Wystąpił błąd (kod {rc}). Sprawdź log w oknie."))
            except Exception as ex:
                self._log(f"\n❌ Wyjątek: {ex}\n")
                self.root.after(0, lambda: messagebox.showerror("Błąd", str(ex)))
            finally:
                self.root.after(0, lambda: self._set_busy(False, "Gotowy."))

        self._set_busy(True, f"Trwa: {title}…")
        threading.Thread(target=worker, daemon=True).start()

    def _run_install(self):
        if self.busy:
            return
        if not self._validate_game_dir():
            messagebox.showwarning("Nieprawidłowy folder", "Najpierw wybierz poprawny folder gry YakuzaKenzanRecomp!")
            return
        script = os.path.join(TOOLS_DIR, "apply_all.py")
        self._run_subprocess(
            [sys.executable, "-u", script, "--game-dir", self.game_dir_var.get().strip()],
            "Instalacja spolszczenia Yakuza: Kenzan! PL",
            "Spolszczenie zostało zainstalowane! Możesz uruchomić grę.",
        )

    def _run_restore(self):
        if self.busy:
            return
        if not self._validate_game_dir():
            messagebox.showwarning("Nieprawidłowy folder", "Najpierw wybierz folder gry YakuzaKenzanRecomp!")
            return
        if not messagebox.askyesno("Przywróć oryginał", "Czy na pewno przywrócić oryginalne pliki gry z kopii zapasowej?"):
            return
        script = os.path.join(TOOLS_DIR, "apply_all.py")
        self._run_subprocess(
            [sys.executable, "-u", script, "--game-dir", self.game_dir_var.get().strip(), "--restore"],
            "Przywracanie oryginalnych plików gry",
            "Przywrócono oryginalne pliki gry z kopii zapasowej.",
        )

    def _run_update_from_github(self):
        if self.busy:
            return

        def worker():
            self._log(f"\n=== Pobieranie najnowszych tłumaczeń z {REPO_SLUG} ===\n")
            try:
                req = urllib.request.Request(MAIN_ZIP_URL, headers={"User-Agent": "KenzanPL-Installer"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                self._log(f"Pobrano paczkę ({len(raw) / (1024*1024):.1f} MB). Rozpakowywanie translations/…\n")
                zf = zipfile.ZipFile(io.BytesIO(raw))
                updated = 0
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    parts = member.filename.split("/", 1)
                    if len(parts) < 2:
                        continue
                    rel = parts[1]
                    if rel.startswith("translations/") or rel.startswith("tools/"):
                        dst = os.path.join(REPO_ROOT, rel.replace("/", os.sep))
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        with zf.open(member) as src_f, open(dst, "wb") as dst_f:
                            shutil.copyfileobj(src_f, dst_f)
                        updated += 1
                self._log(f"✅ Zaktualizowano {updated} plików z GitHuba! Teraz kliknij „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”, aby wgrać je do gry.\n")
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Pobrano aktualizację",
                        f"Pobrano najnowsze tłumaczenia ({updated} plików) z GitHuba!\n\nKliknij teraz „ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE”, aby wgrać je do gry.",
                    ),
                )
            except Exception as ex:
                self._log(f"❌ Nie udało się pobrać z GitHuba: {ex}\n")
                self.root.after(0, lambda: messagebox.showerror("Błąd aktualizacji", f"Nie udało się pobrać z GitHuba:\n{ex}"))
            finally:
                self.root.after(0, lambda: self._set_busy(False, "Gotowy."))

        self._set_busy(True, "Pobieranie najnowszych tłumaczeń z GitHuba…")
        threading.Thread(target=worker, daemon=True).start()


def main():
    root = tk.Tk()
    KenzanInstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
