# fuzz.sh ROUNDS: random undo and redo steps on develop and on this commit
. verify/versions.sh
run dev $V/fuzz_undo.py $W/f1 $W/dev.json $1 normal &
run new $V/fuzz_undo.py $W/f2 $W/new.json $1 normal &
run new $V/fuzz_undo.py $W/f3 $W/two.json $1 normal 2 &
wait
run dev $V/fuzz_undo.py $W/f1 $W/dev-fail.json $1 fail &
run old $V/fuzz_undo.py $W/f2 $W/old-fail.json $1 fail &
run new $V/fuzz_undo.py $W/f3 $W/new-fail.json $1 fail &
wait
for x in new two; do echo "MEM fuzz develop and $x"; python verify/diff_undo.py $W/dev.json $W/$x.json | sed 's/^/MEM /' | cut -c1-600; done
for x in dev old new; do python verify/fail_undo.py $x $W/$x-fail.json; done
