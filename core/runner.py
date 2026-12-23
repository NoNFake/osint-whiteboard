"""Plugin-per-folder tool runner: manifests, cache TTL, semaphores, proxy rotation, timeouts."""

from __future__ import annotations

import asyncio
import itertools
import json
import os
from pathlib import Path
from typing import Any

from core.db import Database
from core.norm import normalize
from core.sse import EventBus


class ToolRunner:
    def __init__(
        self,
        db: Database,
        bus: EventBus,
        tools_dir: str | Path = "tools",
        vault_dir: str | Path = "vault",
        max_parallel: int = 4,
        max_serial: int = 1,
        default_timeout: int = 60,
    ) -> None:
        self.db = db
        self.bus = bus
        self.tools_dir = Path(tools_dir)
        self.vault_dir = Path(vault_dir)
        self._parallel = asyncio.Semaphore(max_parallel)
        self._serial = asyncio.Semaphore(max_serial)
        self._timeout = default_timeout
        pool = [p.strip() for p in os.getenv("PROXY_POOL", "").split(",") if p.strip()]
        self._proxies = itertools.cycle(pool) if pool else None

    def list_tools(self) -> list[dict[str, Any]]:
        if not self.tools_dir.exists():
            return []
        items: list[dict[str, Any]] = []
        for manifest_path in sorted(self.tools_dir.glob("*/manifest.json")):
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            data.setdefault("name", manifest_path.parent.name)
            env_key = data.get("env_key", "")
            data["configured"] = data.get("mode") != "byok" or bool(env_key and os.getenv(env_key))
            items.append(data)
        return items

    def get_manifest(self, tool: str) -> dict[str, Any]:
        # ponytail: direct path lookup; restrict tool name to prevent traversal
        if "/" in tool or "\\" in tool or ".." in tool:
            raise ValueError(f"Invalid tool name: {tool}")
        manifest_path = self.tools_dir / tool / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Tool manifest not found: {tool}")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data.setdefault("name", tool)
        return data

    def _next_proxy(self) -> str | None:
        return next(self._proxies) if self._proxies else None

    async def run_tool(
        self,
        case_id: int,
        node_id: int,
        tool: str,
        node_type: str,
        value: str,
    ) -> dict[str, Any]:
        manifest = self.get_manifest(tool)
        norm = normalize(node_type, value)
        ttl = int(manifest.get("cache_ttl", 0))
        job_id = await self.db.create_job(case_id, tool, norm, node_id=node_id)

        if manifest.get("mode") == "byok":
            env_key = manifest.get("env_key")
            if env_key and not os.getenv(env_key):
                err = f"Missing BYOK env var: {env_key}"
                await self.db.finish_job(job_id, "error", result_status="unknown", error=err)
                self.bus.publish({"type": "job", "job_id": job_id, "status": "error", "error": err})
                return {"job_id": job_id, "status": "error", "error": err}

        cached = await self.db.get_cached_job(tool, norm, ttl)
        if cached is not None:
            ingested = await self.db.ingest(case_id, node_id, cached, job_id)
            await self.db.finish_job(
                job_id,
                "done",
                result_status=cached.get("status", "unknown"),
                origin_source=cached.get("origin_source", tool),
                result_json=cached,
            )
            event = {"type": "job", "job_id": job_id, "tool": tool, "status": "done", "cached": True, **ingested}
            self.bus.publish(event)
            return {**event, "result": cached}

        sem = self._serial if manifest.get("execution") == "serial" else self._parallel
        timeout = int(manifest.get("timeout", self._timeout))
        script = self.tools_dir / tool / "run.py"
        # Expand canonical tg:/vk: aliases back to real URLs so HTTP/archive tools can fetch them
        cli_target = norm
        if norm.startswith("tg:"):
            cli_target = f"https://t.me/{norm[3:]}"
        elif norm.startswith("vk:"):
            slug = norm[3:]
            cli_target = f"https://vk.com/id{slug}" if slug.isdigit() else f"https://vk.com/{slug}"
        env = os.environ.copy()
        if proxy := self._next_proxy():
            env["OSINT_PROXY"] = proxy
        self.vault_dir.mkdir(parents=True, exist_ok=True)

        async with sem:
            proc = await asyncio.create_subprocess_exec(
                "uv",
                "run",
                str(script),
                cli_target,
                "--vault-dir",
                str(self.vault_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except TimeoutError:
                proc.kill()
                await proc.wait()
                err = f"Timeout after {timeout}s"
                await self.db.finish_job(job_id, "error", result_status="unknown", error=err)
                self.bus.publish({"type": "job", "job_id": job_id, "tool": tool, "status": "error", "error": err})
                return {"job_id": job_id, "status": "error", "error": err}

        if proc.returncode != 0:
            err = stderr.decode("utf-8", errors="replace").strip() or f"Exit {proc.returncode}"
            await self.db.finish_job(job_id, "error", result_status="unknown", error=err)
            self.bus.publish({"type": "job", "job_id": job_id, "tool": tool, "status": "error", "error": err})
            return {"job_id": job_id, "status": "error", "error": err}

        try:
            result = json.loads(stdout.decode("utf-8"))
        except json.JSONDecodeError as exc:
            err = f"Invalid tool JSON: {exc}"
            await self.db.finish_job(job_id, "error", result_status="unknown", error=err)
            self.bus.publish({"type": "job", "job_id": job_id, "tool": tool, "status": "error", "error": err})
            return {"job_id": job_id, "status": "error", "error": err}

        ingested = await self.db.ingest(case_id, node_id, result, job_id)
        await self.db.finish_job(
            job_id,
            "done",
            result_status=result.get("status", "unknown"),
            origin_source=result.get("origin_source", tool),
            result_json=result,
        )
        event = {"type": "job", "job_id": job_id, "tool": tool, "status": "done", "cached": False, **ingested}
        self.bus.publish(event)
        return {**event, "result": result}
