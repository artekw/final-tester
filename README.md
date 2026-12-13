# Final Tester

Testy końcowe laptopa na Windows: klawiatura, ekran, kamera, RAM, CPU, Wi-Fi + raport PDF.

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
| Klawiatura | Wizualna klawiatura, wciśnięte klawisze zielenieją | wszystkie wciśnięte (lub operator zatwierdzi brakujące) |
| Ekran | Pełny ekran w kolorach R/G/B/biały/czarny/szary (klik/spacja) | operator potwierdzi brak martwych pikseli |
| Kamera | Podgląd na żywo, SPACJA = OK, ESC = błąd; zdjęcie trafia do raportu | jest obraz i operator wcisnął SPACJĘ |
| RAM | Zapis/odczyt do 1 GB wzorcami 55/AA/00/FF, lista modułów | brak błędów wzorców |
| CPU | 20 s obciążenia wszystkich wątków SHA-256 z weryfikacją wyników | 0 błędów obliczeń |
| Wi-Fi | Karta, widoczne sieci, SSID, sygnał, internet | karta widzi sieci lub jest połączona |

Raport: `Dokumenty\FinalTester\raport_<nr seryjny>_<data>.pdf` (otwiera się automatycznie).
Pojedynczy test: zaznacz w tabeli i dwuklik.
