"""For one run only: what somebody sees who tries the demo on a Pico W, with the real server. The board is an emulated one."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
f = pathlib.Path(tempfile.mkdtemp())
shutil.copy(R / "gadgetpush.py", f)
(f / "main.py").write_text('import gadgetpush\n\ngadgetpush.start("demo")\n')
for i in range(24):
    try:
        r = subprocess.run([sys.executable, str(R / "tests/pico/micropython.py"), "main.py"], cwd=f, timeout=75, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, env=dict(os.environ, AFTER_RESET="1" if i else ""))
        text, end = r.stdout.decode(), "exit %d" % r.returncode
    except subprocess.TimeoutExpired as e:
        text, end = (e.stdout or b"").decode(), "still running"
    lines, last = text.splitlines(), None
    for line in lines:
        if line != last and line.strip():
            print(line, flush=True)
        last = line
    print("--- start", i + 1, end, flush=True)
    if "went back to version 2" in text:
        break
