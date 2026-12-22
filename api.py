"""FastAPI backend for osint-whiteboard (P0)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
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


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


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
