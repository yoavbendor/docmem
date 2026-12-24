#!/usr/bin/env python3
"""Generate the standalone, zero-dependency interactive Docmem architecture slide.

Works completely offline on air-gapped / corporate networks (Python standard library only;
the generated HTML has zero external scripts, stylesheets, fonts, or CDN calls).

Usage:
    python3 tools/build_slide.py                       # writes docs/index.html
    python3 tools/build_slide.py --out /tmp/slide.html # custom output path
    python3 tools/build_slide.py --badge "CORP KB"     # optional custom badge text
"""

from __future__ import annotations

import argparse
import html
from pathlib import Path

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "docs" / "index.html"

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__PAGE_TITLE__</title>
  <style>
    :root {
      --bg: #0b1020;
      --card: #121933;
      --card-2: #0f162d;
      --border: #26325b;
      --border-soft: #1d2749;
      --fg: #edf2ff;
      --muted: #9aa7cc;
      --primary: #5b8cff;
      --primary-fg: #ffffff;
      --secondary: #1b254a;
      --secondary-fg: #dce6ff;
      --success: #34d399;
      --warning: #fbbf24;
      --chart-1: #5b8cff;
      --chart-2: #38bdf8;
      --chart-3: #c084fc;
      --chart-4: #34d399;
      --shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }
    html[data-theme="light"] {
      --bg: #f4f6fb;
      --card: #ffffff;
      --card-2: #f8faff;
      --border: #d7dfef;
      --border-soft: #e5ebf6;
      --fg: #111827;
      --muted: #4b5563;
      --primary: #2563eb;
      --primary-fg: #ffffff;
      --secondary: #e8effd;
      --secondary-fg: #1e3a8a;
      --success: #059669;
      --warning: #b45309;
      --chart-1: #2563eb;
      --chart-2: #0284c7;
      --chart-3: #7c3aed;
      --chart-4: #059669;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 16px;
      background: var(--bg);
      color: var(--fg);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      font-size: 14px;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }
    .wrap {
      max-width: 1240px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .panel {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: var(--shadow);
    }
    .header {
      padding: 14px 18px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .title-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }
    .badge {
      display: inline-block;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.06em;
      background: var(--primary);
      color: var(--primary-fg);
    }
    h1 {
      margin: 0;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .subtitle {
      margin: 4px 0 0;
      font-size: 12.5px;
      color: var(--muted);
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    button {
      font-family: inherit;
      cursor: pointer;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--card-2);
      color: var(--fg);
      font-size: 12px;
      font-weight: 600;
      padding: 7px 11px;
      transition: all 0.18s ease;
    }
    button:hover {
      border-color: var(--primary);
    }
    .mode-btn[aria-pressed="true"],
    .tab-btn[aria-selected="true"] {
      background: var(--primary);
      color: var(--primary-fg);
      border-color: var(--primary);
    }
    .diagram-panel {
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .diagram-top {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 12.5px;
    }
    .muted { color: var(--muted); }
    .svg-scroll {
      width: 100%;
      overflow-x: auto;
    }
    svg#archSvg {
      width: 100%;
      min-width: 780px;
      height: auto;
      display: block;
    }
    @keyframes flowDash {
      to { stroke-dashoffset: -28; }
    }
    .flow-active {
      stroke-dasharray: 8 6;
      animation: flowDash 1.05s linear infinite;
    }
    .flow-dim {
      opacity: 0.22;
      stroke-dasharray: 4 6;
    }
    .node-box {
      transition: filter 0.22s ease;
      cursor: pointer;
    }
    .node-box:hover {
      filter: brightness(1.08);
    }
    .node-highlight {
      filter: drop-shadow(0 0 10px rgba(91, 140, 255, 0.42));
    }
    .inspector {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 9px 12px;
      border-radius: 9px;
      background: var(--card-2);
      border: 1px solid var(--border-soft);
      font-size: 12.5px;
    }
    .pill {
      padding: 3px 8px;
      border-radius: 6px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      background: var(--secondary);
      color: var(--secondary-fg);
      white-space: nowrap;
    }
    .tabs-panel {
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .tablist {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      white-space: nowrap;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border-soft);
    }
    .tab-panel {
      display: none;
      gap: 14px;
      font-size: 12.5px;
    }
    .tab-panel.active {
      display: grid;
    }
    .grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .grid-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    @media (max-width: 820px) {
      .grid-2, .grid-3 { grid-template-columns: 1fr; }
    }
    .subcard {
      background: var(--card-2);
      border: 1px solid var(--border-soft);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .subcard.accent-primary { border-color: var(--primary); }
    .subcard.accent-success { border-color: var(--success); }
    .subcard.accent-warning { border-color: var(--warning); }
    .sub-title {
      font-size: 13.5px;
      font-weight: 700;
    }
    .bar-row {
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin-bottom: 7px;
    }
    .bar-head {
      display: flex;
      justify-content: space-between;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 12px;
    }
    .bar-track {
      height: 10px;
      border-radius: 999px;
      background: var(--card-2);
      border: 1px solid var(--border-soft);
      overflow: hidden;
    }
    .bar-fill {
      height: 100%;
      border-radius: 999px;
      transition: width 0.5s ease;
    }
    .mini-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      text-align: center;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 12px;
    }
    .mini-box {
      padding: 8px 6px;
      border-radius: 8px;
      background: var(--card);
      border: 1px solid var(--border-soft);
    }
    .c-success { color: var(--success); font-weight: 700; }
    .c-warning { color: var(--warning); font-weight: 700; }
    .c-primary { color: var(--primary); font-weight: 700; }
    .c-chart3 { color: var(--chart-3); font-weight: 700; }
    ul {
      margin: 0;
      padding-left: 16px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    code {
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      padding: 1px 4px;
      border-radius: 4px;
      background: var(--secondary);
      color: var(--secondary-fg);
    }
    pre {
      margin: 0;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--card);
      border: 1px solid var(--border-soft);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      overflow-x: auto;
      line-height: 1.45;
    }
    .footer-note {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
      font-size: 11.5px;
      color: var(--muted);
      padding: 0 4px;
    }
    /* --- system map tab and value panel --- */
    .card-sample {
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13px; line-height: 1.45;
      background: var(--card-2); border: 1px solid var(--border-soft); border-radius: 10px; padding: 12px 14px;
      white-space: pre-wrap; margin: 0; color: var(--fg);
    }
    .span-2 { grid-column: 1 / -1; }
    .value-panel { padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; }
    .value-panel h2 { margin: 2px 0 0; font-size: 24px; }
    .value-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
    .value-grid .subcard { margin: 0; }
    .flow-strip { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 14px; }
    .flow-strip span { background: var(--card-2); border: 1px solid var(--border); border-radius: 999px; padding: 6px 12px; }
    .flow-strip i { color: var(--muted); font-style: normal; }
  </style>
</head>
<body>
  <div class="wrap">
    <!-- HEADER -->
    <header class="panel header">
      <div>
        <div class="title-row">
          <span class="badge">__BADGE__</span>
          <h1>__HEADLINE__</h1>
        </div>
        <p class="subtitle">
          Truth stays in live sources behind a unified bridge. Nanolance holds pointers, 4-level hierarchical vectors, BM25, graph links &amp; always-on SKOS ontologies — never passage text.
        </p>
      </div>
      <div class="controls" role="group" aria-label="Slide controls">
        <button class="mode-btn" data-mode="ingest" aria-pressed="false">1. Ingest (Drop Text)</button>
        <button class="mode-btn" data-mode="query" aria-pressed="true">2. Search &amp; Read-Back</button>
        <button class="mode-btn" data-mode="ontology" aria-pressed="false">3. SKOS Ontology</button>
        <button id="themeToggle" title="Toggle Light / Dark theme (shortcut: T)">Theme</button>
      </div>
    </header>

    <!-- ANIMATED ARCHITECTURE DIAGRAM -->
    <section class="panel diagram-panel">
      <div class="diagram-top">
        <span id="flowCaption" style="font-weight: 600;">
          Search &amp; Live Read-Back: Zero-URI-read 4-level vector + BM25 + SKOS pivot search → exact byte ranges fetched from bridge/LRU cache and verified with eTag + SHA-256.
        </span>
        <span class="muted">Click any stage to inspect · Keys: 1 / 2 / 3 / T</span>
      </div>

      <div class="svg-scroll">
        <svg id="archSvg" viewBox="0 0 1120 315" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <marker id="arrowPrimary" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--primary)" />
            </marker>
            <marker id="arrowSuccess" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--success)" />
            </marker>
            <marker id="arrowChart" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--chart-3)" />
            </marker>
          </defs>

          <!-- STAGE 1: UNIFIED LIVE SOURCES -->
          <g id="stage-sources" class="node-box" data-stage="sources">
            <rect x="12" y="16" width="218" height="232" rx="12" fill="var(--card-2)" stroke="var(--border)" stroke-width="1.5" />
            <rect x="12" y="16" width="218" height="32" rx="12" fill="var(--secondary)" />
            <text x="24" y="37" font-size="12.5" font-weight="700" fill="var(--secondary-fg)">1. Live Sources (Truth)</text>

            <rect x="24" y="58" width="194" height="32" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="34" y="78" font-size="12" font-weight="600" fill="var(--fg)">Unified Versioned Bridge</text>

            <rect x="24" y="98" width="93" height="34" rx="6" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="70" y="119" text-anchor="middle" font-size="12" fill="var(--fg)">Text / MD</text>

            <rect x="125" y="98" width="93" height="34" rx="6" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="171" y="119" text-anchor="middle" font-size="12" fill="var(--fg)">PDFs</text>

            <rect x="24" y="140" width="93" height="34" rx="6" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="70" y="161" text-anchor="middle" font-size="12" fill="var(--fg)">Images</text>

            <rect x="125" y="140" width="93" height="34" rx="6" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="171" y="161" text-anchor="middle" font-size="12" fill="var(--fg)">JSON Rows</text>

            <text x="24" y="196" font-size="12" fill="var(--muted)">Descriptions, table lines,</text>
            <text x="24" y="212" font-size="12" fill="var(--muted)">wikis, docs &amp; ALM unified</text>
            <text x="24" y="232" font-size="12" font-weight="600" fill="var(--success)">eTag / Revision + SHA-256</text>
          </g>

          <!-- STAGE 2: INGEST, CRAWL & REFRESH -->
          <g id="stage-ingest" class="node-box" data-stage="ingest">
            <rect x="278" y="16" width="224" height="232" rx="12" fill="var(--card-2)" stroke="var(--border)" stroke-width="1.5" />
            <rect x="278" y="16" width="224" height="32" rx="12" fill="var(--secondary)" />
            <text x="290" y="37" font-size="12.5" font-weight="700" fill="var(--secondary-fg)">2. Ingest &amp; Refresh</text>

            <rect x="290" y="58" width="200" height="44" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="300" y="76" font-size="12" font-weight="600" fill="var(--fg)">Crawl Frontier &amp; Refresh</text>
            <text x="300" y="93" font-size="12" fill="var(--muted)">crawl · rebuild · refresh-topic</text>

            <rect x="290" y="110" width="200" height="62" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="300" y="128" font-size="12" font-weight="600" fill="var(--fg)">4-Level Cut + Hash + Embed</text>
            <text x="300" y="145" font-size="12" fill="var(--muted)">Unit · Passage · Weiszfeld</text>
            <text x="300" y="161" font-size="12" fill="var(--muted)">Section &amp; Page Centroids</text>

            <rect x="290" y="180" width="200" height="56" rx="7" fill="var(--card)" stroke="var(--warning)" stroke-width="1.2" />
            <text x="300" y="198" font-size="12" font-weight="700" fill="var(--warning)">Text Dropped After Embed</text>
            <text x="300" y="215" font-size="12" fill="var(--muted)">Only offsets, hashes, links,</text>
            <text x="300" y="229" font-size="12" fill="var(--muted)">vectors &amp; SKOS edges saved</text>
          </g>

          <!-- STAGE 3: NANOLANCE STORE -->
          <g id="stage-store" class="node-box" data-stage="store">
            <rect x="550" y="16" width="248" height="232" rx="12" fill="var(--card-2)" stroke="var(--primary)" stroke-width="1.8" />
            <rect x="550" y="16" width="248" height="32" rx="12" fill="var(--primary)" />
            <text x="562" y="37" font-size="12.5" font-weight="700" fill="var(--primary-fg)">3. Nanolance Store (0 Text)</text>

            <rect x="562" y="58" width="224" height="40" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="572" y="75" font-size="12" font-weight="600" fill="var(--fg)">Graph Tables (Lance v2.2)</text>
            <text x="572" y="91" font-size="12" fill="var(--muted)">graph_nodes · graph_edges</text>

            <rect x="562" y="104" width="224" height="40" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="572" y="121" font-size="12" font-weight="600" fill="var(--fg)">4-Level Vector Pyramid</text>
            <text x="572" y="137" font-size="12" fill="var(--muted)">Unit · Passage · Sec &amp; File Centroids</text>

            <rect x="562" y="150" width="224" height="40" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="572" y="167" font-size="12" font-weight="600" fill="var(--fg)">BM25 + Learned Catalog</text>
            <text x="572" y="183" font-size="12" fill="var(--muted)">kw_postings · IDs · JSONL aliases</text>

            <rect x="562" y="196" width="224" height="42" rx="7" fill="var(--card)" stroke="var(--chart-3)" stroke-width="1.3" />
            <text x="572" y="213" font-size="12" font-weight="700" fill="var(--chart-3)">SKOS Ontology (Always-On)</text>
            <text x="572" y="229" font-size="12" fill="var(--muted)">DocConcept · about_concept edges</text>
          </g>

          <!-- STAGE 4: SEARCH, READ-BACK & AGENTS -->
          <g id="stage-query" class="node-box" data-stage="query">
            <rect x="846" y="16" width="262" height="232" rx="12" fill="var(--card-2)" stroke="var(--border)" stroke-width="1.5" />
            <rect x="846" y="16" width="262" height="32" rx="12" fill="var(--secondary)" />
            <text x="858" y="37" font-size="12.5" font-weight="700" fill="var(--secondary-fg)">4. Search, Read-Back &amp; QA</text>

            <rect x="858" y="58" width="238" height="52" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="868" y="76" font-size="12" font-weight="600" fill="var(--fg)">Zero-URI-Read Discovery</text>
            <text x="868" y="93" font-size="12" fill="var(--muted)">4-level score + BM25 + SKOS pivot</text>

            <rect x="858" y="118" width="238" height="54" rx="7" fill="var(--card)" stroke="var(--success)" stroke-width="1.3" />
            <text x="868" y="136" font-size="12" font-weight="700" fill="var(--success)">Live / LRU Verified Read-Back</text>
            <text x="868" y="153" font-size="12" fill="var(--muted)">Byte range + SHA-256 check</text>
            <text x="868" y="166" font-size="12" fill="var(--muted)">Flags [CHANGED] if stale</text>

            <rect x="858" y="180" width="238" height="58" rx="7" fill="var(--card)" stroke="var(--border-soft)" />
            <text x="868" y="198" font-size="12" font-weight="600" fill="var(--fg)">docmem ask &amp; Agent Facade</text>
            <text x="868" y="215" font-size="12" fill="var(--muted)">Rerank · Multi-hop · --diligent</text>
            <text x="868" y="230" font-size="12" fill="var(--muted)">Small agents: find · read · trace · note</text>
          </g>

          <!-- CONNECTORS -->
          <path id="path-s-i" d="M 230 120 L 274 120" fill="none" stroke="var(--primary)" stroke-width="2.5" marker-end="url(#arrowPrimary)" />
          <path id="path-i-st" d="M 502 120 L 546 120" fill="none" stroke="var(--primary)" stroke-width="2.5" marker-end="url(#arrowPrimary)" />
          <path id="path-st-q" d="M 798 92 L 842 92" fill="none" stroke="var(--primary)" stroke-width="2.5" marker-end="url(#arrowPrimary)" />
          <path id="path-ont" d="M 674 144 C 710 156, 710 186, 674 196" fill="none" stroke="var(--chart-3)" stroke-width="2.5" marker-end="url(#arrowChart)" />
          <path id="path-ont-q" d="M 798 217 L 842 217" fill="none" stroke="var(--chart-3)" stroke-width="2.5" marker-end="url(#arrowChart)" />
          <path id="path-readback" d="M 121 248 L 121 290 L 977 290 L 977 252" fill="none" stroke="var(--success)" stroke-width="2.5" marker-end="url(#arrowSuccess)" />

          <rect x="378" y="276" width="388" height="26" rx="13" fill="var(--card)" stroke="var(--success)" stroke-width="1.2" />
          <text x="572" y="293" text-anchor="middle" font-size="12" font-weight="600" fill="var(--success)">
            Live / LRU-Cached Byte-Range Read-Back (eTag + SHA-256 Verified)
          </text>
        </svg>
      </div>

      <div class="inspector">
        <span id="stageDetailText">
          <strong>Nanolance Store:</strong> Single local directory of open Lance v2.2 tables written in C++ (~2.5 MB stripped). Stores graph nodes/edges, 4-level vectors, BM25 postings, learned aliases, and SKOS concepts — zero passage text.
        </span>
        <span id="stageBadge" class="pill">Map-guided search</span>
      </div>
    </section>

    <!-- INTERACTIVE DEEP-DIVE TABS -->
    <section class="panel tabs-panel">
      <div class="tablist" role="tablist">
        <button class="tab-btn" role="tab" aria-selected="true" data-tab="pyramid">4-Level Pyramid &amp; Weiszfeld Centroids</button>
        <button class="tab-btn" role="tab" aria-selected="false" data-tab="ontology">Always-On SKOS Ontology</button>
        <button class="tab-btn" role="tab" aria-selected="false" data-tab="rag">Normal (Graph)RAG vs. Docmem</button>
        <button class="tab-btn" role="tab" aria-selected="false" data-tab="nanolance">Nanolance &amp; Overall Pros / Cons</button>
        <button class="tab-btn" role="tab" aria-selected="false" data-tab="map">The System Map &amp; Cards</button>
      </div>

      <!-- TAB 1 -->
      <div id="tab-pyramid" class="tab-panel active grid-2">
        <div class="subcard">
          <div class="sub-title">4-Level Graded Retrieval (All Byte-Range Attributed)</div>
          <div class="muted">
            Every query scores candidates across all 4 granularities simultaneously so a pinpoint table row or sentence wins when its section &amp; page agree, while out-of-context lookalikes drop.
          </div>
          <div style="margin-top: 4px;">
            <div class="bar-row">
              <div class="bar-head"><span>Atomic Unit (sentence / table row / list / vision)</span><strong>0.50</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:50%; background: var(--chart-1);"></div></div>
            </div>
            <div class="bar-row">
              <div class="bar-head"><span>Passage (~180-word semantic chunk)</span><strong>0.30</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:30%; background: var(--chart-2);"></div></div>
            </div>
            <div class="bar-row">
              <div class="bar-head"><span>Section Centroid (offline, zero embed calls)</span><strong>0.12</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:12%; background: var(--chart-3);"></div></div>
            </div>
            <div class="bar-row" style="margin-bottom:0;">
              <div class="bar-head"><span>Page / File Centroid (offline, zero embed calls)</span><strong>0.08</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:8%; background: var(--chart-4);"></div></div>
            </div>
          </div>
        </div>

        <div class="subcard">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
            <span class="sub-title">Why Spherical Weiszfeld Median Beats Mean</span>
            <button id="centroidToggle">Show: Weiszfeld Median</button>
          </div>
          <div id="centroidDesc" class="muted">
            Iterative Weiszfeld reweighting on the unit sphere smoothly down-weights boilerplate (revision tables, TOCs, legal footers) without hard-dropping any passage — zero LLM cost, upgradable in place.
          </div>
          <div class="mini-grid">
            <div class="mini-box"><div class="muted">Core Tech</div><div id="wCore" class="c-success">weight 1.00</div></div>
            <div class="mini-box"><div class="muted">Specs / Tables</div><div id="wSpec" class="c-success">weight 0.94</div></div>
            <div class="mini-box"><div class="muted">Boilerplate</div><div id="wOutlier" class="c-warning">weight 0.21</div></div>
          </div>
          <div class="muted">
            <strong>Reused everywhere:</strong> powers hierarchical grading, offline SKOS ontology classification, and cross-DB alignment.
          </div>
        </div>
      </div>

      <!-- TAB 2 -->
      <div id="tab-ontology" class="tab-panel grid-3">
        <div class="subcard">
          <div class="sub-title c-chart3">1. Create &amp; Load Once</div>
          <div class="muted">Author or customize a compact domain SKOS Turtle file (e.g. <code>examples/engineering_ontology.ttl</code> — 25–150 subsystem/discipline concepts).</div>
          <pre>docmem ontology load --db "$KB" \\
  --skos engineering_ontology.ttl \\
  --scheme eng</pre>
        </div>
        <div class="subcard">
          <div class="sub-title c-primary">2. Auto-Classify (Zero LLM)</div>
          <div class="muted">Reuses precomputed Weiszfeld <code>DocFile_centroid</code> &amp; <code>DocSection_centroid</code> vectors via one NumPy matmul (&lt;0.2 s, 0 source reads, 100% coverage).</div>
          <ul class="muted">
            <li>Runs automatically on <code>index</code>, <code>upgrade-hierarchy</code> &amp; <code>compact</code>.</li>
            <li>Canonical hierarchy beats drifting free-form LLM topics.</li>
            <li>Inspect KB coverage via <code>docmem concepts --tree</code>.</li>
          </ul>
        </div>
        <div class="subcard">
          <div class="sub-title c-success">3. Default-On Everywhere</div>
          <ul class="muted">
            <li><strong><code>ask</code>:</strong> auto-enables <code>--pivot 2</code> to bridge unlinked siloed docs (~5–15 ms).</li>
            <li><strong>Small agents (<code>find</code> / <code>trace</code>):</strong> adds concept breadcrumbs &amp; cross-doc concept-sibling handles automatically.</li>
            <li><strong><code>refresh-topic</code>:</strong> matches concepts + narrower descendants.</li>
            <li><strong>Opt-out anywhere:</strong> pass <code>--no-ontology</code> (&lt;1 ms no-op if no scheme loaded).</li>
          </ul>
        </div>
      </div>

      <!-- TAB 3 -->
      <div id="tab-rag" class="tab-panel grid-2">
        <div class="subcard">
          <div class="sub-title muted">Standard (Graph)RAG Baseline</div>
          <ul class="muted">
            <li><strong>Stored chunks:</strong> copies raw text into vector/graph DB → compliance risk &amp; silent staleness.</li>
            <li><strong>Flat chunks:</strong> fixed-size windows; re-embeds entire doc when top lines shift.</li>
            <li><strong>LLM-heavy graph:</strong> expensive extraction required before any graph/topic structure exists.</li>
            <li><strong>Static index:</strong> does not learn verified query aliases over time.</li>
            <li><strong>Unverified citations:</strong> returns stale text without checking upstream revisions.</li>
          </ul>
        </div>
        <div class="subcard accent-primary">
          <div class="sub-title c-primary">What Makes Docmem Special</div>
          <ul>
            <li><strong>Zero-text pointer index:</strong> stores only <code>(URI, offset, length, SHA-256)</code> + vectors.</li>
            <li><strong>Hash-checked read-back:</strong> checks the live eTag/version and the SHA-256 of each cited range; flags <code>[CHANGED]</code> explicitly.</li>
            <li><strong>Offset-aware incremental diff:</strong> editing top of a 700 KB file re-embeds 1 passage, shifts 848 graph-only.</li>
            <li><strong>4-level pyramid + Weiszfeld centroids + SKOS:</strong> zero-LLM hierarchy &amp; cross-doc pivot.</li>
            <li><strong>Demand-driven learned catalog &amp; 4-verb agent facade:</strong> <code>find · read · trace · note</code> with zero-URI-read search.</li>
          </ul>
        </div>
      </div>

      <!-- TAB 4 -->
      <div id="tab-nanolance" class="tab-panel grid-2">
        <div class="subcard accent-success">
          <div class="sub-title c-success">What Is Good (Nanolance + Docmem)</div>
          <ul>
            <li><strong>Tiny single-engine stack:</strong> ~2.5 MB C++ library replaces separate Graph DB + Vector DB (~165 MB Rust Lance).</li>
            <li><strong>Lean, columnar index:</strong> vectors, pointers and graph links in Lance tables (bitpacking, RLE, dictionary, FSST, zero-copy Arrow). The map and cards are built from the same graph.</li>
            <li><strong>Open &amp; lock-free reads:</strong> standard Lance v2.2 readable by stock pylance/Polars/DuckDB; readers take no locks.</li>
            <li><strong>Right-sized graph:</strong> 1–2 hop lookups map cleanly to filtered columnar scans without Cypher overhead.</li>
            <li><strong>Trust &amp; compliance:</strong> zero text in DB, egress isolation, claim-level <code>--diligent</code> citations.</li>
          </ul>
        </div>
        <div class="subcard accent-warning">
          <div class="sub-title c-warning">What Is Challenging (Trade-offs)</div>
          <ul class="muted">
            <li><strong>No Cypher / native adjacency lists:</strong> deep traversals load edges in memory or run chunked <code>IN (...)</code> scans.</li>
            <li><strong>MVCC write amplification:</strong> upserts/deletes create fragments &amp; versions → needs periodic <code>docmem compact</code>.</li>
            <li><strong>Single-writer FileLock:</strong> crawlers, rebuilds &amp; compaction serialize (local single-user design).</li>
            <li><strong>Hybrid sidecars:</strong> mutable crawl/refresh queues &amp; LRU cache still use SQLite + JSONL sidecars.</li>
            <li><strong>Live read-back dependency:</strong> uncached or modified sources require bridge/network/auth at answer time.</li>
          </ul>
        </div>
      </div>
      <!-- TAB 5: THE SYSTEM MAP AND ITS CARDS -->
      <div id="tab-map" class="tab-panel grid-2">
        <div class="subcard accent-primary">
          <div class="sub-title c-primary">The map: a picture of the system before the search</div>
          <ul>
            <li><strong>Overview:</strong> what the system is, its variants, which document to trust for what, its components and interfaces.</li>
            <li><strong>Contradictions:</strong> two documents that disagree about one component, both named.</li>
            <li><strong>Gaps:</strong> subjects no document covers, so the reader asks for a source instead of searching.</li>
          </ul>
          <p class="muted">The map holds claims and line numbers, not copies of the text. A claim is dropped when its numbers are not in the document.</p>
        </div>
        <div class="subcard accent-success">
          <div class="sub-title c-success">Cards: one node per component, joined across documents</div>
          <ul>
            <li>Every fact about one component from every document, each with its variant and its source line.</li>
            <li>Names are joined: "ctrl_board", "Control Board" and "main controller" become one card.</li>
            <li><strong>See also</strong> links connect similar cards that are not certainly the same thing.</li>
            <li>Flags say when a reader found a source that says otherwise, or when a source changed since.</li>
          </ul>
        </div>
        <div class="subcard span-2 accent-primary">
          <div class="sub-title c-primary">A card (illustrative)</div>
          <pre class="card-sample"># Inlet pump
Also called: pump_1, P1, feed pump
In variants: Rig A, Rig B
Part of: feed system
Has parts: motor, relief valve
See also: pump controller

## Facts (ID, statement, [variant], source)
- rated flow: 40 l/min [Rig A, Rig B]   rig_a/parts.csv:4
- rated voltage: 24 V [Rig A]           rig_a/parts.csv:4
- rated voltage: 28 V [Rig B]           rig_b/parts.csv:4

## Sources that disagree
- Mass is 3.1 kg in the parts list and 3.4 kg in the manual</pre>
        </div>
        <div class="subcard accent-success">
          <div class="sub-title c-success">How the map and cards help the graph and retrieval</div>
          <ul>
            <li>The graph gets edges that search alone does not: component to document, component to interface, and conflict edges between sources.</li>
            <li>An agent reads the overview first, so it knows what to ask. Then it reads the cards for the components it needs.</li>
            <li>Every card fact still goes through the same read-back: the cited range is read again and its hash checked.</li>
            <li>The map is built from the documents incrementally: new and changed documents update it, the rest are not read again.</li>
          </ul>
        </div>
        <div class="subcard accent-warning">
          <div class="sub-title c-warning">Where it does not help (said up front)</div>
          <ul class="muted">
            <li>A single precise question that names its subject: search already does that well.</li>
            <li>A small collection of a few pages.</li>
            <li>Collections of well-written articles: the map changes how the answer is found, not much how good it is.</li>
            <li>The model decides which names are the same and which subjects are components: read the overview once after a build.</li>
          </ul>
        </div>
      </div>
    </section>

    <!-- WHY IT MATTERS -->
    <section class="panel value-panel" aria-labelledby="valueTitle">
      <div class="sub-title c-success">Why it matters for the investment</div>
      <h2 id="valueTitle">Less time hunting, fewer silent mistakes, answers that can be audited</h2>
      <div class="value-grid">
        <div class="subcard accent-primary">
          <div class="sub-title c-primary">Less re-searching</div>
          <ul>
            <li>People start from the overview and the cards, not from a blank search box.</li>
            <li>One build serves many questions, and the map grows as documents arrive.</li>
          </ul>
        </div>
        <div class="subcard accent-warning">
          <div class="sub-title c-warning">Fewer silent mistakes</div>
          <ul>
            <li>Contradictions and superseded sources are shown with both names.</li>
            <li>A changed source is flagged when it is read, not answered from memory.</li>
          </ul>
        </div>
        <div class="subcard accent-success">
          <div class="sub-title c-success">Auditable and local</div>
          <ul>
            <li>Each statement traces to a line in a source file, checked at the time of reading.</li>
            <li>The index holds vectors, pointers and graph links, on your own servers.</li>
          </ul>
        </div>
      </div>
    </section>

    <footer class="footer-note">
      <span>100% self-contained offline HTML (zero external CDNs or network calls)</span>
      <span>Rebuild anywhere: <code>python3 tools/build_slide.py --out slide.html</code></span>
    </footer>
  </div>

  <script>
    const modes = {
      ingest: {
        caption: "Ingest Flow: Unified bridge streams content → 4-level cut + SHA-256 + embed + offline Weiszfeld centroids → text is DROPPED; only pointers, vectors & SKOS edges persist.",
        active: ["path-s-i", "path-i-st", "path-ont"],
        highlight: ["stage-sources", "stage-ingest", "stage-store"]
      },
      query: {
        caption: "Search & Live Read-Back: Zero-URI-read 4-level vector + BM25 + SKOS pivot search → exact byte ranges fetched from bridge/LRU cache and verified with eTag + SHA-256.",
        active: ["path-st-q", "path-ont-q", "path-readback"],
        highlight: ["stage-store", "stage-query", "stage-sources"]
      },
      ontology: {
        caption: "Always-On SKOS Ontology: Offline Weiszfeld centroids classify docs & sections (<0.2 s, 0 LLM calls) → auto-pivots ask, find, trace & refresh-topic across siloed docs (--no-ontology to opt out).",
        active: ["path-ont", "path-ont-q"],
        highlight: ["stage-store", "stage-query"]
      }
    };

    const stages = {
      sources: {
        text: "<strong>Unified Live Sources Bridge:</strong> Abstracts all upstream repos/wikis/ALM behind one versioned read-back contract exposing Text/Markdown, PDFs, Images, and Structured JSON (descriptions & table-line rows).",
        badge: "eTag + SHA-256"
      },
      ingest: {
        text: "<strong>Ingest, Crawl & Surgical Refresh:</strong> Continuous SQLite crawl frontier + single-doc rebuild + topic/neighborhood refresh. Cuts into 4 levels, hashes every span, and drops raw text after embedding.",
        badge: "Offset-aware diff"
      },
      store: {
        text: "<strong>Nanolance Store (Zero Text):</strong> One local directory of open Lance v2.2 tables (C++, ~2.5 MB): graph_nodes, graph_edges, 4-level vectors, BM25 postings, learned aliases, and SKOS concepts.",
        badge: "Map-guided search"
      },
      query: {
        text: "<strong>Search, Read-Back & Agents:</strong> Hybrid 4-level + BM25 + SKOS pivot discovery with zero URI reads; live/LRU read-back verifies SHA-256 before feeding ask (--diligent, --hops) or small agents (find/read/trace/note).",
        badge: "Zero stale answers"
      }
    };

    const allPaths = ["path-s-i", "path-i-st", "path-st-q", "path-ont", "path-ont-q", "path-readback"];
    const allStages = ["stage-sources", "stage-ingest", "stage-store", "stage-query"];

    function setMode(modeKey) {
      const m = modes[modeKey];
      document.getElementById("flowCaption").textContent = m.caption;
      document.querySelectorAll(".mode-btn").forEach(btn => {
        btn.setAttribute("aria-pressed", String(btn.dataset.mode === modeKey));
      });
      allPaths.forEach(id => {
        const el = document.getElementById(id);
        el.classList.toggle("flow-active", m.active.includes(id));
        el.classList.toggle("flow-dim", !m.active.includes(id));
      });
      allStages.forEach(id => {
        document.getElementById(id).classList.toggle("node-highlight", m.highlight.includes(id));
      });
    }

    document.querySelectorAll(".mode-btn").forEach(btn => {
      btn.addEventListener("click", () => setMode(btn.dataset.mode));
    });

    document.querySelectorAll(".node-box").forEach(box => {
      box.addEventListener("click", () => {
        const s = stages[box.dataset.stage];
        document.getElementById("stageDetailText").innerHTML = s.text;
        document.getElementById("stageBadge").textContent = s.badge;
      });
    });

    document.querySelectorAll(".tab-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach(b => b.setAttribute("aria-selected", String(b === btn)));
        document.querySelectorAll(".tab-panel").forEach(p => {
          p.classList.toggle("active", p.id === `tab-${target}`);
        });
      });
    });

    let useWeiszfeld = true;
    document.getElementById("centroidToggle").addEventListener("click", (e) => {
      useWeiszfeld = !useWeiszfeld;
      e.target.textContent = useWeiszfeld ? "Show: Weiszfeld Median" : "Show: Naive Mean";
      document.getElementById("centroidDesc").textContent = useWeiszfeld
        ? "Iterative Weiszfeld reweighting on the unit sphere smoothly down-weights boilerplate (revision tables, TOCs, legal footers) without hard-dropping any passage — zero LLM cost, upgradable in place."
        : "Simple arithmetic mean gives every passage equal weight, allowing repetitive revision headers, disclaimers, or noisy tables to pull the document/section centroid off-topic.";
      document.getElementById("wCore").textContent = "weight 1.00";
      document.getElementById("wSpec").textContent = useWeiszfeld ? "weight 0.94" : "weight 1.00";
      document.getElementById("wOutlier").textContent = useWeiszfeld ? "weight 0.21" : "weight 1.00 (pulled!)";
    });

    // Theme toggle (defaults to OS preference)
    const root = document.documentElement;
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) {
      root.setAttribute("data-theme", "light");
    }
    function toggleTheme() {
      const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      root.setAttribute("data-theme", next);
    }
    document.getElementById("themeToggle").addEventListener("click", toggleTheme);

    document.addEventListener("keydown", (e) => {
      if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
      if (e.key === "1") setMode("ingest");
      else if (e.key === "2") setMode("query");
      else if (e.key === "3") setMode("ontology");
      else if (e.key.toLowerCase() === "t") toggleTheme();
    });

    setMode("query");
  </script>
</body>
</html>
"""


def build_slide(
    *,
    badge: str = "DOCMEM",
    headline: str = "Graph and map retrieval over your documents, with every answer traceable to its source",
    title: str = "Docmem — Architecture, system map and cards",
) -> str:
    return (
        HTML_TEMPLATE.replace("__BADGE__", html.escape(badge))
        .replace("__HEADLINE__", html.escape(headline))
        .replace("__PAGE_TITLE__", html.escape(title))
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="build_slide.py",
        description="Build the zero-dependency offline Docmem interactive architecture slide.",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"output HTML path (default: {DEFAULT_OUT})",
    )
    ap.add_argument("--badge", default="DOCMEM", help="header badge label")
    ap.add_argument(
        "--headline",
        default="Graph and map retrieval over your documents, with every answer traceable to its source",
        help="slide headline",
    )
    ap.add_argument("--title", default="Docmem — Architecture, system map and cards", help="HTML <title>")
    args = ap.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        build_slide(badge=args.badge, headline=args.headline, title=args.title),
        encoding="utf-8",
    )
    print(f"Wrote standalone offline slide to {args.out} ({args.out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
