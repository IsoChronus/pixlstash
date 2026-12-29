#!/bin/bash
# mut.sh TESTFILE PATCH... (from the repository root; names in verify/ without .patch)
# Run one vitest file on the unchanged code, then once per patch. Prints each failed test with the first line of
# its message. Exit code: how many patches made no test fail, or 99 when the unchanged code fails.
t=$1; shift
one() {
  rm -f /tmp/out.json
  (cd frontend && NO_COLOR=1 npx vitest run "$t" --reporter=json --outputFile=/tmp/out.json >/tmp/out.txt 2>&1)
  node -e '
    const name = process.argv[1];
    let r; try { r = JSON.parse(require("fs").readFileSync("/tmp/out.json", "utf8")); }
    catch (e) { console.log(`FAILED ${name} | no result: ${e.message}`); process.exit(3); }
    let bad = 0, ok = 0;
    for (const f of r.testResults) {
      if (!f.assertionResults.length) { console.log(`FAILED ${name} | file did not load: ${f.message.split("\n")[0]}`); process.exit(3); }
      for (const a of f.assertionResults) {
        if (a.status === "passed") ok++;
        if (a.status !== "failed") continue;
        bad++;
        console.log(`FAILED ${name} | ${a.title} | ${String(a.failureMessages[0]).split("\n")[0].slice(0, 170)}`);
      }
    }
    console.log(`Tests ${name}: ${bad} failed ${ok} passed`);
    process.exit(bad ? 1 : 0);' "$1"
}
one unchanged || { tail -40 /tmp/out.txt; exit 99; }
n=0
for p in "$@"; do
  git apply "verify/$p.patch" || { echo "error: $p does not apply"; n=$((n + 1)); continue; }
  one "$p"; rc=$?
  [ $rc -eq 1 ] || { n=$((n + 1)); echo "Tests $p: NOT RED (rc $rc)"; }
  git apply -R "verify/$p.patch" || exit 98
done
exit $n
