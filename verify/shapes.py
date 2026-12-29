"""Made-up faces of one person: `looks` (six looks, a few wrong faces) and `pairs` (every face has one twin, the worst shape for kept groups)."""
import numpy as np
def looks(rng, count):
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    noise = lambda *shape: unit(rng.standard_normal(shape))
    look = unit(noise(1, 512) + np.linspace(.5, 1.2, 6)[:, None] * noise(6, 512))
    own = look[rng.choice(6, count, p=[.4, .25, .15, .1, .06, .04])]
    out = unit(own + rng.uniform(.3, .9, (count, 1)) * noise(count, 512))
    wrong = rng.random(count) < .03
    out[wrong] = noise(int(wrong.sum()), 512)
    return (out * rng.uniform(17, 24, (count, 1))).astype(np.float32)
def pairs(rng, n):
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    noise = lambda k: unit(rng.standard_normal((k, 512)))
    return (unit(np.repeat(noise(n // 2), 2, axis=0) + 0.3 * noise(n)) * 20).astype(np.float32)
