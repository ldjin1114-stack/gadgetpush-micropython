# GadgetPush for MicroPython

[![Check](https://github.com/ldjin1114-stack/gadgetpush-micropython/actions/workflows/check.yml/badge.svg)](https://github.com/ldjin1114-stack/gadgetpush-micropython/actions/workflows/check.yml)

New versions of your program over Wi-Fi, for ESP32 boards and the Raspberry Pi Pico W with MicroPython. And a way back when one does not work. [Try it on your board](#try-it-first-without-an-account), no account needed.

![A board gets version 1 and version 2 over Wi-Fi. Version 3 stops with an error, and the board goes back to version 2 by itself](extras/demo.gif)

You upload `app.py` on [gadgetpush.app](https://gadgetpush.app/?utm_source=github&utm_medium=readme&utm_campaign=micropython). Every board fetches it by itself, also at a friend's house or behind a router you cannot touch. No port forwarding, no server to run. When the new version stops with an error, hangs or cannot reach the server any more, the board goes back to the one before.

```python
# main.py stays on the board
import gadgetpush

gadgetpush.wifi("your-wifi", "your-wifi-password")
gadgetpush.start("YOUR_DEVICE_KEY")
```

```python
# app.py is your program: this file gets replaced
import time
import gadgetpush

while True:
    print("hello from version", gadgetpush.version)
    # ... your own code ...
    gadgetpush.check()        # asks the server once an hour, returns at once in between
    time.sleep(5)
```

On the project page you see which board runs what, and you decide how many boards get a new version first:

![A project page: five boards, one of them already on version 1.4.0, the other four still waiting on 1.3.2](extras/project-page.png)

When a board goes offline, a message comes to your phone or computer, on the free plan too. It is sent when the board has missed two checks in a row: with `gadgetpush.start("YOUR_DEVICE_KEY", every=10)` that is within half an hour. Give the board a name, and the message says `Cafe sign` in place of a MAC address.

## Try it first, without an account

With the word `demo` in the place of a device key, your board gets three small programs from us over Wi-Fi, one after the other. The third one has a mistake in it, on purpose. MicroPython stays on the board, but this writes over its `main.py`. To keep yours, run `mpremote cp :main.py old_main.py` first.

```python
# main.py
import gadgetpush

gadgetpush.wifi("your-wifi", "your-wifi-password")
gadgetpush.start("demo")
```

```text
mpremote mip install github:ldjin1114-stack/gadgetpush-micropython
mpremote cp main.py :
mpremote reset
```

Now type `mpremote` and watch for one or two minutes:

```text
GadgetPush: fetching demo-1 with 268 bytes
GadgetPush: starting demo-1 from /gp/a/, on trial
Version 1 runs. It came over Wi-Fi. In 10 seconds this board gets the next one.
GadgetPush: fetching demo-2 with 624 bytes
GadgetPush: starting demo-2 from /gp/b/, on trial
Version 2 runs. The next one has a mistake in it. In 10 seconds this board gets it.
GadgetPush: fetching demo-3 with 133 bytes
GadgetPush: starting demo-3 from /gp/a/, on trial
Version 3 runs, and stops with an error now.
ZeroDivisionError: divide by zero
GadgetPush: demo-3 stopped with an error, going back to demo-2
Version 3 stopped with an error, so this board went back to version 2 by itself.
```

When `mpremote` says `device disconnected`, the board has just restarted: type it again. You find the way with Thonny [in the guide](https://gadgetpush.app/guides/micropython-ota-update?utm_source=github&utm_medium=readme&utm_campaign=micropython#try-it-first-without-an-account). To see it once more, run `mpremote rm -r :gp` and restart the board.

## Start

Do you use a coding tool such as Claude Code, Cursor or Codex? Paste this line into it, in the folder of your project:

```text
Follow https://gadgetpush.app/setup.md to add over-the-air updates to this project.
```

It does the steps below. You approve the sign-in and plug the board in once. Before it writes code for your board, it asks which board you have and what is connected to which pin. A photo of the wiring helps, if your tool can read pictures. The answer stays in your GadgetPush project, so you give it once. Not sure which GPIO is D3 or SDA on your board? [Look it up](https://gadgetpush.app/guides/esp32-board-pins?utm_source=github&utm_medium=readme&utm_campaign=micropython), no account needed.

By hand:

1. [Create a free account](https://gadgetpush.app/signup?utm_source=github&utm_medium=readme&utm_campaign=micropython) (5 boards, no credit card) and press **Start with MicroPython**. The page of the project shows its device key, and both files with the key in them.
2. Put `gadgetpush.py` on the board:

   ```text
   mpremote mip install github:ldjin1114-stack/gadgetpush-micropython
   ```

   With Thonny: open [gadgetpush.py](gadgetpush.py) and save it to the MicroPython device under the same name.
3. Put your Wi-Fi and the key into `main.py`. Copy both files and restart the board:

   ```text
   mpremote cp main.py app.py :
   mpremote reset
   ```

   It shows up on the project page, with the version `cable`.
4. Change `app.py` and upload it on the project page under a version number, for example `1.0.1`. The board fetches it within an hour, or right away when you restart it.

Keep the device key out of public code: whoever has it can download your program.

## When a version does not work

This is what our board printed when we uploaded a version that divides by zero:

```text
GadgetPush: starting 1.0.2 from /gp/b/, on trial
hello from version 1.0.2
Traceback (most recent call last):
  File "/lib/gadgetpush.py", line 129, in start
  File "/gp/b/app.py", line 5, in <module>
ZeroDivisionError: divide by zero
GadgetPush: 1.0.2 stopped with an error, going back to 1.0.1
```

Seven seconds later 1.0.1 was running again. The project page says that the board went back, and the board is not sent 1.0.2 again.

## What it does for you

- **It leaves the running version alone.** A new version goes into a folder of its own. It is only used when its SHA-256 is right, so a broken connection or a damaged file changes nothing.
- **It undoes a bad update.** A new version runs on trial until it has reached the server once. If it stops first, hangs, or has no contact for 10 minutes, the board starts the version before.
- **It lets a repair in.** When a version stops days later, the board waits 30 seconds, restarts and asks for a new version before it starts your program.
- **It knows who it talks to.** The certificate of the server is checked. `requests` and `mip`, which come with MicroPython, do not do that.

## Settings

In `main.py`, all of them optional:

| Setting | What it does |
| --- | --- |
| `start(key, every=60)` | Minutes between two checks. |
| `start(key, first="cable")` | The version of the `app.py` that you copied over the cable. Name it like a release, and the board does not fetch that one again. |
| `start(key, give_up_after=10)` | Minutes that a new version has for reaching the server. |
| `gadgetpush.before_install = f` | Calls `f()` before a new version is fetched, for example to switch motors off. |
| `gadgetpush.feed = wdt.feed` | Keeps your watchdog calm during an update. Give the watchdog 10 seconds or more. |
| `gadgetpush.log = lambda *text: None` | Keeps it quiet. |
| `gadgetpush.health = False` | Does not send how the board is doing. |

In `app.py`:

| Call | What you get |
| --- | --- |
| `check()` | Asks when an hour has passed. `True` when the server was asked and has answered. When there is a new version the board installs it and restarts. |
| `check(True)` | Asks right now. |
| `keep()` | Ends the trial yourself. |
| `version` | The version that runs now. |
| `error` | Why the last check failed. |

A check takes 3 to 4 seconds on an ESP32-C6, because of the certificate. Your program waits that long.

## Several files

Pack them into a `.tar` with `app.py` at the top, and upload that:

```text
tar -cf app.tar app.py settings.py parts
```

The files of one version live in one folder, so going back brings back all of them. What differs from board to board, such as a name or a calibration, goes into a file next to `main.py`. Your program can import it, and no update touches it.

## Boards that sleep

After a deep sleep the board only asks when your program calls `check()`. That costs power, so do it at some of the wake-ups only. A new version gets ten wake-ups to reach the server. See [examples/deep_sleep](examples/deep_sleep/app.py).

## Good to know

- It replaces your program, not MicroPython itself. The ready-made builds for the ESP32-C3, C6 and S3 have room for one MicroPython only, so a new one needs the cable.
- **Back to the cable:** `mpremote rm -r :gp` deletes what came over Wi-Fi. The board then runs the `app.py` that you copied.
- At each check the board sends its MAC address (a Pico W: the number of its chip) and the version it runs, and the version it went back from. That is how the server tells boards apart.
- It also sends how it is doing: how long it has been running, why it started, its free memory and its Wi-Fi signal. The project page shows them and can send you a message when a board keeps restarting. An error that ends your program counts as a crash there. See [Board health](https://gadgetpush.app/docs#board-health).
- `gadgetpush.HOST` is the server that the board asks. It can be one of your own: the [JSON answer](https://gadgetpush.app/docs/api) is small, and there is a little server for it in [tests/run.py](tests/run.py).
- Tried on a real XIAO ESP32C6 with MicroPython 1.29.0: an update, a version with an error, one with a typing mistake, one that hangs, a restart in the middle of a download, a damaged file, a full disk, deep sleep and a watchdog.
- The Raspberry Pi Pico W has only run in an emulator here so far. Its real firmware goes through [the same tests](tests/pico) there, and reaches our server with the certificate checked. Do you have a real one? [Tell us how it went](https://github.com/ldjin1114-stack/gadgetpush-micropython/issues).
- It is for MicroPython, not for CircuitPython, which has other modules for Wi-Fi and for restarting the board.
- GitHub runs [the tests](tests/run.py) with MicroPython 1.24.1 to 1.29.0 and with the emulated Pico W, at every change and once a month.

## Help

[The guide, step by step](https://gadgetpush.app/guides/micropython-ota-update) · [When a board does not update](https://gadgetpush.app/docs/troubleshooting) · support@gadgetpush.app

The same for [Arduino](https://github.com/ldjin1114-stack/gadgetpush-arduino) and [ESP-IDF](https://components.espressif.com/components/ldjin1114-stack/gadgetpush).
