"""
Sharpe weights for graph nodes, built from N-PORT monthly total returns.

Steps (one function each):
  1. load_nport_history  - read every quarterly N-PORT folder; one row per (fund, class, month, return)
  2. match_nodes         - match each graph node to an N-PORT series by normalized name
  3. choose_classes      - one share class per fund (ETF class if known, else most months, then CLASS_ID)
  4. sharpe_raw          - sqrt(12) * mean / std (ddof=1) of monthly (excess) returns
  5. scale_weights       - min-max into [0.01, 1]; funds with insufficient data get 0.01
compute_weights runs them in order and returns the tables that run.py saves.
"""

import csv
import json
import math
import re
from pathlib import Path

import pandas as pd

MIN_WEIGHT = 0.01


def normalize_name(name):
    """Lowercase, turn punctuation into spaces, collapse whitespace:  'State Street(R) SPDR(R)  ETF' -> 'state street r spdr r etf'."""
    s = re.sub(r"[^a-z0-9]+", " ", str(name).lower())
    return re.sub(r"\s+", " ", s).strip()


def _read(path, columns):
    return pd.read_csv(path, sep="\t", dtype=str, usecols=lambda c: c in columns,
                       quoting=csv.QUOTE_NONE, keep_default_na=False, na_values=[""])


# ---------------------------------------------------------------- 1. returns history

def load_nport_history(nport_dir):
    """Read MONTHLY_TOTAL_RETURN + SUBMISSION + FUND_REPORTED_INFO from every N-PORT folder under nport_dir.

    Returns (returns, series):
      returns: SERIES_ID, CLASS_ID, MONTH (period), RET (decimal, 0.01 = 1%), FILING_DATE
      series : SERIES_ID, SERIES_NAME, NAME_KEY (normalized name); one row per distinct name a series used
    """
    folders = sorted({p.parent for p in Path(nport_dir).rglob("MONTHLY_TOTAL_RETURN.tsv")})
    if not folders:
        raise SystemExit(f"No MONTHLY_TOTAL_RETURN.tsv found under {nport_dir}")
    rets, names = [], []
    for d in folders:
        mtr = _read(d / "MONTHLY_TOTAL_RETURN.tsv", ["ACCESSION_NUMBER", "CLASS_ID", "MONTHLY_TOTAL_RETURN1",
                                                     "MONTHLY_TOTAL_RETURN2", "MONTHLY_TOTAL_RETURN3"])
        sub = _read(d / "SUBMISSION.tsv", ["ACCESSION_NUMBER", "SUB_TYPE", "REPORT_DATE", "FILING_DATE"])
        fri = _read(d / "FUND_REPORTED_INFO.tsv", ["ACCESSION_NUMBER", "SERIES_ID", "SERIES_NAME"])
        df = mtr.merge(sub, on="ACCESSION_NUMBER").merge(fri, on="ACCESSION_NUMBER")
        rets.append(df)
        names.append(fri[["SERIES_ID", "SERIES_NAME"]])
    df = pd.concat(rets, ignore_index=True)
    df = df[df["SUB_TYPE"].fillna("").str.upper().str.startswith("NPORT-P") & df["SERIES_ID"].notna()]
    df["CLASS_ID"] = df["CLASS_ID"].fillna("NONE")   # single-class funds report no CLASS_ID
    df["REPORT_DATE"] = pd.to_datetime(df["REPORT_DATE"], format="%d-%b-%Y", errors="coerce")
    df["FILING_DATE"] = pd.to_datetime(df["FILING_DATE"], format="%d-%b-%Y", errors="coerce")
    df = df[df["REPORT_DATE"].notna()]

    # A filing's 3 returns are the 3 months ending at REPORT_DATE: RETURN3 = report month, RETURN1 = two months earlier.
    report_month = df["REPORT_DATE"].dt.to_period("M")
    parts = []
    for k in (1, 2, 3):
        parts.append(pd.DataFrame({
            "SERIES_ID": df["SERIES_ID"], "CLASS_ID": df["CLASS_ID"],
            "MONTH": report_month - (3 - k),
            "RET": pd.to_numeric(df[f"MONTHLY_TOTAL_RETURN{k}"], errors="coerce") / 100.0,   # N-PORT reports percent
            "FILING_DATE": df["FILING_DATE"],
        }))
    returns = pd.concat(parts, ignore_index=True).dropna(subset=["RET"])
    # The same month can appear in several filings (amendments, overlapping reports): keep the latest filing.
    returns = (returns.sort_values("FILING_DATE")
                      .drop_duplicates(["SERIES_ID", "CLASS_ID", "MONTH"], keep="last")
                      .reset_index(drop=True))

    series = pd.concat(names, ignore_index=True).dropna().drop_duplicates()
    series["NAME_KEY"] = series["SERIES_NAME"].map(normalize_name)
    return returns, series.drop_duplicates(["SERIES_ID", "NAME_KEY"])


def load_etf_classes(tickers_json):
    """CLASS_IDs whose ticker looks exchange-listed (1-4 letters); mutual fund classes have 5 letters ending in X."""
    if not tickers_json or not Path(tickers_json).exists():
        return {}
    js = json.load(open(tickers_json, encoding="utf-8"))
    fields = [f.lower() for f in js["fields"]]
    rows = [dict(zip(fields, r)) for r in js["data"]]
    return {str(r["classid"]).upper(): str(r["symbol"]).upper() for r in rows
            if re.fullmatch(r"[A-Z]{1,4}", str(r["symbol"]).upper())}


# ---------------------------------------------------------------- 2. name matching

def match_nodes(nodes, series):
    """Match graph nodes to N-PORT series by normalized name (exact, never fuzzy).

    nodes: DataFrame with node_id, name and (optionally) series_id from nodes.csv.
    When several series share a normalized name, the node's own series_id decides; if that's
    missing the node is left unmatched rather than guessed. Returns one row per node.
    """
    by_name = series.groupby("NAME_KEY")["SERIES_ID"].apply(set).to_dict()
    rows = []
    for r in nodes.itertuples(index=False):
        key = normalize_name(r.name)
        cands = by_name.get(key, set())
        sid = getattr(r, "series_id", None)
        if sid in cands:
            match, how = sid, "name (series_id confirms)"
        elif len(cands) == 1:
            match, how = next(iter(cands)), "name"
        elif len(cands) > 1:
            match, how = None, f"ambiguous: {len(cands)} series named '{r.name}'"
        else:
            match, how = None, "no N-PORT series with this name"
        rows.append({"node": r.node_id, "name": r.name, "name_key": key, "series_id": match, "match": how})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 3. share class choice

def choose_classes(returns, series_ids, etf_classes):
    """One class per fund. Prefer an ETF class (known from the ticker file); otherwise the class with the
    most months of data; ties broken by CLASS_ID. Returns DataFrame SERIES_ID, CLASS_ID, MONTHS, REASON, N_CLASSES."""
    months = (returns[returns["SERIES_ID"].isin(series_ids)]
              .groupby(["SERIES_ID", "CLASS_ID"]).size().rename("MONTHS").reset_index())
    months["IS_ETF_CLASS"] = months["CLASS_ID"].isin(etf_classes)
    rows = []
    for sid, g in months.groupby("SERIES_ID"):
        etf = g[g["IS_ETF_CLASS"]]
        pool = etf if len(etf) else g
        best = pool.sort_values(["MONTHS", "CLASS_ID"], ascending=[False, True]).iloc[0]
        if len(etf):
            reason = f"ETF class (ticker {etf_classes[best['CLASS_ID']]})"
        elif len(g) > 1:
            reason = "most months (no ETF class identified)"
        else:
            reason = "only class"
        rows.append({"SERIES_ID": sid, "CLASS_ID": best["CLASS_ID"], "MONTHS": int(best["MONTHS"]),
                     "REASON": reason, "N_CLASSES": len(g)})
    return pd.DataFrame(rows, columns=["SERIES_ID", "CLASS_ID", "MONTHS", "REASON", "N_CLASSES"])


# ---------------------------------------------------------------- 4. Sharpe ratio and 5. scaling

def sharpe_raw(monthly_returns, risk_free_annual=0.0):
    """Annualized Sharpe-style ratio: sqrt(12) * mean(excess) / std(excess, ddof=1).
    Returns None if the standard deviation is 0 (or there are fewer than 2 returns)."""
    x = [r - risk_free_annual / 12.0 for r in monthly_returns]
    n = len(x)
    if n < 2:
        return None
    mean = sum(x) / n
    std = math.sqrt(sum((r - mean) ** 2 for r in x) / (n - 1))
    if std == 0:
        return None
    return math.sqrt(12) * mean / std


def scale_weights(raw):
    """Min-max scale {etf: sharpe_raw or None} into [0.01, 1]. None (insufficient data) -> 0.01."""
    vals = [v for v in raw.values() if v is not None]
    lo, hi = (min(vals), max(vals)) if vals else (0.0, 0.0)
    out = {}
    for k, v in raw.items():
        if v is None:
            out[k] = MIN_WEIGHT
        elif hi == lo:
            out[k] = 1.0
        else:
            out[k] = MIN_WEIGHT + (1 - MIN_WEIGHT) * (v - lo) / (hi - lo)
    return out


def compute_weights(nodes, returns, series, etf_classes, min_months=24, risk_free_annual=0.0):
    """Run steps 2-5 for the graph's nodes. Returns (weights, unmatched, class_choice) DataFrames;
    weights has one row per node with sharpe_raw, weight, months and data flag."""
    matched = match_nodes(nodes, series)
    unmatched = matched[matched["series_id"].isna()]
    classes = choose_classes(returns, set(matched["series_id"].dropna()), etf_classes)
    chosen = dict(zip(classes["SERIES_ID"], classes["CLASS_ID"]))
    by_class = returns.sort_values("MONTH").groupby(["SERIES_ID", "CLASS_ID"])["RET"].apply(list).to_dict()

    rows, raw = [], {}
    for r in matched.itertuples(index=False):
        sid = r.series_id
        cls = chosen.get(sid) if sid else None
        rets = by_class.get((sid, cls), []) if cls else []
        if sid is None:
            flag, s = "insufficient: unmatched", None
        elif not rets:
            flag, s = "insufficient: no monthly returns", None
        elif len(rets) < min_months:
            flag, s = f"insufficient: {len(rets)} < {min_months} months", None
        else:
            s = sharpe_raw(rets, risk_free_annual)
            flag = "ok" if s is not None else "insufficient: zero std"
        raw[r.node] = s
        rows.append({"node": r.node, "name": r.name, "series_id": sid, "match": r.match, "class_id": cls,
                     "months": len(rets), "sharpe_raw": s, "data_flag": flag})
    weights = pd.DataFrame(rows)
    w = scale_weights(raw)
    weights["weight"] = weights["node"].map(w)
    weights["has_data"] = weights["data_flag"].eq("ok")
    class_choice = classes.rename(columns=str.lower)
    node_of = dict(zip(matched["series_id"], matched["node"]))
    class_choice.insert(0, "node", class_choice["series_id"].map(node_of))
    return weights, unmatched, class_choice
