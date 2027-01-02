"""Opt-in local E0 replay. Keep a separate private index per generation."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .continuity import validate_evidence
from .live_shadow import compile_envelope_bundle


def advance(source, index, *, recipe, limit=128):
    """Atomically append envelope projections from a pinned SQLite read snapshot."""
    if type(limit) is not int or not 1 <= limit <= 1024:
        raise ValueError("invalid batch size")
    if not isinstance(recipe, str) or not recipe.strip():
        raise ValueError("missing recipe")
    source = Path(source).resolve(strict=True)
    index = Path(index)
    if index.exists() and index.samefile(source):
        raise ValueError("E0 cannot be the index")
    with closing(sqlite3.connect(index)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS generation(
            id INTEGER PRIMARY KEY CHECK(id=1), source TEXT, recipe TEXT, cursor INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS projections(
            seq INTEGER PRIMARY KEY, evidence_id TEXT UNIQUE NOT NULL, digest TEXT,
            partition_name TEXT, bundle TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO generation VALUES(1,?,?,0)", (str(source), recipe))
        name, version, cursor = db.execute("SELECT source,recipe,cursor FROM generation").fetchone()
        if (name, version) != (str(source), recipe):
            raise ValueError("use a new generation")
        uri = source.as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as reader:
            reader.execute("BEGIN")
            # Verify the full ordered identity prefix, including gaps in SQLite rowids.
            prefix = reader.execute(
                "SELECT rowid,evidence_id,digest,partition_name FROM evidence "
                "WHERE rowid<=? ORDER BY rowid", (cursor,))
            stored = db.execute(
                "SELECT seq,evidence_id,digest,partition_name FROM projections ORDER BY seq")
            last = 0
            for item in prefix:
                if item != next(stored, None):
                    raise ValueError("source prefix mismatch")
                last = item[0]
            if next(stored, None) is not None or last != cursor:
                raise ValueError("invalid checkpoint")
            rows = reader.execute("""
                SELECT rowid,evidence_id,digest,partition_name,source_type,source_ref,
                       source_object_id,observed_at,payload_json FROM evidence
                WHERE rowid>? ORDER BY rowid LIMIT ?""", (cursor, limit))
            count = 0
            for seq, key, digest, partition, kind, ref, obj, observed, raw in rows:
                envelope = dict(evidence_id=key, layer="E0", digest=digest, partition=partition,
                                source_type=kind, source_ref=ref, source_object_id=obj,
                                observed_at=observed, payload=json.loads(raw))
                validate_evidence(envelope)
                bundle = compile_envelope_bundle(envelope)
                db.execute("INSERT INTO projections VALUES(?,?,?,?,?)",
                           (seq, key, digest, partition, json.dumps(bundle, sort_keys=True)))
                cursor = seq
                count += 1
        db.execute("UPDATE generation SET cursor=?", (cursor,))
        return {"cursor": cursor, "compiled": count}
