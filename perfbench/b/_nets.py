"""Stand-ins for the two face models, with about their work and random weights, so nothing is downloaded.

detector: 2 billion multiplications for a picture of 256 px, as SCRFD-10G (10 billion at 640 x 480). recogniser: 5.8 billion
for a face of 112 px in the shape of IResNet-50 (6.3 billion). Layers of the same shape share their weights, so the files stay small.
"""
import numpy as np


def network(path, size, stem, stages):
    """A residual network. *stem*: (channels, stride) of the first layer. *stages*: (blocks, channels), each of half the size before it."""
    import onnx
    from onnx import TensorProto as T, helper as h, numpy_helper as nh
    rng, nodes, inits, seen = np.random.default_rng(0), [], [], {}
    def weight(co, ci):
        if (co, ci) not in seen:
            seen[co, ci] = w, b = f"w{co}_{ci}", f"b{co}_{ci}"
            inits.extend([nh.from_array((rng.standard_normal((co, ci, 3, 3)) * .5 / (9 * ci) ** .5).astype(np.float32), w), nh.from_array(np.zeros(co, np.float32), b)])
        return seen[co, ci]
    def op(kind, inputs, **attrs): out = f"t{len(nodes)}"; nodes.append(h.make_node(kind, inputs, [out], **attrs)); return out
    def conv(x, ci, co, stride=1): return op("Relu", [op("Conv", [x, *weight(co, ci)], kernel_shape=[3, 3], strides=[stride] * 2, pads=[1] * 4)])
    c, stride = stem; x = conv("x", 3, c, stride)
    for blocks, co in stages:
        x = conv(x, c, co, 2); c = co
        for _ in range(blocks): x = op("Add", [x, conv(conv(x, c, c), c, c)])
    nodes.append(h.make_node("ReduceMean", [x], ["y"], axes=[2, 3], keepdims=0))
    graph = h.make_graph(nodes, "standin", [h.make_tensor_value_info("x", T.FLOAT, ["n", 3, size, size])], [h.make_tensor_value_info("y", T.FLOAT, ["n", c])], inits)
    m = h.make_model(graph, opset_imports=[h.make_opsetid("", 14)], ir_version=8); onnx.checker.check_model(m); onnx.save(m, path)


def detector(path): network(path, 256, (32, 2), ((3, 64), (4, 96), (2, 128)))
def recogniser(path): network(path, 112, (64, 1), ((3, 64), (4, 128), (14, 256), (3, 512)))
