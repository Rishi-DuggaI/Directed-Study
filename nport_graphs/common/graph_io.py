"""
Reading graphs and node data, writing the interactive graph.html, and highlighting an ETF set in it.

graph.html keeps its data in one JSON block, <script id="graph-data" type="application/json">, so
highlight() can restyle nodes by editing that JSON and load_graph() can read the graph back out of it.
"""

import json
import pickle
import re
from pathlib import Path

import pandas as pd

DATA_RE = re.compile(r'(<script id="graph-data" type="application/json">)(.*?)(</script>)', re.S)
MAX_DRAWN_EDGES = 15000   # browsers struggle beyond this; bigger graphs show their strongest edges
HIGHLIGHT = {"background": "#FF0000", "border": "#7a0000"}
DIMMED = {"background": "#e6e6e6", "border": "#cccccc"}
NORMAL = {"background": "#4c78a8", "border": "#2b4a6f"}


# ---------------------------------------------------------------- reading

def load_graph(path):
    """Adjacency list as {etf: set(neighbors)} from an adjacency-list .json or a graph.html written below."""
    path = Path(path)
    if path.suffix.lower() == ".html":
        data = _read_html_data(path.read_text(encoding="utf-8"))
        if not data["complete"]:
            raise SystemExit(f"{path} only draws the strongest edges of a large graph; "
                             f"run on the adjacency-list .json instead")
        adj = {n["id"]: set() for n in data["nodes"]}
        for e in data["edges"]:
            adj[e["from"]].add(e["to"])
            adj[e["to"]].add(e["from"])
        return adj
    raw = json.loads(path.read_text(encoding="utf-8"))
    adj = {str(k): {str(x) for x in v} for k, v in raw.items()}
    for u, nbrs in adj.items():                        # an undirected graph must list each edge both ways
        for v in nbrs:
            assert u in adj.get(v, ()), f"adjacency list is not symmetric: {u} -> {v}"
    return adj


def find_nodes_csv(graph_path):
    """nodes.csv written by nport_to_graphs.py, two folders up from adjacency_lists/<graph>.json."""
    for d in [Path(graph_path).parent, *Path(graph_path).parents]:
        if (d / "nodes.csv").exists():
            return d / "nodes.csv"
    raise SystemExit(f"Could not find nodes.csv above {graph_path}; pass --nodes")


def load_node_info(nodes_csv, graph_nodes):
    """One row per graph node: node_id, name, series_id, ticker, net_assets, num_holdings (asset_count)."""
    info = pd.read_csv(nodes_csv, dtype={"node_id": str, "series_id": str, "ticker": str})
    info = info[info["node_id"].isin(graph_nodes)].reset_index(drop=True)
    missing = set(graph_nodes) - set(info["node_id"])
    if missing:
        raise SystemExit(f"{len(missing)} graph nodes are not in {nodes_csv}: {sorted(missing)[:10]}")
    return info


def load_edge_weights(graph_path):
    """{(u, v): similarity} from the matching graphs/<name>.gpickle, if present (used only to pick which
    edges to draw in large graph.html files)."""
    p = Path(graph_path).parent.parent / "graphs" / (Path(graph_path).stem + ".gpickle")
    if not p.exists():
        return {}
    with open(p, "rb") as f:
        G = pickle.load(f)
    return {tuple(sorted((u, v))): w for u, v, w in G.edges(data="weight")}


# ---------------------------------------------------------------- graph.html

def write_graph_html(adj, info, path, title, edge_weights=None):
    """Interactive graph (vis-network): node size = net assets, hover shows name/ticker/assets."""
    all_edges = sorted({tuple(sorted((u, v))) for u, nbrs in adj.items() for v in nbrs})
    complete = len(all_edges) <= MAX_DRAWN_EDGES
    drawn = all_edges if complete else sorted(all_edges, key=lambda e: -(edge_weights or {}).get(e, 0))[:MAX_DRAWN_EDGES]
    na = dict(zip(info["node_id"], info["net_assets"].fillna(0)))
    names = dict(zip(info["node_id"], info["name"]))
    nodes = [{"id": v, "label": v, "value": float(na.get(v, 0)) ** 0.5,
              "title": f"{v}\n{names.get(v, '')}\nnet assets ${na.get(v, 0) / 1e9:,.2f}B\ndegree {len(adj[v])}",
              "color": NORMAL, "borderWidth": 1} for v in sorted(adj)]
    data = {"title": title, "complete": complete, "n_edges": len(all_edges),
            "nodes": nodes, "edges": [{"from": u, "to": v} for u, v in drawn]}
    note = "" if complete else f" (strongest {len(drawn):,} of {len(all_edges):,} edges drawn)"
    html = TEMPLATE.replace("__TITLE__", title).replace("__NOTE__", note).replace("__DATA__", _dump(data))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(html, encoding="utf-8")


def highlight(html_in, html_out, etf_set, label=None):
    """Copy graph.html with the ETFs in etf_set bright red (#FF0000, thick border) and all others dimmed."""
    html = Path(html_in).read_text(encoding="utf-8")
    data = _read_html_data(html)
    etf_set = set(etf_set)
    for n in data["nodes"]:
        on = n["id"] in etf_set
        n["color"] = HIGHLIGHT if on else DIMMED
        n["borderWidth"] = 5 if on else 1
        n["font"] = {"color": "#000000" if on else "#b0b0b0"}
    data["highlight"] = {"label": label or "highlighted set", "size": len(etf_set)}
    html = DATA_RE.sub(lambda m: m.group(1) + _dump(data) + m.group(3), html, count=1)
    Path(html_out).parent.mkdir(parents=True, exist_ok=True)
    Path(html_out).write_text(html, encoding="utf-8")


def _read_html_data(html):
    m = DATA_RE.search(html)
    if not m:
        raise SystemExit("graph-data block not found; was this graph.html written by graph_io.write_graph_html?")
    return json.loads(m.group(2))


def _dump(data):
    return json.dumps(data, separators=(",", ":")).replace("</", "<\\/")


TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>__TITLE__</title>
<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>
 body{margin:0;font-family:system-ui,sans-serif} #bar{padding:8px 14px;border-bottom:1px solid #ddd}
 #net{position:absolute;top:58px;bottom:0;left:0;right:0} .key{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:middle;margin:0 4px 0 12px}
</style></head><body>
<div id="bar"><b>__TITLE__</b>__NOTE__ <span id="info"></span><br>
<small>Node size = net assets. Hover a node for details; scroll to zoom; drag to pan.</small></div>
<div id="net"></div>
<script id="graph-data" type="application/json">__DATA__</script>
<script>
const data = JSON.parse(document.getElementById('graph-data').textContent);
const info = document.getElementById('info');
info.textContent = ` — ${data.nodes.length.toLocaleString()} ETFs, ${data.n_edges.toLocaleString()} edges`;
if (data.highlight) {
  info.innerHTML += ` <span class="key" style="background:#FF0000"></span>${data.highlight.label}: ${data.highlight.size.toLocaleString()} ETFs`
                  + ` <span class="key" style="background:#e6e6e6"></span>others`;
}
const big = data.nodes.length > 500;
new vis.Network(document.getElementById('net'),
  {nodes: new vis.DataSet(data.nodes), edges: new vis.DataSet(data.edges)},
  {nodes: {shape: 'dot', scaling: {min: big ? 4 : 10, max: big ? 30 : 60}, font: {size: big ? 10 : 14}},
   edges: {color: {color: '#9a9a9a', opacity: big ? 0.25 : 0.6}, width: big ? 0.5 : 1, smooth: false},
   layout: {improvedLayout: false, randomSeed: 42},
   physics: {solver: 'forceAtlas2Based', stabilization: {iterations: big ? 150 : 400},
             forceAtlas2Based: {gravitationalConstant: big ? -30 : -60, springLength: big ? 30 : 120}},
   interaction: {hover: true, tooltipDelay: 80}})
  .once('stabilizationIterationsDone', function () { this.setOptions({physics: false}); });
</script></body></html>
"""
