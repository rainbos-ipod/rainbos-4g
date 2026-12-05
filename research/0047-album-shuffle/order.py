"""Reads a run log from run.sh and prints the play order the firmware built, by album, with checks.

Track identities come from lib40.db (testlib's iTunesDB): the firmware's track item keeps an ID at +0x10, which is
the database order plus a constant, read from the unshuffled slot 1 list of a Songs run."""
import struct, sys, re

def tracks(db="lib40.db"):
    d = open(db, "rb").read(); out = []; i = d.find(b"mhit")
    while i != -1 and len(out) < 40:
        hl, tl, nm, tid = struct.unpack_from("<IIII", d, i + 4)
        j = i + hl; s = {}
        for _ in range(nm):
            _, ml, typ = struct.unpack_from("<III", d, j + 4)
            if typ < 50:
                ln = struct.unpack_from("<I", d, j + 28)[0]; s[typ] = d[j + 40:j + 40 + ln].decode("utf-16-le")
            j += ml
        out.append((tid, s.get(1), s.get(3))); i = d.find(b"mhit", i + tl)
    return out

def lists(path):
    """The lists logged in a run: one per breakpoint hit with a --list, as lists of item IDs."""
    res, cur = [], None
    for line in open(path, encoding="utf-8"):
        if line.startswith("  list"):
            cur = []; res.append((line.split()[1], cur))
        elif line.startswith("  item") and cur is not None:
            cur.append(int(line.split()[7], 16))
    return res

BASE = 0x7a  # firmware item ID of the first database track, from runs/songs.txt
T = tracks()
ALBUMS = sorted({a for _, _, a in T}, key=lambda a: [t[2] for t in T].index(a))
LETTER = {a: "ABCD"[k] for k, a in enumerate(ALBUMS)}

def show(ids):
    seq = []
    for x in ids:
        k = x - BASE; tid, title, album = T[k]
        pos = [t for t in T if t[2] == album].index(T[k]) + 1
        seq.append(f"{LETTER[album]}{pos}")
    return seq

def check(ids):
    seq = show(ids)
    dup = len(ids) - len(set(ids)); missing = 40 - len(set(ids))
    runs = [seq[0][0]] + [b[0] for a, b in zip(seq, seq[1:]) if a[0] != b[0]]
    return seq, dup, missing, runs

if __name__ == "__main__":
    for a, n in zip(ALBUMS, "ABCD"):
        print(f"{n}: {a}, {sum(1 for t in T if t[2] == a)} tracks")
    for p in sys.argv[1:]:
        ls = lists(p)
        src, out = ls[0][1], ls[-1][1]
        seq, dup, missing, runs = check(out)
        print(f"\n{p}")
        print("  source:  ", " ".join(show(src)))
        print("  shuffled:", " ".join(seq))
        print(f"  distinct {len(set(out))} of {len(out)}, repeated entries {dup}, tracks missing {missing}, album runs {''.join(runs)}")
