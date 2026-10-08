"""
Build NetworkX ETF-similarity graphs from an unzipped SEC Form N-PORT quarterly data set.

Graphs produced (nodes = ETFs, node attribute net_assets = AUM proxy):
  jaccard   : |S_A ∩ S_B| / |S_A ∪ S_B|                  (baseline, ignores weights)
  overlap   : sum_i min(w_A,i, w_B,i)                     (weighted holdings overlap)
  corr      : Pearson correlation of returns, edge if rho > threshold (needs --returns-csv)

ETFs are identified without Form N-CEN: either an explicit ticker list mapped to series IDs through
SEC company_tickers_mf.json, or the series-name heuristic (name contains "ETF").

Run `python graph_building/nport_to_graphs.py --help` for every option.
"""

import argparse
import csv
import json
import pickle
import re
import sys
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy import sparse

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

BAD_IDS = {"", "N/A", "NA", "NONE", "NULL", "000000000", "0", "-", "XXXXXXXXX", "999999999"}
CASH_LIKE_ASSET_CATS = {"STIV"}
EQUITY_ASSET_CATS = {"EC", "EP"}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def find_table(root, name, required=True):
    root = Path(root)
    target = f"{name}.tsv".lower()
    hits = [p for p in root.rglob("*") if p.is_file() and p.name.lower() == target]
    if not hits:
        if required:
            sys.exit(f"ERROR: could not find {name}.tsv anywhere under {root.resolve()}.\n"
                     f"Point --nport-dir at the folder you unzipped (the one containing the .tsv files).")
        return None
    return sorted(hits, key=lambda p: len(p.parts))[0]


def _normalize(df, columns):
    df.columns = [c.strip().upper() for c in df.columns]
    for c in columns:
        if c not in df.columns:
            df[c] = pd.NA
    return df


def read_tsv(path, columns, chunksize=None, quoted=False):
    wanted = set(columns)
    reader = pd.read_csv(
        path,
        sep="\t",
        dtype=str,
        usecols=lambda c: c.strip().upper() in wanted,
        quoting=csv.QUOTE_MINIMAL if quoted else csv.QUOTE_NONE,
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8",
        encoding_errors="replace",
        on_bad_lines="warn",
        chunksize=chunksize,
        engine="c",
    )
    if chunksize is None:
        return _normalize(reader, columns)
    return (_normalize(chunk, columns) for chunk in reader)


def upper_cols(df):
    return df


def to_date(series):
    s = series.astype("string").str.strip()
    out = pd.to_datetime(s, format="%d-%b-%Y", errors="coerce")
    rest = out.isna() & s.notna()
    if rest.any():
        out.loc[rest] = pd.to_datetime(s[rest], format="mixed", errors="coerce")
    return out


def to_num(series):
    return pd.to_numeric(series, errors="coerce")


def clean_id(series, length):
    s = series.astype("string").str.strip().str.upper()
    ok = s.str.len().eq(length) & s.str.isalnum().fillna(False) & ~s.isin(BAD_IDS)
    ok &= ~s.str.fullmatch(r"0+").fillna(False)
    return s.where(ok)


# ---------------------------------------------------------------- ticker map (SEC company_tickers_mf.json)

def load_tickers_json(path):
    with open(path, encoding="utf-8") as f:
        js = json.load(f)
    fields = [x.lower() for x in js["fields"]]
    df = pd.DataFrame(js["data"], columns=fields)
    df["seriesid"] = df["seriesid"].astype(str).str.upper()
    df["symbol"] = df["symbol"].astype(str).str.upper()
    # Exchange-listed share classes have 1-4 letter tickers; mutual fund classes have 5 letters ending in X.
    df["exchange_style"] = df["symbol"].str.fullmatch(r"[A-Z]{1,4}")
    return df


def series_ticker_map(tickers_df):
    """One ticker per series: its exchange-style ticker (shortest, then alphabetical), else its only ticker."""
    ex = tickers_df[tickers_df["exchange_style"]]
    ex = ex.assign(n=ex["symbol"].str.len()).sort_values(["seriesid", "n", "symbol"]).drop_duplicates("seriesid")
    out = dict(zip(ex["seriesid"], ex["symbol"]))
    counts = tickers_df.groupby("seriesid")["symbol"].transform("size")
    for sid, sym in zip(tickers_df.loc[counts.eq(1), "seriesid"], tickers_df.loc[counts.eq(1), "symbol"]):
        out.setdefault(sid, sym)
    return out


# ---------------------------------------------------------------- N-PORT

def load_fund_universe(args):
    q = args.quoted
    sub = upper_cols(read_tsv(find_table(args.nport_dir, "SUBMISSION"),
                              ["ACCESSION_NUMBER", "SUB_TYPE", "REPORT_DATE", "FILING_DATE"], quoted=q))
    fri = upper_cols(read_tsv(find_table(args.nport_dir, "FUND_REPORTED_INFO"),
                              ["ACCESSION_NUMBER", "SERIES_NAME", "SERIES_ID", "SERIES_LEI", "TOTAL_ASSETS", "NET_ASSETS"], quoted=q))
    reg = upper_cols(read_tsv(find_table(args.nport_dir, "REGISTRANT"),
                              ["ACCESSION_NUMBER", "CIK", "REGISTRANT_NAME"], quoted=q))
    funds = fri.merge(sub, on="ACCESSION_NUMBER", how="left").merge(reg, on="ACCESSION_NUMBER", how="left")
    log(f"N-PORT: {len(sub):,} submissions, {len(funds):,} fund-report rows")

    funds["SUB_TYPE"] = funds["SUB_TYPE"].fillna("").str.upper().str.strip()
    funds = funds[funds["SUB_TYPE"].str.startswith("NPORT-P")]
    funds["SERIES_ID"] = funds["SERIES_ID"].str.strip().str.upper()
    funds = funds[funds["SERIES_ID"].notna() & funds["SERIES_ID"].str.startswith("S")]
    funds["REPORT_DATE"] = to_date(funds["REPORT_DATE"])
    funds["FILING_DATE"] = to_date(funds["FILING_DATE"])
    funds["NET_ASSETS"] = to_num(funds["NET_ASSETS"])
    funds["TOTAL_ASSETS"] = to_num(funds["TOTAL_ASSETS"])

    if args.report_date:
        want = pd.Timestamp(args.report_date)
        funds = funds[funds["REPORT_DATE"].eq(want)]
        log(f"Kept filings with REPORT_DATE == {want.date()}: {len(funds):,}")

    funds = funds.sort_values(["SERIES_ID", "REPORT_DATE", "FILING_DATE", "ACCESSION_NUMBER"])
    funds = funds.drop_duplicates("SERIES_ID", keep="last")
    log(f"Latest report per series (amendments supersede originals): {len(funds):,} series")
    return funds


def choose_etfs(funds, args):
    tickers_df = load_tickers_json(args.tickers_json) if args.tickers_json else None
    series_ticker = series_ticker_map(tickers_df) if tickers_df is not None else {}

    wanted = None
    if args.etf_tickers or args.etf_list:
        wanted = [t.strip().upper() for t in (args.etf_tickers or []) if t.strip()]
        if args.etf_list:
            wanted += [ln.split(",")[0].strip().upper() for ln in Path(args.etf_list).read_text().splitlines()
                       if ln.strip() and not ln.startswith("#")]
        sym_to_series = {}
        if tickers_df is not None:
            for s, sid in zip(tickers_df["symbol"], tickers_df["seriesid"]):
                sym_to_series.setdefault(s, sid)
        mapped = {t: sym_to_series.get(t) for t in wanted}
        missing = [t for t, s in mapped.items() if s is None]
        if missing:
            log(f"WARNING: no series ID found for tickers {missing} (not in --tickers-json; e.g. SPY is a unit investment trust and files no N-PORT)")
        series_to_ticker = {s: t for t, s in mapped.items() if s is not None}
        sel = funds[funds["SERIES_ID"].isin(series_to_ticker)].copy()
        sel["TICKER"] = sel["SERIES_ID"].map(series_to_ticker)
        not_in_nport = sorted(set(series_to_ticker.values()) - set(sel["TICKER"]))
        if not_in_nport:
            log(f"WARNING: these tickers have no N-PORT filing in this data set: {not_in_nport}")
        source = "explicit ticker list"
    elif args.all_etfs:
        if tickers_df is None:
            sys.exit("ERROR: --all-etfs needs --tickers-json data/company_tickers_mf.json")
        listed = set(tickers_df.loc[tickers_df["exchange_style"], "seriesid"])
        by_ticker = funds["SERIES_ID"].isin(listed)
        by_name = funds["SERIES_NAME"].fillna("").str.contains(r"\bETF\b", flags=re.I)
        sel = funds[by_ticker | by_name].copy()
        log(f"--all-etfs: {int(by_ticker.sum()):,} series with an exchange-style ticker, "
            f"{int(by_name.sum()):,} with 'ETF' in the name, {len(sel):,} combined")
        source = "exchange-style ticker in company_tickers_mf.json or 'ETF' in series name"
    elif args.etf_name_heuristic:
        sel = funds[funds["SERIES_NAME"].fillna("").str.contains(r"\bETF\b", flags=re.I)].copy()
        source = "series name contains 'ETF' (heuristic)"
    elif args.all_funds:
        sel = funds.copy()
        source = "all N-PORT funds (not just ETFs)"
    else:
        sys.exit("ERROR: N-PORT has no ETF flag. Tell the script which funds are ETFs with one of:\n"
                 "  --all-etfs                     (+ --tickers-json; every ETF, no N-CEN needed)\n"
                 "  --etf-tickers XLK VGT QQQ ...  (+ --tickers-json to map tickers)\n"
                 "  --etf-name-heuristic           (series name contains 'ETF')\n"
                 "  --all-funds                    (every fund)")

    if "TICKER" not in sel.columns:
        sel["TICKER"] = sel["SERIES_ID"].map(series_ticker)
    log(f"ETF universe from {source}: {len(sel):,} series")

    if args.min_net_assets:
        sel = sel[sel["NET_ASSETS"].fillna(0) >= args.min_net_assets]
        log(f"After net assets >= {args.min_net_assets:,.0f}: {len(sel):,}")
    if args.top_n and not wanted and len(sel) > args.top_n:
        sel = sel.sort_values("NET_ASSETS", ascending=False).head(args.top_n)
        log(f"Kept the {args.top_n} largest by NET_ASSETS (change with --top-n, 0 = all)")
    if sel.empty:
        sys.exit("ERROR: no ETFs selected. Check your filters.")
    return sel.reset_index(drop=True), source


def load_holdings(sel, args):
    q = args.quoted
    accs = set(sel["ACCESSION_NUMBER"])
    cols = ["ACCESSION_NUMBER", "HOLDING_ID", "ISSUER_NAME", "ISSUER_LEI", "ISSUER_TITLE", "ISSUER_CUSIP",
            "CURRENCY_VALUE", "PERCENTAGE", "PAYOFF_PROFILE", "ASSET_CAT", "ISSUER_TYPE", "INVESTMENT_COUNTRY",
            "DERIVATIVE_CAT"]
    path = find_table(args.nport_dir, "FUND_REPORTED_HOLDING")
    log(f"Scanning {path.name} ({path.stat().st_size / 1e9:.2f} GB) in chunks ...")
    parts, n = [], 0
    for chunk in read_tsv(path, cols, chunksize=args.chunksize, quoted=q):
        chunk = upper_cols(chunk)
        n += len(chunk)
        parts.append(chunk[chunk["ACCESSION_NUMBER"].isin(accs)])
        print(f"\r  rows scanned: {n:,}", end="", flush=True)
    print()
    h = pd.concat(parts, ignore_index=True)
    for c in cols:
        if c not in h.columns:
            h[c] = pd.NA
    log(f"Holdings rows for selected ETFs: {len(h):,}")

    hold_ids = set(h["HOLDING_ID"])
    id_path = find_table(args.nport_dir, "IDENTIFIERS", required=False)
    if id_path is not None:
        log(f"Scanning {id_path.name} for ISIN/ticker ...")
        ids = []
        for chunk in read_tsv(id_path, ["HOLDING_ID", "IDENTIFIER_ISIN", "IDENTIFIER_TICKER"], chunksize=args.chunksize, quoted=q):
            chunk = upper_cols(chunk)
            ids.append(chunk[chunk["HOLDING_ID"].isin(hold_ids)])
        ids = pd.concat(ids, ignore_index=True)
        ids["IDENTIFIER_ISIN"] = clean_id(ids["IDENTIFIER_ISIN"], 12)
        ids = ids.sort_values("IDENTIFIER_ISIN", na_position="last").drop_duplicates("HOLDING_ID")
        h = h.merge(ids, on="HOLDING_ID", how="left")
    else:
        h["IDENTIFIER_ISIN"] = pd.NA
        h["IDENTIFIER_TICKER"] = pd.NA

    if not args.keep_cash_like:
        sl_path = find_table(args.nport_dir, "SECURITIES_LENDING", required=False)
        if sl_path is not None:
            coll = []
            for chunk in read_tsv(sl_path, ["HOLDING_ID", "IS_CASH_COLLATERAL", "IS_NON_CASH_COLLATERAL"], chunksize=args.chunksize, quoted=q):
                chunk = upper_cols(chunk)
                chunk = chunk[chunk["HOLDING_ID"].isin(hold_ids)]
                flag = chunk["IS_CASH_COLLATERAL"].fillna("").str.upper().eq("Y") | \
                       chunk["IS_NON_CASH_COLLATERAL"].fillna("").str.upper().eq("Y")
                coll.append(chunk.loc[flag, "HOLDING_ID"])
            h["IS_LENDING_COLLATERAL"] = h["HOLDING_ID"].isin(set(pd.concat(coll)) if coll else set())
        else:
            h["IS_LENDING_COLLATERAL"] = False
    else:
        h["IS_LENDING_COLLATERAL"] = False
    return h


def build_weights(h, sel, args):
    h = h.copy()
    n0 = len(h)
    drops = {}

    is_deriv = h["DERIVATIVE_CAT"].notna() & ~h["DERIVATIVE_CAT"].fillna("").str.upper().isin({"N/A", "NA"})
    if not args.keep_derivatives:
        drops["derivatives"] = int(is_deriv.sum())
        h = h[~is_deriv]
    is_short = h["PAYOFF_PROFILE"].fillna("").str.strip().str.upper().eq("SHORT")
    drops["short positions"] = int(is_short.sum())
    h = h[~is_short]
    if not args.keep_cash_like:
        cash = h["ASSET_CAT"].fillna("").str.upper().isin(CASH_LIKE_ASSET_CATS) | h["IS_LENDING_COLLATERAL"]
        drops["cash-like / sec-lending collateral"] = int(cash.sum())
        h = h[~cash]
    if args.equity_only:
        eq = h["ASSET_CAT"].fillna("").str.upper().isin(EQUITY_ASSET_CATS)
        drops["non-equity (equity-only)"] = int((~eq).sum())
        h = h[eq]

    na_map = dict(zip(sel["ACCESSION_NUMBER"], sel["NET_ASSETS"]))
    pct = to_num(h["PERCENTAGE"])
    val = to_num(h["CURRENCY_VALUE"])
    na = h["ACCESSION_NUMBER"].map(na_map)
    pct_sums = pct.groupby(h["ACCESSION_NUMBER"]).sum()
    scale = 100.0 if pct_sums.median() > 2 else 1.0
    w = pct / scale
    from_value = w.isna() & val.notna() & (na > 0)
    w = w.where(~from_value, val / na)
    h["W"] = w
    bad = h["W"].isna() | (h["W"] <= 0)
    drops["missing / non-positive weight"] = int(bad.sum())
    h = h[~bad]
    log(f"PERCENTAGE column interpreted as {'percent (÷100)' if scale == 100 else 'fraction'}; "
        f"{int(from_value.sum()):,} weights backfilled from value / net assets")
    for k, v in drops.items():
        log(f"  dropped {v:,} rows: {k}")
    log(f"  kept {len(h):,} of {n0:,} holding rows")

    cusip = clean_id(h["ISSUER_CUSIP"], 9)
    isin = h["IDENTIFIER_ISIN"].astype("string")
    cusip_from_isin = isin.where(isin.str[:2].isin(["US", "CA"])).str[2:11]
    cusip = cusip.fillna(cusip_from_isin)
    lei = clean_id(h["ISSUER_LEI"], 20)
    name = ("NAME:" + h["ISSUER_NAME"].fillna("").str.upper().str.replace(r"[^A-Z0-9 ]", "", regex=True)
            .str.replace(r"\s+", " ", regex=True).str.strip())
    title = h["ISSUER_TITLE"].fillna("").str.upper().str.replace(r"\s+", " ", regex=True).str.strip()

    if args.security_key == "issuer":
        key = ("CUSIP6:" + cusip.str[:6]).fillna("LEI:" + lei).fillna(name)
    else:
        key = ("CUSIP:" + cusip).fillna("ISIN:" + isin).fillna(name + "|" + title)
    h["SECURITY_KEY"] = key
    log(f"Security key = {args.security_key}: "
        f"{key.str.startswith(('CUSIP', 'ISIN', 'LEI')).mean():.1%} of rows matched on an identifier, rest on name")

    agg = (h.groupby(["ACCESSION_NUMBER", "SECURITY_KEY"], as_index=False)
             .agg(W=("W", "sum"), ISSUER_NAME=("ISSUER_NAME", "first"), ASSET_CAT=("ASSET_CAT", "first"),
                  TICKER_HELD=("IDENTIFIER_TICKER", "first")))
    coverage = agg.groupby("ACCESSION_NUMBER")["W"].sum()
    if not args.no_renormalize:
        agg["W"] = agg["W"] / agg["ACCESSION_NUMBER"].map(coverage)
    return agg, coverage


# ---------------------------------------------------------------- similarity

def similarity_matrices(agg, node_acc):
    fidx = {a: i for i, a in enumerate(node_acc)}
    agg = agg[agg["ACCESSION_NUMBER"].isin(fidx)]
    keys = agg["SECURITY_KEY"].astype("category")
    rows = agg["ACCESSION_NUMBER"].map(fidx).to_numpy()
    cols = keys.cat.codes.to_numpy()
    vals = agg["W"].to_numpy(dtype=float)
    n, s = len(node_acc), len(keys.cat.categories)
    W = sparse.csr_matrix((vals, (rows, cols)), shape=(n, s))
    B = (W > 0).astype(np.float64)

    inter = (B @ B.T).toarray()
    size = np.asarray(B.sum(axis=1)).ravel()
    union = size[:, None] + size[None, :] - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        jac = np.where(union > 0, inter / union, 0.0)

    log(f"Computing weighted overlap for {n} ETFs x {s:,} securities ...")
    ov = np.zeros((n, n))
    Wc = W.tocsc()
    for j in range(s):
        lo, hi = Wc.indptr[j], Wc.indptr[j + 1]
        if hi - lo < 2:
            continue
        r = Wc.indices[lo:hi]
        v = Wc.data[lo:hi]
        ov[np.ix_(r, r)] += np.minimum.outer(v, v)
    rowsum = np.asarray(W.sum(axis=1)).ravel()
    np.fill_diagonal(ov, rowsum)
    smax = rowsum[:, None] + rowsum[None, :] - ov
    with np.errstate(divide="ignore", invalid="ignore"):
        wjac = np.where(smax > 0, ov / smax, 0.0)
    return {"jaccard": jac, "overlap": ov, "weighted_jaccard": wjac, "shared": inter, "n_holdings": size}


def correlation_matrix(node_tickers, args):
    df = pd.read_csv(args.returns_csv)
    date_col = df.columns[0]
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df = df.dropna(subset=[date_col]).set_index(date_col).sort_index()
    df.columns = [str(c).strip().upper() for c in df.columns]
    df = df.apply(pd.to_numeric, errors="coerce")
    if args.corr_start:
        df = df[df.index >= pd.Timestamp(args.corr_start)]
    if args.corr_end:
        df = df[df.index <= pd.Timestamp(args.corr_end)]
    rets = df if args.returns_are_returns else df.pct_change(fill_method=None)
    if args.log_returns and not args.returns_are_returns:
        rets = np.log1p(rets)
    n = len(node_tickers)
    rho = np.full((n, n), np.nan)
    have = [i for i, t in enumerate(node_tickers) if t and t in rets.columns]
    missing = [t for t in node_tickers if not t or t not in rets.columns]
    if missing:
        log(f"WARNING: no return series for {len(missing)} ETFs (they are left out of the corr graph): "
            f"{missing[:15]}{' ...' if len(missing) > 15 else ''}")
    if have:
        sub = rets[[node_tickers[i] for i in have]]
        c = sub.corr(min_periods=args.min_obs).to_numpy()
        rho[np.ix_(have, have)] = c
        log(f"Correlation window: {sub.dropna(how='all').index.min().date()} .. "
            f"{sub.dropna(how='all').index.max().date()}, {len(sub.dropna(how='all')):,} observations")
    return rho, set(have)


# ---------------------------------------------------------------- graphs and output

def make_graph(nodes_df, sims, metric, threshold, keep_idx=None):
    G = nx.Graph(metric=metric, threshold=float(threshold))
    idx = list(range(len(nodes_df))) if keep_idx is None else sorted(keep_idx)
    for i in idx:
        r = nodes_df.iloc[i]
        G.add_node(r["node_id"], **{k: (r[k].item() if hasattr(r[k], "item") else r[k])
                                    for k in NODE_ATTRS if pd.notna(r[k])})
    M = sims[metric]
    ids = nodes_df["node_id"].to_numpy()
    idx_arr = np.array(idx, dtype=int)
    if len(idx_arr) > 1:
        a, b = np.triu_indices(len(idx_arr), k=1)
        I, J = idx_arr[a], idx_arr[b]
        vals = M[I, J]
        hit = np.isfinite(vals) & (vals > threshold)
        I, J, vals = I[hit], J[hit], vals[hit]
        extra = {"jaccard": sims["jaccard"][I, J], "overlap": sims["overlap"][I, J],
                 "weighted_jaccard": sims["weighted_jaccard"][I, J]}
        shared = sims["shared"][I, J].astype(int)
        corr = sims["corr"][I, J] if "corr" in sims else None
        for k in range(len(I)):
            attrs = {"weight": float(vals[k]), "jaccard": float(extra["jaccard"][k]),
                     "overlap": float(extra["overlap"][k]), "weighted_jaccard": float(extra["weighted_jaccard"][k]),
                     "shared_holdings": int(shared[k])}
            if corr is not None and np.isfinite(corr[k]):
                attrs["corr"] = float(corr[k])
            G.add_edge(ids[I[k]], ids[J[k]], **attrs)
    return G


MAX_DRAWN_EDGES = 3000
SMALL_GRAPH = 150  # at or below this many ETFs every node is labeled and isolates are drawn
ZOOM_TOP = 100     # large graphs also get a figure of the subgraph on the ZOOM_TOP largest ETFs
NODE_ATTRS = ["series_id", "ticker", "name", "registrant", "cik", "accession", "report_date",
              "net_assets", "total_assets", "num_holdings", "weight_coverage"]


def _drawn_edges(G):
    """Edges to draw and lay out: all of them, or for big graphs a maximum spanning forest (keeps every
    connected ETF attached) plus the strongest remaining edges up to MAX_DRAWN_EDGES."""
    if G.number_of_edges() <= MAX_DRAWN_EDGES:
        return list(G.edges(data="weight"))
    keep = {}
    for u, v, d in nx.maximum_spanning_edges(G, weight="weight", data=True):
        keep[frozenset((u, v))] = (u, v, d["weight"])
    budget = max(MAX_DRAWN_EDGES, len(keep))
    for u, v, w in sorted(G.edges(data="weight"), key=lambda e: -e[2]):
        if len(keep) >= budget:
            break
        keep.setdefault(frozenset((u, v)), (u, v, w))
    return list(keep.values())


def _component_layout(H):
    """Lay out each connected component on its own (Kamada-Kawai up to 12 nodes, spring above; KK draws large cliques as rings),
    then shelf-pack the components left to right, largest first, in boxes sized by sqrt(#nodes).
    Returns positions scaled to x in [-1, 1] with the top at y = 1."""
    comps = sorted(nx.connected_components(H), key=len, reverse=True)
    sides = [np.sqrt(len(c)) for c in comps]
    width = max(max(sides), 1.6 * np.sqrt(sum(a * a for a in sides)))
    pos, x, y, row_h = {}, 0.0, 0.0, 0.0
    for comp, side in zip(comps, sides):
        sub = H.subgraph(comp)
        if len(comp) == 2:
            u, v = sorted(comp)
            local = {u: np.array([-1.0, 0.0]), v: np.array([1.0, 0.0])}
        elif len(comp) <= 12:
            local = nx.kamada_kawai_layout(sub, weight=None)
        else:
            local = nx.spring_layout(sub, seed=42, k=2.0 / np.sqrt(len(comp)), weight="weight",
                                     iterations=200 if len(comp) <= 500 else 60)
        xy = np.array(list(local.values()))
        c, r = xy.mean(axis=0), np.abs(xy - xy.mean(axis=0)).max() or 1.0
        if x > 0 and x + side > width:
            x, y, row_h = 0.0, y - row_h, 0.0
        for v, p in local.items():
            pos[v] = np.array([x + side / 2, y - side / 2]) + 0.42 * side * (p - c) / r
        x += side
        row_h = max(row_h, side)
    xy = np.array(list(pos.values()))
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    scale = 2.0 / max(hi[0] - lo[0], 1e-9)
    return {v: np.array([(p[0] - lo[0]) * scale - 1, 1 - (hi[1] - p[1]) * scale]) for v, p in pos.items()}


def draw_graph(G, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    n = G.number_of_nodes()
    if n == 0:
        return
    small = n <= SMALL_GRAPH
    isolates = list(nx.isolates(G))
    linked = [v for v in G.nodes if G.degree(v) > 0]
    drawn = _drawn_edges(G)

    # layout: connected ETFs by spring layout; isolated ETFs in a labeled strip underneath (small graphs)
    # or left out of the picture (large graphs, count shown in the title)
    pos = _component_layout(G.subgraph(linked)) if linked else {}
    shown_isolates = isolates if small else []
    if shown_isolates:
        per_row = 10
        bottom = min(p[1] for p in pos.values()) if pos else 1.35
        top = bottom - 0.35
        for i, v in enumerate(sorted(shown_isolates, key=lambda v: -(G.nodes[v].get("net_assets") or 0))):
            r, c = divmod(i, per_row)
            cols = min(per_row, len(shown_isolates) - r * per_row)
            pos[v] = np.array([-1 + 2 * (c + 0.5) / cols if cols > 1 else 0.0, top - 0.3 * r])
    nodes = [v for v in G.nodes if v in pos]
    if not nodes:
        return

    aum_all = np.array([G.nodes[v].get("net_assets") or 0 for v in G.nodes], dtype=float)
    aum_max = aum_all.max() if aum_all.max() > 0 else 1.0
    aum = np.array([G.nodes[v].get("net_assets") or 0 for v in nodes], dtype=float)
    smax = 2600 if n <= 20 else 900 if n <= SMALL_GRAPH else 400 if n <= 1000 else 120
    smin = smax / 25

    def node_size(a):
        return smin + (smax - smin) * np.sqrt(np.clip(a, 0, None) / aum_max)

    deg = np.array([G.degree(v) for v in nodes])

    fig, ax = plt.subplots(figsize=(15, 11) if small else (18, 14))
    ws = np.array([w for _, _, w in drawn]) if drawn else np.array([])
    if len(ws):
        wn = (ws - ws.min()) / (ws.max() - ws.min()) if ws.max() > ws.min() else np.ones_like(ws)
        nx.draw_networkx_edges(G, pos, ax=ax, edgelist=[(u, v) for u, v, _ in drawn],
                               width=(0.6 + 3.5 * wn) if small else (0.2 + 1.2 * wn),
                               alpha=0.45 if small else 0.12, edge_color="#6b6b6b")
    sc = nx.draw_networkx_nodes(G, pos, ax=ax, nodelist=nodes, node_size=node_size(aum), node_color=deg,
                                cmap="viridis", vmin=0, vmax=max(1, deg.max()), edgecolors="black",
                                linewidths=0.6 if small else 0.2)
    order = np.argsort(-aum)
    label_nodes = nodes if small else [nodes[i] for i in order[:40]]
    lbl_pos = {v: pos[v] + np.array([0, 0.0 if small else 0.03]) for v in label_nodes}
    texts = nx.draw_networkx_labels(G, lbl_pos, labels={v: str(v) for v in label_nodes},
                                    font_size=9 if small else 7, font_weight="bold", ax=ax)
    for t in texts.values():
        t.set_bbox(dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))
    if 0 < len(drawn) <= 15 and small:
        nx.draw_networkx_edge_labels(G, pos, ax=ax, font_size=7, rotate=False,
                                     edge_labels={(u, v): f"{w:.2f}" for u, v, w in drawn},
                                     bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.8))
    if shown_isolates and linked:
        ax.axhline(top + 0.18, color="#bbbbbb", lw=0.8, ls="--")
        ax.text(-1.0, top + 0.13, f"No edge above threshold ({len(shown_isolates)})", fontsize=9, color="#555555", va="top")

    cbar = fig.colorbar(sc, ax=ax, shrink=0.45, anchor=(0.0, 1.0), pad=0.02)
    cbar.set_label("Degree (similar ETFs above threshold)")
    if deg.max() <= 12:
        cbar.set_ticks(range(int(deg.max()) + 1))
    ref = [a for a in [1e9, 10e9, 100e9, 1000e9] if a <= aum_max] or [aum_max]
    handles = [Line2D([], [], marker="o", linestyle="", markerfacecolor="lightgray", markeredgecolor="black",
                      markersize=np.sqrt(node_size(a)), label=f"${a / 1e9:,.0f}B") for a in ref]
    ax.legend(handles=handles, title="Node size = net assets", loc="lower left", bbox_to_anchor=(1.01, 0.0),
              labelspacing=2.8, borderpad=1.4, handletextpad=2.4, frameon=False)

    notes = []
    if not small and isolates:
        notes.append(f"{len(isolates):,} isolated ETFs not drawn")
    if len(drawn) < G.number_of_edges():
        notes.append(f"{len(drawn):,} of {G.number_of_edges():,} edges drawn (spanning forest + strongest)")
    if not small:
        notes.append("labels: 40 largest")
    sub = f"{n:,} ETFs, {G.number_of_edges():,} edges, density {nx.density(G):.3f}, {len(isolates):,} isolated"
    ax.set_title(f"{title}\n{sub}" + (f"\n{'; '.join(notes)}" if notes else ""), fontsize=13)
    ax.axis("off")
    ax.margins(0.06)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def fmt_thr(t):
    return f"{t:g}".replace(".", "p").replace("-", "m")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--nport-dir", required=True, help="unzipped N-PORT quarterly folder (e.g. 2026q2_nport)")
    p.add_argument("--out-dir", default="output", help="where results are written (default: ./output)")
    g = p.add_argument_group("which funds are ETFs")
    g.add_argument("--tickers-json", help="SEC company_tickers_mf.json (maps tickers <-> series IDs)")
    g.add_argument("--etf-tickers", nargs="+", help="only these ETF tickers, e.g. --etf-tickers XLK VGT QQQ")
    g.add_argument("--etf-list", help="text file with one ETF ticker per line")
    g.add_argument("--all-etfs", action="store_true",
                   help="every ETF: series with a 1-4 letter exchange ticker in --tickers-json, or 'ETF' in the name")
    g.add_argument("--etf-name-heuristic", action="store_true", help="treat series whose name contains 'ETF' as ETFs")
    g.add_argument("--all-funds", action="store_true", help="use every fund in the file, not just ETFs")
    g.add_argument("--report-date", help="only use filings with this REPORT_DATE, e.g. 2026-03-31")
    g.add_argument("--min-net-assets", type=float, default=0, help="drop ETFs smaller than this many USD")
    g.add_argument("--top-n", type=int, default=500, help="keep the N largest ETFs (0 = all; ignored with ticker lists)")
    h = p.add_argument_group("holdings and weights")
    h.add_argument("--security-key", choices=["security", "issuer"], default="security",
                   help="security = match on CUSIP/ISIN (GOOG != GOOGL); issuer = match on issuer (GOOG == GOOGL)")
    h.add_argument("--equity-only", action="store_true", help="keep only equity holdings (ASSET_CAT EC/EP)")
    h.add_argument("--keep-derivatives", action="store_true", help="keep derivative rows (dropped by default)")
    h.add_argument("--keep-cash-like", action="store_true",
                   help="keep money-market/STIV and securities-lending collateral (dropped by default)")
    h.add_argument("--no-renormalize", action="store_true", help="use raw %% of net assets instead of rescaling to sum 1")
    t = p.add_argument_group("graph thresholds (an edge exists when similarity > threshold)")
    t.add_argument("--jaccard-thresholds", type=float, nargs="+", default=[0.1, 0.2, 0.3])
    t.add_argument("--overlap-thresholds", type=float, nargs="+", default=[0.2, 0.3, 0.5])
    t.add_argument("--corr-thresholds", type=float, nargs="+", default=[0.8, 0.9, 0.95])
    c = p.add_argument_group("return correlation graph (optional)")
    c.add_argument("--returns-csv", help="wide CSV: first column date, one column per ETF ticker (prices by default)")
    c.add_argument("--returns-are-returns", action="store_true", help="CSV already holds returns, not prices")
    c.add_argument("--log-returns", action="store_true", help="use log returns computed from prices")
    c.add_argument("--corr-start", help="first date of the correlation window")
    c.add_argument("--corr-end", help="last date of the correlation window")
    c.add_argument("--min-obs", type=int, default=60, help="minimum overlapping observations per pair")
    o = p.add_argument_group("misc")
    o.add_argument("--no-plots", action="store_true")
    o.add_argument("--chunksize", type=int, default=1_000_000, help="rows per chunk when scanning big TSVs")
    o.add_argument("--quoted", action="store_true", help="parse TSV fields as quoted (only if parsing errors appear)")
    args = p.parse_args()

    out = Path(args.out_dir)
    for sub in ["graphs", "adjacency_lists", "figures"]:
        (out / sub).mkdir(parents=True, exist_ok=True)

    funds = load_fund_universe(args)
    sel, source = choose_etfs(funds, args)
    holdings = load_holdings(sel, args)
    agg, coverage = build_weights(holdings, sel, args)

    sel = sel[sel["ACCESSION_NUMBER"].isin(set(agg["ACCESSION_NUMBER"]))].reset_index(drop=True)
    tick = sel["TICKER"].astype("string")
    dup = tick.duplicated(keep=False)
    sel["node_id"] = tick.where(tick.notna() & ~dup, sel["SERIES_ID"]).astype(str)

    sims = similarity_matrices(agg, list(sel["ACCESSION_NUMBER"]))
    nodes_df = pd.DataFrame({
        "node_id": sel["node_id"],
        "series_id": sel["SERIES_ID"],
        "ticker": sel["TICKER"],
        "name": sel["SERIES_NAME"],
        "registrant": sel["REGISTRANT_NAME"],
        "cik": sel["CIK"],
        "accession": sel["ACCESSION_NUMBER"],
        "report_date": sel["REPORT_DATE"].dt.strftime("%Y-%m-%d"),
        "net_assets": sel["NET_ASSETS"].astype(float),
        "total_assets": sel["TOTAL_ASSETS"].astype(float),
        "num_holdings": sims["n_holdings"].astype(int),
        "weight_coverage": sel["ACCESSION_NUMBER"].map(coverage).astype(float),
    })
    nodes_df.to_csv(out / "nodes.csv", index=False)
    log(f"Report dates used: {nodes_df['report_date'].value_counts().to_dict()}")

    acc_to_node = dict(zip(sel["ACCESSION_NUMBER"], sel["node_id"]))
    agg.assign(etf=agg["ACCESSION_NUMBER"].map(acc_to_node)).dropna(subset=["etf"])[
        ["etf", "SECURITY_KEY", "ISSUER_NAME", "TICKER_HELD", "ASSET_CAT", "W"]
    ].rename(columns={"W": "weight"}).to_csv(out / "holdings_weights.csv", index=False)

    plans = [("jaccard", args.jaccard_thresholds, None), ("overlap", args.overlap_thresholds, None)]
    if args.returns_csv:
        rho, keep = correlation_matrix(list(nodes_df["ticker"].fillna("")), args)
        sims["corr"] = rho
        plans.append(("corr", args.corr_thresholds, keep))

    iu = np.triu_indices(len(nodes_df), k=1)
    pair = pd.DataFrame({"etf_a": nodes_df["node_id"].to_numpy()[iu[0]], "etf_b": nodes_df["node_id"].to_numpy()[iu[1]],
                         "jaccard": sims["jaccard"][iu], "overlap": sims["overlap"][iu],
                         "weighted_jaccard": sims["weighted_jaccard"][iu], "shared_holdings": sims["shared"][iu].astype(int)})
    if "corr" in sims:
        pair["corr"] = sims["corr"][iu]
    pair_path = out / ("pairwise_similarity.csv" if len(pair) < 1_000_000 else "pairwise_similarity.csv.gz")
    pair.to_csv(pair_path, index=False)

    summary = []
    for metric, thresholds, keep in plans:
        for thr in thresholds:
            G = make_graph(nodes_df, sims, metric, thr, keep)
            stem = f"{metric}_t{fmt_thr(thr)}"
            nx.write_graphml(G, out / "graphs" / f"{stem}.graphml")
            with open(out / "graphs" / f"{stem}.gpickle", "wb") as f:
                pickle.dump(G, f, protocol=pickle.HIGHEST_PROTOCOL)
            with open(out / "adjacency_lists" / f"{stem}.json", "w") as f:
                json.dump(nx.to_dict_of_lists(G), f, indent=1)
            degs = [d for _, d in G.degree()]
            summary.append({"graph": stem, "metric": metric, "threshold": thr, "nodes": G.number_of_nodes(),
                            "edges": G.number_of_edges(), "density": round(nx.density(G), 4),
                            "isolated_nodes": nx.number_of_isolates(G),
                            "components": nx.number_connected_components(G) if G.number_of_nodes() else 0,
                            "mean_degree": round(float(np.mean(degs)), 2) if degs else 0,
                            "max_degree": max(degs) if degs else 0})
            if not args.no_plots:
                label = {"jaccard": "Ordinary Jaccard (shared names)",
                         "overlap": "Weighted portfolio overlap  Σ min(w_A, w_B)",
                         "corr": "Positive return correlation ρ"}[metric]
                draw_graph(G, out / "figures" / f"{stem}.png", f"{label}  —  edge if > {thr:g}")
                if G.number_of_nodes() > SMALL_GRAPH:
                    top = sorted(G.nodes, key=lambda v: -(G.nodes[v].get("net_assets") or 0))[:ZOOM_TOP]
                    draw_graph(G.subgraph(top), out / "figures" / f"{stem}_top{ZOOM_TOP}.png",
                               f"{label}  —  edge if > {thr:g}\n{ZOOM_TOP} largest ETFs by net assets (subgraph)")
            log(f"Wrote {stem}: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    pd.DataFrame(summary).to_csv(out / "graph_summary.csv", index=False)
    cfg = vars(args).copy()
    cfg["etf_universe_source"] = source
    with open(out / "run_config.json", "w") as f:
        json.dump(cfg, f, indent=2, default=str)
    print()
    print(pd.DataFrame(summary).to_string(index=False))
    log(f"Done. Results in {out.resolve()}")


if __name__ == "__main__":
    main()
