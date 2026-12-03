"""Charts for backtest_vs_sp500.py, drawn from the saved CSVs so every figure matches the tables."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd

SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
COLOR = {"selected": "#2a78d6", "sp500": "#eb6834", "universe": "#1baf7a"}
LABEL = {"selected": "Selected basket", "sp500": "S&P 500 (total return)", "universe": "Eligible universe (EW)"}


def _axes(title, subtitle):
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    fig.text(0.06, 0.95, title, fontsize=13, fontweight="bold", color=INK)
    fig.text(0.06, 0.905, subtitle, fontsize=9.5, color=INK2)
    fig.subplots_adjust(left=0.08, right=0.80, top=0.86, bottom=0.10)
    return fig, ax


def _end_labels(ax, series, fmt, names=None):
    """Direct labels just right of the last point, pushed apart vertically so they never overlap."""
    names = names or LABEL
    ends = sorted(((s.iloc[-1], k) for k, s in series.items()), reverse=True)
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.11
    prev = None
    for y, k in ends:
        yy = y if prev is None else min(y, prev - gap)
        prev = yy
        x = series[k].index[-1]
        ax.annotate(f"{names[k]}\n{fmt(y)}", xy=(x, y), xytext=(x + pd.Timedelta(days=25), yy), textcoords="data",
                    va="center", fontsize=8.5, color=INK, annotation_clip=False,
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6, shrinkA=0, shrinkB=2))


def make_figures(out_dir):
    out_dir = Path(out_dir)
    daily = pd.read_csv(out_dir / "daily_series.csv", index_col=0, parse_dates=True)
    roll = pd.read_csv(out_dir / "rolling_12m.csv", index_col=0, parse_dates=True)
    full = pd.read_csv(out_dir / "summary_full_period.csv", index_col=0)
    keys = ["selected", "sp500", "universe"]
    span = f"{daily.index[0]:%d %b %Y} close to {daily.index[-1]:%d %b %Y} close"

    # growth of $10,000
    fig, ax = _axes("Growth of $10,000", f"Buy-and-hold, dividends reinvested, no trading costs. {span}.")
    vals = {k: daily[f"value_{k}"] for k in keys}
    for k in keys:
        ax.plot(vals[k].index, vals[k], color=COLOR[k], lw=2, label=LABEL[k])
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK)
    ax.set_xlim(daily.index[0], daily.index[-1])
    _end_labels(ax, vals, lambda v: f"${v:,.0f}")
    fig.savefig(out_dir / "figures" / "growth_of_10000.png", facecolor=SURFACE)
    plt.close(fig)

    # drawdowns
    fig, ax = _axes("Drawdown from previous peak", f"Decline of each portfolio's value from its highest point so far. {span}.")
    offsets = {"selected": (8, 6), "universe": (8, -8), "sp500": (8, -4)}
    for k in ["sp500", "universe", "selected"]:
        dd = daily[f"drawdown_{k}"] * 100
        ax.plot(dd.index, dd, color=COLOR[k], lw=1.6, label=LABEL[k])
        t = pd.Timestamp(full.at[k, "mdd_trough_date"])
        ax.plot([t], [dd.loc[t]], "o", ms=8 if k == "selected" else 7, color=COLOR[k], mec=SURFACE, mew=2, zorder=5)
        ax.annotate(f"{LABEL[k]} max: {dd.loc[t]:.1f}%", (t, dd.loc[t]), xytext=offsets[k], textcoords="offset points",
                    fontsize=8.5, color=INK, va="center")
    ax.yaxis.set_major_locator(mtick.MultipleLocator(5))
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlim(daily.index[0], daily.index[-1])
    ax.legend(loc="lower right", frameon=False, fontsize=9, labelcolor=INK, bbox_to_anchor=(1.28, 0.0))
    fig.savefig(out_dir / "figures" / "drawdowns.png", facecolor=SURFACE)
    plt.close(fig)

    # rolling 12-month differences
    fig, ax = _axes("Selected basket minus benchmark, trailing 12 months",
                    "Percentage points; each point is the 252 trading days ending that day. Above 0 = selected basket led.")
    ax.axhline(0, color=INK2, lw=1)
    diffs = {"sp500": roll["diff_vs_sp500_pp"], "universe": roll["diff_vs_universe_pp"]}
    names = {"sp500": "vs S&P 500", "universe": "vs eligible universe"}
    for k, d in diffs.items():
        ax.plot(d.index, d, color=COLOR[k], lw=2, label=f"Selected {names[k]}")
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:+.0f} pp"))
    ax.set_xlim(roll.index[0], roll.index[-1])
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK)
    _end_labels(ax, diffs, lambda v: f"{v:+.1f} pp", {"sp500": "vs S&P 500", "universe": "vs universe"})
    fig.savefig(out_dir / "figures" / "rolling_12m_difference.png", facecolor=SURFACE)
    plt.close(fig)


if __name__ == "__main__":
    make_figures(Path(__file__).resolve().parent / "out_of_sample" / "backtest")
