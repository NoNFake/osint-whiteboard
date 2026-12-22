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


class ClipIn(BaseModel):
    case_id: int
    url: str
    title: str = ""
    html: str = ""
    text: str = ""
    commit: bool = False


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


@app.get("/api/events")
async def events() -> StreamingResponse:
    return StreamingResponse(bus.stream(), media_type="text/event-stream")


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
