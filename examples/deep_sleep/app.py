# For a board that measures something and sleeps. main.py stays the same.
import machine
import time
import gadgetpush

print("measured, version", gadgetpush.version)
# ... send what you measured ...
gadgetpush.check()            # asks at every start. To save power, do it at some of them only
time.sleep(1)                 # time for the last print
machine.deepsleep(10 * 60 * 1000)
