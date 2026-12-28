"""Server patch (--patch=_web_tagger): the pinned tagger's description file, as it is on disk where the tagger is installed.

The real file (revision cba5e8ab) has 1,876 labels, a threshold for each and 83 kB. This one has the same shape and made-up labels.
"""
import json, os


def patch(srv, code):
    path = os.path.join(os.environ["TMPDIR"], "tagger_meta.json"); labels = [f"made up label {i:04}" for i in range(1876)]
    if not os.path.exists(path):
        json.dump({"version": 259, "labels": labels, "arch": {"backbone": "vit", "size": 576, "head": "linear"}, "epoch": 35, "val_metrics": {"a": .7, "b": .9, "c": .8}, "gate_tags": labels[:10],
                   "label_thresholds": {k: round(.3 + (i * 37 % 60) / 100, 2) for i, k in enumerate(labels)}, "label_thresholds_min_precision": .75}, open(path, "w"), indent=0)
    srv.vault.get_pixlstash_tagger_meta_path = lambda: path
