"""Stands in for the command `micropython`: runs a program from this folder on an emulated Raspberry Pi Pico W.

    PICO_EMULATOR=<rp2040js> PICO_FIRMWARE=<RPI_PICO_W.uf2> python3 micropython.py main.py

The folder becomes the file system of the board, and what the board changed is in the folder afterwards.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

from littlefs import LittleFS

HERE, FOLDER = pathlib.Path(__file__).resolve().parent, pathlib.Path.cwd()
EMULATOR, FIRMWARE = os.environ["PICO_EMULATOR"], os.environ["PICO_FIRMWARE"]
SIZE = {"block_size": 4096, "block_count": 212, "prog_size": 256}

board = LittleFS(**SIZE)
for path in sorted(FOLDER.rglob("*")):
    name = path.relative_to(FOLDER).as_posix()
    if path.is_dir():
        board.mkdir(name)
    elif name != "machine.py":                  # the real one is in the firmware
        with board.open(name, "wb") as f:
            f.write(path.read_bytes())
for name, data in (("boot.py", (HERE / "boot.py").read_bytes()), ("main.py", (FOLDER / sys.argv[1]).read_bytes())):
    with board.open(name, "wb") as f:
        f.write(data)

with tempfile.TemporaryDirectory() as tmp:
    image = pathlib.Path(tmp, "files.img")
    image.write_bytes(board.context.buffer)
    code = subprocess.run(["npx", "tsx", "demo/board.ts", FIRMWARE, image], cwd=EMULATOR).returncode
    after = LittleFS(mount=False, **SIZE)
    after.context.buffer = bytearray(image.read_bytes())
after.mount()

kept = {"boot.py", "main.py"}
for folder, folders, files in after.walk("/"):
    for name in folders:
        path = (folder.rstrip("/") + "/" + name).strip("/")
        kept.add(path)
        (FOLDER / path).mkdir(exist_ok=True)
    for name in files:
        path = (folder.rstrip("/") + "/" + name).strip("/")
        kept.add(path)
        if path not in ("boot.py", "main.py"):
            with after.open(path, "rb") as f:
                (FOLDER / path).write_bytes(f.read())
for path in sorted(FOLDER.rglob("*"), reverse=True):
    name = path.relative_to(FOLDER).as_posix()
    if name not in kept and name != "machine.py":
        path.rmdir() if path.is_dir() else path.unlink()
sys.exit(code)
