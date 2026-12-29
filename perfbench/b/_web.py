"""Benches in a real browser: the arm's own built frontend, on the arm's own server, with the generated library.

How to write one (a full example is b/develop_web.py with b/develop_web.mjs):

    import _web
    FRONTEND = True                                    # builds the pages of both arms (6 s each)
    def seed(db, rng, case): _web.seed(db, case)       # orientation, picture shapes, stacks: no background work at start
    def prepare(ctx): _web.prepare(ctx)                # a thumbnail for every picture; originals=[ids] also writes files
    def run(ctx): return _web.web(ctx, "u1234.mjs")    # starts the server, waits until it is idle, runs b/u1234.mjs

b/u1234.mjs imports what it needs from ./web_lib.mjs and ends with a result:

    import { open, main, arg } from "./web_lib.mjs";
    main(async () => {
      const w = await open();                          // signed in, welcome guide off; options: see open() in web_lib.mjs
      await w.goto("/");                               // the grid is there and the page is quiet
      const a = await w.act("open", () => w.card(3).dblclick(), { root: ".lightbox", until: () => document.querySelector(".lightbox img")?.complete });
      return { open_ms: a.last_ms, open_requests: a.requests, open_bytes: a.bytes, _check: await w.text(".lightbox"), _notes: { open: a } };
    });

- act() times one action of the user, from the click to the last change that was painted, and counts its requests, bytes,
  script, layout, long tasks and server processor time. names lists the requests per address, for a claim about counts.
- Count with api (requests to the API without picture files and thumbnails), bytes or a name of names: these are equal in two
  runs. requests is not: a card that is drawn again asks the browser's cache for its thumbnail again.
- free_ms of act() is the last paint or the end of the last long task: use it for a page that hangs. wheel(w, n) with
  {until: FILLED, arg: n * 700 - 300} is a user who scrolls; after a click on a card use it, not one jump of w.scroll().
- The fixture gives 2,000 pictures 1,834 different tags, and the side panel's time grows with the square of that number:
  _web_labels.keep(db, 300) in seed() leaves the most used ones. WEB_DEBUG=file logs every action at once, with the page's stack.
- w.scroll([1, 3, 6]) goes to fixed places (in screens), so both arms load the same pictures. w.select(5) or w.select("all").
  slow holds the four slowest requests of an action. The fixture's 40 picture sets cost 20 s of server time at the first load:
  set sets=2 in the case when sets do not matter.
- flags=("--patch=NAME",) of web() imports b/NAME.py in the server process and calls its patch(srv, code) before the start:
  for a model or a slow disk that this machine does not have.
- Metrics are lower-is-better numbers; _check is the answer that must be equal; _notes is kept in the raw results.
- arg.case is the case of the bench; more keywords of web() arrive in arg too. w.api("POST", path, data) is another client
  of the same owner: the page hears of its changes through the socket, as from a second window or an agent.
- open({storage: {"pixlstash:statsSidebarOpen": "true"}}) opens the grid's side panel; open({net: {latency: 20, mbit: 50}}) is a
  slow connection; open({persistent: folder}) keeps the disk cache for a second open(); proxy({delay, headers}) is a slow server.
  Do not use page.route(): it turns the browser's cache off.
- Local help: WEB_SHOTS=folder saves the pictures of w.shot(name); a failed script leaves $PB_WORK/web-fail.png.
- The library is not copied between runs unless the bench sets WRITES. The thumbnails are one folder shared by all runs:
  a bench that changes pictures itself passes prepare(ctx, own=True).
"""
import contextlib, hashlib, json, os, subprocess, time

WORK = os.environ.get("PB_WORK") or os.path.expanduser("~/pb")
HERE = os.path.dirname(os.path.abspath(__file__))
SHAPES = [(1024, 1536), (1024, 1024), (1536, 1024), (1920, 1080)]


def seed(db, case, stacks_every=18):
    """Four picture shapes, a stack of four at every 18th picture, and the values whose absence starts background work."""
    import _b
    n = case["pictures"]
    db.executemany("UPDATE picture SET orientation=1, format='JPEG', smart_score=1 + 4 * smart_score, width=?, height=?, thumbnail_width=?, thumbnail_height=? WHERE id % 4 = ?",
                   [(w, h, round(512 * w / max(w, h)), round(512 * h / max(w, h)), k) for k, (w, h) in enumerate(SHAPES)])
    if stacks_every:
        day, tops = "2024-01-01 08:00:00.000000", range(1, n - 3, stacks_every)
        _b.put(db, "picturestack", ("id", "created_at", "updated_at"), [(i + 1, day, day) for i in range(len(tops))])
        db.executemany("UPDATE picture SET stack_id=?, stack_position=? WHERE id=?", [(i + 1, k, t + k) for i, t in enumerate(tops) for k in range(4)])
        _b.cohesion(db)


def photo(w, h, key):
    """A photo-like picture: soft shapes, an edge and fine grain, so its packed size is about that of a real one."""
    import numpy as np
    from PIL import Image
    r = np.random.default_rng(key)
    a = np.asarray(Image.fromarray(r.integers(0, 255, (9, 9, 3), dtype=np.uint8)).resize((w, h), Image.BICUBIC), dtype=np.int16)
    b = np.asarray(Image.fromarray(r.integers(0, 255, (max(2, h // 12), max(2, w // 12)), dtype=np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.int16)
    g = r.normal(0, 5, (h, w)).astype(np.int16)
    return Image.fromarray(np.clip(a + (b - 128)[..., None] // 4 + g[..., None], 0, 255).astype(np.uint8))


def prepare(ctx, originals=(), own=False, shapes=12):
    """Thumbnails for every picture, and real files for the picture ids in *originals* (a path or None -> bench_….jpg)."""
    import sqlite3
    db = sqlite3.connect(ctx.vault_file()); rows = db.execute("SELECT id, file_path, thumbnail_width, thumbnail_height, width, height FROM picture").fetchall(); db.close()
    images = os.path.dirname(ctx.vault_file())
    name = lambda p: f"{os.path.splitext(os.path.basename(p))[0]}_{hashlib.sha256(p.encode()).hexdigest()[:16]}_thumb.webp"
    key = hashlib.sha256(json.dumps([(r[1], r[2], r[3]) for r in rows]).encode()).hexdigest()[:12]
    shared = f"{WORK}/thumbs/{key}"; link = f"{images}/.pixlstash-thumbnails"
    if not os.path.exists(f"{shared}/ok"):
        os.makedirs(f"{shared}/shape", exist_ok=True); os.makedirs(f"{shared}/t", exist_ok=True)
        for i, p, w, h, *_ in rows:
            src, dst = f"{shared}/shape/{w}x{h}-{i % shapes}.webp", f"{shared}/t/{name(p)}"
            if not os.path.exists(src): photo(w or 341, h or 512, i % shapes).save(src, quality=80)
            if not os.path.exists(dst): os.link(src, dst)
        open(f"{shared}/ok", "w").close()
    if os.path.islink(link): os.unlink(link)
    elif os.path.isdir(link): __import__("shutil").rmtree(link)
    if own: subprocess.run(["cp", "-r", f"{shared}/t", link], check=True)
    else: os.symlink(f"{shared}/t", link)
    by = {r[0]: r for r in rows}
    for i in originals:
        _, p, _, _, w, h = by[i]; dst = os.path.join(images, p); os.makedirs(os.path.dirname(dst), exist_ok=True); photo(w, h, i).save(dst, quality=92)


def idle(s, longest=90):
    """Wait until the server used almost no processor time for two seconds: seconds waited."""
    t0 = time.monotonic(); quiet = 0
    while quiet < 4 and time.monotonic() - t0 < longest:
        a = s.cpu(); time.sleep(.5); quiet = quiet + 1 if s.cpu() - a <= .03 else 0
    return round(time.monotonic() - t0, 1)


def node(ctx, script, s=None, timeout=900, **more):
    """Run b/<script> with node in the arm's frontend folder: its result, a dict."""
    script = os.environ.get("WEB_SCRIPT") or script  # only to try something by hand
    home = os.environ.get("PB_HOME", os.path.expanduser("~"))
    env = {**os.environ, "HOME": home, "PLAYWRIGHT_BROWSERS_PATH": os.path.join(home, ".cache/ms-playwright"), "ARM": ctx.code,
           # The mise start scripts do not work once the XDG folders point into the library.
           "PATH": os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if not p.rstrip("/").endswith("mise/shims")),
           "WEB_ARG": json.dumps({"base": s and s.url, "pid": s and s.pid, "case": ctx.case, "tmp": ctx.tmp, "lib": ctx.lib, "code": ctx.code, "fail": f"{WORK}/web-fail.png", **more})}
    r = subprocess.run(["node", os.path.join(HERE, script)], cwd=os.path.join(ctx.code, "frontend"), env=env, text=True, capture_output=True, timeout=timeout)
    if r.returncode:
        if s: os.kill(s.pid, 10); time.sleep(1); __import__("shutil").copy(s.log, f"{WORK}/web-fail.log")
        raise RuntimeError(f"{script}: {r.stdout[-1500:]}{r.stderr[-3500:]}" + (f"\nserver log with the stacks of its threads: {WORK}/web-fail.log; its end: {open(s.log).read()[-1200:]}" if s else ""))
    return json.loads(r.stdout.strip().splitlines()[-1])


@contextlib.contextmanager
def serve(ctx, *flags):
    """ctx.serve() without the background tasks of its first moment (see _web_serve.py): the same object."""
    real = subprocess.Popen
    def start(cmd, **k): return real([cmd[0], os.path.join(HERE, "_web_serve.py"), *cmd[3:]], **k)
    subprocess.Popen = start
    try: up = ctx.serve(*flags); s = up.__enter__()
    finally: subprocess.Popen = real
    try: yield s
    finally: up.__exit__(None, None, None)


def web(ctx, script, flags=(), timeout=900, **more):
    """The arm's server in its own process, idle, then the browser script: its metrics. *more* arrives in `arg`."""
    with serve(ctx, *flags) as s:
        ctx.notes["idle_s"] = idle(s); ctx.notes["start_mib"] = round(s.mem()); s.reset_peak()
        out = node(ctx, script, s, timeout, **more)
        ctx.notes["peak_mib"] = round(s.mem("VmHWM")); ctx.notes.update(out.pop("_notes", {}))
    return out
