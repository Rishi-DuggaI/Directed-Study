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
[8. Limitations](#8-limitations) ·
[9. Out-of-sample evaluation, 2023–2026](#9-out-of-sample-evaluation-20232026)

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
| Daily ETF prices, 1 Oct 2019 – 30 Dec 2022 (historical period) | Yahoo Finance, same script | `data/etf_prices_2019_2022.csv` (already here) |
| Daily ETF prices, 30 Dec 2022 – 18 Nov 2026 (evaluation period) | Yahoo Finance, same script, see section 9 | `data/etf_prices_2022_2026.csv` (already here) |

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
python -m pytest tests -q        # 46 tests (16 chromosomes.py, 18 ga.py, 12 evaluate_out_of_sample.py)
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
├── evaluate_out_of_sample.py  section 9: freeze the selection, evaluate it on 2023–2026 prices
├── tests/test_chromosomes.py  16 tests for chromosomes.py
├── tests/test_ga.py           18 tests for ga.py
├── tests/test_evaluate_out_of_sample.py  12 tests for evaluate_out_of_sample.py
├── out_of_sample/             section 9 outputs (4 files)
├── chromosomes/
│   ├── aum/, min_degree/, max_degree/, sharpe/
│   │       <graph>_k<k>_seed42.json   full set: 9 graphs × k = 1, 2, 3
│   │       corr_t0p9_k3_seed1.json    larger run: 50 chromosomes
│   └── summary.csv            one row per file in the full set
├── data/
│   ├── 2019q4_nport           link to ~/Desktop/2019q4_nport (raw SEC data, not in git)
│   ├── company_tickers_mf.json
│   ├── etf_prices_all.csv     daily prices, 962 ETFs, Oct 2018 – Sep 2019
│   ├── etf_prices_2019_2022.csv  daily prices, 962 ETFs, Oct 2019 – Dec 2022
│   └── etf_prices_2022_2026.csv  daily prices, 974 ETFs, 30 Dec 2022 – 18 Nov 2026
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
  - **No true out-of-sample test in the GA trial.** Its prices only cover Oct 2018 – Sep 2019, the same year the
    Sharpe ranking was built from. The trial trained on Oct 2018 – Mar 2019 and tested on Apr – Sep 2019.
    Section 9 now evaluates a frozen chromosome set on 2023–2026 prices; the GA itself has not been rerun.
  - **ETFs without prices count for nothing.** On the holdings graphs about a quarter of the ETFs have no prices,
    so the fitness ignores them whether or not they are selected.
  - **The fitness is not final.** The default is the Sharpe ratio of an equal-weight portfolio, rebalanced
    daily, with no trading costs. The metrics, the weights and the GA settings are all untuned.

---

## 9. Out-of-sample evaluation, 2023–2026

**Research question.** If we freeze the ETFs that the historical chromosomes selected, and use nothing after
30 Dec 2022, how did that fixed list perform from 2023 through the latest data in 2026?

### Run it
From the `Volume_IS` folder:
```bash
python evaluate_out_of_sample.py
```
It takes a few seconds, writes the four files in `out_of_sample/`, and prints a short summary. Running it again
with the same inputs gives byte-identical files; `out_of_sample/run_info.json` stores a SHA-256 hash of every
input so you can tell whether an input has changed.

| Option | Default | Meaning |
|---|---|---|
| `--chromosomes` | `chromosomes/aum/overlap_t0p3_k2_seed42.json` | one or more chromosome files; their union is evaluated |
| `--historical-prices` | `data/etf_prices_2019_2022.csv` | prices up to the cutoff |
| `--evaluation-prices` | `data/etf_prices_2022_2026.csv` | prices from the cutoff on |
| `--cutoff` | `2022-12-30` | last day of the historical period |
| `--benchmark` | `VTI` | ticker of the benchmark ETF |
| `--out-dir` | `out_of_sample` | where the outputs go |

**Required inputs (all in the repo):** the chromosome file(s), `output_all/nodes.csv` (ETF ID → ticker, name,
AUM) and the two price files. No chromosomes are regenerated; the saved ones are reused as they are.

**Evaluation prices** were downloaded once, with the project's own downloader, and saved:
```bash
python ../nport_graphs/graph_building/fetch_prices.py --nodes output_all/nodes.csv \
    --start 2022-12-30 --end 2026-11-19 --out data/etf_prices_2022_2026.csv
```
Yahoo revises adjusted prices whenever a fund pays a dividend or splits, so **rerunning this download gives
slightly different numbers.** To reproduce the results, keep the saved file. Only re-download it on purpose
to extend the period, and then delete `out_of_sample/` first. `--end` is exclusive, so the last day downloaded
was 18 Nov 2026.

### Which chromosomes, and the union rule
The repository had no saved union and no saved GA output. So the union is the rule below, and it is an
**assumption**:

> **Union** = every ETF that has a 1 in at least one of the historical chromosomes being evaluated, listed once.
> `chromosomes_selecting` counts how many of those chromosomes selected it.

The default chromosome file is `chromosomes/aum/overlap_t0p3_k2_seed42.json`. Every other script uses this same
file as its default: `ga.py`, `run_ga.py`, `all_ones.py` and `tests/test_ga_operators.py`. It contains 5
chromosomes: AUM ranking on the weighted-overlap 0.3 graph, window k = 2, seed 42. Together they select
**609 unique ETFs**. 594 of them are in all 5 chromosomes. The other 15 are large funds that the random window
swapped between chromosomes: IMCB, IOO, ISHP, IWR, REVS, SHYG, SJNK, VO, VOO, VOT, VTI and 4 SEC series IDs.

Pooling all 112 chromosome files (`--chromosomes chromosomes/*/*.json`) is not a useful selection: the union
then holds 1,220 of the 1,240 ETFs, almost the whole universe.

### How a chromosome maps to ETFs (checked on every run)
- **What decides the selection:** `window_random_independent_set` in `chromosomes.py`, with the ranking from
  `rank_key` (`--rank aum` → largest 2019 AUM first).
- **What turns a basket into bits:** `encode` in `chromosomes.py`.
- **What turns bits back into ETFs:** `decode` in `chromosomes.py`, or `ga.selected_etfs`; the evaluation
  uses `ga.selected_etfs`.
- Bit i always means `canonical_order[i]`, the graph's ETF IDs sorted alphabetically.

For every chromosome, the script checks that:
- the bit string is exactly as long as `canonical_order` (1,240);
- it contains only 0s and 1s;
- `canonical_order` is sorted and has no repeats;
- decoding the bits gives exactly the saved `etfs` list and `num_selected`.

Each file is decoded with its own `canonical_order`, so files from graphs with different universes (1,240 vs
962 ETFs) can be combined safely. Example from chromosome 0:
`bit 0=1 → AADR, bit 1=0 → AAXJ, bit 2=0 → ACWI, bit 3=0 → ACWX, bit 4=1 → AFDM`.
The union is checked for duplicate ETF IDs and duplicate tickers.

### Dates
| | Date | Why |
|---|---|---|
| Holdings used for selection | report dates 30 Sep / 31 Oct 2019 | 2019q4 N-PORT |
| Holdings became public | filed 7 Nov – 30 Dec 2019 (SEC `FILING_DATE`) | Public disclosure is up to 60 days after quarter end, so all of it was public by early 2020. That is long before the cutoff. |
| Prices used for selection | AUM ranking: none; Sharpe ranking: Oct 2018 – Sep 2019 | `chromosomes.py` |
| **Cutoff** | **30 Dec 2022** (Friday) | the last trading day in the historical price file, i.e. the end of the 2019–2022 data. A selection that used any of that data could not have been made earlier. |
| Last historical daily return | 29 Dec → 30 Dec 2022 | |
| First evaluation daily return | 30 Dec 2022 close → 3 Jan 2023 close | The 30 Dec close is only the starting price, so no daily return is counted in both periods. |
| **Final data date** | **18 Nov 2026** | the last day with a benchmark price |

The saved chromosomes themselves only used information up to the end of 2019. So the 2022 cutoff is
conservative: the list could have been frozen three years earlier.

### Return measure, portfolio and benchmark
- **Return:** Yahoo Finance adjusted close (`auto_adjust=True`), which adjusts for splits and dividends. A
  cumulative return is last price ÷ first price − 1, which approximates total return with dividends
  reinvested.
- **Portfolio:** equal-weight buy-and-hold. $1 is split equally across the ETFs at the 30 Dec 2022 close and
  never rebalanced; there are no trading costs. An ETF whose prices stop early would be held at its last price
  as cash at 0%; this is the same rule as `buy_and_hold` in `all_ones.py`. In this run no ETF stopped early.
  An ETF can only enter the portfolio if it has a price on the cutoff day.
- **Benchmark: VTI** (Vanguard Total Stock Market ETF), over exactly the same dates. It is in the price data
  and measures the whole US stock market. It is a stock-only benchmark, while the selected list also holds
  bond, international and sector funds. VTI is itself in the union (2 of the 5 chromosomes).
- **Like-for-like comparison:** `not_selected_priced_at_cutoff` is the same kind of portfolio, built from the
  ETFs in the same 2019 universe that no chromosome selected.
- `ann_volatility`, `sharpe_rf0` (0% risk-free rate) and `max_drawdown` come from `ga.portfolio_metrics`, the
  same code the GA uses. `annualized_return` is compound: (1 + cumulative)^(1/years) − 1.

### Missing data: every selected ETF stays in the output
| `data_status` | Meaning | In portfolio? | ETFs |
|---|---|---|---|
| `full` | priced on the cutoff day and on the final date | yes | **463** |
| `partial_ended_early` | priced on the cutoff day, stops before the final date | yes (held as cash) | 0 |
| `partial_started_late` | no price on the cutoff day, prices only later | no | 10 |
| `no_data` | has a ticker, but Yahoo has no prices (closed, liquidated or matured) | no | 17 |
| `no_ticker` | no ticker in the SEC ticker file; listed by SEC series ID (fund closed or merged) | no | 119 |

So the portfolio covers **463 of the 609 selected ETFs (76%)**. The other 146 are listed by name in
`evaluation_by_etf.csv` with `in_portfolio = False`. They are left out, not counted as a 0% return.
`selected_full_coverage_only` is the subset of fully covered ETFs; in this run it is the same 463 funds.

**Flags in `match_note`.** The ETFs are matched across files by ETF ID. This is the ticker from the SEC file,
which is tied to the fund's SEC series ID. Doubtful cases are flagged:
- **10 × `UNCERTAIN MATCH`:** FIMU, FREI, HWIV, HWMV, HWO, KHYB, NUDG, PSET, TAOZ, TFGZ. Their ticker only
  starts trading in 2026. Most are mutual funds that later converted to ETFs, so they were never exchange-traded
  in the historical period. They are not in the portfolio.
- **3 × `CHECK`:** ITA, QUAL, SOXX. The cutoff-day price is about 3–4 times higher in the 2019–2022 file than
  in the 2022–2026 file, consistent with a split between the two downloads. Each file is adjusted consistently
  on its own, with no daily move larger than 19%, so the returns are not affected.
- Any daily move above +100% is flagged as a possible unadjusted split. No selected ETF has one. One
  not-selected fund, DFEN, has a +184% day, which slightly affects the not-selected comparison.

### Output files (`out_of_sample/`)
| File | One row per | Read it for |
|---|---|---|
| `historical_selection.csv` | selected ETF (609) | **The frozen list.** It is written before any evaluation price is read; a rerun stops with an error if the list would change. Columns: `etf_id`, `ticker`, `series_id`, `fund_name`, `holdings_report_date`, `chromosomes_selecting` / `chromosomes_total`. Two different measures, kept apart: **`score_aum_usd_2019`** is the **selection score** (2019 AUM, what `--rank aum` ranked by). **`hist_cumulative_return`** (with `hist_return_first_date` / `_last_date`) is the ETF's **return** over 1 Oct 2019 – 30 Dec 2022, which the saved chromosomes did *not* use. |
| `evaluation_by_etf.csv` | selected ETF (609) | `data_status`, `eval_first_date` / `eval_last_date` / `eval_trading_days`, `eval_cumulative_return`, `benchmark_return_same_dates` (VTI over that ETF's own dates), `excess_vs_benchmark`, `in_portfolio`, `match_note` |
| `evaluation_summary.csv` | portfolio (4) | start/end date, ETFs included and excluded, cumulative and annualized return, volatility, Sharpe, max drawdown, `cumulative_minus_benchmark` |
| `run_info.json` | – | cutoff, first evaluation return, final data date, status counts, input files and their SHA-256 hashes |

### Results (30 Dec 2022 → 18 Nov 2026)
| Portfolio | ETFs | Cumulative | Annualized | Volatility | Sharpe (rf 0) | Max drawdown |
|---|---|---|---|---|---|---|
| Selected (equal weight, buy and hold) | 463 | **+52.9%** | 11.5% | 12.9% | 0.91 | −13.3% |
| Benchmark VTI | 1 | **+97.6%** | 19.2% | 15.2% | 1.23 | −19.3% |
| Not selected, same universe | 499 | +65.8% | 13.9% | 14.0% | 1.00 | −16.1% |

- Of the 463 fully covered selected ETFs, 46 beat VTI over the same dates and 25 lost money. The median ETF
  returned +49%.
- **In this window, the frozen list did not hold up on returns.** It earned about 45 percentage points less
  than VTI, and 13 less than the ETFs it left out. It was less volatile and fell less at its worst point. That
  is what an equal-weight mix of mostly non-overlapping funds (bonds, international, sectors) would be
  expected to do in a strong US-stock market.
- **Diversification and return are separate questions.** The selection criterion was diversification: no two
  ETFs share more than 30% of their holdings, with ties broken by AUM. It was never a return forecast, so these
  return figures do not test whether the list stayed diversified. That would need 2026 holdings for the same
  funds, e.g. the `../nport_graphs` 2026 data.
- **One window, one result.** This is evidence for 2023–2026 only, a period led by large US stocks. Another
  period could rank the portfolios differently.

### Limitations specific to this evaluation
- **Survivorship.** 136 of the 609 selected ETFs (22%) have no usable prices: Yahoo drops delisted funds, and
  the 2026 SEC ticker file has no ticker for closed ones. Some of these are not failures. The six iBonds funds
  matured as designed in 2024–25. The Russia funds (RSX, RSXJ, FLRU) were frozen after 2022. We cannot tell
  whether including them would raise or lower the result. The not-selected group has the same problem
  (132 excluded).
- **The universe uses a 2026 ticker file**, so 2019 mutual funds that later became ETFs appear as ETFs. These
  are the 10 `UNCERTAIN MATCH` rows.
- **Equal weight, no costs, cash at 0%**: a simplification, not a realistic portfolio.
