"""Made-up faces, 512 float32 numbers, of one person. Every shape is deterministic for (shape, count, seed)."""
import numpy as np
from shapes import looks, pairs
def unit(x): return x / np.linalg.norm(x, axis=-1, keepdims=True)
def equal(k):
    def make(rng, n):
        centres = unit(rng.standard_normal((k, 512)))
        own = centres[np.arange(n) % k]
        return (unit(own + rng.uniform(.3, .8, (n, 1)) * unit(rng.standard_normal((n, 512)))) * rng.uniform(17, 24, (n, 1))).astype(np.float32)
    return make
def apart(rng, n): return (unit(rng.standard_normal((n, 512))) * rng.uniform(17, 24, (n, 1))).astype(np.float32)
SHAPES = {"alike": equal(1), "two": equal(2), "three": equal(3), "six": looks, "pairs": lambda rng, n: pairs(rng, n + n % 2)[:n], "apart": apart}
