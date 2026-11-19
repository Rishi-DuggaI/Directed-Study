import json
import sys

import ga

CHROMOSOME_FILE = "chromosomes/aum/overlap_t0p3_k2_seed42.json"
TRAIN = ("2018-10-01", "2019-03-31")
TEST = ("2019-04-01", "2019-09-30")
HOLD = ("2019-10-01", "2022-12-31")     # buy right after the test window, sell at the end of 2022
HOLD_PRICES = ga.ROOT / "data" / "etf_prices_2019_2022.csv"


def buy_and_hold(bits, universe, start, end, prices):
    """Equal dollars in every selected ETF priced on the first day, never rebalanced, sold on the last day.
    An ETF whose prices stop early is held at its last price (as if sold for cash)."""
    window = prices.loc[start:end, [v for v in ga.selected_etfs(bits, universe) if v in prices.columns]]
    window = window.loc[:, window.iloc[0].notna()]
    value = (window / window.iloc[0]).ffill().mean(axis=1)
    drawdown = (value / value.cummax() - 1).min()
    return window.shape[1], value.iloc[-1] - 1, drawdown


path = sys.argv[1] if len(sys.argv) > 1 else CHROMOSOME_FILE
universe = json.load(open(path))["canonical_order"]
bits = "1" * len(universe)
hold_prices = ga.load_prices(prices_csv=HOLD_PRICES)

print(f"{path}: all {len(universe)} ETFs selected")
for name, (start, end), prices in [("train", TRAIN, None), ("test", TEST, None), ("hold", HOLD, hold_prices)]:
    r = ga.fitness_report(bits, universe, start, end, prices=prices)
    m = r["metrics"] or {}
    print(f"{name}: {r['start']} to {r['end']}  priced {r['num_priced']}/{r['num_selected']}  "
          f"fitness {r['fitness']:.4f}  "
          + "  ".join(f"{k} {v:.4f}" for k, v in m.items()))

n, total, dd = buy_and_hold(bits, universe, *HOLD, hold_prices)
print(f"buy-and-hold {HOLD[0]} to {HOLD[1]}: {n} ETFs bought  total return {total:.4f}  max_drawdown {dd:.4f}")
