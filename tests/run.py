"""Runs gadgetpush.py in MicroPython on this computer, against a small stand-in for the server.

    python3 tests/run.py

Needs Linux with Docker. MICROPYTHON_IMAGE picks another version, MICROPYTHON another command, for example
MICROPYTHON=micropython for one that is installed. With pico/micropython.py it is the firmware of a Raspberry Pi Pico W,
in an emulator.

Every start of the "board" is one run of MicroPython. machine.reset() ends it with exit code 3, and it starts again.
"""
import hashlib
import http.server
import io
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
IMAGE = os.environ.get("MICROPYTHON_IMAGE", "micropython/unix:v1.29.0")
RESET = 3
PICO = "PICO_FIRMWARE" in os.environ
AGAIN = "other" if PICO else "power"        # what a board says after machine.reset(). machine.py always says power

MAIN = """import gadgetpush
gadgetpush.HOST = "http://127.0.0.1:%d"
gadgetpush.FOLDER = "gp"
gadgetpush.start("gp_test", every=0.5, give_up_after=0.05)
"""
APP = """import gadgetpush
print("hello from", gadgetpush.version)
gadgetpush.check(True)
raise SystemExit
"""


class Answer(http.server.BaseHTTPRequestHandler):
    """The two answers that a board needs: is there something new, and the file itself."""

    def do_GET(self):
        server, url = self.server, urllib.parse.urlsplit(self.path)
        if url.path == "/api/v1/check":
            asked = dict(urllib.parse.parse_qsl(url.query))
            server.asked.append(asked)
            if "bad" in asked:
                server.refused.add(asked["bad"])
            version, data = server.release
            if version == asked["ver"] or version in server.refused:
                answer = {"update": False, "reason": "current" if version == asked["ver"] else "stuck"}
            else:
                answer = {"update": True, "version": version, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                          "url": "http://%s/file" % self.headers["Host"]}
            body = json.dumps(answer).encode()
            size = len(body)
        else:
            size, body = len(server.release[1]), server.spoil(server.release[1])
        self.send_response(200)
        self.send_header("Content-Length", str(size))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *text):
        pass


class TooSlow(Exception):
    """The emulated board takes longer than somebody else's server waits. That says nothing about the board."""


class Board:
    """A folder that plays the flash of a board, with a program that came over the cable."""

    def __init__(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.server.asked, self.server.refused, self.server.spoil = [], set(), lambda data: data
        self.release("cable", APP)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix="board-"))
        for file in (HERE.parent / "gadgetpush.py", HERE / "machine.py"):
            shutil.copy(file, self.folder)
        (self.folder / "main.py").write_text(MAIN % self.server.server_port)
        (self.folder / "app.py").write_text(APP)

    def release(self, version, data):
        self.server.release = (version, data.encode() if isinstance(data, str) else data)

    def start(self):
        """Switches the board on. Returns what it printed until its program ended by itself."""
        text = ""
        for again in range(8):
            r = micropython("main.py", self.folder, again)
            text += r.stdout
            if r.returncode != RESET:
                return text
        raise AssertionError("it restarts for ever:\n" + text)

    def version(self):
        return json.loads((self.folder / "gp" / "state.json").read_text())["now"][1]


def micropython(file, folder, again=0):
    if "MICROPYTHON" in os.environ:
        command = shlex.split(os.environ["MICROPYTHON"])
    else:
        command = ["docker", "run", "--rm", "--network", "host", "--user", "%d:%d" % (os.getuid(), os.getgid()),
                   "-v", "%s:/board" % folder, "-w", "/board", "--entrypoint", "micropython", IMAGE]
    return subprocess.run([*command, file], cwd=folder, timeout=300, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          env=dict(os.environ, AFTER_RESET="1" if again else ""))


def has(text, *parts):
    """All parts are in the text, in this order."""
    at = 0
    for part in parts:
        found = text.find(part, at)
        assert found >= 0, "missing %r in:\n%s" % (part, text)
        at = found + len(part)


# ----- the tests -----

def test_a_new_version_arrives_and_stays(board):
    has(board.start(), "nothing new (current)", "hello from cable")
    board.release("1.0.1", APP)
    has(board.start(), "fetching 1.0.1", "starting 1.0.1 from gp/a/, on trial", "hello from 1.0.1", "keeping 1.0.1")
    has(board.start(), "nothing new (current)", "hello from 1.0.1")
    asked = board.server.asked[-1]
    assert [asked[k] for k in ("key", "ver", "reset")] == ["gp_test", "1.0.1", "power"]
    assert len(asked["id"]) == 8 * 3 - 1 if PICO else asked["id"] == "02:00:00:00:00:01"
    assert int(asked["up"]) < 60 and int(asked["heap"]) > 10000 and "rssi" not in asked and "bad" not in asked


def test_it_can_keep_its_health_to_itself(board):
    main = board.folder / "main.py"
    main.write_text(main.read_text().replace("gadgetpush.start", "gadgetpush.health = False\ngadgetpush.start"))
    has(board.start(), "nothing new (current)", "hello from cable")
    assert set(board.server.asked[-1]) == {"key", "id", "ver"}


def test_trouble_with_the_health_values_never_stops_a_check(board):
    main = board.folder / "main.py"
    main.write_text(main.read_text().replace("gadgetpush.start", "gadgetpush._up = None\ngadgetpush.start"))
    has(board.start(), "nothing new (current)", "hello from cable")
    assert "up" not in board.server.asked[-1]


def test_a_version_that_stops_with_an_error(board):
    board.release("1.0.1", APP)
    board.start()
    board.release("1.0.2", "print('hello from 1.0.2')\nprint(1 / 0)\n")
    has(board.start(), "hello from 1.0.2", "ZeroDivisionError", "going back to 1.0.1", "nothing new (stuck)", "hello from 1.0.1")
    assert board.server.refused == {"1.0.2"} and board.version() == "1.0.1"
    told = next(a for a in board.server.asked if a.get("bad") == "1.0.2")
    assert (told["ver"], told["reset"]) == ("1.0.1", "panic")       # the error, and which version it was in
    board.release("1.0.3", APP)                     # the repaired one
    has(board.start(), "hello from 1.0.3", "keeping 1.0.3")


def test_a_version_with_a_typing_mistake(board):
    board.release("1.0.1", "print('hello'\n")
    has(board.start(), "starting 1.0.1", "SyntaxError", "going back to cable", "hello from cable")


def test_a_version_that_hangs(board):
    board.release("1.0.1", "print('hello from 1.0.1')\nwhile True:\n    pass\n")
    has(board.start(), "hello from 1.0.1", "did not reach the server in time, going back to cable", "hello from cable")


def test_a_version_that_stops_later_can_be_repaired(board):
    board.release("1.0.1", "import gadgetpush\nprint('hello from 1.0.1')\ngadgetpush.check(True)\nprint(1 / 0)\n")
    r = micropython("main.py", board.folder)        # fetches it
    assert r.returncode == RESET, r.stdout
    r = micropython("main.py", board.folder, 1)     # it passes the trial, then stops. The board waits 30 seconds
    has(r.stdout, "keeping 1.0.1", "ZeroDivisionError", "restarts in 30 seconds")
    assert board.server.asked[-1]["reset"] == AGAIN
    board.release("1.0.2", APP)
    has(board.start(), "fetching 1.0.2", "hello from 1.0.2", "keeping 1.0.2")
    told = [(a["ver"], a["reset"]) for a in board.server.asked[-3:]]
    assert told == [("1.0.1", AGAIN), ("1.0.1", "panic"), ("1.0.2", AGAIN)], told          # the error is told once


def test_a_full_disk_does_not_keep_it_from_restarting(board):
    (board.folder / "app.py").write_text("print(1 / 0)\n")
    (board.folder / "gp" / "state.new").mkdir(parents=True)     # nothing can be written under this name any more
    r = micropython("main.py", board.folder)
    has(r.stdout, "ZeroDivisionError", "restarts in 30 seconds")
    assert r.returncode == RESET, r.stdout


def test_a_version_that_fills_the_disk(board):
    if not PICO:
        return                                      # the disk of a computer is too big for this
    board.release("1.0.1", "with open('junk', 'wb') as f:\n    while True:\n        f.write(bytes(4096))\n        f.flush()\n")
    has(board.start(), "starting 1.0.1", "OSError: 28", "going back to cable", "hello from cable")
    assert board.server.refused == {"1.0.1"}


def test_a_board_that_tried_the_demo_before(board):
    main = board.folder / "main.py"
    own = main.read_text()
    main.write_text(own.replace("gp_test", "demo"))
    board.release("demo-1", APP)
    has(board.start(), "hello from demo-1", "keeping demo-1")
    main.write_text(own)                            # with a key of its own it starts over
    board.release("cable", APP)
    has(board.start(), "nothing new (current)", "starting cable from /", "hello from cable")
    assert board.server.asked[-1]["ver"] == "cable" and board.server.asked[-1]["key"] == "gp_test"
    board.release("1.0.1", APP)
    has(board.start(), "fetching 1.0.1", "hello from 1.0.1", "keeping 1.0.1")


def test_a_damaged_file(board):
    board.release("1.0.1", APP)
    board.server.spoil = lambda data: data[:-1] + b"#"
    has(board.start(), "fetching 1.0.1", "the file arrived damaged", "hello from cable")


def test_a_connection_that_breaks_halfway(board):
    board.release("1.0.1", APP)
    board.server.spoil = lambda data: data[:len(data) // 2]
    has(board.start(), "fetching 1.0.1", "it ended early", "hello from cable")
    board.server.spoil = lambda data: data
    has(board.start(), "hello from 1.0.1", "keeping 1.0.1")


def test_several_files_in_a_tar(board):
    pack = io.BytesIO()
    with tarfile.open(fileobj=pack, mode="w") as tar:
        for name, text in (("app.py", "from parts.words import WORDS\nprint(WORDS)\n" + APP), ("parts/words.py", "WORDS = 'from a file of its own'\n")):
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
    board.release("1.0.1", pack.getvalue())
    has(board.start(), "from a file of its own", "hello from 1.0.1", "keeping 1.0.1")


def test_without_a_server(board):
    board.server.shutdown()
    board.server.server_close()
    has(board.start(), "check failed", "hello from cable")


def test_it_says_what_is_wrong_with_the_wifi(board):
    (board.folder / "wifi.py").write_text("""import sys

class network:
    STA_IF, STAT_NO_AP_FOUND, STAT_WRONG_PASSWORD, STAT_CONNECTING = 0, 201, 202, 1001

    class WLAN:
        def __init__(self, which): pass
        def active(self, on): pass
        def isconnected(self): return False
        def connect(self, name, password): pass
        def status(self): return answer

sys.modules["network"] = network
import gadgetpush
for answer in (201, 202, 1001, 7):
    assert not gadgetpush.wifi("name", "password", seconds=0)
""")
    has(micropython("wifi.py", board.folder).stdout, "after 0 seconds: no network with this name", "seconds: the password is wrong",
        "seconds: it goes on trying", "seconds: 7")


def test_the_certificates_fit_the_real_server(board):
    shutil.copy(HERE / "certificates.py", board.folder)
    for _ in range(4 if PICO else 1):
        text = micropython("certificates.py", board.folder).stdout
        if "the server answers" in text:
            break
    else:           # the server waits 15 seconds for a secure connection. A Pico W needs 4, the emulated one up to 19
        if PICO and ("SSL_CONN_EOF" in text or "hung up" in text):
            raise TooSlow
    has(text, "the server answers", "without them it refuses")


if __name__ == "__main__":
    wanted, failed = sys.argv[1:], 0
    for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]:
        if wanted and not any(w in name for w in wanted):
            continue
        board = Board()
        try:
            test(board)
            print("ok    ", name[5:].replace("_", " "), flush=True)
        except TooSlow:
            print("slow  ", name[5:].replace("_", " ") + ": not seen this time, the emulator is too slow today", flush=True)
        except (AssertionError, subprocess.TimeoutExpired) as e:
            failed += 1
            print("FAILED", name[5:].replace("_", " "), "\n" + str(e), flush=True)
        shutil.rmtree(board.folder, ignore_errors=True)
    sys.exit(1 if failed else 0)
