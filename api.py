"""FastAPI backend for osint-whiteboard (P0)."""

from __future__ import annotations

import hashlib
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from core.db import Database
from core.ioc import extract_iocs
from core.norm import generate_name_variants, generate_username_patterns
from core.runner import ToolRunner
from core.sse import EventBus

db = Database(os.getenv("OSINT_DB", "osint.db"))
bus = EventBus()
runner = ToolRunner(db, bus, tools_dir=os.getenv("OSINT_TOOLS_DIR", "tools"), vault_dir=os.getenv("OSINT_VAULT_DIR", "vault"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    await db.connect()
    try:
        yield
    finally:
        bus.shutdown()
        await db.close()


app = FastAPI(title="osint-whiteboard", lifespan=lifespan)


class CaseIn(BaseModel):
    name: str
    scope_note: str = ""
    max_depth: int = 3


class NodeIn(BaseModel):
    type: str
    value: str
    label: str | None = None
    confidence: str = "medium"


class ImportIn(BaseModel):
    text: str
    commit: bool = False


class JobIn(BaseModel):
    node_id: int
    tool: str
    type: str
    value: str


class NodePatch(BaseModel):
    label: str | None = None
    confidence: str | None = None
    cluster_id: int | None = None
    clear_cluster: bool = False


class ClusterIn(BaseModel):
    name: str
    color: str = "#71717A"


class CommentIn(BaseModel):
    case_id: int
    text: str


class MergeIn(BaseModel):
    source_id: int
    target_id: int


class EdgeIn(BaseModel):
    source_id: int
    target_id: int
    edge_type: str = "MENTIONED_IN"


class ClipIn(BaseModel):
    case_id: int
    url: str
    title: str = ""
    html: str = ""
    text: str = ""
    commit: bool = False


class PositionItem(BaseModel):
    id: int
    kind: str = "node"
    x: float
    y: float
    pinned: bool = True


class PositionsIn(BaseModel):
    items: list[PositionItem]


class NodeTypeIn(BaseModel):
    type: str


class DrawingIn(BaseModel):
    case_id: int
    color: str = "#E4E4E7"
    width: float = 2.0
    points_json: str


@app.get("/")
async def index() -> FileResponse:
    p = Path("index.html")
    if not p.exists():
        raise HTTPException(status_code=404, detail="index.html not built yet")
    return FileResponse(p)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/cases")
async def list_cases() -> list[dict[str, Any]]:
    return await db.list_cases()


@app.get("/api/tools")
async def list_tools() -> list[dict[str, Any]]:
    return runner.list_tools()


@app.get("/api/name-variants")
async def name_variants(value: str) -> dict[str, list[str]]:
    return {
        "variants": generate_name_variants(value),
        "username_patterns": generate_username_patterns(value),
    }


@app.post("/api/cases")
async def create_case(body: CaseIn) -> dict[str, Any]:
    cid = await db.create_case(body.name, body.scope_note, body.max_depth)
    return {"id": cid, "name": body.name}


@app.get("/api/cases/{case_id}/graph")
async def get_graph(case_id: int) -> dict[str, Any]:
    return await db.get_graph(case_id)


@app.get("/api/cases/{case_id}/search")
async def search_nodes(case_id: int, q: str) -> list[dict[str, Any]]:
    return await db.search_nodes(case_id, q)


@app.post("/api/cases/{case_id}/nodes")
async def add_node(case_id: int, body: NodeIn) -> dict[str, Any]:
    node_id, created = await db.upsert_node(
        case_id,
        body.type,
        body.value,
        label=body.label,
        confidence=body.confidence,
    )
    bus.publish({"type": "node", "case_id": case_id, "node_id": node_id, "created": created})
    return {"id": node_id, "created": created}


@app.post("/api/cases/{case_id}/import/ioc")
async def import_iocs(case_id: int, body: ImportIn) -> dict[str, Any]:
    items = extract_iocs(body.text)
    if body.commit:
        for item in items:
            node_id, created = await db.upsert_node(case_id, item["type"], item["raw"], origin_source="bulk_ioc")
            item["node_id"] = node_id
            item["created"] = created
        bus.publish({"type": "import", "case_id": case_id, "count": len(items)})
    return {"items": items}


@app.post("/api/cases/{case_id}/jobs")
async def run_job(case_id: int, body: JobIn) -> dict[str, Any]:
    try:
        return await runner.run_tool(case_id, body.node_id, body.tool, body.type, body.value)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/cases/{case_id}/jobs")
async def list_jobs(case_id: int) -> list[dict[str, Any]]:
    return await db.list_jobs(case_id)


@app.post("/api/jobs/{job_id}/rollback")
async def rollback_job(job_id: int) -> dict[str, int]:
    res = await db.rollback_job(job_id)
    bus.publish({"type": "rollback", "job_id": job_id, **res})
    return res


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: int) -> dict[str, int]:
    res = await db.delete_job(job_id)
    bus.publish({"type": "job_delete", "job_id": job_id, **res})
    return res


@app.get("/api/events")
async def events() -> StreamingResponse:
    return StreamingResponse(bus.stream(), media_type="text/event-stream")


@app.patch("/api/nodes/positions")
async def save_positions(body: PositionsIn) -> dict[str, int]:
    count = await db.save_positions([it.model_dump() for it in body.items])
    return {"updated": count}


@app.patch("/api/nodes/{node_id}/type")
async def patch_node_type(node_id: int, body: NodeTypeIn) -> dict[str, Any]:
    node = await db.update_node_type(node_id, body.type)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    bus.publish({"type": "node_update", "node_id": node_id})
    return node


@app.delete("/api/nodes/{node_id}")
async def delete_node(node_id: int) -> dict[str, bool]:
    deleted = await db.delete_node(node_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Node not found")
    bus.publish({"type": "node_delete", "node_id": node_id})
    return {"deleted": True}


@app.post("/api/drawings")
async def create_drawing(body: DrawingIn) -> dict[str, Any]:
    d = await db.create_drawing(body.case_id, body.color, body.width, body.points_json)
    bus.publish({"type": "drawing", "case_id": body.case_id, "drawing_id": d["id"]})
    return d


@app.delete("/api/drawings/{drawing_id}")
async def delete_drawing(drawing_id: int) -> dict[str, bool]:
    deleted = await db.delete_drawing(drawing_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Drawing not found")
    bus.publish({"type": "drawing_delete", "drawing_id": drawing_id})
    return {"deleted": True}


@app.patch("/api/nodes/{node_id}")
async def patch_node(node_id: int, body: NodePatch) -> dict[str, Any]:
    node = await db.update_node(
        node_id,
        label=body.label,
        confidence=body.confidence,
        cluster_id=body.cluster_id,
        clear_cluster=body.clear_cluster,
    )
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    bus.publish({"type": "node_update", "node_id": node_id})
    return node


@app.post("/api/cases/{case_id}/clusters")
async def create_cluster(case_id: int, body: ClusterIn) -> dict[str, Any]:
    cluster = await db.create_cluster(case_id, body.name, body.color)
    bus.publish({"type": "cluster", "case_id": case_id, "cluster_id": cluster["id"]})
    return cluster


@app.post("/api/nodes/{node_id}/comments")
async def add_comment(node_id: int, body: CommentIn) -> dict[str, Any]:
    comment = await db.add_comment(body.case_id, node_id, body.text)
    bus.publish({"type": "comment", "case_id": body.case_id, "node_id": node_id})
    return comment


@app.post("/api/cases/{case_id}/merge")
async def merge_nodes(case_id: int, body: MergeIn) -> dict[str, Any]:
    if body.source_id == body.target_id:
        raise HTTPException(status_code=400, detail="Cannot merge node with itself")
    edge_id, created = await db.add_edge(case_id, body.source_id, body.target_id, "SAME_AS", confidence="high", origin_source="manual")
    bus.publish({"type": "merge", "case_id": case_id, "edge_id": edge_id})
    return {"edge_id": edge_id, "created": created}


@app.post("/api/cases/{case_id}/edges")
async def create_edge(case_id: int, body: EdgeIn) -> dict[str, Any]:
    edge_id, created = await db.add_edge(case_id, body.source_id, body.target_id, body.edge_type, origin_source="manual")
    bus.publish({"type": "edge", "case_id": case_id, "edge_id": edge_id})
    return {"edge_id": edge_id, "created": created}


@app.delete("/api/edges/{edge_id}")
async def delete_edge(edge_id: int) -> dict[str, bool]:
    deleted = await db.delete_edge(edge_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Edge not found")
    bus.publish({"type": "edge_delete", "edge_id": edge_id})
    return {"deleted": True}


@app.get("/api/vault/{sha256}")
async def read_vault(sha256: str) -> PlainTextResponse:
    if not re.fullmatch(r"[a-f0-9]{64}", sha256):
        raise HTTPException(status_code=400, detail="Invalid sha256")
    path = runner.vault_dir / f"{sha256}.bin"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact not found")
    data = path.read_bytes()[:200_000]
    return PlainTextResponse(data.decode("utf-8", errors="replace"))


@app.get("/api/cases/{case_id}/export")
async def export_case(case_id: int, format: str = "md"):
    graph = await db.get_graph(case_id)
    restricted_ids = {n["id"] for n in graph["nodes"] if n.get("sensitivity") == "restricted"}
    nodes = [n for n in graph["nodes"] if n["id"] not in restricted_ids]
    edges = [e for e in graph["edges"] if e["source_id"] not in restricted_ids and e["target_id"] not in restricted_ids]
    comments = [c for c in graph["comments"] if c["node_id"] not in restricted_ids]

    if format == "json":
        return {"case_id": case_id, "nodes": nodes, "edges": edges, "clusters": graph["clusters"], "comments": comments}

    node_map = {n["id"]: n for n in nodes}
    lines = [f"# Case #{case_id} OSINT Report", "", f"Nodes: {len(nodes)} | Edges: {len(edges)} (restricted stripped: {len(restricted_ids)})", "", "## Entities"]
    for n in nodes:
        conf = (n.get("confidence") or "medium").upper()
        sha = n.get("sha256") or "-"
        src = n.get("origin_source") or "-"
        lines.append(f"- **[{n['type']}]** `{n.get('label') or n['value']}` — confidence: `{conf}`, source: `{src}`, sha256: `{sha}`")
    lines.extend(["", "## Relations"])
    for e in edges:
        s = node_map.get(e["source_id"], {}).get("value", e["source_id"])
        t = node_map.get(e["target_id"], {}).get("value", e["target_id"])
        lines.append(f"- `{s}` —**{e['edge_type']}**→ `{t}` (`{(e.get('confidence') or 'medium').upper()}`)")
    if comments:
        lines.extend(["", "## Analyst Comments"])
        for c in comments:
            target = node_map.get(c["node_id"], {}).get("value", c["node_id"])
            lines.append(f"- `{target}`: {c['text']}")
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/markdown; charset=utf-8")


@app.post("/api/clip")
async def clip_page(body: ClipIn) -> dict[str, Any]:
    raw = (body.html or body.text or body.url).encode("utf-8", errors="replace")
    runner.vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    vpath = runner.vault_dir / f"{digest}.bin"
    vpath.write_bytes(raw)

    iocs = extract_iocs(f"{body.url}\n{body.title}\n{body.text or body.html}")
    page_node_id = None
    if body.commit:
        page_node_id, _ = await db.upsert_node(
            body.case_id,
            "url",
            body.url,
            label=body.title or body.url,
            origin_source="clipper",
            evidence_url=body.url,
            vault_path=str(vpath),
            sha256=digest,
        )
        for item in iocs:
            nid, _ = await db.upsert_node(
                body.case_id,
                item["type"],
                item["raw"],
                origin_source="clipper",
                evidence_url=body.url,
                vault_path=str(vpath),
                sha256=digest,
            )
            item["node_id"] = nid
            await db.add_edge(body.case_id, nid, page_node_id, "MENTIONED_IN", origin_source="clipper", vault_path=str(vpath), sha256=digest)
        bus.publish({"type": "clip", "case_id": body.case_id, "node_id": page_node_id, "count": len(iocs)})
    return {"sha256": digest, "vault_path": str(vpath), "page_node_id": page_node_id, "iocs": iocs}
