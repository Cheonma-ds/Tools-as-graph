#!/usr/bin/env python3
"""Phase 5 TAG MCP Server (mcp 2.x) over live Relate v1.6.0 stores.

Exposes three graph-powered planning & auditing tools over stdio or streamable-http:
- `plan_tools`: TAG (Q1b + Q2 + Q3 + Q4) vs. FDR-Flat (Q1a) & FDR-Trace (Q1c)
- `compile_codemode_skeleton`: Q4 parallel/sequential stages + Q3/FEEDS_PARAM wiring
- `audit_tool_graph`: Q6 graph health bottlenecks, uncalled dead-ends, hot chains, and Ontology 1.2.0
"""

import argparse
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from mcp.server.mcpserver import MCPServer

from tag_common import STORES_DIR
from tag_planner import SUPPORTED_DATASETS, RelateStorePool, TagPlanner


def create_mcp_server(
    default_dataset: str = "graphsyn",
    database_path: Path | None = None,
    stores_dir: Path = STORES_DIR,
    prewarm: bool = True,
) -> tuple[MCPServer, TagPlanner]:
    """Instantiate an MCP 2.x server backed by live Relate `.rl` stores."""
    custom_dbs = {default_dataset: database_path} if database_path is not None else None
    pool = RelateStorePool(stores_dir=stores_dir, custom_databases=custom_dbs)
    planner = TagPlanner(pool=pool)

    @asynccontextmanager
    async def _lifespan(_server: MCPServer):
        if prewarm:
            pool.prewarm([default_dataset])
        try:
            yield
        finally:
            planner.close()

    mcp = MCPServer(
        name="tag-mcp-planner",
        title="Tools as Graphs (TAG) Planner on Relate v1.6.0",
        instructions=(
            "Graph-native tool selection, Code-Mode DAG compilation, and graph health auditing "
            "backed by live Relate v1.6.0 stores (stores/graphsyn.rl, stores/looptool_23k.rl)."
        ),
        lifespan=_lifespan,
    )

    @mcp.tool(
        name="plan_tools",
        description=(
            "Select tools via live Relate TAG traversal (Q1b + Q2 + Q3 + Q4) side-by-side against "
            "FDR-Flat (Q1a) and FDR-Trace (Q1c), returning ranked candidates, stage provenance, "
            "connecting graph edges, token savings, Relate latencies, and exact Cypher trace."
        ),
    )
    def plan_tools(
        query: str,
        dataset: str = default_dataset,
        k: int = 10,
        mode: str = "hybrid",
        include_baselines: bool = True,
    ) -> dict[str, Any]:
        return planner.plan_tools(
            query=query,
            dataset=dataset,
            k=k,
            mode=mode,
            include_baselines=include_baselines,
        )

    @mcp.tool(
        name="compile_codemode_skeleton",
        description=(
            "Compile selected tools or a task query into Q4 parallel/sequential execution batches, "
            "Q3/FEEDS_PARAM (from_key -> to_param) dataflow bindings, Q4 reliability warnings, "
            "unordered FDR contrast, and an async Python asyncio.gather orchestration skeleton."
        ),
    )
    def compile_codemode_skeleton(
        query_or_tool_ids: str | list[str],
        dataset: str = default_dataset,
        k: int = 10,
    ) -> dict[str, Any]:
        return planner.compile_codemode_skeleton(
            query_or_tool_ids=query_or_tool_ids,
            dataset=dataset,
            k=k,
        )

    @mcp.tool(
        name="audit_tool_graph",
        description=(
            "Run live Relate Q6 graph health diagnostics: high-error bottlenecks (error_rate >= 0.30), "
            "uncalled dead-end tools, high-support hot chains (count >= 3), GRAPH COUNTS, and Ontology 1.2.0."
        ),
    )
    def audit_tool_graph(
        dataset: str = default_dataset,
        limit: int = 15,
    ) -> dict[str, Any]:
        return planner.audit_tool_graph(dataset=dataset, limit=limit)

    return mcp, planner


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--transport",
        default="stdio",
        choices=["stdio", "http", "streamable-http", "sse"],
        help="MCP transport protocol (default: stdio; 'http' maps to streamable-http).",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--dataset",
        default="graphsyn",
        choices=list(SUPPORTED_DATASETS),
        help="Default dataset store to serve and prewarm.",
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=None,
        help="Optional explicit path to a .rl bundle or Relate directory store for --dataset.",
    )
    parser.add_argument(
        "--no-prewarm",
        action="store_true",
        help="Delay starting relate serve until the first MCP tool call.",
    )
    args = parser.parse_args()

    mcp, planner = create_mcp_server(
        default_dataset=args.dataset,
        database_path=args.database,
        prewarm=not args.no_prewarm,
    )
    transport = "streamable-http" if args.transport == "http" else args.transport
    try:
        if transport == "stdio":
            mcp.run(transport="stdio")
        else:
            mcp.run(transport=transport, host=args.host, port=args.port)
    finally:
        planner.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
