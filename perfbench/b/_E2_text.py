"""Server patch (--patch=_E2_text): a fixed query embedding instead of the downloaded text models (see _areaE2.found)."""
import _areaE2


def patch(srv, code):
    srv.vault.generate_text_embedding = lambda q: _areaE2.query(384)
    srv.vault.generate_clip_text_embedding = lambda q: None
