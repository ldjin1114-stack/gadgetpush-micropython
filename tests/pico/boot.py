# Runs first on the emulated Pico W. It has no Wi-Fi chip, so the modules for the network are replaced by a bridge to the
# computer that runs the emulator. Everything else is what a Pico W has.
import io
import os
import sys
from machine import RTC, mem32

BRIDGE = 0x40070000


class Screen(io.IOBase):
    def write(self, data):
        for c in data:
            mem32[BRIDGE + 0x1C] = c
        return len(data)

    def readinto(self, data):
        return None


os.dupterm(Screen())


class Socket(io.IOBase):
    def settimeout(self, seconds):
        pass

    def connect(self, address):
        for c in b"%s %d\n" % address:
            mem32[BRIDGE] = c
        if not mem32[BRIDGE + 4]:
            raise OSError(113)

    def write(self, data):
        for c in bytes(data):
            mem32[BRIDGE + 0x0C] = c
        return len(data)

    def readinto(self, data):
        if not mem32[BRIDGE + 8]:
            mem32[BRIDGE + 0x10] = 1
        n = min(len(data), mem32[BRIDGE + 8])
        for i in range(n):
            data[i] = mem32[BRIDGE + 0x0C]
        return n

    def read(self, n):
        data = bytearray(n)
        got = 0
        while got < n:
            more = self.readinto(memoryview(data)[got:])
            if not more:
                break
            got += more
        return bytes(data[:got])

    def readline(self):
        line = b""
        while not line.endswith(b"\n"):
            c = self.read(1)
            if not c:
                break
            line += c
        return line

    def ioctl(self, request, argument):
        if request == 4:
            self.close()
        return argument & 5 if request == 3 else 0

    def close(self):
        mem32[BRIDGE + 0x14] = 1


class Module:
    pass


socket = Module()
socket.SOCK_STREAM = 1
socket.socket = lambda *kind: Socket()
socket.getaddrinfo = lambda name, port, *more: [(2, 1, 0, "", (name, port))]
sys.modules["socket"] = socket
sys.modules["network"] = Module()       # so there is no Wi-Fi signal to tell


def clock():
    from time import gmtime
    t = gmtime(mem32[BRIDGE + 0x18])
    RTC().datetime((t[0], t[1], t[2], t[6], t[3], t[4], t[5], 0))


sys.modules["ntptime"] = ntptime = Module()
ntptime.settime = clock
