"""Build one source tree per arm: the PR merged with develop, without a clone.

An arm is `develop`, `f326` (fork PR 326) or `u4846` (upstream PR 4846); a second bench of
the same PR is called `f326_more`. The tree is
what git makes of `develop` + that PR, so two arms differ only by the PR.
"""
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("PB_REPO", os.path.dirname(HERE))
WORK = os.environ.get("PB_WORK", os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "pb"))
DEV = os.environ.get("PB_DEV", "2d215bbefe9c97d82d260066b960431e4cc5e347")
URL = {"f": "https://github.com/IsoChronus/pixlstash.git", "u": "https://github.com/Pikselkroken/pixlstash.git"}
# Work that has no PR yet: b/branches.json maps an arm name starting with "x" to its branch and local clone.
# The clone is used where it exists (always read again); elsewhere the branch comes from the fork.
BRANCH = json.load(open(os.path.join(HERE, "b", "branches.json")))
# Read now: a bench that imports `one` changes HOME, and the clone was then not found and the fork's older commit measured.
CLONES = os.path.expanduser("~/.cache/pixlstash-work")


def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def head(arm):
    """Commit of the arm; fetched once."""
    if arm == "develop":
        return DEV
    arm = arm.split("_")[0]
    ref = f"refs/pb/{arm}"
    if arm in BRANCH:
        clone = os.path.join(CLONES, BRANCH[arm]["clone"])
        git("fetch", "-q", clone if os.path.isdir(clone) else URL["f"], f"+refs/heads/{BRANCH[arm]['branch']}:{ref}")
    elif subprocess.run(["git", "-C", REPO, "rev-parse", "-q", "--verify", ref], stdout=subprocess.DEVNULL).returncode:
        git("fetch", "-q", URL[arm[0]], f"+refs/pull/{arm[1:]}/head:{ref}")
    return git("rev-parse", ref)


def build(arm, frontend=False):
    """Put the merged tree of *arm* in WORK/arms/<arm>; returns {arm, head, tree}."""
    dst, sha = os.path.join(WORK, "arms", arm), head(arm)
    tree = git("rev-parse", f"{DEV}^{{tree}}") if arm == "develop" else git("merge-tree", "--write-tree", "--no-messages", DEV, sha).split()[0]
    mark = os.path.join(dst, ".tree")
    if not os.path.exists(mark) or open(mark).read() != tree:
        shutil.rmtree(dst, ignore_errors=True)
        os.makedirs(dst)
        tar = subprocess.Popen(["git", "-C", REPO, "archive", tree], stdout=subprocess.PIPE)
        subprocess.run(["tar", "x", "-C", dst], stdin=tar.stdout, check=True)
        assert tar.wait() == 0
        # Uncompiled files made a new arm look about 150 ms slower in anything that imports.
        subprocess.run([sys.executable, "-m", "compileall", "-q", "-j", "4", os.path.join(dst, "pixlstash")], check=True)
        open(mark, "w").write(tree)
    if frontend and not os.path.exists(os.path.join(dst, "pixlstash/frontend/dist/index.html")):
        nm = os.path.join(dst, "frontend/node_modules")
        if not os.path.lexists(nm):
            os.symlink(os.environ.get("PB_NODE_MODULES", os.path.join(REPO, "frontend/node_modules")), nm)
        subprocess.run(["npx", "vite", "build", "--logLevel", "error", *os.environ.get("PB_VITE", "").split()], cwd=os.path.join(dst, "frontend"), check=True)
    return {"arm": arm, "head": sha, "tree": tree}


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(build(a))
