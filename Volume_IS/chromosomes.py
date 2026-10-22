"""
Window-based randomized greedy Independent Sets, written out as binary chromosomes.

    python chromosomes.py output_all/adjacency_lists/overlap_t0p3.json --rank aum --k 2 --n 10 --seed 42

Algorithm (one chromosome):
  1. rank the still-eligible ETFs with --rank (ties by ETF ID)
  2. window = the top k of that ranking (fewer if fewer remain)
  3. pick one ETF from the window uniformly at random, add it to the basket,
     and make it and all its neighbors ineligible
  4. repeat 1-3 until nothing is eligible
Repeated until --n unique baskets are found or --max-attempts runs are used up.

Rankings (k=1 is deterministic and gives the matching IS_* basket of ../nport_graphs):
  aum         largest AUM (N-PORT net assets, nodes.csv) first                      = IS_volume
  min_degree  fewest neighbors among the still-eligible ETFs first                  = IS_min_degree
  max_degree  most neighbors among the still-eligible ETFs first                    = IS_max_degree
  sharpe      highest GWMIN score w / (current degree + 1) first, w = scaled Sharpe = IS_sharpe
Degrees are recomputed after every pick. Sharpe = sqrt(252) * mean / std of daily returns from
data/etf_prices_all.csv (Oct 2018 - Sep 2019), min-max scaled into [0.01, 1]; ETFs with fewer than
--min-days returns (or no prices) get 0.01, as in the 2026 run.

Chromosome i has bit j = 1 if canonical_order[j] is in basket i. canonical_order = all graph ETF IDs sorted
alphabetically (isolated ETFs included), the same for every chromosome.
"""

import argparse
import copy
import heapq
import json
import math
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "nport_graphs"))   # reuse graph loading and weight scaling from the main project

from common import graph_io                  # noqa: E402
from common.graph_ops import delete_nodes    # noqa: E402
from common.nport_weights import scale_weights   # noqa: E402

DESCRIPTIONS = {
    "aum": "Window over ETFs ranked by AUM (N-PORT net assets), largest first.",
    "min_degree": "Window over ETFs ranked by current degree (number of still-eligible similar ETFs), fewest first.",
    "max_degree": "Window over ETFs ranked by current degree (number of still-eligible similar ETFs), most first.",
    "sharpe": "Window over ETFs ranked by GWMIN score: scaled Sharpe ratio / (current degree + 1), highest first. "
              "Sharpe from daily Yahoo prices, Oct 2018 - Sep 2019.",
}


# ---------------------------------------------------------------- inputs

def load_aum(nodes_csv, graph_nodes):
    """{etf: net assets in USD} from nodes.csv. Stops with a clear message if any ETF has no usable AUM."""
    info = graph_io.load_node_info(nodes_csv, graph_nodes)
    aum = {n: float(a) for n, a in zip(info["node_id"], info["net_assets"]) if pd.notna(a) and a > 0}
    missing = sorted(set(graph_nodes) - set(aum))
    if missing:
        raise SystemExit(f"AUM (net_assets) is unavailable for {len(missing)} of {len(graph_nodes)} ETFs "
                         f"in {nodes_csv}, e.g. {missing[:10]}")
    return aum


def daily_sharpe(prices, min_days):
    """{ticker: sqrt(252) * mean / std of daily returns}, None if fewer than min_days returns or zero std."""
    out = {}
    for t, rets in prices.pct_change(fill_method=None).items():
        rets = rets.dropna()
        std = rets.std()
        out[t] = math.sqrt(252) * rets.mean() / std if len(rets) >= min_days and std > 0 else None
    return out


def load_sharpe_weights(nodes_csv, graph_nodes, prices_csv, min_days):
    """{etf: weight in [0.01, 1]} for the graph's ETFs, plus the raw Sharpe per ETF (None = insufficient data)."""
    info = graph_io.load_node_info(nodes_csv, graph_nodes)
    prices = pd.read_csv(prices_csv, index_col=0, parse_dates=True)
    prices.columns = [c.upper() for c in prices.columns]
    by_ticker = daily_sharpe(prices, min_days)
    raw = {n: by_ticker.get(str(t).upper()) if pd.notna(t) else None for n, t in zip(info["node_id"], info["ticker"])}
    return scale_weights(raw), raw


def rank_key(rank, aum=None, w=None):
    """key(g, v) for the current graph g: smaller key = ranked higher. Same tie-breaks as IS/independent_set.py."""
    if rank == "aum":
        return lambda g, v: (-aum[v], v)
    if rank == "min_degree":
        return lambda g, v: (len(g[v]), v)
    if rank == "max_degree":
        return lambda g, v: (-len(g[v]), v)
    if rank == "sharpe":
        return lambda g, v: (-w[v] / (len(g[v]) + 1), -w[v], v)
    raise ValueError(rank)


# ---------------------------------------------------------------- algorithm

def window_random_independent_set(adj, key, k, rng):
    """One basket. g holds only the still-eligible ETFs, so len(g[v]) is v's current degree.
    Repeatedly pick uniformly from the k best-ranked ETFs in g, then delete the pick and its neighbors."""
    g = copy.deepcopy(adj)
    basket = set()
    while g:
        window = heapq.nsmallest(k, g, key=lambda v: key(g, v))
        pick = rng.choice(window)
        basket.add(pick)
        delete_nodes(g, {pick} | g[pick])
    return basket


def generate(adj, key, k, n, seed, max_attempts):
    """Up to n unique baskets (deduplicated by membership), in the order they were found."""
    rng = random.Random(seed)
    seen, baskets, attempts = set(), [], 0
    while len(baskets) < n and attempts < max_attempts:
        attempts += 1
        basket = frozenset(window_random_independent_set(adj, key, k, rng))
        if basket not in seen:
            seen.add(basket)
            baskets.append(basket)
        if k == 1:                               # deterministic: every further attempt gives the same basket
            break
    return baskets, attempts


# ---------------------------------------------------------------- encoding and checks

def encode(basket, canonical):
    return "".join("1" if v in basket else "0" for v in canonical)


def decode(bits, canonical):
    return {v for v, b in zip(canonical, bits) if b == "1"}


def verify(adj, canonical, chromosomes):
    """No chromosome selects two adjacent ETFs, and each bit string matches its ETF list."""
    for i, c in enumerate(chromosomes):
        etfs = set(c["etfs"])
        assert c["num_selected"] == len(etfs), f"chromosome {i}: wrong count"
        assert len(c["bits"]) == len(canonical), f"chromosome {i}: wrong length"
        assert decode(c["bits"], canonical) == etfs, f"chromosome {i}: bits do not match its ETF list"
        bad = [(v, u) for v in etfs for u in adj[v] & etfs]
        assert not bad, f"chromosome {i}: adjacent ETFs selected together, e.g. {bad[0]}"


# ---------------------------------------------------------------- main

def graph_threshold(graph_path):
    """Metric and threshold of an existing graph, from graph_summary.csv next to adjacency_lists/."""
    summary = Path(graph_path).parent.parent / "graph_summary.csv"
    if summary.exists():
        row = pd.read_csv(summary).set_index("graph").loc[Path(graph_path).stem]
        return row["metric"], float(row["threshold"])
    return None, None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("graph", help="adjacency-list .json from nport_to_graphs.py")
    p.add_argument("--rank", choices=list(DESCRIPTIONS), default="aum", help="how the window's ETFs are ranked")
    p.add_argument("--nodes", help="nodes.csv with net_assets and tickers (default: found next to the graph)")
    p.add_argument("--prices", default=str(ROOT / "data" / "etf_prices_all.csv"), help="daily prices for --rank sharpe")
    p.add_argument("--min-days", type=int, default=200, help="--rank sharpe: fewer daily returns -> weight 0.01")
    p.add_argument("--k", type=int, choices=[1, 2, 3], default=2, help="window size")
    p.add_argument("--n", type=int, default=10, help="number of unique chromosomes wanted")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--max-attempts", type=int, help="runs before giving up (default: 20 x --n)")
    p.add_argument("--out", help="output .json (default: chromosomes/<rank>/<graph>_k<k>_seed<seed>.json)")
    args = p.parse_args()

    adj = graph_io.load_graph(args.graph)
    nodes_csv = args.nodes or graph_io.find_nodes_csv(args.graph)
    aum = w = None
    if args.rank == "aum":
        aum = load_aum(nodes_csv, set(adj))
    if args.rank == "sharpe":
        w, raw = load_sharpe_weights(nodes_csv, set(adj), args.prices, args.min_days)
        no_data = sum(v is None for v in raw.values())
        if no_data:
            print(f"  {no_data} of {len(adj)} ETFs have no Sharpe ratio (no prices or < {args.min_days} days): weight 0.01")
    key = rank_key(args.rank, aum, w)
    canonical = sorted(adj)
    max_attempts = args.max_attempts or 20 * args.n

    baskets, attempts = generate(adj, key, args.k, args.n, args.seed, max_attempts)
    chromosomes = [{"num_selected": len(b), "etfs": sorted(b), "bits": encode(b, canonical)} for b in baskets]
    verify(adj, canonical, chromosomes)

    message = None
    if len(baskets) < args.n:
        why = "k=1 is deterministic, so only 1 basket exists" if args.k == 1 else f"attempt limit of {max_attempts} reached"
        message = f"Only {len(baskets)} of {args.n} requested unique chromosomes generated: {why}."

    metric, threshold = graph_threshold(args.graph)
    result = {
        "description": f"{DESCRIPTIONS[args.rank]} Each step picks 1 of the top {args.k} at random, then drops it "
                       f"and its neighbors in the {Path(args.graph).stem} graph.",
        "total_etfs_in_graph": len(adj),
        "etfs_picked_per_chromosome": [c["num_selected"] for c in chromosomes],
        "graph": Path(args.graph).stem, "metric": metric, "threshold": threshold,
        "rank": args.rank, "window_size_k": args.k, "seed": args.seed,
        "requested": args.n, "generated": len(baskets), "attempts": attempts, "max_attempts": max_attempts,
        "message": message,
        "canonical_order": canonical,
        "chromosomes": chromosomes,
    }
    stem = Path(args.graph).stem
    out = Path(args.out or ROOT / "chromosomes" / args.rank / f"{stem}_k{args.k}_seed{args.seed}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1))

    print(f"{stem} ({metric} > {threshold}): {len(adj):,} ETFs, rank={args.rank}, k={args.k}, seed={args.seed}")
    for i, c in enumerate(chromosomes):
        print(f"  chromosome {i}: {c['num_selected']} ETFs selected, e.g. {', '.join(c['etfs'][:8])} ...")
    print(f"  {len(baskets)} unique chromosomes in {attempts} attempts; checks passed (no adjacent pair, bits match ETFs)")
    if message:
        print(f"  NOTE: {message}")
    print(f"  wrote {out}")


if __name__ == "__main__":
    main()
