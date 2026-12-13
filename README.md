# Final Tester

Testy końcowe laptopa na Windows: klawiatura, touchpad, ekran, kamera, dźwięk, mikrofon, bateria, RAM, CPU, Wi-Fi + raport PDF.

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
Wynik: `dist\FinalTester.exe`.

## Testy
| Test | Co robi | Zaliczony gdy |
|---|---|---|
| Klawiatura | Wizualna klawiatura z blokiem numerycznym (do odznaczenia), wciśnięte klawisze zielenieją | wszystkie wciśnięte (lub operator zatwierdzi brakujące) |
| Touchpad | Przejechanie po 12 polach, klik lewy/prawy, przewijanie dwoma palcami (odłącz mysz USB) | wszystko wykonane (lub operator zatwierdzi) |
| Dźwięk | Ton 440 Hz z lewego, potem 660 Hz z prawego głośnika | operator potwierdzi oba kanały bez trzasków |
| Mikrofon | Nagranie 4 s mowy, pomiar poziomu i odtworzenie | poziom ≥ -40 dBFS (`MIN_MIC_DB`) i operator potwierdzi wyraźne nagranie |
| Bateria | Naładowanie, zasilacz, pojemność obecna vs fabryczna i cykle (`powercfg /batteryreport`) | kondycja ≥ 60% (`MIN_HEALTH`) |
| Ekran | Pełny ekran w kolorach R/G/B/biały/czarny/szary (klik/spacja) | operator potwierdzi brak martwych pikseli |
| Kamera | Podgląd na żywo, SPACJA = OK, ESC = błąd; zdjęcie trafia do raportu | jest obraz i operator wcisnął SPACJĘ |
| RAM | Zapis/odczyt do 1 GB wzorcami 55/AA/00/FF, lista modułów | brak błędów wzorców |
| CPU | 20 s obciążenia wszystkich wątków SHA-256 z weryfikacją wyników | 0 błędów obliczeń |
| Wi-Fi | Karta, widoczne sieci, SSID, sygnał, internet | karta widzi sieci lub jest połączona |

Raport: `Dokumenty\FinalTester\raport_<nr naprawy>_<nr seryjny>_<data>.pdf` (otwiera się automatycznie).
Pojedynczy test: zaznacz w tabeli i dwuklik.
