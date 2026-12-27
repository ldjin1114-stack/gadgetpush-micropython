# app.py is your program. Upload a changed one on your project page, and the board fetches it.
import time
import gadgetpush

while True:
    print("hello from version", gadgetpush.version)
    # ... your own code ...
    gadgetpush.check()        # asks the server once an hour, returns at once in between
    time.sleep(5)
