"""The statistics panel and the grid, over HTTP against a server in its own process."""
import itertools
from _a import Burst
number = itertools.count(1)
GRID = "/pictures?sort=DATE&descending=true&offset=0&limit=200&fields=grid"


class Panel:
    def __init__(self, ctx, s):
        self.s, self.api, self.c = s, ctx.api, ctx.login(s); self.cookies = dict(self.c.cookies)
        self.get(GRID)

    def get(self, path):
        r = self.c.get(self.api + path); assert r.status_code == 200, r.text[:300]; return r.json()

    def fresh(self, q=""):
        """A stats path nobody has asked for yet, so that no cached answer serves it: the extra name filters nothing."""
        return f"/pictures/stats?{q}{'&' if q else ''}_n={next(number)}"

    def burst(self, paths, gap=0.0): return Burst(self.s, self.cookies, [self.api + p for p in paths], gap)

    def grid_during(self, burst):
        """Every grid read made while the burst runs, in ms, one after the other."""
        import time
        out = []
        while burst.busy or not out:
            t = time.perf_counter(); self.get(GRID); out.append((time.perf_counter() - t) * 1e3)
        burst.end(); return out
