# versions.sh: put three versions of the source beside each other in $W (dev, old, new)
W=${RUNNER_TEMP:-/tmp}/three; V=$PWD/verify
for p in dev:2d215bbefe9c97d82d260066b960431e4cc5e347 old:fdff0e787986d895a91835bb5fcc3633314b1aad new:HEAD; do
  l=${p%%:*}; c=${p#*:}; mkdir -p $W/$l
  [ $c = HEAD ] || git fetch -q --depth 1 origin $c || exit 3
  git archive $c pixlstash pyproject.toml | tar -x -C $W/$l || exit 3
done
run() { l=$1; shift; (cd $W/$l && PYTHONPATH=$W/$l python "$@"); }
for l in dev old new; do run $l -c "import pixlstash, pixlstash.services.layout_move_service as e; print('MEM $l', pixlstash.__file__, hasattr(e, 'drop_left_renders'), getattr(e, 'RENDER_DROP_BATCH', None))"; done
