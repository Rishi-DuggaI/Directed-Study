# Directed study: ETF similarity graphs → Independent Sets & Vertex Covers

1. **Build graphs** from SEC Form N-PORT (2026 Q2): nodes = ETFs, edge = the two ETFs are too similar
   (shared holdings, weighted holdings overlap, or return correlation).
2. **Select ETFs** on each graph with greedy heuristics: Independent Set (ETFs to hold, no two similar) and
   Vertex Cover (ETFs that touch every similar pair), using degree, size (net assets) or a Sharpe weight
   built from N-PORT monthly returns.

Results and conclusions: **[ANALYSIS.txt](ANALYSIS.txt)**. Form N-CEN is not used anywhere.

## Folder layout

```
directed_study/
├── README.md, ANALYSIS.txt, requirements.txt
│
├── graph_building/            step 1: N-PORT → graphs
│   ├── nport_to_graphs.py       holdings → Jaccard / overlap / correlation graphs, figures
│   ├── fetch_prices.py          daily prices from Yahoo (for the correlation graphs)
│   └── etfs_tech.txt            the 11-ETF tech list
│
├── IS/independent_set.py      step 2: greedy Independent Set (min_degree, max_degree, volume, GWMIN) + checks
├── VC/vertex_cover.py         step 2: greedy Vertex Cover (min_degree, max_degree, volume, from-IS, matching) + checks
├── common/                    shared by IS and VC
│   ├── graph_ops.py             dict-of-sets helpers (delete nodes, list edges)
│   ├── graph_io.py              load adjacency lists / nodes.csv, write graph.html, highlight()
│   └── nport_weights.py         Sharpe weights: name matching, share-class choice, Sharpe, scaling
├── scripts/                   things you run
│   ├── run.py                   all sets for one graph
│   ├── run_all.py               all sets for every graph
│   ├── fetch_nport_returns.py   monthly-return tables from past N-PORT quarters
│   └── sanity_check.py          independent re-validation of all results + data checks
├── tests/                     python -m pytest tests -q   (IS, VC and weight tests)
│
├── data/
│   ├── 2026q2_nport/            → link to ~/Desktop/2026q2_nport (unzipped N-PORT)
│   ├── nport_history/           2024q1 … 2026q2: SUBMISSION, FUND_REPORTED_INFO, MONTHLY_TOTAL_RETURN
│   ├── company_tickers_mf.json  SEC ticker ↔ series/class map
│   └── etf_prices_all.csv, etf_prices_tech.csv
├── output_all/, output_tech/  graphs (step 1 output)
└── results/                   ETF sets (step 2 output)
```

Run everything from the `directed_study` folder. In VS Code open **this folder** (File → Open Folder) so the
`.venv` interpreter and the Run configurations in `.vscode/` are picked up.

## Setup

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # already done
pip install -r requirements.txt                          # already done
```

`data/2026q2_nport` (and the 2026q2 files in `data/nport_history/`) are symlinks to `~/Desktop/2026q2_nport`;
if you move that folder, recreate them with `ln -sfn`.

## Step 1: build the graphs

```bash
# holdings graphs for every ETF (~3 min)
python graph_building/nport_to_graphs.py --nport-dir data/2026q2_nport --tickers-json data/company_tickers_mf.json \
    --all-etfs --top-n 0 --out-dir output_all
# prices (batched, resumable if Yahoo rate-limits), then rerun with the correlation graphs
python graph_building/fetch_prices.py --nodes output_all/nodes.csv --start 2025-04-01 --end 2026-03-31 --out data/etf_prices_all.csv
python graph_building/nport_to_graphs.py ...same as above... --returns-csv data/etf_prices_all.csv
```

Tech list instead: `--etf-list graph_building/etfs_tech.txt --equity-only --out-dir output_tech`.

**Which funds are ETFs (no N-CEN):** `--all-etfs` keeps a series if it has a 1–4 letter exchange ticker in
`company_tickers_mf.json` (mutual fund classes have 5 letters ending in X) or "ETF" in its name; about 4,240
ETFs remain after dropping funds with no usable holdings. SPY/DIA/MDY are unit investment trusts and file no
N-PORT. Vanguard ETFs are share classes, so their N-PORT net assets include the mutual fund classes.

**Edges:** `jaccard_t*` = share of holdings in common; `overlap_t*` = Σ min(w_A, w_B) of portfolio weights;
`corr_t*` = daily return correlation. Weights: derivatives, shorts, cash/money-market and securities-lending
collateral dropped, rest rescaled to sum 1.

**Graph outputs** (`output_all/`, `output_tech/`): `nodes.csv`, `holdings_weights.csv`,
`pairwise_similarity.csv(.gz)`, `graph_summary.csv`, `graphs/*.gpickle|*.graphml`, `adjacency_lists/*.json`,
`figures/<graph>.png` (whole graph) and `figures/<graph>_top100.png` (100 largest ETFs, labeled).

## Step 2: Independent Sets and Vertex Covers

```bash
python scripts/fetch_nport_returns.py --quarters 2024q1 2024q2 2024q3 2024q4 2025q1 2025q2 2025q3 2025q4 2026q1   # done
python scripts/run_all.py --nport data/nport_history --out results          # every graph, ~80 s
python scripts/run.py output_tech/adjacency_lists/overlap_t0p3.json --nport data/nport_history \
    --out results/output_tech/overlap_t0p3                                  # one graph, prints the ETF lists
python -m pytest tests -q                                                   # 20 unit tests
python scripts/sanity_check.py --graphs output_all output_tech --results results --prices data/etf_prices_all.csv
```

`run.py` takes an adjacency-list `.json` or a `graph.html` written by this pipeline. Options: `--risk-free`
(annual, default 0), `--min-months` (24), `--volume-key net_assets|asset_count`, `--quiet`.

| Criterion | Independent Set (`IS/`) | Vertex Cover (`VC/`) |
|---|---|---|
| min_degree | pick smallest current degree; delete it + neighbors | pick smallest degree among ETFs with edges; put its neighbors in the cover |
| max_degree | pick largest current degree | pick largest current degree |
| volume | pick largest net assets (fallback: number of holdings) | largest net assets among ETFs with edges |
| sharpe | GWMIN: largest w / (degree + 1); ties → w, then name | all ETFs minus IS_sharpe |
| baseline | | VC_matching: maximal matching, both endpoints (2-approx.) |

Ties are broken by ticker. Algorithms use plain dict-of-sets; networkx is only used to cross-check.

**Sharpe weight** (`common/nport_weights.py`): ETF → N-PORT series by normalized name (exact only; the node's
series ID breaks ties between same-named series; anything else goes to `unmatched.csv`). Each filing's three
returns are mapped to the three months ending at REPORT_DATE, stacked over the 10 quarters, and deduplicated
(latest filing wins), which gives 30 months (Oct 2023 – Mar 2026). One share class per fund: the ETF class if
known from the ticker file, else most months, then CLASS_ID (`class_choice.csv`). `sharpe_raw = √12 · mean / std
(ddof=1)` of monthly excess returns; < 24 months, zero std or no match → insufficient data. Min-max scaled into
[0.01, 1]; insufficient data → 0.01 (`weights.csv`).

**Checks on every run:** each IS independent and maximal, each VC covers every edge, all weights > 0,
w(IS_sharpe) ≥ Σ w(v)/(deg(v)+1), each repeated with networkx. `sanity_check.py` re-validates the saved
files, checks the theory relations, compares N-PORT returns with Yahoo prices, and brute-forces the exact
optimum on the 11-ETF graphs (output in `results/sanity_check.log`).

**Results** (`results/<output_all|output_tech>/<graph>/`):

- `IS_*.json`, `VC_*.json`: the sets `{"problem", "criterion", "size", "etfs": [...]}`
- `summary.csv`: size, total Sharpe weight, mean sharpe_raw, number with insufficient data, total holdings, runtime
- `weights.csv`, `class_choice.csv`, `unmatched.csv`
- `graph.html` and `html/<set>.html`: interactive graph with the set in red, all other ETFs dimmed

Plus `results/all_summary.csv` (every set of every graph), `results/overview.csv` (per graph: matches,
ETFs with data, IS weights, GWMIN bound) and `results/run_all.log`.

```python
import json, pickle
G = pickle.load(open("output_all/graphs/overlap_t0p3.gpickle", "rb"))        # networkx graph
picks = json.load(open("results/output_all/overlap_t0p3/IS_sharpe.json"))["etfs"]
```
