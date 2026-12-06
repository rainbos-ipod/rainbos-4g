"""Prints the fast-RAM ranges iram-map.sh's runs never wrote: per run, and in every run. python3 iram-map.py"""
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs/iram"
MIN = 16


def untouched(b):
    out, i = [], 0
    while i < len(b):
        if b[i] == 0xA5:
            j = i
            while j < len(b) and b[j] == 0xA5:
                j += 1
            if j - i >= MIN:
                out.append((0x40000000 + i, j - i))
            i = j
        else:
            i += 1
    return out


dumps = {d.name: (d / "iram.bin").read_bytes() for d in sorted(RUNS.iterdir()) if (d / "iram.bin").exists()}
for name, b in dumps.items():
    r = untouched(b)
    print(f"{name}: {sum(n for _, n in r)} bytes never written, in {len(r)} ranges of {MIN} bytes or more")
both = bytes(0xA5 if all(b[i] == 0xA5 for b in dumps.values()) else 0 for i in range(0x18000))
print("never written in any run:")
for a, n in untouched(both):
    print(f"  {a:#010x} .. {a + n:#010x}  {n:6d} bytes")
