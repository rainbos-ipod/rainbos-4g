#!/usr/bin/env python3
"""Logs registers at breakpoints through rainbow-emu's GDB stub, for ticket 0057.

    python3 research/0057-flash-cache/rsp_log.py --port 9057 --break 0x57c7c [--break ...] [--seconds 120]
        [--mem r5:0xc:4] [--peek 0x60005010] [--max 50]

Connects to a run waiting at a script's `gdb <port>` line, sets the breakpoints, and continues. At each hit it prints
the thread, r0 to r15, any words asked for with --mem (register:offset:words) and --peek (an address), then
continues, until --max hits
or --seconds of host time. Then it removes the breakpoints and detaches, so the script goes on.
"""

import argparse
import socket
import struct
import time


def unrle(body):
    """Expands the protocol's run-length encoding: `c*n` repeats c ord(n) - 29 more times."""
    out, i = [], 0
    while i < len(body):
        if body[i] == "*":
            out.append(out[-1] * (ord(body[i + 1]) - 29))
            i += 2
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


class Rsp:
    def __init__(self, port):
        for _ in range(100):
            try:
                self.s = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.5)
        self.buf = b""

    def send(self, body):
        data = body.encode()
        self.s.sendall(b"$" + data + b"#%02x" % (sum(data) & 0xff))
        self._ack()

    def _ack(self):
        while not self.buf:
            self.buf += self.s.recv(65536)
        assert self.buf[:1] == b"+", self.buf[:20]
        self.buf = self.buf[1:]

    def recv(self, timeout=None):
        self.s.settimeout(timeout)
        try:
            while b"#" not in self.buf or len(self.buf) < self.buf.index(b"#") + 3:
                self.buf += self.s.recv(65536)
        except socket.timeout:
            return None
        finally:
            self.s.settimeout(None)
        start = self.buf.index(b"$")
        end = self.buf.index(b"#", start)
        body = self.buf[start + 1:end].decode()
        self.buf = self.buf[end + 3:]
        self.s.sendall(b"+")
        return body

    def ask(self, body):
        self.send(body)
        return self.recv()

    def regs(self, thread):
        self.ask(f"Hg{thread:x}")
        g = bytes.fromhex(unrle(self.ask("g")).replace("x", "0"))
        return list(struct.unpack("<16I", g[:64]))

    def mem(self, addr, words):
        r = unrle(self.ask(f"m{addr:x},{4 * words:x}"))
        if not r or r.startswith("E"):
            return None
        return list(struct.unpack(f"<{len(r) // 8}I", bytes.fromhex(r)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9057)
    ap.add_argument("--break", dest="breaks", action="append", default=[])
    ap.add_argument("--mem", action="append", default=[])
    ap.add_argument("--peek", action="append", default=[], help="a physical address whose word to print at each hit")
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--max", type=int, default=50)
    a = ap.parse_args()
    r = Rsp(a.port)
    r.ask("qSupported:multiprocess-;swbreak+;vContSupported+")
    r.ask("?")
    breaks = [int(b, 0) for b in a.breaks]
    for b in breaks:
        print(f"Z0 {b:#x}: {r.ask(f'Z0,{b:x},4')}")
    deadline = time.time() + a.seconds
    hits = 0
    while hits < a.max and time.time() < deadline:
        r.send("vCont;c")
        stop = r.recv(timeout=max(1, deadline - time.time()))
        if stop is None:
            r.s.sendall(b"\x03")
            stop = r.recv()
            print(f"timeout, stopped: {stop}")
            break
        thread = 1
        for part in stop[3:].split(";"):
            if part.startswith("thread:"):
                thread = int(part[7:].split(".")[-1], 16)
        regs = r.regs(thread)
        hits += 1
        line = f"hit {hits} thread {thread} pc {regs[15]:#x} " + " ".join(f"r{i}={v:#x}" for i, v in enumerate(regs[:15]))
        for m in a.mem:
            reg, off, words = m.split(":")
            base = regs[int(reg[1:])] + int(off, 0)
            line += f" [{reg}+{off}]={r.mem(base, int(words))}"
        for p in a.peek:
            line += f" [{p}]={r.mem(int(p, 0), 1)}"
        print(line, flush=True)
    for b in breaks:
        r.ask(f"z0,{b:x},4")
    r.send("D")
    print(f"detached after {hits} hits")


if __name__ == "__main__":
    main()
