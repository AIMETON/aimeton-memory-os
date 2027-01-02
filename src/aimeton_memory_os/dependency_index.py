"""Rebuildable shadow index of exact dependencies, never an authority source."""
import json
import sqlite3
from contextlib import closing


def update(path, scope, node, revision, parents, *, budget=1024):
    """Apply one complete parent set. IDs identify logical objects within scope.

    Return rebuilt reference sets. None represents an unresolved source.
    Revisions are trusted monotonically ordered source versions, not arrival times.
    """
    if type(revision) is not int or revision < 0 or type(budget) is not int or budget < 1:
        raise ValueError("invalid version or budget")
    if not isinstance(parents, (list, tuple)) or len(parents) > budget:
        raise ValueError("invalid parent set")
    if not all(isinstance(s, str) and s.strip() for s in (scope, node, *parents)):
        raise ValueError("invalid identity")
    parents = sorted(set(parents))
    encoded = json.dumps(parents)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS versions(
          scope TEXT, node TEXT, rev INTEGER, inputs TEXT, PRIMARY KEY(scope,node,rev));
        CREATE TABLE IF NOT EXISTS heads(
          scope TEXT, node TEXT, rev INTEGER, refs TEXT, PRIMARY KEY(scope,node));
        CREATE TABLE IF NOT EXISTS edges(
          scope TEXT, child TEXT, parent TEXT, PRIMARY KEY(scope,child,parent));
        CREATE INDEX IF NOT EXISTS reverse_edges ON edges(scope,parent,child);
        """)
        db.execute("BEGIN IMMEDIATE")
        key = scope, node
        old = db.execute("SELECT inputs FROM versions WHERE scope=? AND node=? AND rev=?",
                         (*key, revision)).fetchone()
        if old and old[0] != encoded:
            raise ValueError("conflicting source revision")
        db.execute("INSERT OR IGNORE INTO versions VALUES(?,?,?,?)", (*key, revision, encoded))
        current = db.execute("SELECT rev FROM heads WHERE scope=? AND node=?", key).fetchone()
        if current and current[0] >= revision:
            return {}
        db.execute("DELETE FROM edges WHERE scope=? AND child=?", key)
        db.executemany("INSERT INTO edges VALUES(?,?,?)", [(*key, p) for p in parents])
        db.execute("INSERT OR REPLACE INTO heads VALUES(?,?,?,NULL)", (*key, revision))

        def walk(start, source, target):
            rows = db.execute(f"""
                WITH RECURSIVE reach(id) AS (
                    SELECT ? UNION SELECT e.{target} FROM reach r JOIN edges e
                    ON e.scope=? AND e.{source}=r.id LIMIT ?
                ) SELECT id FROM reach""", (start, scope, budget+1)).fetchall()
            if len(rows) > budget:
                raise ValueError("dependency budget exceeded")
            return sorted(row[0] for row in rows)

        affected = walk(node, "parent", "child")
        if set(parents).intersection(affected):
            raise ValueError("cyclic derivation")
        rebuilt = {}
        for child in affected:
            refs = {}
            for source in walk(child, "child", "parent"):
                row = db.execute("SELECT rev FROM heads WHERE scope=? AND node=?",
                                 (scope, source)).fetchone()
                refs[source] = row[0] if row else None
            db.execute("UPDATE heads SET refs=? WHERE scope=? AND node=?",
                       (json.dumps(refs), scope, child))
            rebuilt[child] = refs
        return rebuilt
