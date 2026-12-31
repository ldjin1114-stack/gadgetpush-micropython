"""For one run only: the three versions of the demo, from a stand-in for the server, on the emulated Pico W."""
import hashlib, http.server, json, pathlib, subprocess, sys, tempfile, threading, urllib.parse, shutil, os
D = {
"demo-1": """# GadgetPush demo, version 1. This file came over Wi-Fi.
import time
import gadgetpush

print("Version 1 runs. It came over Wi-Fi. In 10 seconds this board gets the next one.")
time.sleep(10)
gadgetpush.check(True)
while True:
    gadgetpush.check()
    time.sleep(1)
""",
"demo-2": """# GadgetPush demo, version 2. This file came over Wi-Fi.
import time
import gadgetpush

if gadgetpush._state.get("bad") == "demo-3":    # it has been there, and is back
    while True:
        print("Version 3 stopped with an error, so this board went back to version 2 by itself.")
        print("That was the demo. Now with a program of your own: https://gadgetpush.app/signup?utm_source=board&utm_campaign=demo")
        time.sleep(10)

print("Version 2 runs. The next one has a mistake in it. In 10 seconds this board gets it.")
time.sleep(10)
gadgetpush.check(True)
while True:
    gadgetpush.check()
    time.sleep(1)
""",
"demo-3": """# GadgetPush demo, version 3. It has a mistake in it, on purpose.
print("Version 3 runs, and stops with an error now.")
print(1 / 0)
"""}
N = list(D)
class A(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.startswith("/api/v1/demo/"):
            b = D[u.path.rsplit("/", 1)[1]].encode()
        else:
            print("   asked:", {k: v for k, v in q.items() if k != "id"}, flush=True)
            i = N.index(q["ver"]) + 1 if q["ver"] in N else 0
            if N[i] == N[-1] == q.get("bad"): a = {"update": False, "reason": "stuck"}
            else: a = {"update": True, "version": N[i], "size": len(D[N[i]]), "sha256": hashlib.sha256(D[N[i]].encode()).hexdigest(), "url": "http://%s/api/v1/demo/%s" % (self.headers["Host"], N[i])}
            b = json.dumps(a).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), A); threading.Thread(target=s.serve_forever, daemon=True).start()
f = pathlib.Path(tempfile.mkdtemp()); R = pathlib.Path(__file__).resolve().parents[2]
shutil.copy(R / "gadgetpush.py", f); (f / "app.py").write_text("print('my own program')\nraise SystemExit\n")
def main(key): (f / "main.py").write_text("import gadgetpush\ngadgetpush.HOST = 'http://127.0.0.1:%d'\ngadgetpush.start('%s')\n" % (s.server_port, key))
main("demo")
for i in range(6):
    print("--- start", i + 1, flush=True)
    try:
        r = subprocess.run([sys.executable, str(R / "tests/pico/micropython.py"), "main.py"], cwd=f, timeout=70, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, AFTER_RESET="1" if i else ""))
        print(r.stdout.decode(), "exit", r.returncode, flush=True)
        if r.returncode != 3: break
    except subprocess.TimeoutExpired as e:
        print((e.stdout or b"").decode(), "still running", flush=True); break
print("--- state", json.loads((f / "gp" / "state.json").read_text()) if (f / "gp" / "state.json").exists() else sorted(p.name for p in f.rglob("*")))
