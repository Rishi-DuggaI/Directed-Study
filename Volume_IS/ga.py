"""
Genetic-algorithm operators on the 0/1 chromosomes written by chromosomes.py.

    import ga, json
    f = json.load(open("chromosomes/aum/overlap_t0p3_k2_seed42.json"))
    universe, bits = f["canonical_order"], f["chromosomes"][0]["bits"]
    ga.fitness(bits, universe, "2019-01-01", "2019-09-30")
    ga.mutate(bits, num_flips=5, rng=random.Random(0))
    ga.crossover(bits, f["chromosomes"][1]["bits"], num_slices=4, rng=random.Random(0))

A chromosome is a string of "0"/"1", one character per ETF of etf_universe (the file's canonical_order).
mutate and crossover never change the length, so bit j always refers to etf_universe[j].

Fitness (metrics and weights still to be finalized, so both are parameters):
  portfolio = equal weight over the selected ETFs that have prices, rebalanced daily
              (on a day where some of them have no price, the average is over the others)
  metrics   = ann_return     252 * mean daily return
              ann_volatility sqrt(252) * std of daily returns
              sharpe         ann_return / ann_volatility (0% risk-free rate, as in chromosomes.py)
              max_drawdown   largest peak-to-trough fall of the cumulative value, as a negative number
  fitness   = sum of weight * metric over `weights` (default: Sharpe only); higher is better.
              Give ann_volatility a negative weight to penalize risk.
Selected ETFs without prices (no ticker, or no Yahoo data in the window) are left out of the portfolio and
counted in fitness_report()["etfs_without_prices"]. If none of the selected ETFs have prices, fitness = -inf.
"""

import math
import random
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
PRICES_CSV = ROOT / "data" / "etf_prices_all.csv"
NODES_CSV = ROOT / "output_all" / "nodes.csv"

DEFAULT_WEIGHTS = {"sharpe": 1.0}
METRICS = ("ann_return", "ann_volatility", "sharpe", "max_drawdown")


# ---------------------------------------------------------------- inputs

@lru_cache(maxsize=None)
def load_prices(prices_csv=PRICES_CSV, nodes_csv=NODES_CSV):
    """Daily prices with one column per ETF node_id (nodes.csv maps node_id -> ticker; series-ID nodes
    without a ticker get no column). Cached, since the GA calls fitness many times."""
    prices = pd.read_csv(prices_csv, index_col=0, parse_dates=True)
    prices.columns = [c.upper() for c in prices.columns]
    nodes = pd.read_csv(nodes_csv, dtype={"node_id": str, "ticker": str}).dropna(subset=["ticker"])
    node_of = {t.upper(): n for n, t in zip(nodes["node_id"], nodes["ticker"])}
    return prices[[t for t in prices.columns if t in node_of]].rename(columns=node_of)


def _check_bits(bits, name="bit_string"):
    if not isinstance(bits, str) or set(bits) - {"0", "1"}:
        raise ValueError(f"{name} must be a string of 0s and 1s")


# ---------------------------------------------------------------- fitness

def selected_etfs(bit_string, etf_universe):
    """ETFs whose bit is 1, in universe order."""
    _check_bits(bit_string)
    if len(bit_string) != len(etf_universe):
        raise ValueError(f"bit_string has {len(bit_string)} bits but etf_universe has {len(etf_universe)} ETFs")
    return [v for v, b in zip(etf_universe, bit_string) if b == "1"]


def portfolio_metrics(daily_returns):
    """METRICS of one daily return series."""
    r = daily_returns.dropna()
    ann_return = 252 * r.mean()
    ann_vol = math.sqrt(252) * r.std()
    value = pd.concat([pd.Series([1.0]), (1 + r).cumprod()])   # start at 1 so a first-day loss counts
    return {"ann_return": ann_return,
            "ann_volatility": ann_vol,
            "sharpe": ann_return / ann_vol if ann_vol > 0 else 0.0,
            "max_drawdown": (value / value.cummax() - 1).min()}


def fitness_report(bit_string, etf_universe, start_date, end_date, weights=None, prices=None):
    """Fitness plus everything it was computed from. prices: DataFrame with node_id columns
    (default: load_prices()), so later price files can be swapped in for out-of-sample tests."""
    weights = DEFAULT_WEIGHTS if weights is None else weights
    unknown = set(weights) - set(METRICS)
    if unknown:
        raise ValueError(f"unknown fitness metrics {sorted(unknown)}; choose from {METRICS}")
    prices = load_prices() if prices is None else prices
    etfs = selected_etfs(bit_string, etf_universe)

    window = prices.loc[pd.Timestamp(start_date):pd.Timestamp(end_date)]
    priced = [v for v in etfs if v in window.columns and window[v].notna().sum() >= 2]
    report = {"num_selected": len(etfs), "num_priced": len(priced),
              "etfs_without_prices": sorted(set(etfs) - set(priced)),
              "start": str(window.index.min().date()) if len(window) else None,
              "end": str(window.index.max().date()) if len(window) else None}
    if not priced:
        return {**report, "metrics": None, "fitness": float("-inf")}

    port = window[priced].pct_change(fill_method=None).mean(axis=1, skipna=True).iloc[1:]
    metrics = portfolio_metrics(port)
    return {**report, "num_days": int(port.notna().sum()), "metrics": metrics,
            "fitness": sum(w * metrics[m] for m, w in weights.items())}


def fitness(bit_string, etf_universe, start_date, end_date, weights=None, prices=None):
    """Fitness score of the portfolio in bit_string over [start_date, end_date]; higher is better."""
    return fitness_report(bit_string, etf_universe, start_date, end_date, weights, prices)["fitness"]


# ---------------------------------------------------------------- mutation and crossover

def mutate(bit_string, num_flips, rng=random):
    """Copy of bit_string with num_flips distinct, randomly chosen bits flipped."""
    _check_bits(bit_string)
    if not 0 <= num_flips <= len(bit_string):
        raise ValueError(f"num_flips must be between 0 and {len(bit_string)}")
    bits = list(bit_string)
    for i in rng.sample(range(len(bits)), num_flips):
        bits[i] = "1" if bits[i] == "0" else "0"
    return "".join(bits)


def crossover(parent1, parent2, num_slices, rng=random):
    """Two children from num_slices-segment crossover: num_slices - 1 distinct random cut points split both
    parents at the same places; child 1 takes segments 1, 3, 5, ... from parent1 and 2, 4, ... from parent2,
    child 2 the opposite. num_slices=1 returns copies of the parents."""
    _check_bits(parent1, "parent1")
    _check_bits(parent2, "parent2")
    n = len(parent1)
    if len(parent2) != n:
        raise ValueError(f"parents differ in length ({n} vs {len(parent2)})")
    if not 1 <= num_slices <= n:
        raise ValueError(f"num_slices must be between 1 and {n}")
    bounds = [0, *sorted(rng.sample(range(1, n), num_slices - 1)), n]
    child1, child2 = [], []
    for s, (a, b) in enumerate(zip(bounds, bounds[1:])):
        first, second = (parent1, parent2) if s % 2 == 0 else (parent2, parent1)
        child1.append(first[a:b])
        child2.append(second[a:b])
    return "".join(child1), "".join(child2)
