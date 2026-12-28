#!/bin/bash
# rv-loop.sh PREFIX TESTFILE...: put develop's form back at one site at a time,
# run the test files, say which test turned red. Then all the sites that stayed
# green together, under the whole frontend suite.
set -u
root=$PWD
prefix=$1; shift
left=()
for p in "$root"/verify/"$prefix"-*.patch; do
  n=$(basename "$p" .patch)
  git apply "$p" || { echo "Tests rv-site $n: does not apply"; continue; }
  out=$(cd frontend && npx vitest run "$@" 2>&1); rc=$?
  failed=$(printf '%s\n' "$out" | sed 's/\x1b\[[0-9;]*m//g' | grep -E '^ *FAIL ' | sort -u | sed 's/.* > //' | cut -c1-70 | paste -sd'|' | cut -c1-170)
  echo "Tests rv-site $n: rc=$rc $failed"
  [ "$rc" = 0 ] && left+=("$p")
  git apply -R "$p" || exit 1
done
echo "Tests rv-left $prefix: ${#left[@]}"
[ "${#left[@]}" = 0 ] && exit 0
for p in "${left[@]}"; do git apply "$p" || echo "Tests rv-left: $(basename "$p") does not apply"; done
out=$(cd frontend && npx vitest run 2>&1); rc=$?
printf '%s\n' "$out" | sed 's/\x1b\[[0-9;]*m//g' | grep -E '^ *FAIL ' | sort -u | cut -c1-200 | head -8 | sed 's/^/Tests rv-left red: /'
echo "Tests rv-left $prefix whole suite: rc=$rc $(printf '%s\n' "$out" | sed 's/\x1b\[[0-9;]*m//g' | grep -E '^ *Tests ' | tr -s ' ')"
