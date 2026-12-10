# Explainable ETF Portfolio Optimization Using Graph Algorithms and Relative-Value Signals

**Directed study final report · Department of Computer Science, Boston University · December 2026**

## 1. Introduction and hypothesis

An exchange-traded fund (ETF) is a basket of securities, such as stocks or bonds, that trades on an exchange like a
single stock. Many ETFs hold nearly the same securities under different names. Several S&P 500 funds, for example,
own the same 500 companies. An investor who buys five "different" ETFs can therefore end up exposed to the same
stocks five times.

**Research question.** Can graph algorithms choose a set of ETFs with little holdings overlap, and does such a set
hold up on data that arrived after it was chosen?

**Hypothesis.** The repository does not record a formal hypothesis. We state the one our experiments can test:

- *Overlap:* a basket chosen as an independent set (defined in section 2) of a holdings-similarity graph contains no
  pair of substantially overlapping funds, while the full ETF universe contains many such pairs.
- *Performance:* a basket selected only from data available at a cutoff will match the S&P 500 and the equal-weight
  ETF universe on risk-adjusted return over a later holdout, with smaller drawdowns.

## 2. Methods and project development

We present the stages in the order they were committed to the repository (September–December 2026).

**Stage 1: visualizing overlap (September 2026).** We started from 11,112 holdings rows for 159 technology-related
funds ([data/README.md](../data/README.md)) and a survey of existing overlap tools
([ETF and Asset Network Visualization.pdf](../ETF%20and%20Asset%20Network%20Visualization.pdf)). The survey noted
that commercial tools show pairwise overlap, not network structure. We built a bipartite fund–stock matrix *B* and
projected it onto stocks: two stocks are linked by the number of funds holding both. We then clustered funds with
k-means, written from scratch, on unit-normalized weight vectors. The four clusters grouped funds by what they held
(mega-cap tech, growth and thematic, semiconductors, biotech), which motivated measuring overlap *between funds*
directly.

```python
# etf-overlap/src/analysis.py — module code and kmeans() (adapted)
held_by = B.sum(0)                        # node size = funds holding each stock
C = B[:,top].T @ B[:,top]                 # edge weight = funds holding both stocks (top 40)
for _ in range(iters):                    # inside kmeans(), per restart
    lab = ((X[:,None]-c[None])**2).sum(-1).argmin(1)                                    # assignment
    new = np.array([X[lab==j].mean(0) if (lab==j).any() else c[j] for j in range(k)])  # update
    if np.allclose(new,c): break
    c = new
```
Notice that the stock graph is a single matrix product, *BᵀB*.
Source: [etf-overlap/src/analysis.py](../etf-overlap/src/analysis.py).

**Stage 2: ETF similarity graphs (October 2026).** We moved to every ETF that reports holdings to the SEC on
Form N-PORT, using the 2026 Q2 data: 4,237 ETFs. Each ETF is a node, and an edge means "too similar". We tested three
definitions, each at three thresholds. **Jaccard**: shared holdings ÷ all holdings of either fund, ignoring weights.
**Weighted overlap**: Σ min(*w*ᴬ, *w*ᴮ) over shared securities, the share of the portfolio the two funds have in
common. **Return correlation**: Pearson correlation of daily returns. Before computing overlap, we drop derivatives,
shorts, cash and securities-lending collateral, then rescale the remaining weights to 100%.

```python
# similarity_matrices() and make_graph() (adapted)
inter = (B @ B.T).toarray()                         # shared holdings → Jaccard = inter / union
for j in range(s):                                  # weighted overlap, one security at a time
    lo, hi = Wc.indptr[j], Wc.indptr[j + 1]
    if hi - lo < 2:
        continue
    r, v = Wc.indices[lo:hi], Wc.data[lo:hi]        # funds holding security j, and their weights
    ov[np.ix_(r, r)] += np.minimum.outer(v, v)
hit = np.isfinite(vals) & (vals > threshold)        # an edge only above the threshold
```
Notice that overlap accumulates one security at a time: the cost is the sum, over securities, of the squared number
of funds holding each one, not (fund pairs × securities).
Source: [nport_graphs/graph_building/nport_to_graphs.py](../nport_graphs/graph_building/nport_to_graphs.py);
correlation uses `sub.corr(min_periods=...)` in `correlation_matrix()`.

**Stage 3: greedy selection.** A portfolio with no redundant pair is an **independent set**: a set of nodes with no
edge between any two. Maximum independent set is NP-hard, so we used greedy heuristics. Each repeatedly picks one
ETF, adds it, and deletes it and its neighbors. The rules differ only in which ETF they pick: fewest current
neighbors, most neighbors, largest assets under management (AUM), or **GWMIN**, the weighted greedy rule. GWMIN
picks the ETF with the largest *w*/(degree + 1), where *w* is a scaled Sharpe ratio (return per unit of volatility) from 30 months of
N-PORT monthly returns.

```python
def greedy_independent_set(adj, pick):       # nport_graphs/IS/independent_set.py (docstring omitted)
    g = copy.deepcopy(adj)
    chosen = set()
    while g:
        v = pick(g)
        chosen.add(v)
        delete_nodes(g, {v} | g[v])
    return chosen
# pick rules in is_min_degree, is_volume, is_gwmin:
lambda g: min(g, key=lambda v: (len(g[v]), v))                        # fewest neighbors
lambda g: min(g, key=lambda v: (-capital[v], v))                       # largest AUM
lambda g: min(g, key=lambda v: (-w[v] / (len(g[v]) + 1), -w[v], v))    # GWMIN
```
Notice that ties fall back to the ETF name, so every run is deterministic.
Source: [nport_graphs/IS/independent_set.py](../nport_graphs/IS/independent_set.py).

We also computed **vertex covers**: sets that touch every edge, read as "candidates to drop". Besides greedy rules, we
computed the complement of an independent set and the textbook matching-based 2-approximation.

```python
def vc_from_independent_set(adj, independent_set):     # nport_graphs/VC/vertex_cover.py
    return set(adj) - set(independent_set)

def vc_matching(adj):
    cover = set()
    for u, v in sorted(edges(adj)):
        if u not in cover and v not in cover:
            cover |= {u, v}
    return cover
```
Notice that both endpoints of each matched edge go into the cover, which gives the factor-2 guarantee.
Source: [nport_graphs/VC/vertex_cover.py](../nport_graphs/VC/vertex_cover.py).

Across the 9 all-ETF graphs, GWMIN produced the highest total Sharpe weight every time. It beat the best unweighted
rule by 2.3% (correlation 0.95) to 12.3% (Jaccard 0.1). All sets passed independence, maximality and coverage checks
([results/all_summary.csv](../nport_graphs/results/all_summary.csv), 20 unit tests). The graph definition mattered
more than the rule: raising the overlap threshold from 0.2 to 0.5 grew the GWMIN set from 1,540 to 2,801 ETFs. But a
2026 snapshot leaves no later data to test performance on.

**Stage 4: a 2019 rebuild and randomized baskets (October 2026).** We rebuilt the 9 graphs from Q4 2019 N-PORT, the
first public quarter: 1,240 ETFs, 962 of them with Yahoo prices for the correlation graphs
([Volume_IS/README.md](../Volume_IS/README.md)). To prepare for a genetic algorithm, we needed many candidate
baskets, not one. We made the greedy step random: pick uniformly from the *k* best-ranked ETFs. Each basket is
written as a **chromosome**: a 0/1 string with one bit per ETF in alphabetical order. We generated 112 chromosome
files: 4 rankings × 9 graphs × *k* = 1–3, plus one extra seed per ranking on correlation 0.9.

```python
def window_random_independent_set(adj, key, k, rng):     # Volume_IS/chromosomes.py (docstring omitted)
    g = copy.deepcopy(adj)
    basket = set()
    while g:
        window = heapq.nsmallest(k, g, key=lambda v: key(g, v))
        pick = rng.choice(window)
        basket.add(pick)
        delete_nodes(g, {pick} | g[pick])
    return basket

def encode(basket, canonical):
    return "".join("1" if v in basket else "0" for v in canonical)
```
Notice that *k* = 1 reproduces the deterministic greedy rules of Stage 3.
Source: [Volume_IS/chromosomes.py](../Volume_IS/chromosomes.py).

**Stage 5: genetic search (late October–November 2026).** We implemented three operators. Fitness is the Sharpe ratio
of an equal-weight, daily-rebalanced portfolio of the selected ETFs. Mutation flips random bits. Crossover cuts both
parents at the same random points and alternates segments.

```python
# Volume_IS/ga.py — fitness_report(), mutate(), crossover() (adapted)
port = window[priced].pct_change(fill_method=None).mean(axis=1, skipna=True).iloc[1:]
fitness = sum(w * portfolio_metrics(port)[m] for m, w in weights.items())   # default {"sharpe": 1}
for i in rng.sample(range(len(bits)), num_flips):                              # mutate
    bits[i] = "1" if bits[i] == "0" else "0"
bounds = [0, *sorted(rng.sample(range(1, n), num_slices - 1)), n]               # crossover
for s, (a, b) in enumerate(zip(bounds, bounds[1:])):
    first, second = (parent1, parent2) if s % 2 == 0 else (parent2, parent1)
    child1.append(first[a:b]); child2.append(second[a:b])
```
Notice that neither operator consults the graph, so a child can contain linked pairs.
Source: [Volume_IS/ga.py](../Volume_IS/ga.py); a parallel version is in
[Volume_IS/ga_operators.py](../Volume_IS/ga_operators.py).

A first GA trial ran 60 generations per graph, training on October 2018–March 2019 and testing on April–September
2019 ([GA_FINDINGS.md](../Volume_IS/GA_FINDINGS.md); the loop itself was kept outside the repository). Test-period
Sharpe rose about 2–4×; on correlation 0.9, for example, it went from 0.45 to 1.14. But every final basket contained
96–970 linked pairs. The GA raised fitness partly by breaking the independence rule. We proposed a penalty,
fitness − λ × (linked pairs), but did not implement it.

A second implementation ("Algorithm 1", [Volume_IS/run_ga.py](../Volume_IS/run_ga.py)) starts from random
chromosomes. Its fitness sums cumulative returns over three windows, and it keeps the best *P* of parents and
offspring.

```python
# run_ga.py — compute_multi_window_fitness() and run_classical_ga() (adapted)
for start_date, end_date in WINDOWS:          # 2019–22, 2020–23, 2021–24
    period_prices = prices_df.loc[start_date:end_date, valid_etfs].dropna(axis=1, how='all')
    if period_prices.empty or len(period_prices) < 2:
        continue
    portfolio_daily_returns = period_prices.pct_change().dropna().mean(axis=1)   # empty check omitted
    accumulated_return += (1 + portfolio_daily_returns).prod() - 1.0
top_indices = np.argsort(combined_fits)[::-1][:P]     # elitist replacement
```
Notice that the later windows extend into 2023–2024, which would overlap our holdout if later prices were supplied.
This work stopped before completion. The script reads a price file that ends in September 2019, so only the first
window has data. The `p` argument is ignored (0.05 is hard-coded), the independent-set seeding is commented out, and
no output was saved.

**Relative-value signals.** The project title names them, but the repository contains no implementation or notes on
them. The only return-based signals used are absolute Sharpe ratios, so this report does not evaluate relative value.

## 3. Experiment and results

**Data.** Holdings come from SEC Form N-PORT, Q4 2019 (holdings dates 30 September and 31 October 2019, filed
7 November–30 December 2019). Daily prices are Yahoo Finance adjusted closes, which reinvest dividends. The benchmark
is the S&P 500 Total Return index (Yahoo `^SP500TR`), and the cash rate is the 13-week Treasury bill yield (`^IRX`).

**Selection.** The candidates are the 5 chromosomes in the project's default file: AUM ranking, weighted-overlap 0.3
graph, *k* = 2. Two ETFs are linked there when more than 30% of their portfolios coincide. We scored each candidate
with the GA fitness, using only prices from 1 October 2019 to 30 December 2022. Chromosome 1 scored 0.3769, ahead of
the others (0.3762–0.3769). Its 602 selected ETFs carried forward. The 459 of them priced at the 30 December 2022 close
received equal weights and were held without rebalancing or trading costs.

**Boundary year.** Our "2019–2022" and "2022–2026" price files share one day, 30 December 2022. That close is the
purchase price and the holdout's starting value, never a return counted in both periods. The first holdout return is
30 December 2022 → 3 January 2023, and the holdout ends 18 November 2026 (974 daily returns). The script writes the
frozen basket to disk before reading any holdout price
([backtest_vs_sp500.py](../Volume_IS/backtest_vs_sp500.py)).

**Second benchmark.** The equal-weight eligible universe holds all 962 of the 1,240 ETFs priced at the cutoff, under
the same rules. It tests whether *selecting* within our universe added value.

| 30 Dec 2022 → 18 Nov 2026 | Selected basket | S&P 500 (total return) | Eligible universe |
|---|---|---|---|
| Holdings | 459 ETFs | index | 962 ETFs |
| Cumulative return | **+52.7%** | **+101.1%** | +59.6% |
| Compound annual growth rate | 11.5% | 19.7% | 12.8% |
| Annualized volatility | 12.9% | 14.8% | 13.4% |
| Sharpe ratio (T-bill rate) | 0.57 | 1.00 | 0.64 |
| Maximum drawdown (worst peak-to-trough fall) | −13.3% | −18.7% | −14.7% |
| Linked pairs, 2019 overlap graph | **0** | – | 5,811 |

*Source: [summary_full_period.csv](../Volume_IS/out_of_sample/backtest/summary_full_period.csv) and
[diversification.csv](../Volume_IS/out_of_sample/backtest/diversification.csv).*

The basket trailed the S&P 500 by 48.4 percentage points and the universe by 6.9. It led the S&P 500 in one calendar
year (2025, +3.5 points) and in 159 of 723 trailing 12-month windows (22%), all ending between 13 November 2025 and
8 September 2026. Its smaller drawdown came mainly from the April 2025 sell-off. In 2023 and 2026 the basket fell
further than the index within the year. These results are robust to the choice of candidate: all 5 chromosomes
returned +52.5% to +52.7%. An earlier evaluation of the union of the 5 baskets against a total-market fund (VTI)
reached the same conclusion: +52.9% against +97.6% ([docs/etf-evaluation.md](etf-evaluation.md)).

On overlap, the basket has zero pairs of funds sharing more than 30% of their 2019 holdings. In the universe, 675 of
the 962 ETFs (70%) have at least one such near-duplicate.

## 4. Conclusion and limitations

**Answer.** Graph algorithms do select ETF baskets free of holdings overlap, and do so quickly and verifiably. The
basket chosen with data through 2022, however, did not hold up on performance afterwards. It trailed the S&P 500 and
the equal-weight universe on both return and Sharpe ratio, and led only on maximum drawdown.

- **Supported:** the overlap half of the hypothesis, measured on the 2019 holdings used for selection.
- **Not supported:** matching the benchmarks on risk-adjusted return (0.57 against 1.00 and 0.64).
- **Partly supported:** smaller drawdowns over the whole holdout, though not within every year.
- **Open:** whether the basket *stayed* non-overlapping (we did not re-measure overlap on 2023–2026 holdings), whether
  the GA can improve fitness while keeping independence, and the relative-value component of the title.

**Limitations.** About 24% of the selected ETFs (143 of 602), and a similar share of the universe, have no usable
prices, mostly funds that have since closed. This survivorship gap could shift either result. The universe uses a
2026 ticker file. The test is retrospective rather than pre-registered: the selection used no holdout data, but the
default chromosome file was chosen in 2026, and an earlier evaluation had already examined the holdout. The holdout is
a single 3.9-year window led by large US stocks, an environment that favours concentrated equity over a diversified
mix of bond, international and sector funds. Trading is idealized: no costs and no rebalancing. Finally, the GA trial
results come from code not saved in the repository.

## 5. Next steps

1. **Penalized genetic search with a clean holdout.** Change: add −λ × (linked pairs) to the fitness and train only
   on 2019–2022 prices. Measure: holdout Sharpe and drawdown against the same two benchmarks, and linked pairs, as λ
   varies. Question: does search add risk-adjusted return without giving up the independence property?
2. **Re-measure overlap after the cutoff.** Change: rebuild the overlap graph from 2026 holdings (already available
   in [nport_graphs](../nport_graphs/README.md)) for the same 459 funds. Measure: linked pairs and mean pairwise overlap
   in 2026 against 2019. Question: does a non-overlapping basket stay non-overlapping as funds rebalance?
3. **Rolling selection windows.** Change: repeat the freeze-and-hold test at several cutoffs (for example, yearly),
   reselecting from the N-PORT filings available at each one. Measure: the distribution of return and Sharpe
   differences across windows. Question: is the 2023–2026 shortfall specific to one US-led market, or a property of
   the selection rule?
