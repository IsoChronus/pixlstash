"""Break one part of the text search change at a time; the named test has to fail."""
import subprocess, sys
root = sys.argv[1]; py = sys.argv[2]
DB = root + "/pixlstash/database.py"; IM = root + "/pixlstash/utils/image_processing/image_utils.py"
CASES = {
    "repeated words dropped": (DB, "words = tuple(str(word).lower() for word in words)", "words = tuple(dict.fromkeys(str(word).lower() for word in words))"),
    "no way back when all words are left out": (DB, "        or words\n    )", "    )"),
    "empty text not handled": (DB, "    if d_query_words and d_tags:", "    if True:"),
    "tags compared with the first word only": (DB, "tag_dists = rows[0] if len(rows) == 1 else list(map(min, *rows))", "tag_dists = rows[0]"),
    "minima taken the wrong way round": (DB, "query_dists = list(map(min, rows))", "query_dists = list(map(max, rows))"),
    "one comparison per word again": (DB, "    matrix = process.cdist(\n        d_tags, d_query_words, scorer=Levenshtein.normalized_distance, dtype=np.float64\n    )", "    matrix = np.hstack([process.cdist(d_tags, [w], scorer=Levenshtein.normalized_distance, dtype=np.float64) for w in d_query_words]) if d_query_words else np.empty((0, 0))"),
    "table not turned": (DB, "rows = matrix.T.tolist()", "rows = matrix.tolist()"),
    "a length that rounds differently": (IM, "norm_a = np.sqrt(arr_a.dot(arr_a))", "norm_a = np.sqrt(np.einsum('i,i->', arr_a, arr_a))"),
    "zero length not checked": (IM, "            if norm_a == 0 or norm_b == 0:\n                return 0.0\n            return float(dot / (norm_a * norm_b))", "            return float(dot / (norm_a * norm_b))"),
}
bad = 0
for name, (path, old, new) in CASES.items():
    s = open(path).read(); assert s.count(old) == 1, (name, s.count(old))
    open(path, "w").write(s.replace(old, new))
    try:
        r = subprocess.run([py, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", "--force-cpu", "--fast-captions", "tests/test_search_fuzzy_score.py"], cwd=root, capture_output=True, text=True)
    finally: open(path, "w").write(s)
    last = [l for l in r.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))][:1]
    print("RED  " if r.returncode == 1 else "GREEN", name, "|", (last or r.stdout.splitlines()[-1:])[0][:150], flush=True); bad += r.returncode != 1
r = subprocess.run([py, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "--force-cpu", "--fast-captions", "tests/test_search_fuzzy_score.py"], cwd=root, capture_output=True, text=True)
print("unbroken:", r.stdout.splitlines()[-1]); sys.exit(bad)
