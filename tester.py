"""Final Tester - testy końcowe laptopa (Windows i Linux) z raportem PDF."""
import ctypes, datetime, hashlib, json, math, multiprocessing as mp, os, re, socket
import glob, queue, shlex, shutil, subprocess, sys, tempfile, threading, time, wave
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import cv2, psutil
from fpdf import FPDF

# raporty obok FinalTester.exe (przy --onefile __file__ wskazuje folder tymczasowy, więc sys.executable)
OUT = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
                   "FinalTester Raporty")
WIN = sys.platform == "win32"
ROOT = not WIN and os.geteuid() == 0
# pliki robocze na dysku systemowym, nie na pendrive z programem (/tmp bywa w RAM, więc /var/tmp)
TMP = tempfile.gettempdir() if WIN else "/var/tmp"


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="oem" if WIN else None,
                              errors="replace", timeout=30,
                              creationflags=0x08000000 if WIN else 0).stdout.strip()
    except Exception:
        return ""


def ps(cmd):
    return run("powershell", "-NoProfile", "-Command", cmd)


def sysfs(path):
    """Zawartość pliku z /sys albo /proc, '' gdy brak lub brak uprawnień."""
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def edid_timings(e):
    """(szerokość, wysokość, Hz) z bloku podstawowego i rozszerzeń; pierwszy wpis = tryb natywny."""
    dtds, out = [e[i:i + 18] for i in range(54, 126, 18)], []
    for x in (e[i:i + 128] for i in range(128, len(e) - 127, 128)):
        if x[0] == 0x02 and x[2] >= 4:  # CTA-861
            dtds += [x[i:i + 18] for i in range(x[2], 110, 18)]
        elif x[0] == 0x70:  # DisplayID: tu matryce 120 Hz+ często mają swój najszybszy tryb
            i, end = 5, min(5 + x[2], 127)
            while i + 3 <= end and x[i + 2]:
                unit = {0x03: 10000, 0x22: 1000}.get(x[i])  # Type I (v1.x) / Type VII (v2.0)
                for j in range(i + 3, min(i + 3 + x[i + 2], end) - 19, 20) if unit else ():
                    le = lambda o, n=2: int.from_bytes(x[j + o:j + o + n], "little") + 1
                    out.append((le(4), le(12), le(0, 3) * unit / ((le(4) + le(6)) * (le(12) + le(14)))))
                i += 3 + x[i + 2]
    base = []
    for d in dtds:
        w, h = d[2] | (d[4] & 0xF0) << 4, d[5] | (d[7] & 0xF0) << 4
        if (d[0] or d[1]) and w and h:
            total = (w + (d[3] | (d[4] & 0x0F) << 8)) * (h + (d[6] | (d[7] & 0x0F) << 8))
            base.append((w, h, (d[0] | d[1] << 8) * 10000 / total))
    return base + out


def panel_txt(e):
    """'AUO B156HAN02.1, 15.5", 1920x1080, 60 Hz' z surowego EDID; None, gdy to nie EDID."""
    if len(e) < 128 or e[:8] != b"\0\xff\xff\xff\xff\xff\xff\0":
        return None
    v = e[8] << 8 | e[9]
    vendor = "".join(chr(64 + (v >> s & 31)) for s in (10, 5, 0))
    # model: nazwa (FC), a matryce laptopów zwykle mają go w tekście (FE), czasem obok śmieci lub nazwy producenta
    txt = {t: [m.decode().strip() for i in range(54, 126, 18) if e[i:i + 3] == b"\0\0\0" and e[i + 3] == t
               for m in re.findall(rb"[ -~]{5,}", e[i + 5:i + 18]) if re.search(rb"\d", m)] for t in (0xFC, 0xFE)}
    model = (txt[0xFC] or txt[0xFE] or [f"{e[11]:02X}{e[10]:02X}"])[-1]
    out = [model if model.startswith(vendor) else f"{vendor} {model}"]
    if e[21] and e[22]:  # rozmiar w pełnych cm, więc przekątna z dokładnością do ok. 0,3"
        out.append(f'{math.hypot(e[21], e[22]) / 2.54:.1f}"')
    modes = edid_timings(e)
    if modes:
        w, h = modes[0][:2]
        out.append(f"{w}x{h}, {max(m[2] for m in modes if m[:2] == (w, h)):.0f} Hz")
    return ", ".join(out)


def panels(edids):
    return "; ".join(dict.fromkeys(filter(None, map(panel_txt, edids)))) or "?"


def linux_edids():
    out = []
    for p in sorted(glob.glob("/sys/class/drm/card*-*/edid")):
        if re.search(r"-(eDP|LVDS|DSI)-", p):  # tylko wbudowane, bez monitorów zewnętrznych
            try:
                with open(p, "rb") as f:
                    out.append(f.read())
            except OSError:
                pass
    return out


# EDID wbudowanych matryc jako hex, po przecinku: LVDS (6), eDP (11), UDI (13), Internal (0x80000000)
EDID_PS = ("((gcim -Namespace root/wmi WmiMonitorConnectionParams -EA 0 | ? { $_.VideoOutputTechnology -in 6,11,13,2147483648 }"
           " | % { ((gp ('HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\' + ($_.InstanceName -replace '_\\d+$') + '\\Device Parameters')"
           " -EA 0).EDID | % { '{0:x2}' -f $_ }) -join '' }) -join ',')")


def sysinfo():
    if not WIN:
        dmi = lambda k: sysfs(f"/sys/class/dmi/id/{k}") or "?"
        cpu = re.search(r"^model name\s*:\s*(.+)$", sysfs("/proc/cpuinfo"), re.M)
        osr = re.search(r'^PRETTY_NAME="?([^"\n]+)', sysfs("/etc/os-release"), re.M)
        return {"Producent": dmi("sys_vendor"), "Model": dmi("product_name"),
                "Nr seryjny": dmi("product_serial"),  # czytelny tylko dla roota
                "Procesor": cpu.group(1) if cpu else "?", "Matryca": panels(linux_edids()),
                "System": osr.group(1) if osr else "Linux"}
    raw = ps("[pscustomobject]@{Producent=(gcim Win32_ComputerSystem).Manufacturer;"
             "Model=(gcim Win32_ComputerSystem).Model;'Nr seryjny'=(gcim Win32_BIOS).SerialNumber;"
             "Procesor=(gcim Win32_Processor).Name -join ', ';Matryca=" + EDID_PS + ";System=(gcim Win32_OperatingSystem).Caption}"
             " | ConvertTo-Json")
    try:
        info = json.loads(raw)
        info["Matryca"] = panels(map(bytes.fromhex, (info["Matryca"] or "").split(",")))
        return info
    except ValueError:
        return {"System": sys.platform}


def modal(win):
    """Okno modalne. Linux/X11: grab na jeszcze niewidocznym oknie rzuca 'grab failed: window not viewable'
    i zostaje puste okno, więc najpierw czekamy na jego wyświetlenie."""
    win.update_idletasks()
    try:
        win.wait_visibility()
        win.grab_set()
    except tk.TclError:  # inny program trzyma grab - test i tak działa, tylko bez blokady okna głównego
        pass


# ---------------------------------------------------------------- RAM
def dmi_modules(out):
    """'8 GB 3200 MT/s Samsung' na linię z 'dmidecode -t 17' (wymaga roota); puste gniazda pomijamy."""
    mods = []
    for blk in out.split("\n\n"):
        f = dict(re.findall(r"^\s*(Size|Speed|Manufacturer):\s*(.+)$", blk, re.M))
        if f.get("Size", "No Module").split()[0].isdigit():
            mods.append(" ".join(f.get(k, "") for k in ("Size", "Speed", "Manufacturer")).strip())
    return "\n".join(mods)


def test_ram():
    vm = psutil.virtual_memory()
    size = min(1 << 30, int(vm.available * 0.5))  # ponytail: 1 GB w przestrzeni procesu; pełny test = mdsched.exe
    buf = bytearray(size)
    cbuf = (ctypes.c_char * size).from_buffer(buf)
    bad = []
    for p in (0x55, 0xAA, 0x00, 0xFF):
        ctypes.memset(cbuf, p, size)
        if buf.count(bytes([p])) != size:
            bad.append(hex(p))
    del cbuf, buf
    mods = ps("gcim Win32_PhysicalMemory | % {'{0} GB {1} MHz {2}' -f ($_.Capacity/1GB),$_.Speed,$_.Manufacturer}") \
        if WIN else dmi_modules(run("dmidecode", "-t", "17") if ROOT else "")
    det = f"Pamięć: {vm.total / 2**30:.1f} GB. " + (f"Moduły: {mods.replace(chr(10), '; ')}. " if mods else "") + \
          f"Sprawdzono {size >> 20} MB wzorcami 55/AA/00/FF"
    return not bad, det + (f" - BŁĘDY wzorców {bad}" if bad else " - OK")


# ---------------------------------------------------------------- CPU
CHAIN = 20000


def chain():
    h = b"final-tester"
    for _ in range(CHAIN):
        h = hashlib.sha256(h).digest()
    return h


def burn(args):
    sec, expect, *core = args
    if core:  # Stress Test: jeden proces na rdzeń logiczny, przypięty jak w intel/amd_cpu_stress_test.py
        psutil.Process().cpu_affinity(core)
    rounds = errors = 0
    end = time.time() + sec
    while time.time() < end:
        rounds += 1
        errors += chain() != expect
    return rounds, errors


def temp_txt(t):
    return f"temperatura maks. {t:.0f} °C" if t is not None else "temperatura nieznana"


def clk_txt(lo, hi, mx=None):
    return f"taktowanie {lo:.0f}–{hi:.0f}" + (f" / {mx:.0f}" if mx else "") + " MHz" if lo is not None else None


def errs_txt(errs):
    return f"błędy: {', '.join(errs) if errs else 'brak'}"


CPU_STRESS_SEC = 300
CPU_MAX_TEMP = 100  # °C: Intel i AMD dławią taktowanie przy ~95-100 °C, więc to znak złego chłodzenia


def cpu_stress_verdict(n, res, usage, temps, freqs, fmax, label):
    """(ok, szczegóły). usage: [[% na rdzeń] co sekundę], temps/freqs: próbki co sekundę (bez None)."""
    errors = sum(e for _, e in res)
    per_core = [sum(c) / len(c) for c in zip(*usage)] if usage else []
    avg = sum(per_core) / len(per_core) if per_core else 0
    errs = [e for bad, e in ((errors, f"błędne wyniki obliczeń: {errors}"),
                             (temps and max(temps) >= CPU_MAX_TEMP, f"przegrzanie (≥ {CPU_MAX_TEMP} °C)"),
                             (per_core and min(per_core) < 50, "rdzeń nie przyjmuje obciążenia")) if bad]
    load = f"obciążenie {avg:.0f}%" + (f" (najsłabszy rdzeń {min(per_core):.0f}%)" if per_core else "")
    return not errs, ", ".join(x for x in (f"{label}: {n} wątków", load, f"wynik {sum(r for r, _ in res)} pkt",
                               temp_txt(max(temps) if temps else None),
                               clk_txt(min(freqs, default=None), max(freqs, default=None), fmax), errs_txt(errs)) if x)


def test_cpu(sec=20, tick=lambda msg: None, label="Szybki (20 s)"):
    """Port intel_cpu_stress_test.py / amd_cpu_stress_test.py z shermanlo77/gpu-cpu-stress-tests (oba robią
    to samo): proces na każdy rdzeń z przypięciem, pomiar obciążenia na rdzeń. Do tego jak w szybkim teście
    sprawdzanie wyników obliczeń, temperatura i taktowanie pod obciążeniem."""
    n = os.cpu_count()
    usage, temps, freqs = [], [], []
    psutil.cpu_percent(percpu=True)
    # temperatura w osobnym wątku: na Windowsie to PowerShell, który pod pełnym obciążeniem startuje sekundami
    # i zamrażałby okno
    temp, done = {"t": package_temp()}, threading.Event()
    threading.Thread(target=lambda: [temp.update(t=package_temp()) for _ in iter(lambda: done.wait(1), True)],
                     daemon=True).start()
    with mp.Pool(n) as pool:
        res = pool.map_async(burn, [(sec, chain(), i) for i in range(n)])
        end = time.time() + sec
        while not res.ready():
            for _ in range(10):
                tick(None)
                time.sleep(0.1)
            pc, t, f = psutil.cpu_percent(percpu=True), temp["t"], psutil.cpu_freq()
            if time.time() < end - 1:  # ostatnia sekunda: procesy już kończą
                usage.append(pc)
                temps += [t] if t is not None else []
                freqs += [f.current] if f else []
            tick(f"obciążenie {sum(pc) / len(pc):.0f}%" + (f", {t} °C" if t is not None else "") +
                 (f", {f.current:.0f} MHz" if f else "") + f", pozostało {max(0, end - time.time()):.0f} s")
        res = res.get()
    done.set()
    f = psutil.cpu_freq()
    return cpu_stress_verdict(n, res, usage, temps, freqs, f.max if f else None, label)


# ---------------------------------------------------------------- Wi-Fi
def wifi_nets(out):
    """Liczba sieci z 'netsh wlan show networks'; None gdy Windows blokuje dostęp (lokalizacja)."""
    n = len(re.findall(r"^SSID \d+", out, re.M))
    return None if not n and re.search(r"privacy-location|location permission|lokalizacj", out, re.I) else n


def test_wifi_linux():
    if not glob.glob("/sys/class/net/*/wireless"):
        return False, "Nie wykryto karty Wi-Fi"
    # IN-USE = "*" przy połączonej sieci; ACTIVE odpada, bo nmcli tłumaczy yes/no ("tak" po polsku)
    rows = [r.split(":", 2) for r in run("nmcli", "-t", "-f", "IN-USE,SIGNAL,SSID", "dev", "wifi", "list",
                                      "--rescan", "yes").splitlines()]
    nets = len(rows)
    act = next((r for r in rows if r[0] == "*"), None)
    try:
        socket.create_connection(("8.8.8.8", 53), 3).close()
        net = True
    except OSError:
        net = False
    return nets > 0, (f"Widoczne sieci: {nets}. Połączono: {f'tak, sygnał {act[1]}%' if act else 'nie'}."
                      f" Internet: {'tak' if net else 'nie'}")


def test_wifi():
    if not WIN:
        return test_wifi_linux()
    if WIN and ps("(Get-NetAdapter -Physical | ? NdisPhysicalMedium -eq 9 | measure).Count") in ("", "0"):
        return False, "Nie wykryto karty Wi-Fi"
    nets = wifi_nets(run("netsh", "wlan", "show", "networks"))
    if nets is None:  # Win11 24H2+: netsh/WLAN API wymaga zgody na lokalizację
        os.startfile("ms-settings:privacy-location")
        for _ in range(60):  # operator ma minutę na włączenie lokalizacji
            time.sleep(1)
            if (nets := wifi_nets(run("netsh", "wlan", "show", "networks"))) is not None:
                break
        else:
            return False, ("Windows blokuje skanowanie Wi-Fi: włącz Ustawienia > Prywatność > Lokalizacja "
                           "(także 'Zezwalaj aplikacjom klasycznym na dostęp do lokalizacji') i powtórz test")
    iface = run("netsh", "wlan", "show", "interfaces")
    ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", iface, re.M)
    sig = re.search(r"(\d+)%", iface)
    try:
        socket.create_connection(("8.8.8.8", 53), 3).close()
        net = True
    except OSError:
        net = False
    det = (f"Widoczne sieci: {nets}. Połączono: {'tak' if ssid else 'nie'}"
           f"{f', sygnał {sig.group(1)}%' if sig else ''}. Internet: {'tak' if net else 'nie'}")
    return nets > 0 or bool(ssid), det


# ---------------------------------------------------------------- Kamera
def test_camera(root):
    # opencv-python-headless nie ma imshow, podgląd w oknie tkinter
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW if WIN else cv2.CAP_ANY)
    win = tk.Toplevel(root)
    win.title("Kamera: ENTER = obraz OK, ESC = blad")
    lab = tk.Label(win)
    lab.pack()
    st = {"key": -1}
    for ev, k in (("<Return>", 13), ("<KP_Enter>", 13), ("<Escape>", 27)):
        win.bind(ev, lambda e, k=k: st.update(key=k))
    win.protocol("WM_DELETE_WINDOW", lambda: st.update(key=27))
    win.focus_force()
    frame, n = None, 0
    while cam.isOpened() and st["key"] not in (27, 13):
        ok, f = cam.read()
        if not ok:
            break
        frame, n = f, n + 1
        lab.img = tk.PhotoImage(data=cv2.imencode(".ppm", f)[1].tobytes())
        lab.configure(image=lab.img)
        root.update()
    key = st["key"]
    cam.release()
    win.destroy()
    if frame is None:
        return False, "Brak obrazu z kamery"
    h, w = frame.shape[:2]
    return key == 13, f"Rozdzielczość {w}x{h}, odebrano {n} klatek, ocena operatora: " + \
        ("OK" if key == 13 else "błąd")


# ---------------------------------------------------------------- Ekran
def test_screen(root):
    colors = ["red", "lime", "blue", "white", "black", "gray50"]
    win = tk.Toplevel(root, bg=colors[0], cursor="none")
    win.attributes("-fullscreen", True, "-topmost", True)
    tk.Label(win, text="Klik / Spacja = następny kolor. Szukaj martwych pikseli i przebarwień.",
             bg="black", fg="white").pack()
    state = {"i": 0}

    def nxt(_=None):
        state["i"] += 1
        if state["i"] >= len(colors):
            win.destroy()
        else:
            win.configure(bg=colors[state["i"]])
            win.winfo_children()[0].pack_forget()

    win.bind("<Button-1>", nxt)
    win.bind("<space>", nxt)
    win.bind("<Escape>", lambda e: win.destroy())
    win.focus_force()
    root.wait_window(win)
    ok = messagebox.askyesno("Ekran", "Czy ekran jest bez martwych pikseli, plam i przebarwień?")
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    return ok, f"Rozdzielczość {w}x{h}, {len(colors)} kolorów, ocena operatora: {'OK' if ok else 'błąd'}"


# ---------------------------------------------------------------- Klawiatura
# (etykieta, id[, szerokość[, wysokość]]) w jednostkach klawisza; id None = przerwa.
# id = Windows virtual-key code albo keysym dla modyfikatorów. Układ ANSI (US).
L = lambda s: [(c, ord(c)) for c in s]
G = lambda w: (None, None, w)  # przerwa


def lay(x, y, row):
    """Rozkłada rząd klawiszy od pozycji (x, y): zwraca (etykieta, id, x, y, szer., wys.)."""
    out = []
    for lbl, kid, *wh in row:
        w, h = (wh + [1, 1])[:2] if wh else (1, 1)
        if kid is not None:
            out.append((lbl, kid, x, y, w, h))
        x += w
    return out


R = [0, 1.25, 2.25, 3.25, 4.25, 5.25]  # y rzędów; odstęp pod F-ami
KEYS = (
    lay(0, R[0], [("Esc", 27), G(1)] + [(f"F{i}", 111 + i) for i in range(1, 5)] + [G(.5)] +
        [(f"F{i}", 111 + i) for i in range(5, 9)] + [G(.5)] + [(f"F{i}", 111 + i) for i in range(9, 13)]) +
    lay(0, R[1], [("`", 192)] + L("1234567890") + [("-", 189), ("=", 187), ("Backspace", 8, 2)]) +
    lay(0, R[2], [("Tab", 9, 1.5)] + L("QWERTYUIOP") + [("[", 219), ("]", 221), ("\\", 220, 1.5)]) +
    lay(0, R[3], [("Caps Lock", 20, 1.75)] + L("ASDFGHJKL") + [(";", 186), ("'", 222), ("Enter", 13, 2.25)]) +
    lay(0, R[4], [("Shift", "Shift_L", 2.25)] + L("ZXCVBNM") + [(",", 188), (".", 190), ("/", 191),
                                                              ("Shift", "Shift_R", 2.75)]) +
    lay(0, R[5], [("Ctrl", "Control_L", 1.5), G(1), ("Win", "Win_L", 1.25), ("Alt", "Alt_L", 1.25),
                  ("Spacja", 32, 5.5), ("Alt", "Alt_R", 1.25), ("Win", "Win_R", 1.25), G(1),
                  ("Ctrl", "Control_R", 1.5)]) +  # Fn nie dociera do systemu - pomijamy
    lay(15.5, R[0], [("PrtSc", 44), ("ScrLk", 145), ("Pause", 19)]) +
    lay(15.5, R[1], [("Ins", 45), ("Home", 36), ("PgUp", 33)]) +
    lay(15.5, R[2], [("Del", 46), ("End", 35), ("PgDn", 34)]) +
    lay(16.5, R[4], [("↑", 38)]) +
    lay(15.5, R[5], [("←", 37), ("↓", 40), ("→", 39)])
)
# Blok numeryczny przy włączonym NumLock: cyfry mają własne kody VK 96-105
NUMPAD = (
    lay(19, R[1], [("Num", 144), ("/", 111), ("*", 106), ("-", 109)]) +
    lay(19, R[2], [("7", 103), ("8", 104), ("9", 105), ("+", 107, 1, 2)]) +
    lay(19, R[3], [("4", 100), ("5", 101), ("6", 102)]) +
    lay(19, R[4], [("1", 97), ("2", 98), ("3", 99), ("Enter", "KP_Enter", 1, 2)]) +
    lay(19, R[5], [("0", 96, 2), (".", 110)])
)
MODS = {"Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Win_L", "Win_R", "KP_Enter"}
EXTENDED = 0x40000  # Tk/Windows: bit klawisza rozszerzonego w e.state (Enter z numerycznej = Enter + ten bit)


def key_id(keysym, keycode, state):
    """Id klawisza z testu dla zdarzenia Tk."""
    if keysym == "Alt_R" or (keysym == "Control_L" and state & 0x20000):  # AltGr = Ctrl+Alt
        return "Alt_R"
    if keycode == 13 and state & EXTENDED:
        return "KP_Enter"
    if keycode == 108:  # VK_SEPARATOR: kropka/przecinek numeryczny w części układów (np. polskim)
        return 110
    return keysym if keysym in MODS else keycode


# Linux/X11: Tk podaje kody X zamiast VK Windows, więc VK liczymy z keysym
LINUX_KEYS = {"Escape": 27, "grave": 192, "minus": 189, "equal": 187, "BackSpace": 8, "Tab": 9, "bracketleft": 219,
              "bracketright": 221, "backslash": 220, "Caps_Lock": 20, "semicolon": 186, "apostrophe": 222,
              "Return": 13, "comma": 188, "period": 190, "slash": 191, "space": 32, "Print": 44, "Scroll_Lock": 145,
              "Pause": 19, "Insert": 45, "Home": 36, "Prior": 33, "Delete": 46, "End": 35, "Next": 34, "Up": 38,
              "Left": 37, "Down": 40, "Right": 39, "Num_Lock": 144, "KP_Divide": 111, "KP_Multiply": 106,
              "KP_Subtract": 109, "KP_Add": 107, "KP_Decimal": 110, "Super_L": "Win_L", "Super_R": "Win_R",
              "ISO_Level3_Shift": "Alt_R", **{f"F{i}": 111 + i for i in range(1, 13)},
              **{f"KP_{i}": 96 + i for i in range(10)},
              # polski układ: kropka numeryczna = KP_Separator; bez NumLock blok daje KP_Delete, KP_End...
              "KP_Separator": 110, "KP_Delete": 110,
              **{k: 96 + i for i, k in enumerate(("KP_Insert", "KP_End", "KP_Down", "KP_Next", "KP_Left",
                                                  "KP_Begin", "KP_Right", "KP_Home", "KP_Up", "KP_Prior"))}}


def linux_key(keysym):
    # ponytail: z wciśniętym Shiftem keysym to znak (exclam zamiast 1), operator naciska klawisze pojedynczo
    if len(keysym) == 1 and keysym.isalnum():
        return ord(keysym.upper())
    return LINUX_KEYS.get(keysym, keysym)


def test_keyboard(root):
    win = tk.Toplevel(root, padx=10, pady=10)
    win.title("Test klawiatury - naciśnij każdy klawisz")
    modal(win)
    U = 46  # px na jednostkę klawisza
    board = tk.Frame(win, width=int(23 * U), height=int(6.25 * U))
    board.pack()

    def draw(layout):
        out = {}
        for lbl, kid, x, y, w, h in layout:
            lab = tk.Label(board, text=lbl, relief="raised", bg="#ddd", font=("Segoe UI", 9), wraplength=int(w * U) - 6)
            geo = dict(x=int(x * U) + 2, y=int(y * U) + 2, width=int(w * U) - 4, height=int(h * U) - 4)
            lab.place(**geo)
            out[kid] = (lbl, lab, geo)
        return out

    main_keys, pad_keys = draw(KEYS), draw(NUMPAD)
    labels = {}
    has_pad = tk.BooleanVar(win, True)
    hit = set()

    def toggle():
        labels.clear()
        labels.update(main_keys)
        labels.update(pad_keys if has_pad.get() else {})
        for _, lab, geo in pad_keys.values():
            lab.place(**geo) if has_pad.get() else lab.place_forget()
        hit.intersection_update(labels)
        status.configure(text=f"Przetestowano {len(hit)}/{len(labels)}")

    ttk.Checkbutton(win, text="Klawiatura ma blok numeryczny (włącz NumLock)", variable=has_pad,
                    command=toggle, takefocus=False).pack(pady=(5, 0))
    status = tk.Label(win, text="")
    status.pack(pady=5)
    toggle()

    def key(e):
        kid = key_id(e.keysym, e.keycode, e.state) if WIN else linux_key(e.keysym)
        if kid in labels:
            hit.add(kid)
            labels[kid][1].configure(bg="#4c4")
        status.configure(text=f"Przetestowano {len(hit)}/{len(labels)}")
        return "break"

    win.bind("<KeyPress>", key)
    win.bind("<KeyRelease>", key)  # PrtSc w Tk przychodzi tylko jako release
    res = {}

    def done(ok=None):
        missing = [labels[k][0] for k in labels if k not in hit]
        if ok is None:
            ok = not missing or messagebox.askyesno(
                "Klawiatura", f"Nie wciśnięto: {', '.join(missing)}\n\nUznać test za zaliczony?", parent=win)
        res["r"] = (ok, "Sprawna" if ok else
                    f"Nie działają: {', '.join(missing)}" if missing else "Nie działa")
        win.destroy()

    def clear():
        hit.clear()
        for _, lab, _ in (*main_keys.values(), *pad_keys.values()):
            lab.configure(bg="#ddd")
        status.configure(text=f"Przetestowano 0/{len(labels)}")

    b = tk.Frame(win)
    b.pack()
    ttk.Button(b, text="Zakończ test", command=done, takefocus=False).pack(side="left", padx=5)
    ttk.Button(b, text="Wyczyść", command=clear, takefocus=False).pack(side="left", padx=5)
    ttk.Button(b, text="Klawiatura uszkodzona", command=lambda: done(False),
               takefocus=False).pack(side="left", padx=5)
    win.protocol("WM_DELETE_WINDOW", lambda: done(False))
    win.focus_force()
    root.wait_window(win)
    return res["r"]


# ---------------------------------------------------------------- Bateria
MIN_HEALTH = 60  # % pojemności fabrycznej, poniżej = BŁĄD


def parse_battery(xml):
    get = lambda tag: [int(v) for v in re.findall(rf"<{tag}>(\d+)</{tag}>", xml)]
    return sum(get("DesignCapacity")), sum(get("FullChargeCapacity")), get("CycleCount")


def test_battery():
    b = psutil.sensors_battery()
    if b is None:
        return False, "Nie wykryto baterii"
    if not WIN:
        bat = (glob.glob("/sys/class/power_supply/BAT*") or [""])[0]
        num = lambda k: int(sysfs(f"{bat}/{k}") or 0)
        design = num("energy_full_design") or num("charge_full_design")
        full = num("energy_full") or num("charge_full")
        cycles = [num("cycle_count")] if num("cycle_count") else []
        unit = "mWh" if num("energy_full_design") else "mAh"
        design, full = design // 1000, full // 1000  # sysfs podaje µWh / µAh
        return battery_result(b, design, full, cycles, unit)
    path = os.path.join(TMP, "battery.xml")
    run("powercfg", "/batteryreport", "/xml", "/output", path)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            design, full, cycles = parse_battery(f.read())
    except OSError:
        design = full = 0
        cycles = []
    finally:
        if os.path.exists(path):
            os.remove(path)  # bez śladów na laptopie
    return battery_result(b, design, full, cycles)


def battery_result(b, design, full, cycles, unit="mWh"):
    det = f"Naładowanie {b.percent:.0f}%, zasilacz: {'podłączony' if b.power_plugged else 'odłączony'}"
    if not design:
        return True, det + ". Brak danych o zużyciu"
    health = 100 * full / design
    return health >= MIN_HEALTH, (f"{det}. Pojemność {full}/{design} {unit} = {health:.0f}% fabrycznej"
                                  f"{f', cykle: {cycles[0]}' if cycles else ''}")


# ---------------------------------------------------------------- Dźwięk
AUDIO = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "audioLR.wav")


def test_sound(root):
    import numpy as np, sounddevice as sd
    with wave.open(AUDIO) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), "int16").reshape(-1, w.getnchannels())
        sd.play(data, w.getframerate(), loop=True)
    try:
        ok = messagebox.askyesno(
            "Dźwięk", "Odtwarzam próbkę w pętli (lewy / prawy kanał).\n\n"
                      "Czy dźwięk jest słyszalny z OBU głośników, bez trzasków?\n\nTak = OK, Nie = błąd", parent=root)
    finally:
        sd.stop()
    return ok, f"Próbka audioLR.wav w pętli, ocena operatora: {'OK' if ok else 'błąd'}"


# ---------------------------------------------------------------- Mikrofon
MIN_MIC_DB = -40  # dBFS (RMS) nagrania z mową, poniżej = mikrofon martwy/wyciszony


def level_db(x):
    return 20 * math.log10(max(float((x.astype("float64") ** 2).mean()) ** 0.5, 1e-9))


def test_mic(root, rate=44100):
    import sounddevice as sd
    peak = [-200.0]

    def loop(indata, outdata, frames, t, status):
        outdata[:] = indata  # mikrofon -> oba głośniki na żywo
        peak[0] = max(peak[0], level_db(indata))

    with sd.Stream(samplerate=rate, channels=(1, 2), dtype="float32", callback=loop):
        heard = messagebox.askyesno(
            "Mikrofon", "Mów do mikrofonu, głos jest na żywo podawany na głośniki.\n"
                        "(Przy sprzężeniu ścisz głośniki.)\n\n"
                        "Czy słychać głos wyraźnie, bez szumów i trzasków?\n\nTak = OK, Nie = błąd", parent=root)
    db = peak[0]
    return heard and db >= MIN_MIC_DB, (f"Urządzenie: {sd.query_devices(kind='input')['name'].split(' (')[0]}. "
                                        f"Szczytowy poziom {db:.0f} dBFS (próg {MIN_MIC_DB}), "
                                        f"ocena operatora: {'OK' if heard else 'błąd'}")


# ---------------------------------------------------------------- Touchpad
def test_touchpad(root):
    win = tk.Toplevel(root, padx=10, pady=10)
    win.title("Test touchpada - odłącz mysz USB")
    modal(win)
    tk.Label(win, text="Przeciągnij palcem po wszystkich polach, kliknij lewym i prawym "
                       "przyciskiem, przewiń dwoma palcami.").pack()
    cols, rows, cw, ch = 4, 3, 170, 130
    cv = tk.Canvas(win, width=cols * cw, height=rows * ch, bg="white", highlightthickness=0)
    cv.pack(pady=5)
    cells = {(c, r): cv.create_rectangle(c * cw, r * ch, (c + 1) * cw, (r + 1) * ch, fill="#ddd", outline="white",
                                         width=3) for c in range(cols) for r in range(rows)}
    hit, acts = set(), {}
    names = {"l": "lewy klik", "r": "prawy klik", "s": "przewijanie"}
    status = tk.Label(win)
    status.pack()

    def upd():
        status.configure(text=f"Pola {len(hit)}/{len(cells)}  |  " +
                              "  ".join(("✔ " if k in acts else "✘ ") + v for k, v in names.items()))

    def move(e):
        cell = (e.x // cw, e.y // ch)
        if cell in cells:
            hit.add(cell)
            cv.itemconfigure(cells[cell], fill="#4c4")
        upd()

    def act(k):
        acts[k] = True
        upd()

    cv.bind("<Motion>", move)
    cv.bind("<Button-1>", lambda e: act("l"))
    cv.bind("<Button-3>", lambda e: act("r"))
    for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        cv.bind(ev, lambda e: act("s"))
    upd()
    res = {}

    def done(ok=None):
        missing = [f"{len(cells) - len(hit)} pól"] if len(hit) < len(cells) else []
        missing += [v for k, v in names.items() if k not in acts]
        if ok is None:
            ok = not missing or messagebox.askyesno(
                "Touchpad", f"Nie sprawdzono: {', '.join(missing)}\n\nUznać test za zaliczony?", parent=win)
        res["r"] = (ok, "Ruch, klik L/P i przewijanie OK" if not missing else f"Nie sprawdzono: {', '.join(missing)}")
        win.destroy()

    b = tk.Frame(win)
    b.pack()
    ttk.Button(b, text="Zakończ test", command=done).pack(side="left", padx=5)
    ttk.Button(b, text="Touchpad uszkodzony", command=lambda: done(False)).pack(side="left", padx=5)
    win.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.wait_window(win)
    return res["r"]


# ---------------------------------------------------------------- Dysk
MAX_DISK_WEAR = 80  # % zużycia SSD (Wear), od tej wartości = BŁĄD
DISK_PS = ("ConvertTo-Json -InputObject @(Get-PhysicalDisk | ? { [string]$_.BusType -ne 'USB' } | % { $r = $_ | Get-StorageReliabilityCounter "
           "-EA SilentlyContinue; [pscustomobject]@{Nazwa=$_.FriendlyName; Typ=[string]$_.MediaType; "
           "GB=[math]::Round($_.Size/1GB); Stan=[string]$_.HealthStatus; Wear=$r.Wear; Godziny=$r.PowerOnHours; "
           "Bledy=$r.ReadErrorsUncorrected} })")


def judge_disks(disks):
    ok, parts = True, []
    for d in disks:
        bad = d.get("Stan") not in ("Healthy", None) or (d.get("Wear") or 0) >= MAX_DISK_WEAR or (d.get("Bledy") or 0) > 0
        ok &= not bad
        extra = "".join(f", {k}" for k, v in ((f"zużycie {d.get('Wear')}%", d.get("Wear")),
                                              (f"{d.get('Godziny')} godz. pracy", d.get("Godziny")),
                                              (f"błędy odczytu: {d.get('Bledy')}", d.get("Bledy"))) if v is not None)
        parts.append(f"{d.get('Nazwa')} ({d.get('Typ')}, {d.get('GB')} GB): stan {d.get('Stan') or d.get('Info')}{extra}")
    return ok and bool(disks), "; ".join(parts) or "Nie wykryto dysków"


def linux_disks():
    """Dyski w formacie DISK_PS: lsblk + smartctl (smartmontools, wymaga roota)."""
    out = []
    for d in json.loads(run("lsblk", "-J", "-d", "-b", "-o", "NAME,MODEL,SIZE,ROTA,TYPE,TRAN") or "{}").get(
            "blockdevices", []):
        if d.get("type") != "disk" or d.get("tran") == "usb" or d["name"].startswith("zram") or not int(d.get("size") or 0):
            continue
        # bez roota / smartmontools: test podstawowy (lista dysków + zapis), SMART pomijamy bez oceny
        why = "brak roota" if not ROOT else "brak smartmontools" if not shutil.which("smartctl") else ""
        try:
            s = {} if why else json.loads(run("smartctl", "-a", "-j", f"/dev/{d['name']}") or "{}")
        except ValueError:
            s = {}
        passed = s.get("smart_status", {}).get("passed")
        nvme = s.get("nvme_smart_health_information_log", {})
        out.append({"Nazwa": (d.get("model") or d["name"]).strip(), "Typ": "HDD" if str(d.get("rota")).lower() in ("1", "true") else "SSD",
                    "GB": round(int(d.get("size") or 0) / 2**30),
                    "Stan": {True: "Healthy", False: "Unhealthy"}.get(passed, "brak SMART" if not why else None),
                    "Info": f"SMART pominięty ({why})",
                    "Wear": nvme.get("percentage_used"), "Godziny": s.get("power_on_time", {}).get("hours"),
                    "Bledy": nvme.get("media_errors")})
    return out


def test_disk(mb=512):
    try:
        ok, det = judge_disks(json.loads(ps(DISK_PS) or "[]") if WIN else linux_disks())
    except ValueError:
        ok, det = False, "Brak danych o dyskach"
    path, chunk = os.path.join(TMP, "speedtest.tmp"), os.urandom(8 << 20)
    t = time.perf_counter()
    try:
        with open(path, "wb", buffering=0) as f:
            for _ in range(mb // 8):
                f.write(chunk)
            os.fsync(f.fileno())
        speed = mb / (time.perf_counter() - t)
    finally:
        if os.path.exists(path):
            os.remove(path)  # także gdy zapis się nie uda (np. pełny dysk)
    # ponytail: odczyt pomijamy - Windows od razu podaje plik z pamięci podręcznej, wynik byłby fikcyjny
    return ok, f"{det}. Zapis {mb} MB na dysk systemowy: {speed:.0f} MB/s"


# ---------------------------------------------------------------- okno z odpytywaniem (USB, ładowanie)
def poll_dialog(root, title, tick, buttons):
    """tick(msg, action) co 0,5 s; action = None, wartość przycisku albo 'close'. Zwraca (ok, opis) na koniec."""
    win = tk.Toplevel(root, padx=30, pady=20)
    win.title(title)
    modal(win)
    msg = tk.Label(win, font=("Segoe UI", 14), wraplength=520, justify="center", width=40, height=4)
    msg.pack()
    res = {}

    def step(action=None):
        if "r" in res:
            return
        r = tick(msg, action)
        if r:
            res["r"] = r
            win.destroy()
        elif action is None:
            root.after(500, step)

    b = tk.Frame(win)
    b.pack(pady=(10, 0))
    for text, val in buttons:
        ttk.Button(b, text=text, command=lambda v=val: step(v)).pack(side="left", padx=5)
    win.protocol("WM_DELETE_WINDOW", lambda: step("close"))
    step()
    if "r" not in res:  # wynik już przy pierwszym sprawdzeniu (np. kabel LAN wpięty) = okno już zamknięte
        root.wait_window(win)
    return res["r"]


# ---------------------------------------------------------------- Porty USB
def removable():
    if not WIN:  # każdy podłączony pendrive ma wpis usb-* (także niezamontowany)
        return set(glob.glob("/dev/disk/by-id/usb-*"))
    return {p.device for p in psutil.disk_partitions() if "removable" in p.opts}


def test_usb(root):
    n = simpledialog.askinteger("Porty USB", "Ile portów USB ma laptop (z USB-C)?", parent=root,
                                initialvalue=3, minvalue=1, maxvalue=10)
    if not n:
        return False, "Test przerwany"
    base, st = removable(), {"i": 0, "in": False, "res": []}

    def tick(msg, action):
        if action == "skip" and not st["in"]:
            st["res"].append(False)
            st["i"] += 1
        elif action == "close":
            st["res"] += [False] * (n - len(st["res"]))
            st["in"] = False
        elif st["in"]:
            if not removable() - base:
                st["in"], st["i"] = False, st["i"] + 1
        elif removable() - base:
            st["in"] = True
            st["res"].append(True)
        if len(st["res"]) >= n and not st["in"]:
            bad = [str(i + 1) for i, ok in enumerate(st["res"]) if not ok]
            return not bad, f"Działa {n - len(bad)}/{n} portów" + (f", nie działa: {', '.join(bad)}" if bad else "")
        msg.configure(text=f"Port {st['i'] + 1}/{n}: wyjmij pendrive" if st["in"] else
                      f"Włóż pendrive do portu {st['i'] + 1}/{n}")

    return poll_dialog(root, "Test portów USB", tick, [("Port nie działa", "skip")])


# ---------------------------------------------------------------- Ładowanie
CHARGE_PS = ("\"$((gcim Win32_Battery).BatteryStatus) $((gcim -Namespace root/wmi BatteryStatus "
             "-EA SilentlyContinue).ChargeRate)\"")


def charge_state(out, percent):
    """(True|False|None, opis) z 'BatteryStatus ChargeRate'; None = nie wiadomo."""
    parts = out.split() + ["", ""]
    status, rate = int(parts[0]) if parts[0].isdigit() else 0, int(parts[1]) if parts[1].isdigit() else 0
    if status in (6, 7, 8, 9) or rate > 0:
        return True, "ładuje" + (f" {rate / 1000:.1f} W" if rate else "")
    if status == 3 or percent >= 97:
        return True, "bateria pełna, ładowania nie da się potwierdzić"
    return None, f"brak potwierdzenia ładowania (status {status or '?'})"


def test_charging(root):
    if psutil.sensors_battery() is None:
        return False, "Nie wykryto baterii"
    st = {"phase": "unplug", "t": 0}

    def tick(msg, action):
        if action:
            return False, {"unplug": "Nie wykryto odłączenia zasilacza", "plug": "Nie wykryto podłączenia zasilacza",
                           "wait": "Przerwano"}[st["phase"]]
        b = psutil.sensors_battery()
        if st["phase"] == "unplug":
            msg.configure(text="Odłącz zasilacz")
            if not b.power_plugged:
                st["phase"] = "plug"
        elif st["phase"] == "plug":
            msg.configure(text="Podłącz zasilacz")
            if b.power_plugged:
                st["phase"], st["t"] = "wait", time.time()
        else:
            msg.configure(text="Sprawdzam ładowanie…")
            if time.time() - st["t"] > 5:  # Windows odświeża stan baterii z opóźnieniem
                st_ = " ".join(sysfs(f"{p}/status") for p in glob.glob("/sys/class/power_supply/BAT*/"))
                out = ps(CHARGE_PS) if WIN else "6" if "Charging" in st_ else "3" if "Full" in st_ else "2"
                ok, det = charge_state(out, b.percent)
                if ok is None:
                    ok = messagebox.askyesno("Ładowanie", "Windows nie potwierdził ładowania.\n\n"
                                                          "Czy dioda ładowania świeci / ikona baterii pokazuje ładowanie?")
                    det += f", ocena operatora: {'ładuje' if ok else 'nie ładuje'}"
                return ok, f"Wykryto odłączenie i podłączenie zasilacza, {det}, naładowanie {b.percent:.0f}%"

    return poll_dialog(root, "Test ładowania", tick, [("Nie wykrywa - błąd", "fail")])


# ---------------------------------------------------------------- LAN
LAN_PS = ("ConvertTo-Json -InputObject @(Get-NetAdapter -Physical | ? NdisPhysicalMedium -eq 14 | "
          "% { [pscustomobject]@{Name=$_.Name; Opis=$_.InterfaceDescription} })")


def lan_link(stats, addrs, names):
    """(nazwa, Mb/s, IPv4 albo None) pierwszej karty z names, która ma link; None = brak linku."""
    for n in names:
        if n in stats and stats[n].isup:
            ip = next((a.address for a in addrs.get(n, []) if a.family == socket.AF_INET
                       and not a.address.startswith("169.254.")), None)
            return n, stats[n].speed, ip


def test_lan(root):
    try:
        names = {a["Name"]: a["Opis"] for a in json.loads(ps(LAN_PS) or "[]")}
    except ValueError:
        names = {}
    if not WIN:  # karty fizyczne (mają device), bez Wi-Fi
        names = {n: n for n in (p.split("/")[4] for p in glob.glob("/sys/class/net/*/device"))
                 if not os.path.exists(f"/sys/class/net/{n}/wireless")}
    if not names:
        return False, "Nie wykryto karty LAN"
    st = {}

    def tick(msg, action):
        if action:
            return False, f"{', '.join(names.values())}: brak linku"
        link = lan_link(psutil.net_if_stats(), psutil.net_if_addrs(), names)
        if not link:
            st.pop("t", None)
            return msg.configure(text="Podłącz kabel sieciowy do portu LAN")
        n, speed, ip = link
        st.setdefault("t", time.time())
        if ip or time.time() - st["t"] > 10:  # DHCP potrzebuje kilku sekund po podłączeniu
            return True, f"{names[n]}: link {speed} Mb/s, DHCP: {'OK' if ip else 'brak odpowiedzi'}"
        msg.configure(text=f"Link {speed} Mb/s, czekam na DHCP…")

    return poll_dialog(root, "Test LAN", tick, [("Brak połączenia - błąd", "fail")])


# ---------------------------------------------------------------- GPU
SOFT_GL = ("llvmpipe", "softpipe", "swrast", "software rasterizer", "gdi generic", "basic render")
GPU_MIN_FPS = 30
GPU_STRESS_SEC = 120
GPU_MAX_TEMP = 95  # °C: test obciążeniowy przerywa się i kończy błędem


def lspci_gpus(out):
    """{adres PCI: 'producent model'} z 'lspci -D -mm' dla kart VGA/3D/Display."""
    names = {}
    for line in out.splitlines():
        p = shlex.split(line)  # adres, klasa, producent, model, -rXX, ...
        if len(p) >= 4 and any(c in p[1] for c in ("VGA", "3D", "Display")):
            names[p[0]] = f"{p[2]} {p[3]}"
    return names


def gpu_cards():
    """[{'nazwa', 'sterownik', 'vram'}]; vram w MB albo None (pamięć współdzielona / nieznana)."""
    if WIN:
        try:
            raw = json.loads(ps("ConvertTo-Json -InputObject @(gcim Win32_VideoController | "
                                "select Name,DriverVersion,AdapterRAM)") or "[]")
        except ValueError:
            raw = []
        # ponytail: AdapterRAM to uint32, karty > 4 GB pokażą ~4095 MB; rejestr qwMemorySize, jeśli to przeszkadza
        return [{"nazwa": c.get("Name") or "?", "sterownik": c.get("DriverVersion"),
                 "vram": (c.get("AdapterRAM") or 0) // 2**20 or None} for c in raw]
    names, cards = lspci_gpus(run("lspci", "-D", "-mm")), []
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]")):
        dev = os.path.realpath(card + "/device")
        drv = os.path.realpath(dev + "/driver") if os.path.exists(dev + "/driver") else ""
        vram = sysfs(dev + "/mem_info_vram_total")  # tylko amdgpu
        cards.append({"nazwa": names.get(os.path.basename(dev), f"{sysfs(dev + '/vendor')}:{sysfs(dev + '/device')}"),
                      "sterownik": os.path.basename(drv) or None, "vram": int(vram) // 2**20 if vram else None})
    return cards


def mhz(text):
    digits = "".join(c for c in text.split(":")[-1] if c.isdigit())
    return int(digits) if digits else None


def hwmon_temp(card):
    """Temperatura karty z hwmon (amdgpu, nouveau, xe) w °C albo None."""
    t = sorted(glob.glob(card + "/device/hwmon/hwmon*/temp1_input"))
    return int(sysfs(t[0])) // 1000 if t and sysfs(t[0]).isdigit() else None


def package_temp():
    """Zintegrowany Intel nie ma czujnika GPU, ale siedzi w tym samym układzie co CPU: temperatura pakietu."""
    try:
        sens = psutil.sensors_temperatures()
    except AttributeError:  # Windows: psutil nie ma czujników; LibreHardwareMonitor, a bez niego strefy ACPI
        return lhm_temp("Cpu") or zone_temp()
    for name in ("coretemp", "k10temp", "zenpower"):
        if sens.get(name):
            return int(max(t.current for t in sens[name]))
    return None


def zone_temp():
    """Windows: najwyższa temperatura stref termicznych ACPI w °C (licznik wydajności, bez admina; nazwa klasy
    WMI nie jest tłumaczona, w przeciwieństwie do ścieżek Get-Counter). Płyta/układ, nie sam GPU, jak
    package_temp na Linuksie. None, gdy laptop nie udostępnia stref."""
    k = [int(v) for v in ps("gcim Win32_PerfFormattedData_Counters_ThermalZoneInformation | "
                            "% Temperature").split() if v.isdigit()]
    k = [t - 273 for t in k if 273 < t < 400]  # kelwiny; 0 albo bzdury z niektórych BIOS-ów pomijamy
    return max(k) if k else None


LHM = {}


def lhm_open():
    """Windows: LibreHardwareMonitorLib (.NET Framework, przez pythonnet) z folderu lhmlib, Computer z CPU i GPU.
    Temperatury CPU wymagają admina i sterownika PawnIO; bez nich LHM i tak czyta karty NVIDIA/AMD. None, gdy
    biblioteki nie da się załadować."""
    with LHM_LOCK:  # pierwsze otwarcie (z instalacją PawnIO) trwa sekundy, a wołają je różne wątki
        return _lhm_open()


def pawnio_install():
    """Instaluje dołączony PawnIO (sterownik dla temperatur CPU w LHM), gdy go brak. Wymaga admina (exe ma
    --uac-admin); bez admina albo bez instalatora (uruchomienie z .py) nic nie robi."""
    import winreg
    try:  # instalator PawnIO zakłada ten klucz (i odmawia ponownej instalacji)
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                       r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO"))
        return
    except OSError:
        pass
    setup = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "PawnIO_setup.exe")
    if os.path.isfile(setup) and ctypes.windll.shell32.IsUserAnAdmin():
        run(setup, "-install", "-silent")


LHM_LOCK = threading.Lock()


def _lhm_open():
    if "c" not in LHM:
        LHM["c"] = None
        try:
            pawnio_install()
            import clr
            from System import AppDomain, ResolveEventHandler
            from System.Reflection import Assembly, AssemblyName
            d = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "lhmlib")

            # bez app.config nie ma przekierowań wersji: zależności ładujemy z lhmlib po samej nazwie
            def resolve(_, a):
                f = os.path.join(d, AssemblyName(a.Name).Name + ".dll")
                return Assembly.LoadFrom(f) if os.path.isfile(f) else None

            LHM["resolve"] = ResolveEventHandler(resolve)
            AppDomain.CurrentDomain.AssemblyResolve += LHM["resolve"]
            clr.AddReference(os.path.join(d, "LibreHardwareMonitorLib.dll"))
            from LibreHardwareMonitor.Hardware import Computer
            c = Computer()
            c.IsCpuEnabled = c.IsGpuEnabled = True
            c.Open()
            LHM["c"] = c
        except Exception as e:  # powód zostaje do diagnozy (test_logic go wypisuje)
            LHM["err"] = repr(e)
    return LHM["c"]


def lhm_pick(kind, hw):
    """Temperatura °C z [(typ sprzętu, [(nazwa czujnika, wartość)])]: pierwszy pasujący sprzęt z odczytem.
    Najpierw czujnik główny (CPU Package, Tctl/Tdie, GPU Core), inaczej najwyższy. „Distance to TjMax” to
    zapas do dławienia, nie temperatura."""
    for typ, sens in hw:
        t = {n: v for n, v in sens if v is not None and 0 < v < 150 and "Distance" not in n}
        if typ.startswith(kind) and t:
            main = next((n for n in ("CPU Package", "Core (Tctl/Tdie)", "Core (Tctl)", "GPU Core") if n in t), None)
            return round(t[main] if main else max(t.values()))
    return None


def lhm_temp(kind):
    """kind: początek nazwy HardwareType LHM: "Cpu", "Gpu", "GpuNvidia", "GpuAmd", "GpuIntel". None = brak."""
    c = lhm_open()
    if not c:
        return None
    try:
        from LibreHardwareMonitor.Hardware import SensorType
        hw = []
        for h in c.Hardware:
            if str(h.HardwareType).startswith(kind):
                h.Update()
                hw.append((str(h.HardwareType), [(s.Name, s.Value) for s in h.Sensors
                                                 if s.SensorType == SensorType.Temperature]))
        return lhm_pick(kind, hw)
    except Exception:
        return None


class AdapterInfo(ctypes.Structure):  # adl_structures.h, wersja Windows
    _fields_ = [("iSize", ctypes.c_int), ("iAdapterIndex", ctypes.c_int), ("strUDID", ctypes.c_char * 256),
                ("iBusNumber", ctypes.c_int), ("iDeviceNumber", ctypes.c_int), ("iFunctionNumber", ctypes.c_int),
                ("iVendorID", ctypes.c_int), ("strAdapterName", ctypes.c_char * 256),
                ("strDisplayName", ctypes.c_char * 256), ("iPresent", ctypes.c_int), ("iExist", ctypes.c_int),
                ("strDriverPath", ctypes.c_char * 256), ("strDriverPathExt", ctypes.c_char * 256),
                ("strPNPString", ctypes.c_char * 256), ("iOSDisplayIndex", ctypes.c_int)]


ADL = {}


def adl_open():
    """(dll, kontekst, indeks pierwszej aktywnej karty AMD) z atiadlxx.dll sterownika AMD; None bez karty AMD."""
    if "r" in ADL:
        return ADL["r"]
    ADL["r"] = None
    try:
        dll = ctypes.WinDLL("atiadlxx")
    except OSError:
        return None
    bufs = ADL["bufs"] = []  # pamięć dla ADL musi żyć tak długo jak kontekst

    @ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int)
    def alloc(size):
        bufs.append(ctypes.create_string_buffer(size))
        return ctypes.addressof(bufs[-1])

    ADL["alloc"], ctx, n = alloc, ctypes.c_void_p(), ctypes.c_int()
    if dll.ADL2_Main_Control_Create(alloc, 1, ctypes.byref(ctx)) or dll.ADL2_Adapter_NumberOfAdapters_Get(ctx, ctypes.byref(n)) \
            or n.value < 1:
        return None
    info = (AdapterInfo * n.value)()
    for a in info:
        a.iSize = ctypes.sizeof(AdapterInfo)
    if dll.ADL2_Adapter_AdapterInfo_Get(ctx, info, ctypes.sizeof(info)):
        return None
    for a in info:  # ADL zwraca każdą kartę kilka razy (po wyjściu obrazu)
        act = ctypes.c_int()
        if a.iVendorID == 0x1002 and not dll.ADL2_Adapter_Active_Get(ctx, a.iAdapterIndex, ctypes.byref(act)) and act.value:
            ADL["r"] = dll, ctx, a.iAdapterIndex
            break
    return ADL["r"]


def adl_sensors():
    """(MHz, None, °C) karty AMD na Windowsie przez ADL: Overdrive8 (RX 5000+ i nowe APU), potem OverdriveN,
    Overdrive6 i Overdrive5 dla starszych. None tam, gdzie się nie da."""
    a = adl_open()
    if not a:
        return None, None, None
    dll, ctx, i = a
    log = (ctypes.c_int * 513)(ctypes.sizeof(ctypes.c_int) * 513)  # ADLPMLogDataOutput: size + 256 x (supported, value)
    try:
        if not dll.ADL2_New_QueryPMLogData_Get(ctx, i, log):
            sensor = lambda k: log[1 + 2 * k + 1] if log[1 + 2 * k] else None  # GFXCLK = 1, TEMPERATURE_EDGE = 8
            return sensor(1), None, sensor(8)
    except AttributeError:  # starszy sterownik bez Overdrive8
        pass
    t, tmp = ctypes.c_int(), (ctypes.c_int * 2)(8, 0)  # ADLTemperature: iSize, iTemperature
    for call in (lambda: (dll.ADL2_OverdriveN_Temperature_Get(ctx, i, 1, ctypes.byref(t)), t.value),
                 lambda: (dll.ADL2_Overdrive6_Temperature_Get(ctx, i, ctypes.byref(t)), t.value),
                 lambda: (dll.ADL2_Overdrive5_Temperature_Get(ctx, i, 0, tmp), tmp[1])):
        try:
            rc, v = call()
        except AttributeError:  # funkcji brak w tej wersji sterownika
            continue
        if rc == 0 and v > 0:  # ADL_OK = 0
            return None, None, v // 1000 if v > 1000 else v  # tysięczne części stopnia
    return None, None, None


def gpu_sensors():
    """(bieżące MHz, maksymalne MHz, temperatura °C); None tam, gdzie nie da się odczytać."""
    for card in ([] if WIN else sorted(glob.glob("/sys/class/drm/card[0-9]"))):
        # Intel: act = faktyczne, ale w uśpieniu (RC6) między klatkami daje 0, wtedy cur = ustawione przez sterownik
        act = sysfs(card + "/gt_act_freq_mhz")  # i915
        if act:
            return (mhz(act) or mhz(sysfs(card + "/gt_cur_freq_mhz")),
                    mhz(sysfs(card + "/gt_RP0_freq_mhz") or sysfs(card + "/gt_max_freq_mhz")), package_temp())
        xe = card + "/device/tile0/gt0/freq0"  # xe
        if os.path.isdir(xe):
            return (mhz(sysfs(xe + "/act_freq")) or mhz(sysfs(xe + "/cur_freq")), mhz(sysfs(xe + "/rp0_freq")),
                    hwmon_temp(card) or package_temp())
        sclk = sysfs(card + "/device/pp_dpm_sclk").splitlines()  # AMD: aktywny poziom z '*', ostatni = maksimum
        if sclk:
            return mhz(next((l for l in sclk if "*" in l), "")), mhz(sclk[-1]), hwmon_temp(card)
    rows = nv_query()  # NVIDIA (Windows i sterownik własnościowy na Linuksie)
    num = lambda v: int(v) if isinstance(v, float) else None
    return tuple(num(rows[0][k]) for k in NV_FIELDS[:3]) if rows else (None, None, None)


GL_FLOATS = {"glRotatef": 4, "glTranslatef": 3, "glScalef": 3, "glColor3f": 3, "glNormal3f": 3, "glVertex3f": 3,
             "glClearColor": 4}
CUBE = [((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
        ((0, 0, -1), [(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)]),
        ((0, 1, 0), [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)]),
        ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
        ((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
        ((-1, 0, 0), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)])]


def torus(g, rings=160, sides=80, r1=1.0, r2=0.4):
    """Gęsty torus (rings*sides czworokątów) do testu obciążeniowego."""
    for i in range(rings):
        g.glBegin(8)  # QUAD_STRIP
        for j in range(sides + 1):
            for a in (2 * math.pi * i / rings, 2 * math.pi * (i + 1) / rings):
                b = 2 * math.pi * j / sides
                nx, ny, nz = math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)
                g.glNormal3f(nx, ny, nz)
                g.glVertex3f((r1 + r2 * math.cos(b)) * math.cos(a), (r1 + r2 * math.cos(b)) * math.sin(a), r2 * nz)
        g.glEnd()


def gpu_render(q, sec, heavy=False):
    """Osobny proces (SDL i Tk w jednym procesie się gryzą): pełnoekranowa scena OpenGL, FPS i taktowanie
    na żywo, na końcu ocena operatora T/N. heavy = test obciążeniowy: gęste torusy, bez limitu FPS,
    przerwanie przy GPU_MAX_TEMP. Wynik dict w kolejce q."""
    try:
        q.put(_gpu_render(sec, heavy))
    except Exception as e:
        q.put({"blad": str(e)})


def _gpu_render(sec, heavy=False, grid=7):
    import ctypes, ctypes.util
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    if heavy:  # bez synchronizacji z odświeżaniem ekranu: Mesa i NVIDIA na Linuksie
        os.environ.update(vblank_mode="0", __GL_SYNC_TO_VBLANK="0")
    import pygame
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption("Test GPU")
    d = pygame.display.Info()  # okno 80% pulpitu zamiast pełnego ekranu
    pygame.display.set_mode((d.current_w * 4 // 5, d.current_h * 4 // 5), pygame.OPENGL | pygame.DOUBLEBUF)
    w, h = pygame.display.get_surface().get_size()
    # GL 1.1 przez ctypes zamiast PyOpenGL (bez zależności i kłopotów z PyInstallerem)
    g = ctypes.WinDLL("opengl32") if WIN else ctypes.CDLL(ctypes.util.find_library("GL") or "libGL.so.1")
    for name, n in GL_FLOATS.items():
        getattr(g, name).argtypes = [ctypes.c_float] * n
    g.glFrustum.argtypes = g.glOrtho.argtypes = [ctypes.c_double] * 6
    g.glGetString.restype = ctypes.c_char_p
    if heavy and WIN:  # Windows: wglSwapIntervalEXT(0)
        g.wglGetProcAddress.restype = ctypes.c_void_p  # domyślny int ucinał 64-bitowy adres -> access violation
        swap = g.wglGetProcAddress(b"wglSwapIntervalEXT")
        if swap:
            ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int)(swap)(0)
    info = {k: (g.glGetString(v) or b"?").decode(errors="replace")
            for k, v in (("renderer", 0x1F01), ("vendor", 0x1F00), ("wersja", 0x1F02))}
    g.glViewport(0, 0, w, h)
    g.glMatrixMode(0x1701)  # PROJECTION
    f = 0.1 * math.tan(math.radians(22.5))  # perspektywa 45°
    g.glFrustum(-f * w / h, f * w / h, -f, f, 0.1, 100)
    g.glMatrixMode(0x1700)  # MODELVIEW
    for cap in (0x0B71, 0x0B50, 0x4000, 0x0B57, 0x0BA1):  # DEPTH_TEST, LIGHTING, LIGHT0, COLOR_MATERIAL, NORMALIZE
        g.glEnable(cap)
    g.glLightfv(0x4000, 0x1203, (ctypes.c_float * 4)(5, 5, 10, 1))
    cube = g.glGenLists(1)
    g.glNewList(cube, 0x1300)
    if heavy:
        torus(g)
    else:
        g.glBegin(7)  # QUADS
        for nrm, verts in CUBE:
            g.glNormal3f(*nrm)
            for v in verts:
                g.glVertex3f(*v)
        g.glEnd()
    g.glEndList()
    font = pygame.font.Font(font_path(True), 28)

    def text(msg, top):
        s = font.render(msg, True, (255, 255, 255), (0, 0, 0))
        data = pygame.image.tostring(s, "RGBA", True)
        for cap in (0x0B50, 0x0B71):
            g.glDisable(cap)
        g.glMatrixMode(0x1701)
        g.glPushMatrix()
        g.glLoadIdentity()
        g.glOrtho(0, w, 0, h, -1, 1)
        g.glMatrixMode(0x1700)
        g.glLoadIdentity()
        g.glRasterPos2i(20 if top else max(0, (w - s.get_width()) // 2), h - s.get_height() - 20 if top else 40)
        g.glDrawPixels(s.get_width(), s.get_height(), 0x1908, 0x1401, data)  # RGBA, UNSIGNED_BYTE
        g.glMatrixMode(0x1701)
        g.glPopMatrix()
        g.glMatrixMode(0x1700)
        for cap in (0x0B50, 0x0B71):
            g.glEnable(cap)

    start = sec_start = time.time()
    frames = sec_frames = 0
    live = fps = op = None
    # czujniki w osobnym wątku: nvidia-smi na Windowsie trwa setki ms i szarpało animacją co sekundę.
    # Na Windowsie tylko nvidia-smi, więc gdy rysuje inna karta (hybryda z Intelem), jej dane byłyby mylące.
    # Windows: taktowanie NVIDIA przez NVML/nvidia-smi, AMD przez ADL; temperatura z LibreHardwareMonitor (karta,
    # która rysuje), a bez niego jak dotąd: NVML, ADL, a dla Intela temperatura CPU (ten sam układ)
    ren = info["renderer"].lower()
    nv, amd = "nvidia" in ren, "amd" in ren or "radeon" in ren

    def read():
        if not WIN:
            return gpu_sensors()
        if nv:
            c, m, t = gpu_sensors()
            return c, m, lhm_temp("GpuNvidia") or t
        if amd:
            c, m, t = adl_sensors()
            return c, m, lhm_temp("GpuAmd") or t or zone_temp()
        return None, None, lhm_temp("GpuIntel") or package_temp()

    sens, stop = {"v": read()}, threading.Event()

    def poll():
        while not stop.wait(1):
            sens["v"] = read()

    threading.Thread(target=poll, daemon=True).start()
    cur, mx, temp = sens["v"]
    freqs = [cur] if cur is not None else []
    temps = [temp] if temp is not None else []
    while op is None:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                op = "przerwano"
            elif ev.type == pygame.KEYDOWN and fps is not None and op is None and ev.key in (pygame.K_t, pygame.K_n):
                op = "ok" if ev.key == pygame.K_t else "artefakty"
        now = time.time()
        t = now - start
        if fps is None and t >= sec:
            fps = frames / t
        if now - sec_start >= 1:  # FPS i taktowanie co sekundę
            live, sec_start, sec_frames = sec_frames / (now - sec_start), now, 0
            cur, mx, temp = sens["v"]
            if fps is None:
                freqs += [cur] if cur is not None else []
                temps += [temp] if temp is not None else []
            if heavy and temp is not None and temp >= GPU_MAX_TEMP:
                fps, op = frames / t, "przegrzanie"
                break
        g.glClearColor(0.05, 0.05, 0.1, 1)
        g.glClear(0x4000 | 0x100)
        g.glLoadIdentity()
        g.glTranslatef(0, 0, -32)
        g.glRotatef(t * 20, 0.3, 1, 0.1)
        for i in range(grid):
            for j in range(grid):
                for k in range(grid):
                    g.glPushMatrix()
                    g.glTranslatef((i - grid / 2) * 2.5, (j - grid / 2) * 2.5, (k - grid / 2) * 2.5)
                    g.glRotatef(t * 90 + i * 30, 1, j, k)
                    g.glScalef(0.5, 0.5, 0.5)
                    g.glColor3f(i / grid, j / grid, 0.5 + 0.5 * math.sin(t + k))
                    g.glCallList(cube)
                    g.glPopMatrix()
        clock = f"GPU: {cur} / {mx or '?'} MHz" if cur is not None else "GPU: taktowanie nieznane"
        clock += f"   {temp} °C" if temp is not None else ""
        clock += f"   pozostało {max(0, sec - t):.0f} s" if fps is None else ""
        text(f"FPS: {live:.0f}   {clock}" if live is not None else clock, True)
        if fps is not None:
            text(f"Średnio {fps:.0f} FPS. Obraz bez pasków i migających pikseli?  T = tak,  N = nie", False)
        pygame.display.flip()
        frames += 1
        sec_frames += 1
    stop.set()
    pygame.quit()
    return {**info, "fps": fps, "operator": op, "mhz": (min(freqs), max(freqs), mx) if freqs else None,
            "temp": max(temps) if temps else None, "obciazenie": heavy}


def gpu_verdict(cards, r, min_fps=GPU_MIN_FPS):
    """(ok, szczegóły) z listy kart i wyniku gpu_render. W teście obciążeniowym FPS nie jest kryterium."""
    heavy = r.get("obciazenie")
    min_fps = 0 if heavy else min_fps
    label = f"Obciążeniowy OpenGL ({GPU_STRESS_SEC // 60} min)" if heavy else "Szybki (15 s)"
    desc = "; ".join(f"{c['nazwa']} ({c['sterownik'] or 'brak sterownika'}"
                     f"{f', {c['vram']} MB' if c['vram'] else ''})" for c in cards) or "nie wykryto karty"
    if "blad" in r:
        return False, f"{label}: urządzenie {desc}, {errs_txt([f'błąd OpenGL: {r['blad']}'])}"
    errs = [e for bad, e in ((not cards, "brak karty"),
                             (any(not c["sterownik"] for c in cards), "brak sterownika"),
                             (any(s in r["renderer"].lower() for s in SOFT_GL), "renderowanie programowe"),
                             (r["fps"] is None or r["fps"] < min_fps, f"FPS poniżej {min_fps}"),
                             ((r.get("temp") or 0) >= GPU_MAX_TEMP, f"przegrzanie (≥ {GPU_MAX_TEMP} °C)"),
                             (r["operator"] == "przegrzanie", "przerwano z powodu temperatury")) if bad]
    m = r.get("mhz") or (None, None, None)
    op = {"ok": "OK", "artefakty": "artefakty", "przerwano": "przerwano"}.get(r["operator"], "brak")
    errs += [] if op in ("OK", "brak") else [op]
    return not errs, ", ".join(x for x in (f"{label}: urządzenie {r['renderer']}",
                               f"średnio {r['fps']:.0f} FPS" if r["fps"] is not None else None,
                               temp_txt(r.get("temp")), clk_txt(*m),
                               f"ocena operatora: {op}" if op != "brak" else None, errs_txt(errs)) if x)


def in_process(target, args, tick=lambda msg: None):
    """target(q, *args) w osobnym procesie, zwraca dict, który włożył do q. Napisy z q idą do tick
    (postęp na żywo); tick(None) co 0,1 s, żeby okno mogło się odświeżać."""
    ctx = mp.get_context("spawn")  # bez fork: dziecko nie dziedziczy połączenia Tk z serwerem X
    q = ctx.Queue()
    p = ctx.Process(target=target, args=(q, *args), daemon=True)
    p.start()
    r = None
    while not isinstance(r, dict):
        try:
            r = q.get(timeout=0.1)
            tick(r if isinstance(r, str) else None)
        except queue.Empty:
            tick(None)
            if not p.is_alive():
                try:
                    r = q.get(timeout=1)
                except queue.Empty:
                    r = {"blad": f"proces testu zakończył się (kod {p.exitcode})"}
    p.join(5)
    return r


def gpu_preference(on):
    """Windows, laptopy z dwiema kartami: proces testu (FinalTester.exe przy spawn) dostaje w ustawieniach grafiki
    Windows „wysoką wydajność”, czyli kartę NVIDIA/AMD zamiast Intela. Bez admina (HKCU). Wpis usuwamy po teście,
    o ile to my go dodaliśmy, żeby nie zostawiać zmian na laptopie klienta."""
    import winreg
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences")
    with key:
        if on:
            try:
                winreg.QueryValueEx(key, sys.executable)
                return False  # użytkownik ma już własne ustawienie, nie ruszamy
            except OSError:
                winreg.SetValueEx(key, sys.executable, 0, winreg.REG_SZ, "GpuPreference=2;")
                return True
        winreg.DeleteValue(key, sys.executable)


def test_gpu(sec=15, heavy=False):
    cards = gpu_cards()
    try:
        added = WIN and len(cards) > 1 and gpu_preference(True)
    except OSError:  # brak dostępu do rejestru: test idzie na karcie domyślnej
        added = False
    try:
        return gpu_verdict(cards, in_process(gpu_render, (sec, heavy)))
    finally:
        if added:
            try:
                gpu_preference(False)
            except OSError:
                pass


# Test obliczeniowy CUDA: port trybu frequency-max z github.com/shermanlo77/gpu-cpu-stress-tests
# (gałąź fix-parallel-deadlock: każda karta we własnym wątku z własnym kontekstem). Zamiast cupy/pynvml
# (setki MB, CUDA Toolkit) sterownik NVIDIA wprost przez ctypes: nvcuda.dll / libcuda.so.1, a jądro jako PTX,
# który sterownik sam kompiluje. Dodatkowo wynik jądra jest deterministyczny, więc każda różnica między
# przebiegami to błąd obliczeń (niestabilny układ / pamięć karty).
BURN_PTX = rb"""
.version 6.0
.target sm_50
.address_size 64
.visible .entry burn(.param .u64 out, .param .u32 n, .param .u32 iters)
{
    .reg .pred %p<3>;
    .reg .f32 %f<4>;
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [out];
    ld.param.u32 %r1, [n];
    ld.param.u32 %r2, [iters];
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %ctaid.x;
    mov.u32 %r5, %tid.x;
    mad.lo.s32 %r6, %r4, %r3, %r5;
    setp.ge.s32 %p1, %r6, %r1;
    @%p1 bra DONE;
    cvt.rn.f32.s32 %f1, %r6;
    fma.rn.f32 %f1, %f1, 0f358637BD, 0f3F000000;
    mov.u32 %r7, 0;
LOOP:
    setp.ge.s32 %p2, %r7, %r2;
    @%p2 bra STORE;
    sin.approx.f32 %f2, %f1;
    cos.approx.f32 %f3, %f1;
    mul.f32 %f1, %f2, %f3;
    ex2.approx.f32 %f2, %f1;
    abs.f32 %f3, %f1;
    add.f32 %f3, %f3, 0f3F800000;
    lg2.approx.f32 %f3, %f3;
    mul.f32 %f1, %f2, %f3;
    fma.rn.f32 %f1, %f1, %f1, 0f3F800000;
    rcp.approx.f32 %f1, %f1;
    add.s32 %r7, %r7, 1;
    bra LOOP;
STORE:
    cvta.to.global.u64 %rd2, %rd1;
    mul.wide.s32 %rd3, %r6, 4;
    add.s64 %rd2, %rd2, %rd3;
    st.global.f32 [%rd2], %f1;
DONE:
    ret;
}
"""
NV_FIELDS = ("clocks.gr", "clocks.max.gr", "temperature.gpu", "utilization.gpu", "power.draw", "hw_slowdown")
# nazwa pola dławienia zależy od wersji sterownika; nieznane pole = nvidia-smi nie zwraca nic
NV_SLOWDOWN = ["clocks_event_reasons.hw_slowdown", "clocks_throttle_reasons.hw_slowdown", None]


def nv_smi(out):
    """Wiersze 'nvidia-smi --query-gpu=NV_FIELDS --format=csv,noheader,nounits' -> lista dict (None = brak)."""
    def num(v):
        try:
            return float(v)
        except ValueError:
            return v.strip() if v.strip() in ("Active", "Not Active") else None
    return [dict(zip(NV_FIELDS, map(num, line.split(",")))) for line in out.splitlines() if line.count(",") >= 4]


NVML = {}


def nvml_query():
    """Te same wiersze co nv_smi, ale z biblioteki NVML sterownika (nvml.dll / libnvidia-ml.so.1), bez szukania
    nvidia-smi.exe. Numeracja kart jak CUDA z CUDA_DEVICE_ORDER=PCI_BUS_ID. [] gdy NVML niedostępny."""
    if "lib" not in NVML:
        NVML["lib"] = None
        for name in (["nvml", os.path.expandvars(r"%ProgramFiles%\NVIDIA Corporation\NVSMI\nvml.dll")] if WIN
                     else ["libnvidia-ml.so.1"]):
            try:
                lib = ctypes.CDLL(name)
                if not lib.nvmlInit_v2():
                    NVML["lib"] = lib
                    break
            except (OSError, AttributeError):
                pass
    lib, n, rows = NVML["lib"], ctypes.c_uint(), []
    reasons = lib and (getattr(lib, "nvmlDeviceGetCurrentClocksEventReasons", None) or
                       getattr(lib, "nvmlDeviceGetCurrentClocksThrottleReasons", None))
    if not lib or lib.nvmlDeviceGetCount_v2(ctypes.byref(n)):
        return rows
    for i in range(n.value):
        h, u, util, why = ctypes.c_void_p(), ctypes.c_uint(), (ctypes.c_uint * 2)(), ctypes.c_ulonglong()
        if lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(h)):
            continue
        val = lambda rc, scale=1: u.value / scale if rc == 0 else None
        rows.append({"clocks.gr": val(lib.nvmlDeviceGetClockInfo(h, 0, ctypes.byref(u))),  # 0 = GRAPHICS
                     "clocks.max.gr": val(lib.nvmlDeviceGetMaxClockInfo(h, 0, ctypes.byref(u))),
                     "temperature.gpu": val(lib.nvmlDeviceGetTemperature(h, 0, ctypes.byref(u))),  # 0 = GPU
                     "utilization.gpu": float(util[0]) if lib.nvmlDeviceGetUtilizationRates(h, util) == 0 else None,
                     "power.draw": val(lib.nvmlDeviceGetPowerUsage(h, ctypes.byref(u)), 1000),  # mW
                     "hw_slowdown": ("Active" if why.value & 0x8 else "Not Active")  # ClocksThrottleReasonHwSlowdown
                     if reasons and reasons(h, ctypes.byref(why)) == 0 else None})
    return rows


def nv_query():
    """Czujniki kart NVIDIA: NVML, a gdy go brak, nvidia-smi (przy pierwszym wywołaniu szuka nazwy pola dławienia,
    którą zna sterownik)."""
    rows = nvml_query()
    if rows:
        return rows
    while True:
        last = NV_SLOWDOWN[0]
        rows = nv_smi(run("nvidia-smi", "--query-gpu=" + ",".join(NV_FIELDS[:5] + ((last,) if last else ())),
                          "--format=csv,noheader,nounits"))
        if rows or len(NV_SLOWDOWN) == 1:
            return rows
        NV_SLOWDOWN.pop(0)


def cuda_burn(q, sec):
    try:
        q.put(_cuda_burn(q, sec))
    except Exception as e:
        q.put({"blad": str(e)})


def _cuda_burn(q, sec, n=1 << 20, block=256):
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"  # numeracja jak w nvidia-smi
    try:
        cu = ctypes.WinDLL("nvcuda") if WIN else ctypes.CDLL("libcuda.so.1")
    except OSError:
        return {"blad": "brak sterownika NVIDIA z obsługą CUDA"}

    def ck(rc, what):
        if rc:
            msg = ctypes.c_char_p()
            cu.cuGetErrorString(rc, ctypes.byref(msg))
            raise RuntimeError(f"{what}: {(msg.value or b'').decode()} ({rc})")

    cu.cuMemAlloc_v2.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t]
    cu.cuMemcpyDtoH_v2.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_size_t]
    cu.cuLaunchKernel.argtypes = [ctypes.c_void_p] + [ctypes.c_uint] * 7 + [ctypes.c_void_p] * 3
    ck(cu.cuInit(0), "cuInit")
    count = ctypes.c_int()
    ck(cu.cuDeviceGetCount(ctypes.byref(count)), "cuDeviceGetCount")
    if not count.value:
        return {"blad": "brak karty z obsługą CUDA"}
    stop, cards = threading.Event(), [{"nr": i, "iter": 0, "bledy": 0} for i in range(count.value)]

    def burn(c):
        dev, ctx, mod, fn, buf = ctypes.c_int(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_uint64()
        try:
            ck(cu.cuDeviceGet(ctypes.byref(dev), c["nr"]), "cuDeviceGet")
            name = ctypes.create_string_buffer(100)
            cu.cuDeviceGetName(name, 100, dev)
            c["nazwa"] = name.value.decode(errors="replace")
            ck(cu.cuCtxCreate_v2(ctypes.byref(ctx), 0, dev), "cuCtxCreate")  # kontekst bieżący dla tego wątku
            ck(cu.cuModuleLoadData(ctypes.byref(mod), BURN_PTX), "cuModuleLoadData")
            ck(cu.cuModuleGetFunction(ctypes.byref(fn), mod, b"burn"), "cuModuleGetFunction")
            ck(cu.cuMemAlloc_v2(ctypes.byref(buf), n * 4), "cuMemAlloc")
            iters, host, ref = ctypes.c_int(64), (ctypes.c_float * n)(), None
            cn = ctypes.c_int(n)
            args = (ctypes.c_void_p * 3)(*map(ctypes.addressof, (buf, cn, iters)))

            def launch():
                ck(cu.cuLaunchKernel(fn, (n + block - 1) // block, 1, 1, block, 1, 1, 0, None, args, None), "cuLaunchKernel")
                ck(cu.cuCtxSynchronize(), "cuCtxSynchronize")

            t = 0
            while t < 0.05 and iters.value < 1 << 16:  # ~50 ms na wywołanie: Windows ubija jądra > 2 s (TDR)
                iters.value *= 2
                t0 = time.time()
                launch()
                t = time.time() - t0
            last = 0
            while not stop.is_set():
                launch()
                c["iter"] += 1
                if time.time() - last >= 1:  # porównanie z pierwszym wynikiem co sekundę
                    last = time.time()
                    ck(cu.cuMemcpyDtoH_v2(host, buf, n * 4), "cuMemcpyDtoH")
                    if ref is None:
                        ref = bytes(host)
                    elif bytes(host) != ref:
                        c["bledy"] += 1
        except Exception as e:
            c["blad"] = str(e)
        finally:
            if ctx.value:
                cu.cuCtxDestroy_v2(ctx)

    threads = [threading.Thread(target=burn, args=(c,), daemon=True) for c in cards]
    for t in threads:
        t.start()
    start, samples = time.time(), [[] for _ in cards]
    while time.time() - start < sec and any(t.is_alive() for t in threads):
        time.sleep(1)
        rows = nv_query()
        for s, row in zip(samples, rows):
            s.append(row)
        hot = [r["temperature.gpu"] for r in rows if isinstance(r["temperature.gpu"], float)]
        q.put("   ".join(f"{c.get('nazwa', 'GPU')}: {r['clocks.gr']:.0f} / {r['clocks.max.gr']:.0f} MHz, "
                         f"{r['temperature.gpu']:.0f} °C, {r['utilization.gpu']:.0f}%"
                         if all(isinstance(r[k], float) for k in NV_FIELDS[:4]) else c.get("nazwa", "GPU")
                         for c, r in zip(cards, rows)) + f"   pozostało {max(0, sec - (time.time() - start)):.0f} s")
        if hot and max(hot) >= GPU_MAX_TEMP:
            for c in cards:
                c["przegrzanie"] = True
            break
    stop.set()
    for t in threads:
        t.join(10)
    for c, s in zip(cards, samples):
        val = lambda k: [r[k] for r in s if isinstance(r[k], float)]
        clk, mx = val("clocks.gr"), val("clocks.max.gr")
        c.update(mhz=(min(clk), max(clk), mx[0] if mx else None) if clk else None,
                 temp=max(val("temperature.gpu"), default=None), util=sum(val("utilization.gpu")) / len(s) if val("utilization.gpu") else None,
                 moc=max(val("power.draw"), default=None), dlawienie=any(r.get("hw_slowdown") == "Active" for r in s))
    return {"karty": cards, "sec": round(time.time() - start)}


def cuda_verdict(r):
    """(ok, szczegóły) z wyniku cuda_burn, w układzie gpu_verdict bez FPS i oceny operatora."""
    label = f"Obliczeniowy CUDA ({GPU_STRESS_SEC // 60} min)"
    if "blad" in r:
        return False, f"{label}: {errs_txt([r['blad']])}"
    parts, ok = [], True
    for c in r["karty"]:
        errs = [e for bad, e in ((c.get("blad"), f"błąd CUDA: {c.get('blad')}"),
                                 (c["bledy"], f"błędne wyniki obliczeń: {c['bledy']}"),
                                 (not c["iter"], "jądro nie ruszyło"),
                                 (c.get("przegrzanie") or (c.get("temp") or 0) >= GPU_MAX_TEMP, f"przegrzanie (≥ {GPU_MAX_TEMP} °C)"),
                                 (c.get("dlawienie"), "sprzętowe dławienie taktowania (HW slowdown)")) if bad]
        ok &= not errs
        parts.append(", ".join(x for x in (f"urządzenie {c.get('nazwa', 'GPU %d' % c['nr'])}", temp_txt(c.get("temp")),
                                           clk_txt(*(c.get("mhz") or (None, None, None))), errs_txt(errs)) if x))
    return ok, f"{label}: " + "; ".join(parts)


def test_cuda(sec=GPU_STRESS_SEC, tick=lambda msg: None):
    return cuda_verdict(in_process(cuda_burn, (sec,), tick))


# ---------------------------------------------------------------- Raport
SKIP = "POMINIĘTY"


def verdict(results, names):
    """Pozytywny, gdy każdy wybrany test wykonano lub pominięto, żaden nie ma błędu i co najmniej jeden przeszedł."""
    oks = [results[n][0] for n in names if n in results]
    return len(oks) == len(names) and False not in oks and True in oks


def pending(results, chosen):
    """Wybrane testy do powtórzenia: z błędem, pominięte i niewykonane."""
    return [iid for name, iid in TESTS if iid in chosen and results.get(name, (None,))[0] is not True]


def font_path(bold):
    for p in (r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
              os.path.join(os.path.dirname(AUDIO), "fonts", f"DejaVuSans{'-Bold' if bold else ''}.ttf")):
        if os.path.exists(p):
            return p
    raise FileNotFoundError("Brak czcionki TTF z polskimi znakami")


def safe_name(text):
    """Do nazwy pliku: znaki specjalne (np. '/' w nr naprawy 12/2026) zamieniamy na '_'."""
    return re.sub(r"[^\w-]", "_", str(text or "").strip()).strip("_")


def report(info, operator, repair, results, names):
    pdf = FPDF()
    pdf.add_font("F", "", font_path(False))
    pdf.add_font("F", "B", font_path(True))
    pdf.add_page()
    pdf.set_font("F", "B", 18)
    pdf.cell(0, 12, "Raport z testów końcowych laptopa", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("F", "", 10)
    now = datetime.datetime.now()
    rows = {"Data": now.strftime("%Y-%m-%d %H:%M"), "Nr naprawy": repair or "-", "Operator": operator or "-", **info}
    with pdf.table(col_widths=(40, 150), first_row_as_headings=False) as t:
        for k, v in rows.items():
            t.row([k, str(v)])
    passed = verdict(results, names)
    skipped = [n for n in names if n in results and results[n][0] is None]
    pdf.ln(5)
    pdf.set_font("F", "B", 14)
    pdf.set_text_color(0, 140, 0) if passed else pdf.set_text_color(200, 0, 0)
    pdf.cell(0, 10, f"WYNIK: {'POZYTYWNY' if passed else 'NEGATYWNY'}" + (f" (pominięto: {', '.join(skipped)})" if skipped else ""), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0)
    pdf.set_font("F", "", 10)
    with pdf.table(col_widths=(30, 22, 138), text_align="LEFT") as t:
        t.row(["Test", "Wynik", "Szczegóły"])
        for name in names:
            ok, det = results.get(name, (None, "nie wykonano"))
            t.row([name, {True: "OK", False: "BŁĄD", None: SKIP}[ok] if name in results else "-", det])
    name = safe_name(repair or info.get("Nr seryjny")) or "laptop"
    path = os.path.join(OUT, f"raport_{name}_{now:%Y%m%d_%H%M%S}.pdf")
    pdf.output(path)
    return path


# ---------------------------------------------------------------- GUI
TESTS = [("CPU", "cpu"), ("RAM", "ram"), ("GPU", "gpu"), ("Dysk", "disk"), ("Bateria", "bat"),
         ("Zasilacz", "chg"), ("LAN", "lan"), ("Wi-Fi", "wifi"), ("Klawiatura", "kbd"), ("Touchpad", "tp"),
         ("Ekran", "scr"), ("Porty USB", "usb"), ("Kamera", "cam"), ("Mikrofon", "mic"), ("Dźwięk", "snd")]
NAMES = {iid: name for name, iid in TESTS}
CHOSEN = os.path.join(OUT, "wybrane_testy.json")
ICONS = os.path.join(os.path.dirname(AUDIO), "icons")
REPO = "https://github.com/artekw/final-tester"
try:  # version.txt zapisuje CI przy budowaniu (tag v* albo build-N)
    with open(os.path.join(os.path.dirname(AUDIO), "version.txt")) as fh:
        VERSION = fh.read().strip()
except OSError:
    VERSION = "dev"
COLS = 5
COLORS = {True: ("OK", "#cfc"), False: ("BŁĄD", "#fcc"), None: (SKIP, "#ffc")}


class App:
    def __init__(self):
        os.makedirs(OUT, exist_ok=True)
        self.root = r = tk.Tk()
        r.title("Final Tester")
        r.iconphoto(True, tk.PhotoImage(file=os.path.join(ICONS, "cpu.png")))  # ikona okna = CPU
        self.results, self.details = {}, {}
        self.info = sysinfo()
        info = "\n".join(f"{k}: {v}" for k, v in self.info.items())
        ttk.Label(r, text=info, justify="left", padding=10).pack(anchor="w")
        f = ttk.Frame(r, padding=(10, 0))
        f.pack(fill="x")
        ttk.Label(f, text="Operator:").pack(side="left")
        self.op = ttk.Entry(f, width=30)
        self.op.pack(side="left", padx=5)
        ttk.Label(f, text="Nr naprawy:").pack(side="left", padx=(15, 0))
        self.repair = ttk.Entry(f, width=20)
        self.repair.pack(side="left", padx=5)
        try:
            with open(CHOSEN) as fh:
                on = set(json.load(fh)) & set(NAMES)
        except (OSError, ValueError):
            on = set(NAMES)
        # siatka kafelków: klik w ikonę = uruchom test, ptaszek = wybór do kolejki
        grid = tk.Frame(r, padx=10, pady=5)
        grid.pack()
        self.tiles, self.vars = {}, {}
        for i, (name, iid) in enumerate(TESTS):
            t = tk.Frame(grid)
            t.grid(row=i // COLS, column=i % COLS, padx=8, pady=8)
            img = tk.PhotoImage(file=os.path.join(ICONS, f"{iid}.png"))
            lab = tk.Label(t, image=img, text=f"{name}\n", compound="top", font=("Segoe UI", 11),
                           width=130, height=110, cursor="hand2")
            lab.img = img
            lab.pack()
            self.vars[iid] = v = tk.BooleanVar(r, iid in on)
            chk = tk.Checkbutton(t, text="w kolejce", variable=v, command=self.save_choice, takefocus=False,
                                 highlightthickness=0, bd=0)
            chk.pack()
            lab.bind("<Button-1>", lambda e, i=iid: self.run_one(i))
            for w in (t, lab, chk):
                w.bind("<Enter>", lambda e, i=iid: self.hint.set(f"{NAMES[i]}: {self.details.get(i, 'kliknij, aby uruchomić')}"))
            self.tiles[iid] = (t, lab, chk)
            self.paint(iid, "", r.cget("bg"))
        self.hint = tk.StringVar(r, "Kliknij ikonę, aby uruchomić test. Najedź na kafelek, aby zobaczyć szczegóły.")
        ttk.Label(r, textvariable=self.hint, wraplength=780, padding=(10, 0)).pack(fill="x")
        b = ttk.Frame(r, padding=10)
        b.pack(fill="x")
        ttk.Button(b, text="Uruchom wybrane", command=self.run_all).pack(side="left")
        ttk.Button(b, text="Uruchom niezaliczone",
                   command=lambda: self.run_all(pending(self.results, self.on))).pack(side="left", padx=5)
        ttk.Button(b, text="Zaznacz wszystkie / żaden", command=self.toggle_all).pack(side="left")
        ttk.Button(b, text="Generuj raport PDF", command=self.pdf).pack(side="right")
        bar = tk.Frame(r, bd=1, relief="sunken")  # pasek stanu
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, text=f"Final Tester {VERSION}").pack(side="left", padx=5)
        link = tk.Label(bar, text=REPO, fg="blue", cursor="hand2", font=("Segoe UI", 9, "underline"))
        link.pack(side="right", padx=5)
        link.bind("<Button-1>", lambda e: __import__("webbrowser").open(REPO))

    @property
    def on(self):
        return {iid for iid, v in self.vars.items() if v.get()}

    def toggle_all(self):
        all_on = self.on == set(NAMES)
        for v in self.vars.values():
            v.set(not all_on)
        self.save_choice()

    def save_choice(self):
        try:
            with open(CHOSEN, "w") as fh:
                json.dump(sorted(self.on), fh)
        except OSError:
            pass

    def paint(self, iid, word, color, det=None):
        t, lab, chk = self.tiles[iid]
        for w in (t, lab, chk):
            w.configure(bg=color)
        chk.configure(activebackground=color, selectcolor="white")
        lab.configure(text=f"{NAMES[iid]}\n{word}")
        if det is not None:
            self.details[iid] = det
            self.hint.set(f"{NAMES[iid]}: {det}")

    def bg(self, fn):
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("r", fn()), daemon=True)
        t.start()
        while t.is_alive():
            self.root.update()
            time.sleep(0.05)
        return out.get("r", (False, "Błąd wykonania testu"))

    def run_one(self, iid):
        m = GPU_STRESS_SEC // 60
        mode = self.choose("Test CPU", "Rodzaj testu CPU", (("Szybki (20 s)", "quick"),
                           (f"Stress Test ({CPU_STRESS_SEC // 60} min)", "stress")), cancel="x") if iid == "cpu" else \
            self.choose("Test GPU", "Rodzaj testu GPU", ((f"Obciążeniowy OpenGL ({m} min)", "heavy"),
                        (f"Obliczeniowy CUDA, NVIDIA ({m} min)", "cuda"), ("Szybki (15 s)", "quick")), cancel="x") \
            if iid == "gpu" else None
        if mode == "x":  # okno wyboru zamknięte krzyżykiem = bez testu
            return
        self.paint(iid, "…", "#def", "w toku")
        self.root.update()
        try:
            if iid == "kbd": r = test_keyboard(self.root)
            elif iid == "tp": r = test_touchpad(self.root)
            elif iid == "snd": r = test_sound(self.root)
            elif iid == "mic": r = test_mic(self.root)
            elif iid == "usb": r = test_usb(self.root)
            elif iid == "chg": r = test_charging(self.root)
            elif iid == "scr": r = test_screen(self.root)
            elif iid == "lan": r = test_lan(self.root)
            elif iid == "cam": r = test_camera(self.root)
            elif iid == "cpu":
                stress = mode == "stress"
                tick = lambda msg: (self.hint.set(f"CPU: {msg}") if msg else None, self.root.update())
                r = test_cpu(CPU_STRESS_SEC, tick, f"Stress Test ({CPU_STRESS_SEC // 60} min)") if stress else test_cpu(tick=tick)
            elif iid == "gpu":
                if mode == "cuda":
                    r = test_cuda(tick=lambda msg: (self.hint.set(f"CUDA: {msg}") if msg else None, self.root.update()))
                else:
                    r = self.bg(lambda: test_gpu(GPU_STRESS_SEC, True) if mode == "heavy" else test_gpu())
            else: r = self.bg({"ram": test_ram, "wifi": test_wifi,
                                 "bat": test_battery, "disk": test_disk}[iid])
        except Exception as e:
            r = (False, f"Wyjątek: {e}")
        ok, det = r
        self.results[NAMES[iid]] = (ok, det)
        self.paint(iid, *COLORS[bool(ok)], det)

    def ask_next(self, iid):
        """Okno przed testem w trybie seryjnym: 'run', 'skip' albo 'stop'."""
        return self.choose("Następny test", f"Następny test: {NAMES[iid]}",
                           (("Start", "run"), ("Pomiń", "skip"), ("Przerwij", "stop")))

    def choose(self, title, msg, options, cancel=None):
        """Okno z przyciskami (napis, wartość); zwraca wartość, zamknięcie okna = cancel albo ostatnia. Enter/Spacja =
        pierwszy przycisk, ale dopiero przy puszczeniu klawisza, żeby puszczenie nie trafiło do testu klawiatury."""
        win = tk.Toplevel(self.root, padx=30, pady=20)
        win.title(title)
        modal(win)
        tk.Label(win, text=msg, font=("Segoe UI", 14)).pack()
        res = {"r": cancel or options[-1][1]}
        b = tk.Frame(win)
        b.pack(pady=(10, 0))
        start = None
        for text, val in options:
            btn = ttk.Button(b, text=text, takefocus=False,
                             command=lambda v=val: (res.update(r=v), win.destroy()))
            btn.pack(side="left", padx=5)
            btn.bind("<space>", lambda e: "break")  # ttk odpala przycisk już przy wciśnięciu
            start = start or btn
        for k in ("<KeyRelease-Return>", "<KeyRelease-KP_Enter>", "<KeyRelease-space>"):
            win.bind(k, lambda e: start.invoke())
        start.focus_force()
        self.root.wait_window(win)
        return res["r"]

    def run_all(self, iids=None):
        iids = [iid for _, iid in TESTS if iid in self.on] if iids is None else iids
        if not iids:
            return messagebox.showinfo("Testy", "Brak testów do uruchomienia.")
        for iid in iids:
            a = self.ask_next(iid)
            if a == "stop":
                return
            if a == "skip":
                self.results[NAMES[iid]] = (None, "pominięty przez operatora")
                self.paint(iid, *COLORS[None], "pominięty przez operatora")
            else:
                self.run_one(iid)
        self.pdf()

    def pdf(self):
        try:
            path = report(self.info, self.op.get(), self.repair.get().strip(), self.results,
                          [n for n, iid in TESTS if iid in self.on])
        except Exception as e:
            return messagebox.showerror("Raport", str(e))
        if WIN:
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) \
                if shutil.which("xdg-open") else None
        messagebox.showinfo("Raport", f"Zapisano:\n{path}")


if __name__ == "__main__":
    mp.freeze_support()
    if WIN:  # LHM (i ew. instalacja PawnIO) w tle od startu, zanim test poprosi o temperaturę
        threading.Thread(target=lhm_open, daemon=True).start()
    App().root.mainloop()
