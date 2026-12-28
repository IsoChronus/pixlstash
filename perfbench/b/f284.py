"""While PixlStash looks for models in a folder, the page asks for the list of model folders every 3 s: no new read while the last one is out.

Reached by: adding a model folder on a large or slow drive (the first scan can take many minutes) while the server answers late.
The delay is made in front of the real server, for the list of folders only, and the scan reads as running until the bench ends it.
beside = the user goes from Models to Media at that moment: every read that is out holds one of the browser's six connections. The case
"real scan" has no delay and no pretended scan: 20,000 real files, to see if the server gets slow enough by itself.
end_ms is the price: from the end of the scan until Settings > Model folders no longer says "Scanning".
"""
import json, os, struct

import _web

CLAIM = "The poll of the model folders no longer piles up requests (up to 20 at the same time) when the server answers slowly during a scan"
FRONTEND = True
WRITES = True
S = dict(tags=6, sets=2, embeddings=False, pictures=2000)
CASES = {"usual server": dict(slow=0, models=300, runs=3, **S), "answer after 10 s": dict(slow=10, models=300, runs=6, **S), "answer after 30 s": dict(slow=30, models=300, runs=3, **S),
         "real scan of 20,000 files": dict(slow=0, models=20000, real=1, runs=4, **S)}
METRICS = {"reads": dict(role="claim", unit="", need=1.2, floor=1), "most": dict(role="claim", unit="", need=1.2, floor=1), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=100),
           "end_ms": dict(unit="ms", floor=1000), "page_ms": dict(unit="ms", floor=200)}


def seed(db, rng, case): _web.seed(db, case)
def prepare(ctx): _web.prepare(ctx)


def files(folder, n):
    """Small LoRA files that a scan really reads: a valid header and one tensor."""
    os.makedirs(folder, exist_ok=True)
    for i in range(n):
        head = json.dumps({"__metadata__": {"ss_network_module": "networks.lora", "n": str(i)}, "lora_unet_down_blocks_0.lora_down.weight": {"dtype": "F16", "shape": [4, 8], "data_offsets": [0, 64]}}).encode()
        os.makedirs(f"{folder}/set{i // 500}", exist_ok=True)
        with open(f"{folder}/set{i // 500}/example-lora-{i}.safetensors", "wb") as f: f.write(struct.pack("<Q", len(head)) + head + bytes([i % 251]) * 64)


def run(ctx):
    folder = f"{ctx.tmp}/example-models"; files(folder, ctx.case["models"])
    return _web.web(ctx, "f284.mjs", flags=("--patch=_e1_claims",) if ctx.case.get("real") else ("--patch=_e1_claims", "--patch=_e1_scan"), models=folder)
