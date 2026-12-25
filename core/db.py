"""SQLite storage (WAL + FTS5 + indexes), ingest(), and rollback_job()."""

from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from core.norm import normalize

EDGE_TYPES = {
    "REGISTERED_WITH",
    "RESOLVES_TO",
    "TRANSFERRED_TO",
    "MENTIONED_IN",
    "MEMBER_OF",
    "FOLLOWS",
    "FOLLOWED_BY",
    "SAME_AS",
    "SAME_AVATAR",
    "CONTRADICTS",
}

# Avatar perceptual-hash auto-linking config
MAX_PHASH_DISTANCE = 6
SAME_AVATAR_CONFIDENCE = "high"
DEFAULT_AVATAR_PHASHES: set[str] = set()
MIN_IMAGE_STDDEV = 8.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    scope_note TEXT NOT NULL DEFAULT '',
    max_depth INTEGER NOT NULL DEFAULT 3,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#71717A',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    node_id INTEGER,
    tool TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    result_status TEXT,
    origin_source TEXT,
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    label TEXT,
    confidence TEXT NOT NULL DEFAULT 'medium',
    sensitivity TEXT NOT NULL DEFAULT 'normal',
    cluster_id INTEGER REFERENCES clusters(id) ON DELETE SET NULL,
    origin_source TEXT,
    evidence_url TEXT,
    vault_path TEXT,
    sha256 TEXT,
    valid_from TEXT,
    valid_to TEXT,
    created_by_job_id INTEGER REFERENCES jobs(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    UNIQUE(case_id, type, normalized_value)
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    edge_type TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'medium',
    origin_source TEXT,
    vault_path TEXT,
    sha256 TEXT,
    created_by_job_id INTEGER REFERENCES jobs(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    UNIQUE(source_id, target_id, edge_type)
);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    node_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drawings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    color TEXT NOT NULL DEFAULT '#E4E4E7',
    width REAL NOT NULL DEFAULT 2.0,
    points_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_nodes_lookup ON nodes(case_id, type, normalized_value);
CREATE INDEX IF NOT EXISTS idx_nodes_cluster ON nodes(cluster_id);
CREATE INDEX IF NOT EXISTS idx_nodes_job ON nodes(created_by_job_id);
CREATE INDEX IF NOT EXISTS idx_edges_lookup ON edges(source_id, target_id, edge_type);
CREATE INDEX IF NOT EXISTS idx_edges_job ON edges(created_by_job_id);
CREATE INDEX IF NOT EXISTS idx_jobs_cache ON jobs(tool, normalized_value, status, finished_at);

CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    value, label, type, content='nodes', content_rowid='id'
);
CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
    INSERT INTO nodes_fts(rowid, value, label, type) VALUES (new.id, new.value, COALESCE(new.label, ''), new.type);
END;
CREATE TRIGGER IF NOT EXISTS nodes_ad AFTER DELETE ON nodes BEGIN
    INSERT INTO nodes_fts(nodes_fts, rowid, value, label, type) VALUES('delete', old.id, old.value, COALESCE(old.label, ''), old.type);
END;
CREATE TRIGGER IF NOT EXISTS nodes_au AFTER UPDATE ON nodes BEGIN
    INSERT INTO nodes_fts(nodes_fts, rowid, value, label, type) VALUES('delete', old.id, old.value, COALESCE(old.label, ''), old.type);
    INSERT INTO nodes_fts(rowid, value, label, type) VALUES (new.id, new.value, COALESCE(new.label, ''), new.type);
END;
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class Database:
    def __init__(self, path: str | Path = "osint.db") -> None:
        self.path = str(path)
        self.conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL;")
        await self.conn.execute("PRAGMA synchronous=NORMAL;")
        await self.conn.execute("PRAGMA busy_timeout=5000;")
        await self.conn.execute("PRAGMA foreign_keys=ON;")
        await self.conn.executescript(SCHEMA)
        # Idempotent migrations for v2 canvas coordinates, pin state, and node meta
        for tbl in ("nodes", "jobs"):
            for col_def in ("x REAL", "y REAL", "pinned INTEGER NOT NULL DEFAULT 0"):
                try:
                    await self.conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col_def}")
                except aiosqlite.OperationalError:
                    pass
        try:
            await self.conn.execute("ALTER TABLE nodes ADD COLUMN meta_json TEXT")
        except aiosqlite.OperationalError:
            pass
        try:
            await self.conn.execute("ALTER TABLE cases ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        # Normalize legacy lowercase edge type and float confidence
        await self.conn.execute("UPDATE OR IGNORE edges SET edge_type = 'SAME_AVATAR' WHERE edge_type = 'same_avatar'")
        await self.conn.execute("UPDATE edges SET confidence = 'high' WHERE edge_type = 'SAME_AVATAR' AND confidence = '0.85'")
        await self.conn.commit()

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    @property
    def db(self) -> aiosqlite.Connection:
        assert self.conn is not None, "Database not connected"
        return self.conn

    async def create_case(self, name: str, scope_note: str = "", max_depth: int = 3) -> int:
        cur = await self.db.execute(
            "INSERT INTO cases(name, scope_note, max_depth, created_at) VALUES (?, ?, ?, ?)",
            (name, scope_note, max_depth, utcnow()),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def upsert_node(
        self,
        case_id: int,
        node_type: str,
        value: str,
        *,
        label: str | None = None,
        confidence: str = "medium",
        sensitivity: str = "normal",
        origin_source: str | None = None,
        evidence_url: str | None = None,
        vault_path: str | None = None,
        sha256: str | None = None,
        valid_from: str | None = None,
        valid_to: str | None = None,
        created_by_job_id: int | None = None,
        meta: dict[str, Any] | None = None,
    ) -> tuple[int, bool]:
        norm = normalize(node_type, value)
        meta_json = json.dumps(meta, ensure_ascii=False) if meta else None
        cur = await self.db.execute(
            """
            INSERT OR IGNORE INTO nodes(
                case_id, type, value, normalized_value, label, confidence, sensitivity,
                origin_source, evidence_url, vault_path, sha256, valid_from, valid_to,
                created_by_job_id, meta_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                node_type,
                value,
                norm,
                label,
                confidence,
                sensitivity,
                origin_source,
                evidence_url,
                vault_path,
                sha256,
                valid_from,
                valid_to,
                created_by_job_id,
                meta_json,
                utcnow(),
            ),
        )
        created = cur.rowcount > 0
        row = await (
            await self.db.execute(
                "SELECT id, meta_json FROM nodes WHERE case_id = ? AND type = ? AND normalized_value = ?",
                (case_id, node_type, norm),
            )
        ).fetchone()
        nid = int(row["id"])
        if not created and meta_json and not row["meta_json"]:
            await self.db.execute("UPDATE nodes SET meta_json = ? WHERE id = ?", (meta_json, nid))
        await self.db.commit()
        if node_type == "image" and meta and meta.get("phash"):
            await self.link_similar_images(case_id, nid, created_by_job_id=created_by_job_id)
        return nid, created

    async def link_similar_images(
        self,
        case_id: int,
        node_id: int,
        *,
        created_by_job_id: int | None = None,
    ) -> list[dict[str, Any]]:
        row = await (
            await self.db.execute("SELECT id, meta_json FROM nodes WHERE id = ? AND case_id = ?", (node_id, case_id))
        ).fetchone()
        if not row or not row["meta_json"]:
            return []
        meta = json.loads(row["meta_json"])
        phash = str(meta.get("phash") or "").lower().strip()
        if not phash or phash in DEFAULT_AVATAR_PHASHES:
            return []
        if "stddev" in meta and float(meta["stddev"]) < MIN_IMAGE_STDDEV:
            return []
        try:
            h1 = int(phash, 16)
        except ValueError:
            return []

        # shortcut: O(n) scan over image nodes in DB; switch to BK-tree above ~10k images
        others = await (
            await self.db.execute(
                "SELECT id, value, meta_json FROM nodes WHERE case_id = ? AND type = 'image' AND id != ? AND meta_json IS NOT NULL",
                (case_id, node_id),
            )
        ).fetchall()
        matches: list[dict[str, Any]] = []
        for other in others:
            om = json.loads(other["meta_json"])
            oph = str(om.get("phash") or "").lower().strip()
            if not oph or oph in DEFAULT_AVATAR_PHASHES:
                continue
            if "stddev" in om and float(om["stddev"]) < MIN_IMAGE_STDDEV:
                continue
            try:
                dist = (h1 ^ int(oph, 16)).bit_count()
            except ValueError:
                continue
            if dist <= MAX_PHASH_DISTANCE:
                s_id, t_id = sorted((node_id, int(other["id"])))
                edge_id, created = await self.add_edge(
                    case_id,
                    s_id,
                    t_id,
                    "SAME_AVATAR",
                    confidence=SAME_AVATAR_CONFIDENCE,
                    origin_source="local_phash",
                    created_by_job_id=created_by_job_id,
                )
                matches.append({"node_id": int(other["id"]), "distance": dist, "edge_id": edge_id, "created": created})
        return matches

    async def add_edge(
        self,
        case_id: int,
        source_id: int,
        target_id: int,
        edge_type: str,
        *,
        confidence: str = "medium",
        origin_source: str | None = None,
        vault_path: str | None = None,
        sha256: str | None = None,
        created_by_job_id: int | None = None,
    ) -> tuple[int, bool]:
        et = edge_type if edge_type in EDGE_TYPES else "MENTIONED_IN"
        cur = await self.db.execute(
            """
            INSERT OR IGNORE INTO edges(
                case_id, source_id, target_id, edge_type, confidence,
                origin_source, vault_path, sha256, created_by_job_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (case_id, source_id, target_id, et, confidence, origin_source, vault_path, sha256, created_by_job_id, utcnow()),
        )
        created = cur.rowcount > 0
        row = await (
            await self.db.execute(
                "SELECT id FROM edges WHERE source_id = ? AND target_id = ? AND edge_type = ?",
                (source_id, target_id, et),
            )
        ).fetchone()
        await self.db.commit()
        return int(row["id"]), created

    async def create_job(self, case_id: int, tool: str, normalized_value: str, node_id: int | None = None) -> int:
        cur = await self.db.execute(
            "INSERT INTO jobs(case_id, node_id, tool, normalized_value, status, created_at) VALUES (?, ?, ?, ?, 'queued', ?)",
            (case_id, node_id, tool, normalized_value, utcnow()),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def finish_job(
        self,
        job_id: int,
        status: str,
        *,
        result_status: str | None = None,
        origin_source: str | None = None,
        result_json: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        await self.db.execute(
            """
            UPDATE jobs
            SET status = ?, result_status = ?, origin_source = ?, result_json = ?, error = ?, finished_at = ?
            WHERE id = ?
            """,
            (status, result_status, origin_source, json.dumps(result_json) if result_json else None, error, utcnow(), job_id),
        )
        await self.db.commit()

    async def get_cached_job(self, tool: str, normalized_value: str, ttl_seconds: int) -> dict[str, Any] | None:
        if ttl_seconds <= 0:
            return None
        row = await (
            await self.db.execute(
                """
                SELECT result_json, finished_at FROM jobs
                WHERE tool = ? AND normalized_value = ? AND status = 'done' AND result_json IS NOT NULL
                ORDER BY id DESC LIMIT 1
                """,
                (tool, normalized_value),
            )
        ).fetchone()
        if not row or not row["finished_at"]:
            return None
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(row["finished_at"].replace("Z", "+00:00"))).total_seconds()
        if age <= ttl_seconds:
            result = json.loads(row["result_json"])
            # unknown is transient (429, timeout, challenge); do not poison cache with it
            return None if result.get("status") == "unknown" else result
        return None

    async def ingest(
        self,
        case_id: int,
        source_node_id: int,
        result: dict[str, Any],
        job_id: int,
    ) -> dict[str, Any]:
        ev = result.get("evidence") or {}
        origin = result.get("origin_source") or result.get("tool")
        conf = result.get("confidence") or "medium"
        created_nodes: list[int] = []
        created_edges: list[int] = []

        for pivot in result.get("pivots") or []:
            meta = pivot.get("meta")
            node_id, node_created = await self.upsert_node(
                case_id,
                pivot["type"],
                pivot["value"],
                confidence=conf,
                origin_source=origin,
                evidence_url=ev.get("url"),
                vault_path=ev.get("vault_path"),
                sha256=(meta or {}).get("sha256") or ev.get("sha256"),
                valid_from=ev.get("valid_from"),
                valid_to=ev.get("valid_to"),
                created_by_job_id=job_id,
                meta=meta,
            )
            if node_created:
                created_nodes.append(node_id)
            edge_id, edge_created = await self.add_edge(
                case_id,
                source_node_id,
                node_id,
                pivot.get("edge_type", "MENTIONED_IN"),
                confidence=conf,
                origin_source=origin,
                vault_path=ev.get("vault_path"),
                sha256=ev.get("sha256"),
                created_by_job_id=job_id,
            )
            if edge_created:
                created_edges.append(edge_id)

        return {"created_nodes": created_nodes, "created_edges": created_edges}

    async def rollback_job(self, job_id: int) -> dict[str, int]:
        e_cur = await self.db.execute("DELETE FROM edges WHERE created_by_job_id = ?", (job_id,))
        n_cur = await self.db.execute("DELETE FROM nodes WHERE created_by_job_id = ?", (job_id,))
        await self.db.execute("UPDATE jobs SET status = 'rolled_back' WHERE id = ?", (job_id,))
        await self.db.commit()
        return {"deleted_edges": e_cur.rowcount, "deleted_nodes": n_cur.rowcount}

    async def delete_job(self, job_id: int) -> dict[str, int]:
        res = await self.rollback_job(job_id)
        await self.db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        await self.db.commit()
        return res

    async def update_node(
        self,
        node_id: int,
        *,
        label: str | None = None,
        confidence: str | None = None,
        sensitivity: str | None = None,
        cluster_id: int | None = None,
        clear_cluster: bool = False,
    ) -> dict[str, Any] | None:
        sets: list[str] = []
        vals: list[Any] = []
        if label is not None:
            sets.append("label = ?")
            vals.append(label)
        if confidence is not None:
            sets.append("confidence = ?")
            vals.append(confidence.lower())
        if sensitivity in {"normal", "restricted"}:
            sets.append("sensitivity = ?")
            vals.append(sensitivity)
        if clear_cluster:
            sets.append("cluster_id = NULL")
        elif cluster_id is not None:
            sets.append("cluster_id = ?")
            vals.append(cluster_id)
        if sets:
            vals.append(node_id)
            await self.db.execute(f"UPDATE nodes SET {', '.join(sets)} WHERE id = ?", vals)
            await self.db.commit()
        row = await (await self.db.execute("SELECT * FROM nodes WHERE id = ?", (node_id,))).fetchone()
        return dict(row) if row else None

    async def create_cluster(self, case_id: int, name: str, color: str = "#71717A") -> dict[str, Any]:
        ts = utcnow()
        cur = await self.db.execute(
            "INSERT INTO clusters(case_id, name, color, created_at) VALUES (?, ?, ?, ?)",
            (case_id, name, color, ts),
        )
        await self.db.commit()
        return {"id": int(cur.lastrowid), "case_id": case_id, "name": name, "color": color, "created_at": ts}

    async def update_cluster(self, cluster_id: int, *, name: str | None = None, color: str | None = None) -> dict[str, Any] | None:
        sets: list[str] = []
        vals: list[Any] = []
        if name is not None:
            sets.append("name = ?")
            vals.append(name.strip())
        if color is not None:
            sets.append("color = ?")
            vals.append(color.strip())
        if sets:
            vals.append(cluster_id)
            await self.db.execute(f"UPDATE clusters SET {', '.join(sets)} WHERE id = ?", vals)
            await self.db.commit()
        row = await (await self.db.execute("SELECT * FROM clusters WHERE id = ?", (cluster_id,))).fetchone()
        return dict(row) if row else None

    async def add_comment(self, case_id: int, node_id: int, text: str) -> dict[str, Any]:
        ts = utcnow()
        cur = await self.db.execute(
            "INSERT INTO comments(case_id, node_id, text, created_at) VALUES (?, ?, ?, ?)",
            (case_id, node_id, text, ts),
        )
        await self.db.commit()
        return {"id": int(cur.lastrowid), "case_id": case_id, "node_id": node_id, "text": text, "created_at": ts}

    async def delete_edge(self, edge_id: int) -> bool:
        cur = await self.db.execute("DELETE FROM edges WHERE id = ?", (edge_id,))
        await self.db.commit()
        return cur.rowcount > 0

    async def delete_node(self, node_id: int) -> bool:
        cur = await self.db.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
        await self.db.commit()
        return cur.rowcount > 0

    async def update_node_type(self, node_id: int, new_type: str) -> dict[str, Any] | None:
        row = await (await self.db.execute("SELECT * FROM nodes WHERE id = ?", (node_id,))).fetchone()
        if not row:
            return None
        t = new_type.strip().lower()
        sens = "restricted" if t == "restricted" else row["sensitivity"]
        norm = normalize(t, row["value"])
        await self.db.execute(
            "UPDATE OR IGNORE nodes SET type = ?, normalized_value = ?, sensitivity = ? WHERE id = ?",
            (t, norm, sens, node_id),
        )
        await self.db.commit()
        updated = await (await self.db.execute("SELECT * FROM nodes WHERE id = ?", (node_id,))).fetchone()
        return dict(updated) if updated else None

    async def save_positions(self, items: list[dict[str, Any]]) -> int:
        count = 0
        for it in items:
            tbl = "jobs" if it.get("kind") == "job" else "nodes"
            await self.db.execute(
                f"UPDATE {tbl} SET x = ?, y = ?, pinned = ? WHERE id = ?",
                (float(it["x"]), float(it["y"]), 1 if it.get("pinned", True) else 0, int(it["id"])),
            )
            count += 1
        await self.db.commit()
        return count

    async def create_drawing(self, case_id: int, color: str, width: float, points_json: str) -> dict[str, Any]:
        ts = utcnow()
        cur = await self.db.execute(
            "INSERT INTO drawings(case_id, color, width, points_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (case_id, color, width, points_json, ts),
        )
        await self.db.commit()
        return {"id": int(cur.lastrowid), "case_id": case_id, "color": color, "width": width, "points_json": points_json, "created_at": ts}

    async def delete_drawing(self, drawing_id: int) -> bool:
        cur = await self.db.execute("DELETE FROM drawings WHERE id = ?", (drawing_id,))
        await self.db.commit()
        return cur.rowcount > 0

    async def list_cases(self) -> list[dict[str, Any]]:
        rows = await (await self.db.execute("SELECT * FROM cases ORDER BY pinned DESC, id DESC")).fetchall()
        return [dict(r) for r in rows]

    async def set_case_pinned(self, case_id: int, pinned: bool) -> dict[str, Any] | None:
        await self.db.execute("UPDATE cases SET pinned = ? WHERE id = ?", (1 if pinned else 0, case_id))
        await self.db.commit()
        row = await (await self.db.execute("SELECT * FROM cases WHERE id = ?", (case_id,))).fetchone()
        return dict(row) if row else None

    async def delete_case(self, case_id: int) -> bool:
        cur = await self.db.execute("DELETE FROM cases WHERE id = ?", (case_id,))
        await self.db.commit()
        return cur.rowcount > 0

    async def get_graph(self, case_id: int) -> dict[str, Any]:
        nodes = [dict(r) for r in await (await self.db.execute("SELECT * FROM nodes WHERE case_id = ? ORDER BY id", (case_id,))).fetchall()]
        edges = [dict(r) for r in await (await self.db.execute("SELECT * FROM edges WHERE case_id = ? ORDER BY id", (case_id,))).fetchall()]
        clusters = [dict(r) for r in await (await self.db.execute("SELECT * FROM clusters WHERE case_id = ? ORDER BY id", (case_id,))).fetchall()]
        comments = [dict(r) for r in await (await self.db.execute("SELECT * FROM comments WHERE case_id = ? ORDER BY id", (case_id,))).fetchall()]
        drawings = [dict(r) for r in await (await self.db.execute("SELECT * FROM drawings WHERE case_id = ? ORDER BY id", (case_id,))).fetchall()]
        return {"nodes": nodes, "edges": edges, "clusters": clusters, "comments": comments, "drawings": drawings}

    async def list_jobs(self, case_id: int) -> list[dict[str, Any]]:
        rows = await (await self.db.execute("SELECT * FROM jobs WHERE case_id = ? ORDER BY id DESC LIMIT 100", (case_id,))).fetchall()
        return [dict(r) for r in rows]

    async def search_nodes(self, case_id: int, query: str) -> list[dict[str, Any]]:
        tokens = [t.replace('"', '""') for t in query.split() if t.strip()]
        if not tokens:
            return []
        safe_q = " ".join(f'"{t}"' for t in tokens)
        rows = await (
            await self.db.execute(
                """
                SELECT n.* FROM nodes n
                JOIN nodes_fts f ON f.rowid = n.id
                WHERE n.case_id = ? AND nodes_fts MATCH ?
                LIMIT 50
                """,
                (case_id, safe_q),
            )
        ).fetchall()
        return [dict(r) for r in rows]


async def _self_check() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        await db.connect()
        cid = await db.create_case("demo")
        src, _ = await db.upsert_node(cid, "username", "@Durov")
        jid = await db.create_job(cid, "tg_web", "durov", node_id=src)
        sample = {
            "tool": "tg_web",
            "origin_source": "telegram_public_web",
            "status": "found",
            "confidence": "high",
            "evidence": {"url": "https://t.me/durov", "sha256": "abc"},
            "pivots": [{"type": "display_name", "value": "Pavel Durov", "edge_type": "REGISTERED_WITH"}],
        }
        res = await db.ingest(cid, src, sample, jid)
        await db.finish_job(jid, "done", result_status="found", origin_source="telegram_public_web", result_json=sample)
        assert len(res["created_nodes"]) == 1 and len(res["created_edges"]) == 1
        assert await db.get_cached_job("tg_web", "durov", 60) is not None
        jid2 = await db.create_job(cid, "tg_web", "durov", node_id=src)
        transient = {"tool": "tg_web", "status": "unknown", "evidence": {"http_status": 429}, "pivots": []}
        await db.finish_job(jid2, "done", result_status="unknown", result_json=transient)
        assert await db.get_cached_job("tg_web", "durov", 60) is None
        assert len(await db.search_nodes(cid, "Pavel")) == 1
        rb = await db.rollback_job(jid)
        assert rb == {"deleted_edges": 1, "deleted_nodes": 1}
        assert await db.save_positions([{"id": src, "kind": "node", "x": 120.5, "y": 40.0, "pinned": True}]) == 1
        d = await db.create_drawing(cid, "#E4E4E7", 2.0, "[[0,0],[10,10]]")
        g = await db.get_graph(cid)
        assert len(g["nodes"]) == 1 and len(g["edges"]) == 0 and g["nodes"][0]["pinned"] == 1 and len(g["drawings"]) == 1
        assert await db.delete_drawing(d["id"]) is True
        u = await db.update_node_type(src, "restricted")
        assert u["sensitivity"] == "restricted"
        await db.close()
        print("db ok")


if __name__ == "__main__":
    asyncio.run(_self_check())
