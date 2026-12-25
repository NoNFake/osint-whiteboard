"""FastAPI backend for osint-whiteboard (P0)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from core.db import Database
from core.ioc import extract_iocs
from core.norm import generate_handle_variants, generate_name_variants, generate_username_patterns
from core.runner import ToolRunner
from core.sse import EventBus
from core.username_scan import stream_username_scan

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

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1", "testserver"}


def _debug_enabled() -> bool:
    return os.getenv("OSINT_DEBUG", "").lower() in {"1", "true", "yes"}


def _extract_host(raw_host: str) -> str:
    host = raw_host.strip().lower()
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    return host.split(":", 1)[0]


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    host = _extract_host(request.headers.get("host", ""))
    if host and host not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Invalid Host header"}, status_code=400)
    token = os.getenv("OSINT_TOKEN", "").strip()
    if token and request.url.path.startswith("/api/"):
        auth = request.headers.get("authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        provided = bearer or request.query_params.get("token", "")
        if not hmac.compare_digest(provided, token):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


class CaseIn(BaseModel):
    name: str
    scope_note: str = ""
    max_depth: int = 3


class CasePatch(BaseModel):
    pinned: bool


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
    sensitivity: str | None = None
    cluster_id: int | None = None
    clear_cluster: bool = False


class ClusterIn(BaseModel):
    name: str
    color: str = "#71717A"


class ClusterPatch(BaseModel):
    name: str | None = None
    color: str | None = None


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


class ImagePasteIn(BaseModel):
    image_b64: str
    label: str | None = None
    x: float | None = None
    y: float | None = None


@app.get("/")
async def index() -> FileResponse:
    p = Path("index.html")
    if not p.exists():
        raise HTTPException(status_code=404, detail="index.html not built yet")
    return FileResponse(p)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
async def get_config() -> dict[str, bool]:
    return {"debug": _debug_enabled()}


@app.post("/api/perf/log")
async def log_perf(payload: dict[str, Any]) -> dict[str, bool]:
    if not _debug_enabled():
        return {"ok": False}
    with open("perf.log", "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return {"ok": True}


@app.get("/api/perf/log")
async def read_perf_log(limit: int = 50) -> list[dict[str, Any]]:
    if not _debug_enabled():
        return []
    p = Path("perf.log")
    if not p.exists():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()[-max(1, min(limit, 500)):]
    return [json.loads(ln) for ln in lines if ln.strip()]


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
        "handle_variants": generate_handle_variants(value),
    }


@app.post("/api/cases")
async def create_case(body: CaseIn) -> dict[str, Any]:
    cid = await db.create_case(body.name, body.scope_note, body.max_depth)
    return {"id": cid, "name": body.name, "pinned": 0}


@app.patch("/api/cases/{case_id}")
async def patch_case(case_id: int, body: CasePatch) -> dict[str, Any]:
    c = await db.set_case_pinned(case_id, body.pinned)
    if not c:
        raise HTTPException(status_code=404, detail="Case not found")
    return c


@app.delete("/api/cases/{case_id}")
async def delete_case(case_id: int) -> dict[str, bool]:
    deleted = await db.delete_case(case_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Case not found")
    return {"deleted": True}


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


@app.get("/api/scan/username/stream")
async def scan_username_stream(case_id: int, node_id: int, username: str, structured_only: bool = False) -> StreamingResponse:
    async def gen():
        async for ev in stream_username_scan(db, case_id, node_id, username, runner.vault_dir, structured_only=structured_only):
            yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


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
        sensitivity=body.sensitivity,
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


@app.patch("/api/clusters/{cluster_id}")
async def patch_cluster(cluster_id: int, body: ClusterPatch) -> dict[str, Any]:
    cluster = await db.update_cluster(cluster_id, name=body.name, color=body.color)
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")
    bus.publish({"type": "cluster", "case_id": cluster["case_id"], "cluster_id": cluster_id})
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


@app.get("/api/snapshots/{filename}")
async def read_snapshot(filename: str) -> FileResponse:
    if not re.fullmatch(r"[a-f0-9]{64}\.(png|jpg|jpeg|webp|gif|bin)", filename):
        raise HTTPException(status_code=400, detail="Invalid snapshot filename")
    path = Path("snapshots") / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(path)


@app.post("/api/cases/{case_id}/image/paste")
async def paste_image(case_id: int, body: ImagePasteIn) -> dict[str, Any]:
    raw_in = body.image_b64.strip()
    ext = "png"
    m = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", raw_in, re.DOTALL | re.IGNORECASE)
    if m:
        ext = "jpg" if m.group(1).lower() == "jpeg" else m.group(1).lower()
        b64 = m.group(2)
    else:
        b64 = raw_in
    try:
        data = base64.b64decode(b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 image") from exc
    if not data or len(data) > 15_000_000:
        raise HTTPException(status_code=400, detail="Image empty or exceeds 15MB")
    snap_dir = Path("snapshots")
    snap_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    fname = f"{digest}.{ext}"
    fpath = snap_dir / fname
    if not fpath.exists():
        fpath.write_bytes(data)
    rel = f"snapshots/{fname}"
    node_id, created = await db.upsert_node(
        case_id,
        "image",
        rel,
        label=body.label or f"Screenshot {digest[:8]}",
        origin_source="clipboard",
        sha256=digest,
        meta={"local_path": rel, "sha256": digest, "bytes": len(data)},
    )
    if body.x is not None and body.y is not None:
        await db.save_positions([{"id": node_id, "kind": "node", "x": body.x, "y": body.y, "pinned": True}])
    bus.publish({"type": "node", "case_id": case_id, "node_id": node_id, "created": created})
    return {"id": node_id, "created": created, "filename": fname, "sha256": digest}


@app.post("/api/nodes/{node_id}/image/similar")
async def image_find_similar(node_id: int) -> dict[str, Any]:
    row = await (await db.db.execute("SELECT case_id FROM nodes WHERE id = ?", (node_id,))).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Node not found")
    matches = await db.link_similar_images(int(row["case_id"]), node_id)
    bus.publish({"type": "image_similar", "node_id": node_id, "count": len(matches)})
    return {"matches": matches}


@app.post("/api/nodes/{node_id}/image/reverse")
async def image_reverse_links(node_id: int) -> dict[str, Any]:
    row = await (await db.db.execute("SELECT meta_json, evidence_url FROM nodes WHERE id = ?", (node_id,))).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Node not found")
    meta = json.loads(row["meta_json"]) if row["meta_json"] else {}
    src = meta.get("source_url") or row["evidence_url"] or ""
    q = quote(src, safe="") if src.startswith(("http://", "https://")) else ""
    links = [
        {"name": "Yandex Images", "url": f"https://yandex.com/images/search?rpt=imageview&url={q}" if q else "https://yandex.com/images/"},
        {"name": "Google Lens", "url": f"https://lens.google.com/uploadbyurl?url={q}" if q else "https://lens.google.com/"},
        {"name": "TinEye", "url": f"https://tineye.com/search?url={q}" if q else "https://tineye.com/"},
    ]
    return {"source_url": src, "links": links}


@app.post("/api/nodes/{node_id}/image/meta-ocr")
async def image_meta_ocr(node_id: int) -> dict[str, Any]:
    row = await (await db.db.execute("SELECT case_id, value, meta_json FROM nodes WHERE id = ?", (node_id,))).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Node not found")
    cid = int(row["case_id"])
    meta = json.loads(row["meta_json"]) if row["meta_json"] else {}
    snap_root = Path("snapshots").resolve()
    local_path = Path(meta.get("local_path") or row["value"]).resolve()
    if not local_path.is_relative_to(snap_root):
        raise HTTPException(status_code=400, detail="File outside snapshots directory")
    if not local_path.exists():
        raise HTTPException(status_code=404, detail=f"Local file not found: {local_path}")

    created_pivots: list[dict[str, Any]] = []
    exif_out: dict[str, Any] = {}
    exif_raw: dict[str, str] = {}
    if shutil.which("exiftool"):
        proc = subprocess.run(["exiftool", "-j", "-n", str(local_path)], capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            data = (json.loads(proc.stdout) or [{}])[0]
            for k, v in data.items():
                if k in {"SourceFile", "Directory", "ExifToolVersion", "FilePermissions"} or v in (None, ""):
                    continue
                exif_raw[k] = str(v)[:200]
            if "GPSLatitude" in data and "GPSLongitude" in data:
                val = f"{data['GPSLatitude']},{data['GPSLongitude']}"
                nid, _ = await db.upsert_node(cid, "location", val, origin_source="exiftool")
                await db.add_edge(cid, node_id, nid, "MENTIONED_IN", origin_source="exiftool")
                created_pivots.append({"type": "location", "value": val, "node_id": nid})
                exif_out["gps"] = val
            for key in ("Make", "Model", "Software", "CreatorTool"):
                if data.get(key):
                    val = str(data[key]).strip()
                    nid, _ = await db.upsert_node(cid, "note", f"{key}: {val}", origin_source="exiftool")
                    await db.add_edge(cid, node_id, nid, "MENTIONED_IN", origin_source="exiftool")
                    created_pivots.append({"type": "note", "value": f"{key}: {val}", "node_id": nid})
                    exif_out[key] = val

    ocr_text = ""
    if shutil.which("tesseract"):
        proc = subprocess.run(["tesseract", str(local_path), "stdout", "--psm", "3"], capture_output=True, text=True, timeout=25)
        if proc.returncode == 0:
            ocr_text = proc.stdout.strip()
            if ocr_text:
                nid, _ = await db.upsert_node(cid, "note", f"OCR: {ocr_text[:240]}", origin_source="tesseract")
                await db.add_edge(cid, node_id, nid, "MENTIONED_IN", origin_source="tesseract")
                created_pivots.append({"type": "note", "value": f"OCR: {ocr_text[:240]}", "node_id": nid})

    bus.publish({"type": "image_meta_ocr", "node_id": node_id, "count": len(created_pivots)})
    return {
        "exiftool_available": bool(shutil.which("exiftool")),
        "tesseract_available": bool(shutil.which("tesseract")),
        "exif": exif_out,
        "exif_raw": exif_raw,
        "ocr_text": ocr_text[:2000],
        "pivots": created_pivots,
    }


@app.get("/api/vault/{sha256}")
async def read_vault(sha256: str, raw: bool = False):
    if not re.fullmatch(r"[a-f0-9]{64}", sha256):
        raise HTTPException(status_code=400, detail="Invalid sha256")
    path = runner.vault_dir / f"{sha256}.bin"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact not found")
    if raw:
        return FileResponse(path, media_type="application/octet-stream", filename=f"{sha256}.bin")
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
    report_md = "\n".join(lines) + "\n"

    if format == "zip":
        vault_root = runner.vault_dir.resolve()
        snap_root = Path("snapshots").resolve()
        buf = io.BytesIO()
        manifest_lines: list[str] = []
        included: set[str] = set()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("report.md", report_md)
            manifest_lines.append(f"{hashlib.sha256(report_md.encode('utf-8')).hexdigest()}  report.md")
            for n in nodes:
                candidates: list[str] = []
                if n.get("vault_path"):
                    candidates.append(str(n["vault_path"]))
                if n.get("meta_json"):
                    try:
                        lp = json.loads(n["meta_json"]).get("local_path")
                        if lp:
                            candidates.append(str(lp))
                    except (ValueError, TypeError):
                        pass
                for raw_p in candidates:
                    fp = Path(raw_p).resolve()
                    if not fp.is_file():
                        continue
                    if not (fp.is_relative_to(vault_root) or fp.is_relative_to(snap_root)):
                        continue
                    arc = f"evidence/{fp.name}"
                    if arc in included:
                        continue
                    data = fp.read_bytes()
                    zf.writestr(arc, data)
                    manifest_lines.append(f"{hashlib.sha256(data).hexdigest()}  {arc}")
                    included.add(arc)
            zf.writestr("manifest.sha256", "\n".join(manifest_lines) + "\n")
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="case-{case_id}-report.zip"'},
        )

    return PlainTextResponse(report_md, media_type="text/markdown; charset=utf-8")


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
