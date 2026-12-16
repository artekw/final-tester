# Final Tester

Testy końcowe laptopa na Windows i Linuksie: klawiatura, touchpad, ekran, kamera, dźwięk, mikrofon, bateria, RAM, CPU, Wi-Fi, LAN + raport PDF.

## Uruchomienie
```
pip install -r requirements.txt
python tester.py
```

## Plik .exe (do noszenia na pendrive)
```
pip install pyinstaller
pyinstaller --onefile --windowed --name FinalTester tester.py
```
Wynik: `dist\FinalTester.exe`. Gotowy plik buduje też GitHub Actions przy każdym pushu (zakładka Actions → build-exe → Artifacts).

## Linux
CI buduje też plik `FinalTester` dla Linuksa (artefakt FinalTester-linux). Najlepiej uruchamiać jako root (`sudo ./FinalTester`): SMART dysku, moduły RAM i numer seryjny wymagają roota. Bez roota dysk ma test podstawowy (lista dysków i zapis), a moduły RAM są pomijane. Potrzebne programy systemowe: `smartmontools` (dysk), `network-manager` / `nmcli` (Wi-Fi), `libportaudio2` (dźwięk, mikrofon), sesja X11 (pod Waylandem test klawiatury może nie widzieć wszystkich klawiszy).

## Testy
| Test | Co robi | Zaliczony gdy |
|---|---|---|
| Klawiatura | Wizualna klawiatura z blokiem numerycznym (do odznaczenia), wciśnięte klawisze zielenieją | wszystkie wciśnięte (lub operator zatwierdzi brakujące) |
| Touchpad | Przejechanie po 12 polach, klik lewy/prawy, przewijanie dwoma palcami (odłącz mysz USB) | wszystko wykonane (lub operator zatwierdzi) |
| Dźwięk | Ton 440 Hz z lewego, potem 660 Hz z prawego głośnika | operator potwierdzi oba kanały bez trzasków |
| Mikrofon | Nagranie 4 s mowy, pomiar poziomu i odtworzenie | poziom ≥ -40 dBFS (`MIN_MIC_DB`) i operator potwierdzi wyraźne nagranie |
| Porty USB | Operator podaje liczbę portów i wkłada pendrive po kolei do każdego; program wykrywa włożenie i wyjęcie | wszystkie porty wykryły pendrive |
| Bateria | Naładowanie, zasilacz, pojemność obecna vs fabryczna i cykle (`powercfg /batteryreport`) | kondycja ≥ 60% (`MIN_HEALTH`) |
| Ekran | Pełny ekran w kolorach R/G/B/biały/czarny/szary (klik/spacja) | operator potwierdzi brak martwych pikseli |
| Kamera | Podgląd na żywo, SPACJA = OK, ESC = błąd | jest obraz i operator wcisnął SPACJĘ |
| Zasilacz | Odłącz i podłącz zasilacz; program wykrywa oba zdarzenia i sprawdza, czy bateria się ładuje (gdy Windows nie potwierdzi, pyta operatora) | wykryte odłączenie, podłączenie i ładowanie (lub pełna bateria) |
| Dysk | Stan SMART dysków (zdrowie, zużycie SSD, godziny pracy, błędy odczytu) i zapis 512 MB z pomiarem szybkości | stan Healthy, zużycie < 80% (`MAX_DISK_WEAR`), 0 błędów |
| RAM | Zapis/odczyt do 1 GB wzorcami 55/AA/00/FF, lista modułów | brak błędów wzorców |
| CPU | 20 s obciążenia wszystkich wątków SHA-256 z weryfikacją wyników | 0 błędów obliczeń |
| Wi-Fi | Karta, widoczne sieci, SSID, sygnał, internet | karta widzi sieci lub jest połączona |
| LAN | Wykrywa przewodową kartę sieciową, czeka na podłączenie kabla, podaje prędkość linku i czy DHCP przydzielił adres (czeka do 10 s, sam adres nie trafia do raportu) | jest link na porcie LAN |

Raport: `FinalTester Raporty\raport_<nr naprawy, a gdy go brak nr seryjny>_<data>.pdf` w folderze obok FinalTester.exe (otwiera się automatycznie).
Okno główne to siatka kafelków z ikonami. Kolor kafelka = wynik (zielony OK, czerwony błąd, żółty pominięty), szczegóły pokazują się pod siatką po najechaniu na kafelek.
Wybór testów: ptaszek „w kolejce” na kafelku (przycisk „Zaznacz wszystkie / żaden”). „Uruchom wybrane” wykonuje tylko zaznaczone, raport i wynik obejmują tylko je. Wybór zapamiętuje się w `FinalTester Raporty\wybrane_testy.json`.
Pojedynczy test: kliknij jego ikonę.
Przed każdym testem w trybie „Uruchom wybrane” pojawia się okno Start / Pomiń / Przerwij (Enter = Start). Pominięty test ma w raporcie wynik POMINIĘTY i nie zmienia wyniku na negatywny.
„Uruchom niezaliczone” powtarza tylko wybrane testy z błędem, pominięte i niewykonane, a potem generuje raport.
Na laptopie nie zostają pliki z testów: raport baterii i plik próbny dysku są kasowane od razu, nagranie z mikrofonu jest tylko w pamięci.
Sprawdzenie logiki bez sprzętu: `python test_logic.py`.
