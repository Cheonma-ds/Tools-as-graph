#!/usr/bin/env python3
"""Phase 5 Interactive Judge Web UI (Starlette + Uvicorn + Nordic Plum).

Single-command launch (`python3 scripts/tag_demo_app.py`) serving:
- Tab 1: Agent Tool Selection (FDR-Flat vs. FDR-Trace vs. TAG + SVG dependency graph)
- Tab 2: Code-Mode Executor (Q4 DAG stages + Q3/FEEDS_PARAM wiring + Python skeleton)
- Tab 3: Tool Author (Live Q6 graph health bottlenecks, uncalled dead-ends, hot chains)
- Tab 4: Live Relate Proof (Parameterized Cypher trace, Ontology 1.2.0, CLI commands)
"""

from __future__ import annotations

import argparse
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import anyio
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

_SCRIPTS_DIR = Path(__file__).resolve().parent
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

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Tools as Graphs (TAG) — Live Relate v1.6.0 Planner</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@600;700&family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #14151A;
      --surface-lowest: #0E0F13;
      --surface-low: #1B1D24;
      --surface: #22252E;
      --surface-high: #2C303B;
      --text: #ECECF1;
      --text-muted: #A8ABB8;
      --outline: #7D8292;
      --border: #323642;
      --primary: #D8B4FE;
      --on-primary: #3B0764;
      --primary-container: #A855F7;
      --secondary: #FDA4AF;
      --on-secondary: #881337;
      --secondary-container: #9F1239;
      --on-secondary-container: #FFE4E6;
      --success: #6EE7B7;
      --on-success: #064E3B;
      --success-container: #065F46;
      --on-success-container: #D1FAE5;
      --warning: #7DD3FC;
      --on-warning: #0C4A6E;
      --warning-container: #075985;
      --on-warning-container: #E0F2FE;
      --radius-sm: 8px;
      --radius-md: 12px;
      --radius-lg: 16px;
      --ease: 180ms ease-out;
      --font-head: "Bricolage Grotesque", ui-sans-serif, system-ui, sans-serif;
      --font-ui: "Plus Jakarta Sans", ui-sans-serif, system-ui, sans-serif;
      --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-ui);
      font-size: 14px;
      line-height: 21px;
      -webkit-font-smoothing: antialiased;
      font-variant-numeric: tabular-nums;
    }

    .app-shell {
      max-width: 1360px;
      margin: 0 auto;
      padding: 20px 24px 48px;
    }

    /* Header */
    .topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 20px;
      background: var(--surface-low);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      margin-bottom: 16px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }

    .brand-icon {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      display: grid;
      place-items: center;
      flex-shrink: 0;
    }

    .brand h1 {
      margin: 0;
      font-family: var(--font-head);
      font-size: 22px;
      font-weight: 700;
      line-height: 27px;
      letter-spacing: -0.3px;
    }

    .brand p {
      margin: 2px 0 0;
      font-size: 12px;
      color: var(--text-muted);
    }

    .status-cluster {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }

    .seg-group {
      display: inline-flex;
      background: var(--surface-lowest);
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 3px;
      gap: 3px;
    }

    .seg-btn {
      border: none;
      background: transparent;
      color: var(--text-muted);
      font-family: var(--font-ui);
      font-size: 12px;
      font-weight: 600;
      padding: 6px 11px;
      border-radius: 6px;
      cursor: pointer;
      transition: background var(--ease), color var(--ease);
    }

    .seg-btn:hover { color: var(--text); }
    .seg-btn.active {
      background: var(--primary);
      color: var(--on-primary);
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 11px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      white-space: nowrap;
    }

    .pill-dot {
      width: 7px;
      height: 7px;
      border-radius: 9999px;
      background: var(--success);
    }

    .pill.mint { background: rgba(6, 95, 70, 0.35); border-color: rgba(110, 231, 183, 0.35); color: var(--success); }
    .pill.sky { background: rgba(7, 89, 133, 0.35); border-color: rgba(125, 211, 252, 0.35); color: var(--warning); }
    .pill.plum { background: rgba(168, 85, 247, 0.18); border-color: rgba(216, 180, 254, 0.38); color: var(--primary); }
    .pill.rose { background: rgba(159, 18, 57, 0.35); border-color: rgba(253, 164, 175, 0.38); color: var(--secondary); }

    /* Tabs */
    .tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 16px;
    }

    .tab-btn {
      border: 1px solid var(--border);
      background: var(--surface-low);
      color: var(--text-muted);
      font-family: var(--font-ui);
      font-size: 13px;
      font-weight: 600;
      padding: 9px 15px;
      border-radius: var(--radius-sm);
      cursor: pointer;
      transition: all var(--ease);
    }

    .tab-btn:hover { background: var(--surface); color: var(--text); }
    .tab-btn.active {
      background: var(--surface-high);
      color: var(--primary);
      border-color: rgba(216, 180, 254, 0.45);
    }

    /* Controls Card */
    .panel {
      background: var(--surface-low);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 18px 20px;
      margin-bottom: 18px;
    }

    .controls-grid {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 14px;
      align-items: end;
    }

    .controls-row {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 12px;
    }

    label.field-label {
      display: block;
      font-size: 12px;
      font-weight: 600;
      color: var(--text-muted);
      margin-bottom: 6px;
      letter-spacing: 0.2px;
    }

    select, textarea, input {
      width: 100%;
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      font-family: var(--font-ui);
      font-size: 13.5px;
      padding: 9px 12px;
      outline: none;
      transition: border-color var(--ease);
    }

    select:focus, textarea:focus, input:focus {
      border-color: var(--primary);
    }

    textarea {
      resize: vertical;
      min-height: 58px;
      line-height: 20px;
    }

    .btn-primary {
      background: var(--primary);
      color: var(--on-primary);
      border: none;
      border-radius: var(--radius-sm);
      padding: 10px 18px;
      font-family: var(--font-ui);
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: transform var(--ease), opacity var(--ease);
      white-space: nowrap;
      height: 40px;
    }

    .btn-primary:hover { opacity: 0.92; }
    .btn-primary:active { transform: translateY(1px); }
    .btn-primary:disabled { opacity: 0.55; cursor: not-allowed; }

    .btn-ghost {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 6px 11px;
      font-family: var(--font-ui);
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      transition: background var(--ease);
    }

    .btn-ghost:hover { background: var(--surface-high); }

    .scenario-banner {
      margin-top: 14px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }

    .callout {
      padding: 12px 14px;
      border-radius: var(--radius-md);
      background: var(--surface);
      border: 1px solid var(--border);
      font-size: 13px;
      line-height: 19px;
    }

    .callout.rose { border-color: rgba(253, 164, 175, 0.35); }
    .callout.mint { border-color: rgba(110, 231, 183, 0.35); }

    .callout-title {
      font-size: 12px;
      font-weight: 600;
      margin-bottom: 4px;
      display: flex;
      align-items: center;
      gap: 6px;
    }

    /* KPI Strip */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }

    .kpi-card {
      background: var(--surface-low);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 14px 16px;
    }

    .kpi-label {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-muted);
      margin-bottom: 6px;
    }

    .kpi-value {
      font-family: var(--font-head);
      font-size: 23px;
      font-weight: 700;
      line-height: 28px;
      color: var(--text);
    }

    .kpi-sub {
      font-size: 12px;
      color: var(--text-muted);
      margin-top: 4px;
    }

    /* 3-Col Comparison */
    .compare-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 18px;
    }

    .col-card {
      background: var(--surface-low);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 16px;
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    .col-card.tag-highlight {
      border-color: rgba(216, 180, 254, 0.45);
    }

    .col-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      margin-bottom: 12px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border);
    }

    .col-head h2 {
      margin: 0;
      font-family: var(--font-head);
      font-size: 17px;
      font-weight: 700;
      line-height: 22px;
    }

    .col-sub {
      font-size: 12px;
      color: var(--text-muted);
      margin-top: 2px;
    }

    .miss-strip {
      background: rgba(159, 18, 57, 0.25);
      border: 1px solid rgba(253, 164, 175, 0.35);
      border-radius: var(--radius-sm);
      padding: 8px 10px;
      font-size: 12px;
      color: var(--on-secondary-container);
      margin-bottom: 10px;
    }

    .tool-list {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .tool-row {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 10px 12px;
      transition: border-color var(--ease);
    }

    .tool-row.gold-hit {
      border-color: rgba(110, 231, 183, 0.45);
      background: rgba(6, 95, 70, 0.16);
    }

    .tool-row-top {
      display: flex;
      align-items: center;
      gap: 8px;
      justify-content: space-between;
    }

    .tool-name-wrap {
      display: flex;
      align-items: center;
      gap: 7px;
      min-width: 0;
    }

    .rank-num {
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--text-muted);
      background: var(--surface-lowest);
      border-radius: 6px;
      padding: 2px 6px;
      flex-shrink: 0;
    }

    .tool-name {
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 500;
      color: var(--text);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .tool-desc {
      margin-top: 5px;
      font-size: 12px;
      color: var(--text-muted);
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .badge-row {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      margin-top: 6px;
    }

    .badge {
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 9999px;
      border: 1px solid var(--border);
      background: var(--surface-high);
      color: var(--text-muted);
    }

    .badge.seed { color: var(--text); }
    .badge.q2_bridge { background: rgba(7, 89, 133, 0.4); border-color: rgba(125, 211, 252, 0.4); color: var(--warning); }
    .badge.q3_producer { background: rgba(168, 85, 247, 0.2); border-color: rgba(216, 180, 254, 0.45); color: var(--primary); }
    .badge.q4_dup_swap { background: rgba(6, 95, 70, 0.45); border-color: rgba(110, 231, 183, 0.45); color: var(--success); }
    .badge.gold { background: rgba(6, 95, 70, 0.45); border-color: rgba(110, 231, 183, 0.45); color: var(--success); }
    .badge.recovered { background: rgba(168, 85, 247, 0.18); border-color: rgba(216, 180, 254, 0.4); color: var(--primary); }
    .badge.err-hi { background: rgba(159, 18, 57, 0.4); border-color: rgba(253, 164, 175, 0.45); color: var(--secondary); }
    .badge.stage { background: var(--surface-lowest); color: var(--text-muted); font-family: var(--font-mono); }

    /* Graph Canvas */
    .section-title {
      font-family: var(--font-head);
      font-size: 18px;
      font-weight: 700;
      margin: 0 0 4px;
    }

    .section-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 12px;
    }

    .svg-wrap {
      background: var(--surface-lowest);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      overflow-x: auto;
      padding: 8px;
    }

    /* Code-Mode Split */
    .split-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
      align-items: start;
    }

    .code-box {
      background: var(--surface-lowest);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 14px 16px;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 18px;
      color: var(--text);
      overflow-x: auto;
      white-space: pre;
      margin: 0;
    }

    .stage-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 12px 14px;
      margin-bottom: 10px;
    }

    .stage-box-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
    }

    .chip-wrap {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .tool-chip {
      font-family: var(--font-mono);
      font-size: 12px;
      background: var(--surface-lowest);
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 5px 9px;
      color: var(--text);
    }

    /* Tables */
    .table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      background: var(--surface-lowest);
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12.5px;
    }

    th, td {
      text-align: left;
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }

    th {
      background: var(--surface);
      color: var(--text-muted);
      font-size: 12px;
      font-weight: 600;
    }

    tr:last-child td { border-bottom: none; }
    td.mono { font-family: var(--font-mono); font-size: 12px; }

    /* Trace Accordion */
    details.trace-item {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      margin-bottom: 8px;
      overflow: hidden;
    }

    details.trace-item summary {
      padding: 10px 14px;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      font-weight: 600;
      font-size: 13px;
      list-style: none;
    }

    details.trace-item summary::-webkit-details-marker { display: none; }
    .trace-body {
      padding: 10px 14px 14px;
      border-top: 1px solid var(--border);
      background: var(--surface-lowest);
    }

    .hidden { display: none !important; }

    .empty-state {
      color: var(--text-muted);
      font-size: 13px;
      padding: 14px;
      text-align: center;
      background: var(--surface);
      border-radius: var(--radius-md);
      border: 1px dashed var(--border);
    }

    @media (max-width: 1080px) {
      .compare-grid, .split-2, .scenario-banner, .kpi-grid {
        grid-template-columns: 1fr;
      }
      .controls-grid {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <circle cx="5" cy="12" r="3" stroke="#D8B4FE" stroke-width="2"/>
            <circle cx="19" cy="6" r="3" stroke="#6EE7B7" stroke-width="2"/>
            <circle cx="19" cy="18" r="3" stroke="#7DD3FC" stroke-width="2"/>
            <path d="M8 11L16 7M8 13L16 17" stroke="#A8ABB8" stroke-width="1.8" stroke-linecap="round"/>
          </svg>
        </div>
        <div>
          <h1>Tools as Graphs (TAG)</h1>
          <p>Typed dataflow &amp; trace-mined tool graphs running live on Relate v1.6.0</p>
        </div>
      </div>

      <div class="status-cluster">
        <div class="seg-group" id="dataset-toggle" role="group" aria-label="Dataset selector">
          <button class="seg-btn active" data-dataset="graphsyn">graphsyn (14.7k)</button>
          <button class="seg-btn" data-dataset="looptool_23k">looptool_23k (21.5k)</button>
        </div>
        <span class="pill mint" id="relate-status-pill"><span class="pill-dot"></span> Connecting to Relate…</span>
        <span class="pill plum" id="embed-mode-pill">Mode: …</span>
      </div>
    </header>

    <nav class="tabs" role="tablist">
      <button class="tab-btn active" data-tab="agent">1. Agent Tool Selection</button>
      <button class="tab-btn" data-tab="codemode">2. Code-Mode Executor</button>
      <button class="tab-btn" data-tab="audit">3. Graph Health Audit (Q6)</button>
      <button class="tab-btn" data-tab="proof">4. Live Relate Proof</button>
    </nav>

    <!-- Shared Query Bar for Tabs 1 & 2 -->
    <section class="panel" id="query-panel">
      <div class="controls-row">
        <div style="flex: 1 1 360px;">
          <label class="field-label" for="scenario-select">Curated Evaluation Scenario (held-out eval episodes)</label>
          <select id="scenario-select"></select>
        </div>
        <div style="width: 150px;">
          <label class="field-label">Seed Search Mode</label>
          <div class="seg-group" id="mode-toggle" style="width: 100%;">
            <button class="seg-btn active" data-mode="hybrid" style="flex:1;">hybrid</button>
            <button class="seg-btn" data-mode="vec" style="flex:1;">vec</button>
          </div>
        </div>
        <div style="width: 110px;">
          <label class="field-label" for="k-select">Top-K</label>
          <select id="k-select">
            <option value="10" selected>k = 10</option>
            <option value="15">k = 15</option>
            <option value="20">k = 20</option>
          </select>
        </div>
      </div>

      <div class="controls-grid">
        <div>
          <label class="field-label" for="query-input">Task Prompt (choose a preset above or type any custom query)</label>
          <textarea id="query-input" placeholder="Describe a multi-step task across tools..."></textarea>
        </div>
        <div style="display:flex; gap:8px; align-items:center;">
          <button class="btn-primary" id="run-btn">Run TAG Plan</button>
        </div>
      </div>

      <div id="scenario-banner" class="scenario-banner hidden">
        <div class="callout rose">
          <div class="callout-title" style="color: var(--secondary);">Why Flat Search Fails</div>
          <div id="why-fdr-fails"></div>
        </div>
        <div class="callout mint">
          <div class="callout-title" style="color: var(--success);">How TAG Fixes It</div>
          <div id="how-tag-fixes"></div>
          <div class="badge-row" id="gold-pills" style="margin-top:8px;"></div>
        </div>
      </div>
    </section>

    <!-- TAB 1: Agent Tool Selection -->
    <section id="tab-agent">
      <div class="kpi-grid" id="plan-kpis"></div>

      <div class="compare-grid">
        <div class="col-card">
          <div class="col-head">
            <div>
              <h2>FDR-Flat (Q1a)</h2>
              <div class="col-sub">Zero-trace description search</div>
            </div>
            <span class="pill" id="flat-meta-pill">0 tok</span>
          </div>
          <div id="flat-miss-strip" class="miss-strip hidden"></div>
          <div id="flat-list" class="tool-list"></div>
        </div>

        <div class="col-card">
          <div class="col-head">
            <div>
              <h2>FDR-Trace (Q1c)</h2>
              <div class="col-sub">Flat + trace text &amp; call frequency</div>
            </div>
            <span class="pill" id="trace-meta-pill">0 tok</span>
          </div>
          <div id="trace-miss-strip" class="miss-strip hidden"></div>
          <div id="trace-list" class="tool-list"></div>
        </div>

        <div class="col-card tag-highlight">
          <div class="col-head">
            <div>
              <h2 style="color: var(--primary);">TAG (Q1b + Q2–Q4)</h2>
              <div class="col-sub">Graph bridge + Q3 producer + Q4 staging</div>
            </div>
            <span class="pill plum" id="tag-meta-pill">0 tok</span>
          </div>
          <div id="tag-list" class="tool-list"></div>
        </div>
      </div>

      <div class="panel">
        <div class="section-head">
          <div>
            <h2 class="section-title">Subgraph Topology &amp; Connecting Edges</h2>
            <div class="col-sub">Directed topological stages (`Batch 0` &rarr; `Batch 1+`) wired by Relate edges</div>
          </div>
          <div class="badge-row">
            <span class="badge q4_dup_swap">FEEDS (typed dataflow)</span>
            <span class="badge q2_bridge">FOLLOWED_BY (sequence)</span>
            <span class="badge q3_producer">CO_OCCURS (parallel peer)</span>
          </div>
        </div>
        <div class="svg-wrap" id="graph-svg-wrap"></div>
      </div>
    </section>

    <!-- TAB 2: Code-Mode Executor -->
    <section id="tab-codemode" class="hidden">
      <div class="split-2">
        <div>
          <div class="panel">
            <div class="section-head">
              <div>
                <h2 class="section-title">Q4 Topological Stages vs. Unordered FDR</h2>
                <div class="col-sub">Independent calls grouped into `asyncio.gather` batches</div>
              </div>
            </div>
            <div id="cm-stages"></div>
            <div style="margin-top:14px;">
              <label class="field-label">Unordered FDR Contrast (no stages, no dataflow, no health checks)</label>
              <div class="chip-wrap" id="cm-fdr-contrast"></div>
            </div>
          </div>

          <div class="panel">
            <div class="section-head">
              <div>
                <h2 class="section-title">Q3 / FEEDS_PARAM Dataflow Wiring</h2>
                <div class="col-sub">Verified `OutputKey &rarr; Param` bindings &amp; unresolved required inputs</div>
              </div>
            </div>
            <div class="table-wrap" id="cm-bindings-wrap"></div>
            <div id="cm-warnings-wrap" style="margin-top:14px;"></div>
          </div>
        </div>

        <div class="panel">
          <div class="section-head">
            <div>
              <h2 class="section-title">Generated Python Code-Mode Skeleton</h2>
              <div class="col-sub">Deterministic `execute_pipeline(ctx, inputs)` ready for code-mode execution</div>
            </div>
            <button class="btn-ghost" id="copy-py-btn">Copy Python</button>
          </div>
          <pre class="code-box" id="cm-python-code"></pre>
        </div>
      </div>
    </section>

    <!-- TAB 3: Graph Health Audit -->
    <section id="tab-audit" class="hidden">
      <div class="kpi-grid" id="audit-kpis"></div>

      <div class="panel">
        <div class="section-head">
          <div>
            <h2 class="section-title">High-Error Bottlenecks (`error_rate >= 0.30`)</h2>
            <div class="col-sub">Unreliable producers blocking downstream `FEEDS` consumers</div>
          </div>
          <button class="btn-ghost" id="refresh-audit-btn">Refresh Live Q6 Audit</button>
        </div>
        <div class="table-wrap" id="audit-bottlenecks"></div>
      </div>

      <div class="split-2">
        <div class="panel">
          <div class="section-head">
            <div>
              <h2 class="section-title">Hot Recurring Chains (`count >= 3`)</h2>
              <div class="col-sub">High-support tool chains suitable for caching or code-mode fusion</div>
            </div>
          </div>
          <div class="table-wrap" id="audit-hot-chains"></div>
        </div>

        <div class="panel">
          <div class="section-head">
            <div>
              <h2 class="section-title">Uncalled &amp; Dead-End Tools</h2>
              <div class="col-sub">Zero observed invocations in training traces (`isolated_dead_end`)</div>
            </div>
          </div>
          <div class="table-wrap" id="audit-uncalled"></div>
        </div>
      </div>
    </section>

    <!-- TAB 4: Live Relate Proof -->
    <section id="tab-proof" class="hidden">
      <div class="panel">
        <div class="section-head">
          <div>
            <h2 class="section-title">Live Parameterized Cypher Execution Trace</h2>
            <div class="col-sub">Exact Cypher statements, sanitized parameters, and Relate v1.6.0 latencies from the active request</div>
          </div>
        </div>
        <div id="proof-trace-list"></div>
      </div>

      <div class="split-2">
        <div class="panel">
          <div class="section-head">
            <div>
              <h2 class="section-title">Live Ontology Spec 1.2.0 (`CALL db.ontology.get`)</h2>
              <div class="col-sub">Self-describing node labels &amp; relationships read directly from Relate</div>
            </div>
          </div>
          <div id="proof-ontology"></div>
        </div>

        <div class="panel">
          <div class="section-head">
            <div>
              <h2 class="section-title">Direct Judge CLI &amp; MCP Verification</h2>
              <div class="col-sub">Run against the shipped `.rl` bundles directly on your terminal</div>
            </div>
          </div>
          <pre class="code-box" id="proof-cli-commands"></pre>
        </div>
      </div>
    </section>
  </div>

  <script>
    const state = {
      dataset: "graphsyn",
      mode: "hybrid",
      k: 10,
      tab: "agent",
      scenarios: [],
      activeScenarioId: "",
      health: null,
      lastPlan: null,
      lastCodemode: null,
      lastAudit: null,
    };

    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => Array.from(document.querySelectorAll(sel));

    function esc(str) {
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function fmtNum(n) {
      return Number(n || 0).toLocaleString("en-US");
    }

    function activeScenario() {
      return state.scenarios.find((s) => s.id === state.activeScenarioId) || null;
    }

    async function fetchJson(url, opts = {}) {
      const res = await fetch(url, opts);
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.error || `HTTP ${res.status}`);
      }
      return body;
    }

    function setTab(tab) {
      state.tab = tab;
      $$(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
      ["agent", "codemode", "audit", "proof"].forEach((t) => {
        $(`#tab-${t}`).classList.toggle("hidden", t !== tab);
      });
      $("#query-panel").classList.toggle("hidden", tab === "audit" || tab === "proof");
      if (tab === "audit" && (!state.lastAudit || state.lastAudit.dataset !== state.dataset)) {
        loadAudit();
      }
      if (tab === "proof") {
        renderProof();
      }
    }

    function updateHeaderBadges() {
      const h = state.health;
      if (h) {
        const st = (h.stores || {})[state.dataset] || {};
        const rss = st.rss_mb ? `${st.rss_mb} MB RSS` : "ready";
        const ont = st.ontology_schema ? "Ontology 1.2.0" : "Ontology";
        $("#relate-status-pill").innerHTML = `<span class="pill-dot"></span> ${esc(h.relate_version || "Relate v1.6.0")} · ${esc(rss)} · ${esc(ont)}`;
      }
      const em = state.lastPlan?.embedding_mode || state.health?.embedder?.active_custom_mode || "ready";
      const ep = $("#embed-mode-pill");
      ep.textContent = `Embedding: ${em}`;
      ep.className = "pill " + (em.includes("fallback") ? "sky" : em.includes("cached") ? "mint" : "plum");
    }

    function populateScenarios() {
      const sel = $("#scenario-select");
      const list = state.scenarios.filter((s) => s.dataset === state.dataset);
      sel.innerHTML = "";
      list.forEach((sc) => {
        const opt = document.createElement("option");
        opt.value = sc.id;
        opt.textContent = `[${sc.category}] ${sc.title}`;
        sel.appendChild(opt);
      });
      const customOpt = document.createElement("option");
      customOpt.value = "__custom__";
      customOpt.textContent = "Custom free-text prompt…";
      sel.appendChild(customOpt);

      if (list.length > 0) {
        state.activeScenarioId = list[0].id;
        sel.value = list[0].id;
        $("#query-input").value = list[0].query_text;
        renderScenarioBanner(list[0]);
      } else {
        state.activeScenarioId = "__custom__";
        sel.value = "__custom__";
        renderScenarioBanner(null);
      }
    }

    function renderScenarioBanner(sc) {
      const banner = $("#scenario-banner");
      if (!sc) {
        banner.classList.add("hidden");
        return;
      }
      banner.classList.remove("hidden");
      $("#why-fdr-fails").textContent = sc.why_fdr_fails;
      $("#how-tag-fixes").textContent = sc.how_tag_fixes;
      $("#gold-pills").innerHTML = (sc.gold_tools || [])
        .map((g) => `<span class="badge gold">Gold: ${esc(g.name || g.id)}</span>`)
        .join("");
    }

    function renderPlan(plan) {
      state.lastPlan = plan;
      updateHeaderBadges();

      const cov = plan.comparison?.gold_coverage;
      const tok = plan.token_savings || {};
      const lat = plan.latencies_ms || {};
      const recFlat = plan.comparison?.recovered_vs_fdr_flat || [];

      let kpi1Title = "Graph Recovery";
      let kpi1Val = `+${recFlat.length} tools`;
      let kpi1Sub = "Surfaced beyond FDR-Flat top-k";
      if (cov) {
        kpi1Title = "Gold Chain Recall@k";
        kpi1Val = `TAG ${cov.tag_hits}/${cov.gold_total}`;
        kpi1Sub = `FDR-Flat ${cov.fdr_flat_hits}/${cov.gold_total} · FDR-Trace ${cov.fdr_trace_hits}/${cov.gold_total}`;
      }

      $("#plan-kpis").innerHTML = `
        <div class="kpi-card">
          <div class="kpi-label">${esc(kpi1Title)}</div>
          <div class="kpi-value" style="color: var(--success);">${esc(kpi1Val)}</div>
          <div class="kpi-sub">${esc(kpi1Sub)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Prompt Token Savings</div>
          <div class="kpi-value" style="color: var(--primary);">${fmtNum(tok.tag_tokens)} tok</div>
          <div class="kpi-sub">${esc(tok.pct_of_catalog)}% of ${fmtNum(tok.catalog_total_tokens)} (${esc(tok.reduction_ratio)}&times; smaller)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Relate Hot-Path Latency</div>
          <div class="kpi-value">${esc(lat.tag_relate_hot_ms ?? 0)} ms</div>
          <div class="kpi-sub">Q1b ${esc(lat.q1b_ms)} · Q2 ${esc(lat.q2_ms)} · Q3 ${esc(lat.q3_ms)} · Q4 ${esc(lat.q4_ms)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">DAG Stages &amp; Edges</div>
          <div class="kpi-value" style="color: var(--warning);">${(plan.q4_stages || []).length} stages · ${(plan.graph_edges || []).length} edges</div>
          <div class="kpi-sub">Q3 required-param gaps inspected: ${(plan.q3_gaps || []).length}</div>
        </div>
      `;

      $("#flat-meta-pill").textContent = `${fmtNum(tok.fdr_flat_tokens)} tok`;
      $("#trace-meta-pill").textContent = `${fmtNum(tok.fdr_trace_tokens)} tok`;
      $("#tag-meta-pill").textContent = `${fmtNum(tok.tag_tokens)} tok`;

      const flatMiss = $("#flat-miss-strip");
      if (cov && cov.gold_missed_by_fdr_flat?.length) {
        flatMiss.classList.remove("hidden");
        flatMiss.innerHTML = `<strong>Missed Gold:</strong> ${cov.gold_missed_by_fdr_flat.map(esc).join(", ")}`;
      } else {
        flatMiss.classList.add("hidden");
      }

      const traceMiss = $("#trace-miss-strip");
      if (cov && cov.gold_missed_by_fdr_trace?.length) {
        traceMiss.classList.remove("hidden");
        traceMiss.innerHTML = `<strong>Missed Gold:</strong> ${cov.gold_missed_by_fdr_trace.map(esc).join(", ")}`;
      } else {
        traceMiss.classList.add("hidden");
      }

      const renderBaselineRow = (item) => {
        const err = item.error_rate != null ? Number(item.error_rate) : null;
        const errBadge = err != null && item.call_count >= 5
          ? `<span class="badge ${err >= 0.3 ? "err-hi" : ""}">err ${(err * 100).toFixed(0)}%</span>`
          : "";
        const goldBadge = item.is_gold ? `<span class="badge gold">gold</span>` : "";
        return `
          <div class="tool-row ${item.is_gold ? "gold-hit" : ""}">
            <div class="tool-row-top">
              <div class="tool-name-wrap">
                <span class="rank-num">#${item.rank}</span>
                <span class="tool-name" title="${esc(item.name)}">${esc(item.name)}</span>
              </div>
              <span class="badge">${Number(item.score).toFixed(3)}</span>
            </div>
            <div class="tool-desc">${esc(item.description || "No description")}</div>
            <div class="badge-row">${goldBadge}${errBadge}<span class="badge">${item.schema_tokens} tok</span></div>
          </div>
        `;
      };

      const flatRows = plan.baselines?.fdr_flat || [];
      const traceRows = plan.baselines?.fdr_trace || [];
      $("#flat-list").innerHTML = flatRows.length ? flatRows.map(renderBaselineRow).join("") : `<div class="empty-state">No matches</div>`;
      $("#trace-list").innerHTML = traceRows.length ? traceRows.map(renderBaselineRow).join("") : `<div class="empty-state">No matches</div>`;

      $("#tag-list").innerHTML = (plan.tag_candidates || []).length
        ? plan.tag_candidates.map((item) => {
            const err = item.error_rate != null ? Number(item.error_rate) : null;
            const errBadge = err != null && item.call_count >= 5
              ? `<span class="badge ${err >= 0.3 ? "err-hi" : ""}">err ${(err * 100).toFixed(0)}%</span>`
              : "";
            const goldBadge = item.is_gold ? `<span class="badge gold">gold</span>` : "";
            const recBadge = !item.in_fdr_flat ? `<span class="badge recovered">+vs FDR</span>` : "";
            const swapNote = item.replaced_tool_name
              ? `<span class="badge q4_dup_swap">swapped ${esc(item.replaced_tool_name)}</span>`
              : "";
            return `
              <div class="tool-row ${item.is_gold ? "gold-hit" : ""}">
                <div class="tool-row-top">
                  <div class="tool-name-wrap">
                    <span class="rank-num">#${item.rank}</span>
                    <span class="tool-name" title="${esc(item.name)}">${esc(item.name)}</span>
                  </div>
                  <span class="badge stage">Stage ${item.stage_idx}</span>
                </div>
                <div class="tool-desc">${esc(item.description || "No description")}</div>
                <div class="badge-row">
                  <span class="badge ${esc(item.provenance)}">${esc(item.provenance)}</span>
                  ${goldBadge}${recBadge}${swapNote}${errBadge}
                  <span class="badge">${item.schema_tokens} tok</span>
                </div>
              </div>
            `;
          }).join("")
        : `<div class="empty-state">${esc(plan.warning || "No TAG candidates returned")}</div>`;

      renderGraphSvg(plan.q4_stages || [], plan.graph_edges || []);
    }

    function renderGraphSvg(stages, edges) {
      const wrap = $("#graph-svg-wrap");
      if (!stages.length) {
        wrap.innerHTML = `<div class="empty-state">No nodes to visualize.</div>`;
        return;
      }

      const colW = 290;
      const nodeW = 224;
      const nodeH = 44;
      const rowGap = 16;
      const padX = 28;
      const padY = 44;
      const maxRows = Math.max(...stages.map((s) => s.tools.length), 1);
      const svgW = Math.max(720, stages.length * colW + padX * 2);
      const svgH = Math.max(210, padY + maxRows * (nodeH + rowGap) + 24);

      const pos = {};
      let nodesSvg = "";
      let headersSvg = "";

      stages.forEach((st, cIdx) => {
        const x = padX + cIdx * colW;
        headersSvg += `<text x="${x}" y="24" fill="#A8ABB8" font-size="12" font-weight="600" font-family="Plus Jakarta Sans, sans-serif">Stage ${st.stage_idx} · ${esc(st.execution)}</text>`;
        st.tools.forEach((t, rIdx) => {
          const y = padY + rIdx * (nodeH + rowGap);
          pos[t.tool_id] = { x, y, cx: x + nodeW / 2, cy: y + nodeH / 2 };
          const stroke = t.is_gold ? "#6EE7B7" : (t.provenance === "q3_producer" || t.provenance === "q2_bridge") ? "#D8B4FE" : "#323642";
          const fill = t.is_gold ? "#142622" : "#22252E";
          const shortName = t.name.length > 26 ? t.name.slice(0, 24) + "…" : t.name;
          nodesSvg += `
            <g>
              <title>${esc(t.name)} (${esc(t.provenance)})</title>
              <rect x="${x}" y="${y}" width="${nodeW}" height="${nodeH}" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
              <text x="${x + 10}" y="${y + 19}" fill="#ECECF1" font-size="11.5" font-weight="500" font-family="JetBrains Mono, monospace">${esc(shortName)}</text>
              <text x="${x + 10}" y="${y + 34}" fill="#A8ABB8" font-size="10.5" font-family="Plus Jakarta Sans, sans-serif">#${t.rank} · ${esc(t.provenance)}</text>
            </g>
          `;
        });
      });

      const edgeColors = {
        FEEDS: "#6EE7B7",
        FOLLOWED_BY: "#7DD3FC",
        CO_OCCURS: "#D8B4FE",
      };

      let edgesSvg = "";
      edges.forEach((e, idx) => {
        const a = pos[e.src];
        const b = pos[e.dst];
        if (!a || !b) return;
        const color = edgeColors[e.rel_type] || "#7D8292";
        const dash = e.rel_type === "CO_OCCURS" ? `stroke-dasharray="4 4"` : "";
        const marker = e.rel_type === "CO_OCCURS" ? "" : `marker-end="url(#arrow-${e.rel_type})"`;
        let pathD = "";
        if (Math.abs(a.x - b.x) < 10) {
          const curveX = a.x + nodeW + 34 + (idx % 3) * 14;
          pathD = `M ${a.x + nodeW} ${a.cy} C ${curveX} ${a.cy}, ${curveX} ${b.cy}, ${b.x + nodeW} ${b.cy}`;
        } else if (a.x < b.x) {
          const x1 = a.x + nodeW;
          const x2 = b.x - 4;
          const mx = (x1 + x2) / 2;
          pathD = `M ${x1} ${a.cy} C ${mx} ${a.cy}, ${mx} ${b.cy}, ${x2} ${b.cy}`;
        } else {
          const x1 = a.x;
          const x2 = b.x + nodeW + 4;
          const mx = (x1 + x2) / 2;
          pathD = `M ${x1} ${a.cy} C ${mx} ${a.cy - 22}, ${mx} ${b.cy - 22}, ${x2} ${b.cy}`;
        }
        const tip = e.from_key && e.to_param
          ? `${e.src_name} --[${e.rel_type}: ${e.from_key} -> ${e.to_param} (${e.weight})]--> ${e.dst_name}`
          : `${e.src_name} --[${e.rel_type} (${e.weight})]--> ${e.dst_name}`;
        edgesSvg += `<path d="${pathD}" fill="none" stroke="${color}" stroke-width="1.8" stroke-opacity="0.85" ${dash} ${marker}><title>${esc(tip)}</title></path>`;
      });

      wrap.innerHTML = `
        <svg width="${svgW}" height="${svgH}" viewBox="0 0 ${svgW} ${svgH}" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <marker id="arrow-FEEDS" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#6EE7B7"/>
            </marker>
            <marker id="arrow-FOLLOWED_BY" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#7DD3FC"/>
            </marker>
          </defs>
          ${headersSvg}
          ${edgesSvg}
          ${nodesSvg}
        </svg>
      `;
    }

    function renderCodemode(cm) {
      state.lastCodemode = cm;
      const stagesEl = $("#cm-stages");
      stagesEl.innerHTML = (cm.stages || []).length
        ? cm.stages.map((st) => `
            <div class="stage-box">
              <div class="stage-box-head">
                <strong style="font-size:13px;">${esc(st.label)}</strong>
                <span class="badge ${st.execution === "parallel" ? "q4_dup_swap" : "q2_bridge"}">${esc(st.execution)}</span>
              </div>
              <div class="chip-wrap">
                ${st.tools.map((t) => `<span class="tool-chip">${esc(t.name)}</span>`).join("")}
              </div>
            </div>
          `).join("")
        : `<div class="empty-state">No stages compiled.</div>`;

      const fdrTools = cm.unordered_fdr_contrast?.tools || [];
      $("#cm-fdr-contrast").innerHTML = fdrTools.length
        ? fdrTools.map((t) => `<span class="tool-chip" style="color: var(--text-muted);">#${t.rank} ${esc(t.name)}</span>`).join("")
        : `<span class="col-sub">No baseline contrast</span>`;

      const bindings = cm.dataflow_bindings || [];
      $("#cm-bindings-wrap").innerHTML = bindings.length
        ? `
          <table>
            <thead>
              <tr><th>Producer</th><th>Output Key</th><th>Consumer</th><th>Input Param</th><th>Kind / Conf</th></tr>
            </thead>
            <tbody>
              ${bindings.map((b) => `
                <tr>
                  <td class="mono">${esc(b.producer_name)}</td>
                  <td class="mono" style="color: var(--success);">${esc(b.from_key)}</td>
                  <td class="mono">${esc(b.consumer_name)}</td>
                  <td class="mono" style="color: var(--primary);">${esc(b.to_param)}</td>
                  <td><span class="badge q4_dup_swap">${esc(b.match_kind)} · ${Number(b.confidence).toFixed(2)}</span></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        `
        : `<div class="empty-state" style="border:none;">No cross-tool FEEDS_PARAM bindings required inside this batch; required parameters are supplied via inputs.</div>`;

      const warns = cm.reliability_warnings || [];
      $("#cm-warnings-wrap").innerHTML = warns.length
        ? warns.map((w) => {
            const alts = (w.healthier_alts || []).map((a) => `${a.name} (err=${Number(a.err).toFixed(2)}, sim=${Number(a.sim).toFixed(2)})`).join("; ");
            return `
              <div class="callout rose" style="margin-bottom:8px;">
                <div class="callout-title" style="color: var(--secondary);">Q4 Reliability Warning: ${esc(w.name)}</div>
                <div>Train error_rate = <strong>${(Number(w.error_rate) * 100).toFixed(1)}%</strong> (${w.call_count} calls).${alts ? ` Healthier domain alts: <span class="mono">${esc(alts)}</span>` : ""}</div>
              </div>
            `;
          }).join("")
        : "";

      $("#cm-python-code").textContent = cm.python_skeleton || "";
    }

    function renderAudit(audit) {
      state.lastAudit = audit;
      const sum = audit.summary || {};
      const cat = audit.catalog_meta || {};
      $("#audit-kpis").innerHTML = `
        <div class="kpi-card">
          <div class="kpi-label">Catalog Tools</div>
          <div class="kpi-value">${fmtNum(sum.total_tools)}</div>
          <div class="kpi-sub">${fmtNum(cat.catalog_total_tokens)} schema tokens</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Uncalled Tools</div>
          <div class="kpi-value" style="color: var(--warning);">${fmtNum(sum.uncalled_tools)}</div>
          <div class="kpi-sub">Zero training calls observed</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">High-Error Tools (&ge; 30%)</div>
          <div class="kpi-value" style="color: var(--secondary);">${fmtNum(sum.high_error_tools)}</div>
          <div class="kpi-sub">Min 5 training invocations</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Q6 Query Latency</div>
          <div class="kpi-value" style="color: var(--success);">${esc(((audit.latencies_ms?.bottlenecks_ms || 0) + (audit.latencies_ms?.hot_chains_ms || 0)).toFixed(1))} ms</div>
          <div class="kpi-sub">Live Relate v1.6.0 Q6 queries</div>
        </div>
      `;

      const bRows = audit.high_error_bottlenecks || [];
      $("#audit-bottlenecks").innerHTML = bRows.length
        ? `
          <table>
            <thead><tr><th>Tool</th><th>Error Rate</th><th>Calls</th><th>Blocked Downstream Consumers</th></tr></thead>
            <tbody>
              ${bRows.map((r) => `
                <tr>
                  <td class="mono">${esc(r.name)}</td>
                  <td><span class="badge err-hi">${(Number(r.error_rate) * 100).toFixed(1)}%</span></td>
                  <td>${fmtNum(r.calls)}</td>
                  <td>${fmtNum(r.blocked_consumers)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        `
        : `<div class="empty-state" style="border:none;">No bottlenecks >= 30% blocking FEEDS consumers.</div>`;

      const hRows = audit.hot_chains || [];
      $("#audit-hot-chains").innerHTML = hRows.length
        ? `
          <table>
            <thead><tr><th>Source</th><th>Rel</th><th>Target</th><th>Support</th></tr></thead>
            <tbody>
              ${hRows.map((r) => `
                <tr>
                  <td class="mono">${esc(r.src_name)}</td>
                  <td><span class="badge ${r.rel_type === "FEEDS" ? "q4_dup_swap" : "q2_bridge"}">${esc(r.rel_type)}</span></td>
                  <td class="mono">${esc(r.dst_name)}</td>
                  <td>${fmtNum(r.support)} (${Number(r.strength).toFixed(2)})</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        `
        : `<div class="empty-state" style="border:none;">No hot chains found.</div>`;

      const uRows = audit.uncalled_dead_ends || [];
      $("#audit-uncalled").innerHTML = uRows.length
        ? `
          <table>
            <thead><tr><th>Tool</th><th>Category</th><th>Graph Status</th></tr></thead>
            <tbody>
              ${uRows.map((r) => `
                <tr>
                  <td class="mono">${esc(r.name)}</td>
                  <td>${esc(r.category || "—")}</td>
                  <td><span class="badge ${r.isolated_dead_end ? "err-hi" : "stage"}">${r.isolated_dead_end ? "isolated dead-end" : "schema-linked"}</span></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        `
        : `<div class="empty-state" style="border:none;">No uncalled tools found.</div>`;

      if (state.tab === "proof") renderProof();
    }

    function renderProof() {
      const traceSource = (state.lastCodemode?.cypher_trace?.length ? state.lastCodemode.cypher_trace : state.lastPlan?.cypher_trace) || [];
      const auditTrace = state.lastAudit?.cypher_trace || [];
      const combined = [...traceSource, ...auditTrace];
      $("#proof-trace-list").innerHTML = combined.length
        ? combined.map((tr, i) => `
            <details class="trace-item" ${i === 0 ? "open" : ""}>
              <summary>
                <span><span class="badge stage">${esc(tr.step)}</span> ${esc(tr.description)}</span>
                <span class="mono" style="color: var(--success);">${esc(tr.latency_ms)} ms · ${tr.rows_returned} rows</span>
              </summary>
              <div class="trace-body">
                <pre class="code-box" style="margin-bottom:8px;">${esc(tr.statement)}</pre>
                <pre class="code-box" style="color: var(--text-muted);">${esc(JSON.stringify(tr.parameters, null, 2))}</pre>
              </div>
            </details>
          `).join("")
        : `<div class="empty-state">Run a plan or audit to inspect live parameterized Cypher traces.</div>`;

      const st = (state.health?.stores || {})[state.dataset] || {};
      const ontNodes = (st.ontology_nodes || []).map((n) => `<span class="tool-chip">${esc(n)}</span>`).join("");
      const ontRels = (st.ontology_relationships || []).map((r) => `<span class="badge q3_producer">${esc(r)}</span>`).join("");
      $("#proof-ontology").innerHTML = `
        <div style="margin-bottom:10px; font-size:13px;">
          <div><strong>ID:</strong> <span class="mono">${esc(st.ontology_id || "tag-tool-graph")}</span></div>
          <div><strong>Schema:</strong> <span class="mono" style="color: var(--primary);">${esc(st.ontology_schema || "1.2.0")}</span></div>
          <div><strong>Database:</strong> <span class="mono">${esc(st.database || `stores/${state.dataset}.rl`)}</span> (${esc(st.size_mb)} MB)</div>
        </div>
        <label class="field-label">Node Labels</label>
        <div class="chip-wrap" style="margin-bottom:10px;">${ontNodes}</div>
        <label class="field-label">Relationship Types</label>
        <div class="badge-row">${ontRels}</div>
      `;

      const dbPath = `stores/${state.dataset}.rl`;
      $("#proof-cli-commands").textContent = [
        `# 1. Serve Relate's native MCP endpoint directly over the .rl bundle`,
        `relate serve --database ${dbPath} --mcp 8000 --read-only --preview ontology`,
        ``,
        `# 2. Run TAG's MCP 2.x planner over stdio (or --transport http)`,
        `.venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset ${state.dataset}`,
        ``,
        `# 3. Inspect Ontology 1.2.0 and Q6 bottlenecks directly with Relate CLI`,
        `relate query --database ${dbPath} --read-only --preview ontology "CALL db.ontology.get('json') YIELD ontology RETURN ontology"`,
      ].join("\n");
    }

    async function runAllPlan() {
      const btn = $("#run-btn");
      btn.disabled = true;
      btn.textContent = "Querying Relate…";
      try {
        const sc = activeScenario();
        const rawText = $("#query-input").value.trim();
        const queryArg = (sc && rawText === sc.query_text.trim()) ? sc.id : rawText;
        if (!queryArg) return;

        const [plan, cm] = await Promise.all([
          fetchJson("/api/plan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              query: queryArg,
              dataset: state.dataset,
              k: state.k,
              mode: state.mode,
              include_baselines: true,
            }),
          }),
          fetchJson("/api/codemode", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              query_or_tool_ids: queryArg,
              dataset: state.dataset,
              k: state.k,
              mode: state.mode,
            }),
          }),
        ]);
        renderPlan(plan);
        renderCodemode(cm);
        if (state.tab === "proof") renderProof();
      } catch (err) {
        alert(`Query failed: ${err.message}`);
      } finally {
        btn.disabled = false;
        btn.textContent = "Run TAG Plan";
      }
    }

    async function loadAudit() {
      try {
        const audit = await fetchJson(`/api/audit?dataset=${encodeURIComponent(state.dataset)}&limit=15`);
        renderAudit(audit);
      } catch (err) {
        $("#audit-bottlenecks").innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
      }
    }

    async function init() {
      const [health, scData] = await Promise.all([
        fetchJson("/api/health"),
        fetchJson("/api/scenarios"),
      ]);
      state.health = health;
      state.scenarios = scData.scenarios || [];
      updateHeaderBadges();
      populateScenarios();
      await runAllPlan();
    }

    // Event Wiring
    $$(".tab-btn").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));

    $$("#dataset-toggle .seg-btn").forEach((b) => {
      b.addEventListener("click", async () => {
        state.dataset = b.dataset.dataset;
        $$("#dataset-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
        populateScenarios();
        updateHeaderBadges();
        await runAllPlan();
        if (state.tab === "audit") await loadAudit();
      });
    });

    $$("#mode-toggle .seg-btn").forEach((b) => {
      b.addEventListener("click", async () => {
        state.mode = b.dataset.mode;
        $$("#mode-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
        await runAllPlan();
      });
    });

    $("#k-select").addEventListener("change", async (e) => {
      state.k = Number(e.target.value);
      await runAllPlan();
    });

    $("#scenario-select").addEventListener("change", async (e) => {
      state.activeScenarioId = e.target.value;
      const sc = activeScenario();
      if (sc) {
        $("#query-input").value = sc.query_text;
        renderScenarioBanner(sc);
        await runAllPlan();
      } else {
        renderScenarioBanner(null);
        $("#query-input").focus();
      }
    });

    $("#query-input").addEventListener("input", () => {
      const sc = activeScenario();
      if (!sc || $("#query-input").value.trim() !== sc.query_text.trim()) {
        $("#scenario-select").value = "__custom__";
        state.activeScenarioId = "__custom__";
        renderScenarioBanner(null);
      }
    });

    $("#run-btn").addEventListener("click", runAllPlan);
    $("#refresh-audit-btn").addEventListener("click", loadAudit);
    $("#copy-py-btn").addEventListener("click", async () => {
      const code = $("#cm-python-code").textContent;
      try {
        await navigator.clipboard.writeText(code);
        $("#copy-py-btn").textContent = "Copied!";
        setTimeout(() => ($("#copy-py-btn").textContent = "Copy Python"), 1400);
      } catch {
        // Ignore clipboard failure in headless browsers
      }
    });

    init().catch((err) => {
      $("#relate-status-pill").textContent = `Error: ${err.message}`;
    });
  </script>
</body>
</html>
"""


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
        try:
            yield
        finally:
            planner.close()

    async def index(_request: Request) -> HTMLResponse:
        return HTMLResponse(HTML_TEMPLATE)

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
