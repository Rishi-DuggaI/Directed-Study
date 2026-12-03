"""
Out-of-sample backtest: did the ETF basket chosen with data up to 30 Dec 2022 beat the S&P 500 afterwards?

    python backtest_vs_sp500.py                         # uses the saved price files, writes out_of_sample/backtest/
    python backtest_vs_sp500.py --download-benchmarks   # re-download S&P 500 TR / SPY / T-bill first (changes inputs)

Order of steps (holdout prices are read only after step 3 has written the frozen basket to disk):
  1. Candidates: the 5 chromosomes in the repo's default file (chromosomes/aum/overlap_t0p3_k2_seed42.json).
     Bit i must map to canonical_order[i], which must equal the sorted ETF universe in nodes.csv and the graph.
  2. Selection, training data only: score each chromosome with the repo's GA fitness (ga.fitness: Sharpe of an
     equal-weight, daily-rebalanced portfolio of its priced ETFs, 0% risk-free) on 2019-10-01 .. 2022-12-30.
     Highest score wins; an exact tie goes to the lowest chromosome index.
  3. Freeze: equal initial weights over the selected ETFs priced at the 2022-12-30 close (the cutoff). The
     comparison universe is every ETF of the 1,240-ETF universe priced at that close. Written to universe.csv.
  4. Holdout 2022-12-30 close .. last common date: buy-and-hold, no rebalancing, no trading costs, $10,000 start.
     An ETF that stops trading is held as cash at 0% (same rule as evaluate_out_of_sample.py).
     Benchmarks: S&P 500 Total Return index (^SP500TR), and the equal-weight eligible universe.
  5. Metrics, calendar years, rolling 252-day windows, sensitivity checks, diversification, charts, checks.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import ga
import evaluate_out_of_sample as oos

ROOT = Path(__file__).resolve().parent
CHROMOSOME_FILE = ROOT / "chromosomes" / "aum" / "overlap_t0p3_k2_seed42.json"
GRAPH_ADJACENCY = ROOT / "output_all" / "adjacency_lists" / "overlap_t0p3.json"
NODES_CSV = ROOT / "output_all" / "nodes.csv"
GA_TRIAL_PRICES = ROOT / "data" / "etf_prices_all.csv"
HIST_PRICES = ROOT / "data" / "etf_prices_2019_2022.csv"
EVAL_PRICES = ROOT / "data" / "etf_prices_2022_2026.csv"
BENCH_CSV = ROOT / "data" / "benchmarks_2022_2026.csv"
OUT_DIR = ROOT / "out_of_sample" / "backtest"

TRAIN_START, CUTOFF = "2019-10-01", "2022-12-30"
START_VALUE = 10_000.0
TRADING_DAYS = 252
ROLLING_DAYS = 252
SERIES = {"selected": "Selected basket", "sp500": "S&P 500 (total return)", "universe": "Eligible universe (EW)"}


# ---------------------------------------------------------------- helpers

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rel(path):
    path = Path(path).resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def linked_pairs(etfs, adjacency):
    """Pairs of ETFs in `etfs` that share an edge in the graph (the GA_FINDINGS.md 'linked pairs' metric)."""
    s = set(etfs)
    pairs = {tuple(sorted((a, b))) for a in s for b in adjacency.get(a, []) if b in s}
    with_link = {e for p in pairs for e in p}
    return len(pairs), len(with_link)


def download_benchmarks(start, end_exclusive):
    import yfinance as yf
    raw = yf.download(["^SP500TR", "^GSPC", "SPY", "^IRX"], start=start, end=end_exclusive,
                      auto_adjust=True, progress=False)["Close"]
    out = raw.rename(columns={"^SP500TR": "SP500TR", "^GSPC": "SP500_PRICE", "SPY": "SPY_ADJ",
                              "^IRX": "TBILL_13W_YIELD_PCT"})
    out.index.name = "Date"
    out[["SP500TR", "SP500_PRICE", "SPY_ADJ", "TBILL_13W_YIELD_PCT"]].to_csv(BENCH_CSV)


# ---------------------------------------------------------------- portfolio maths

def buy_and_hold(prices, start_value=START_VALUE):
    """Equal initial weights at the first row, never rebalanced; a series that stops is carried at its last
    price (cash at 0%). Interior gaps are carried forward too, so a missing day never adds a return of its own
    and the next price catches the value up."""
    assert prices.iloc[0].notna().all(), "every holding needs a price on the start date"
    return start_value * (prices / prices.iloc[0]).ffill().mean(axis=1)


def daily_rebalanced(prices, start_value=START_VALUE):
    """Equal weight every day over the holdings that have a return that day (the GA fitness convention)."""
    r = prices.pct_change(fill_method=None).iloc[1:].mean(axis=1, skipna=True)
    return start_value * pd.concat([pd.Series([1.0], index=prices.index[:1]), (1 + r).cumprod()])


def drawdown(value):
    return value / value.cummax() - 1


def full_period_metrics(value, rf_daily):
    """value includes the base date (cutoff close) as its first point."""
    r = value.pct_change().iloc[1:]
    ex = r - rf_daily.loc[r.index]
    dd = drawdown(value)
    trough = dd.idxmin()
    peak = value.loc[:trough].idxmax()
    recovered = value.loc[trough:][value.loc[trough:] >= value.loc[peak]]
    years = (value.index[-1] - value.index[0]).days / 365.25
    cum = value.iloc[-1] / value.iloc[0] - 1
    return {
        "start_value": value.iloc[0], "end_value": value.iloc[-1],
        "cumulative_return": cum,
        "cagr": (1 + cum) ** (1 / years) - 1,
        "mean_daily_return": r.mean(),
        "ann_volatility": r.std(ddof=1) * math.sqrt(TRADING_DAYS),
        "sharpe_tbill": ex.mean() / ex.std(ddof=1) * math.sqrt(TRADING_DAYS),
        "sharpe_rf0": r.mean() / r.std(ddof=1) * math.sqrt(TRADING_DAYS),
        "max_drawdown": dd.min(),
        "mdd_peak_date": peak.date(), "mdd_trough_date": trough.date(),
        "mdd_recovery_date": recovered.index[0].date() if len(recovered) else None,
        "num_daily_returns": len(r), "years": years,
    }


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--download-benchmarks", action="store_true")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()
    out = Path(args.out_dir)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    cutoff = pd.Timestamp(CUTOFF)
    checks = {}

    # ---- 1. candidates and the bit -> ETF mapping
    data = oos.read_chromosome_file(CHROMOSOME_FILE)          # length, 0/1, sorted universe, decode == saved list
    universe = data["canonical_order"]
    nodes = pd.read_csv(NODES_CSV, dtype={"node_id": str, "ticker": str}).set_index("node_id")
    adjacency = json.loads(GRAPH_ADJACENCY.read_text())
    assert universe == sorted(nodes.index), "canonical_order differs from the nodes.csv universe"
    assert set(universe) == set(adjacency), "canonical_order differs from the overlap_t0p3 graph's nodes"
    checks["mapping"] = "bit i = canonical_order[i] = sorted(nodes.csv node_id) = overlap_t0p3 graph nodes; " \
                        "decoded bits equal each chromosome's saved ETF list"

    # ---- 2. training-only selection with the repo's fitness rule
    hist = oos.load_price_window(HIST_PRICES, end=cutoff)
    assert hist.index.max() == cutoff and hist.index.min() == pd.Timestamp(TRAIN_START)
    trial = ga.load_prices(prices_csv=GA_TRIAL_PRICES, nodes_csv=NODES_CSV)
    rows = []
    for i, ch in enumerate(data["chromosomes"]):
        rep = ga.fitness_report(ch["bits"], universe, TRAIN_START, CUTOFF, prices=hist)
        rep_trial = ga.fitness_report(ch["bits"], universe, "2018-10-01", "2019-09-30", prices=trial)
        pairs, _ = linked_pairs(ch["etfs"], adjacency)
        rows.append({"chromosome_index": i, "num_selected": ch["num_selected"], "num_priced_training": rep["num_priced"],
                     "train_start": rep["start"], "train_end": rep["end"],
                     "train_sharpe_fitness": rep["fitness"], "train_ann_return": rep["metrics"]["ann_return"],
                     "train_ann_volatility": rep["metrics"]["ann_volatility"],
                     "train_max_drawdown": rep["metrics"]["max_drawdown"],
                     "sharpe_fitness_2018_10_to_2019_09": rep_trial["fitness"],
                     "linked_pairs_overlap_t0p3": pairs})
    cand = pd.DataFrame(rows)
    best = cand["train_sharpe_fitness"].max()
    winners = cand.index[cand["train_sharpe_fitness"] == best].tolist()
    chosen = int(cand.loc[winners[0], "chromosome_index"])         # tie -> lowest index
    cand["selected"] = cand["chromosome_index"] == chosen
    cand["rank_by_fitness"] = cand["train_sharpe_fitness"].rank(ascending=False, method="min").astype(int)
    cand.to_csv(out / "candidates.csv", index=False)
    checks["selection"] = {"rule": "max ga.fitness (Sharpe, rf 0, EW daily-rebalanced) on 2019-10-01..2022-12-30",
                           "chosen_index": chosen, "exact_ties_at_max": len(winners),
                           "same_choice_on_2018_10_to_2019_09": int(cand["sharpe_fitness_2018_10_to_2019_09"].idxmax()) == chosen}

    # ---- 3. freeze (eligibility uses only the historical file's cutoff-day close)
    sel_bits = data["chromosomes"][chosen]["bits"]
    selected = set(ga.selected_etfs(sel_bits, universe))
    priced_at_cutoff = {e for e in universe if e in hist.columns and pd.notna(hist.at[cutoff, e])}
    sel_hold = sorted(selected & priced_at_cutoff)
    uni_hold = sorted(priced_at_cutoff)
    union = set().union(*(ga.selected_etfs(c["bits"], universe) for c in data["chromosomes"]))
    frozen = pd.DataFrame({
        "bit_position": range(len(universe)), "etf_id": universe,
        "ticker": [nodes.at[e, "ticker"] for e in universe], "fund_name": [nodes.at[e, "name"] for e in universe],
        "series_id": [nodes.at[e, "series_id"] for e in universe],
        "bit": list(sel_bits),
        "priced_at_cutoff": [e in priced_at_cutoff for e in universe],
        "weight_selected": [1 / len(sel_hold) if e in sel_hold else 0.0 for e in universe],
        "weight_universe": [1 / len(uni_hold) if e in priced_at_cutoff else 0.0 for e in universe],
        "in_union_of_5": [e in union for e in universe],
    })
    assert "".join(frozen["bit"]) == sel_bits
    assert math.isclose(frozen["weight_selected"].sum(), 1) and math.isclose(frozen["weight_universe"].sum(), 1)
    path = out / "universe.csv"
    if path.exists():
        saved = pd.read_csv(path, dtype={"bit": str})
        if saved["bit"].tolist() != frozen["bit"].tolist() or \
                not np.allclose(saved["weight_selected"], frozen["weight_selected"]):
            raise SystemExit(f"{path} holds a different frozen basket; delete it to re-select on purpose.")
    frozen.to_csv(path, index=False)
    print(f"Frozen: chromosome {chosen}, {len(selected)} ETFs selected, {len(sel_hold)} priced at {CUTOFF}; "
          f"universe {len(uni_hold)} of {len(universe)} priced")

    # ---- 4. holdout (first read of post-cutoff prices)
    if args.download_benchmarks:
        download_benchmarks("2022-12-29", "2026-11-19")
    ev = oos.load_price_window(EVAL_PRICES, start=cutoff)
    bench = pd.read_csv(BENCH_CSV, index_col=0, parse_dates=True).loc[cutoff:]
    final = min(ev.index.max(), bench["SP500TR"].dropna().index.max())
    ev, bench = ev.loc[:final], bench.loc[:final]
    assert ev.index.equals(bench.index), "ETF and benchmark trading dates differ"
    assert ev.index[0] == cutoff and bench[["SP500TR", "SPY_ADJ", "TBILL_13W_YIELD_PCT"]].notna().all().all()
    missing_at_base = [e for e in uni_hold if pd.isna(ev.at[cutoff, e])]
    assert not missing_at_base, f"eligible ETFs without a cutoff price in the holdout file: {missing_at_base}"
    ended_early = [e for e in uni_hold if ev[e].last_valid_index() < final]
    interior_gaps = int(sum(ev[e].loc[:ev[e].last_valid_index()].isna().sum() for e in uni_hold))
    big_moves = [e for e in uni_hold if ev[e].pct_change(fill_method=None).abs().max() > oos.MAX_DAILY_MOVE]
    sel_status = pd.Series({e: oos.data_status(e, nodes.at[e, "ticker"], ev) for e in sorted(selected)})
    uni_status = pd.Series({e: oos.data_status(e, nodes.at[e, "ticker"], ev) for e in universe})
    checks["holdout_data"] = {
        "base_date": str(cutoff.date()), "first_return": f"{ev.index[0].date()} -> {ev.index[1].date()}",
        "final_date": str(final.date()), "trading_days_incl_base": len(ev),
        "eligible_ended_early": ended_early, "eligible_interior_missing_prices": interior_gaps,
        "eligible_daily_moves_over_100pct": big_moves,
        "selected_status_counts": sel_status.value_counts().to_dict(),
        "universe_status_counts": uni_status.value_counts().to_dict(),
    }

    # yesterday's 13-week T-bill yield (annual %, Yahoo ^IRX) -> today's daily risk-free return
    rf = ((1 + bench["TBILL_13W_YIELD_PCT"].shift(1) / 100) ** (1 / TRADING_DAYS) - 1).iloc[1:]

    values = pd.DataFrame({
        "selected": buy_and_hold(ev[sel_hold]),
        "sp500": START_VALUE * bench["SP500TR"] / bench["SP500TR"].iloc[0],
        "universe": buy_and_hold(ev[uni_hold]),
    })
    spy = START_VALUE * bench["SPY_ADJ"] / bench["SPY_ADJ"].iloc[0]

    daily = values.add_prefix("value_")
    for k in values:
        daily[f"return_{k}"] = values[k].pct_change()
        daily[f"drawdown_{k}"] = drawdown(values[k])
    daily["value_spy_adjusted"] = spy
    daily["rf_daily_tbill"] = rf
    daily.index.name = "date"
    daily.to_csv(out / "daily_series.csv", float_format="%.10g")

    # ---- 5a. full period
    full = pd.DataFrame({k: full_period_metrics(values[k], rf) for k in values}).T
    full.index.name = "series"
    full.insert(0, "label", [SERIES[k] for k in full.index])
    full.insert(1, "holdings", [len(sel_hold), 1, len(uni_hold)])
    for b in ("sp500", "universe"):
        full[f"cum_diff_vs_{b}_pp"] = (full["cumulative_return"] - full.at[b, "cumulative_return"]) * 100
    full.to_csv(out / "summary_full_period.csv")

    # ---- 5b. calendar years (base = previous year's last close, or the cutoff close)
    yrows = []
    for y in sorted(set(values.index.year[1:])):
        in_year = values.index[values.index.year == y]
        base_date = values.index[values.index.get_loc(in_year[0]) - 1]
        seg = values.loc[base_date:in_year[-1]]
        partial = not (in_year[-1] >= pd.Timestamp(f"{y}-12-24") and base_date <= pd.Timestamp(f"{y - 1}-12-31"))
        row = {"year": y, "first_trading_day": in_year[0].date(), "last_trading_day": in_year[-1].date(),
               "base_close": base_date.date(), "trading_days": len(in_year),
               "period": f"partial ({in_year[0]:%d %b} - {in_year[-1]:%d %b %Y})" if partial else "full year"}
        for k in values:
            row[f"return_{k}"] = seg[k].iloc[-1] / seg[k].iloc[0] - 1
            row[f"max_drawdown_{k}"] = drawdown(seg[k]).min()
        row["diff_vs_sp500_pp"] = (row["return_selected"] - row["return_sp500"]) * 100
        row["diff_vs_universe_pp"] = (row["return_selected"] - row["return_universe"]) * 100
        yrows.append(row)
    years = pd.DataFrame(yrows)
    years.to_csv(out / "calendar_years.csv", index=False)

    # ---- 5c. rolling 252-trading-day trailing returns
    trail = values / values.shift(ROLLING_DAYS) - 1
    roll = pd.DataFrame({
        "trailing_selected": trail["selected"], "trailing_sp500": trail["sp500"], "trailing_universe": trail["universe"],
        "diff_vs_sp500_pp": (trail["selected"] - trail["sp500"]) * 100,
        "diff_vs_universe_pp": (trail["selected"] - trail["universe"]) * 100,
    }).dropna()
    roll.index.name = "window_end"
    roll.to_csv(out / "rolling_12m.csv", float_format="%.10g")
    rsum = []
    for b in ("sp500", "universe"):
        d = roll[f"diff_vs_{b}_pp"]
        rsum.append({"benchmark": SERIES[b], "eligible_windows": len(d), "windows_selected_led": int((d > 0).sum()),
                     "share_led": (d > 0).mean(), "median_diff_pp": d.median(), "min_diff_pp": d.min(),
                     "min_window_end": d.idxmin().date(), "max_diff_pp": d.max(), "max_window_end": d.idxmax().date(),
                     "first_window_end": d.index[0].date(), "last_window_end": d.index[-1].date()})
    rsum = pd.DataFrame(rsum)
    rsum.to_csv(out / "rolling_12m_summary.csv", index=False)

    # ---- 5d. sensitivity (not the primary test)
    def sens_row(name, value, holdings, note):
        m = full_period_metrics(value, rf)
        return {"variant": name, "holdings": holdings, "cumulative_return": m["cumulative_return"],
                "cagr": m["cagr"], "ann_volatility": m["ann_volatility"], "sharpe_tbill": m["sharpe_tbill"],
                "max_drawdown": m["max_drawdown"],
                "diff_vs_sp500_pp": (m["cumulative_return"] - full.at["sp500", "cumulative_return"]) * 100,
                "diff_vs_universe_pp": (m["cumulative_return"] - full.at["universe", "cumulative_return"]) * 100,
                "note": note}
    srows = []
    for i, ch in enumerate(data["chromosomes"]):
        h = sorted(set(ch["etfs"]) & priced_at_cutoff)
        srows.append(sens_row(f"chromosome_{i}", buy_and_hold(ev[h]), len(h),
                              "PRIMARY" if i == chosen else "other candidate in the same file"))
    hu = sorted(union & priced_at_cutoff)
    srows.append(sens_row("union_of_5", buy_and_hold(ev[hu]), len(hu), "earlier evaluate_out_of_sample.py basket"))
    srows.append(sens_row("selected_daily_rebalanced", daily_rebalanced(ev[sel_hold]), len(sel_hold),
                          "GA fitness convention: equal weight rebalanced daily, no costs"))
    srows.append(sens_row("universe_daily_rebalanced", daily_rebalanced(ev[uni_hold]), len(uni_hold),
                          "benchmark under the same daily-rebalanced convention"))
    srows.append(sens_row("spy_adjusted_close", spy, 1, "SPY adjusted close instead of the ^SP500TR index"))
    srows.append(sens_row("vti_adjusted_close", START_VALUE * ev["VTI"] / ev.at[cutoff, "VTI"], 1,
                          "benchmark of the earlier evaluation"))
    sens = pd.DataFrame(srows)
    sens.to_csv(out / "sensitivity.csv", index=False)

    # ---- 5e. diversification (2019 holdings graph; separate from performance)
    drows = []
    for name, etfs in [("selected_all_bits", selected), ("selected_held", sel_hold),
                       ("universe_eligible", uni_hold), ("union_of_5", union)]:
        pairs, with_link = linked_pairs(etfs, adjacency)
        n = len(etfs)
        drows.append({"basket": name, "etfs": n, "linked_pairs": pairs, "possible_pairs": n * (n - 1) // 2,
                      "share_of_pairs_linked": pairs / (n * (n - 1) / 2),
                      "etfs_with_a_link_inside_basket": with_link, "share_etfs_with_link": with_link / n})
    pd.DataFrame(drows).to_csv(out / "diversification.csv", index=False)

    # ---- verification
    for k in values:
        assert math.isclose(full.at[k, "cumulative_return"], values[k].iloc[-1] / START_VALUE - 1, rel_tol=1e-12)
        assert math.isclose(full.at[k, "end_value"], START_VALUE * (1 + full.at[k, "cumulative_return"]), rel_tol=1e-12)
        compounded = np.prod(1 + years[f"return_{k}"]) - 1
        assert math.isclose(compounded, full.at[k, "cumulative_return"], rel_tol=1e-9), (k, compounded)
        chained = np.prod(1 + values[k].pct_change().iloc[1:]) - 1
        assert math.isclose(chained, full.at[k, "cumulative_return"], rel_tol=1e-9)
        assert drawdown(values[k]).min() == full.at[k, "max_drawdown"]
    assert values.iloc[0].eq(START_VALUE).all()
    assert len(sel_hold) == int((frozen["weight_selected"] > 0).sum())
    vti_prev = pd.read_csv(ROOT / "out_of_sample" / "evaluation_summary.csv").set_index("portfolio")
    vti_now = sens.set_index("variant").at["vti_adjusted_close", "cumulative_return"]
    union_now = sens.set_index("variant").at["union_of_5", "cumulative_return"]
    assert math.isclose(vti_now, vti_prev.at["benchmark_VTI", "cumulative_return"], rel_tol=1e-9)
    assert math.isclose(union_now, vti_prev.at["selected_priced_at_cutoff", "cumulative_return"], rel_tol=1e-9)
    checks["cross_checks"] = {
        "cumulative == end_value/start - 1": True, "calendar years compound to full period": True,
        "daily returns chain to full period": True, "drawdown min == reported max_drawdown": True,
        "all series start at 10,000 on the cutoff": True,
        "union_of_5 and VTI reproduce out_of_sample/evaluation_summary.csv": True,
        "sp500tr_minus_spy_cum_pp": (full.at["sp500", "cumulative_return"]
                                     - sens.set_index("variant").at["spy_adjusted_close", "cumulative_return"]) * 100,
    }

    run_info = {
        "command": "python backtest_vs_sp500.py", "checks": checks,
        "conventions": {"start_value": START_VALUE, "annualization_days": TRADING_DAYS,
                        "cagr_years": "calendar days / 365.25", "volatility": "sample std of daily returns x sqrt(252)",
                        "sharpe_tbill": "mean(daily r - rf) / std(daily r - rf) x sqrt(252); rf from prior day's ^IRX",
                        "rolling_window_trading_days": ROLLING_DAYS, "trading_costs": 0,
                        "weights": "equal at the cutoff close, buy-and-hold"},
        "inputs_sha256": {rel(p): sha256(p) for p in
                          [CHROMOSOME_FILE, NODES_CSV, GRAPH_ADJACENCY, HIST_PRICES, EVAL_PRICES, BENCH_CSV, GA_TRIAL_PRICES]},
    }
    (out / "run_info.json").write_text(json.dumps(run_info, indent=1, default=str))

    import plot_backtest
    plot_backtest.make_figures(out)

    pd.set_option("display.width", 200)
    print(full[["holdings", "end_value", "cumulative_return", "cagr", "ann_volatility", "sharpe_tbill", "max_drawdown",
                "mdd_peak_date", "mdd_trough_date"]].to_string(float_format=lambda x: f"{x:.4f}"))
    print(years.drop(columns=["first_trading_day", "base_close"]).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(rsum.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"All checks passed. Wrote {out}/")


if __name__ == "__main__":
    main()
