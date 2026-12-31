# Changes

## 0.1.3

- **It starts on the Raspberry Pi Pico W.** Before, it stopped at its first line there: that board has no name for a start after a deep sleep. The tests now also run on the real firmware of a Pico W, in an emulator. We have not had a real one in our hands yet.
- `gadgetpush.start("demo")` shows an update, a version with a mistake and the way back, without an account.
- When a new version fills the disk and stops, the board makes room and goes back. Before, it could not write down that it goes back.
- When `gadgetpush.wifi()` cannot join the network, it prints what is wrong, or what to check.

## 0.1.2

The project page can show how a board is doing. With every check the file sends the time since the start, why the board started (power, watchdog, deep sleep, an error in your program), the free memory and the Wi-Fi signal. `gadgetpush.health = False` turns that off.

## 0.1.1

`every` and `give_up_after` take parts of a minute, for example `every=0.5` while you try things out.

## 0.1.0

First version: check on a timer or on request, verified connection, two folders and a trial, way back, report of a version that failed, several files in a `.tar`, deep sleep.
