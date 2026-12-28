"""Shared by the area F benches: a stand-in ComfyUI in its own process, callers that start together, memory of this process, and real models."""
import contextlib, json, os, subprocess, sys, threading, time

now = time.perf_counter


def rss(key="VmRSS"):
    return next(int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith(key))


def trim():
    """Give memory that was freed back to the system, so that VmRSS shows what is really held."""
    import ctypes, gc
    gc.collect(); ctypes.CDLL("libc.so.6").malloc_trim(0)


def serve():
    """The stand-in: answers by the longest matching path prefix. A rule is {body, delay (s), hang, status}. $ID in a body becomes the last part of the path."""
    import http.server
    lock, rules, seen = threading.Lock(), {}, {}

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def answer(self, body, status=200):
            self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_POST(self):
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/_rule":
                r = json.loads(data)
                with lock: rules[r.pop("path")] = {**r, "body": r.get("body", "{}").encode()}
                return self.answer(b"{}")
            if self.path == "/_reset":
                with lock: seen.clear()
                return self.answer(b"{}")
            self.do_GET()
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/_seen":
                with lock: data = json.dumps(seen).encode()
                return self.answer(data)
            with lock:
                key = max((k for k in rules if path.startswith(k)), key=len, default=None); r = rules.get(key, {"body": b"{}", "status": 404})
                s = seen.setdefault(key or path, [0, 0]); s[0] += 1
            if r.get("hang"): time.sleep(300); return
            if r.get("delay"): time.sleep(r["delay"])
            body = r["body"].replace(b"$ID", path.rsplit("/", 1)[-1].encode())
            with contextlib.suppress(OSError):
                self.answer(body, r.get("status", 200))
                with lock: s[1] += len(body)

    class S(http.server.ThreadingHTTPServer):
        request_queue_size = 2048; daemon_threads = True
    s = S(("127.0.0.1", 0), H); print(s.server_address[1], flush=True); s.serve_forever()


class Fake:
    """`with Fake() as f`: f.url; f.rule(path, ...); f.seen() -> {path rule: [requests, bytes]}; f.reset()."""
    def __enter__(self):
        self.p = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "serve"], stdout=subprocess.PIPE, text=True)
        self.url = f"http://127.0.0.1:{int(self.p.stdout.readline())}"; return self
    def __exit__(self, *a): self.p.kill(); self.p.wait()
    def ask(self, path, data=None):
        import urllib.request
        return json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.url + path, None if data is None else json.dumps(data).encode(), timeout=60).read())
    def rule(self, path, **r):
        if "body" in r and not isinstance(r["body"], str): r["body"] = json.dumps(r["body"])
        self.ask("/_rule", {"path": path, **r})
    def seen(self): return self.ask("/_seen")
    def reset(self): self.ask("/_reset", {})
    def count(self, path=None): return sum(n for k, (n, _) in self.seen().items() if path in (None, k))


def together(fn, n):
    """Call fn(i) in n threads that start at the same moment: (longest wait in ms, the answers in order)."""
    gate, out, took, wrong = threading.Barrier(n), [None] * n, [0.0] * n, []
    def one(i):
        gate.wait(); t = now()
        try: out[i] = fn(i)
        except BaseException as e: wrong.append(e)
        took[i] = (now() - t) * 1e3
    ts = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    for t in ts: t.start()
    for t in ts: t.join()
    if wrong: raise wrong[0]
    return max(took), out


@contextlib.contextmanager
def ticker(every=.01):
    """How late a thread that wakes every 10 ms gets its turn while the body runs: .longest ms, .late ms in all."""
    class T: longest = late = 0.0
    t, stop = T(), threading.Event()
    def loop():
        while not stop.is_set():
            a = now(); time.sleep(every); d = (now() - a - every) * 1e3; t.longest = max(t.longest, d); t.late += max(0, d - 5)
    th = threading.Thread(target=loop, daemon=True); th.start()
    try: yield t
    finally: stop.set(); th.join()


FLORENCE = ("florence-community/Florence-2-base", "00921df66db728a9ceb750f5eca43e5c203a2051")
FACES = {"1k3d68.onnx": 143607619, "2d106det.onnx": 5030888, "det_10g.onnx": 16923827, "genderage.onnx": 1322532, "w600k_r50.onnx": 174383860}


def store(ctx): return os.path.realpath(os.path.join(ctx.code, "../../models"))  # one folder for all arms and cases of a job


def fetch(name, to, code):
    """Load one public model from the place the product loads it from, at the product's own version. Runs in a process of its own."""
    if name == "florence":
        from huggingface_hub import snapshot_download
        d = snapshot_download(FLORENCE[0], revision=FLORENCE[1], cache_dir=f"{to}/huggingface/hub", ignore_patterns=["*.bin", "*.h5", "*.msgpack", "*.onnx", "*.pt"])
        assert os.path.getsize(f"{d}/model.safetensors") > 4e8
    elif name == "tagger":
        sys.path.insert(0, code)
        from pixlstash.tagger_plugins.pixlstash_tagger import PixlStashTaggerService
        s = PixlStashTaggerService("cpu", f"{to}/tagger", lambda: 1); s.download(); assert not s.needs_download()
    elif name == "faces":
        from insightface.utils.storage import ensure_available
        d = ensure_available("models", "buffalo_l", root=f"{to}/insightface"); got = {f: os.path.getsize(f"{d}/{f}") for f in os.listdir(d) if f.endswith(".onnx")}
        assert got == FACES, got


def models(ctx, *names):
    """For prepare(): make sure that these models are in the job's store. They are fetched on a GitHub runner only, never on a person's machine."""
    to = store(ctx); os.makedirs(to, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HF_", "HUGGING", "PIXLSTASH_", "GITHUB_TOKEN", "GH_"))}; env.update(HOME=to, HF_HUB_DISABLE_TELEMETRY="1")
    for n in names:
        if os.path.exists(f"{to}/{n}.ok"): continue
        if os.environ.get("GITHUB_ACTIONS") != "true": raise RuntimeError(f"model {n} is fetched on a GitHub runner only")
        for k in range(4):
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "fetch", n, to, ctx.code], env=env, cwd=ctx.code, text=True, capture_output=True)
            if not r.returncode: open(f"{to}/{n}.ok", "w").close(); break
            time.sleep(15 * (k + 1))
        else: raise RuntimeError(f"model {n} could not be fetched: {r.stderr[-3000:]}")


def read_all(folder):
    """Bring a model's files into the page cache, so that the first arm does not pay for the disk."""
    for d, _, fs in os.walk(folder):
        for f in fs:
            with open(os.path.join(d, f), "rb") as h:
                while h.read(1 << 22): pass


def cost(fn):
    """(wall ms, processor ms of all threads, result) of one call."""
    import gc
    gc.collect(); c, t = time.process_time(), now(); r = fn(); return (now() - t) * 1e3, (time.process_time() - c) * 1e3, r


FACE_PICTURES = ("Reference1", "Reference2", "Reference3", "TaggerTest", "TaggerTest2", "TaggerTest3", "TaggerTest4", "TaggerTest5")


def test_pictures(ctx, folder, names=FACE_PICTURES, scale=2):
    """The repository's own test pictures as camera-sized JPEGs: every second one at its own size, the others *scale* times as large. Returns their paths."""
    from PIL import Image
    os.makedirs(folder, exist_ok=True); out = []
    for i, n in enumerate(names):
        k = scale if i % 2 else 1; p = f"{folder}/{n}_x{k}.jpg"
        if not os.path.exists(p):
            a = Image.open(f"{ctx.code}/pictures/{n}.png").convert("RGB"); (a if k == 1 else a.resize((a.width * k, a.height * k), Image.Resampling.LANCZOS)).save(p, quality=92)
        out.append(p)
    return out


if __name__ == "__main__" and sys.argv[1:] == ["serve"]: serve()
if __name__ == "__main__" and sys.argv[1:2] == ["fetch"]: sys.path.pop(0); fetch(*sys.argv[2:])
