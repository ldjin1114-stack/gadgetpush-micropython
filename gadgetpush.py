"""GadgetPush for MicroPython: new versions of your program over Wi-Fi, and a way back when one does not work.

For ESP32 boards and the Raspberry Pi Pico W. Tested with MicroPython 1.29. MIT license.
Guide: https://gadgetpush.app/guides/micropython-ota-update

main.py stays on the board:

    import gadgetpush
    gadgetpush.wifi("your Wi-Fi", "its password")
    gadgetpush.start("YOUR_DEVICE_KEY")

app.py is your program. It is what gets replaced:

    import gadgetpush
    while True:
        ...                       # your work
        gadgetpush.check()        # asks the server once an hour, returns at once in between

A new version runs on trial. When it stops with an error, hangs, or has not reached the server after ten minutes, the
board restarts with the version before and tells the server, which does not send that version to it again.
"""
import binascii
import gc
import hashlib
import json
import machine
import os
import socket
import sys
import time

VERSION = "0.1.3"
HOST = "https://gadgetpush.app"
FOLDER = "/gp"                  # holds the versions that came over Wi-Fi, in two folders that take turns: a and b
ID = ":".join("%02X" % b for b in machine.unique_id())

log = print                     # gadgetpush.log = lambda *text: None  keeps it quiet
before_install = None           # called before a new version is fetched, for example to switch motors off
feed = None                     # called again and again during an update, for example the feed() of your watchdog
health = True                   # tells the project page how the board is doing: how long it runs, why it started, memory, Wi-Fi
version = ""                    # the version that runs now
error = ""                      # why the last check failed

# The certificates that the server's own certificate can go back to: ISRG Root X2, GTS Root R4, SSL.com TLS ECC Root CA
# 2022 and Sectigo Public Server Authentication Root E46. The first of them to run out is GTS Root R4, in June 2036.
# An update of your program can add another one with gadgetpush.ROOTS.append(...).
ROOTS = [
    (b"MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJp"
     b"dHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYT"
     b"AlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBTZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYwEAYHKoZIzj0CAQYF"
     b"K4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9"
     b"ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9t"
     b"i6lyN5UwCgYIKoZIzj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdWtL4ndQavEi51mI38AjEAi/V3bNTIZarg"
     b"CyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1/q4AaOeMSQ+2b1tbFfLn"),
    (b"MIICCTCCAY6gAwIBAgINAgPlwGjvYxqccpBQUjAKBggqhkjOPQQDAzBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZp"
     b"Y2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjQwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAwMDAwWjBHMQswCQYDVQQGEwJVUzEiMCAGA1UE"
     b"ChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjQwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAATzdHOnaItgrkO4"
     b"NcWBMHtLSZ37wWHO5t5GvWvVYRg1rkDdc/eJkTBa6zzuhXyiQHY7qca4R9gq55KRanPpsXI5nymfopjTX15YhmUPoYRlBtHci8nHc8iMai/lxKvR"
     b"HYqjQjBAMA4GA1UdDwEB/wQEAwIBhjAPBgNVHRMBAf8EBTADAQH/MB0GA1UdDgQWBBSATNbrdP9JNqPV2Py1PsVq8JQdjDAKBggqhkjOPQQDAwNp"
     b"ADBmAjEA6ED/g94D9J+uHXqnLrmvT/aDHQ4thQEd0dlq7A/Cr8deVl5c1RxYIigL9zC2L7F8AjEA8GE8p/SgguMh1YQdc4acLa/KNJvxn7kjNuK8"
     b"YAOdgLOaVsjh4rsUecrNIdSUtUlD"),
    (b"MIICOjCCAcCgAwIBAgIQFAP1q/s3ixdAW+JDsqXRxDAKBggqhkjOPQQDAzBOMQswCQYDVQQGEwJVUzEYMBYGA1UECgwPU1NMIENvcnBvcmF0aW9u"
     b"MSUwIwYDVQQDDBxTU0wuY29tIFRMUyBFQ0MgUm9vdCBDQSAyMDIyMB4XDTIyMDgyNTE2MzM0OFoXDTQ2MDgxOTE2MzM0N1owTjELMAkGA1UEBhMC"
     b"VVMxGDAWBgNVBAoMD1NTTCBDb3Jwb3JhdGlvbjElMCMGA1UEAwwcU1NMLmNvbSBUTFMgRUNDIFJvb3QgQ0EgMjAyMjB2MBAGByqGSM49AgEGBSuB"
     b"BAAiA2IABEUpNXP6wrgjzhR9qLFNoFs27iosU8NgCTWyJGYmacCzldZdkkAZDsalE3D07xJRKF3nzL35PIXBz5SQySvOkkJYWWf9lCcQZIxPBLFN"
     b"SeR7T5v15wj4A4j3p8OSSxlUgaNjMGEwDwYDVR0TAQH/BAUwAwEB/zAfBgNVHSMEGDAWgBSJjy+j6CugFFR781a4Jl9nOAuc0DAdBgNVHQ4EFgQU"
     b"iY8vo+groBRUe/NWuCZfZzgLnNAwDgYDVR0PAQH/BAQDAgGGMAoGCCqGSM49BAMDA2gAMGUCMFXjIlbp15IkWE8elDIPDAI2wv2sdDJO4fscgIij"
     b"zPvX6yv/N33w7deedWo1dlJF4AIxAMeNb0Igj762TVntd00pxCAgRWSGOlDGxK0tk/UYfXLtqc/ErFc2KAhl3zx5Zn6g6g=="),
    (b"MIICOjCCAcGgAwIBAgIQQvLM2htpN0RfFf51KBC49DAKBggqhkjOPQQDAzBfMQswCQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVk"
     b"MTYwNAYDVQQDEy1TZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBFNDYwHhcNMjEwMzIyMDAwMDAwWhcNNDYwMzIxMjM1"
     b"OTU5WjBfMQswCQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQDEy1TZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVu"
     b"dGljYXRpb24gUm9vdCBFNDYwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAAR2+pmpbiDt+dd34wc7qNs9Xzjoq1WmVk/WSOrsfy2qw7LFeeyZYX8QeccC"
     b"WvkEN/U0NSt3zn8gj1KjAIns1aeibVvjS5KToID1AZTc8GgHHs3u/iVStSBDHBv+6xnOQ6OjQjBAMB0GA1UdDgQWBBTRItpMWfFLXyY4qp3W7usN"
     b"w/upYTAOBgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAwNnADBkAjAn7qRaqCG76UeXlImldCBteU/IvZNeWBj7LRoA"
     b"asm4PdCkT0RHlAFWovgzJQxC36oCMB3q4S6ILuH5px0CMk7yn2xVdOOurvulGu7t0vzCAxHrRVxgED1cf5kDW21USAGKcw=="),
]

_state = None                   # what is in state.json: now, and during a trial also old and trial
_key = ""
_every = 60 * 60 * 1000
_next = None
_cause = "other"                # why the board started
_pico = sys.platform == "rp2"   # a Pico W knows fewer causes, and has only one second thread
_timer = None                   # looks after a trial there. Kept here, or MicroPython throws it away
_up = 0                         # for how many ms it has been running, up to _seen
_seen = time.ticks_ms()


def wifi(name, password, seconds=15):
    """Joins a Wi-Fi network. Waits up to `seconds`, the board goes on trying after that."""
    import network
    w = network.WLAN(network.STA_IF)
    w.active(True)
    if not w.isconnected():
        w.connect(name, password)
        end = time.ticks_add(time.ticks_ms(), seconds * 1000)
        while not w.isconnected() and time.ticks_diff(end, time.ticks_ms()) > 0:
            time.sleep_ms(100)
    if not w.isconnected():
        why = w.status()
        for cause, text in (("STAT_NO_AP_FOUND", "no network with this name is in reach, and most boards only see 2.4 GHz"),
                            ("STAT_WRONG_PASSWORD", "the password is wrong"),
                            ("STAT_CONNECTING", "it goes on trying. Check the name and the password")):
            if getattr(network, cause, None) == why:
                why = text
        log("GadgetPush: no Wi-Fi after %d seconds:" % seconds, why)
    return w.isconnected()


def start(key, first="cable", every=60, give_up_after=10):
    """Runs the newest version of your program. Call it as the last line of main.py.

    key: the device key of your project, or "demo" to see how it works before you have one
    first: the version of the app.py that you copied over the cable yourself
    every: minutes between two checks
    give_up_after: how many minutes a new version has for reaching the server
    """
    global _state, _key, _every, _cause, version
    _key = key
    _every = int(min(every, 6000) * 60 * 1000)
    try:
        with open(FOLDER + "/state.json") as f:
            _state = json.load(f)
    except (OSError, ValueError):
        _state = {"now": ["", first]}
    if key != "demo" and _state["now"][1].startswith("demo-"):
        _state = {"now": ["", first]}       # the demo ran here before. Now the board is yours
    _cause = _why()
    slept = _cause == "sleep"
    if "stopped" in _state:     # your program stopped with an error, and that is why the board restarted
        _note_stop(False)
        _cause = "panic"
    if "trial" in _state:
        # A restart ends the trial. Only a board that sleeps between its measurements gets more than one start.
        if _state["trial"] >= (10 if slept else 1):
            _go_back("did not reach the server")
        _state["trial"] += 1
        _save(_state)
        _watch(int(give_up_after * 60 * 1000))
    elif not slept:
        _check(False)           # before your program starts, so that a new version can also repair one that stops early
    folder, version = _state["now"]
    folder = folder and FOLDER + "/" + folder
    log("GadgetPush: starting %s from %s/%s" % (version, folder, ", on trial" if "trial" in _state else ""))
    if folder:
        sys.path.insert(0, folder)
    try:
        import app
    except Exception as e:
        sys.print_exception(e)
        if "trial" in _state:
            _go_back("stopped with an error", True)
        log("GadgetPush: the program stopped, the board restarts in 30 seconds")
        time.sleep(30)
        _note_stop(True)
        machine.reset()


def check(now=False):
    """Call this often from your program. True when the server was asked and answered.

    Restarts the board when it has fetched a new version. check(True) asks right now.
    """
    if not now and _next is not None and time.ticks_diff(_next, time.ticks_ms()) > 0:
        return False
    return _check(True)


def keep():
    """Ends the trial: this version stays. check() does this when it has reached the server."""
    if _state and "trial" in _state:
        _state.pop("trial")
        _state.pop("old")
        _save(_state)
        log("GadgetPush: keeping", version)


def _check(from_app):
    global _next, error
    wait = 5 * 60 * 1000        # after a failed check
    try:
        now = _state["now"][1]
        url = "%s/api/v1/check?key=%s&id=%s&ver=%s" % (HOST, _quote(_key), ID, _quote(now))
        if "bad" in _state:
            url += "&bad=" + _quote(_state["bad"])
        s, size = _get(url + _health())
        try:
            answer = json.loads(s.read(size))
        finally:
            s.close()
        if from_app:
            keep()              # first of all: the folder that a new version goes into holds the way back
        if answer["update"]:
            _install(answer)
        log("GadgetPush: nothing new (%s)" % answer["reason"])
        error, wait = "", _every
    except Exception as e:      # no network, no memory, a full disk: your program goes on
        error = "%s: %s" % (type(e).__name__, e)
        log("GadgetPush: check failed,", error)
    if _state and "trial" in _state:
        wait = 30 * 1000
    _next = time.ticks_add(time.ticks_ms(), min(wait, _every))
    return not error


def _why():
    """Why the board started. Not every board has a name for every cause."""
    cause = machine.reset_cause()
    for name, word in (("PWRON_RESET", "power"), ("HARD_RESET", "software"), ("WDT_RESET", "wdt"),
                       ("DEEPSLEEP_RESET", "sleep"), ("SOFT_RESET", "software")):
        if getattr(machine, name, None) == cause:
            return "other" if _pico and word == "wdt" else word     # machine.reset() looks like a watchdog on a Pico
    return "other"


def _note_stop(stopped):
    """Remembers over a restart that your program stopped with an error."""
    if stopped:
        _state["stopped"] = 1
    else:
        _state.pop("stopped")
    try:
        _save(_state)
    except OSError:
        pass                    # a full disk. Restarting is worth more than knowing why


def _health():
    """How the board is doing, for the project page. Whatever goes wrong here, the check for a new version goes on."""
    global _up, _seen
    text = ""
    try:
        now = time.ticks_ms()
        _up += time.ticks_diff(now, _seen)      # added up, because ticks_ms() starts again at 0 after 12 days
        _seen = now
        if health:
            gc.collect()
            text = "&up=%d&reset=%s&heap=%d" % (_up // 1000, _cause, gc.mem_free())
            import network
            text += "&rssi=%d" % network.WLAN(network.STA_IF).status("rssi")
    except Exception:
        pass                    # most of all: not on Wi-Fi, so there is no signal to tell
    return text


def _install(answer):
    log("GadgetPush: fetching", answer["version"], "with", answer["size"], "bytes")
    if before_install:
        before_install()
    name = "b" if _state["now"][0] == "a" else "a"
    folder = FOLDER + "/" + name
    _empty(folder)
    try:
        _fetch(answer, folder + "/new")
        _unpack(folder + "/new", folder)
    except:
        _empty(folder)          # half a version is of no use, and your program may need the space
        raise
    # Up to here nothing has changed for the version that runs. This one line makes the board start the new one.
    _save({"now": [name, answer["version"]], "old": _state["now"], "trial": 0})
    log("GadgetPush: restarting with", answer["version"])
    time.sleep_ms(200)
    machine.reset()


def _fetch(answer, path):
    s, size = _get(answer["url"])
    sha = hashlib.sha256()
    try:
        with open(path, "wb") as f:
            _copy(s, f, size, sha)
    finally:
        s.close()
    if binascii.hexlify(sha.digest()).decode() != answer["sha256"]:
        raise ValueError("the file arrived damaged")


def _copy(source, target, left, sha=None):
    while left:
        data = source.read(min(left, 2048))
        if not data:
            raise OSError("it ended early")
        if sha:
            sha.update(data)
        target.write(data)
        left -= len(data)
        if feed:
            feed()


def _unpack(path, folder):
    """One file becomes app.py. A .tar holds several files, app.py among them."""
    with open(path, "rb") as f:
        head = f.read(512)
        tar = head[257:262] == b"ustar"
        while tar and len(head) == 512 and head[0]:
            name = head[:100].split(b"\0")[0].decode()
            size = int(head[124:135].split(b"\0")[0], 8)
            after = f.tell() + (size + 511) // 512 * 512
            if name.startswith("/") or ".." in name:
                raise ValueError("a name in the .tar leads out of its folder")
            if head[156] in (0, 48):        # a file. Folders are made as they are needed
                parts = [p for p in name.split("/") if p not in ("", ".")]
                for i in range(1, len(parts)):
                    _folder(folder + "/" + "/".join(parts[:i]))
                with open(folder + "/" + "/".join(parts), "wb") as out:
                    _copy(f, out, size)
            f.seek(after)
            head = f.read(512)
    if tar:
        os.remove(path)
    else:
        os.rename(path, folder + "/app.py")
    if not any(name.split(".")[0] == "app" for name in os.listdir(folder)):
        raise ValueError("there is no app.py at the top of the .tar")


def _go_back(why, stopped=False):
    log("GadgetPush:", _state["now"][1], why + ", going back to", _state["old"][1])
    state = {"now": _state["old"], "bad": _state["now"][1]}
    if stopped:
        state["stopped"] = 1
    try:
        _save(state)
    except OSError:             # a full disk: the version that has to go makes room
        _empty(FOLDER + "/" + _state["now"][0])
        _save(state)
    time.sleep_ms(200)
    machine.reset()


def _watch(ms):
    """Looks after a trial beside your program, so that a version that hangs does not stay."""
    global _timer
    end = time.ticks_add(time.ticks_ms(), ms)

    def look(timer=None):
        if "trial" not in _state:
            if timer:
                timer.deinit()
            return False
        if time.ticks_diff(end, time.ticks_ms()) < 0:
            _go_back("did not reach the server in time")
        return True

    def stay():
        while look():
            time.sleep(1)

    if _pico:                   # its one second thread stays free for your program
        _timer = machine.Timer(period=1000, callback=look)
    else:
        import _thread
        _thread.start_new_thread(stay, ())


def _get(url):
    """Opens an address. Returns the connection, standing at the first byte of the answer, and how many follow."""
    scheme, _, host, path = url.split("/", 3)
    name, _, port = host.partition(":")
    secure = scheme == "https:"
    gc.collect()
    family, kind, proto, _, address = socket.getaddrinfo(name, int(port or (443 if secure else 80)), 0, socket.SOCK_STREAM)[0]
    s = socket.socket(family, kind, proto)
    try:
        s.settimeout(10)
        s.connect(address)
        if secure:
            import ssl
            _clock()
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.verify_mode = ssl.CERT_REQUIRED
            for root in ROOTS:
                context.load_verify_locations(cadata=binascii.a2b_base64(root))
            s = context.wrap_socket(s, server_hostname=name)
        s.write(("GET /%s HTTP/1.0\r\nHost: %s\r\nUser-Agent: GadgetPush-MicroPython/%s\r\n\r\n" % (path, host, VERSION)).encode())
        line = s.readline().split()
        if len(line) < 2:
            raise OSError("the server hung up")
        status = int(line[1])
        size = 0
        while True:
            line = s.readline().strip()
            if not line:
                break
            if line.lower().startswith(b"content-length:"):
                size = int(line.split(b":")[1])
        if status == 404:
            raise OSError("the server does not know this device key")
        if status != 200:
            raise OSError("the server answered %d" % status)
        return s, size
    except:
        s.close()
        raise


def _clock():
    """A certificate has dates, so the board has to know what day it is. After power-on it does not."""
    if time.gmtime()[0] < 2026:
        import ntptime
        for host in ("pool.ntp.org", "time.google.com", "time.cloudflare.com"):
            ntptime.host = host
            try:
                return ntptime.settime()
            except OSError:
                pass
        raise OSError("no answer from a time server")


def _quote(text):
    return "".join(chr(b) if 48 <= b < 58 or 65 <= b < 91 or 97 <= b < 123 or chr(b) in "-_.~" else "%%%02X" % b
                   for b in text.encode())


def _save(state):
    global _state
    _folder(FOLDER)
    with open(FOLDER + "/state.new", "w") as f:
        json.dump(state, f)
    os.rename(FOLDER + "/state.new", FOLDER + "/state.json")    # in one step: a power cut leaves the old or the new one
    _state = state


def _folder(path):
    try:
        os.mkdir(path)
    except OSError:
        pass                    # it is there already


def _empty(path):
    _folder(FOLDER)
    _folder(path)
    for entry in os.ilistdir(path):
        inside = path + "/" + entry[0]
        if entry[1] == 0x4000:
            _empty(inside)
            os.rmdir(inside)
        else:
            os.remove(inside)
