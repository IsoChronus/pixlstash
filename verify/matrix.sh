# matrix.sh SHAPE "SIZES" "VERSIONS": every size, use and version in a process of its own, versions in both orders.
H=$(cd "$(dirname "$0")" && pwd); export PYTHONPATH=$(dirname "$H") OPENBLAS_NUM_THREADS=2
back=$(echo $3 | tr ' ' '\n' | tac | tr '\n' ' ')
for n in $2; do for mode in window both grid; do for v in $3 $back; do
  python "$H/total.py" $v $1 $n $mode 6 2>"$H/err" | grep -E "^(TOTAL|HELD)" || { echo "FAILED $v $1 $n $mode"; tail -5 "$H/err"; }
done; done; done; echo MATRIX DONE
