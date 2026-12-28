"""ComfyUI's state: requests and waiting when many places ask at the same moment."""
from _areaF import Fake, now, together
CLAIM = "when ComfyUI hangs, each place sent its own request and waited five seconds; now one request of each kind runs at a time and the others use its answer. The card match cost three requests and a pause of 0.3 s for each caller"
LIBRARY = False
CASES = {
    "quick": dict(callers=8, delay=.005, runs=10),   # ComfyUI on this machine: the usual state
    "slow": dict(callers=8, delay=.3, runs=6),       # ComfyUI that loads a model
    "hung": dict(callers=8, delay=None, runs=4),     # five-second timeouts: hardly vary
}
R, W = dict(unit="requests", floor=2), dict(unit="ms", floor=100)
METRICS = {
    "match_requests": dict(role="claim", need=3, **R), "status_requests": dict(role="claim", need=3, **R),
    "match_wait": dict(role="guard", **W), "status_wait": dict(role="guard", **W), "sampler_requests": dict(role="guard", **R),
    "fresh_requests": dict(role="guard", **R), "fresh_wait": dict(role="guard", **W), "new_address_wait": dict(role="guard", **W),
    "alone_wait": dict(role="guard", **W), "cached_us": dict(role="guard", unit="us", floor=20), "cpu": dict(role="guard", unit="ms", floor=20),
}
MB = 1024 * 1024


class Ledger:
    """A machine with one card, the one that the stand-in ComfyUI names."""
    def devices(self, max_age_s=0): return [self.device()]
    def device(self, uuid=None, max_age_s=0):
        from pixlstash.resources.ledger import DeviceReading
        return DeviceReading(uuid="GPU-example", name="Example Card 24", total_mb=24000, used_mb=9000, free_mb=15000)
    def processes(self, uuid=None): return {}
    def pixlstash_device(self): return "GPU-example"


def run(ctx):
    import threading, time
    from pixlstash.resources import comfyui_tenant as ct
    ct.ledger = lambda c=Ledger(): c
    n, delay = ctx.case["callers"], ctx.case["delay"]; out, answers = {}, {}
    stats = dict(system={}, devices=[dict(name="cuda:0 Example Card 24 : native", type="cuda", vram_total=24000 * MB, vram_free=15000 * MB, torch_vram_total=6000 * MB)])
    queue = dict(queue_running=[[1, "example-1", {}, {"client_id": "other"}]], queue_pending=[])

    def state(p): return p.device(), p.usage_mb(), p.busy(), p.idle(), p.jobs()  # what one pass of the arbiter reads
    def probe(f): p = ct.ComfyUIProbe("example-client"); p.watch(f.url); return p
    with Fake() as f, Fake() as other:
        for s, d in ((f, delay), (other, .005)):
            how = dict(hang=True) if d is None else dict(delay=d)
            s.rule("/system_stats", body=stats, **how); s.rule("/queue", body=queue, **how)
        c0 = time.process_time()
        p = probe(f); f.reset(); out["match_wait"], answers["match"] = together(lambda i: p.device(), n); out["match_requests"] = f.count()  # the first look at an address
        state(p); time.sleep(10.2 if delay is None else 1.1)  # every kept answer is now too old
        f.reset(); out["status_wait"], answers["status"] = together(lambda i: state(p), n); out["status_requests"] = f.count()
        out["cpu"] = (time.process_time() - c0) * 1e3
        # three callers that each ask for a read of their own, such as clicks on "free memory"
        f.reset(); out["fresh_wait"], a = together(lambda i: p.stats(max_age_s=0.0), 3); out["fresh_requests"] = f.count(); answers["fresh"] = [bool(x) for x in a]
        if delay is not None:
            f.reset(); end = now() + 3
            def sample(i):
                while now() < end: p.stats(max_age_s=.25); p.usage_mb(); time.sleep(.5)  # the sampler of one run, for three runs
            together(sample, 3); out["sampler_requests"] = f.count()
            k = 2000; state(p)
            for _ in range(3): p.stats()
            t = now()
            for _ in range(k): p._mapping = (time.monotonic(), "GPU-example"); p.device()
            out["cached_us"] = (now() - t) / k * 1e6
        p = probe(f); t = now(); answers["alone"] = state(p); out["alone_wait"] = (now() - t) * 1e3
        # the owner corrects the address while a read of the old one is still out
        p = probe(f); th = threading.Thread(target=p.device, daemon=True); th.start(); time.sleep(.05); p.watch(other.url)
        t = now(); answers["new_address"] = p.device(); out["new_address_wait"] = (now() - t) * 1e3; th.join()
    out["_check"] = answers
    return out
