"""Final Tester - testy końcowe laptopa (Windows) z raportem PDF."""
import ctypes, datetime, hashlib, io, json, math, multiprocessing as mp, os, re, socket
import subprocess, sys, threading, time, wave
from array import array
import tkinter as tk
from tkinter import messagebox, ttk

import cv2, psutil
from fpdf import FPDF

OUT = os.path.join(os.path.expanduser("~"), "Documents", "FinalTester")
WIN = sys.platform == "win32"


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="oem" if WIN else None,
                              errors="replace", timeout=30,
                              creationflags=0x08000000 if WIN else 0).stdout.strip()
    except Exception:
        return ""


def ps(cmd):
    return run("powershell", "-NoProfile", "-Command", cmd)


def sysinfo():
    raw = ps("[pscustomobject]@{Producent=(gcim Win32_ComputerSystem).Manufacturer;"
             "Model=(gcim Win32_ComputerSystem).Model;'Nr seryjny'=(gcim Win32_BIOS).SerialNumber;"
             "Procesor=(gcim Win32_Processor).Name -join ', ';System=(gcim Win32_OperatingSystem).Caption}"
             " | ConvertTo-Json")
    try:
        return json.loads(raw)
    except ValueError:
        return {"System": sys.platform}


# ---------------------------------------------------------------- RAM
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
    mods = ps("gcim Win32_PhysicalMemory | % {'{0} GB {1} MHz {2}' -f ($_.Capacity/1GB),$_.Speed,$_.Manufacturer}")
    det = f"Pamięć: {vm.total / 2**30:.1f} GB. Moduły: {mods.replace(chr(10), '; ') or '?'}. " \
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
    sec, expect = args
    rounds = errors = 0
    end = time.time() + sec
    while time.time() < end:
        rounds += 1
        errors += chain() != expect
    return rounds, errors


def test_cpu(sec=20):
    n = os.cpu_count()
    with mp.Pool(n) as pool:
        res = pool.map_async(burn, [(sec, chain())] * n)
        load = psutil.cpu_percent(interval=sec / 2)
        res = res.get()
    errors = sum(e for _, e in res)
    freq = psutil.cpu_freq()
    det = (f"{psutil.cpu_count(False)} rdzeni / {n} wątków, {freq.max if freq else '?'} MHz. "
           f"Obciążenie {sec}s: {load:.0f}%, wynik {sum(r for r, _ in res)} pkt, błędów obliczeń: {errors}")
    return errors == 0, det


# ---------------------------------------------------------------- Wi-Fi
def test_wifi():
    if WIN and ps("(Get-NetAdapter -Physical | ? NdisPhysicalMedium -eq 9 | measure).Count") in ("", "0"):
        return False, "Nie wykryto karty Wi-Fi"
    iface = run("netsh", "wlan", "show", "interfaces")
    ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", iface, re.M)
    sig = re.search(r"(\d+)%", iface)
    nets = len(re.findall(r"^SSID \d+", run("netsh", "wlan", "show", "networks"), re.M))
    try:
        socket.create_connection(("8.8.8.8", 53), 3).close()
        net = True
    except OSError:
        net = False
    det = (f"Widoczne sieci: {nets}. Połączono: {ssid.group(1) if ssid else 'nie'}"
           f"{f', sygnał {sig.group(1)}%' if sig else ''}. Internet: {'tak' if net else 'nie'}")
    return nets > 0 or bool(ssid), det


# ---------------------------------------------------------------- Kamera
def test_camera():
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW if WIN else cv2.CAP_ANY)
    frame, n, key = None, 0, -1
    while cam.isOpened() and key not in (27, 32):
        ok, f = cam.read()
        if not ok:
            break
        frame, n = f, n + 1
        cv2.imshow("Kamera: SPACJA = obraz OK, ESC = blad", f)
        key = cv2.waitKey(30)
    cam.release()
    cv2.destroyAllWindows()
    if frame is None:
        return False, "Brak obrazu z kamery", None
    shot = os.path.join(OUT, "kamera.jpg")
    cv2.imwrite(shot, frame)
    h, w = frame.shape[:2]
    return key == 32, f"Rozdzielczość {w}x{h}, odebrano {n} klatek, ocena operatora: " + \
        ("OK" if key == 32 else "błąd"), shot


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
# (etykieta, id[, szerokość]); id = Windows virtual-key code albo keysym dla modyfikatorów
L = lambda s: [(c, ord(c)) for c in s]
KEYS = [
    [("Esc", 27)] + [(f"F{i}", 111 + i) for i in range(1, 13)] +
    [("PrtSc", 44), ("Ins", 45), ("Del", 46)],
    [("`", 192)] + L("1234567890") + [("-", 189), ("=", 187), ("⌫", 8, 2)],
    [("Tab", 9, 1.5)] + L("QWERTYUIOP") + [("[", 219), ("]", 221), ("\\", 220, 1.5)],
    [("Caps", 20, 1.8)] + L("ASDFGHJKL") + [(";", 186), ("'", 222), ("Enter", 13, 2.2)],
    [("Shift", "Shift_L", 2.3)] + L("ZXCVBNM") + [(",", 188), (".", 190), ("/", 191),
                                                    ("Shift", "Shift_R", 2.7)],
    [("Ctrl", "Control_L", 1.5), ("Win", "Win_L", 1.2), ("Alt", "Alt_L", 1.2), ("Spacja", 32, 6),
     ("Alt", "Alt_R", 1.2), ("Ctrl", "Control_R", 1.5), ("←", 37), ("↑", 38), ("↓", 40), ("→", 39)],
    [("Home", 36), ("End", 35), ("PgUp", 33), ("PgDn", 34)],
]
# Blok numeryczny przy włączonym NumLock: cyfry mają własne kody VK 96-105
NUMPAD = [
    [("Num", 144), ("/", 111), ("*", 106), ("-", 109)],
    [("7", 103), ("8", 104), ("9", 105), ("+", 107)],
    [("4", 100), ("5", 101), ("6", 102)],
    [("1", 97), ("2", 98), ("3", 99), ("Enter", "KP_Enter")],  # ponytail: Tk zgłasza Enter z numerycznej jako KP_Enter; jeśli nie, operator zatwierdzi brak
    [("0", 96, 2), (",", 110)],
]
MODS = {"Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Win_L", "Win_R", "KP_Enter"}


def test_keyboard(root):
    win = tk.Toplevel(root, padx=10, pady=10)
    win.title("Test klawiatury - naciśnij każdy klawisz")
    win.grab_set()
    top = tk.Frame(win)
    top.pack()
    main, pad = tk.Frame(top), tk.Frame(top)
    main.pack(side="left", anchor="n")
    pad.pack(side="left", anchor="n", padx=(15, 0))

    def draw(parent, layout):
        out = {}
        for row in layout:
            f = tk.Frame(parent)
            f.pack(anchor="w")
            for lbl, kid, *w in row:
                lab = tk.Label(f, text=lbl, width=int(4 * (w[0] if w else 1)), height=2,
                               relief="raised", bg="#ddd", font=("Segoe UI", 10))
                lab.pack(side="left", padx=2, pady=2)
                out[kid] = (lbl, lab)
        return out

    main_keys, pad_keys = draw(main, KEYS), draw(pad, NUMPAD)
    labels = {}
    has_pad = tk.BooleanVar(win, True)
    hit = set()

    def toggle():
        labels.clear()
        labels.update(main_keys)
        if has_pad.get():
            labels.update(pad_keys)
            pad.pack(side="left", anchor="n", padx=(15, 0))
        else:
            pad.pack_forget()
        hit.intersection_update(labels)
        status.configure(text=f"Przetestowano {len(hit)}/{len(labels)}")

    ttk.Checkbutton(win, text="Klawiatura ma blok numeryczny (włącz NumLock)", variable=has_pad,
                    command=toggle, takefocus=False).pack(pady=(5, 0))
    status = tk.Label(win, text="")
    status.pack(pady=5)
    toggle()

    def key(e):
        kid = e.keysym if e.keysym in MODS else e.keycode
        if kid == "Alt_R" or (kid == "Control_L" and e.state & 0x20000):  # AltGr = Ctrl+Alt
            kid = "Alt_R"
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
        res["r"] = (ok, f"Działa {len(hit)}/{len(labels)} klawiszy" +
                    (f". Nie wciśnięto: {', '.join(missing)}" if missing else ""))
        win.destroy()

    b = tk.Frame(win)
    b.pack()
    ttk.Button(b, text="Zakończ test", command=done, takefocus=False).pack(side="left", padx=5)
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
    path = os.path.join(OUT, "battery.xml")
    run("powercfg", "/batteryreport", "/xml", "/output", path)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            design, full, cycles = parse_battery(f.read())
    except OSError:
        design = full = 0
        cycles = []
    det = f"Naładowanie {b.percent:.0f}%, zasilacz: {'podłączony' if b.power_plugged else 'odłączony'}"
    if not design:
        return True, det + ". Brak danych o zużyciu (powercfg)"
    health = 100 * full / design
    return health >= MIN_HEALTH, (f"{det}. Pojemność {full}/{design} mWh = {health:.0f}% fabrycznej"
                                  f"{f', cykle: {cycles[0]}' if cycles else ''}")


# ---------------------------------------------------------------- Dźwięk
def tone(freq, left, sec=1, rate=44100):
    a = array("h")
    for i in range(rate * sec):
        s = int(12000 * math.sin(2 * math.pi * freq * i / rate))
        a.extend((s, 0) if left else (0, s))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(a.tobytes())
    return buf.getvalue()


def test_sound(root):
    import winsound
    sounds = [tone(440, True), tone(660, False)]
    while True:
        for s in sounds:
            winsound.PlaySound(s, winsound.SND_MEMORY)
        ok = messagebox.askyesnocancel(
            "Dźwięk", "Czy usłyszałeś niski ton z LEWEGO, a potem wyższy z PRAWEGO głośnika, bez trzasków?"
                      "\n\nTak = OK, Nie = błąd, Anuluj = odtwórz ponownie", parent=root)
        if ok is not None:
            return ok, f"Lewy 440 Hz, prawy 660 Hz, ocena operatora: {'OK' if ok else 'błąd'}"


# ---------------------------------------------------------------- Mikrofon
MIN_MIC_DB = -40  # dBFS (RMS) nagrania z mową, poniżej = mikrofon martwy/wyciszony


def level_db(x):
    return 20 * math.log10(max(float((x.astype("float64") ** 2).mean()) ** 0.5, 1e-9))


def test_mic(root, sec=4, rate=44100):
    import sounddevice as sd
    messagebox.showinfo("Mikrofon", f"Po kliknięciu OK mów do mikrofonu przez {sec} s "
                                    "(np. licz na głos). Potem nagranie zostanie odtworzone.", parent=root)
    rec = sd.rec(sec * rate, samplerate=rate, channels=1, dtype="float32")
    sd.wait()
    db = level_db(rec)
    sd.play(rec, rate)
    sd.wait()
    heard = messagebox.askyesno("Mikrofon", f"Poziom nagrania: {db:.0f} dBFS.\n\n"
                                            "Czy nagranie jest wyraźne, bez szumów i trzasków?", parent=root)
    return heard and db >= MIN_MIC_DB, (f"Urządzenie: {sd.query_devices(kind='input')['name']}. "
                                        f"Poziom {db:.0f} dBFS (próg {MIN_MIC_DB}), "
                                        f"ocena operatora: {'OK' if heard else 'błąd'}")


# ---------------------------------------------------------------- Touchpad
def test_touchpad(root):
    win = tk.Toplevel(root, padx=10, pady=10)
    win.title("Test touchpada - odłącz mysz USB")
    win.grab_set()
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


# ---------------------------------------------------------------- Raport
def font_path(bold):
    for p in (r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
              f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf"):
        if os.path.exists(p):
            return p
    raise FileNotFoundError("Brak czcionki TTF z polskimi znakami")


def report(info, operator, repair, results, shot):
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
    passed = all(ok for ok, _ in results.values()) and len(results) == len(TESTS)
    pdf.ln(5)
    pdf.set_font("F", "B", 14)
    pdf.set_text_color(0, 140, 0) if passed else pdf.set_text_color(200, 0, 0)
    pdf.cell(0, 10, f"WYNIK: {'POZYTYWNY' if passed else 'NEGATYWNY'}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0)
    pdf.set_font("F", "", 10)
    with pdf.table(col_widths=(30, 22, 138), text_align="LEFT") as t:
        t.row(["Test", "Wynik", "Szczegóły"])
        for name, _ in TESTS:
            ok, det = results.get(name, (None, "nie wykonano"))
            t.row([name, {True: "OK", False: "BŁĄD", None: "-"}[ok], det])
    if shot and os.path.exists(shot):
        pdf.ln(5)
        pdf.cell(0, 8, "Zdjęcie z kamery:", new_x="LMARGIN", new_y="NEXT")
        pdf.image(shot, w=80)
    name = "_".join(filter(None, (re.sub(r"\W", "", str(v)) for v in (repair, info.get("Nr seryjny") or "")))) or "laptop"
    path = os.path.join(OUT, f"raport_{name}_{now:%Y%m%d_%H%M%S}.pdf")
    pdf.output(path)
    return path


# ---------------------------------------------------------------- GUI
TESTS = [("Klawiatura", "kbd"), ("Touchpad", "tp"), ("Ekran", "scr"), ("Kamera", "cam"),
         ("Dźwięk", "snd"), ("Mikrofon", "mic"), ("Bateria", "bat"),
         ("RAM", "ram"), ("CPU", "cpu"), ("Wi-Fi", "wifi")]


class App:
    def __init__(self):
        os.makedirs(OUT, exist_ok=True)
        self.root = r = tk.Tk()
        r.title("Final Tester")
        self.results, self.shot = {}, None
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
        self.tree = ttk.Treeview(r, columns=("w", "d"), height=len(TESTS))
        for c, t, w in (("#0", "Test", 100), ("w", "Wynik", 70), ("d", "Szczegóły", 600)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w)
        for name, iid in TESTS:
            self.tree.insert("", "end", iid=iid, text=name, values=("-", ""))
        self.tree.tag_configure("ok", background="#cfc")
        self.tree.tag_configure("bad", background="#fcc")
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.tree.bind("<Double-1>", lambda e: self.run_one(self.tree.focus()))
        b = ttk.Frame(r, padding=10)
        b.pack(fill="x")
        ttk.Button(b, text="Uruchom wszystkie", command=self.run_all).pack(side="left")
        ttk.Button(b, text="Uruchom zaznaczony",
                   command=lambda: self.run_one(self.tree.focus())).pack(side="left", padx=5)
        ttk.Button(b, text="Generuj raport PDF", command=self.pdf).pack(side="right")

    def bg(self, fn):
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("r", fn()), daemon=True)
        t.start()
        while t.is_alive():
            self.root.update()
            time.sleep(0.05)
        return out.get("r", (False, "Błąd wykonania testu"))

    def run_one(self, iid):
        if not iid:
            return
        name = self.tree.item(iid, "text")
        self.tree.item(iid, values=("…", "w toku"), tags=())
        self.root.update()
        try:
            if iid == "kbd": r = test_keyboard(self.root)
            elif iid == "tp": r = test_touchpad(self.root)
            elif iid == "snd": r = test_sound(self.root)
            elif iid == "mic": r = test_mic(self.root)
            elif iid == "scr": r = test_screen(self.root)
            elif iid == "cam": *r, self.shot = test_camera()
            else: r = self.bg({"ram": test_ram, "cpu": test_cpu, "wifi": test_wifi,
                                 "bat": test_battery}[iid])
        except Exception as e:
            r = (False, f"Wyjątek: {e}")
        ok, det = r
        self.results[name] = (ok, det)
        self.tree.item(iid, values=("OK" if ok else "BŁĄD", det), tags=("ok" if ok else "bad",))

    def run_all(self):
        for _, iid in TESTS:
            self.run_one(iid)
        self.pdf()

    def pdf(self):
        try:
            path = report(self.info, self.op.get(), self.repair.get().strip(), self.results, self.shot)
        except Exception as e:
            return messagebox.showerror("Raport", str(e))
        if WIN:
            os.startfile(path)
        messagebox.showinfo("Raport", f"Zapisano:\n{path}")


if __name__ == "__main__":
    mp.freeze_support()
    App().root.mainloop()
