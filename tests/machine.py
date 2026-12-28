"""Stands in for the board's own machine module while the tests run on a computer."""
import ffi

PWRON_RESET = 1
HARD_RESET = 2
WDT_RESET = 3
DEEPSLEEP_RESET = 4
SOFT_RESET = 5


def unique_id():
    return b"\x02\x00\x00\x00\x00\x01"


def reset_cause():
    return PWRON_RESET


def reset():
    # Ends the program at once, also when another thread calls it. run.py then starts it again.
    for name in ("libc.so.6", "libc.so"):
        try:
            ffi.open(name).func("v", "_exit", "i")(3)
        except OSError:
            pass
