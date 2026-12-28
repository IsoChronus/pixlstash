"""Look into a real wheel: is each script and style sheet there with a copy that
holds the same bytes, and does the real assets mount send the right one?"""

import ast
import glob
import gzip
import os
import re
import sys
import tempfile
import zipfile

from starlette.testclient import TestClient

wheel = glob.glob(sys.argv[1] + "/pixlstash*.whl")[0]
print("Tests wheel bytes", os.path.getsize(wheel))
z = zipfile.ZipFile(wheel)
names = z.namelist()
dist = [n for n in names if n.startswith("pixlstash/frontend/dist/")]
plain = [n for n in dist if n.endswith((".js", ".css"))]
copies = [n for n in dist if n.endswith(".gz")]
print("Tests files in dist", len(dist), "js+css", len(plain), "gz", len(copies))
missing = [n for n in plain if n + ".gz" not in names]
orphans = [n for n in copies if n[:-3] not in names]
wrong = [n for n in plain if n + ".gz" in names and gzip.decompress(z.read(n + ".gz")) != z.read(n)]
print("Tests without a copy", missing, "copy without a file", orphans, "other content", wrong)
size = lambda n: z.getinfo(n).file_size
packed = lambda n: z.getinfo(n).compress_size
print("Tests plain", sum(map(size, plain)), "copies", sum(map(size, copies)))
print("Tests copies inside the wheel", sum(map(packed, copies)))
record = z.read([n for n in names if n.endswith("RECORD")][0]).decode()
print("Tests copies listed in RECORD", sum(1 for c in copies if c + "," in record))

index = z.read("pixlstash/frontend/dist/index.html").decode()
first = sorted({"pixlstash/frontend/dist" + p for p in re.findall(r'(?:src|href)="(/assets/[^"]+)"', index)})
print("Tests named in index.html", len(first), "plain", sum(map(size, first)), "copy", sum(size(n + ".gz") if n + ".gz" in names else size(n) for n in first))
fonts = [n for n in dist if n.endswith((".woff2", ".woff", ".ttf", ".eot"))]
for n in fonts:
    print("Tests font", n.rsplit("/", 1)[1], size(n))

root = tempfile.mkdtemp()
for n in dist:
    z.extract(n, root)
source = z.read("pixlstash/server.py").decode()
sys.path.insert(0, os.getcwd())
from pixlstash.server import BuildAssets  # noqa: E402

client = TestClient(BuildAssets(directory=root + "/pixlstash/frontend/dist/assets"))
bad = []
total = [0, 0]
for n in plain:
    path = n.split("dist/assets", 1)
    if len(path) != 2:
        print("Tests outside the assets folder:", n)
        continue
    a = client.request("GET", path[1], headers={"Accept-Encoding": "gzip, deflate, br"})
    b = client.request("GET", path[1], headers={"Accept-Encoding": "identity"})
    h = client.request("HEAD", path[1], headers={"Accept-Encoding": "gzip, deflate, br"})
    ok = (
        a.status_code == b.status_code == h.status_code == 200
        and a.content == b.content == z.read(n)
        and a.headers["content-encoding"] == "gzip"
        and "content-encoding" not in b.headers
        and a.headers["etag"] != b.headers["etag"]
        and a.headers["content-type"] == b.headers["content-type"]
        and dict(h.headers) == dict(a.headers)
    )
    total[0] += int(b.headers["content-length"])
    total[1] += int(a.headers["content-length"])
    if not ok:
        bad.append((n, dict(a.headers), dict(b.headers)))
print("Tests asked over the mount", len(plain), "bad", bad[:3], "bytes plain/gzip", total)
sys.exit(bool(missing or orphans or wrong or bad))
