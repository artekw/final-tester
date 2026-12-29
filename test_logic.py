"""Szybki test logiki bez sprzętu: python test_logic.py"""
import os
import tester

assert tester.parse_battery("<DesignCapacity>50000</DesignCapacity><FullChargeCapacity>41000</FullChargeCapacity>"
                            "<CycleCount>312</CycleCount>") == (50000, 41000, [312])
assert os.path.isfile(tester.AUDIO)
# EDID: 1920x1080 60 Hz (138,5 MHz, 2080x1111), model w tekście FE; w DisplayID ten sam tryb 144 Hz
dtd = bytes.fromhex("1a3680a070381f403020350058c210000018")
edid = bytearray(b"\0\xff\xff\xff\xff\xff\xff\0" + bytes.fromhex("06afed21") + bytes(116))
edid[21:23], edid[54:72] = (34, 19), dtd
edid[72:90], edid[90:108] = b"\0\0\0\xfe\0AUO\n" + b" " * 9, b"\0\0\0\xfe\0B156HAN02.1 \n"
assert tester.panel_txt(bytes(edid)) == 'AUO B156HAN02.1, 15.3", 1920x1080, 60 Hz', tester.panel_txt(bytes(edid))
n2 = lambda v: (v - 1).to_bytes(2, "little")
t7 = (332771 - 1).to_bytes(3, "little") + b"\0" + n2(1920) + n2(160) + bytes(4) + n2(1080) + n2(31) + bytes(4)
did = (bytes([0x70, 0x20, 23, 0, 0, 0x22, 0, 20]) + t7).ljust(128, b"\0")
assert tester.panel_txt(bytes(edid) + did).endswith("1920x1080, 144 Hz")
t1 = (33277 - 1).to_bytes(3, "little") + t7[3:]
assert tester.panel_txt(bytes(edid) + did[:5] + b"\x03" + did[6:8] + t1 + did[28:]).endswith("144 Hz")
assert tester.panels([b"", bytes(edid), bytes(edid)]).count("AUO") == 1 and tester.panels([b""]) == "?"
assert tester.sysinfo()["Matryca"]
hw = [("GpuIntel", []), ("Cpu", [("CPU Core #1", 61.5), ("CPU Core #1 Distance to TjMax", 38.0), ("CPU Package", 64.2)]),
      ("GpuNvidia", [("GPU Hot Spot", 80.0), ("GPU Core", 71.0)])]
assert tester.lhm_pick("Cpu", hw) == 64 and tester.lhm_pick("Gpu", hw) == 71 and tester.lhm_pick("GpuAmd", hw) is None
assert tester.lhm_pick("Cpu", [("Cpu", [("CPU Core #1", 55.0), ("CPU Core #2", None)])]) == 55
if tester.WIN:  # biblioteka z lhmlib się ładuje (czujników CPU na maszynie CI może nie być)
    assert tester.lhm_open() is not None, (tester.LHM.get("err"), os.listdir("lhmlib"))
assert tester.judge_disks([{"Stan": "Healthy", "Wear": 3, "Bledy": 0}])[0]
assert not tester.judge_disks([{"Stan": "Healthy", "Wear": tester.MAX_DISK_WEAR}])[0]
assert not tester.judge_disks([{"Stan": "Warning"}])[0] and not tester.judge_disks([])[0]
assert tester.charge_state("6", 50) == (True, "ładuje")
assert tester.charge_state("2 25000", 50) == (True, "ładuje 25.0 W")
assert tester.charge_state("2", 99)[0] is True and tester.charge_state("2", 50)[0] is None
ids = [k[1] for k in tester.KEYS + tester.NUMPAD]
assert len(ids) == len(set(ids)) == 103
assert tester.key_id("Return", 13, tester.EXTENDED) == "KP_Enter" and tester.key_id("Return", 13, 0) == 13
names, iids = [n for n, _ in tester.TESTS], set(tester.NAMES)
allok = {n: (True, "") for n in names}
assert tester.verdict(allok, names) and tester.pending(allok, iids) == []
skip = {**allok, "Kamera": (None, "pominięty")}
assert tester.verdict(skip, names) and tester.pending(skip, iids) == ["cam"]
bad = {**skip, "RAM": (False, "")}
assert not tester.verdict(bad, names) and tester.pending(bad, iids) == ["ram", "cam"]
assert tester.verdict(bad, ["Kamera", "CPU"]) and tester.pending(bad, {"ram", "cpu"}) == ["ram"]
assert not tester.verdict({"Kamera": (True, "")}, names) and not tester.verdict({n: (None, "") for n in names}, names)
assert len(tester.pending({}, iids)) == len(names)
from types import SimpleNamespace as N
import socket
st = {"Ethernet": N(isup=True, speed=1000), "Wi-Fi": N(isup=True, speed=300)}
ad = {"Ethernet": [N(family=socket.AF_INET, address="169.254.1.2")]}
assert tester.lan_link(st, ad, ["Ethernet"]) == ("Ethernet", 1000, None)
ad["Ethernet"].append(N(family=socket.AF_INET, address="192.168.1.5"))
assert tester.lan_link(st, ad, ["Ethernet"])[2] == "192.168.1.5"
assert tester.lan_link({"Ethernet": N(isup=False, speed=0)}, {}, ["Ethernet"]) is None
assert tester.wifi_nets("SSID 1 : Dom\n    Network type : Infrastructure\nSSID 2 : Biuro\n") == 2
assert tester.wifi_nets("Network shell commands need location permission to access WLAN information. "
                        "ms-settings:privacy-location") is None
assert all(os.path.isfile(os.path.join(tester.ICONS, f"{i}.png")) for i in tester.NAMES)
assert tester.linux_key("a") == 65 and tester.linux_key("7") == 55 and tester.linux_key("KP_7") == 103
assert tester.linux_key("F12") == 123 and tester.linux_key("Super_L") == "Win_L" and tester.linux_key("Shift_R") == "Shift_R"
missing = set(ids) - ({tester.linux_key(k) for k in tester.LINUX_KEYS} | {ord(c) for c in "QWERTYUIOPASDFGHJKLZXCVBNM0123456789"} | tester.MODS)
assert not missing, missing
assert os.path.isfile(tester.font_path(True)) and os.path.isfile(tester.font_path(False))
assert tester.linux_key("KP_Separator") == tester.linux_key("KP_Decimal") == tester.key_id("KP_Separator", 108, 0) == 110
assert tester.linux_key("KP_End") == 97
tester.glob.glob, g0 = (lambda p: ["wlan0"]), tester.glob.glob
tester.run, r0 = (lambda *a: " :40:Sasiad\n*:72:Dom\\:5G\n"), tester.run
ok, det = tester.test_wifi_linux()
assert ok and "Widoczne sieci: 2" in det and "Połączono: tak, sygnał 72%" in det, det
tester.glob.glob, tester.run = g0, r0
assert "Dom" not in det
assert tester.judge_disks([{"Nazwa": "X", "Stan": None, "Info": "SMART pominięty (brak roota)"}]) == \
    (True, "X (None, None GB): stan SMART pominięty (brak roota)")
assert tester.dmi_modules("Memory Device\n\tSize: 8 GB\n\tSpeed: 3200 MT/s\n\tManufacturer: Samsung\n\n"
                          "Memory Device\n\tSize: No Module Installed\n") == "8 GB 3200 MT/s Samsung"
assert tester.safe_name("NP/123/2026") == "NP_123_2026" and tester.safe_name(None) == ""
assert tester.lspci_gpus('0000:00:02.0 "VGA compatible controller" "Intel Corporation" "Iris Xe" -r0c "Lenovo" "X"\n'
                         '0000:00:1f.3 "Audio device" "Intel" "Y"\n') == {"0000:00:02.0": "Intel Corporation Iris Xe"}
assert tester.mhz("1: 1200Mhz *") == 1200 and tester.mhz("") is None and tester.mhz("0") == 0
card = [{"nazwa": "Iris Xe", "sterownik": "i915", "vram": None}]
gr = {"renderer": "Mesa Intel(R) Xe Graphics", "fps": 60.0, "operator": "ok", "mhz": (300, 1300, 1350)}
ok, det = tester.gpu_verdict(card, gr)
assert ok and "300–1300 / 1350 MHz" in det, det
assert not tester.gpu_verdict(card, {**gr, "renderer": "llvmpipe (LLVM 20)"})[0]
assert not tester.gpu_verdict(card, {**gr, "fps": 12.0})[0] and not tester.gpu_verdict(card, {**gr, "operator": "artefakty"})[0]
ok, det = tester.gpu_verdict(card, {**gr, "fps": 12.0, "obciazenie": True, "temp": 80})
assert ok and det.startswith("Obciążeniowy OpenGL") and "80 °C" in det, det
assert not tester.gpu_verdict(card, {**gr, "temp": 96})[0] and not tester.gpu_verdict(card, {**gr, "operator": "przegrzanie"})[0]
assert not tester.gpu_verdict([], gr)[0] and not tester.gpu_verdict(card, {"blad": "x"})[0]
ok, det = tester.cpu_stress_verdict(4, [(10, 0)] * 4, [[99, 98, 97, 100]] * 3, [70, 85], [3000, 4200], 4500, "Stress Test")
assert ok and det.startswith("Stress Test: 4 wątków") and "85 °C" in det and "3000–4200 / 4500 MHz" in det \
    and det.endswith("błędy: brak"), det
det = tester.cpu_stress_verdict(4, [(1, 0)] * 4, [[99] * 4], [], [], None, "Szybki")[1]
assert "temperatura nieznana" in det and "taktowanie" not in det, det
assert not tester.cpu_stress_verdict(4, [(10, 1)] * 4, [[99] * 4], [70], [], None, "x")[0]
assert not tester.cpu_stress_verdict(4, [(10, 0)] * 4, [[99] * 4], [100], [], None, "x")[0]
assert not tester.cpu_stress_verdict(4, [(10, 0)] * 4, [[99, 99, 99, 10]], [], [], None, "x")[0]
class FakeADL:  # Overdrive8: GFXCLK (1) = 2100 MHz, TEMPERATURE_EDGE (8) = 63 °C
    def ADL2_New_QueryPMLogData_Get(self, ctx, i, log):
        log[1 + 2 * 1], log[2 + 2 * 1], log[1 + 2 * 8], log[2 + 2 * 8] = 1, 2100, 1, 63
        return 0
tester.ADL["r"] = (FakeADL(), None, 0)
assert tester.adl_sensors() == (2100, None, 63), tester.adl_sensors()
class OldADL:  # bez Overdrive8 i OverdriveN, Overdrive6 w tysięcznych stopnia
    def ADL2_Overdrive6_Temperature_Get(self, ctx, i, t):
        t._obj.value = 71000
        return 0
tester.ADL["r"] = (OldADL(), None, 0)
assert tester.adl_sensors() == (None, None, 71), tester.adl_sensors()
tester.ADL["r"] = None
assert tester.adl_sensors() == (None, None, None)
rows = tester.nv_smi("1650, 1750, 71, 98, 45.20, Not Active\n300, 1750, 40, 0, [N/A], Active\n")
assert tester.nv_smi("1650, 1750, 71, 98, 45.20\n")[0]["temperature.gpu"] == 71  # sterownik bez pola dławienia
assert rows[0]["clocks.gr"] == 1650 and rows[1]["power.draw"] is None and rows[1][tester.NV_FIELDS[-1]] == "Active", rows
cu = {"nr": 0, "nazwa": "RTX 3050", "iter": 900, "bledy": 0, "mhz": (1500.0, 1650.0, 1750.0), "temp": 80.0,
      "util": 98.0, "moc": 45.0, "dlawienie": False}
ok, det = tester.cuda_verdict({"karty": [cu], "sec": 120})
assert ok and "1500–1650 / 1750 MHz" in det and "80 °C" in det, det
for bad in ({"bledy": 2}, {"iter": 0}, {"temp": 96.0}, {"dlawienie": True}, {"blad": "x"}):
    assert not tester.cuda_verdict({"karty": [{**cu, **bad}], "sec": 120})[0], bad
assert not tester.cuda_verdict({"blad": "brak sterownika"})[0] and "FPS" not in det and "operatora" not in det
assert "blad" in tester._cuda_burn(None, 1)  # w CI nie ma karty NVIDIA ani libcuda
import glob, rth_libstdcxx
assert all(rth_libstdcxx.glibcxx(p) >= 29 for p in glob.glob("/usr/lib/x86_64-linux-gnu/libstdc++.so.6"))
assert rth_libstdcxx.glibcxx("/nie/ma") == 0
print("OK")
