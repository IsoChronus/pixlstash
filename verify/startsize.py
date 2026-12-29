"""Add up the scripts and styles that the built start page names."""
import pathlib, re, sys, zlib
root = pathlib.Path(sys.argv[1])
html = (root / "index.html").read_text()
names = sorted(set(re.findall(r'(?:src|href)="[./]*(assets/[^"]+\.(?:js|css))"', html)))
total = packed = 0
for n in names:
    b = (root / n).read_bytes(); total += len(b); packed += len(zlib.compress(b, 6)); print("GHT", len(b), n)
print("GHT files", len(names), "bytes", total, "packed", packed)
