"""
Independent sanity checks on finished results (re-reads everything from disk).

    python scripts/sanity_check.py --graphs output_all output_tech --results results --prices data/etf_prices_all.csv

1. Every saved set, re-validated against the adjacency list it came from (own code + networkx).
2. Consistency: VC_sharpe = complement of IS_sharpe; VC_min_degree = complement of IS_min_degree;
   every cover >= matching lower bound (|VC_matching| / 2); IS_volume contains the largest ETF.
3. Weights: Sharpe distribution, outliers, months of data, share-class choices.
4. N-PORT monthly returns vs month-end returns computed from Yahoo prices (checks the month mapping).
5. Small graphs (<= 20 ETFs): greedy results vs the exact optimum found by trying every subset.
"""

import argparse
import json
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd


def load_adj(path):
    return {k: set(v) for k, v in json.loads(Path(path).read_text()).items()}


def check_sets(graph_dirs, results_root):
    rows = []
    for gdir in graph_dirs:
        gdir = Path(gdir)
        nodes = pd.read_csv(gdir / "nodes.csv")
        largest = nodes.loc[nodes["net_assets"].idxmax(), "node_id"]
        for adj_path in sorted((gdir / "adjacency_lists").glob("*.json")):
            adj = load_adj(adj_path)
            G = nx.Graph()
            G.add_nodes_from(adj)
            G.add_edges_from((u, v) for u in adj for v in adj[u])
            res = next(p for p in Path(results_root).rglob(adj_path.stem) if p.is_dir() and gdir.name.split("_")[-1] in str(p))
            sets = {p.stem: set(json.loads(p.read_text())["etfs"]) for p in res.rglob("*_*.json")
                    if p.stem.startswith(("IS_", "VC_"))}
            assert len(sets) == 9, (res, sorted(sets))
            for name, s in sets.items():
                assert s <= set(adj), f"{name}: unknown ETFs"
                if name.startswith("IS_"):
                    assert G.subgraph(s).number_of_edges() == 0, f"{adj_path.stem} {name} not independent"
                    assert nx.is_dominating_set(G, s), f"{adj_path.stem} {name} not maximal"
                else:
                    H = G.copy()
                    H.remove_nodes_from(s)
                    assert H.number_of_edges() == 0, f"{adj_path.stem} {name} misses an edge"
            n = len(adj)
            lower = len(sets["VC_matching"]) // 2           # any cover needs >= one node per matching edge
            assert all(len(sets[k]) >= lower for k in sets if k.startswith("VC_"))
            assert sets["VC_sharpe"] == set(adj) - sets["IS_sharpe"]
            if largest in adj:
                assert largest in sets["IS_volume"], "IS_volume must start with the largest ETF"
            rows.append({"graph": f"{gdir.name}/{adj_path.stem}", "nodes": n, "edges": G.number_of_edges(),
                         "VC_lower_bound": lower,
                         "VC_min_deg_is_complement_of_IS_min_deg": sets["VC_min_degree"] == set(adj) - sets["IS_min_degree"],
                         "best_VC": min((k for k in sets if k.startswith("VC_")), key=lambda k: len(sets[k])),
                         "best_VC_size": min(len(s) for k, s in sets.items() if k.startswith("VC_"))})
    return pd.DataFrame(rows)


def check_weights(results_root):
    w = pd.concat(pd.read_csv(p) for p in Path(results_root).rglob("weights.csv")).drop_duplicates("node")
    ok = w[w["has_data"]]
    print(f"\n[weights] {len(w):,} distinct ETFs; {len(ok):,} with 24+ months; "
          f"months: median {w['months'].median():.0f}, max {w['months'].max()}")
    print(w["data_flag"].str.replace(r"\d+ < ", "n < ", regex=True).value_counts().to_string())
    q = ok["sharpe_raw"].quantile([0, 0.01, 0.25, 0.5, 0.75, 0.99, 1]).round(2)
    print("sharpe_raw quantiles:", q.to_dict())
    print("highest sharpe_raw:\n", ok.nlargest(8, "sharpe_raw")[["node", "name", "sharpe_raw"]].to_string(index=False))
    print("lowest sharpe_raw:\n", ok.nsmallest(5, "sharpe_raw")[["node", "name", "sharpe_raw"]].to_string(index=False))
    cc = pd.concat(pd.read_csv(p) for p in Path(results_root).rglob("class_choice.csv")).drop_duplicates("node")
    print("\n[share classes] reasons:", cc["reason"].str.replace(r"\(ticker .*\)", "", regex=True).value_counts().to_dict())
    multi = cc[cc["n_classes"] > 1]
    print(f"funds with several classes: {len(multi):,}; ETF class identified for "
          f"{multi['reason'].str.startswith('ETF').sum():,} of them")
    return w


def check_returns_vs_prices(results_root, prices_csv, nport_dir):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from common import nport_weights as nw
    returns, _ = nw.load_nport_history(nport_dir)
    cc = pd.concat(pd.read_csv(p) for p in Path(results_root).rglob("class_choice.csv")).drop_duplicates("node")
    px = pd.read_csv(prices_csv, index_col=0, parse_dates=True)
    monthly = px.resample("ME").last().pct_change(fill_method=None).iloc[1:]   # month-end to month-end
    monthly.index = monthly.index.to_period("M")
    rows = []
    for r in cc.itertuples(index=False):
        if r.node not in monthly.columns:
            continue
        nport = returns[(returns["SERIES_ID"] == r.series_id) & (returns["CLASS_ID"] == r.class_id)].set_index("MONTH")["RET"]
        both = pd.concat([nport.rename("nport"), monthly[r.node].rename("yahoo")], axis=1, join="inner").dropna()
        both = both[both.index < pd.Period("2026-03", "M")]   # Yahoo window ends 2026-03-30 (partial month)
        if len(both) >= 6:
            rows.append({"node": r.node, "months": len(both), "corr": both["nport"].corr(both["yahoo"]),
                         "mean_abs_diff": (both["nport"] - both["yahoo"]).abs().mean()})
    d = pd.DataFrame(rows)
    print(f"\n[N-PORT vs Yahoo monthly returns] {len(d):,} ETFs with >= 6 overlapping months")
    print(f"correlation: median {d['corr'].median():.4f}; share with corr > 0.95: {(d['corr'] > 0.95).mean():.1%}")
    print(f"mean |difference| per month: median {d['mean_abs_diff'].median() * 100:.3f} pct-points")
    print("worst agreement:\n", d.nsmallest(6, "corr").round(4).to_string(index=False))
    return d


def check_exact_small(graph_dirs, results_root, max_nodes=20):
    """Brute force: largest independent set, its max Sharpe weight, smallest vertex cover (= n - largest IS)."""
    import itertools
    rows = []
    for gdir in graph_dirs:
        for adj_path in sorted((Path(gdir) / "adjacency_lists").glob("*.json")):
            adj = load_adj(adj_path)
            if len(adj) > max_nodes:
                continue
            res = Path(results_root) / Path(gdir).name / adj_path.stem
            w = pd.read_csv(res / "weights.csv").set_index("node")["weight"].to_dict()
            sets = {p.stem: set(json.loads(p.read_text())["etfs"]) for p in res.glob("*.json")}
            best_size, best_w = 0, 0.0
            for r in range(len(adj) + 1):
                for combo in itertools.combinations(adj, r):
                    c = set(combo)
                    if all(not (adj[v] & c) for v in c):
                        best_size, best_w = max(best_size, r), max(best_w, sum(w[v] for v in c))
            rows.append({"graph": f"{Path(gdir).name}/{adj_path.stem}", "max_IS": best_size,
                         **{k: len(sets[k]) for k in ["IS_min_degree", "IS_max_degree", "IS_volume", "IS_sharpe"]},
                         "max_IS_weight": round(best_w, 3),
                         "IS_sharpe_weight": round(sum(w[v] for v in sets["IS_sharpe"]), 3),
                         "min_VC": len(adj) - best_size,
                         "best_greedy_VC": min(len(v) for k, v in sets.items() if k.startswith("VC_"))})
    if rows:
        print("\n[exact optimum on small graphs]")
        print(pd.DataFrame(rows).to_string(index=False))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--graphs", nargs="+", required=True, help="graph output folders (with nodes.csv, adjacency_lists/)")
    p.add_argument("--results", required=True)
    p.add_argument("--prices", help="wide price CSV for the N-PORT vs Yahoo check")
    p.add_argument("--nport", default="data/nport_history")
    args = p.parse_args()
    sets = check_sets(args.graphs, args.results)
    print("[sets] all saved sets re-validated against their adjacency lists (own checks + networkx): OK")
    print(sets.to_string(index=False))
    check_weights(args.results)
    check_exact_small(args.graphs, args.results)
    if args.prices:
        check_returns_vs_prices(args.results, args.prices, args.nport)


if __name__ == "__main__":
    main()
