#!/usr/bin/env python3
"""Screens for every book resumed from a database bookmark: bm.py <image> <name> <wait list in s>"""
import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("r", os.path.join(HERE, "run.py"))
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
img, name, waits = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")]
books = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else range(21)
for i in books:
    s, t = ["screenshot w3.png"], 3
    for w in waits:
        s += [f"wait {w - t}s", f"screenshot w{w}.png"]; t = w
    r.run(f"{name}/{i:02d}", r.to_book(i) + s, img=os.path.join(HERE, img))
    print(i, flush=True)
