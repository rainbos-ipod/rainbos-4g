"""Group a measure step's PC histogram by function: ./py.sh hot.py runs/x/play.pcs.csv [top]"""
import csv
import sys
from collections import defaultdict

from osos import IMG, func_start, img, use

path = sys.argv[1]
use('aac' if 'm4a' in path else 'mp3')
top = int(sys.argv[2]) if len(sys.argv) > 2 else 25
by = {"Cpu": defaultdict(int), "Cop": defaultdict(int)}
tot = defaultdict(int)
cache = {}
for row in csv.DictReader(open(path)):
    pc, n = int(row["pc"], 16), int(row["count"])
    tot[row["core"]] += n
    if pc not in cache:
        try:
            ok = img(pc) < len(IMG)
        except ValueError:
            ok = False
        cache[pc] = func_start(pc) if ok else pc & ~0xff
    by[row["core"]][cache[pc]] += n
for core in ("Cpu", "Cop"):
    print(f"{core}: {tot[core]} instructions")
    for f, n in sorted(by[core].items(), key=lambda x: -x[1])[:top]:
        print(f"  {f:#010x} {n:>10} {100 * n / max(1, tot[core]):5.1f}%")
