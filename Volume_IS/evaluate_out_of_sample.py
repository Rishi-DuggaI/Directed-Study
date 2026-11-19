"""
Out-of-sample check: did the ETFs selected with 2019-2022 data hold up from 2023 to 2026?

    python evaluate_out_of_sample.py

The steps run in this order, so later prices cannot influence the selection:
  1. Read the saved historical chromosomes and check that bit i maps to canonical_order[i].
  2. Union: every ETF marked 1 in at least one chromosome, with the number of chromosomes that selected it.
  3. Freeze: write that list to out_of_sample/historical_selection.csv. Evaluation prices are not read yet.
  4. Read the prices after the cutoff and report each ETF's cumulative return and data status.
  5. Compare an equal-weight buy-and-hold portfolio of the list with the benchmark (VTI) and with the
     ETFs that were not selected, all over the same dates.

Cutoff 2022-12-30 = last trading day in data/etf_prices_2019_2022.csv. Evaluation returns start with the
move from the 2022-12-30 close to the 2023-01-03 close, so no daily return is in both periods.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import pandas as pd

import ga   # reuse: selected_etfs (bits -> ETFs), load_prices (ticker -> ETF ID), portfolio_metrics

ROOT = Path(__file__).resolve().parent
DEFAULT_CHROMOSOMES = [ROOT / "chromosomes" / "aum" / "overlap_t0p3_k2_seed42.json"]
NODES_CSV = ROOT / "output_all" / "nodes.csv"
HISTORICAL_PRICES = ROOT / "data" / "etf_prices_2019_2022.csv"
EVALUATION_PRICES = ROOT / "data" / "etf_prices_2022_2026.csv"
CUTOFF = "2022-12-30"
BENCHMARK = "VTI"
OUT_DIR = ROOT / "out_of_sample"
PRICE_MISMATCH = 0.05   # flag an ETF if its cutoff-day price differs by more than 5% between the two price files
MAX_DAILY_MOVE = 1.0    # flag an ETF if one daily return is above +100% (a sign of an unadjusted split)


# ---------------------------------------------------------------- 1. chromosomes and the bit -> ETF mapping

def read_chromosome_file(path):
    """Load one chromosomes.py output file and check every chromosome against its canonical_order."""
    data = json.loads(Path(path).read_text())
    check_chromosome_mapping(data, path)
    return data


def check_chromosome_mapping(data, path):
    """Bit i must mean canonical_order[i]: same length, only 0/1, and decoding gives the saved ETF list."""
    universe = data["canonical_order"]
    assert universe == sorted(set(universe)), f"{path}: canonical_order is not sorted and unique"
    for i, chromosome in enumerate(data["chromosomes"]):
        bits = chromosome["bits"]
        assert len(bits) == len(universe), f"{path} chromosome {i}: {len(bits)} bits, {len(universe)} ETFs"
        assert set(bits) <= {"0", "1"}, f"{path} chromosome {i}: bits must be 0/1"
        decoded = ga.selected_etfs(bits, universe)
        assert decoded == sorted(chromosome["etfs"]), f"{path} chromosome {i}: bits do not match its ETF list"
        assert len(decoded) == chromosome["num_selected"], f"{path} chromosome {i}: wrong num_selected"


def mapping_example(data, positions=8):
    """First few bit positions of chromosome 0, as text, to show the mapping."""
    bits, universe = data["chromosomes"][0]["bits"], data["canonical_order"]
    return ", ".join(f"bit {i}={bits[i]} -> {universe[i]}" for i in range(positions))


# ---------------------------------------------------------------- 2. union of selected ETFs

def count_selections(chromosome_files):
    """Counter {ETF ID: number of chromosomes with a 1 for it}, the number of chromosomes read, and the set of
    all ETFs in their universes. Each file is decoded with its own canonical_order, so files from graphs with
    different universes (1,240 vs 962 ETFs) can be combined."""
    counts, num_chromosomes, universe = Counter(), 0, set()
    for path in chromosome_files:
        data = read_chromosome_file(path)
        universe |= set(data["canonical_order"])
        for chromosome in data["chromosomes"]:
            counts.update(ga.selected_etfs(chromosome["bits"], data["canonical_order"]))
            num_chromosomes += 1
    return counts, num_chromosomes, universe


# ---------------------------------------------------------------- 3. historical table, frozen

def price_return(series):
    """(first date, last date, number of prices, cumulative return) of one price series; None if no prices."""
    prices = series.dropna()
    if prices.empty:
        return None
    return prices.index[0].date(), prices.index[-1].date(), len(prices), prices.iloc[-1] / prices.iloc[0] - 1


def build_historical_selection(counts, num_chromosomes, nodes, hist_prices):
    """One row per selected ETF. The AUM column is the 2019 selection score used by --rank aum; the return
    columns are the ETF's 2019-10-01 to 2022-12-30 total return, which the saved chromosomes did not use."""
    rows = []
    for etf in sorted(counts):
        node = nodes.loc[etf]
        hist = price_return(hist_prices[etf]) if etf in hist_prices.columns else None
        rows.append({
            "etf_id": etf,
            "ticker": node["ticker"],
            "series_id": node["series_id"],
            "fund_name": node["name"],
            "holdings_report_date": node["report_date"],
            "chromosomes_selecting": counts[etf],
            "chromosomes_total": num_chromosomes,
            "score_aum_usd_2019": node["net_assets"],
            "hist_return_first_date": hist[0] if hist else None,
            "hist_return_last_date": hist[1] if hist else None,
            "hist_cumulative_return": hist[3] if hist else None,
        })
    return pd.DataFrame(rows)


def freeze_selection(selection, path):
    """Write the selection. If a frozen file already exists it must list the same ETFs and counts, so a rerun
    cannot silently change the historical selection."""
    if path.exists():
        saved = pd.read_csv(path, dtype={"etf_id": str})
        same = (saved["etf_id"].tolist() == selection["etf_id"].tolist()
                and saved["chromosomes_selecting"].tolist() == selection["chromosomes_selecting"].tolist())
        if not same:
            raise SystemExit(f"{path} already exists with a different selection. Delete it or use --out-dir.")
    selection.to_csv(path, index=False)


# ---------------------------------------------------------------- 4. each ETF after the cutoff

def data_status(etf, ticker, window):
    """full / partial_ended_early / partial_started_late / no_data / no_ticker for one ETF over the window."""
    if pd.isna(ticker):
        return "no_ticker"
    if etf not in window.columns or window[etf].notna().sum() == 0:
        return "no_data"
    prices = window[etf].dropna()
    starts_at_cutoff = prices.index[0] == window.index[0]
    ends_at_final_date = prices.index[-1] == window.index[-1]
    if starts_at_cutoff and ends_at_final_date:
        return "full"
    if starts_at_cutoff:
        return "partial_ended_early"
    return "partial_started_late"


def match_note(etf, status, hist_prices, window):
    """Plain-language warning about the ticker match or the price data, or '' when nothing looks wrong."""
    if status == "no_ticker":
        return "no ticker in the SEC ticker file (fund likely closed or merged); listed by SEC series ID"
    if status == "no_data":
        return "ticker has no Yahoo prices after the cutoff (or before it): likely closed, liquidated or matured"
    if status == "partial_started_late":
        first = window[etf].first_valid_index().date()
        return (f"UNCERTAIN MATCH: no price at the cutoff; the ticker first trades on {first}. Likely a mutual fund "
                f"that later converted to an ETF, or a reused ticker. Not in the portfolio")
    hist_price, later_price = hist_prices[etf].iloc[-1], window[etf].iloc[0]
    if pd.notna(hist_price) and abs(later_price / hist_price - 1) > PRICE_MISMATCH:
        return (f"CHECK: cutoff-day price is {hist_price:.2f} in the 2019-2022 file but {later_price:.2f} in the "
                f"2022-2026 file, probably a split between the two downloads (each file is adjusted consistently)")
    biggest_move = window[etf].pct_change(fill_method=None).abs().max()
    if biggest_move > MAX_DAILY_MOVE:
        return f"CHECK: one daily move of {biggest_move:.0%}; possibly an unadjusted split"
    return ""


def evaluate_each_etf(selection, window, hist_prices, benchmark):
    """Selection table plus out-of-sample columns. Every selected ETF stays in the output."""
    rows = []
    for _, etf in selection.iterrows():
        etf_id = etf["etf_id"]
        status = data_status(etf_id, etf["ticker"], window)
        later = price_return(window[etf_id]) if status not in ("no_ticker", "no_data") else None
        bench = price_return(window[benchmark].loc[pd.Timestamp(later[0]):pd.Timestamp(later[1])]) if later else None
        rows.append({
            "etf_id": etf_id,
            "ticker": etf["ticker"],
            "fund_name": etf["fund_name"],
            "chromosomes_selecting": etf["chromosomes_selecting"],
            "data_status": status,
            "eval_first_date": later[0] if later else None,
            "eval_last_date": later[1] if later else None,
            "eval_trading_days": later[2] if later else 0,
            "eval_cumulative_return": later[3] if later else None,
            "benchmark_return_same_dates": bench[3] if bench else None,
            "excess_vs_benchmark": later[3] - bench[3] if later else None,
            "in_portfolio": status in ("full", "partial_ended_early"),
            "match_note": match_note(etf_id, status, hist_prices, window),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 5. portfolios

def buy_and_hold_value(window, etf_ids):
    """Value of $1 split equally across etf_ids at the cutoff close, never rebalanced. An ETF whose prices stop
    early is held at its last price, as cash at 0% (the same rule as buy_and_hold in all_ones.py)."""
    prices = window[list(etf_ids)]
    assert prices.iloc[0].notna().all(), "every ETF in a buy-and-hold portfolio needs a price at the cutoff"
    return (prices / prices.iloc[0]).ffill().mean(axis=1)


def summarize_portfolio(name, description, value, num_etfs, num_excluded, benchmark_cumulative=None):
    """One row of evaluation_summary.csv. ann_volatility, sharpe_rf0 and max_drawdown come from ga.py."""
    metrics = ga.portfolio_metrics(value.pct_change().iloc[1:])
    cumulative = value.iloc[-1] / value.iloc[0] - 1
    years = (value.index[-1] - value.index[0]).days / 365.25
    return {
        "portfolio": name,
        "description": description,
        "start_date": value.index[0].date(),
        "end_date": value.index[-1].date(),
        "etfs_included": num_etfs,
        "etfs_excluded_no_price_at_cutoff": num_excluded,
        "cumulative_return": cumulative,
        "annualized_return": (1 + cumulative) ** (1 / years) - 1,
        "ann_volatility": metrics["ann_volatility"],
        "sharpe_rf0": metrics["sharpe"],
        "max_drawdown": metrics["max_drawdown"],
        "cumulative_minus_benchmark": None if benchmark_cumulative is None else cumulative - benchmark_cumulative,
    }


def portfolio_summary(per_etf, window, universe, benchmark):
    """Selected list (all priced at cutoff, and full-coverage only), benchmark, and not-selected ETFs."""
    in_portfolio = per_etf.loc[per_etf["in_portfolio"], "etf_id"].tolist()
    full = per_etf.loc[per_etf["data_status"] == "full", "etf_id"].tolist()
    selected = set(per_etf["etf_id"])
    others = sorted(e for e in universe - selected if e in window.columns and pd.notna(window[e].iloc[0]))
    others_missing = len(universe - selected) - len(others)

    bench_value = window[benchmark] / window[benchmark].iloc[0]
    bench_cumulative = bench_value.iloc[-1] - 1
    return pd.DataFrame([
        summarize_portfolio("selected_priced_at_cutoff",
                            "Selected ETFs with a price at the cutoff; ones that stop trading are held as cash",
                            buy_and_hold_value(window, in_portfolio), len(in_portfolio),
                            len(per_etf) - len(in_portfolio), bench_cumulative),
        summarize_portfolio("selected_full_coverage_only",
                            "Subset: selected ETFs priced on every endpoint (cutoff and final date)",
                            buy_and_hold_value(window, full), len(full), len(per_etf) - len(full), bench_cumulative),
        summarize_portfolio(f"benchmark_{benchmark}",
                            f"{benchmark}: Vanguard Total Stock Market ETF, whole US stock market",
                            bench_value, 1, 0),
        summarize_portfolio("not_selected_priced_at_cutoff",
                            "ETFs in the same 2019 universe that no chromosome selected, same rules",
                            buy_and_hold_value(window, others), len(others), others_missing, bench_cumulative),
    ])


# ---------------------------------------------------------------- main

def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def short_path(path):
    """Path relative to Volume_IS/ when possible, so run_info.json is the same on every computer."""
    path = Path(path).resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def load_price_window(prices_csv, start=None, end=None):
    """Prices with one column per ETF ID (ga.load_prices maps tickers through nodes.csv), cut to [start, end]."""
    prices = ga.load_prices(prices_csv=Path(prices_csv), nodes_csv=NODES_CSV)
    return prices.loc[start:end]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--chromosomes", nargs="+", default=[str(f) for f in DEFAULT_CHROMOSOMES],
                   help="historical chromosome files from chromosomes.py (default: the file used across the repo)")
    p.add_argument("--historical-prices", default=str(HISTORICAL_PRICES))
    p.add_argument("--evaluation-prices", default=str(EVALUATION_PRICES))
    p.add_argument("--cutoff", default=CUTOFF, help="last day of the historical period (base price for evaluation)")
    p.add_argument("--benchmark", default=BENCHMARK)
    p.add_argument("--out-dir", default=str(OUT_DIR))
    args = p.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cutoff = pd.Timestamp(args.cutoff)

    # 1-2. chromosomes -> union
    counts, num_chromosomes, universe = count_selections(args.chromosomes)
    first_file = read_chromosome_file(args.chromosomes[0])
    print(f"{num_chromosomes} chromosomes from {len(args.chromosomes)} file(s); bit-to-ETF mapping checked")
    print(f"  e.g. {mapping_example(first_file)}")

    # 3. historical table, frozen before any later price is read
    nodes = pd.read_csv(NODES_CSV, dtype={"node_id": str, "ticker": str}).set_index("node_id")
    hist_prices = load_price_window(args.historical_prices, end=cutoff)
    assert hist_prices.index.max() == cutoff, f"historical prices end {hist_prices.index.max().date()}, not at the cutoff"
    selection = build_historical_selection(counts, num_chromosomes, nodes, hist_prices)
    assert selection["etf_id"].is_unique and selection["ticker"].dropna().is_unique, "duplicate ETF in the union"
    freeze_selection(selection, out_dir / "historical_selection.csv")
    print(f"Union: {len(selection)} unique ETFs; frozen to {out_dir / 'historical_selection.csv'}")

    # 4. later prices: the cutoff row is only the base price, every return interval ends after the cutoff
    later = load_price_window(args.evaluation_prices, start=cutoff)
    assert later.index[0] == cutoff, f"evaluation prices must include the cutoff day {cutoff.date()} as base price"
    final_date = later[args.benchmark].dropna().index.max()
    window = later.loc[:final_date]
    per_etf = evaluate_each_etf(selection, window, hist_prices, args.benchmark)
    assert len(per_etf) == len(selection), "an ETF was dropped from the evaluation table"
    per_etf.to_csv(out_dir / "evaluation_by_etf.csv", index=False)

    # 5. portfolios over the same dates
    summary = portfolio_summary(per_etf, window, universe, args.benchmark)
    summary.to_csv(out_dir / "evaluation_summary.csv", index=False)

    status_counts = per_etf["data_status"].value_counts().to_dict()
    run_info = {
        "chromosome_files": [short_path(f) for f in args.chromosomes],
        "historical_prices": short_path(args.historical_prices),
        "evaluation_prices": short_path(args.evaluation_prices),
        "benchmark": args.benchmark,
        "cutoff": str(cutoff.date()),
        "first_evaluation_return": f"{window.index[0].date()} close -> {window.index[1].date()} close",
        "final_data_date": str(final_date.date()),
        "return_measure": "Yahoo Finance adjusted close (auto_adjust=True: split- and dividend-adjusted)",
        "num_chromosomes": num_chromosomes,
        "num_selected_etfs": len(selection),
        "data_status_counts": status_counts,
        "input_sha256": {short_path(f): file_sha256(f) for f in
                         [*args.chromosomes, NODES_CSV, args.historical_prices, args.evaluation_prices]},
    }
    (out_dir / "run_info.json").write_text(json.dumps(run_info, indent=1))

    print(f"Evaluation: {window.index[0].date()} (base) to {final_date.date()}, {len(window) - 1} daily returns")
    print(f"  data status: {status_counts}")
    print(f"  flagged matches: {(per_etf['match_note'].str.startswith(('UNCERTAIN', 'CHECK'))).sum()}")
    print(summary[["portfolio", "etfs_included", "cumulative_return", "annualized_return", "max_drawdown"]]
          .to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"Wrote {out_dir}/: historical_selection.csv, evaluation_by_etf.csv, evaluation_summary.csv, run_info.json")


if __name__ == "__main__":
    main()
