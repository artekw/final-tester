# Final Tester – wersja Rust (próbna)

Port `tester.py` na Rust, bez testu kamery. Działa na Windows i Linuksie.

```
cargo test --release     # logika bez sprzętu (odpowiednik test_logic.py)
cargo build --release    # target/release/FinalTester(.exe)
```
Gotowe pliki buduje GitHub Actions (workflow `rust-build`, zakładka Artifacts).

Różnice względem wersji w Pythonie:
- Bez kamery.
- Jedno okno: testy otwierają się w nim zamiast w osobnych okienkach. Pojedynczy test = przycisk „Uruchom” w wierszu.
- Bateria: pojemność i cykle z API systemu (bez `powercfg`), stan ładowania tak samo na Windows i Linux.
- Linux: dysk przez `lsblk` + `smartctl` (stan SMART wymaga roota), Wi-Fi przez `nmcli`, nr seryjny z DMI (też root).
  Potrzebne biblioteki: `libasound2`, `libxkbcommon-x11-0`, czcionki DejaVu (raport PDF).
- Raport PDF ma osadzone całe czcionki, więc waży ok. 2–4 MB.
