# Final Tester

**Szybkie testy końcowe laptopa po naprawie, zakończone raportem PDF.**
Jeden program na pendrive: uruchamiasz, klikasz w ikony i po kilku minutach wiesz, czy laptop jest sprawny.

![Okno główne Final Tester](docs/zrzut-ekranu.png)

## Pobieranie

Najnowszą wersję pobierzesz z zakładki [Releases](https://github.com/artekw/final-tester/releases):

- **Windows**: `FinalTester.exe`
- **Linux**: `FinalTester-linux` (uruchom przez `sudo ./FinalTester-linux`, wtedy program sprawdzi też kondycję dysku i kości RAM)

Program nie wymaga instalacji. Wystarczy skopiować go na pendrive i uruchomić na testowanym laptopie.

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
| 🧠 | **CPU** | Obciąża procesor przez 20 sekund i sprawdza, czy liczy bez błędów |
| 💾 | **RAM** | Sprawdza pamięć wzorcami testowymi |
| 🗄️ | **Dysk** | Sprawdza kondycję i zużycie dysku oraz mierzy szybkość zapisu |
| 🔋 | **Bateria** | Pokazuje, ile zostało z fabrycznej pojemności (poniżej 60% = błąd) |
| 🔌 | **Zasilacz** | Odłączasz i podłączasz zasilacz, a program sprawdza, czy bateria się ładuje |
| 🌐 | **LAN** | Wpinasz kabel sieciowy, a program sprawdza połączenie i jego prędkość |
| 📶 | **Wi-Fi** | Sprawdza, czy karta widzi sieci, jaki jest sygnał i czy działa internet |
| ⌨️ | **Klawiatura** | Naciskasz każdy klawisz, a sprawdzone klawisze robią się zielone na ekranie |
| 🖐️ | **Touchpad** | Przesuwasz palcem po polach, klikasz lewym i prawym przyciskiem i przewijasz |
| 🖥️ | **Ekran** | Ekran wyświetla kolejne kolory, a ty szukasz martwych pikseli i przebarwień |
| 🔗 | **Porty USB** | Wkładasz pendrive po kolei do każdego portu |
| 📷 | **Kamera** | Widzisz podgląd na żywo i oceniasz obraz |
| 🔊 | **Dźwięk** | Słuchasz próbki z lewego i prawego głośnika |
| 🎙️ | **Mikrofon** | Mówisz, a twój głos słychać na żywo z głośników |

## Raport

Raporty trafiają do folderu **„FinalTester Raporty”** obok programu. Nazwa pliku zawiera numer naprawy (albo numer seryjny laptopa) i datę.
W raporcie są dane laptopa, wynik każdego testu ze szczegółami i ogólny werdykt: **POZYTYWNY** albo **NEGATYWNY**. Pominięty test nie psuje wyniku.

Program nie zostawia na laptopie żadnych plików z testów.
