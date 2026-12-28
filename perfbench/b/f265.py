"""Opening the app again the next day, with the browser's cache kept on disk: how many of the app's own files are asked of the server again.

Reached by: every tab, reload or restart of the browser or the desktop app after the first visit. A browser that gets no
Cache-Control keeps a file for a tenth of the time since the file was written, so on develop it asks again every day in the weeks
after an update. A proxy in front of both servers makes the answers one day old and the files `days` older than that.
reopen_* = the middle of two reopenings (the app closed in between). cold_ms guards the first visit.
The case "20 days" is the other side: develop's own rule keeps the files for two days then, so there is nothing to win.
"""
import _web

CLAIM = "The app's built files are kept by the browser for a year, so opening the app again loads them from the browser's own cache and asks the server for none of them"
FRONTEND = True
S = dict(pictures=2000, tags=6, sets=2, embeddings=False)
CASES = {"3 days after an update, this machine": dict(days=3, latency=0, mbit=0, runs=6, **S), "3 days, home network": dict(days=3, latency=10, mbit=100, runs=6, **S),
         "3 days, far away": dict(days=3, latency=80, mbit=20, runs=6, **S), "20 days, far away": dict(days=20, latency=80, mbit=20, runs=3, **S)}
METRICS = {"asked": dict(role="claim", unit="", need=5, floor=10), "reopen_ms": dict(role="claim", unit="ms", need=1.1, floor=50), "server_ms": dict(role="claim", unit="ms", need=1.1, floor=50),
           "cold_ms": dict(unit="ms", floor=200), "cold_asked": dict(unit="", floor=0)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)
def run(ctx): return _web.web(ctx, "f265.mjs")
