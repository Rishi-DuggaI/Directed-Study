"""
Download daily adjusted close prices for the ETFs in output/nodes.csv (or a ticker list) from Yahoo Finance
and save them in the wide format nport_to_graphs.py expects for --returns-csv.

    python graph_building/fetch_prices.py --nodes output_all/nodes.csv --start 2025-04-01 --end 2026-03-31 --out data/etf_prices_all.csv

Large lists are downloaded in batches with a pause between them, and batches that hit Yahoo's rate limit are
retried after a longer wait. If --out already exists, tickers already in it are kept and not downloaded again,
so an interrupted run can simply be restarted.
"""

import argparse
import time
from pathlib import Path

import pandas as pd


def download_batch(yf, tickers, start, end):
    data = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False, group_by="column",
                       threads=True)
    if data is None or data.empty:
        return pd.DataFrame()
    if isinstance(data.columns, pd.MultiIndex):
        close = data["Close"]
    else:
        close = data[["Close"]].rename(columns={"Close": tickers[0]})
    return close.dropna(how="all", axis=1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nodes", help="nodes.csv written by nport_to_graphs.py (uses its ticker column)")
    p.add_argument("--tickers", nargs="+", help="or list tickers directly")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--out", default="etf_prices.csv")
    p.add_argument("--batch-size", type=int, default=100)
    p.add_argument("--pause", type=float, default=3.0, help="seconds between batches")
    p.add_argument("--rounds", type=int, default=4, help="passes over still-missing tickers (rate-limit retries)")
    args = p.parse_args()

    import yfinance as yf

    tickers = list(args.tickers or [])
    if args.nodes:
        tickers += pd.read_csv(args.nodes)["ticker"].dropna().astype(str).tolist()
    tickers = sorted(set(t.strip().upper() for t in tickers if t.strip()))
    if not tickers:
        raise SystemExit("No tickers found. Run nport_to_graphs.py with --tickers-json first, or pass --tickers.")

    have = pd.DataFrame()
    if Path(args.out).exists():
        have = pd.read_csv(args.out, index_col=0, parse_dates=True)
        have.columns = [c.upper() for c in have.columns]
        print(f"Resuming: {args.out} already has {have.shape[1]} tickers")
    frames = [have] if not have.empty else []

    todo = [t for t in tickers if t not in set(have.columns)]
    for rnd in range(1, args.rounds + 1):
        if not todo:
            break
        print(f"Round {rnd}: {len(todo)} tickers in batches of {args.batch_size}")
        got = set()
        for i in range(0, len(todo), args.batch_size):
            batch = todo[i:i + args.batch_size]
            close = download_batch(yf, batch, args.start, args.end)
            if not close.empty:
                close.columns = [str(c).upper() for c in close.columns]
                frames.append(close)
                got |= set(close.columns)
            print(f"  {min(i + args.batch_size, len(todo))}/{len(todo)}: +{close.shape[1]} tickers", flush=True)
            time.sleep(args.pause)
        todo = [t for t in todo if t not in got]
        if todo and rnd < args.rounds:
            wait = 60 * rnd
            print(f"{len(todo)} still missing (rate limit or no data); waiting {wait}s before retrying")
            time.sleep(wait)

    if not frames:
        raise SystemExit("No price data downloaded.")
    out = pd.concat(frames, axis=1)
    out = out.loc[:, ~out.columns.duplicated()].sort_index()
    out = out[sorted(out.columns)]
    out.index.name = "Date"
    out.to_csv(args.out)
    if todo:
        print(f"No price data for {len(todo)} tickers (delisted, too new, or still rate limited): {todo[:30]}")
    print(f"Saved {out.shape[1]} tickers x {out.shape[0]} days to {args.out}")


if __name__ == "__main__":
    main()
