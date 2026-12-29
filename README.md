# Final Tester

**Szybkie testy końcowe laptopa po naprawie, zakończone raportem PDF.**
Jeden program na pendrive: uruchamiasz, klikasz w ikony i po kilku minutach wiesz, czy laptop jest sprawny.

![Okno główne Final Tester](docs/okno.png)

## Pobieranie

Najnowszą wersję pobierzesz z zakładki [Releases](https://github.com/artekw/final-tester/releases):

- **Windows**: `FinalTester.exe`
- **Linux**: `FinalTester-linux` (uruchom przez `sudo ./FinalTester-linux`, wtedy program sprawdzi też kondycję dysku i kości RAM)

Program nie wymaga instalacji. Wystarczy skopiować go na pendrive i uruchomić na testowanym laptopie.

> **Windows może ostrzegać, że to wirus. To fałszywy alarm.**
> Program nie ma podpisu cyfrowego i jest spakowany w jeden plik, więc Windows Defender lub SmartScreen czasem go blokuje. Program jest budowany automatycznie na GitHubie z kodu dostępnego w tym repozytorium.
> Jeśli zobaczysz okno „System Windows ochronił ten komputer”, kliknij **Więcej informacji**, a potem **Uruchom mimo to**. Jeśli Defender usunie plik, przywróć go w **Zabezpieczenia Windows → Ochrona przed wirusami i zagrożeniami → Historia ochrony**.

## Jak używać

1. Wpisz swoje imię (operator) i numer naprawy.
2. **Kliknij ikonę**, żeby uruchomić jeden test, albo **„Uruchom wybrane”**, żeby przejść kolejno przez wszystkie testy z ptaszkiem „w kolejce”.
3. Przed każdym testem w kolejce możesz wybrać **Start**, **Pomiń** albo **Przerwij**.
4. Kolor kafelka pokazuje wynik:
   🟩 zaliczony  🟥 błąd  🟨 pominięty.
   Po najechaniu myszą na kafelek pod siatką pojawiają się szczegóły.
5. Na koniec program sam zapisuje i otwiera **raport PDF**.

„Uruchom niezaliczone” powtarza tylko testy z błędem i te jeszcze niewykonane. Program zapamiętuje, które testy masz zaznaczone.

## Co jest sprawdzane

| | Test | Co robisz / co robi program |
|---|---|---|
| <img src="icons/cpu.png" width="32"> | **CPU** | Obciąża procesor przez 20 sekund i sprawdza, czy liczy bez błędów |
| <img src="icons/ram.png" width="32"> | **RAM** | Sprawdza pamięć wzorcami testowymi |
| <img src="icons/disk.png" width="32"> | **Dysk** | Sprawdza kondycję i zużycie dysku oraz mierzy szybkość zapisu |
| <img src="icons/bat.png" width="32"> | **Bateria** | Pokazuje, ile zostało z fabrycznej pojemności (poniżej 60% = błąd) |
| <img src="icons/chg.png" width="32"> | **Zasilacz** | Odłączasz i podłączasz zasilacz, a program sprawdza, czy bateria się ładuje |
| <img src="icons/lan.png" width="32"> | **LAN** | Wpinasz kabel sieciowy, a program sprawdza połączenie i jego prędkość |
| <img src="icons/wifi.png" width="32"> | **Wi-Fi** | Sprawdza, czy karta widzi sieci, jaki jest sygnał i czy działa internet |
| <img src="icons/kbd.png" width="32"> | **Klawiatura** | Naciskasz każdy klawisz, a sprawdzone klawisze robią się zielone na ekranie |
| <img src="icons/tp.png" width="32"> | **Touchpad** | Przesuwasz palcem po polach, klikasz lewym i prawym przyciskiem i przewijasz |
| <img src="icons/scr.png" width="32"> | **Ekran** | Ekran wyświetla kolejne kolory, a ty szukasz martwych pikseli i przebarwień |
| <img src="icons/usb.png" width="32"> | **Porty USB** | Wkładasz pendrive po kolei do każdego portu |
| <img src="icons/cam.png" width="32"> | **Kamera** | Widzisz podgląd na żywo i oceniasz obraz |
| <img src="icons/snd.png" width="32"> | **Dźwięk** | Słuchasz próbki z lewego i prawego głośnika |
| <img src="icons/mic.png" width="32"> | **Mikrofon** | Mówisz, a twój głos słychać na żywo z głośników |

## Raport

Raporty trafiają do folderu **„FinalTester Raporty”** obok programu. Nazwa pliku zawiera numer naprawy (albo numer seryjny laptopa) i datę.
W raporcie są dane laptopa (także model, przekątna, rozdzielczość i częstotliwość odświeżania matrycy odczytane z EDID), wynik każdego testu ze szczegółami i ogólny werdykt: **POZYTYWNY** albo **NEGATYWNY**. Pominięty test nie psuje wyniku.

Program nie zostawia na laptopie żadnych plików z testów.
