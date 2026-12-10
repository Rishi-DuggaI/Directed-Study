"""
Persistence test: did the ETF baskets that led in 2019-2022 keep leading in 2022-2026, and how did they compare
with the S&P 500 and an actively managed fund (Fidelity Contrafund, FCNTX)?

    python persistence_vs_benchmarks.py           # reads saved data, writes out_of_sample/persistence/

Periods (each daily return belongs to exactly one period):
  eligible start  2019-12-30 close  every input of every candidate was public by then (latest N-PORT filing date,
                                    and report date + 60 days, are both <= 2019-12-30)
  early           2019-12-30 close -> 2022-12-30 close   (first return 2019-12-31)
  later           2022-12-30 close -> 2026-11-18 close   (first return 2023-01-03; the backtest_vs_sp500.py holdout)
  full            early chained with later; the basket is re-set to equal weights at the 2022-12-30 cutoff, as in
                  backtest_vs_sp500.py, so full = (1 + early) x (1 + later) - 1 exactly.

Candidates: every unique chromosome in chromosomes/*/*.json (596 chromosomes in 112 files; identical baskets are
merged). Portfolio rule, as in backtest_vs_sp500.py: equal weights over the selected ETFs priced at the period's
base close, buy-and-hold, an ETF that stops trading is held as cash at 0%, no trading costs.
Tiers: A = holdings graphs (Jaccard, weighted overlap) with the aum / min_degree / max_degree rankings, built only from
2019 N-PORT data; B = correlation graphs or the sharpe ranking, which need Yahoo 2018-19 prices downloaded in 2026
(survivors only), so they are retrospective and kept out of the out-of-sample comparison.
Ranking within each tier: early-period Sharpe ratio (excess over the 13-week T-bill, ^IRX). Winners = top 3 by early
Sharpe, plus the early leaders by CAGR and by smallest maximum drawdown, deduplicated.
"""

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import ga
import evaluate_out_of_sample as oos
from backtest_vs_sp500 import full_period_metrics, drawdown, sha256, rel, TRADING_DAYS

ROOT = Path(__file__).resolve().parent
CHROM_DIR = ROOT / "chromosomes"
NODES_CSV = ROOT / "output_all" / "nodes.csv"
HIST_PRICES = ROOT / "data" / "etf_prices_2019_2022.csv"
EVAL_PRICES = ROOT / "data" / "etf_prices_2022_2026.csv"
BENCH_CSV = ROOT / "data" / "benchmarks_2019_2026.csv"
BACKTEST_DIR = ROOT / "out_of_sample" / "backtest"
OUT = ROOT / "out_of_sample" / "persistence"

ELIGIBLE, CUTOFF, END = pd.Timestamp("2019-12-30"), pd.Timestamp("2022-12-30"), pd.Timestamp("2026-11-18")
ALT_EARLY_START = pd.Timestamp("2019-10-01")       # the earlier backtest's training start, for a sensitivity check
START_VALUE = 10_000.0
PRIOR_PRIMARY = "aum/overlap_t0p3_k2_seed42#1"      # the basket chosen in backtest_vs_sp500.py
BENCHES = {"sp500": ("SP500TR", "S&P 500 TR"), "fcntx": ("FCNTX_ADJ", "Fidelity Contrafund (FCNTX)")}


# ---------------------------------------------------------------- candidates

def load_candidates():
    rows, seen = [], {}
    for path in sorted(CHROM_DIR.glob("*/*.json")):
        data = oos.read_chromosome_file(path)                     # bit -> ETF mapping checks
        rank = path.parent.name
        stem = path.stem                                          # e.g. overlap_t0p3_k2_seed42
        graph, k, seed = stem.rsplit("_", 2)
        for i, ch in enumerate(data["chromosomes"]):
            cid = f"{rank}/{stem}#{i}"
            etfs = frozenset(ga.selected_etfs(ch["bits"], data["canonical_order"]))
            if etfs in seen:
                rows[seen[etfs]]["duplicates"].append(cid)
                continue
            seen[etfs] = len(rows)
            rows.append({"candidate": cid, "ranking": rank, "graph": graph, "k": int(k[1:]),
                         "seed": int(seed[4:]), "chromosome": i, "file": rel(path), "etfs": etfs,
                         "num_selected": len(etfs), "duplicates": []})
    return rows


def period_values(prices, cands):
    """Buy-and-hold value of every candidate over `prices` (first row = base close). Returns DataFrame
    (dates x candidates) and the number of holdings per candidate."""
    base = prices.iloc[0]
    priced = [c for c in prices.columns if pd.notna(base[c])]
    norm = (prices[priced] / base[priced]).ffill()
    col = {e: j for j, e in enumerate(priced)}
    W = np.zeros((len(priced), len(cands)))
    for j, c in enumerate(cands):
        idx = [col[e] for e in c["etfs"] if e in col]
        W[idx, j] = 1.0 / len(idx)
    vals = START_VALUE * norm.to_numpy() @ W
    return pd.DataFrame(vals, index=prices.index, columns=[c["candidate"] for c in cands]), (W > 0).sum(0)


def ew_universe(prices):
    base = prices.iloc[0]
    priced = [c for c in prices.columns if pd.notna(base[c])]
    return START_VALUE * (prices[priced] / base[priced]).ffill().mean(axis=1), len(priced)


def metrics_table(values, rf):
    return pd.DataFrame({c: full_period_metrics(values[c], rf) for c in values.columns}).T


def chain(early, later):
    """Full-period value: early path, then the later path scaled to start where early ended."""
    return pd.concat([early, (later * early.iloc[-1] / START_VALUE).iloc[1:]])


def calendar_returns(value, freq):
    """Compounded returns per calendar month ('M') or quarter ('Q'); base = previous period's last close."""
    ends = value.groupby(value.index.to_period(freq)).tail(1)
    prev = pd.concat([value.iloc[:1], ends.iloc[:-1]])
    out = pd.Series(ends.to_numpy() / prev.to_numpy() - 1, index=ends.index.to_period(freq))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    checks = {}

    # ---- data
    nodes = pd.read_csv(NODES_CSV, dtype={"node_id": str, "ticker": str}).set_index("node_id")
    hist_all = oos.load_price_window(HIST_PRICES)
    early_px = hist_all.loc[ELIGIBLE:CUTOFF]
    later_px = oos.load_price_window(EVAL_PRICES, start=CUTOFF).loc[:END]
    bench = pd.read_csv(BENCH_CSV, index_col=0, parse_dates=True)
    assert early_px.index[0] == ELIGIBLE and early_px.index[-1] == CUTOFF
    assert later_px.index[0] == CUTOFF and later_px.index[-1] == END
    cal = early_px.index.union(later_px.index)
    assert bench.loc[ELIGIBLE:END].index.equals(cal), "benchmark and ETF trading dates differ"
    assert bench.loc[ELIGIBLE:END, ["SP500TR", "FCNTX_ADJ", "TBILL_13W_YIELD_PCT"]].notna().all().all()
    rf_all = ((1 + bench["TBILL_13W_YIELD_PCT"].shift(1) / 100) ** (1 / TRADING_DAYS) - 1)
    checks["dates"] = {"eligible_start": str(ELIGIBLE.date()), "cutoff": str(CUTOFF.date()), "end": str(END.date()),
                       "early_daily_returns": len(early_px) - 1, "later_daily_returns": len(later_px) - 1,
                       "full_daily_returns": len(cal) - 1, "benchmark_dates_match_etf_dates": True}

    # ---- candidates and their values
    cands = load_candidates()
    ev, n_early = period_values(early_px, cands)
    lv, n_later = period_values(later_px, cands)
    uni_e, nu_e = ew_universe(early_px)
    uni_l, nu_l = ew_universe(later_px)
    me = metrics_table(ev, rf_all)
    ml = metrics_table(lv, rf_all)
    cand = pd.DataFrame([{k: v for k, v in c.items() if k != "etfs"} for c in cands]).set_index("candidate")
    cand["duplicates"] = cand["duplicates"].map(lambda d: ";".join(d))
    cand["holdings_early"], cand["holdings_later"] = n_early, n_later
    for name, m in [("early", me), ("later", ml)]:
        for col in ["cumulative_return", "cagr", "ann_volatility", "sharpe_tbill", "max_drawdown"]:
            cand[f"{name}_{col}"] = m[col].astype(float)
    cand["full_cumulative_return"] = (1 + cand.early_cumulative_return) * (1 + cand.later_cumulative_return) - 1
    for name in ("early", "later"):
        cand[f"{name}_rank_sharpe"] = cand[f"{name}_sharpe_tbill"].rank(ascending=False, method="min").astype(int)
        cand[f"{name}_rank_cagr"] = cand[f"{name}_cagr"].rank(ascending=False, method="min").astype(int)
        cand[f"{name}_rank_mdd"] = cand[f"{name}_max_drawdown"].rank(ascending=False, method="min").astype(int)

    # early ranking on the earlier backtest's training start (sensitivity only)
    alt_px = hist_all.loc[ALT_EARLY_START:CUTOFF]
    av, _ = period_values(alt_px, cands)
    rf_alt = ((1 + bench["TBILL_13W_YIELD_PCT"].shift(1) / 100) ** (1 / TRADING_DAYS) - 1)
    # ^IRX file starts 2019-12-27, so the Oct-Dec 2019 part uses rf = 0 (yields were ~1.5%; noted in the report)
    rf_alt = rf_alt.reindex(av.index).fillna(0.0)
    cand["alt_early_from_2019_10_01_sharpe"] = metrics_table(av, rf_alt)["sharpe_tbill"].astype(float)
    cand["alt_early_rank_sharpe"] = cand["alt_early_from_2019_10_01_sharpe"].rank(ascending=False, method="min").astype(int)

    # ---- point-in-time tiers
    # A: holdings graphs (Jaccard, weighted overlap) ranked by AUM / degree: built only from 2019 N-PORT data.
    # B: correlation graphs or the Sharpe ranking: need Yahoo prices for Oct 2018 - Sep 2019 that were downloaded in
    #    2026. Yahoo drops delisted funds, so which ETFs could enter depended on surviving to 2026 -> retrospective.
    retro = cand["graph"].str.startswith("corr") | (cand["ranking"] == "sharpe")
    cand["tier"] = np.where(retro, "B_retrospective", "A_point_in_time")
    for name in ("early", "later"):
        for m, asc in (("sharpe_tbill", False), ("cagr", False), ("max_drawdown", False)):
            short = {"sharpe_tbill": "sharpe", "cagr": "cagr", "max_drawdown": "mdd"}[m]
            cand[f"{name}_tier_rank_{short}"] = (cand.groupby("tier")[f"{name}_{m}"]
                                                 .rank(ascending=asc, method="min").astype(int))
    tier_size = cand["tier"].value_counts().to_dict()

    # ---- winners per tier (frozen at the cutoff from early data only)
    def pick(sub):
        order = sub.sort_values(["early_sharpe_tbill", "early_cagr"], ascending=False)
        r = {}
        for i, c in enumerate(order.index[:3]):
            r.setdefault(c, []).append(f"Sharpe #{i + 1}")
        r.setdefault(sub["early_cagr"].idxmax(), []).append("CAGR leader")
        r.setdefault(sub["early_max_drawdown"].idxmax(), []).append("smallest drawdown")
        return r
    reasons, labels, winners = {}, {}, []
    for tier, prefix in (("A_point_in_time", "A"), ("B_retrospective", "B")):
        for i, (w, why) in enumerate(pick(cand[cand.tier == tier]).items()):
            reasons[w] = why
            labels[w] = f"{prefix}{i + 1} {w}"
            winners.append(w)
    (OUT / "frozen_winners.json").write_text(json.dumps(
        {labels[w]: {"tier": cand.at[w, "tier"], "reason": reasons[w], "file": cand.at[w, "file"],
                     "chromosome": int(cand.at[w, "chromosome"]),
                     "etfs": sorted(next(c["etfs"] for c in cands if c["candidate"] == w))} for w in winners}, indent=1))

    # ---- tracked series: benchmarks, universe, prior primary, winners
    tracked = {}
    for key, (col, label) in BENCHES.items():
        tracked[label] = START_VALUE * bench.loc[ELIGIBLE:END, col] / bench.at[ELIGIBLE, col]
    tracked["Equal-weight universe"] = chain(uni_e, uni_l)
    for w in winners:
        tracked[labels[w]] = chain(ev[w], lv[w])
    prior_label = f"Prior primary {PRIOR_PRIMARY}"
    tracked[prior_label] = chain(ev[PRIOR_PRIMARY], lv[PRIOR_PRIMARY])
    daily = pd.DataFrame(tracked)
    daily.index.name = "date"
    daily.to_csv(OUT / "daily_values.csv", float_format="%.10g")

    # period metrics for tracked series
    prow = []
    for name, (a, b) in {"early": (ELIGIBLE, CUTOFF), "later": (CUTOFF, END), "full": (ELIGIBLE, END)}.items():
        for s in daily.columns:
            v = daily[s].loc[a:b]
            m = full_period_metrics(v / v.iloc[0] * START_VALUE, rf_all)
            prow.append({"period": name, "series": s, "start_close": a.date(), "end_close": b.date(),
                         **{k: m[k] for k in ["cumulative_return", "cagr", "ann_volatility", "sharpe_tbill",
                                              "sharpe_rf0", "max_drawdown", "mdd_peak_date", "mdd_trough_date",
                                              "num_daily_returns"]}})
    periods = pd.DataFrame(prow)
    periods.to_csv(OUT / "period_metrics.csv", index=False)

    # ---- monthly and quarterly returns
    for freq, fname in (("M", "monthly_returns.csv"), ("Q", "quarterly_returns.csv")):
        tab = pd.DataFrame({s: calendar_returns(daily[s], freq) for s in daily.columns})
        first, last = daily.index[0], daily.index[-1]
        def partial(p):
            # the first period starts at the 2019-12-30 close, so it only holds 2019-12-31
            return p == tab.index[0] or (p == tab.index[-1] and last < p.end_time.normalize() - pd.Timedelta(days=3))
        tab.insert(0, "partial", [partial(p) for p in tab.index])
        tab.insert(1, "period_of_study", ["early" if p.end_time.normalize() <= CUTOFF + pd.Timedelta(days=1) else "later"
                                          for p in tab.index])
        tab.index.name = "month" if freq == "M" else "quarter"
        tab.to_csv(OUT / fname, float_format="%.8g")
        if freq == "M":
            monthly = tab
        else:
            quarterly = tab

    # ---- win rates in the later period (full calendar periods only)
    wrows = []
    for s in [labels[w] for w in winners] + [prior_label, "Equal-weight universe"]:
        for freq, tab in (("month", monthly), ("quarter", quarterly)):
            later_full = tab[(tab.period_of_study == "later") & ~tab.partial]
            for key, (_, blabel) in BENCHES.items():
                beat = (later_full[s] > later_full[blabel])
                wrows.append({"series": s, "benchmark": blabel, "frequency": freq, "periods": len(beat),
                              "periods_beaten": int(beat.sum()), "share_beaten": beat.mean(),
                              "first": str(later_full.index[0]), "last": str(later_full.index[-1])})
    win = pd.DataFrame(wrows)
    win.to_csv(OUT / "later_win_rates.csv", index=False)

    # ---- rolling 12-month (252 trading days) on the full chained series
    roll = daily / daily.shift(252) - 1
    rrows = []
    for s in [labels[w] for w in winners] + [prior_label, "Equal-weight universe"]:
        for key, (_, blabel) in BENCHES.items():
            d = (roll[s] - roll[blabel]).dropna()
            for scope, dd in (("all windows", d), ("windows ending in later period", d.loc[CUTOFF + pd.Timedelta(days=1):])):
                rrows.append({"series": s, "benchmark": blabel, "scope": scope, "windows": len(dd),
                              "windows_led": int((dd > 0).sum()), "share_led": (dd > 0).mean(),
                              "median_diff_pp": dd.median() * 100, "min_diff_pp": dd.min() * 100,
                              "max_diff_pp": dd.max() * 100})
    pd.DataFrame(rrows).to_csv(OUT / "rolling_12m_summary.csv", index=False)
    (roll * 100).dropna().to_csv(OUT / "rolling_12m_returns_pct.csv", float_format="%.6g")

    # ---- rank persistence (all candidates, and the point-in-time tier alone)
    def spear(df, a, b):
        return df[[a, b]].corr(method="spearman").iloc[0, 1]

    def persistence(sub):
        cols = ["early_sharpe_tbill", "later_sharpe_tbill", "early_cagr", "later_cagr"]
        by_file = sub.groupby("file")[cols].mean()
        n = len(sub)
        top = max(1, round(n / 10))
        te = set(sub.nlargest(top, "early_sharpe_tbill").index)
        tl = set(sub.nlargest(top, "later_sharpe_tbill").index)
        alt_top = sub.nlargest(3, "alt_early_from_2019_10_01_sharpe").index.tolist()
        return {"candidates": n, "files": len(by_file),
                "spearman_sharpe": spear(sub, "early_sharpe_tbill", "later_sharpe_tbill"),
                "spearman_cagr": spear(sub, "early_cagr", "later_cagr"),
                "spearman_max_drawdown": spear(sub, "early_max_drawdown", "later_max_drawdown"),
                "spearman_sharpe_file_means": spear(by_file, "early_sharpe_tbill", "later_sharpe_tbill"),
                "spearman_cagr_file_means": spear(by_file, "early_cagr", "later_cagr"),
                "top_decile_size": top, "top_decile_early_also_top_decile_later": len(te & tl),
                "alt_start_2019_10_01_top3_by_sharpe": alt_top,
                "alt_start_spearman_with_main_early_sharpe": spear(sub, "early_sharpe_tbill",
                                                                   "alt_early_from_2019_10_01_sharpe")}
    persist = {"chromosomes_total": int(sum(1 + len(c["duplicates"]) for c in cands)),
               "all_candidates": persistence(cand),
               "A_point_in_time": persistence(cand[cand.tier == "A_point_in_time"]),
               "B_retrospective": persistence(cand[cand.tier == "B_retrospective"])}
    gcols = ["early_sharpe_tbill", "later_sharpe_tbill", "early_cagr", "later_cagr", "early_max_drawdown",
             "later_max_drawdown"]
    groups = pd.concat({"by_tier": cand.groupby("tier")[gcols].mean(),
                        "by_ranking": cand.groupby("ranking")[gcols].mean(),
                        "by_graph": cand.groupby("graph")[gcols].mean()})
    groups["candidates"] = pd.concat([cand.groupby("tier").size(), cand.groupby("ranking").size(),
                                      cand.groupby("graph").size()]).to_numpy()
    groups.to_csv(OUT / "method_group_means.csv")
    cand.to_csv(OUT / "candidates.csv")

    # ---- winners tracking table
    trows = []
    for w in winners:
        s = labels[w]
        lp = periods[(periods.period == "later") & (periods.series == s)].iloc[0]
        row = {"id": s.split()[0], "candidate": w, "tier": cand.at[w, "tier"], "reason": "; ".join(reasons[w]),
               "graph": cand.at[w, "graph"], "ranking": cand.at[w, "ranking"], "k": cand.at[w, "k"],
               "num_selected": cand.at[w, "num_selected"],
               "holdings_early": cand.at[w, "holdings_early"], "holdings_later": cand.at[w, "holdings_later"],
               "early_tier_rank_sharpe": cand.at[w, "early_tier_rank_sharpe"],
               "later_tier_rank_sharpe": cand.at[w, "later_tier_rank_sharpe"],
               "later_tier_rank_cagr": cand.at[w, "later_tier_rank_cagr"],
               "later_tier_rank_mdd": cand.at[w, "later_tier_rank_mdd"],
               "tier_candidates": tier_size[cand.at[w, "tier"]],
               "early_rank_sharpe_all": cand.at[w, "early_rank_sharpe"],
               "later_rank_sharpe_all": cand.at[w, "later_rank_sharpe"], "candidates_all": len(cand),
               **{f"early_{k}": cand.at[w, f"early_{k}"] for k in ["cumulative_return", "cagr", "ann_volatility",
                                                                     "sharpe_tbill", "max_drawdown"]},
               **{f"later_{k}": lp[k] for k in ["cumulative_return", "cagr", "ann_volatility", "sharpe_tbill",
                                                "max_drawdown"]}}
        for key, (_, blabel) in BENCHES.items():
            bp = periods[(periods.period == "later") & (periods.series == blabel)].iloc[0]
            row[f"later_diff_vs_{key}_pp"] = (lp.cumulative_return - bp.cumulative_return) * 100
            for freq in ("month", "quarter"):
                r = win[(win.series == s) & (win.benchmark == blabel) & (win.frequency == freq)].iloc[0]
                row[f"later_{freq}s_beat_{key}"] = f"{r.periods_beaten}/{r.periods}"
        trows.append(row)
    pd.DataFrame(trows).to_csv(OUT / "winners_tracking.csv", index=False)

    # ---- holdings-level union of the winners at the cutoff
    hrows = []
    etfs_of = {w: next(c["etfs"] for c in cands if c["candidate"] == w) for w in winners}
    union = set().union(*etfs_of.values())
    for e in sorted(union):
        in_w = [labels[w].split()[0] for w in winners if e in etfs_of[w]]
        early_status = oos.data_status(e, nodes.at[e, "ticker"], early_px)
        later_status = oos.data_status(e, nodes.at[e, "ticker"], later_px)
        held_later = later_status in ("full", "partial_ended_early")
        lr = later_px[e].dropna() if held_later else None
        hrows.append({"etf_id": e, "ticker": nodes.at[e, "ticker"], "fund_name": nodes.at[e, "name"],
                      "in_winners": ",".join(in_w), "early_status": early_status, "later_status": later_status,
                      "held_from_cutoff": held_later,
                      "later_last_price_date": lr.index[-1].date() if held_later else None,
                      "later_cumulative_return": lr.iloc[-1] / lr.iloc[0] - 1 if held_later else None,
                      "flag": ("closed or unavailable before the cutoff" if early_status == "partial_ended_early" else
                               "no usable prices (no ticker / no Yahoo data)" if later_status in ("no_ticker", "no_data") else
                               "first priced after the cutoff, not held" if later_status == "partial_started_late" else
                               "stopped trading during later period (held as cash)" if later_status == "partial_ended_early" else "")})
    hold = pd.DataFrame(hrows)
    hold.to_csv(OUT / "winners_holdings_union.csv", index=False)

    # ---- verification
    for s in daily.columns:
        v = daily[s]
        e = v.loc[CUTOFF] / v.loc[ELIGIBLE] - 1
        l = v.loc[END] / v.loc[CUTOFF] - 1
        f = v.loc[END] / v.loc[ELIGIBLE] - 1
        assert math.isclose((1 + e) * (1 + l) - 1, f, rel_tol=1e-12)
        for tab in (monthly, quarterly):
            assert math.isclose(np.prod(1 + tab[s]) - 1, f, rel_tol=1e-9), s
            assert math.isclose(np.prod(1 + tab.loc[tab.period_of_study == "early", s]) - 1, e, rel_tol=1e-9), s
            assert math.isclose(np.prod(1 + tab.loc[tab.period_of_study == "later", s]) - 1, l, rel_tol=1e-9), s
    bt = pd.read_csv(BACKTEST_DIR / "summary_full_period.csv", index_col=0)
    lper = periods[periods.period == "later"].set_index("series")
    assert math.isclose(lper.at[prior_label, "cumulative_return"], bt.at["selected", "cumulative_return"], rel_tol=1e-9)
    assert math.isclose(lper.at["S&P 500 TR", "cumulative_return"], bt.at["sp500", "cumulative_return"], rel_tol=1e-9)
    assert math.isclose(lper.at["Equal-weight universe", "cumulative_return"], bt.at["universe", "cumulative_return"], rel_tol=1e-9)
    assert math.isclose(lper.at[prior_label, "sharpe_tbill"], bt.at["selected", "sharpe_tbill"], rel_tol=1e-9)
    fc = bench.loc[ELIGIBLE:END]
    recon = ((fc.FCNTX_CLOSE + fc.FCNTX_DISTRIBUTION.fillna(0)) / fc.FCNTX_CLOSE.shift(1)).iloc[1:].prod() - 1
    yahoo = fc.FCNTX_ADJ.iloc[-1] / fc.FCNTX_ADJ.iloc[0] - 1
    interior = lambda px: int(sum(px[c].loc[px[c].first_valid_index():px[c].last_valid_index()].isna().sum()
                                  for c in px.columns if px[c].notna().any()))
    checks["verification"] = {
        "full == (1+early)(1+later)-1 for every tracked series": True,
        "monthly and quarterly returns compound to early, later and full totals": True,
        "later period reproduces backtest_vs_sp500 (prior primary, S&P 500, universe)": True,
        "fcntx_total_return_reconstructed_from_close_plus_distributions": recon,
        "fcntx_total_return_from_yahoo_adjusted_close": yahoo,
        "sp500tr_minus_spy_full_period_pp": (fc.SP500TR.iloc[-1] / fc.SP500TR.iloc[0] - fc.SPY_ADJ.iloc[-1] / fc.SPY_ADJ.iloc[0]) * 100,
        "interior_missing_etf_prices_early": interior(early_px), "interior_missing_etf_prices_later": interior(later_px),
        "universe_priced_at_eligible_start": nu_e, "universe_priced_at_cutoff": nu_l,
        "early_etfs_ending_before_cutoff_in_universe": int(sum(1 for c in early_px.columns if pd.notna(early_px[c].iloc[0])
                                                              and early_px[c].last_valid_index() < CUTOFF)),
    }
    run_info = {"command": "python persistence_vs_benchmarks.py", "checks": checks, "persistence": persist,
                "winners": {labels[w]: reasons[w] for w in winners},
                "inputs_sha256": {rel(p): sha256(p) for p in [NODES_CSV, HIST_PRICES, EVAL_PRICES, BENCH_CSV]}}
    (OUT / "run_info.json").write_text(json.dumps(run_info, indent=1, default=str))

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(json.dumps(run_info["winners"], indent=1))
    print(json.dumps(persist, indent=1, default=str))
    print(periods.pivot(index="series", columns="period", values=["cumulative_return", "sharpe_tbill", "max_drawdown"])
          .to_string(float_format=lambda x: f"{x:.4f}"))
    print(pd.DataFrame(trows).T.to_string())
    print(json.dumps(checks, indent=1, default=str))


if __name__ == "__main__":
    main()
