"""
Greedy Independent Sets and Vertex Covers for one ETF graph, with Sharpe weights from N-PORT.

    python scripts/run.py output_all/adjacency_lists/overlap_t0p3.json --nport data/nport_history --out results/output_all/overlap_t0p3

The graph can be an adjacency-list .json (from nport_to_graphs.py) or a graph.html written by graph_io.
Writes to --out:
    <problem>_<criterion>.json   the 8 ETF sets (+ VC_matching baseline)
    weights.csv, unmatched.csv, class_choice.csv, summary.csv
    graph.html and html/<problem>_<criterion>.html (set in red, everything else dimmed)
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))   # so `python scripts/run.py` can import IS/, VC/ and common/

import networkx as nx   # noqa: E402  (only used to cross-check results)
import pandas as pd     # noqa: E402

from IS import independent_set as indep   # noqa: E402
from VC import vertex_cover as cover      # noqa: E402
from common import graph_io, graph_ops     # noqa: E402
from common import nport_weights as nw     # noqa: E402


def capital_of(info, key="net_assets"):
    """Capital per ETF for the volume criterion: NET_ASSETS from N-PORT, falling back to asset_count
    (number of holdings) when net assets are missing. key="asset_count" uses holdings count only."""
    out = {}
    for r in info.itertuples(index=False):
        na = r.net_assets
        use_na = key == "net_assets" and pd.notna(na) and na > 0
        out[r.node_id] = float(na) if use_na else float(r.num_holdings)
    return out


def solve(adj, capital, w):
    """All sets, each with its runtime: {"IS_min_degree": (set, seconds), ...}."""
    jobs = {
        "IS_min_degree": lambda: indep.is_min_degree(adj),
        "IS_max_degree": lambda: indep.is_max_degree(adj),
        "IS_volume": lambda: indep.is_volume(adj, capital),
        "IS_sharpe": lambda: indep.is_gwmin(adj, w),
        "VC_min_degree": lambda: cover.vc_min_degree(adj),
        "VC_max_degree": lambda: cover.vc_max_degree(adj),
        "VC_volume": lambda: cover.vc_volume(adj, capital),
        "VC_sharpe": None,   # complement of IS_sharpe, filled in below
        "VC_matching": lambda: cover.vc_matching(adj),
    }
    results = {}
    for name, fn in jobs.items():
        t0 = time.perf_counter()
        s = cover.vc_from_independent_set(adj, results["IS_sharpe"][0]) if name == "VC_sharpe" else fn()
        results[name] = (s, time.perf_counter() - t0)
    return results


def verify(adj, results, w):
    """Assertions: IS independent + maximal, VC covers every edge, weights > 0, GWMIN guarantee.
    Each check is repeated with networkx as an independent cross-check."""
    G = nx.Graph()
    G.add_nodes_from(adj)
    G.add_edges_from(graph_ops.edges(adj))
    assert all(x > 0 for x in w.values()), "all Sharpe weights must be > 0"
    for name, (s, _) in results.items():
        if name.startswith("IS_"):
            assert indep.is_maximal_independent(adj, s), f"{name} is not a maximal independent set"
            assert G.subgraph(s).number_of_edges() == 0 and nx.is_dominating_set(G, s), f"{name}: networkx disagrees"
        else:
            assert cover.is_vertex_cover(adj, s), f"{name} is not a vertex cover"
            H = G.copy()
            H.remove_nodes_from(s)
            assert H.number_of_edges() == 0, f"{name}: networkx disagrees"
    total = sum(w[v] for v in results["IS_sharpe"][0])
    bound = indep.gwmin_bound(adj, w)
    assert total >= bound - 1e-9, f"GWMIN guarantee violated: {total} < {bound}"
    return bound


def summarize(results, weights, info):
    wt = dict(zip(weights["node"], weights["weight"]))
    raw = dict(zip(weights["node"], weights["sharpe_raw"]))
    ok = dict(zip(weights["node"], weights["has_data"]))
    holdings = dict(zip(info["node_id"], info["num_holdings"]))
    rows = []
    for name, (s, secs) in results.items():
        problem, criterion = name.split("_", 1)
        with_data = [raw[v] for v in s if ok[v]]
        rows.append({"problem": problem, "criterion": criterion, "set_size": len(s),
                     "total_sharpe_weight": round(sum(wt[v] for v in s), 4),
                     "mean_sharpe_raw": round(sum(with_data) / len(with_data), 4) if with_data else None,
                     "n_insufficient_data": sum(not ok[v] for v in s),
                     "total_asset_count": int(sum(holdings[v] for v in s)),
                     "runtime_s": round(secs, 4)})
    return pd.DataFrame(rows)


def run_graph(graph_path, out, returns, series, etf_classes, nodes_csv=None, min_months=24,
              risk_free=0.0, volume_key="net_assets", quiet=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    adj = graph_io.load_graph(graph_path)
    info = graph_io.load_node_info(nodes_csv or graph_io.find_nodes_csv(graph_path), set(adj))

    # Sharpe weights
    weights, unmatched, class_choice = nw.compute_weights(info, returns, series, etf_classes, min_months, risk_free)
    weights.to_csv(out / "weights.csv", index=False)
    unmatched.to_csv(out / "unmatched.csv", index=False)
    class_choice.to_csv(out / "class_choice.csv", index=False)
    for r in unmatched.itertuples(index=False):
        print(f"  UNMATCHED: {r.node}  '{r.name}'  ({r.match})")
    w = dict(zip(weights["node"], weights["weight"]))

    # the 8 sets (+ matching baseline), checks, outputs
    results = solve(adj, capital_of(info, volume_key), w)
    bound = verify(adj, results, w)
    for name, (s, _) in results.items():
        problem, criterion = name.split("_", 1)
        (out / f"{name}.json").write_text(json.dumps(
            {"problem": problem, "criterion": criterion, "size": len(s), "etfs": sorted(s)}, indent=1))
    summary = summarize(results, weights, info)
    summary.to_csv(out / "summary.csv", index=False)

    title = Path(graph_path).stem
    graph_io.write_graph_html(adj, info, out / "graph.html", title, graph_io.load_edge_weights(graph_path))
    for name, (s, _) in results.items():
        graph_io.highlight(out / "graph.html", out / "html" / f"{name}.html", s, label=name)

    # report
    n_matched = int(weights["series_id"].notna().sum())
    n_data = int(weights["has_data"].sum())
    is_w = {n: sum(w[v] for v in results[n][0]) for n in ["IS_min_degree", "IS_max_degree", "IS_volume", "IS_sharpe"]}
    print(f"\n=== {graph_path}  ({len(adj):,} ETFs, {len(graph_ops.edges(adj)):,} edges)")
    for name, (s, _) in results.items():
        if quiet:
            print(f"  {name:<14} size {len(s):>5}")
        else:
            print(f"  {name:<14} size {len(s):>5}: {', '.join(sorted(s))}")
    print(f"  matched to N-PORT: {n_matched:,}/{len(adj):,};  with {min_months}+ months of returns: {n_data:,}")
    print(f"  total Sharpe weight: " + ", ".join(f"{k} {v:.2f}" for k, v in is_w.items())
          + f";  GWMIN bound {bound:.2f}")
    beats = all(is_w["IS_sharpe"] > is_w[k] for k in ["IS_min_degree", "IS_max_degree", "IS_volume"])
    print(f"  IS_sharpe has a higher total weight than all three unweighted sets: {'YES' if beats else 'NO'}")
    summary.insert(0, "graph", title)
    return summary, {"graph": title, "nodes": len(adj), "matched": n_matched, "with_data": n_data,
                     **{f"w_{k}": round(v, 4) for k, v in is_w.items()}, "gwmin_bound": round(bound, 4),
                     "is_sharpe_beats_all": beats}


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("graph", help="adjacency-list .json or graph.html")
    p.add_argument("--nport", required=True, help="folder with one or more unzipped N-PORT quarters")
    p.add_argument("--out", default="results")
    p.add_argument("--nodes", help="nodes.csv (default: found next to the graph)")
    p.add_argument("--tickers-json", default=str(ROOT / "data" / "company_tickers_mf.json"), help="to identify ETF share classes")
    p.add_argument("--min-months", type=int, default=24)
    p.add_argument("--risk-free", type=float, default=0.0, help="annual risk-free rate, e.g. 0.04 (default 0)")
    p.add_argument("--volume-key", choices=["net_assets", "asset_count"], default="net_assets")
    p.add_argument("--quiet", action="store_true", help="print set sizes only, not the ETF lists")
    return p


def main():
    args = parser().parse_args()
    returns, series = nw.load_nport_history(args.nport)
    etf_classes = nw.load_etf_classes(args.tickers_json)
    run_graph(args.graph, args.out, returns, series, etf_classes, args.nodes, args.min_months,
              args.risk_free, args.volume_key, args.quiet)


if __name__ == "__main__":
    main()
