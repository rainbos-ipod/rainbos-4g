"""Per-function instruction counts of two measure runs, largest increase first: ./py.sh diff.py a.pcs.csv b.pcs.csv"""
import csv
import sys
from collections import defaultdict

from osos import IMG, func_start, img


def load(path):
    by = defaultdict(int)
    for row in csv.DictReader(open(path)):
        pc, n = int(row["pc"], 16), int(row["count"])
        try:
            ok = img(pc) < len(IMG)
        except ValueError:
            ok = False
        by[(row["core"], func_start(pc) if ok else pc & ~0xff)] += n
    return by


a, b = load(sys.argv[1]), load(sys.argv[2])
keys = sorted(set(a) | set(b), key=lambda k: -(b[k] - a[k]))
for k in keys[:25]:
    print(f"{k[0]} {k[1]:#010x} {a[k]:>10} {b[k]:>10} {b[k] - a[k]:>+10}")
