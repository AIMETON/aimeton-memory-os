"""Offline only. Run PYTHONPATH=src python3 scripts/stress_dependency_replay.py."""
from aimeton_memory_os.dependency_index import update
import sqlite3
import tempfile
import os
import random
import json
from pathlib import Path
from contextlib import closing
if not __debug__ or not hasattr(os, 'fork'):
    raise SystemExit('Requires POSIX and enabled assertions')
rng = random.Random(75)
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / 'index'

    def read():
        with closing(sqlite3.connect(p)) as db:
            assert db.execute('pragma integrity_check').fetchone() == ('ok',)
            return {k: json.loads(v) for k, v in db.execute('select node,refs from heads')}

    def kill_at(trigger):
        pid = os.fork()
        if not pid:
            real = sqlite3.connect

            def hook(*args):
                db = real(*args)

                def trace(sql):
                    if sql.startswith(trigger):
                        os._exit(42)
                db.set_trace_callback(trace)
                return db
            sqlite3.connect = hook
            update(p, 'test', '0', 2, [])
            os._exit(43)
        return os.waitpid(pid, 0)[1] >> 8
    update(p, 'test', '1', 1, ['0'])
    update(p, 'test', '0', 1, [])
    before = read()
    assert kill_at('COMMIT') == 42 and read() == before
    assert kill_at('never') == 43 and read()['1']['0'] == 2
    assert update(p, 'test', '0', 2, []) == {}
    print('PASS kill before commit, exit after commit, restart + duplicate')
    graph = {'1': (1, ['0']), '0': (2, [])}

    def oracle(n):
        v, parents = graph.get(n, (None, []))
        refs = {n: v}
        for parent in parents:
            refs.update(oracle(parent))
        return refs
    for i in range(500):
        n = rng.randrange(50)
        parents = list(map(str, rng.sample(range(n), rng.randint(0, min(n, 3)))))
        graph[str(n)] = (i + 3, parents)
        update(p, 'test', str(n), i + 3, parents)
        assert read() == {k: oracle(k) for k in graph}
    print('PASS 500 random DAG transitions vs full oracle')
