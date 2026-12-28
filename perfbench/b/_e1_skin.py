"""--patch=_e1_skin: the face finder is a model that the runners do not have, so the points of the test suite's drawn face stand in for it.
The real function hashes the whole picture on every call, also when it knows the answer, and that part stays."""
import hashlib


def patch(srv, code):
    import numpy as np
    from pixlstash.services import skin_detail_service as S
    from pixlstash.skin_detail import apply as A
    from tests.utils import synthetic_face_landmarks
    points = synthetic_face_landmarks()

    def marks(bgr, face_id, bbox):
        hashlib.blake2b(np.ascontiguousarray(bgr).data, digest_size=16).hexdigest()
        return points
    S.face_landmarks = marks; A.parse_hair = lambda img, face, classes: np.zeros(img.shape[:2], bool)
