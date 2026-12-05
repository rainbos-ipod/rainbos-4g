import zlib, struct
def read(path):
    d = open(path, "rb").read(); i = 8; idat = b""; w = h = 0
    while i < len(d):
        n, t = struct.unpack(">I4s", d[i:i+8]); c = d[i+8:i+8+n]
        if t == b"IHDR": w, h = struct.unpack(">II", c[:8])
        if t == b"IDAT": idat += c
        i += 12 + n
    raw = zlib.decompress(idat); rows = []; prev = bytes(w)
    for y in range(h):
        f = raw[y*(w+1)]; line = bytearray(raw[y*(w+1)+1:(y+1)*(w+1)])
        for x in range(w):
            a = line[x-1] if x else 0; b = prev[x]; c = prev[x-1] if x else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + b) & 255
            elif f == 3: line[x] = (line[x] + (a + b)//2) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p-a), abs(p-b), abs(p-c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line)); prev = line
    return w, h, rows
def ascii(path, x0=0, x1=None, y0=0, y1=None):
    w, h, rows = read(path); x1 = x1 or w; y1 = y1 or h
    ch = {0: "#", 85: "+", 170: ".", 255: " "}
    for y in range(y0, y1):
        print(f"{y:3d} " + "".join(ch.get(rows[y][x], "?") for x in range(x0, x1)))
if __name__ == "__main__":
    import sys; ascii(sys.argv[1])
