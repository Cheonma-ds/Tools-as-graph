/* Graph-First Story Workbench for Tools as Graphs (TAG) on Relate v1.6.0 */

const HERO_ORDER = [
  "looptool-bridge-instagram",
  "looptool-dag-hotels",
  "graphsyn-dag-hotels",
  "graphsyn-bridge-football",
  "graphsyn-rel-sports",
];

const RAW_MULTITURN_IDS = new Set([
  "graphsyn-q3-gps",
  "looptool-q3-youtube-jsearch",
  "looptool-rel-airvisual",
]);

const STORY_OVERRIDES = {
  "looptool-bridge-instagram": {
    miss: "Flat search missed all 3/3 tools",
    summary: "User asks for posts and followers by username — never mentioning the internal 'pk' ID.",
    fix: "Relate finds search_username (Stage 0) and follows FEEDS (user.pk -> pk) to followers_by_pk",
  },
  "looptool-dag-hotels": {
    miss: "Flat search hit 1/3 tools",
    summary: "Competing hotel APIs hide which review endpoints consume the slug converter's hotel_id.",
    fix: "Relate traces hotel_id -> hotel_id to batch scores & summary in parallel (Stage 1)",
  },
  "graphsyn-dag-hotels": {
    miss: "Flat search missed 2/4 tools",
    summary: "Flat search cannot separate slug lookup from downstream review calls or flag broken endpoints.",
    fix: "Relate stages slug converter first, fans out 1->3 parallel review calls, and warns on 100%-err Get Hotels",
  },
  "graphsyn-bridge-football": {
    miss: "Flat search missed Get Sport Categories",
    summary: "Prompt asks for tournaments in 'Men's Leagues', omitting the category lookup step.",
    fix: "Relate traverses upstream FEEDS ([].id -> id) to recover Get Sport Categories in Stage 0",
  },
  "graphsyn-rel-sports": {
    miss: "Flat search missed Event Details (ranked 33% err API)",
    summary: "Competing event tools have similar descriptions but different historical failure rates.",
    fix: "Relate recovers 0%-error Event Details feeding Event Summary (eventId -> event_id)",
  },
};

const PROVENANCE_LABELS = {
  seed: { label: "Direct Match", cls: "", tip: "Retrieved directly by Q1b initial hybrid/vector matcher" },
  q2_bridge: { label: "Graph Bridge", cls: "sky", tip: "Discovered by Q2 traversing FEEDS / FOLLOWED_BY / CO_OCCURS edges" },
  q3_producer: { label: "Missing-Input Producer", cls: "plum", tip: "Injected by Q3 to supply a missing required parameter via FEEDS_PARAM" },
  q4_dup_swap: { label: "Reliable Swap", cls: "mint", tip: "Swapped in by Q4 duplicate-health replacement for a flaky alternative" },
};

// Verified N=300 strided eval & N=500 warm latency benchmarks (audits/task8_smoke_eval.md & task10_02)
const EVAL_SCORECARD = {
  looptool_23k: {
    label: "RapidAPI Catalog (21,468 tools)",
    evalTotal: "4,247",
    hybrid: {
      cards: [
        { title: "Complete Chain@10", value: "51.0%", sub: "TAG 153/300 vs. Flat+Trace 40.0% (+11.0 pp)", tone: "mint" },
        { title: "Multi-Hop (L>=2)@10", value: "54.5%", sub: "TAG 24/44 vs. Flat+Trace 31.8% (+22.7 pp)", tone: "mint" },
        { title: "Producer Coverage@10", value: "88.9%", sub: "8/9 active pairs vs. Flat+Trace 42.9% (3/7)", tone: "plum" },
        { title: "vs. Multi-Turn Retry", value: "1 Shot", sub: "51.0% (1,277 tok) vs. Iter 29.0% (1.16 rnds, 1,441 tok)", tone: "sky" },
      ],
      rows: [
        ["All Full@10 (100% of gold tools in top 10)", "0.5100 (153/300)", "0.4000 (120/300)", "0.2567", "+11.0 pp"],
        ["L>=2 Full@10 (multi-hop chains, n=44)", "0.5455 (24/44)", "0.3182 (14/44)", "0.0909", "+22.7 pp"],
        ["L>=2 Bridge@10 (hidden bridge recall)", "0.5000", "0.3667", "0.2095", "+13.3 pp"],
        ["ProdCov Req@10 (required-param producer found)", "0.8889 (8/9)", "0.4286 (3/7)", "0.5000", "+46.0 pp"],
        ["Mean Err@10 (historical failure rate, lower better)", "0.1017", "0.1278", "0.1312", "-20%"],
        ["Full@B=6000 (under 6,000-token budget)", "0.6933", "0.5000", "0.4700", "+19.3 pp"],
        ["Regime 2: FDR-Iterative (1 shot vs retry rounds)", "0.5100 (1 rnd)", "—", "0.2900 (1.16 rnd)", "+22.0 pp"],
        ["Warm Relate Hot-Path Latency (P50 / P95)", "32.98 / 45.27 ms", "23.67 / 34.42 ms", "20.83 / 29.49 ms", "Q1b+Q2+Q3+Q4"],
      ],
    },
    vec: {
      cards: [
        { title: "Complete Chain@10", value: "34.0%", sub: "TAG 102/300 vs. Flat+Trace 26.3% (+7.7 pp)", tone: "mint" },
        { title: "Multi-Hop (L>=2)@10", value: "36.4%", sub: "TAG 16/44 vs. Flat+Trace 20.5% (+15.9 pp)", tone: "mint" },
        { title: "Producer Coverage@10", value: "87.5%", sub: "TAG 87.5% vs. Flat+Trace 50.0% (+37.5 pp)", tone: "plum" },
        { title: "Warm Vector P50 / P95", value: "21.5 / 27.4 ms", sub: "P95 exceeds <20 ms target on exact NONE index", tone: "sky" },
      ],
      rows: [
        ["All Full@10 (100% of gold tools in top 10)", "0.3400 (102/300)", "0.2633 (79/300)", "0.2567", "+7.7 pp"],
        ["L>=2 Full@10 (multi-hop chains, n=44)", "0.3636 (16/44)", "0.2045 (9/44)", "0.2045", "+15.9 pp"],
        ["L>=2 Bridge@10 (hidden bridge recall)", "0.3286", "0.2667", "0.2095", "+6.2 pp"],
        ["ProdCov Req@10 (required-param producer found)", "0.8750", "0.5000", "0.3333", "+37.5 pp"],
        ["Mean Err@10 (historical failure rate, lower better)", "0.1063", "0.1312", "0.1365", "-19%"],
        ["Full@B=6000 (under 6,000-token budget)", "0.5467", "0.4733", "0.4600", "+7.3 pp"],
        ["Regime 2: FDR-Iterative (1 shot vs retry rounds)", "0.3400 (1 rnd)", "—", "0.2733 (1.16 rnd)", "+6.7 pp"],
        ["Warm Relate Hot-Path Latency (P50 / P95)", "21.52 / 27.36 ms", "—", "11.91 / 13.76 ms", "Exact NONE"],
      ],
    },
  },
  graphsyn: {
    label: "Multi-Domain APIs (14,730 tools)",
    evalTotal: "4,971",
    hybrid: {
      cards: [
        { title: "Complete Chain@10", value: "41.3%", sub: "TAG 124/300 vs. Flat+Trace 30.3% (+11.0 pp)", tone: "mint" },
        { title: "Multi-Hop (L>=2)@10", value: "37.0%", sub: "TAG 51/138 vs. Flat+Trace 22.5% (+14.5 pp)", tone: "mint" },
        { title: "Producer Coverage@10", value: "92.3%", sub: "24/26 active pairs vs. Flat+Trace 65.0% (13/20)", tone: "plum" },
        { title: "vs. Multi-Turn Retry", value: "1 Shot", sub: "41.3% (1,053 tok) vs. Iter 27.3% (1.84 rnds, 1,972 tok)", tone: "sky" },
      ],
      rows: [
        ["All Full@10 (100% of gold tools in top 10)", "0.4133 (124/300)", "0.3033 (91/300)", "0.2167", "+11.0 pp"],
        ["L>=2 Full@10 (multi-hop chains, n=138)", "0.3696 (51/138)", "0.2246 (31/138)", "0.1377", "+14.5 pp"],
        ["L>=2 Bridge@10 (hidden bridge recall)", "0.5201", "0.4172", "0.3192", "+10.3 pp"],
        ["ProdCov Req@10 (required-param producer found)", "0.9231 (24/26)", "0.6500 (13/20)", "0.5882", "+27.3 pp"],
        ["Mean Err@10 (historical failure rate, lower better)", "0.0668", "0.0884", "0.0862", "-24%"],
        ["Full@B=6000 (under 6,000-token budget)", "0.6467", "0.3633", "0.3533", "+28.3 pp"],
        ["Regime 2: FDR-Iterative (1 shot vs retry rounds)", "0.4133 (1 rnd)", "—", "0.2733 (1.84 rnd)", "+14.0 pp"],
        ["Warm Relate Hot-Path Latency (P50 / P95)", "27.37 / 37.61 ms", "18.92 / 28.63 ms", "16.20 / 23.27 ms", "Q1b+Q2+Q3+Q4"],
      ],
    },
    vec: {
      cards: [
        { title: "Complete Chain@10", value: "36.3%", sub: "TAG 109/300 vs. Flat+Trace 18.3% (+18.0 pp)", tone: "mint" },
        { title: "Multi-Hop (L>=2)@10", value: "35.5%", sub: "TAG 49/138 vs. Flat+Trace 13.8% (+21.7 pp)", tone: "mint" },
        { title: "Producer Coverage@10", value: "92.0%", sub: "TAG 92.0% vs. Flat+Trace 47.1% (+44.9 pp)", tone: "plum" },
        { title: "Warm Vector P50 / P95", value: "17.4 / 18.6 ms", sub: "Passes <20 ms P95 target on 14.7k exact NONE", tone: "sky" },
      ],
      rows: [
        ["All Full@10 (100% of gold tools in top 10)", "0.3633 (109/300)", "0.1833 (55/300)", "0.1600", "+18.0 pp"],
        ["L>=2 Full@10 (multi-hop chains, n=138)", "0.3551", "0.1377", "0.1159", "+21.7 pp"],
        ["L>=2 Bridge@10 (hidden bridge recall)", "0.4532", "0.3253", "0.2825", "+12.8 pp"],
        ["ProdCov Req@10 (required-param producer found)", "0.9200", "0.4706", "0.5000", "+44.9 pp"],
        ["Mean Err@10 (historical failure rate, lower better)", "0.0672", "0.1003", "0.0899", "-33%"],
        ["Full@B=6000 (under 6,000-token budget)", "0.5500", "0.3500", "0.3300", "+20.0 pp"],
        ["Regime 2: FDR-Iterative (1 shot vs retry rounds)", "0.3633 (1 rnd)", "—", "0.1767 (1.84 rnd)", "+18.7 pp"],
        ["Warm Relate Hot-Path Latency (P50 / P95)", "17.43 / 18.64 ms", "—", "8.57 / 9.31 ms", "<20 ms P95 Pass"],
      ],
    },
  },
};

const state = {
  dataset: "looptool_23k",
  mode: "hybrid",
  k: 10,
  tab: "agent",
  showRawPresets: false,
  graphScope: "chain",
  baseline: "fdr_flat",
  layers: { feeds: true, followed: true, cooccurs: false },
  selectedNodeId: null,
  hoveredNodeId: null,
  selectedToolIds: new Set(),
  cmScope: "chain",
  cmDirty: false,
  uncalledFilter: "all",
  auditFilter: "",
  evalDataset: "looptool_23k",
  evalMode: "hybrid",
  proofSource: "plan",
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

function showError(msg) {
  $("#error-banner-text").textContent = msg;
  $("#error-banner").classList.remove("hidden");
}

function clearError() {
  $("#error-banner").classList.add("hidden");
}

function activeScenario() {
  return state.scenarios.find((s) => s.id === state.activeScenarioId) || null;
}

function formatToolName(name) {
  const raw = String(name || "");
  const idx = raw.indexOf("_for_");
  if (idx > 0) {
    const shortPart = raw.slice(0, idx);
    const providerPart = raw.slice(idx + 5).replace(/_for_/g, " · ");
    return { short: shortPart, provider: providerPart, full: raw };
  }
  return { short: raw, provider: "", full: raw };
}

function truncateText(text, maxLen) {
  const s = String(text || "");
  return s.length > maxLen ? s.slice(0, maxLen - 1) + "…" : s;
}

function provInfo(prov) {
  return PROVENANCE_LABELS[prov] || { label: prov || "Unknown", cls: "", tip: "" };
}

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, opts);
  const body = await res.json();
  if (!res.ok) {
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return body;
}

/* ---------------- Runtime Connected Chain Helpers ---------------- */

function computeConnectedIds(plan) {
  const edges = plan?.graph_edges || [];
  const candidates = plan?.tag_candidates || [];
  const candSet = new Set(candidates.map((c) => c.tool_id));
  const rankMap = new Map(candidates.map((c) => [c.tool_id, c.rank]));

  const ids = new Set();
  const valueFlowFeeds = edges.filter((e) => e.rel_type === "FEEDS" && e.match_kind === "value_flow");
  const primaryEdges = valueFlowFeeds.length
    ? valueFlowFeeds
    : edges.filter((e) => e.rel_type === "FEEDS" || e.rel_type === "FOLLOWED_BY");

  primaryEdges.forEach((e) => {
    if (candSet.has(e.src)) ids.add(e.src);
    if (candSet.has(e.dst)) ids.add(e.dst);
  });

  // Include FOLLOWED_BY edges touching primary nodes
  edges.forEach((e) => {
    if (e.rel_type === "FOLLOWED_BY" && (ids.has(e.src) || ids.has(e.dst))) {
      if (candSet.has(e.src)) ids.add(e.src);
      if (candSet.has(e.dst)) ids.add(e.dst);
    }
  });

  // Include high-rank CO_OCCURS peers adjacent to FEEDS nodes
  const feedsAnchors = new Set();
  edges
    .filter((e) => e.rel_type === "FEEDS")
    .forEach((e) => {
      feedsAnchors.add(e.src);
      feedsAnchors.add(e.dst);
    });
  edges.forEach((e) => {
    if (e.rel_type !== "CO_OCCURS") return;
    if (feedsAnchors.has(e.src) && (rankMap.get(e.dst) ?? 99) <= 6) ids.add(e.dst);
    if (feedsAnchors.has(e.dst) && (rankMap.get(e.src) ?? 99) <= 6) ids.add(e.src);
  });

  if (!ids.size) {
    candidates.slice(0, 5).forEach((c) => ids.add(c.tool_id));
  }
  return ids;
}

function computeDefaultCodemodeIds(plan) {
  const edges = plan?.graph_edges || [];
  const candidates = plan?.tag_candidates || [];
  const candById = new Map(candidates.map((c) => [c.tool_id, c]));
  const valueEdges = edges.filter(
    (e) => e.rel_type === "FEEDS" && e.match_kind === "value_flow" && candById.has(e.src) && candById.has(e.dst)
  );
  if (!valueEdges.length) {
    return Array.from(computeConnectedIds(plan)).slice(0, 5);
  }

  // Pick strongest connected value_flow component (preferring producer hubs)
  const adj = new Map();
  const scoreEdge = new Map();
  valueEdges.forEach((e) => {
    if (!adj.has(e.src)) adj.set(e.src, new Set());
    if (!adj.has(e.dst)) adj.set(e.dst, new Set());
    adj.get(e.src).add(e.dst);
    adj.get(e.dst).add(e.src);
    scoreEdge.set(e.src, (scoreEdge.get(e.src) || 0) + Number(e.weight || 0.5) + (candById.get(e.src)?.is_gold ? 1 : 0));
    scoreEdge.set(e.dst, (scoreEdge.get(e.dst) || 0) + Number(e.weight || 0.5) + (candById.get(e.dst)?.is_gold ? 1 : 0));
  });

  const visited = new Set();
  let bestComp = [];
  let bestScore = -1;
  for (const start of adj.keys()) {
    if (visited.has(start)) continue;
    const comp = [];
    const stack = [start];
    visited.add(start);
    let compScore = 0;
    while (stack.length) {
      const cur = stack.pop();
      comp.push(cur);
      compScore += scoreEdge.get(cur) || 0;
      for (const nxt of adj.get(cur) || []) {
        if (!visited.has(nxt)) {
          visited.add(nxt);
          stack.push(nxt);
        }
      }
    }
    if (compScore > bestScore) {
      bestScore = compScore;
      bestComp = comp;
    }
  }

  const chosen = new Set(bestComp);
  // Add high-rank CO_OCCURS / FOLLOWED_BY peer if component is small
  edges.forEach((e) => {
    if (chosen.size >= 6) return;
    if ((e.rel_type === "CO_OCCURS" || e.rel_type === "FOLLOWED_BY") && chosen.has(e.src) && candById.has(e.dst)) {
      if ((candById.get(e.dst).rank ?? 99) <= 5) chosen.add(e.dst);
    }
    if ((e.rel_type === "CO_OCCURS" || e.rel_type === "FOLLOWED_BY") && chosen.has(e.dst) && candById.has(e.src)) {
      if ((candById.get(e.src).rank ?? 99) <= 5) chosen.add(e.src);
    }
  });

  // Preserve candidate rank order
  return candidates.filter((c) => chosen.has(c.tool_id)).map((c) => c.tool_id);
}

/* ---------------- Header, Tabs & Scenarios ---------------- */

function updateHeaderStatus() {
  const h = state.health;
  const pill = $("#relate-status-pill");
  if (h) {
    const st = (h.stores || {})[state.dataset] || {};
    const emb = state.lastPlan?.embedding_mode || h.embedder?.active_custom_mode || "ready";
    const embLabel = emb === "cached preset" ? "BGE-v1.5 preset" : emb;
    const rss = st.rss_mb ? `${st.rss_mb} MB RSS` : "live";
    pill.innerHTML = `<span class="pill-dot"></span> ${esc(h.relate_version || "Relate v1.6.0")} · Live`;
    pill.title = [
      `Database: ${st.database || `stores/${state.dataset}.rl`} (${st.size_mb ?? "?"} MB)`,
      `Server RSS: ${rss} | Catalog: ${fmtNum(st.catalog_tools)} tools`,
      `Ontology: 1.2.0 (${(st.ontology_nodes || []).length} node labels, ${(st.ontology_relationships || []).length} rel types)`,
      `Query mode: ${embLabel}`,
    ].join("\n");
  }
  const traceCount = activeTraceList().length;
  $("#proof-btn-meta").textContent = `${traceCount} ${traceCount === 1 ? "query" : "queries"}`;
}

function setTab(tab) {
  state.tab = tab;
  $$(".tab-btn").forEach((b) => {
    const isAct = b.dataset.tab === tab;
    b.classList.toggle("active", isAct);
    b.setAttribute("aria-selected", String(isAct));
  });
  ["agent", "codemode", "audit", "eval"].forEach((t) => {
    $(`#tab-${t}`).classList.toggle("hidden", t !== tab);
  });
  $("#query-panel").classList.toggle("hidden", tab === "audit" || tab === "eval");

  if (tab === "codemode" && state.lastPlan && (!state.lastCodemode || state.cmDirty)) {
    compileSelectedCodemode();
  }
  if (tab === "audit" && (!state.lastAudit || state.lastAudit.dataset !== state.dataset)) {
    loadAudit();
  }
  if (tab === "eval") {
    renderEvalScorecard();
  }
}

function populateScenarios(preferredId = null) {
  const sel = $("#scenario-select");
  const forDs = state.scenarios.filter((s) => s.dataset === state.dataset);
  const filtered = state.showRawPresets ? forDs : forDs.filter((s) => !RAW_MULTITURN_IDS.has(s.id));

  filtered.sort((a, b) => {
    const ia = HERO_ORDER.indexOf(a.id);
    const ib = HERO_ORDER.indexOf(b.id);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });

  sel.innerHTML = "";
  filtered.forEach((sc) => {
    const opt = document.createElement("option");
    opt.value = sc.id;
    const rawTag = RAW_MULTITURN_IDS.has(sc.id) ? " [Raw Multi-Turn]" : "";
    opt.textContent = `${sc.title} — ${sc.category}${rawTag}`;
    sel.appendChild(opt);
  });

  const customOpt = document.createElement("option");
  customOpt.value = "__custom__";
  customOpt.textContent = "Custom free-text prompt…";
  sel.appendChild(customOpt);

  const pick = preferredId && filtered.some((s) => s.id === preferredId)
    ? filtered.find((s) => s.id === preferredId)
    : filtered[0] || null;

  if (pick) {
    state.activeScenarioId = pick.id;
    sel.value = pick.id;
    $("#query-input").value = pick.query_text;
    renderStoryBar(pick, null);
  } else {
    state.activeScenarioId = "__custom__";
    sel.value = "__custom__";
    renderStoryBar(null, null);
  }
}

function renderStoryBar(sc, plan) {
  const bar = $("#story-bar");
  if (!sc) {
    bar.classList.add("hidden");
    return;
  }
  const ov = STORY_OVERRIDES[sc.id];
  const cov = plan?.comparison?.gold_coverage;
  bar.classList.remove("hidden");

  if (ov) {
    $("#story-miss").textContent = cov
      ? `Flat Search: ${cov.fdr_flat_hits}/${cov.gold_total}`
      : ov.miss;
    $("#story-summary").textContent = ov.summary;
    $("#story-fix").textContent = cov
      ? `TAG Graph: ${cov.tag_hits}/${cov.gold_total}`
      : ov.fix;
  } else {
    $("#story-miss").textContent = cov ? `Flat: ${cov.fdr_flat_hits}/${cov.gold_total}` : "Flat Search Missed";
    $("#story-summary").textContent = `${sc.why_fdr_fails} ${sc.how_tag_fixes}`;
    $("#story-fix").textContent = cov ? `TAG: ${cov.tag_hits}/${cov.gold_total}` : "Relate Recovered";
  }
}

/* ---------------- Tab 1: Plan KPIs, Interactive SVG & Diff Panel ---------------- */

function renderPlan(plan) {
  state.lastPlan = plan;
  state.selectedNodeId = null;
  state.hoveredNodeId = null;
  state.cmScope = "chain";
  state.selectedToolIds = new Set(computeDefaultCodemodeIds(plan));
  state.cmDirty = true;

  renderStoryBar(activeScenario(), plan);
  updateHeaderStatus();

  const cov = plan.comparison?.gold_coverage;
  const tok = plan.token_savings || {};
  const lat = plan.latencies_ms || {};
  const recFlat = plan.comparison?.recovered_vs_fdr_flat || [];

  const kpi1Title = cov ? "Gold Chain Recall" : "Graph-Recovered Tools";
  const kpi1Val = cov
    ? `TAG ${cov.tag_hits}/${cov.gold_total}`
    : `+${recFlat.length} tools`;
  const kpi1Sub = cov
    ? `Flat ${cov.fdr_flat_hits}/${cov.gold_total} · Flat+Trace ${cov.fdr_trace_hits}/${cov.gold_total}`
    : "Surfaced beyond Flat Search top-k";

  const producerCount = (plan.tag_candidates || []).filter((t) => t.provenance === "q3_producer").length;
  const bridgeCount = (plan.tag_candidates || []).filter((t) => t.provenance === "q2_bridge").length;
  const edgeCount = (plan.graph_edges || []).filter((e) => e.rel_type === "FEEDS" || e.rel_type === "FOLLOWED_BY").length;

  $("#plan-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">${esc(kpi1Title)}</div>
      <div class="kpi-value" style="color: var(--mint);">${esc(kpi1Val)}</div>
      <div class="kpi-sub">${esc(kpi1Sub)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Catalog Pruned to Top-K</div>
      <div class="kpi-value" style="color: var(--plum);">${esc(tok.pct_of_catalog ?? 0)}%</div>
      <div class="kpi-sub">${fmtNum(tok.tag_tokens)} of ${fmtNum(tok.catalog_total_tokens)} tokens (${esc(tok.reduction_ratio)}&times; smaller)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Live Relate Query Time</div>
      <div class="kpi-value">${esc(lat.tag_relate_hot_ms ?? 0)} ms</div>
      <div class="kpi-sub" title="Q1b seeds ${esc(lat.q1b_ms)} ms · Q2 traverse ${esc(lat.q2_ms)} ms · Q3 gaps ${esc(lat.q3_ms)} ms · Q4 staging ${esc(lat.q4_ms)} ms">Seeds ${esc(lat.q1b_ms)} · Graph ${esc(((lat.q2_ms || 0) + (lat.q3_ms || 0) + (lat.q4_ms || 0)).toFixed(1))} ms</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Graph Structure</div>
      <div class="kpi-value" style="color: var(--sky);">${(plan.q4_stages || []).length} stages · ${edgeCount} links</div>
      <div class="kpi-sub">${bridgeCount} bridges · ${producerCount} input producers</div>
    </div>
  `;

  updateSelectedCountLabel();
  renderGraphSvg();
  renderNodeInspector();
  renderDiffPanel();
  renderFullCompareColumns(plan);
  renderProofDrawer();
}

function updateSelectedCountLabel() {
  const n = state.selectedToolIds.size;
  $("#selected-count-label").textContent = `${n} ${n === 1 ? "tool" : "tools"} selected for Code-Mode compilation`;
}

function visibleGraphData() {
  const plan = state.lastPlan;
  if (!plan) return { stages: [], edges: [] };

  const allStages = plan.q4_stages || [];
  const connected = state.graphScope === "chain" ? computeConnectedIds(plan) : null;

  const stages = allStages
    .map((st) => ({
      ...st,
      tools: connected ? st.tools.filter((t) => connected.has(t.tool_id)) : st.tools,
    }))
    .filter((st) => st.tools.length > 0);

  const visibleIds = new Set(stages.flatMap((s) => s.tools.map((t) => t.tool_id)));
  const edges = (plan.graph_edges || []).filter((e) => {
    if (!visibleIds.has(e.src) || !visibleIds.has(e.dst)) return false;
    if (e.rel_type === "FEEDS" && !state.layers.feeds) return false;
    if (e.rel_type === "FOLLOWED_BY" && !state.layers.followed) return false;
    if (e.rel_type === "CO_OCCURS" && !state.layers.cooccurs) return false;
    return true;
  });

  return { stages, edges };
}

function renderGraphSvg() {
  const wrap = $("#graph-svg-wrap");
  const { stages, edges } = visibleGraphData();
  if (!stages.length) {
    wrap.innerHTML = `<div class="empty-state">No connected tools match the current scope. Try switching to "All Top-K".</div>`;
    return;
  }

  const nodeW = 246;
  const nodeH = 58;
  const rowGap = 24;
  const padX = 36;
  const padY = 48;
  const minGap = stages.length <= 2 ? 210 : 165;
  const colW = nodeW + minGap;
  const maxRows = Math.max(...stages.map((s) => s.tools.length), 1);
  const svgW = Math.max(820, stages.length * nodeW + (stages.length - 1) * minGap + padX * 2);
  const svgH = Math.max(250, padY + maxRows * (nodeH + rowGap) + 32);

  const candById = new Map((state.lastPlan?.tag_candidates || []).map((c) => [c.tool_id, c]));
  const pos = {};
  let headersSvg = "";
  let nodesSvg = "";

  stages.forEach((st, cIdx) => {
    const x = padX + cIdx * colW;
    const stageLabel = cIdx === 0
      ? `STAGE ${st.stage_idx} · ${st.tools.length > 1 ? "Run in Parallel" : "Run First"}`
      : `STAGE ${st.stage_idx} · After Stage ${st.stage_idx - 1}`;
    headersSvg += `<text x="${x}" y="26" fill="#A8ABB8" font-size="11.5" font-weight="700" letter-spacing="0.4" font-family="Plus Jakarta Sans, sans-serif">${esc(stageLabel)}</text>`;

    st.tools.forEach((t, rIdx) => {
      const y = padY + rIdx * (nodeH + rowGap);
      pos[t.tool_id] = { x, y, cx: x + nodeW / 2, cy: y + nodeH / 2, stageIdx: st.stage_idx };

      const fullCand = candById.get(t.tool_id) || t;
      const pv = provInfo(t.provenance);
      const isSelected = state.selectedNodeId === t.tool_id;
      const stroke = isSelected
        ? "#D8B4FE"
        : t.is_gold
        ? "#6EE7B7"
        : pv.cls === "plum"
        ? "#D8B4FE"
        : pv.cls === "sky"
        ? "#7DD3FC"
        : "#323642";
      const fill = t.is_gold ? "#142723" : "#1E212B";

      const fn = formatToolName(t.name);
      const line1 = truncateText(fn.short, 28);
      const line2 = fn.provider
        ? truncateText(fn.provider, 31)
        : `${pv.label}${fullCand.error_rate >= 0.3 && fullCand.call_count >= 5 ? ` · ${(fullCand.error_rate * 100).toFixed(0)}% err` : ""}`;
      const badgeDot = t.is_gold ? "★ " : "";
      const inCm = state.selectedToolIds.has(t.tool_id);

      nodesSvg += `
        <g class="svg-node ${isSelected ? "selected" : ""}" data-node-id="${esc(t.tool_id)}">
          <title>${esc(t.name)} — ${esc(pv.label)}${t.is_gold ? " (Gold)" : ""}</title>
          <rect x="${x}" y="${y}" width="${nodeW}" height="${nodeH}" rx="11" fill="${fill}" stroke="${stroke}" stroke-width="${isSelected ? "2.4" : "1.6"}" />
          <text x="${x + 12}" y="${y + 22}" fill="#ECECF1" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace">${esc(badgeDot + line1)}</text>
          <text x="${x + 12}" y="${y + 40}" fill="#A8ABB8" font-size="11" font-family="Plus Jakarta Sans, sans-serif">${esc(line2)}</text>
          ${inCm ? `<circle cx="${x + nodeW - 14}" cy="${y + 15}" r="4.5" fill="#D8B4FE"><title>Included in Code-Mode</title></circle>` : ""}
        </g>
      `;
    });
  });

  // Group edges by unordered/directed pair to prevent pixel-for-pixel overlap
  const pairGroups = new Map();
  edges.forEach((e) => {
    const key = `${e.src}-->${e.dst}`;
    if (!pairGroups.has(key)) pairGroups.set(key, []);
    pairGroups.get(key).push(e);
  });

  let edgesSvg = "";
  let labelsSvg = "";
  let sameStageIdx = 0;

  pairGroups.forEach((group) => {
    group.forEach((e, idxInGroup) => {
      const a = pos[e.src];
      const b = pos[e.dst];
      if (!a || !b) return;

      const isFeeds = e.rel_type === "FEEDS";
      const isFollowed = e.rel_type === "FOLLOWED_BY";
      const isSchema = isFeeds && e.match_kind === "schema_match";
      const color = isFeeds ? "#6EE7B7" : isFollowed ? "#7DD3FC" : "#D8B4FE";
      const strokeW = isFeeds ? (isSchema ? "1.5" : "2.4") : isFollowed ? "1.8" : "1.3";
      const opacity = isFeeds ? (isSchema ? "0.6" : "0.92") : isFollowed ? "0.8" : "0.45";
      const dash = isSchema
        ? `stroke-dasharray="3 3"`
        : isFollowed
        ? `stroke-dasharray="6 4"`
        : e.rel_type === "CO_OCCURS"
        ? `stroke-dasharray="2 4"`
        : "";
      const marker = e.rel_type === "CO_OCCURS"
        ? ""
        : `marker-end="url(#arrow-${e.rel_type})"`;

      const laneOffset = group.length > 1 ? (idxInGroup === 0 ? -12 : 12 + (idxInGroup - 1) * 14) : 0;
      let pathD = "";
      let labelX = 0;
      let labelY = 0;

      if (Math.abs(a.x - b.x) < 10) {
        // Same-stage arc routed neatly along the left/right outside of that column
        const isLastCol = a.stageIdx === stages[stages.length - 1].stage_idx && stages.length > 1;
        const side = isLastCol ? 1 : -1;
        const anchorX = side === 1 ? a.x + nodeW : a.x;
        const bow = 28 + (sameStageIdx % 4) * 12 + idxInGroup * 10;
        sameStageIdx += 1;
        const cX = anchorX + side * bow;
        pathD = `M ${anchorX} ${a.cy} C ${cX} ${a.cy}, ${cX} ${b.cy}, ${anchorX + side * 4} ${b.cy}`;
        labelX = anchorX + side * (bow * 0.72);
        labelY = (a.cy + b.cy) / 2;
      } else if (a.x < b.x) {
        const x1 = a.x + nodeW;
        const x2 = b.x - 5;
        const y1 = a.cy + laneOffset * 0.55;
        const y2 = b.cy + laneOffset * 0.55;
        const mx = (x1 + x2) / 2;
        const cyOff = laneOffset * 1.4;
        pathD = `M ${x1} ${y1} C ${mx} ${y1 + cyOff}, ${mx} ${y2 + cyOff}, ${x2} ${y2}`;
        labelX = mx;
        labelY = (y1 + y2) / 2 + cyOff * 0.75;
      } else {
        // Backward sequence arc routed cleanly above/below cards
        const x1 = a.x;
        const x2 = b.x + nodeW + 5;
        const mx = (x1 + x2) / 2;
        const arch = -34 - idxInGroup * 14;
        pathD = `M ${x1} ${a.cy} C ${mx} ${a.cy + arch}, ${mx} ${b.cy + arch}, ${x2} ${b.cy}`;
        labelX = mx;
        labelY = (a.cy + b.cy) / 2 + arch * 0.7;
      }

      const tip = e.from_key && e.to_param
        ? `${e.src_name} --[${e.rel_type} (${e.match_kind || "trace"}): ${e.from_key} -> ${e.to_param}, conf=${Number(e.weight || 0).toFixed(2)}]--> ${e.dst_name}`
        : `${e.src_name} --[${e.rel_type} (support=${e.count ?? "?"}, weight=${Number(e.weight || 0).toFixed(2)})]--> ${e.dst_name}`;

      edgesSvg += `
        <g class="svg-edge" data-src="${esc(e.src)}" data-dst="${esc(e.dst)}" data-rel="${esc(e.rel_type)}">
          <title>${esc(tip)}</title>
          <path class="edge-line" d="${pathD}" fill="none" stroke="${color}" stroke-width="${strokeW}" stroke-opacity="${opacity}" ${dash} ${marker} />
        </g>
      `;

      if (isFeeds && e.from_key && e.to_param && !isSchema) {
        const keyText = truncateText(`${e.from_key} -> ${e.to_param}`, 24);
        const pillW = Math.max(76, keyText.length * 6.8 + 14);
        labelsSvg += `
          <g class="svg-edge" data-src="${esc(e.src)}" data-dst="${esc(e.dst)}" data-rel="FEEDS">
            <title>${esc(tip)}</title>
            <rect x="${labelX - pillW / 2}" y="${labelY - 10}" width="${pillW}" height="19" rx="9" fill="#0E0F13" stroke="rgba(110, 231, 183, 0.5)" stroke-width="1" />
            <text x="${labelX}" y="${labelY + 3}" text-anchor="middle" fill="#6EE7B7" font-size="10.5" font-weight="600" font-family="JetBrains Mono, monospace">${esc(keyText)}</text>
          </g>
        `;
      }
    });
  });

  wrap.innerHTML = `
    <svg width="100%" viewBox="0 0 ${svgW} ${svgH}" style="min-width: ${Math.min(svgW, 740)}px; height: auto;" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <marker id="arrow-FEEDS" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#6EE7B7" />
        </marker>
        <marker id="arrow-FOLLOWED_BY" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#7DD3FC" />
        </marker>
      </defs>
      ${headersSvg}
      ${edgesSvg}
      ${nodesSvg}
      ${labelsSvg}
    </svg>
  `;

  $$("#graph-svg-wrap .svg-node").forEach((el) => {
    const nid = el.dataset.nodeId;
    el.addEventListener("mouseenter", () => applyGraphHighlight(nid));
    el.addEventListener("mouseleave", () => applyGraphHighlight(state.selectedNodeId));
    el.addEventListener("click", () => {
      state.selectedNodeId = state.selectedNodeId === nid ? null : nid;
      renderGraphSvg();
      renderNodeInspector();
      renderDiffPanel();
    });
  });

  if (state.selectedNodeId) {
    applyGraphHighlight(state.selectedNodeId);
  }
}

function applyGraphHighlight(focusId) {
  const nodes = $$("#graph-svg-wrap .svg-node");
  const edgeEls = $$("#graph-svg-wrap .svg-edge");
  if (!focusId) {
    nodes.forEach((n) => n.classList.remove("dimmed"));
    edgeEls.forEach((e) => e.classList.remove("dimmed", "highlighted"));
    return;
  }

  const neighbors = new Set([focusId]);
  edgeEls.forEach((el) => {
    const s = el.dataset.src;
    const d = el.dataset.dst;
    if (s === focusId || d === focusId) {
      neighbors.add(s);
      neighbors.add(d);
      el.classList.add("highlighted");
      el.classList.remove("dimmed");
    } else {
      el.classList.remove("highlighted");
      el.classList.add("dimmed");
    }
  });
  nodes.forEach((n) => {
    n.classList.toggle("dimmed", !neighbors.has(n.dataset.nodeId));
  });
}

function renderNodeInspector() {
  const box = $("#node-inspector");
  const nid = state.selectedNodeId;
  const plan = state.lastPlan;
  if (!nid || !plan) {
    box.innerHTML = `<div class="inspector-empty">Click any node in the graph to inspect incoming producers, outgoing consumers, historical reliability, and Code-Mode selection.</div>`;
    return;
  }

  const cand = (plan.tag_candidates || []).find((c) => c.tool_id === nid);
  if (!cand) return;

  const pv = provInfo(cand.provenance);
  const edges = plan.graph_edges || [];
  const incoming = edges.filter((e) => e.dst === nid && (e.rel_type === "FEEDS" || e.rel_type === "FOLLOWED_BY"));
  const outgoing = edges.filter((e) => e.src === nid && (e.rel_type === "FEEDS" || e.rel_type === "FOLLOWED_BY"));
  const inCm = state.selectedToolIds.has(nid);
  const errText = cand.error_rate != null && cand.call_count >= 5
    ? `${(Number(cand.error_rate) * 100).toFixed(0)}% error (${cand.call_count} calls)`
    : `${cand.call_count || 0} training calls`;

  const fmtEdgeItem = (e, isIn) => {
    const peer = isIn ? e.src_name : e.dst_name;
    const keyTag = e.from_key && e.to_param ? ` (${e.from_key} -> ${e.to_param})` : "";
    return `<li><span class="badge ${e.rel_type === "FEEDS" ? "mint" : "sky"}">${esc(e.rel_type)}</span> <span class="mono">${esc(formatToolName(peer).short)}</span>${esc(keyTag)}</li>`;
  };

  box.innerHTML = `
    <div class="inspector-head">
      <div>
        <div class="tool-title-main">${esc(cand.name)}</div>
        <div class="badge-row">
          <span class="badge stage">Stage ${cand.stage_idx}</span>
          <span class="badge ${pv.cls}" title="${esc(pv.tip)}">${esc(pv.label)}</span>
          ${cand.is_gold ? `<span class="badge mint">Eval Gold</span>` : ""}
          <span class="badge ${cand.error_rate >= 0.3 && cand.call_count >= 5 ? "rose" : ""}">${esc(errText)}</span>
        </div>
      </div>
      <label class="check-inline">
        <input type="checkbox" id="inspector-cm-toggle" ${inCm ? "checked" : ""} />
        <span>Include in Code-Mode</span>
      </label>
    </div>
    <div class="col-sub" style="margin-bottom:8px;">${esc(cand.description || "No description")}</div>
    <div class="inspector-grid">
      <div>
        <strong style="font-size:12px;">Incoming Links (What Feeds This?)</strong>
        ${incoming.length ? `<ul class="inspector-list">${incoming.map((e) => fmtEdgeItem(e, true)).join("")}</ul>` : `<div class="col-sub" style="margin-top:4px;">None in current subgraph (entry stage)</div>`}
      </div>
      <div>
        <strong style="font-size:12px;">Outgoing Links (What Can Consume This?)</strong>
        ${outgoing.length ? `<ul class="inspector-list">${outgoing.map((e) => fmtEdgeItem(e, false)).join("")}</ul>` : `<div class="col-sub" style="margin-top:4px;">Terminal step in current subgraph</div>`}
      </div>
    </div>
  `;

  $("#inspector-cm-toggle").addEventListener("change", (ev) => {
    if (ev.target.checked) state.selectedToolIds.add(nid);
    else state.selectedToolIds.delete(nid);
    state.cmDirty = true;
    updateSelectedCountLabel();
    renderGraphSvg();
  });
}

function causalReasonForTool(item, plan) {
  const edges = plan.graph_edges || [];
  const incomingFeeds = edges.find((e) => e.dst === item.tool_id && e.rel_type === "FEEDS");
  const outgoingFeeds = edges.find((e) => e.src === item.tool_id && e.rel_type === "FEEDS");
  const incomingSeq = edges.find((e) => e.dst === item.tool_id && e.rel_type === "FOLLOWED_BY");

  if (item.provenance === "q3_producer" && outgoingFeeds) {
    return `Supplies missing required '${outgoingFeeds.to_param}' via ${outgoingFeeds.from_key} -> ${outgoingFeeds.to_param} to ${formatToolName(outgoingFeeds.dst_name).short}.`;
  }
  if (item.provenance === "q4_dup_swap" && item.replaced_tool_name) {
    return `Swapped in as a healthier alternative for flaky ${formatToolName(item.replaced_tool_name).short}.`;
  }
  if (incomingFeeds) {
    return `Typed dataflow (${incomingFeeds.from_key} -> ${incomingFeeds.to_param}) from ${formatToolName(incomingFeeds.src_name).short} (conf ${Number(incomingFeeds.weight || 0).toFixed(2)}).`;
  }
  if (outgoingFeeds) {
    return `Produces ${outgoingFeeds.from_key} -> ${outgoingFeeds.to_param} consumed by ${formatToolName(outgoingFeeds.dst_name).short}.`;
  }
  if (incomingSeq) {
    return `Trace sequence link after ${formatToolName(incomingSeq.src_name).short}.`;
  }
  return provInfo(item.provenance).tip || "Ranked by Relate graph fusion.";
}

function renderDiffPanel() {
  const plan = state.lastPlan;
  if (!plan) return;

  const baseKey = state.baseline;
  const baseRows = plan.baselines?.[baseKey] || [];
  const baseIds = new Set(baseRows.map((r) => r.tool_id));
  const cov = plan.comparison?.gold_coverage;

  const missedStrip = $("#diff-missed-box");
  const missedNames = baseKey === "fdr_flat"
    ? cov?.gold_missed_by_fdr_flat || []
    : cov?.gold_missed_by_fdr_trace || [];
  if (missedNames.length) {
    missedStrip.classList.remove("hidden");
    missedStrip.innerHTML = `<strong>${baseKey === "fdr_flat" ? "Flat Search" : "Flat + Trace"} Missed:</strong> ${missedNames.map((n) => esc(formatToolName(n).short)).join(", ")}`;
  } else {
    missedStrip.classList.add("hidden");
  }

  const cands = plan.tag_candidates || [];
  const rescued = cands
    .filter((c) => !baseIds.has(c.tool_id))
    .sort((a, b) => Number(b.is_gold) - Number(a.is_gold) || a.rank - b.rank);
  const direct = cands
    .filter((c) => baseIds.has(c.tool_id))
    .sort((a, b) => Number(b.is_gold) - Number(a.is_gold) || a.rank - b.rank);

  const renderCard = (item, isRescued) => {
    const fn = formatToolName(item.name);
    const pv = provInfo(item.provenance);
    const isErrHi = item.error_rate != null && item.call_count >= 5 && item.error_rate >= 0.3;
    return `
      <div class="diff-card ${item.is_gold ? "gold-hit" : ""} ${state.selectedNodeId === item.tool_id ? "active-node" : ""}" data-diff-id="${esc(item.tool_id)}">
        <div class="diff-card-top">
          <div>
            <div class="tool-title-main">${esc(fn.short)}</div>
            ${fn.provider ? `<div class="tool-title-provider">${esc(fn.provider)}</div>` : ""}
          </div>
          <span class="badge stage">Stage ${item.stage_idx}</span>
        </div>
        <div class="diff-reason">${esc(isRescued ? causalReasonForTool(item, plan) : (item.description || "Matched directly in baseline"))}</div>
        <div class="badge-row">
          ${item.is_gold ? `<span class="badge mint">Eval Gold</span>` : ""}
          <span class="badge ${pv.cls}" title="${esc(pv.tip)}">${esc(pv.label)}</span>
          ${isRescued ? `<span class="badge mint">+Graph Only</span>` : ""}
          ${isErrHi ? `<span class="badge rose">${(item.error_rate * 100).toFixed(0)}% error</span>` : ""}
        </div>
      </div>
    `;
  };

  $("#diff-rescued-list").innerHTML = rescued.length
    ? rescued.slice(0, 5).map((r) => renderCard(r, true)).join("")
    : `<div class="empty-state">All TAG candidates also appeared in the baseline top-k.</div>`;

  $("#diff-direct-list").innerHTML = direct.length
    ? direct.slice(0, 4).map((d) => renderCard(d, false)).join("")
    : `<div class="empty-state">Zero overlap with baseline top-k.</div>`;

  $$(".diff-card").forEach((card) => {
    card.addEventListener("click", () => {
      const id = card.dataset.diffId;
      state.selectedNodeId = state.selectedNodeId === id ? null : id;
      renderGraphSvg();
      renderNodeInspector();
      renderDiffPanel();
    });
  });
}

function renderFullCompareColumns(plan) {
  const tok = plan.token_savings || {};
  const cov = plan.comparison?.gold_coverage;

  $("#flat-meta-pill").textContent = `${fmtNum(tok.fdr_flat_tokens)} tok`;
  $("#trace-meta-pill").textContent = `${fmtNum(tok.fdr_trace_tokens)} tok`;
  $("#tag-meta-pill").textContent = `${fmtNum(tok.tag_tokens)} tok`;

  const flatMiss = $("#flat-miss-strip");
  if (cov?.gold_missed_by_fdr_flat?.length) {
    flatMiss.classList.remove("hidden");
    flatMiss.innerHTML = `<strong>Missed Gold:</strong> ${cov.gold_missed_by_fdr_flat.map(esc).join(", ")}`;
  } else {
    flatMiss.classList.add("hidden");
  }

  const traceMiss = $("#trace-miss-strip");
  if (cov?.gold_missed_by_fdr_trace?.length) {
    traceMiss.classList.remove("hidden");
    traceMiss.innerHTML = `<strong>Missed Gold:</strong> ${cov.gold_missed_by_fdr_trace.map(esc).join(", ")}`;
  } else {
    traceMiss.classList.add("hidden");
  }

  const renderBaselineRow = (item) => {
    const fn = formatToolName(item.name);
    const err = item.error_rate != null ? Number(item.error_rate) : null;
    const errBadge = err != null && item.call_count >= 5
      ? `<span class="badge ${err >= 0.3 ? "rose" : ""}">err ${(err * 100).toFixed(0)}%</span>`
      : "";
    return `
      <div class="tool-row ${item.is_gold ? "gold-hit" : ""}">
        <div class="tool-row-top">
          <div class="tool-name-wrap">
            <span class="rank-num">#${item.rank}</span>
            <div>
              <div class="tool-title-main">${esc(fn.short)}</div>
              ${fn.provider ? `<div class="tool-title-provider">${esc(fn.provider)}</div>` : ""}
            </div>
          </div>
          <span class="badge">${Number(item.score).toFixed(3)}</span>
        </div>
        <div class="tool-desc">${esc(item.description || "No description")}</div>
        <div class="badge-row">${item.is_gold ? `<span class="badge mint">Eval Gold</span>` : ""}${errBadge}<span class="badge">${item.schema_tokens} tok</span></div>
      </div>
    `;
  };

  const flatRows = plan.baselines?.fdr_flat || [];
  const traceRows = plan.baselines?.fdr_trace || [];
  $("#flat-list").innerHTML = flatRows.length ? flatRows.map(renderBaselineRow).join("") : `<div class="empty-state">No matches</div>`;
  $("#trace-list").innerHTML = traceRows.length ? traceRows.map(renderBaselineRow).join("") : `<div class="empty-state">No matches</div>`;

  $("#tag-list").innerHTML = (plan.tag_candidates || []).length
    ? plan.tag_candidates.map((item) => {
        const fn = formatToolName(item.name);
        const pv = provInfo(item.provenance);
        const err = item.error_rate != null ? Number(item.error_rate) : null;
        const errBadge = err != null && item.call_count >= 5
          ? `<span class="badge ${err >= 0.3 ? "rose" : ""}">err ${(err * 100).toFixed(0)}%</span>`
          : "";
        return `
          <div class="tool-row ${item.is_gold ? "gold-hit" : ""}">
            <div class="tool-row-top">
              <div class="tool-name-wrap">
                <span class="rank-num">#${item.rank}</span>
                <div>
                  <div class="tool-title-main">${esc(fn.short)}</div>
                  ${fn.provider ? `<div class="tool-title-provider">${esc(fn.provider)}</div>` : ""}
                </div>
              </div>
              <span class="badge stage">Stage ${item.stage_idx}</span>
            </div>
            <div class="tool-desc">${esc(item.description || "No description")}</div>
            <div class="badge-row">
              <span class="badge ${pv.cls}" title="${esc(pv.tip)}">${esc(pv.label)}</span>
              ${item.is_gold ? `<span class="badge mint">Eval Gold</span>` : ""}
              ${!item.in_fdr_flat ? `<span class="badge mint">+Graph Only</span>` : ""}
              ${item.replaced_tool_name ? `<span class="badge mint" title="Replaced ${esc(item.replaced_tool_name)}">Reliable Swap</span>` : ""}
              ${errBadge}
              <span class="badge">${item.schema_tokens} tok</span>
            </div>
          </div>
        `;
      }).join("")
    : `<div class="empty-state">${esc(plan.warning || "No TAG candidates returned")}</div>`;
}

/* ---------------- Tab 2: Focused Code-Mode Compiler ---------------- */

async function compileSelectedCodemode() {
  const plan = state.lastPlan;
  if (!plan) return;
  const ids = Array.from(state.selectedToolIds);
  if (!ids.length) {
    $("#cm-python-code").innerHTML = `<div class="empty-state" style="margin:12px;">Select at least one tool above to compile a Code-Mode pipeline.</div>`;
    $("#cm-stages").innerHTML = "";
    $("#cm-bindings-wrap").innerHTML = "";
    $("#cm-inputs-wrap").innerHTML = "";
    return;
  }

  $("#cm-latency-pill").textContent = "Compiling…";
  try {
    clearError();
    const cm = await fetchJson("/api/codemode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query_or_tool_ids: ids,
        dataset: state.dataset,
        k: state.k,
        mode: state.mode,
      }),
    });
    state.cmDirty = false;
    renderCodemode(cm);
  } catch (err) {
    $("#cm-latency-pill").textContent = "Compile error";
    showError(`Code-Mode compilation failed: ${err.message}`);
  }
}

function highlightPythonLineHtml(escapedLine) {
  let out = escapedLine;
  const cmtIdx = out.indexOf("#");
  let codePart = out;
  let cmtPart = "";
  if (cmtIdx >= 0) {
    codePart = out.slice(0, cmtIdx);
    cmtPart = `<span class="tok-cmt">${out.slice(cmtIdx)}</span>`;
  }
  codePart = codePart
    .replace(/(&quot;[^&]*&quot;)/g, `<span class="tok-str">$1</span>`)
    .replace(/\b(async|def|await|return|import|from)\b/g, `<span class="tok-kw">$1</span>`)
    .replace(/\b(execute_pipeline|call_tool|gather)\b/g, `<span class="tok-fn">$1</span>`);
  return codePart + cmtPart;
}

function renderCodemode(cm) {
  state.lastCodemode = cm;
  const plan = state.lastPlan;
  const lat = cm.latencies_ms || {};
  const totalMs = (lat.codemode_q4_ms || 0) + (lat.codemode_q3_ms || 0) + (lat.codemode_bindings_ms || 0);
  $("#cm-latency-pill").textContent = `Compiled in ${totalMs.toFixed(1)} ms`;

  // Scope buttons
  const sc = activeScenario();
  $("#cm-scope-gold").classList.toggle("hidden", !(sc && sc.gold_tools && sc.gold_tools.length));
  $$("#cm-scope-group .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.cmScope === state.cmScope);
  });

  // Selectable tool chips from TAG candidates
  const cands = plan?.tag_candidates || [];
  $("#cm-tool-chips").innerHTML = cands.map((c) => {
    const active = state.selectedToolIds.has(c.tool_id);
    const fn = formatToolName(c.name);
    return `<button type="button" class="tool-chip tool-chip-btn ${active ? "active" : "inactive"}" data-cm-tool="${esc(c.tool_id)}" title="${esc(c.name)}">${active ? "✓" : "+"} ${esc(fn.short)}</button>`;
  }).join("");

  $$("[data-cm-tool]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.cmTool;
      if (state.selectedToolIds.has(id)) state.selectedToolIds.delete(id);
      else state.selectedToolIds.add(id);
      state.cmScope = "custom";
      updateSelectedCountLabel();
      renderGraphSvg();
      compileSelectedCodemode();
    });
  });

  // Stages
  $("#cm-stages").innerHTML = (cm.stages || []).length
    ? cm.stages.map((st) => `
        <div class="stage-box">
          <div class="stage-box-head">
            <strong style="font-size:13px;">${esc(st.label)}</strong>
            <span class="badge ${st.execution === "parallel" ? "sky" : "plum"}">${esc(st.execution)}</span>
          </div>
          <div class="chip-wrap">
            ${st.tools.map((t) => `<span class="tool-chip cm-hover-chip" data-hl-target="${esc(t.name)}">${esc(formatToolName(t.name).short)}</span>`).join("")}
          </div>
        </div>
      `).join("")
    : `<div class="empty-state">No stages compiled.</div>`;

  // Verified Typed Dataflow Bindings
  const bindings = cm.dataflow_bindings || [];
  $("#cm-bindings-wrap").innerHTML = bindings.length
    ? `
      <table>
        <thead>
          <tr><th>Producer</th><th>Output Key</th><th>Consumer</th><th>Input Param</th><th>Kind / Conf</th></tr>
        </thead>
        <tbody>
          ${bindings.map((b) => `
            <tr class="cm-binding-row" data-hl-target="${esc(b.to_param)}" data-hl-consumer="${esc(b.consumer_name)}">
              <td class="mono">${esc(formatToolName(b.producer_name).short)}</td>
              <td class="mono" style="color: var(--mint);">${esc(b.from_key)}</td>
              <td class="mono">${esc(formatToolName(b.consumer_name).short)}</td>
              <td class="mono" style="color: var(--plum);">${esc(b.to_param)}</td>
              <td><span class="badge ${b.match_kind === "value_flow" ? "mint" : "sky"}">${esc(b.match_kind)} · ${Number(b.confidence).toFixed(2)}</span></td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `
    : `<div class="empty-state" style="border:none;">No cross-tool output-to-input bindings among the currently selected tools.</div>`;

  // User Inputs Needed (unresolved_gaps)
  const gaps = cm.unresolved_gaps || [];
  $("#cm-inputs-wrap").innerHTML = gaps.length
    ? `<div class="chip-wrap">${gaps.map((g) => `<span class="tool-chip" title="Required by ${esc(g.target_tool)}"><span class="mono" style="color:var(--plum);">inputs["${esc(g.missing_param)}"]</span> <span class="col-sub">(${esc(g.param_type || "any")})</span></span>`).join("")}</div>`
    : `<div class="col-sub">All required inputs are satisfied upstream!</div>`;

  // Reliability warnings
  const warns = cm.reliability_warnings || [];
  $("#cm-warnings-wrap").innerHTML = warns.length
    ? warns.map((w) => {
        const alts = (w.healthier_alts || []).map((a) => `${formatToolName(a.name).short} (err=${Number(a.err).toFixed(2)}, sim=${Number(a.sim).toFixed(2)})`).join("; ");
        return `
          <div class="callout rose" style="margin-bottom:8px;">
            <strong>Reliability Warning:</strong> <span class="mono">${esc(formatToolName(w.name).short)}</span> has ${(Number(w.error_rate) * 100).toFixed(0)}% training error (${w.call_count} calls).${alts ? ` Healthier alternatives: <span class="mono">${esc(alts)}</span>` : ""}
          </div>
        `;
      }).join("")
    : "";

  // Unordered FDR contrast (from plan baselines when compiling by tool_ids)
  const fdrTools = (cm.unordered_fdr_contrast?.tools?.length
    ? cm.unordered_fdr_contrast.tools
    : (plan?.baselines?.fdr_flat || []).slice(0, 6));
  $("#cm-fdr-contrast").innerHTML = fdrTools.length
    ? fdrTools.map((t) => `<span class="tool-chip" style="color: var(--text-muted);">#${t.rank} ${esc(formatToolName(t.name).short)}</span>`).join("")
    : `<span class="col-sub">No baseline contrast</span>`;

  // Line-numbered interactive Python skeleton
  const pyLines = (cm.python_skeleton || "").split("\n");
  $("#cm-python-code").innerHTML = pyLines.map((line, i) => `
    <div class="code-line" data-raw="${esc(line)}">
      <span class="line-no">${i + 1}</span>
      <span class="line-src">${highlightPythonLineHtml(esc(line))}</span>
    </div>
  `).join("");

  // Hover-linking between stages/bindings and Python lines
  const highlightMatchingLines = (needle1, needle2) => {
    $$("#cm-python-code .code-line").forEach((el) => {
      const txt = el.dataset.raw || "";
      const hit = needle1 && (txt.includes(needle1) || (needle2 && txt.includes(needle2)));
      el.classList.toggle("hl-line", Boolean(hit));
    });
  };

  $$(".cm-hover-chip").forEach((chip) => {
    chip.addEventListener("mouseenter", () => highlightMatchingLines(chip.dataset.hlTarget, null));
    chip.addEventListener("mouseleave", () => highlightMatchingLines(null, null));
  });

  $$(".cm-binding-row").forEach((row) => {
    row.addEventListener("mouseenter", () => {
      row.classList.add("hl-row");
      highlightMatchingLines(`"${row.dataset.hlTarget}":`, row.dataset.hlConsumer);
    });
    row.addEventListener("mouseleave", () => {
      row.classList.remove("hl-row");
      highlightMatchingLines(null, null);
    });
  });

  renderProofDrawer();
}

/* ---------------- Tab 3: Tool Author Insights (Live Q6) ---------------- */

function renderAudit(audit) {
  state.lastAudit = audit;
  const sum = audit.summary || {};
  const cat = audit.catalog_meta || {};
  const lats = audit.latencies_ms || {};
  const totalQ6Ms = (lats.bottlenecks_ms || 0) + (lats.uncalled_ms || 0) + (lats.hot_chains_ms || 0) + (lats.summary_ms || 0);

  $("#audit-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Catalog Tools</div>
      <div class="kpi-value">${fmtNum(sum.total_tools)}</div>
      <div class="kpi-sub">${fmtNum(cat.catalog_total_tokens)} schema tokens</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Uncalled Tools</div>
      <div class="kpi-value" style="color: var(--sky);">${fmtNum(sum.uncalled_tools)}</div>
      <div class="kpi-sub">Zero training calls observed</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">High-Error Tools (&ge; 30%)</div>
      <div class="kpi-value" style="color: var(--rose);">${fmtNum(sum.high_error_tools)}</div>
      <div class="kpi-sub">Min 5 training invocations</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Live Relate Audit Time</div>
      <div class="kpi-value" style="color: var(--mint);">${totalQ6Ms.toFixed(1)} ms</div>
      <div class="kpi-sub">4 live Q6 Cypher queries combined</div>
    </div>
  `;

  renderAuditTables();
  renderProofDrawer();
}

function renderAuditTables() {
  const audit = state.lastAudit;
  if (!audit) return;
  const q = state.auditFilter.trim().toLowerCase();
  const matches = (...vals) => !q || vals.some((v) => String(v || "").toLowerCase().includes(q));

  const bRows = (audit.high_error_bottlenecks || []).filter((r) => matches(r.name, r.category));
  $("#audit-bottlenecks").innerHTML = bRows.length
    ? `
      <table>
        <thead><tr><th>Tool</th><th>Error Rate</th><th>Calls</th><th>Blocked Downstream Consumers</th></tr></thead>
        <tbody>
          ${bRows.map((r) => {
            const fn = formatToolName(r.name);
            return `
              <tr>
                <td><div class="tool-title-main">${esc(fn.short)}</div>${fn.provider ? `<div class="tool-title-provider">${esc(fn.provider)}</div>` : ""}</td>
                <td><span class="badge rose">${(Number(r.error_rate) * 100).toFixed(1)}%</span></td>
                <td>${fmtNum(r.calls)}</td>
                <td><strong>${fmtNum(r.blocked_consumers)}</strong></td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `
    : `<div class="empty-state" style="border:none;">No matching bottlenecks found.</div>`;

  const hRows = (audit.hot_chains || []).filter((r) => matches(r.src_name, r.dst_name, r.from_key, r.to_param, r.rel_type));
  $("#audit-hot-chains").innerHTML = hRows.length
    ? `
      <table>
        <thead><tr><th>Source &rarr; Target</th><th>Edge / Key</th><th>Support</th></tr></thead>
        <tbody>
          ${hRows.map((r) => `
            <tr>
              <td>
                <div class="mono" style="font-size:12px;">${esc(formatToolName(r.src_name).short)}</div>
                <div class="mono" style="font-size:12px; color: var(--text-muted);">&rarr; ${esc(formatToolName(r.dst_name).short)}</div>
              </td>
              <td>
                <span class="badge ${r.rel_type === "FEEDS" ? "mint" : "sky"}">${esc(r.rel_type)}</span>
                ${r.from_key && r.to_param ? `<div class="mono" style="font-size:11px; color: var(--mint); margin-top:4px;">${esc(r.from_key)} &rarr; ${esc(r.to_param)}</div>` : ""}
              </td>
              <td>${fmtNum(r.support)} (${Number(r.strength).toFixed(2)})</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `
    : `<div class="empty-state" style="border:none;">No matching hot chains found.</div>`;

  const uRows = (audit.uncalled_dead_ends || []).filter((r) => {
    if (!matches(r.name, r.category)) return false;
    if (state.uncalledFilter === "dead") return Boolean(r.isolated_dead_end);
    if (state.uncalledFilter === "linked") return !r.isolated_dead_end;
    return true;
  });

  $("#audit-uncalled").innerHTML = uRows.length
    ? `
      <table>
        <thead><tr><th>Tool</th><th>Category</th><th>Graph Status</th></tr></thead>
        <tbody>
          ${uRows.map((r) => {
            const fn = formatToolName(r.name);
            return `
              <tr>
                <td><div class="tool-title-main">${esc(fn.short)}</div>${fn.provider ? `<div class="tool-title-provider">${esc(fn.provider)}</div>` : ""}</td>
                <td>${esc(r.category || "—")}</td>
                <td><span class="badge ${r.isolated_dead_end ? "rose" : "sky"}">${r.isolated_dead_end ? "isolated dead-end" : "schema-linked"}</span></td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `
    : `<div class="empty-state" style="border:none;">No matching uncalled tools in this slice.</div>`;
}

/* ---------------- Tab 4: Honest Eval Scorecard ---------------- */

function renderEvalScorecard() {
  const ds = EVAL_SCORECARD[state.evalDataset];
  const data = ds[state.evalMode];

  $$("#eval-dataset-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.evalDs === state.evalDataset));
  $$("#eval-mode-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.evalMode === state.evalMode));

  $("#eval-kpis").innerHTML = data.cards.map((c) => `
    <div class="kpi-card">
      <div class="kpi-label">${esc(c.title)}</div>
      <div class="kpi-value" style="color: var(--${c.tone});">${esc(c.value)}</div>
      <div class="kpi-sub">${esc(c.sub)}</div>
    </div>
  `).join("");

  $("#eval-table-wrap").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Metric (${esc(ds.label)} · ${state.evalMode === "hybrid" ? "Hybrid" : "Vector-Only"})</th>
          <th>TAG Graph Planner</th>
          <th>Flat + Trace (FDR-Trace)</th>
          <th>Flat Search / Iter</th>
          <th>TAG Delta</th>
        </tr>
      </thead>
      <tbody>
        ${data.rows.map((r) => `
          <tr>
            <td><strong>${esc(r[0])}</strong></td>
            <td class="mono" style="color: var(--mint); font-weight: 600;">${esc(r[1])}</td>
            <td class="mono">${esc(r[2])}</td>
            <td class="mono" style="color: var(--text-muted);">${esc(r[3])}</td>
            <td><span class="badge plum">${esc(r[4])}</span></td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;
}

/* ---------------- Global Glass-Box Proof Drawer ---------------- */

function activeTraceList() {
  if (state.proofSource === "codemode") return state.lastCodemode?.cypher_trace || [];
  if (state.proofSource === "audit") return state.lastAudit?.cypher_trace || [];
  return state.lastPlan?.cypher_trace || [];
}

function renderProofDrawer() {
  updateHeaderStatus();
  $$("#proof-source-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.proofSrc === state.proofSource));

  const traces = activeTraceList();
  $("#proof-trace-list").innerHTML = traces.length
    ? traces.map((tr, i) => {
        const note = tr.step === "Q2_shortest" && tr.rows_returned === 0
          ? `<div class="col-sub" style="margin-bottom:8px;">Returned 0 extra paths because Q2 1-hop traversal already connected the active seeds.</div>`
          : "";
        return `
          <details class="trace-item" ${i === 0 ? "open" : ""}>
            <summary>
              <span><span class="badge stage">${esc(tr.step)}</span> ${esc(tr.description)}</span>
              <span class="mono" style="color: var(--mint);">${esc(tr.latency_ms)} ms · ${tr.rows_returned} rows</span>
            </summary>
            <div class="trace-body">
              ${note}
              <pre class="code-box" style="margin-bottom:8px;">${esc(tr.statement)}</pre>
              <pre class="code-box" style="color: var(--text-muted);">${esc(JSON.stringify(tr.parameters, null, 2))}</pre>
            </div>
          </details>
        `;
      }).join("")
    : `<div class="empty-state">Run the corresponding view (${esc(state.proofSource)}) to inspect live parameterized Cypher statements.</div>`;

  // Crisp visual Ontology 1.2.0 schema diagram
  $("#proof-ontology-svg").innerHTML = `
    <svg width="100%" viewBox="0 0 680 215" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <marker id="ont-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#A8ABB8" />
        </marker>
      </defs>
      <!-- Self loops on Tool -->
      <path d="M 275 72 C 250 18, 420 18, 395 72" fill="none" stroke="#6EE7B7" stroke-width="1.8" marker-end="url(#ont-arrow)" />
      <text x="335" y="24" text-anchor="middle" fill="#6EE7B7" font-size="10.5" font-weight="600" font-family="JetBrains Mono, monospace">FEEDS · FOLLOWED_BY · CO_OCCURS</text>

      <!-- Tool -> Domain -->
      <path d="M 255 100 L 145 100" fill="none" stroke="#A8ABB8" stroke-width="1.5" marker-end="url(#ont-arrow)" />
      <text x="200" y="92" text-anchor="middle" fill="#A8ABB8" font-size="10" font-family="JetBrains Mono, monospace">IN_DOMAIN</text>

      <!-- Tool -> OutputKey -->
      <path d="M 415 100 L 535 100" fill="none" stroke="#6EE7B7" stroke-width="1.5" marker-end="url(#ont-arrow)" />
      <text x="475" y="92" text-anchor="middle" fill="#6EE7B7" font-size="10" font-family="JetBrains Mono, monospace">EMITS</text>

      <!-- Tool -> Param -->
      <path d="M 305 126 L 235 168" fill="none" stroke="#7DD3FC" stroke-width="1.5" marker-end="url(#ont-arrow)" />
      <text x="242" y="148" fill="#7DD3FC" font-size="10" font-family="JetBrains Mono, monospace">ACCEPTS</text>

      <!-- Param -> ParamKey -->
      <path d="M 260 182 L 420 182" fill="none" stroke="#D8B4FE" stroke-width="1.5" marker-end="url(#ont-arrow)" />
      <text x="340" y="174" text-anchor="middle" fill="#D8B4FE" font-size="10" font-family="JetBrains Mono, monospace">HAS_KEY</text>

      <!-- OutputKey -> Param (FEEDS_PARAM) -->
      <path d="M 595 122 C 595 162, 420 162, 260 175" fill="none" stroke="#6EE7B7" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#ont-arrow)" />
      <text x="515" y="154" text-anchor="middle" fill="#6EE7B7" font-size="10" font-family="JetBrains Mono, monospace">FEEDS_PARAM</text>

      <!-- Tool -> ParamKey -->
      <path d="M 365 126 L 455 168" fill="none" stroke="#D8B4FE" stroke-width="1.4" stroke-dasharray="3 3" marker-end="url(#ont-arrow)" />
      <text x="454" y="146" fill="#D8B4FE" font-size="10" font-family="JetBrains Mono, monospace">MENTIONS_PARAM_KEY</text>

      <!-- Nodes -->
      <rect x="25" y="80" width="118" height="40" rx="10" fill="#22252E" stroke="#7D8292" stroke-width="1.5" />
      <text x="84" y="104" text-anchor="middle" fill="#ECECF1" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace">Domain</text>

      <rect x="255" y="74" width="160" height="52" rx="12" fill="#1E212B" stroke="#D8B4FE" stroke-width="2" />
      <text x="335" y="105" text-anchor="middle" fill="#D8B4FE" font-size="13.5" font-weight="700" font-family="JetBrains Mono, monospace">Tool</text>

      <rect x="537" y="80" width="118" height="40" rx="10" fill="#142723" stroke="#6EE7B7" stroke-width="1.5" />
      <text x="596" y="104" text-anchor="middle" fill="#6EE7B7" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace">OutputKey</text>

      <rect x="132" y="164" width="126" height="38" rx="10" fill="#22252E" stroke="#7DD3FC" stroke-width="1.5" />
      <text x="195" y="187" text-anchor="middle" fill="#7DD3FC" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace">Param</text>

      <rect x="422" y="164" width="136" height="38" rx="10" fill="#22252E" stroke="#D8B4FE" stroke-width="1.5" />
      <text x="490" y="187" text-anchor="middle" fill="#D8B4FE" font-size="12" font-weight="600" font-family="JetBrains Mono, monospace">ParamKey</text>
    </svg>
  `;

  const st = (state.health?.stores || {})[state.dataset] || {};
  $("#proof-ontology-meta").innerHTML = `
    <span><strong>ID:</strong> <span class="mono">${esc(st.ontology_id || "tag-tool-graph")}</span></span>
    <span><strong>Spec:</strong> <span class="mono" style="color: var(--plum);">1.2.0</span></span>
    <span><strong>Store:</strong> <span class="mono">${esc(st.database || `stores/${state.dataset}.rl`)}</span> (${esc(st.size_mb ?? "?")} MB)</span>
    <span><strong>Tools:</strong> ${fmtNum(st.catalog_tools)}</span>
  `;

  const dbPath = `stores/${state.dataset}.rl`;
  $("#proof-cli-commands").textContent = [
    `# 1. Serve Relate's native MCP + HTTP directly over the .rl bundle`,
    `relate serve --database ${dbPath} --http 7474 --mcp 8000 --read-only --preview ontology`,
    ``,
    `# 2. Run TAG's MCP 2.x planner over stdio (or --transport http)`,
    `.venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset ${state.dataset}`,
    ``,
    `# 3. Inspect Ontology 1.2.0 directly via Relate CLI`,
    `relate query --database ${dbPath} --read-only --preview ontology "CALL db.ontology.get('json') YIELD ontology RETURN ontology"`,
  ].join("\n");
}

function openProofDrawer(source = null) {
  if (source) state.proofSource = source;
  renderProofDrawer();
  $("#proof-backdrop").classList.remove("hidden");
  $("#proof-drawer").classList.remove("hidden");
  document.body.classList.add("drawer-open");
}

function closeProofDrawer() {
  $("#proof-backdrop").classList.add("hidden");
  $("#proof-drawer").classList.add("hidden");
  document.body.classList.remove("drawer-open");
}

/* ---------------- Actions & Network Requests ---------------- */

async function runPlan() {
  const btn = $("#run-btn");
  const sc = activeScenario();
  const rawText = $("#query-input").value.trim();
  const queryArg = sc && rawText === sc.query_text.trim() ? sc.id : rawText;
  if (!queryArg) {
    showError("Enter a task prompt or choose a curated scenario before running.");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Querying Relate…";
  clearError();
  try {
    const plan = await fetchJson("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: queryArg,
        dataset: state.dataset,
        k: state.k,
        mode: state.mode,
        include_baselines: true,
      }),
    });
    renderPlan(plan);
    if (state.tab === "codemode") {
      await compileSelectedCodemode();
    }
  } catch (err) {
    showError(`Relate plan failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Graph Plan";
  }
}

async function loadAudit() {
  try {
    clearError();
    const audit = await fetchJson(`/api/audit?dataset=${encodeURIComponent(state.dataset)}&limit=15`);
    renderAudit(audit);
  } catch (err) {
    showError(`Tool audit query failed: ${err.message}`);
  }
}

async function copyText(text, btn, origLabel) {
  try {
    await navigator.clipboard.writeText(text);
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = origLabel; }, 1400);
  } catch {
    showError("Clipboard copy failed in this browser context.");
  }
}

async function init() {
  const [health, scData] = await Promise.all([
    fetchJson("/api/health"),
    fetchJson("/api/scenarios"),
  ]);
  state.health = health;
  state.scenarios = scData.scenarios || [];
  updateHeaderStatus();
  populateScenarios("looptool-bridge-instagram");
  await runPlan();
}

/* ---------------- Event Wiring ---------------- */

$$(".tab-btn").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));

$$("#dataset-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", async () => {
    state.dataset = b.dataset.dataset;
    $$("#dataset-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    populateScenarios(state.dataset === "graphsyn" ? "graphsyn-dag-hotels" : "looptool-bridge-instagram");
    updateHeaderStatus();
    await runPlan();
    if (state.tab === "audit") await loadAudit();
  });
});

$$("#mode-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", async () => {
    state.mode = b.dataset.mode;
    $$("#mode-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    await runPlan();
  });
});

$("#k-select").addEventListener("change", async (e) => {
  state.k = Number(e.target.value);
  await runPlan();
});

$("#show-raw-presets").addEventListener("change", (e) => {
  state.showRawPresets = e.target.checked;
  populateScenarios(state.activeScenarioId);
});

$("#scenario-select").addEventListener("change", async (e) => {
  state.activeScenarioId = e.target.value;
  const sc = activeScenario();
  if (sc) {
    $("#query-input").value = sc.query_text;
    renderStoryBar(sc, null);
    await runPlan();
  } else {
    renderStoryBar(null, null);
    $("#query-input").focus();
  }
});

$("#query-input").addEventListener("input", () => {
  const sc = activeScenario();
  if (!sc || $("#query-input").value.trim() !== sc.query_text.trim()) {
    $("#scenario-select").value = "__custom__";
    state.activeScenarioId = "__custom__";
    renderStoryBar(null, null);
  }
});

$("#query-input").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runPlan();
  }
});

$("#run-btn").addEventListener("click", runPlan);
$("#error-close-btn").addEventListener("click", clearError);

$$("#graph-scope-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.graphScope = b.dataset.scope;
    $$("#graph-scope-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    renderGraphSvg();
  });
});

$("#layer-feeds").addEventListener("change", (e) => { state.layers.feeds = e.target.checked; renderGraphSvg(); });
$("#layer-followed").addEventListener("change", (e) => { state.layers.followed = e.target.checked; renderGraphSvg(); });
$("#layer-cooccurs").addEventListener("change", (e) => { state.layers.cooccurs = e.target.checked; renderGraphSvg(); });

$$("#baseline-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.baseline = b.dataset.baseline;
    $$("#baseline-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    renderDiffPanel();
  });
});

$("#compile-chain-btn").addEventListener("click", () => {
  setTab("codemode");
  compileSelectedCodemode();
});

$$("#cm-scope-group .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    const scope = b.dataset.cmScope;
    state.cmScope = scope;
    const plan = state.lastPlan;
    const sc = activeScenario();
    if (scope === "chain") {
      state.selectedToolIds = new Set(computeDefaultCodemodeIds(plan));
    } else if (scope === "gold" && sc?.gold_tools?.length) {
      state.selectedToolIds = new Set(sc.gold_tools.map((g) => g.id));
    } else if (scope === "all" && plan?.tag_candidates?.length) {
      state.selectedToolIds = new Set(plan.tag_candidates.map((c) => c.tool_id));
    }
    updateSelectedCountLabel();
    renderGraphSvg();
    compileSelectedCodemode();
  });
});

$("#copy-py-btn").addEventListener("click", () => {
  copyText(state.lastCodemode?.python_skeleton || "", $("#copy-py-btn"), "Copy Python");
});

$("#refresh-audit-btn").addEventListener("click", loadAudit);
$("#audit-filter-input").addEventListener("input", (e) => {
  state.auditFilter = e.target.value;
  renderAuditTables();
});

$$("#uncalled-filter-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.uncalledFilter = b.dataset.uncalled;
    $$("#uncalled-filter-toggle .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    renderAuditTables();
  });
});

$$("#eval-dataset-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.evalDataset = b.dataset.evalDs;
    renderEvalScorecard();
  });
});

$$("#eval-mode-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.evalMode = b.dataset.evalMode;
    renderEvalScorecard();
  });
});

$("#open-proof-btn").addEventListener("click", () => {
  const autoSrc = state.tab === "codemode" ? "codemode" : state.tab === "audit" ? "audit" : "plan";
  openProofDrawer(autoSrc);
});
$("#close-proof-btn").addEventListener("click", closeProofDrawer);
$("#proof-backdrop").addEventListener("click", closeProofDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeProofDrawer();
});

$$("#proof-source-toggle .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.proofSource = b.dataset.proofSrc;
    renderProofDrawer();
  });
});

$("#copy-cli-btn").addEventListener("click", () => {
  copyText($("#proof-cli-commands").textContent || "", $("#copy-cli-btn"), "Copy Commands");
});

init().catch((err) => {
  $("#relate-status-pill").textContent = "Relate Error";
  showError(`Failed to initialize TAG Workbench: ${err.message}`);
});
