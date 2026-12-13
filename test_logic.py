"""Szybki test logiki bez sprzętu: python test_logic.py"""
import io, wave
import tester

assert tester.parse_battery("<DesignCapacity>50000</DesignCapacity><FullChargeCapacity>41000</FullChargeCapacity>"
                            "<CycleCount>312</CycleCount>") == (50000, 41000, [312])
assert wave.open(io.BytesIO(tester.tone(440, True))).getnchannels() == 2
assert tester.judge_disks([{"Stan": "Healthy", "Wear": 3, "Bledy": 0}])[0]
assert not tester.judge_disks([{"Stan": "Healthy", "Wear": tester.MAX_DISK_WEAR}])[0]
assert not tester.judge_disks([{"Stan": "Warning"}])[0] and not tester.judge_disks([])[0]
assert tester.charge_state("6", 50) == (True, "ładuje")
assert tester.charge_state("2 25000", 50) == (True, "ładuje 25.0 W")
assert tester.charge_state("2", 99)[0] is True and tester.charge_state("2", 50)[0] is None
ids = [k for row in tester.KEYS + tester.NUMPAD for _, k, *w in row]
assert len(ids) == len(set(ids)) == 100
print("OK")
