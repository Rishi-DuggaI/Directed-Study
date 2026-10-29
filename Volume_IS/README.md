# Volume_IS: non-overlapping ETF baskets from 2019 data

This folder takes SEC fund filings from **Q4 2019** and does two things:

1. It builds **9 similarity graphs** of 1,240 ETFs. Two ETFs are linked when they are "too similar", by
   shared holdings or by price movements.
2. On each graph it generates many **candidate ETF baskets** in which no two ETFs are linked. Each basket is
   written as a string of 0s and 1s (a **chromosome**), ready for a later genetic-algorithm step.

It reuses the code of the main project, [`../nport_graphs`](../nport_graphs), which ran the same analysis on
2026 data. The only new code here is `chromosomes.py` and its tests.

The folder is named after its first goal, a selection by fund size ("volume"). It now covers four ways of
ranking ETFs. Throughout this project, **"volume" means AUM (money invested in the fund), not trading volume.**

**Contents:**
[1. Key terms](#1-key-terms) ·
[2. Setup](#2-setup) ·
[3. The pipeline, step by step](#3-the-pipeline-step-by-step) ·
[4. How the chromosome generator works](#4-how-the-chromosome-generator-works) ·
[5. Output files](#5-output-files) ·
[6. Results](#6-results) ·
[7. Folder contents](#7-folder-contents) ·
[8. Limitations](#8-limitations)

---

## 1. Key terms

| Term | Meaning |
|---|---|
| **ETF** | Exchange-traded fund: a basket of stocks or bonds that trades like one stock. Many ETFs hold nearly the same things (e.g. several S&P 500 funds). |
| **N-PORT** | A form every US mutual fund and ETF files with the SEC, listing everything it holds. The SEC publishes all filings each quarter as one data set. |
| **AUM** | Assets under management: the money invested in a fund. Taken from N-PORT's `NET_ASSETS` field (column `net_assets` in `nodes.csv`). |
| **Graph, node, edge** | Each ETF is a *node* (dot). An *edge* (line) joins two ETFs that are too similar. |
| **Threshold** | How similar two ETFs must be before they get an edge. A lower threshold gives more edges. |
| **Degree** | The number of edges an ETF has, i.e. how many other ETFs it is too similar to. |
| **Isolated ETF** | An ETF with no edges: it is not too similar to anything. |
| **Independent set** | A group of ETFs with no edge between any two of them: a basket with no redundant pair. It is *maximal* if no other ETF can be added without breaking that rule. |
| **Sharpe ratio** | Return per unit of risk: average return ÷ standard deviation of returns, made yearly. Higher is better. |
| **Chromosome** | One basket written as 0s and 1s, one digit per ETF (1 = in the basket). This is the input format a genetic algorithm needs. |

---

## 2. Setup

### Python
Python 3.12 with the packages in `../nport_graphs/requirements.txt` (pandas, numpy, scipy, networkx,
matplotlib, yfinance, pytest):
```bash
cd ~/Desktop/projects/Directed-Study/Volume_IS
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r ../nport_graphs/requirements.txt
```
The runs documented here used the existing environment at `~/Downloads/etf_graphs/directed_study/.venv`. The
commands below write `python`; replace it with that environment's `bin/python` if you use it.

### Data

| Input | Source | Where it goes |
|---|---|---|
| N-PORT Q4 2019 data set, `2019q4_nport.zip` (240 MB zipped, 840 MB unzipped) | sec.gov, *Form N-PORT Data Sets* page | unzip to `~/Desktop/2019q4_nport/`, then link it (below) |
| Ticker ↔ fund lookup, `company_tickers_mf.json` | `https://www.sec.gov/files/company_tickers_mf.json` | `data/company_tickers_mf.json` (already here) |
| Daily ETF prices, 1 Oct 2018 – 30 Sep 2019 | Yahoo Finance, downloaded by a script in step 3 | `data/etf_prices_all.csv` (already here) |

```bash
mkdir -p ~/Desktop/2019q4_nport && unzip ~/Desktop/2019q4_nport.zip -d ~/Desktop/2019q4_nport
ln -sfn ~/Desktop/2019q4_nport data/2019q4_nport
```
The raw data is kept outside the project because it is large, and it is not in git (see `.gitignore`).

---

## 3. The pipeline, step by step

Run every command from the `Volume_IS` folder.

### Step 1: Choose the ETFs
N-PORT covers every mutual fund and ETF, and has no "this is an ETF" flag. As in the 2026 run, a fund counts
as an ETF if it has a 1–4 letter exchange ticker in the SEC ticker file, or "ETF" in its name. Mutual funds
have 5-letter tickers ending in X.

- 1,263 funds pass this test.
- 23 are dropped for having no usable holdings.
- **1,240 ETFs** remain.

Their filings describe portfolios as of 30 Sep 2019 (593 ETFs) or 31 Oct 2019 (647 ETFs).

### Step 2: Clean the holdings and build the holdings graphs
Some rows of each ETF's holdings are removed:
- derivatives,
- short positions,
- cash and money-market positions,
- securities-lending collateral.

The rest are rescaled to add up to 100%. Holdings are matched across ETFs by CUSIP/ISIN security identifiers;
99.8% of rows have one. Two graph types are then built, each at 3 thresholds:

| Graph | Two ETFs A and B get an edge when… | Thresholds |
|---|---|---|
| **Jaccard** | (number of holdings both own) ÷ (number of holdings either owns) is above the threshold. Ignores weights. | 0.1, 0.2, 0.3 |
| **Weighted overlap** | Σ over shared holdings of min(weight in A, weight in B) is above the threshold. 0.3 means at least 30% of the portfolio is the same. | 0.2, 0.3, 0.5 |

```bash
python ../nport_graphs/graph_building/nport_to_graphs.py --nport-dir data/2019q4_nport \
    --tickers-json data/company_tickers_mf.json --all-etfs --top-n 0 --out-dir output_all
```
This writes `output_all/nodes.csv`, which lists every ETF and its ticker. Step 3 needs that list.

### Step 3: Download prices
Daily prices come from Yahoo Finance for the 12 months before the holdings date. They are used in two places:
the correlation graphs (step 4) and the Sharpe ranking (section 4).
```bash
python ../nport_graphs/graph_building/fetch_prices.py --nodes output_all/nodes.csv \
    --start 2018-10-01 --end 2019-09-30 --out data/etf_prices_all.csv
```
Prices were found for **962** of the 1,240 ETFs. The other 278 are missing for two reasons:
- **233** have closed or been renamed since 2019, so today's SEC ticker file has no ticker for them.
- **45** have tickers, but Yahoo has no 2018–19 prices for them (mostly delisted).

The script downloads in batches and retries if Yahoo limits the rate. If it is interrupted, rerunning it
resumes where it stopped.

### Step 4: Rebuild with the correlation graphs (all 9 graphs, plus pictures)
This is the step 2 command again, with the prices added:
```bash
python ../nport_graphs/graph_building/nport_to_graphs.py --nport-dir data/2019q4_nport \
    --tickers-json data/company_tickers_mf.json --all-etfs --top-n 0 --out-dir output_all \
    --returns-csv data/etf_prices_all.csv
```

| Graph | Two ETFs get an edge when… | Thresholds |
|---|---|---|
| **Return correlation** | the correlation of their daily returns (Oct 2018 – Sep 2019, at least 60 shared days) is above the threshold | 0.8, 0.9, 0.95 |

The correlation graphs contain only the 962 ETFs with prices. The thresholds for all 9 graphs are the same as
in the 2026 run.

### Step 5: Generate chromosomes
One run takes one graph, one ranking (`aum`, `min_degree`, `max_degree` or `sharpe`) and one window size k.
Section 4 explains the method.
```bash
python chromosomes.py output_all/adjacency_lists/overlap_t0p3.json --rank aum --k 2 --n 10 --seed 42
```

| Option | Meaning | Default |
|---|---|---|
| graph (first argument) | any file in `output_all/adjacency_lists/`; that graph's threshold is used as is | required |
| `--rank` | `aum`, `min_degree`, `max_degree` or `sharpe` | `aum` |
| `--k` | window size: 1, 2 or 3 | 2 |
| `--n` | how many unique chromosomes to make | 10 |
| `--seed` | random seed; the same seed always gives the same chromosomes | 0 |
| `--max-attempts` | stop after this many tries, even if fewer than n unique chromosomes were found | 20 × n |
| `--prices`, `--min-days` | `sharpe` only: price file, and the minimum number of daily returns needed for a Sharpe ratio | `data/etf_prices_all.csv`, 200 |
| `--out` | output file | `chromosomes/<rank>/<graph>_k<k>_seed<seed>.json` |

The full set in `chromosomes/` (9 graphs × 4 rankings × k = 1, 2, 3, with 5 chromosomes each) was made with:
```bash
for g in output_all/adjacency_lists/*.json; do for r in aum min_degree max_degree sharpe; do for k in 1 2 3; do
  python chromosomes.py $g --rank $r --k $k --n 5 --seed 42
done; done; done
```
Four larger runs (correlation 0.9, k = 3, 50 chromosomes, seed 1, one per ranking) are also kept.

### Tests
```bash
python -m pytest tests -q        # 34 tests (16 for chromosomes.py, 18 for ga.py)
```
The tests check the generator on tiny hand-worked graphs:
- with k = 1, each ranking reproduces the matching rule from the 2026 project;
- the exact set of possible baskets on a 5-ETF chain;
- every basket is valid and maximal, and the same seed gives the same output;
- isolated ETFs are always included;
- encoding and the error checks work;
- the Sharpe formula is correct.

### Removed: earlier selection results
An earlier pass ran the 2026 project's full selection step on these graphs: independent sets, vertex covers
and HTML views (`results/`). It was deleted on request, so this folder keeps only the graphs and the
chromosomes. To recreate it:
`python ../nport_graphs/scripts/run_all.py --nport data/2019q4_nport/ --tickers-json data/company_tickers_mf.json --out results`.

---

## 4. How the chromosome generator works

### The four rankings
At every step the generator ranks the ETFs that are still allowed, and picks among the top few.

| `--rank` | Top of the ranking | Why |
|---|---|---|
| `aum` | largest AUM | big funds are usually cheaper and easier to trade |
| `min_degree` | fewest edges to still-allowed ETFs | picking an ETF with few look-alikes rules out few others, so baskets come out bigger |
| `max_degree` | most edges to still-allowed ETFs | pick "hub" funds that each stand in for many similar ones |
| `sharpe` | highest Sharpe weight ÷ (degree + 1) | favor good risk-adjusted returns, but penalize hubs. This scoring rule is called GWMIN. |

Ties are broken alphabetically by ETF ID. For the degree-based rankings (`min_degree`, `max_degree`, `sharpe`),
the degree is recounted after every pick, counting only ETFs that are still allowed.

**Sharpe weight.** For each ETF:
1. Take its daily returns from the Yahoo prices (Oct 2018 – Sep 2019).
2. Sharpe = √252 × average daily return ÷ standard deviation, with a 0% risk-free rate.
3. Rescale into 0.01–1 across the graph's ETFs, as in the 2026 project.

ETFs with fewer than 200 daily returns get the minimum weight, 0.01. That is 318 ETFs on the holdings graphs
and 40 on the correlation graphs. The data only goes up to the holdings date, so no future information is used.

### Building one basket
1. Rank all still-allowed ETFs.
2. The **window** is the top **k** of them (k = 1, 2 or 3; fewer if fewer are left).
3. Pick **one** ETF from the window at random, each with equal chance, and add it to the basket.
4. Remove that ETF and every ETF it has an edge to. Window ETFs that were not picked stay allowed, unless they
   had an edge to the pick.
5. Repeat until no ETF is allowed.

This always produces a valid basket: nothing linked to a chosen ETF can be chosen later. It is also maximal.
Isolated ETFs are in every basket, because nothing ever removes them.

**With k = 1 there is no randomness.** The top-ranked ETF is always taken, and the basket is identical to the
2026 project's rule: `IS_volume`, `IS_min_degree`, `IS_max_degree` or `IS_sharpe`. This was checked for all
four rankings on the real overlap-0.3 graph. A larger k gives more variety between baskets.

**Worked example.** Five ETFs in a chain, a – b – c – d – e (a is similar to b, b to c, and so on), with
`--rank max_degree` and k = 2:
- Degrees are a 1, b 2, c 2, d 2, e 1. The window is the top 2: {b, c}. The tie between b, c and d is broken
  alphabetically.
- If **b** is picked: b, a and c are removed. d and e are left with degree 1 each, so the window is {d, e}.
  The result is **{b, d}** or **{b, e}**.
- If **c** is picked: c, b and d are removed. a and e are left with no edges, and both get picked.
  The result is **{a, c, e}**.

So three different baskets are possible.

### Many baskets, then chromosomes
The basket-building process is repeated using one random number generator started from `--seed`. Duplicate
baskets (same ETFs, picked in any order) are discarded. It stops when `--n` unique baskets exist, or after
`--max-attempts` tries; then the file's `message` field says how many were found and why. With k = 1 only one
basket exists, so it stops after one try.

Each basket becomes a chromosome:
1. Sort all ETF IDs in the graph alphabetically. This is the **canonical order**; it includes isolated ETFs.
2. Write one digit per ETF in that order: `1` if the ETF is in the basket, `0` if not.

Every chromosome from the same graph uses the same order, so position i always means the same ETF. The
digits follow this fixed order, not the order in which ETFs were picked.

### Checks on every run
Before anything is saved, every chromosome is checked:
- no two selected ETFs have an edge between them;
- the 0/1 string decodes back to exactly the listed ETFs;
- `num_selected` matches.

The run stops with an error if a check fails, or if an ETF has no AUM when `--rank aum` is used. All 112
saved files passed.

### Genetic-algorithm operators (`ga.py`)
These work on the `bits` strings above. `etf_universe` is always the file's `canonical_order`.

| Function | What it does |
|---|---|
| `fitness(bit_string, etf_universe, start_date, end_date, weights=None, prices=None)` | Builds an equal-weight portfolio of the selected ETFs that have prices, rebalanced daily, and returns Σ weight × metric. The metrics are `ann_return`, `ann_volatility`, `sharpe` and `max_drawdown` (negative). The default `weights` is `{"sharpe": 1}`. Higher is better. Returns −∞ if no selected ETF has prices. |
| `fitness_report(...)` | Same arguments. Returns the fitness together with every metric, the number of trading days, and the selected ETFs that have no prices. |
| `mutate(bit_string, num_flips, rng)` | Flips `num_flips` distinct random bits. |
| `crossover(parent1, parent2, num_slices, rng)` | Cuts both parents at the same `num_slices − 1` random points and alternates the segments. Returns two complementary children. |

All three check that every chromosome is made of 0s and 1s and has the right length. Pass `rng=random.Random(seed)`
to make a run repeatable. On `overlap_t0p3` with `--rank aum`, about 457 of the ~600 selected ETFs have prices,
and the Oct 2018 – Sep 2019 Sharpe is about 0.22.

---

## 5. Output files

### Chromosome file
Example: `chromosomes/aum/overlap_t0p3_k2_seed42.json`, shortened.
```json
{
 "description": "Window over ETFs ranked by AUM (N-PORT net assets), largest first. Each step picks 1 of the top 2 at random, then drops it and its neighbors in the overlap_t0p3 graph.",
 "total_etfs_in_graph": 1240,
 "etfs_picked_per_chromosome": [601, 602, 600, 601, 600],
 "graph": "overlap_t0p3", "metric": "overlap", "threshold": 0.3,
 "rank": "aum", "window_size_k": 2, "seed": 42,
 "requested": 5, "generated": 5, "attempts": 6, "max_attempts": 100,
 "message": null,
 "canonical_order": ["AADR", "AAXJ", "ACWI", "ACWX", "AFDM", "AFEM", "AFK", "AGTFX", ...],
 "chromosomes": [
  {"num_selected": 601, "etfs": ["AADR", "AFDM", "AFEM", ...], "bits": "10001111011011000111..."},
  ...
 ]
}
```

| Field | Meaning |
|---|---|
| `description` | one-sentence summary of how this file was made |
| `total_etfs_in_graph` | number of ETFs in the graph, which is also the length of every bit string |
| `etfs_picked_per_chromosome` | basket size of each chromosome |
| `graph`, `metric`, `threshold` | which graph was used |
| `rank`, `window_size_k`, `seed` | settings of the run |
| `requested`, `generated`, `attempts`, `max_attempts` | how many chromosomes were asked for and made, and how many tries it took |
| `message` | `null`, or an explanation when fewer chromosomes than requested were made, e.g. "Only 1 of 5 requested unique chromosomes generated: k=1 is deterministic, so only 1 basket exists." |
| `canonical_order` | the ETF behind each bit position |
| `chromosomes` | per chromosome: `num_selected`, the selected ETF IDs (`etfs`), and the 0/1 string (`bits`) |

Reading the bits above: `1 0 0 0 1 1 1 1` → AADR in, AAXJ out, ACWI out, ACWX out, AFDM in, AFEM in, AFK in,
AGTFX in.

The terminal prints a short version:
```
overlap_t0p3 (overlap > 0.3): 1,240 ETFs, rank=aum, k=2, seed=42
  chromosome 0: 601 ETFs selected, e.g. AADR, AFDM, AFEM, AFK, AGTFX, AIRR, AIVI, AMZA ...
  ...
  5 unique chromosomes in 6 attempts; checks passed (no adjacent pair, bits match ETFs)
```

### Other files
- `chromosomes/summary.csv`: one row per file in the full set. Columns: graph, ranking, k, total ETFs,
  number of chromosomes, attempts, smallest and largest basket, and the average overlap between baskets.
- `output_all/nodes.csv`: one row per ETF. `node_id` is the ticker, or the SEC series ID (e.g.
  `S000058302`) when there is no unique ticker. Also name, fund company, report date, `net_assets` (AUM),
  number of holdings.
- `output_all/adjacency_lists/<graph>.json`: the graph as `{ETF: [ETFs it has an edge to]}`. This is what
  `chromosomes.py` reads.
- `output_all/figures/<graph>.png`: a picture of the whole graph. `<graph>_top100.png` shows only the 100
  largest ETFs, with labels. Node size = AUM, color = degree.
- `output_all/graph_summary.csv`: nodes, edges, density, isolated ETFs and degrees for each graph.

Graph names: `jaccard_t0p2` = Jaccard graph, threshold 0.2 (`p` stands for the decimal point).

---

## 6. Results

### The 9 graphs

| Graph | ETFs | Edges | Isolated ETFs | Average degree |
|---|---|---|---|---|
| Jaccard 0.1 | 1,240 | 23,568 | 147 | 38.0 |
| Jaccard 0.2 | 1,240 | 8,062 | 344 | 13.0 |
| Jaccard 0.3 | 1,240 | 3,431 | 489 | 5.5 |
| Overlap 0.2 | 1,240 | 15,757 | 232 | 25.4 |
| Overlap 0.3 | 1,240 | 7,586 | 373 | 12.2 |
| Overlap 0.5 | 1,240 | 2,192 | 683 | 3.5 |
| Correlation 0.8 | 962 | 76,002 | 165 | 158.0 |
| Correlation 0.9 | 962 | 19,537 | 290 | 40.6 |
| Correlation 0.95 | 962 | 4,990 | 481 | 10.4 |

The correlation graphs are much denser, because most stock ETFs move up and down together with the market.

### The chromosomes
k = 3 runs (5 chromosomes each). Each cell shows the smallest basket size / the average share of ETFs that two
baskets have in common (the rest of the table is in `chromosomes/summary.csv`):

| Graph | `aum` | `min_degree` | `max_degree` | `sharpe` |
|---|---|---|---|---|
| Jaccard 0.1 | 371 / 91% | 422 / 85% | 321 / 73% | 417 / 89% |
| Jaccard 0.2 | 578 / 96% | 631 / 92% | 544 / 82% | 626 / 91% |
| Jaccard 0.3 | 731 / 98% | 769 / 94% | 699 / 89% | 767 / 93% |
| Overlap 0.2 | 442 / 93% | 499 / 88% | 419 / 78% | 486 / 89% |
| Overlap 0.3 | 598 / 97% | 657 / 93% | 577 / 83% | 643 / 93% |
| Overlap 0.5 | 858 / 98% | 898 / 94% | 841 / 92% | 898 / 96% |
| Corr 0.8 | 265 / 89% | 308 / 89% | 219 / 73% | 307 / 88% |
| Corr 0.9 | 424 / 95% | 480 / 94% | 397 / 80% | 475 / 92% |
| Corr 0.95 | 611 / 97% | 657 / 95% | 574 / 90% | 657 / 96% |

- **Basket size:** `min_degree` and `sharpe` give the biggest baskets; `max_degree` gives the smallest.
- **Variety:** `max_degree` varies the most from basket to basket and `aum` the least. Looser graphs (lower
  thresholds, more edges) and larger k give more variety.
- **Baskets share most of their ETFs.** The isolated ETFs and most low-ranked ETFs end up in every basket, and
  the random choices mostly swap funds near the top. For example, one `aum` basket holds VTI and VO while
  another holds VOO, IWR and IMCB instead.
- **Duplicates under `aum`.** With 50 chromosomes on correlation 0.9, `aum` needed 804 tries to find 50 different
  baskets; the other rankings needed 50.

---

## 7. Folder contents

```
Volume_IS/
├── README.md                  this file
├── chromosomes.py             step 5: the chromosome generator
├── ga.py                      genetic-algorithm operators: fitness, mutate, crossover
├── GA_FINDINGS.md             results of the first trial GA run, and open questions
├── tests/test_chromosomes.py  16 tests for chromosomes.py
├── tests/test_ga.py           18 tests for ga.py
├── chromosomes/
│   ├── aum/, min_degree/, max_degree/, sharpe/
│   │       <graph>_k<k>_seed42.json   full set: 9 graphs × k = 1, 2, 3
│   │       corr_t0p9_k3_seed1.json    larger run: 50 chromosomes
│   └── summary.csv            one row per file in the full set
├── data/
│   ├── 2019q4_nport           link to ~/Desktop/2019q4_nport (raw SEC data, not in git)
│   ├── company_tickers_mf.json
│   └── etf_prices_all.csv     daily prices, 962 ETFs, Oct 2018 – Sep 2019
└── output_all/                steps 1–4
    ├── nodes.csv, graph_summary.csv, run_config.json (the exact settings used)
    ├── adjacency_lists/       the 9 graphs, read by chromosomes.py
    ├── figures/               18 pictures (each graph, plus its 100 largest ETFs)
    ├── graphs/                the 9 graphs as networkx .gpickle / .graphml   (not in git)
    ├── holdings_weights.csv   every ETF's cleaned holdings and weights      (not in git)
    └── pairwise_similarity.csv  similarity of every pair of ETFs            (not in git)
```
The files marked "not in git" are large. Steps 2 and 4 recreate them.

---

## 8. Limitations

- **Fewer ETFs than in 2026 (1,240 vs 4,237).** Q4 2019 is the first public N-PORT quarter, and only large fund
  companies had to file yet.
- **The ticker file is from 2026, not 2019.** ETFs that have closed since then have no ticker. They appear under
  their SEC series ID (233 ETFs), have no prices, and are left out of the correlation graphs. They are counted
  as ETFs only if "ETF" is in their name, so closed ETFs without it are missed entirely.
- **Some "ETFs" are not exchange-traded.** The name rule also catches insurance portfolios that invest in ETFs,
  e.g. AGTFX, "Morningstar Aggressive Growth ETF Asset Allocation Portfolio". The 2026 run has the same issue.
- **Vanguard AUM includes mutual-fund share classes.** N-PORT reports one figure per fund, so VTI shows $827B.
- **Sharpe comes from one year of daily Yahoo prices**, not 30 months of N-PORT returns as in 2026. Public N-PORT
  starts in 2019, so each fund has only about 3 months of N-PORT returns. Two side effects:
  - With a 0% risk-free rate, near-cash funds rank highest (MINT 12.0, BIL 11.6), because they barely move.
  - 318 ETFs without enough prices are all tied at the minimum weight.
- **Reruns may not match exactly.** Yahoo data and the SEC ticker file change over time. The copies in `data/`
  are the ones used here.
- **Genetic algorithm: first trial run only.** `ga.py` has the three operators. A trial GA loop (kept outside
  the repo) was run on all 9 graphs; [GA_FINDINGS.md](GA_FINDINGS.md) has the setup, results and open
  questions. The concerns it raised:
  - **Linked pairs are not discouraged.** Mutation and crossover ignore the graph, and the fitness doesn't
    penalize similar ETFs. After 60 generations every best basket contained 96–970 linked pairs. A penalty
    term in the fitness is proposed but not implemented.
  - **No true out-of-sample test.** Prices only cover Oct 2018 – Sep 2019, the same year the Sharpe ranking was
    built from. The trial trained on Oct 2018 – Mar 2019 and tested on Apr – Sep 2019. A clean test needs later
    prices, passed to `fitness(..., prices=...)`.
  - **ETFs without prices count for nothing.** On the holdings graphs about a quarter of the ETFs have no prices,
    so the fitness ignores them whether or not they are selected.
  - **The fitness is not final.** The default is the Sharpe ratio of an equal-weight portfolio, rebalanced
    daily, with no trading costs. The metrics, the weights and the GA settings are all untuned.
