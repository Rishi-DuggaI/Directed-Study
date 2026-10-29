# First genetic-algorithm run: findings

A first run of a genetic algorithm (GA), using the operators in `ga.py` (fitness, mutation, crossover). It
starts from the chromosomes in `chromosomes/` and was run separately on each of the 9 similarity graphs.

**In short:** the GA raises the Sharpe ratio a lot on every graph, including on months it was not trained on.
But its final baskets are no longer independent sets: each one contains between 96 and 970 pairs of ETFs that
the graph links as too similar. Before these results can be trusted, the GA has to discourage linked pairs.
The proposed fix is a penalty in the fitness (see the end of this document).

---

## How the run was set up

| Setting | Value |
|---|---|
| Graphs | all 9, one GA run each. Baskets from different graphs can't be mixed: the correlation graphs have 962 ETFs, the others 1,240, and "linked" means something different on each graph. |
| Starting population | every chromosome made for that graph (all 4 rankings, k = 1, 2, 3), duplicates removed: 41–44 per graph, 233 for corr 0.9 (it also has the 50-chromosome runs). The population size stays at this number. |
| Fitness | Sharpe ratio of an equal-weight portfolio of the selected ETFs, rebalanced daily, 0% risk-free rate (the `ga.py` default) |
| Training period | Oct 2018 – Mar 2019: the GA optimizes fitness on these months |
| Test period | Apr – Sep 2019: never seen by the GA, used only to score the final basket |
| Parent selection | tournament: the fittest of 3 chromosomes drawn at random |
| Crossover | `crossover(p1, p2, num_slices=4)`: 3 random cut points, segments alternate |
| Mutation | `mutate(child, num_flips=5)` on every child |
| Elitism | the 2 best chromosomes are copied unchanged into the next generation |
| Generations | 60 |
| Random seed | 0 |

---

## Results

"Start" is the best chromosome in the starting population, judged on the training months. "GA" is the best
chromosome after 60 generations. A *linked pair* is two selected ETFs that share an edge in the graph.

| Graph | Start: Sharpe (train / test) | GA: Sharpe (train / test) | Start: ETFs | GA: ETFs | GA: linked pairs |
|---|---|---|---|---|---|
| Correlation 0.8 | 0.31 / 0.73 | 1.13 / 1.06 | 310 | 294 | 970 |
| Correlation 0.9 | 0.15 / 0.45 | 1.17 / 1.14 | 400 | 335 | 294 |
| Correlation 0.95 | 0.04 / 0.35 | 0.51 / 0.60 | 574 | 480 | 197 |
| Jaccard 0.1 | 0.19 / 0.45 | 1.10 / 1.21 | 323 | 365 | 433 |
| Jaccard 0.2 | 0.14 / 0.28 | 0.63 / 0.70 | 585 | 534 | 227 |
| Jaccard 0.3 | 0.08 / 0.25 | 0.52 / 0.53 | 698 | 634 | 115 |
| Overlap 0.2 | 0.21 / 0.28 | 0.98 / 0.95 | 418 | 417 | 329 |
| Overlap 0.3 | 0.08 / 0.29 | 0.54 / 0.66 | 644 | 602 | 375 |
| Overlap 0.5 | 0.00 / 0.22 | 0.41 / 0.46 | 843 | 695 | 96 |

Every starting chromosome has 0 linked pairs, because the generator builds independent sets.

Example, correlation 0.9, best chromosome every 10 generations:

| Generation | Train Sharpe | Test Sharpe | ETFs | Linked pairs |
|---|---|---|---|---|
| 1 | 0.15 | 0.45 | 400 | 0 |
| 10 | 0.36 | 0.66 | 397 | 89 |
| 20 | 0.59 | 0.77 | 404 | 138 |
| 30 | 0.71 | 0.85 | 381 | 213 |
| 40 | 0.86 | 0.98 | 367 | 274 |
| 50 | 1.00 | 1.15 | 349 | 174 |
| 60 | 1.17 | 1.14 | 335 | 294 |

---

## What the results show

1. **The operators work.** On every graph the GA's best basket has a much higher Sharpe than the best starting
   basket, on the test months as well as the training months: about 2–4 times higher on the test months.
   Fitness was still rising at generation 60, so a longer run would go higher.
2. **The baskets stop being independent sets.** The linked pairs rise steadily from generation 1. Mutation
   and crossover don't use the graph, and the fitness doesn't reward avoiding similar ETFs, so the GA adds
   them whenever that helps the Sharpe. Part of the gain probably comes from breaking the rule this project is
   built on.
3. **The final baskets are very different from the starting ones.** On correlation 0.9, the GA basket added
   90 ETFs and dropped 155 compared with the best starting basket.
4. **The basket shrinks on most graphs.** Fewer ETFs means more room to drop low-Sharpe funds. Nothing in the
   fitness rewards or limits basket size.

---

## Concerns

1. **Linked pairs are not discouraged (the main issue).** See finding 2.
2. **The test months are not truly out of sample.** The `sharpe` ranking that built some starting
   chromosomes used Sharpe ratios from Oct 2018 – Sep 2019, which includes the test months. A clean test needs
   prices from after Sep 2019. `fitness(..., prices=...)` accepts another price table.
3. **ETFs without prices count for nothing.** On the holdings graphs (Jaccard, overlap) about a quarter of the
   ETFs have no 2018–19 prices. The fitness ignores them, so the GA has no reason to add or drop them. For
   example, the overlap 0.2 basket selects 417 ETFs, but only 282 of them have prices.
4. **The fitness is Sharpe only, and the setup is untuned.** The metrics, their weights, the population size,
   the mutation rate, the number of slices and the number of generations are all first guesses. This was one
   run with one random seed.
5. **Equal weights, no costs.** Every selected ETF gets the same weight, rebalanced daily, with no trading
   costs. This is a simplification, not a realistic portfolio.

---

## Proposed next step: a penalty for linked pairs

Keep mutation and crossover as they are, and subtract a cost for each linked pair from the fitness:

> fitness = Σ weight × metric − λ × (number of linked pairs)

λ sets how strongly similar ETFs are discouraged. A large λ makes the GA restore independent sets; a small λ
lets it trade a few linked pairs for a better Sharpe. This is not implemented yet.

**Questions for the meeting:**
- What should λ be? Should the penalty count linked pairs, or the share of selected ETFs that have a link?
- Which metrics and weights should the fitness use?
- Where should out-of-sample prices come from (e.g. Oct 2019 – Sep 2020)?
- Should ETFs without prices be excluded from chromosomes, or penalized?
