#!/usr/bin/env python3
"""Phase 5 Interactive Judge Web UI (Starlette + Uvicorn + Nordic Plum).

Single-command launch (`python3 scripts/tag_demo_app.py`) serving the
Graph-First Story Workbench (`demo/static/`) over live Relate v1.6.0 `.rl` stores:
- Tab 1: Agent Selection (Interactive Relate dependency graph + Flat-vs-Graph diff)
- Tab 2: Code-Mode Executor (Focused DAG-to-Python compiler + typed bindings)
- Tab 3: Tool Author Insights (Live Q6 bottlenecks, hot chains, and uncalled tools)
- Tab 4: Eval Scorecard (Verified N=300 benchmark results + honest caveats)
- Global Drawer: Live Relate v1.6.0 parameterized Cypher trace + Ontology 1.2.0 map
"""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import anyio
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

_SCRIPTS_DIR = Path(__file__).resolve().parent
_STATIC_DIR = _SCRIPTS_DIR.parent / "demo" / "static"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from tag_common import STORES_DIR
from tag_planner import (
    DEMO_SCENARIOS_PATH,
    SUPPORTED_DATASETS,
    QueryEmbedder,
    RelateStorePool,
    TagPlanner,
)

logger = logging.getLogger("tag_demo_app")

_WARMUP_PRESETS: tuple[tuple[str, str], ...] = (
    ("looptool_23k", "looptool-bridge-instagram"),
    ("graphsyn", "graphsyn-bridge-football"),
)


def _static_response(filename: str, media_type: str) -> Response:
    """Read and return a static frontend asset with no-store caching."""
    path = _STATIC_DIR / filename
    if not path.is_file():
        return JSONResponse({"error": f"Static asset not found: {filename}"}, status_code=404)
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


def _warmup_queries(planner: TagPlanner, embedder: QueryEmbedder) -> None:
    """Run lightweight warmup queries so frame-1 reports warm Relate latencies."""
    available = {(sc["dataset"], sc["id"]) for sc in embedder.list_scenarios()}
    for ds, preset_id in _WARMUP_PRESETS:
        if (ds, preset_id) not in available:
            continue
        try:
            planner.plan_tools(
                query=preset_id,
                dataset=ds,
                k=10,
                mode="hybrid",
                include_baselines=True,
            )
        except Exception as exc:
            logger.warning("Startup warmup failed for %s/%s: %s", ds, preset_id, exc)


def create_app(
    stores_dir: Path = STORES_DIR,
    scenarios_path: Path = DEMO_SCENARIOS_PATH,
    prewarm: bool = True,
) -> tuple[Starlette, TagPlanner]:
    """Create the Starlette Web UI + JSON API app backed by live Relate stores."""
    pool = RelateStorePool(stores_dir=stores_dir)
    embedder = QueryEmbedder(scenarios_path=scenarios_path)
    planner = TagPlanner(pool=pool, embedder=embedder)

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        if prewarm:
            await anyio.to_thread.run_sync(pool.prewarm)
            await anyio.to_thread.run_sync(_warmup_queries, planner, embedder)
        try:
            yield
        finally:
            planner.close()

    async def index(_request: Request) -> Response:
        resp = _static_response("index.html", "text/html; charset=utf-8")
        if isinstance(resp, JSONResponse):
            return resp
        return HTMLResponse(
            resp.body.decode("utf-8"),
            headers={"Cache-Control": "no-store"},
        )

    async def static_css(_request: Request) -> Response:
        return _static_response("styles.css", "text/css; charset=utf-8")

    async def static_js(_request: Request) -> Response:
        return _static_response("app.js", "application/javascript; charset=utf-8")

    async def api_health(_request: Request) -> JSONResponse:
        def _build_health() -> dict[str, Any]:
            st = pool.status(planner.tok_counter)
            st["embedder"] = embedder.status()
            return st

        data = await anyio.to_thread.run_sync(_build_health)
        return JSONResponse(data)

    async def api_scenarios(request: Request) -> JSONResponse:
        dataset = request.query_params.get("dataset")
        return JSONResponse({"scenarios": embedder.list_scenarios(dataset)})

    async def api_plan(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            query = str(body.get("query") or "")
            dataset = str(body.get("dataset") or "graphsyn")
            k = int(body.get("k") or 10)
            mode = str(body.get("mode") or "hybrid")
            include_baselines = bool(body.get("include_baselines", True))
            force_fallback = bool(body.get("force_fallback", False))
            if not query.strip():
                return JSONResponse({"error": "Missing non-empty 'query'"}, status_code=400)
            res = await anyio.to_thread.run_sync(
                lambda: planner.plan_tools(
                    query=query,
                    dataset=dataset,
                    k=k,
                    mode=mode,
                    include_baselines=include_baselines,
                    force_fallback=force_fallback,
                )
            )
            return JSONResponse(res)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

    async def api_codemode(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            target = body.get("query_or_tool_ids")
            if not target:
                return JSONResponse({"error": "Missing 'query_or_tool_ids'"}, status_code=400)
            dataset = str(body.get("dataset") or "graphsyn")
            k = int(body.get("k") or 10)
            mode = str(body.get("mode") or "hybrid")
            force_fallback = bool(body.get("force_fallback", False))
            res = await anyio.to_thread.run_sync(
                lambda: planner.compile_codemode_skeleton(
                    query_or_tool_ids=target,
                    dataset=dataset,
                    k=k,
                    mode=mode,
                    force_fallback=force_fallback,
                )
            )
            return JSONResponse(res)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

    async def api_audit(request: Request) -> JSONResponse:
        try:
            dataset = request.query_params.get("dataset", "graphsyn")
            if dataset not in SUPPORTED_DATASETS:
                return JSONResponse({"error": f"Unknown dataset '{dataset}'"}, status_code=400)
            limit = int(request.query_params.get("limit", "15"))
            res = await anyio.to_thread.run_sync(
                lambda: planner.audit_tool_graph(dataset=dataset, limit=limit)
            )
            return JSONResponse(res)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

    routes = [
        Route("/", index, methods=["GET"]),
        Route("/static/styles.css", static_css, methods=["GET"]),
        Route("/static/app.js", static_js, methods=["GET"]),
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/scenarios", api_scenarios, methods=["GET"]),
        Route("/api/plan", api_plan, methods=["POST"]),
        Route("/api/codemode", api_codemode, methods=["POST"]),
        Route("/api/audit", api_audit, methods=["GET"]),
    ]
    app = Starlette(routes=routes, lifespan=lifespan)
    return app, planner


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--stores-dir", type=Path, default=STORES_DIR)
    parser.add_argument("--scenarios-path", type=Path, default=DEMO_SCENARIOS_PATH)
    parser.add_argument("--no-prewarm", action="store_true")
    args = parser.parse_args()

    app, planner = create_app(
        stores_dir=args.stores_dir,
        scenarios_path=args.scenarios_path,
        prewarm=not args.no_prewarm,
    )
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    finally:
        planner.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
