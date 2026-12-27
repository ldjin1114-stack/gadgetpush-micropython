"""Do the certificates in gadgetpush.py still fit the real server? run.py starts this in MicroPython."""
import gadgetpush

ADDRESS = "https://gadgetpush.app/status.json"

s, size = gadgetpush._get(ADDRESS)
s.close()
print("the server answers with", size, "bytes")

gadgetpush.ROOTS.clear()
try:
    gadgetpush._get(ADDRESS)
except Exception as e:
    print("without them it refuses:", type(e).__name__, e)
