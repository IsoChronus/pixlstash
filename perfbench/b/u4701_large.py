"""u4701 with a whole project of 2,500 pictures. Every picture gets a file first, so that the library scan at the start ends soon."""
import _areaD_again, functools
from u4701 import *
import u4701 as first
CASES = {"large": first.CASES["large"]}
D.settle = functools.partial(D.settle, limit=1200)


def prepare(ctx):
    import os
    with ctx.server() as (srv, _): D.touch(D.picture_files(ctx, srv))
    real = D.linked_photos
    def linked(ctx, srv, ids, *a, **k):
        for p in ids:
            f = os.path.join(srv.vault.image_root, D.rows(ctx, f"SELECT file_path FROM picture WHERE id={p}")[0][0])
            if os.path.exists(f) and not os.path.getsize(f): os.unlink(f)
        real(ctx, srv, ids, *a, **k)
    D.linked_photos = linked
    first.prepare(ctx)
