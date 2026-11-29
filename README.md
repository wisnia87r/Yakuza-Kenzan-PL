# 龍 Like a Dragon: Kenzan! (Yakuza: Kenzan!) — Polskie Spolszczenie

Kompletne, społecznościowe spolszczenie **Like a Dragon: Kenzan! (*Ryu ga Gotoku Kenzan!*, PS3 / PC przez YakuzaKenzanRecomp)** z pełną obsługą polskich znaków diakrytycznych (`ą ć ę ł ń ó ś ź ż`), przetłumaczonym interfejsem graficznym oraz otwartym edytorem WWW do zgłaszania poprawek!

> 🌐 **[OTWÓRZ EDYTOR SPOLSZCZENIA W PRZEGLĄDARCE (popraw tłumaczenie bez instalowania czegokolwiek!)](https://wisnia87r.github.io/Yakuza-Kenzan-PL/)**

---

## ✨ Co zawiera spolszczenie?

* **100% przetłumaczonej zawartości (ponad 42 400 linii tekstu):**
  * Wszystkie **159 przerywników filmowych** (napisy),
  * Wszystkie **1 672 pliki dialogowe** fabuły głównej i zadań pobocznych (z poprawionymi formami męskimi i żeńskimi!),
  * **1 064** uliczne chmurki NPC oraz napisy 3D w świecie gry,
  * Menu główne, menu pauzy, ekwipunek, umiejętności, przedmioty, broń, **151 haseł Słownika**, **113 listów**, samouczki walki, sklepy, kowal, wyścigi żółwi, karuta, shogi i objawienia,
  * **Natywna polska czcionka** z poprawnym kerningiem proporcjonalnym (VWF),
  * **Przetłumaczone grafiki UI** (ekran tytułowy, `NACIŚNIJ PRZYCISK START`, menu pauzy, `△ Słownik`, 49 ikon akcji typu `Mów`, `Wejdź`, `Otwórz`, `Kup`, `Wróć`, `POMIŃ`).
* **Bezpieczne i legalne:** repozytorium **nie zawiera żadnych oryginalnych plików gry firmy SEGA**. Instalator nakłada tłumaczenie lokalnie na Twoją kopię gry i automatycznie tworzy pełną kopię zapasową oryginału.

---

## 📖 Instrukcja instalacji krok po kroku (PC — YakuzaKenzanRecomp)

Ten poradnik jest napisany maksymalnie prosto — **krok po kroku**, nawet jeśli nigdy wcześniej nie instalowałeś żadnych modów ani skryptów.

### Co musisz mieć wcześniej?
1. Zainstalowany i działający projekt **YakuzaKenzanRecomp** na PC z wgraną **angielską łatką tłumaczeniową** (spolszczenie bazuje na angielskiej wersji `BLJM60064`, w której są już poszerzone tablice tekstów i włączony proporcjonalny font).
   * Twój folder gry wygląda mniej więcej tak:
     ```text
     RyuGaGotokuKenzan-YakuzaKenzanRecomp\
     ├── engine\          (tu są pliki EBOOT_60.elf oraz EBOOT_120.elf)
     ├── game\
     │   └── PS3_GAME\
     │       └── USRDIR\  (tu są pliki gry: bin\, EBOOT.BIN itd.)
     └── ...
     ```
2. **Python 3.10 lub nowszy** (darmowy, instaluje się w 30 sekund):
   * Pobierz ze strony: **https://www.python.org/downloads/**
   * ⚠️ **BARDZO WAŻNE:** Na samym dole pierwszego ekranu instalatora Pythona **KONIECZNIE ZAZNACZ** kratkę:
     > ✅ **`Add python.exe to PATH`**
   * Potem kliknij **Install Now** i poczekaj do końca.

---

### Krok 1: Pobierz spolszczenie z GitHuba
1. Na górze tej strony kliknij zielony przycisk **`<> Code`**.
2. Kliknij **`Download ZIP`**.
3. Rozpakuj pobrany plik `Yakuza-Kenzan-PL-main.zip` w dowolne miejsce (np. na Pulpit albo obok folderu z grą — **nie uruchamiaj plików prosto ze środka spakowanego ZIP-a!**).

### Krok 2: Uruchom graficzny instalator (1 kliknięcie!)
1. Wejdź do rozpakowanego folderu `Yakuza-Kenzan-PL-main`.
2. Kliknij dwukrotnie plik:
   > **`Zainstaluj_Spolszczenie.bat`**
3. Przy pierwszym uruchomieniu skrypt sam doinstaluje małą bibliotekę graficzną (`Pillow`), a po kilku sekundach otworzy się **okno Instalatora Spolszczenia po polsku**.

### Krok 3: Wskaż folder z grą i kliknij „Zainstaluj”
1. W oknie instalatora kliknij przycisk **`📂 Wybierz folder…`**.
2. Wskaż swój główny folder **`YakuzaKenzanRecomp`** (ten, w którym znajdują się podfoldery `game` i `engine`).
   * Pod paskiem pojawi się zielony napis: **`✅ Wykryto grę w: ... + wykryto silnik YakuzaKenzanRecomp`**.
3. Kliknij duży czerwony przycisk:
   > **`🇵🇱 ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE`**
4. Poczekaj ok. **15–30 sekund**, aż pasek skończy pracę i wyskoczy komunikat **„Sukces”**.
   * Instalator automatycznie wykonał pełną kopię zapasową oryginalnych plików w folderze `_kopia_oryginalu_Kenzan_PL` wewnątrz katalogu gry!
5. **Gotowe!** Odpal grę przez YakuzaKenzanRecomp tak jak zwykle — cała gra jest już po polsku!

---

### 🔄 Jak zaktualizować spolszczenie, gdy pojawią się nowe poprawki?
Nie musisz ponownie pobierać ZIP-a ze strony!
1. Otwórz ponownie **`Zainstaluj_Spolszczenie.bat`**.
2. Kliknij **`🔄 Pobierz najnowsze tłumaczenia z GitHuba`**.
3. Następnie kliknij **`🇵🇱 ZAINSTALUJ / ZAKTUALIZUJ SPOLSZCZENIE`**.

### ↺ Jak wrócić do oryginalnej wersji (odinstalować spolszczenie)?
1. Otwórz **`Zainstaluj_Spolszczenie.bat`**.
2. Kliknij **`↺ Przywróć oryginał`** — wszystkie zmodyfikowane pliki gry i `EBOOT` wrócą do stanu sprzed instalacji.

---

## 🛠 Najczęstsze problemy (FAQ)

* **„Nie znaleziono Pythona w systemie”**
  → Odinstaluj i zainstaluj ponownie Pythona ze strony [python.org](https://www.python.org/downloads/), pamiętając o zaznaczeniu **`Add python.exe to PATH`** na pierwszym ekranie!
* **„W tym folderze nie ma podfolderu USRDIR/bin”**
  → Wskaż folder nadrzędny `YakuzaKenzanRecomp` albo bezpośrednio podfolder `game\PS3_GAME`.
* **„Windows SmartScreen zablokował plik `.bat`”**
  → Kliknij **„Więcej informacji” → „Uruchom mimo to”** (plik `.bat` to zwykły tekst — możesz go otworzyć w Notatniku i sprawdzić każdą linijkę).
* **„W grze dalej mam po angielsku!”**
  → Upewnij się, że w instalatorze wskazałeś dokładnie ten folder `YakuzaKenzanRecomp`, z którego uruchamiasz grę (a nie zapasową kopię gry na innym dysku).

---

## 🤝 Jak pomóc poprawiać tłumaczenie? (Zero programowania!)

Zauważyłeś podczas gry literówkę, złą formę osobową (np. kobieta mówi w rodzaju męskim) albo dziwnie brzmiące zdanie? Możesz to poprawić w **30 sekund prosto w przeglądarce**:

1. Wejdź na stronę edytora:
   > 🌐 **https://wisnia87r.github.io/Yakuza-Kenzan-PL/**
2. Wpisz w wyszukiwarkę fragment zdania z gry (po polsku lub angielsku) albo imię postaci.
3. Kliknij **`✏ Popraw`**, wpisz lepszą wersję i sprawdź **podgląd w ramce dialogowej z gry** (edytor sam pilnuje limitu 3 linii i kolorowych tagów `<Color:...>`!).
4. Kliknij **`💾 Zapisz do listy poprawek`** (możesz poprawić jedną albo kilkadziesiąt linijek za jednym razem).
5. Kliknij u góry **`📤 Wyślij poprawki` → `🚀 Wyślij do akceptacji na GitHub`**.
6. Otworzy się gotowe zgłoszenie na GitHubie — kliknij zielone **`Submit new issue`** (wymaga darmowego konta GitHub).
7. Gdy opiekun projektu (`wisnia87r`) sprawdzi i zaakceptuje Twoje poprawki, **automatycznie trafią one do głównego repozytorium** i będą dostępne dla wszystkich graczy!

---

## 🔐 Ściągawka dla opiekuna repozytorium (`wisnia87r`)

### Pierwsze wypchnięcie repozytorium i włączenie strony WWW (jednorazowo):
1. Utwórz puste repozytorium **`Yakuza-Kenzan-PL`** (Public) na `https://github.com/new` (bez zaznaczania README/.gitignore).
2. Wypchnij przygotowany lokalnie folder `Yakuza-Kenzan-PL`:
   ```powershell
   cd Yakuza-Kenzan-PL
   git remote add origin https://github.com/wisnia87r/Yakuza-Kenzan-PL.git
   git push -u origin main
   ```
3. Włącz **GitHub Pages**: wejdź w **Settings → Pages → Build and deployment → Source: `GitHub Actions`**. Po ok. 30 sekundach edytor zadziała pod adresem **`https://wisnia87r.github.io/Yakuza-Kenzan-PL/`**!
4. Sprawdź uprawnienia **Actions**: wejdź w **Settings → Actions → General → Workflow permissions** i zaznacz **`Read and write permissions`** → Save.
5. Utwórz (opcjonalnie) zieloną etykietę **`zaakceptowane`** w zakładce **Issues → Labels**.

### Jak akceptować poprawki od społeczności (1 kliknięcie!):
1. Otwórz nowe zgłoszenie w zakładce **Issues** — zobaczysz czytelną tabelkę **PRZED → PO**.
2. Jeśli poprawki są w porządku:
   * dodaj zgłoszeniu etykietę **`zaakceptowane`** (z prawej strony pod *Labels*) **ALBO** napisz w komentarzu `/akceptuj`.
3. **GitHub Action zrobi całą resztę automatycznie:**
   * sprawdzi, że to Ty zatwierdziłeś (obcy nie mogą uruchomić scalania!),
   * zwaliduje tagi, kodowanie i limity gry,
   * zapisze poprawki w `translations/`,
   * przebuduje bazę strony WWW (`docs/data/`),
   * zacommituje do `main` z podziękowaniem dla autora, zamknie Issue i zaktualizuje stronę GitHub Pages!

---

## 📜 Licencja i zastrzeżenie prawne
* Narzędzia oraz pliki polskiego tłumaczenia udostępniane są na licencji **MIT**.
* *Ryu ga Gotoku Kenzan! / Like a Dragon: Kenzan!* jest własnością firmy **SEGA / Ryu Ga Gotoku Studio**. To nieoficjalny projekt fanowski i nie zawiera żadnych plików gry objętych prawem autorskim.
