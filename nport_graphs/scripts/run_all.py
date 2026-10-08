"""
Run run.py's pipeline on every adjacency list under output_*/adjacency_lists/ (N-PORT history is loaded once).

    python scripts/run_all.py --nport data/nport_history --out results

Writes results/<output>/<graph>/... for each graph, plus results/all_summary.csv (every set of every graph) and
results/overview.csv (per graph: matched nodes, nodes with data, IS weights, GWMIN bound).
Graphs with more than --list-max nodes print set sizes only; their full ETF lists are in the JSON files.
"""

import argparse
from pathlib import Path

import pandas as pd

import run                                 # also puts the project root on sys.path
from common import nport_weights as nw   # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nport", required=True)
    p.add_argument("--out", default="results")
    p.add_argument("--graphs", nargs="+", help="adjacency-list .json files (default: output_*/adjacency_lists/*.json)")
    p.add_argument("--tickers-json", default=str(run.ROOT / "data" / "company_tickers_mf.json"))
    p.add_argument("--min-months", type=int, default=24)
    p.add_argument("--risk-free", type=float, default=0.0)
    p.add_argument("--volume-key", choices=["net_assets", "asset_count"], default="net_assets")
    p.add_argument("--list-max", type=int, default=150, help="print full ETF lists only for graphs this small")
    args = p.parse_args()

    graphs = [Path(g) for g in args.graphs] if args.graphs else sorted(Path(".").glob("output_*/adjacency_lists/*.json"))
    returns, series = nw.load_nport_history(args.nport)
    etf_classes = nw.load_etf_classes(args.tickers_json)
    summaries, overview = [], []
    for g in graphs:
        n_nodes = len(run.graph_io.load_graph(g))
        out = Path(args.out) / g.parent.parent.name / g.stem
        summary, ov = run.run_graph(g, out, returns, series, etf_classes, None, args.min_months, args.risk_free,
                                    args.volume_key, quiet=n_nodes > args.list_max)
        summary.insert(0, "output", g.parent.parent.name)
        summaries.append(summary)
        overview.append({"output": g.parent.parent.name, **ov})
    pd.concat(summaries).to_csv(Path(args.out) / "all_summary.csv", index=False)
    ov = pd.DataFrame(overview)
    ov.to_csv(Path(args.out) / "overview.csv", index=False)
    print("\n=== overview")
    print(ov.to_string(index=False))


if __name__ == "__main__":
    main()
