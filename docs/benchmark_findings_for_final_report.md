# Benchmark and persistence findings for the final report

*Handoff document for updating "Explainable ETF Portfolio Optimization Using Graph Algorithms and Relative-Value
Signals". Every number below was computed from the project's saved data on 10 Dec 2026 and reconciles to the
underlying daily return series (see "Verification").*

## Summary

**Question 1: how did our selection methods compare with the S&P 500 and an actively managed fund?**
They trailed both by wide margins, in both periods. We tested 573 unique ETF baskets produced by our graph methods.
Across all 573, no basket beat the S&P 500, Fidelity Contrafund (FCNTX), or even an equal-weight portfolio of our
whole ETF universe on cumulative return, in either period.

- **Later period (30 Dec 2022 → 18 Nov 2026):** the best early-period basket among those built purely from 2019 data
  (A1) returned **+55.3%**. The S&P 500 returned **+101.1%** and FCNTX **+147.3%**, gaps of **−45.8** and **−92.0
  percentage points**.
- **Early period (30 Dec 2019 → 30 Dec 2022):** the same basket returned **+7.6%**, against **+25.2%** for the S&P 500
  and **+18.5%** for FCNTX.
- **Our baskets led only on risk.** In the later period A1 was less volatile (12.8% against 14.8% and 17.0%) and fell
  less at its worst (−13.7% against −18.7% and −19.8%). Its Sharpe ratio was still far lower: 0.61, against 1.00 for
  the S&P 500 and 1.21 for FCNTX.

**Question 2: did the 2019–2022 winners keep winning in 2022–2026?**
Relative to each other, yes; relative to the benchmarks, no.

- **Rankings persisted.** Among the 191 baskets built purely from 2019 data, the Spearman rank correlation between
  early and later Sharpe ratio is **0.96** (0.94 for annualized return). 17 of the 19 early top-decile baskets were
  still in the later top decile.
- **The three early Sharpe leaders stayed near the top.** They ranked 10th, 12th and 22nd of 191 on later Sharpe.
- **The early "smallest drawdown" leader did not persist.** It fell to 187th of 191 on Sharpe and 107th on drawdown.
- **The shortfall against the benchmarks also persisted.** The early winners beat the S&P 500 in 18 of 46 later months
  (39%) and 4 of 15 quarters (27%), and FCNTX in 16 of 46 months (35%) and 5 of 15 quarters (33%).

**The leader depends on the measure.** FCNTX led on return in the later period, and on Sharpe ratio too (1.21 against
the S&P 500's 1.00), but it had the deepest later drawdown (−19.8%). Our baskets led on volatility and drawdown in both
periods. The S&P 500 led on return and Sharpe in the early period.

## Methods

### Project background (for a reader without the repository)

Each candidate is a basket of ETFs in which no two funds are "too similar". The baskets come from a graph: each ETF
is a node, and an edge links two ETFs that exceed a similarity threshold. A greedy algorithm, made random by picking
among the *k* best-ranked ETFs, then builds an independent set: a basket with no edge between any two members. Each
basket is stored as a 0/1 string called a chromosome. The project generated 596 chromosomes, in 112 files.

- **Graphs:** 9 in total.
  - Jaccard holdings overlap at thresholds 0.1, 0.2 and 0.3.
  - Weighted holdings overlap, Σ min(wᴬ, wᴮ), at thresholds 0.2, 0.3 and 0.5.
  - Daily return correlation at 0.8, 0.9 and 0.95.
- **Rankings:** 4.
  - Largest AUM first (`aum`).
  - Fewest similar funds first (`min_degree`).
  - Most similar funds first (`max_degree`).
  - Scaled Sharpe ÷ (degree + 1) (`sharpe`).
- **Window size:** *k* = 1, 2 or 3.

The ETF universe is the 1,240 ETFs that filed SEC Form N-PORT for Q4 2019.

### Dates

Each daily return belongs to exactly one period.

| Item | Date | Basis |
|---|---|---|
| Information available | **30 Dec 2019** | Every one of the 1,240 N-PORT filings was filed between 7 Nov and 30 Dec 2019. The later of filing date and report date + 60 days is also ≤ 30 Dec 2019 for all of them. Rankings based on prices used Oct 2018 – Sep 2019 data. |
| Eligible start | 30 Dec 2019 close | The first date every candidate could exist. All candidates share it. |
| **Early period** | 30 Dec 2019 close → **30 Dec 2022** close | 757 daily returns (first return 31 Dec 2019) |
| **Later period** | 30 Dec 2022 close → **18 Nov 2026** close | 974 daily returns (first return 3 Jan 2023). Same holdout as the existing backtest. |
| Full common period | 30 Dec 2019 → 18 Nov 2026 | 1,731 daily returns |

The 30 Dec 2022 cutoff and the 18 Nov 2026 end date are the project's existing ones. The early period starts on
30 Dec 2019 rather than the project's earlier 1 Oct 2019 training start, because the filings were not all public
before then. Starting on 1 Oct 2019 instead changes almost nothing: the Spearman correlation of early Sharpe ratios
between the two start dates is 0.998 for Group A, and its top three are the same baskets in a different order.

### Candidates and point-in-time groups

There are 573 unique baskets: 23 of the 596 chromosomes duplicate another basket and were merged. They fall into two
groups:

- **Group A, near point-in-time (191 baskets):** holdings graphs (Jaccard and weighted overlap) with the `aum`,
  `min_degree` or `max_degree` ranking. These use only 2019 N-PORT data.
- **Group B, retrospective (382 baskets):** any basket built on a correlation graph or the `sharpe` ranking. Both need
  2018–19 Yahoo prices that were downloaded in 2026, and Yahoo drops funds that later closed. Whether an ETF could
  enter these baskets therefore depended on it surviving to 2026, which is later information. As a result, all but one
  of the Group B winners' holdings have prices through 2026. These baskets are reported separately and kept out of the
  out-of-sample comparison.

Excluded altogether:
- the project's 2026-holdings selections (built from 2026 data);
- the genetic-algorithm trial (its outputs were not saved);
- the second GA script (no output).

### Portfolio rules

These are the existing backtest's rules, applied unchanged.
- **Weights:** equal weights over a basket's ETFs that have a price at the period's starting close.
- **Holding:** buy-and-hold, with no rebalancing inside a period.
- **Fund closures:** an ETF that stops trading is held as cash at 0%.
- **Costs:** no trading costs, taxes or loads.
- **At the cutoff:** each frozen basket is re-set to equal weights over its ETFs priced on 30 Dec 2022, exactly as in
  the existing backtest.
- **Full period:** the early path chained to the later path, so the full return equals (1 + early) × (1 + later) − 1.

### Ranking rules

Ranking is done within each group, using early-period data only.
- **Primary metric:** early-period Sharpe ratio.
- **Winners:** the top 3 by Sharpe, plus the leader by CAGR and the leader by smallest maximum drawdown, with
  duplicates removed. In both groups, the Sharpe #1 basket was also the CAGR leader.
- **Freezing:** each winner's ETF list and rule were frozen at the cutoff.
- **Later ranks:** computed among the same group's candidates.

### Benchmarks

The benchmark choices and the checks below were fixed before any comparative return was computed.

**S&P 500:** the S&P 500 Total Return index (Yahoo `^SP500TR`), which reinvests dividends and carries no fees. As a
cross-check, SPY's dividend-adjusted price returned 1.6 points less over the full period, roughly its expense ratio.

**Fidelity Contrafund (FCNTX):** the active-fund benchmark.
- *Mandate (Yahoo Finance fund profile):* an actively managed fund that "normally invests primarily in common stocks"
  of "domestic and foreign issuers" whose value the adviser believes is "not fully recognized", in "growth stocks or
  value stocks or both".
- *Composition at download:* 96.6% stocks, 1.2% cash, no bonds. 33% is in technology, and the top 9 holdings make up
  about 37% (NVIDIA, Amazon, Meta, Apple, SpaceX, Alphabet, Microsoft, Eli Lilly, Visa).
- *Data coverage:* daily NAV for all 1,733 trading days from 27 Dec 2019 to 18 Nov 2026, matching the ETF calendar
  exactly. The largest daily move is −11.8% (16 Mar 2020).
- *Distributions:* Yahoo's adjusted NAV reinvests them. Rebuilding total return from the raw NAV plus the 13
  distributions in the window gives +192.95%, against +193.07% from the adjusted series.
- *Why FCNTX was kept:* it met every check. A different active US equity fund would not fix the main exposure gap,
  because our baskets are multi-asset.

**Mandate differences.** Both benchmarks are almost entirely stocks, mostly US large-cap: FCNTX is
growth-tilted and may hold foreign stocks. Our baskets each hold hundreds of ETFs spanning US and international stocks,
sectors, bonds and municipals. This mismatch is material: it explains much of the gap in a period led by US large caps.

**Fees.** ETF and FCNTX returns are net of each fund's own expenses. Yahoo lists FCNTX's net expense ratio as 0.74%; we
did not check this against the prospectus. The S&P 500 index has no fees. Our backtest charges no trading costs.

### Metrics

All metrics come from daily total-return values, in US dollars.
- **Cumulative return:** ending value ÷ starting value − 1.
- **CAGR:** the compound annual growth rate, using years = calendar days ÷ 365.25.
- **Volatility:** the sample standard deviation of daily returns × √252.
- **Sharpe ratio:** mean of (daily return − daily T-bill rate) ÷ its standard deviation × √252. The daily rate comes
  from the prior day's 13-week Treasury bill yield (Yahoo `^IRX`), which averaged 0.8% a year in the early period and
  4.5% in the later period.
- **Maximum drawdown:** the largest peak-to-trough fall of the daily value.
- **Calendar months and quarters:** compounded from daily values, each from the previous period's last close.
  - The first month and quarter (Dec 2019, Q4 2019) contain one day and are partial.
  - The last month and quarter (Nov 2026, Q4 2026) end on 18 Nov and are partial.
  - Win shares use full later-period periods only: 46 months (Jan 2023 – Oct 2026) and 15 quarters (Q1 2023 – Q3 2026).
- **Rolling 12-month returns:** trailing 252 trading days on the full chained series, giving 1,480 windows. Consecutive
  windows overlap, so the shares describe consistency, not independent evidence.

## Results

### Benchmark comparison

| Series | Early cum. | Early Sharpe | Early max DD | Later cum. | Later CAGR | Later vol. | Later Sharpe | Later max DD | Full cum. | Full Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|
| S&P 500 (total return) | +25.2% | 0.39 | −33.8% | **+101.1%** | 19.7% | 14.8% | 1.00 | −18.7% | +151.7% | 0.63 |
| Fidelity Contrafund (FCNTX) | +18.5% | 0.32 | −32.6% | **+147.3%** | 26.2% | 17.0% | **1.21** | −19.8% | **+193.1%** | **0.70** |
| Equal-weight universe (962 ETFs) | +8.8% | 0.20 | −32.7% | +59.6% | 12.8% | 13.4% | 0.64 | −14.7% | +73.7% | 0.40 |
| A1, Group A Sharpe and CAGR leader | +7.6% | 0.18 | −31.8% | +55.3% | 12.0% | 12.8% | 0.61 | −13.7% | +67.0% | 0.37 |
| A4, Group A smallest-drawdown leader | +2.3% | 0.08 | −28.3% | +45.5% | 10.1% | 13.2% | 0.47 | −13.2% | +48.8% | 0.28 |
| Prior primary basket (existing report) | +5.0% | 0.14 | −30.7% | +52.7% | 11.5% | 12.9% | 0.57 | −13.3% | +60.2% | 0.34 |
| *B1, Group B leader (retrospective)* | *+8.2%* | *0.19* | *−29.5%* | *+51.8%* | *11.3%* | *11.2%* | *0.63* | *−11.8%* | *+64.3%* | *0.38* |

*A2 and A3 are within 0.3 points of A1 on every return; all rows are in Appendix Table A1. Early CAGRs: S&P 500 7.8%,
FCNTX 5.8%, A1 2.5%. Full CAGRs: S&P 500 14.3%, FCNTX 16.9%, A1 7.7%.*

- **Return leader:** the S&P 500 in the early period, FCNTX in the later and full periods.
- **Risk leader:** our baskets had the lowest volatility and smallest drawdowns in every period. In the early period
  the COVID crash (trough 23 Mar 2020) dominated every series' drawdown.
- **No candidate beat the equal-weight universe.** The universe beat all 573 baskets on cumulative return in both
  periods: Group A ranged +1.5% to +7.6% early and +44.5% to +55.6% later.

### Early-winner tracking

Ranks are within the same group: 191 baskets in Group A and 382 in Group B. Differences are in percentage points of
later cumulative return.

| ID | Basket (ranking / graph / k / chromosome) | Why selected | Early Sharpe rank | Later Sharpe rank | Later CAGR rank | Later cum. | Later Sharpe | Later max DD | vs S&P 500 | vs FCNTX | Months beat S&P / FCNTX | Quarters beat S&P / FCNTX |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A1 | min_degree / overlap 0.5 / 3 / #3 | Sharpe #1, CAGR leader | 1 | 10 | 12 | +55.3% | 0.61 | −13.7% | −45.8 | −92.0 | 18/46 · 16/46 | 4/15 · 5/15 |
| A2 | min_degree / overlap 0.5 / 2 / #1 | Sharpe #2 | 2 | 12 | 13 | +55.3% | 0.61 | −13.8% | −45.8 | −92.0 | 18/46 · 16/46 | 4/15 · 5/15 |
| A3 | min_degree / overlap 0.5 / 3 / #0 | Sharpe #3 | 3 | 22 | 20 | +55.0% | 0.61 | −13.7% | −46.1 | −92.3 | 18/46 · 16/46 | 4/15 · 5/15 |
| A4 | max_degree / Jaccard 0.1 / 2 / #1 | Smallest drawdown | 170 | 187 | 185 | +45.5% | 0.47 | −13.2% | −55.6 | −101.8 | 18/46 · 13/46 | 5/15 · 5/15 |
| *B1* | *sharpe / corr 0.95 / 2 / #3* | *Sharpe #1, CAGR leader* | *1* | *4* | *63* | *+51.8%* | *0.63* | *−11.8%* | *−49.3* | *−95.5* | *18/46 · 14/46* | *5/15 · 5/15* |
| *B2* | *sharpe / corr 0.95 / 3 / #3* | *Sharpe #2* | *2* | *5* | *59* | *+51.8%* | *0.63* | *−11.9%* | *−49.3* | *−95.4* | *18/46 · 14/46* | *5/15 · 5/15* |
| *B3* | *sharpe / corr 0.95 / 2 / #1* | *Sharpe #3* | *3* | *1* | *50* | *+52.0%* | *0.64* | *−11.8%* | *−49.1* | *−95.3* | *18/46 · 14/46* | *5/15 · 5/15* |
| *B4* | *max_degree / corr 0.8 / 2 / #3* | *Smallest drawdown* | *381* | *380* | *381* | *+35.8%* | *0.44* | *−9.9%* | *−65.3* | *−111.5* | *10/46 · 15/46* | *3/15 · 3/15* |

*Italic rows are retrospective (Group B).*

- **Holdings.** A1–A3 each select about 900 ETFs, of which 690–691 had prices and were held. A4 selects 321 and held
  237. The B winners held 228–656, all but one of their selected ETFs.
- **Did any winner keep its return at the cost of risk?** No. The Sharpe leaders' later volatility (12.8%) and
  drawdowns (−13.7%) stayed below both benchmarks.
- **The drawdown leaders did not stay ahead on drawdown.** A4 ranked 107th of 191 on later drawdown, and its later
  drawdown was still unrecovered on the last date (trough 18 Nov 2026). B4's later drawdown (−9.9%) was the smallest of any
  winner, but it ranked only 39th of 382 in Group B, and B4 had the lowest return of any winner.
- **The prior primary basket** from the existing report ranked 82nd of 191 early and 67th of 191 later, on Sharpe.

### Persistence across all candidates

| Measure | Group A (191) | All 573 |
|---|---|---|
| Spearman rank correlation, early vs later Sharpe | **0.96** | 0.88 |
| Same, annualized return | 0.94 | 0.26 |
| Same, maximum drawdown | 0.83 | 0.96 |
| Same, Sharpe, using the mean of each chromosome file | 0.96 (54 files) | 0.95 (111 files) |
| Early top-decile baskets still in the later top decile | 17 of 19 | 49 of 57 |

The rankings persisted, but the levels did not reach the benchmarks. Baskets from looser graphs (overlap 0.5, Jaccard
0.3) did best in both periods. A looser graph lets a basket keep more ETFs (about 900 on overlap 0.5, against about 320 for
A4 on Jaccard 0.1). Persistent composition is a plausible reason for the stable rankings, but we did not test it. Many baskets are near-duplicates, such as A1–A3, so the
candidate-level correlation overstates the number of independent comparisons.

### Rolling 12-month returns

The basket led its benchmark in the shares of the 1,480 windows ending 29 Dec 2020 – 18 Nov 2026 shown below.

| Basket | Led S&P 500 | Led FCNTX | Median gap to S&P 500 | Median gap to FCNTX |
|---|---|---|---|---|
| A1 | 230 (15.5%) | 449 (30.3%) | −5.3 pp | −6.0 pp |
| A4 | 213 (14.4%) | 415 (28.0%) | −7.5 pp | −8.4 pp |
| Prior primary | 221 (14.9%) | 425 (28.7%) | −6.1 pp | −6.8 pp |

Over the windows ending in the later period, A1 led the S&P 500 in 194 of 974 (19.9%) and FCNTX in 235 of 974 (24.1%).
A1's 12-month gap to FCNTX ranged from −42.0 to +14.3 points, so the result depends strongly on the start date.

### Holdings-level tracking (union of the Group A winners)

A1–A4 together select 965 distinct ETFs.
- **Held:** 741 had prices at both the early start and the cutoff, and were held through 18 Nov 2026.
- **No ETF closed during either period.** No held ETF stopped trading, so none was converted to cash. Buy-and-hold means
  there were no later rebalances: every ETF held at the cutoff remained in its basket to the end.
- **Never held: 224 ETFs.**
  - 185 have no ticker in the 2026 SEC list (closed or merged funds).
  - 28 have a ticker but no Yahoo prices.
  - 11 were first priced after the cutoff, mostly mutual funds that later became ETFs: FIMU, FREI, HWGV, HWIV, HWMV,
    KHYB, NGIF, NUDG, PSET, TAOZ and TFGZ.
- **Median later return** of the held ETFs: +55.3%.

The ETF-level list is saved as `winners_holdings_union.csv`.

### Verification

All checks passed.
- For every tracked series, monthly and quarterly returns compound exactly to the early, later and full returns.
- Full = (1 + early) × (1 + later) − 1.
- Benchmark dates match the ETF trading calendar on all 1,732 dates.
- The later period reproduces the existing backtest exactly: prior basket +52.7%, S&P 500 +101.1%, universe +59.6%.
- FCNTX's distributions are reinvested (rebuilt +192.95% against Yahoo's +193.07%).
- The ETF price data has no interior gaps in the early period and one in the later period (INDS, 24 Oct 2025, previous
  price carried).

**Not verifiable:** FCNTX's expense ratio (taken from Yahoo only), and the returns of the 224 never-held funds.

## Limitations

- **Survivorship and missing funds.** 23–26% of each Group A winner's selected ETFs (210 of 900 for A1, 84 of 321 for A4)
  were never priced, because they closed or have no data. They are excluded, not counted as losses. Their true returns are unknown,
  and including them could move results either way.
- **Point-in-time construction.** Group B depends on fund survival to 2026, so it is retrospective. Group A is the
  closest to point-in-time, but even it uses a 2026 SEC ticker file to decide which 2019 funds count as ETFs. That
  shared limitation also affects the equal-weight universe.
- **Researcher hindsight.** The candidate methods were designed in 2026, by people who knew 2023–2026 markets. The
  ranking rule here is mechanical and pre-specified, which reduces but does not remove this concern.
- **Exposure mismatch.** The benchmarks are stock-only and mostly US large-cap, while our baskets hold bonds,
  international and sector funds. In both periods large US stocks, and in the later period tech-heavy growth (FCNTX),
  beat a diversified mix. The comparison shows the cost of that diversification, not just selection skill. The
  equal-weight universe is the like-for-like comparison, and every basket trailed it too.
- **One cutoff.** There is a single cutoff and two periods. Monthly win shares are based on 46 months, and the rolling
  windows overlap.
- **Idealized trading.** No trading costs, taxes or rebalancing. The basket is bought at the cutoff close.
- **Near-duplicate candidates.** Many chromosomes differ by only a few ETFs (A1–A3 are near-identical), which inflates
  rank-correlation sample sizes.

## Suggested updates to the final report

### Methods: add to Section 3

> **Benchmarks and persistence test.** We added Fidelity Contrafund (FCNTX), a large actively managed fund investing
> mainly in US stocks, as a second benchmark beside the S&P 500 Total Return index. Both use daily total-return data
> with distributions reinvested, and fund returns are net of fund expenses. To test whether early winners kept winning,
> we evaluated all 573 unique baskets our generator produced. We split them by whether their construction used only
> information public at the time. The 191 baskets built from holdings graphs with AUM or degree rankings use only 2019
> SEC filings, all public by 30 December 2019. The 382 baskets built from correlation graphs or Sharpe rankings depend on
> price histories that survive only for funds still listed in 2026, so we treat them as retrospective. We ranked the
> baskets by Sharpe ratio over an early period (30 December 2019 – 30 December 2022), froze the leaders, and tracked them
> unchanged through a later period (30 December 2022 – 18 November 2026). Every basket was equal-weighted at the start of
> each period and held without rebalancing or trading costs.

### Results: add after the existing results table

> **Did early winners persist?** Among the 191 point-in-time baskets, early and later Sharpe ratios were strongly
> rank-correlated (Spearman 0.96), and 17 of the 19 early top-decile baskets stayed in the top decile. The early Sharpe
> leader, a minimum-degree basket on the weighted-overlap 0.5 graph, ranked 10th of 191 later. It returned +55.3%
> against +101.1% for the S&P 500 and +147.3% for FCNTX, beating them in 18 and 16 of 46 later months. The early
> smallest-drawdown leader fell to 187th. No basket beat either benchmark, or the equal-weight universe (+59.6%), in
> either period. Our baskets led only on risk: the early leader's later volatility (12.8%) and maximum drawdown (−13.7%)
> were below the S&P 500's (14.8%, −18.7%) and FCNTX's (17.0%, −19.8%). FCNTX led on return and Sharpe ratio (1.21).

### Conclusion: replace the "Answer" paragraph

> **Answer.** Graph algorithms select ETF baskets free of holdings overlap, quickly and verifiably. Their relative
> performance was also stable: baskets that ranked well on Sharpe ratio in 2020–2022 generally ranked well in
> 2023–2026. But none of the 573 baskets beat the S&P 500, Fidelity Contrafund, or an equal-weight portfolio of our ETF
> universe, in either period. The best point-in-time basket trailed the S&P 500 by 45.8 points and FCNTX by 92.0 points
> in 2023–2026, leading only on volatility and drawdown. Selecting for non-overlap produced persistent, lower-risk
> baskets, not market-beating ones.

### Existing claims that change

| Section | Current text | Replacement |
|---|---|---|
| 1, hypothesis (performance bullet) | "…will match the S&P 500 and the equal-weight ETF universe on risk-adjusted return…" | "…will match the S&P 500, an actively managed fund (Fidelity Contrafund) and the equal-weight ETF universe on risk-adjusted return…" |
| 3, results paragraph | "These results are robust to the choice of candidate: all 5 chromosomes returned +52.5% to +52.7%." | Keep the sentence and add: "Across all 191 point-in-time baskets, later returns ranged from +44.5% to +55.6%; none beat the S&P 500 (+101.1%), FCNTX (+147.3%) or the equal-weight universe (+59.6%)." |
| 3, selection | "using only prices from 1 October 2019 to 30 December 2022" | Still accurate for the original selection. Add: "The persistence test starts on 30 December 2019, when the last 2019 filing became public; starting on 1 October 2019 leaves the rankings almost unchanged (Spearman 0.998)." |
| 2, Stage 4 | "1,240 ETFs, 962 of them with Yahoo prices for the correlation graphs" | Add: "Those prices were downloaded in 2026 and exist only for funds that survived, so correlation-graph and Sharpe-ranked baskets are retrospective." |
| 4, "Partly supported" bullet | "smaller drawdowns over the whole holdout, though not within every year" | Unchanged for the prior basket. Add: "The early smallest-drawdown leader did not keep that lead (107th of 191 on later drawdown)." |
| 4, "Open" bullet | Lists the GA, re-measuring overlap, and relative value | Add: "Whether a rule that selects for return, rather than only for non-overlap, can close the gap to the S&P 500." |
| 5, next step 3 (rolling windows) | — | Unchanged. This test used a single cutoff, so the rolling-cutoff experiment is still open. |

The prior-basket figures in the existing report (+52.7%, Sharpe 0.57, −13.3% drawdown, −48.4 points against the S&P
500) are reproduced exactly and need no change.

## Appendix

### Table A1: all tracked series, every period

Periods: early = 30 Dec 2019 → 30 Dec 2022; later = 30 Dec 2022 → 18 Nov 2026; full = 30 Dec 2019 → 18 Nov 2026.
Sharpe ratios are measured against the T-bill rate. The basket IDs are defined in "Early-winner tracking" above.

| Series | Period | Cumulative | CAGR | Volatility | Sharpe (T-bill) | Max drawdown | Drawdown peak → trough |
|---|---|---|---|---|---|---|---|
| S&P 500 (total return) | early | +25.2% | 7.8% | 25.4% | 0.39 | −33.8% | 2020-02-19 → 2020-03-23 |
| S&P 500 (total return) | later | +101.1% | 19.7% | 14.8% | 1.00 | −18.7% | 2025-02-19 → 2025-04-08 |
| S&P 500 (total return) | full | +151.7% | 14.3% | 20.2% | 0.63 | −33.8% | 2020-02-19 → 2020-03-23 |
| Fidelity Contrafund (FCNTX) | early | +18.5% | 5.8% | 26.5% | 0.32 | −32.6% | 2021-11-19 → 2022-09-30 |
| Fidelity Contrafund (FCNTX) | later | +147.3% | 26.2% | 17.0% | 1.21 | −19.8% | 2025-02-14 → 2025-04-08 |
| Fidelity Contrafund (FCNTX) | full | +193.1% | 16.9% | 21.7% | 0.70 | −32.6% | 2021-11-19 → 2022-09-30 |
| Equal-weight universe | early | +8.8% | 2.9% | 20.4% | 0.20 | −32.7% | 2020-01-17 → 2020-03-23 |
| Equal-weight universe | later | +59.6% | 12.8% | 13.4% | 0.64 | −14.7% | 2025-02-18 → 2025-04-08 |
| Equal-weight universe | full | +73.7% | 8.3% | 16.8% | 0.40 | −32.7% | 2020-01-17 → 2020-03-23 |
| A1 min_degree/overlap_t0p5_k3_seed42#3 | early | +7.6% | 2.5% | 19.6% | 0.18 | −31.8% | 2020-01-17 → 2020-03-23 |
| A1 min_degree/overlap_t0p5_k3_seed42#3 | later | +55.3% | 12.0% | 12.8% | 0.61 | −13.7% | 2025-02-18 → 2025-04-08 |
| A1 min_degree/overlap_t0p5_k3_seed42#3 | full | +67.0% | 7.7% | 16.1% | 0.37 | −31.8% | 2020-01-17 → 2020-03-23 |
| A2 min_degree/overlap_t0p5_k2_seed42#1 | early | +7.6% | 2.5% | 19.6% | 0.18 | −31.9% | 2020-01-17 → 2020-03-23 |
| A2 min_degree/overlap_t0p5_k2_seed42#1 | later | +55.3% | 12.0% | 12.8% | 0.61 | −13.8% | 2025-02-18 → 2025-04-08 |
| A2 min_degree/overlap_t0p5_k2_seed42#1 | full | +67.0% | 7.7% | 16.1% | 0.37 | −31.9% | 2020-01-17 → 2020-03-23 |
| A3 min_degree/overlap_t0p5_k3_seed42#0 | early | +7.6% | 2.5% | 19.5% | 0.18 | −31.8% | 2020-01-17 → 2020-03-23 |
| A3 min_degree/overlap_t0p5_k3_seed42#0 | later | +55.0% | 11.9% | 12.8% | 0.61 | −13.7% | 2025-02-18 → 2025-04-08 |
| A3 min_degree/overlap_t0p5_k3_seed42#0 | full | +66.7% | 7.7% | 16.1% | 0.37 | −31.8% | 2020-01-17 → 2020-03-23 |
| A4 max_degree/jaccard_t0p1_k2_seed42#1 | early | +2.3% | 0.8% | 16.3% | 0.08 | −28.3% | 2020-01-17 → 2020-03-23 |
| A4 max_degree/jaccard_t0p1_k2_seed42#1 | later | +45.5% | 10.1% | 13.2% | 0.47 | −13.2% | 2026-06-02 → 2026-11-18 |
| A4 max_degree/jaccard_t0p1_k2_seed42#1 | full | +48.8% | 5.9% | 14.7% | 0.28 | −28.3% | 2020-01-17 → 2020-03-23 |
| B1 sharpe/corr_t0p95_k2_seed42#3 | early | +8.2% | 2.7% | 17.7% | 0.19 | −29.5% | 2020-01-17 → 2020-03-23 |
| B1 sharpe/corr_t0p95_k2_seed42#3 | later | +51.8% | 11.3% | 11.2% | 0.63 | −11.8% | 2025-02-18 → 2025-04-08 |
| B1 sharpe/corr_t0p95_k2_seed42#3 | full | +64.3% | 7.5% | 14.4% | 0.38 | −29.5% | 2020-01-17 → 2020-03-23 |
| B2 sharpe/corr_t0p95_k3_seed42#3 | early | +8.2% | 2.7% | 17.7% | 0.19 | −29.6% | 2020-01-17 → 2020-03-23 |
| B2 sharpe/corr_t0p95_k3_seed42#3 | later | +51.8% | 11.3% | 11.2% | 0.63 | −11.9% | 2025-02-18 → 2025-04-08 |
| B2 sharpe/corr_t0p95_k3_seed42#3 | full | +64.2% | 7.5% | 14.4% | 0.38 | −29.6% | 2020-01-17 → 2020-03-23 |
| B3 sharpe/corr_t0p95_k2_seed42#1 | early | +8.1% | 2.6% | 17.7% | 0.19 | −29.5% | 2020-01-17 → 2020-03-23 |
| B3 sharpe/corr_t0p95_k2_seed42#1 | later | +52.0% | 11.4% | 11.2% | 0.64 | −11.8% | 2025-02-18 → 2025-04-08 |
| B3 sharpe/corr_t0p95_k2_seed42#1 | full | +64.4% | 7.5% | 14.4% | 0.38 | −29.5% | 2020-01-17 → 2020-03-23 |
| B4 max_degree/corr_t0p8_k2_seed42#3 | early | +3.1% | 1.0% | 12.3% | 0.08 | −23.4% | 2020-01-17 → 2020-03-23 |
| B4 max_degree/corr_t0p8_k2_seed42#3 | later | +35.8% | 8.2% | 9.1% | 0.44 | −9.9% | 2026-06-02 → 2026-11-18 |
| B4 max_degree/corr_t0p8_k2_seed42#3 | full | +40.0% | 5.0% | 10.6% | 0.25 | −23.4% | 2020-01-17 → 2020-03-23 |
| Prior primary: aum/overlap_t0p3_k2_seed42#1 | early | +5.0% | 1.6% | 18.5% | 0.14 | −30.7% | 2020-01-17 → 2020-03-23 |
| Prior primary: aum/overlap_t0p3_k2_seed42#1 | later | +52.7% | 11.5% | 12.9% | 0.57 | −13.3% | 2025-02-18 → 2025-04-08 |
| Prior primary: aum/overlap_t0p3_k2_seed42#1 | full | +60.2% | 7.1% | 15.6% | 0.34 | −30.7% | 2020-01-17 → 2020-03-23 |

### Table A2: calendar-month returns (%)

Compounded from daily total-return values. "early" and "later" mark the study period. In the later period each basket was re-set to equal weights at the 30 Dec 2022 close. Columns: S&P 500 = S&P 500 Total Return; FCNTX = Fidelity Contrafund; EW univ. = equal-weight universe; Prior = the existing report's basket (aum / overlap 0.3 / k 2 / #1).

| Month | Period | S&P 500 | FCNTX | EW univ. | A1 | A2 | A3 | A4 | B1 | B2 | B3 | B4 | Prior |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2019-12 (partial) | early | +0.3 | +0.2 | +0.2 | +0.2 | +0.2 | +0.2 | +0.1 | +0.2 | +0.2 | +0.2 | +0.1 | +0.2 |
| 2020-01 | early | 0.0 | +2.1 | −1.8 | −1.8 | −1.8 | −1.8 | −1.5 | −1.4 | −1.4 | −1.4 | −0.6 | −1.7 |
| 2020-02 | early | −8.2 | −5.9 | −6.7 | −6.2 | −6.2 | −6.2 | −4.9 | −5.6 | −5.6 | −5.6 | −3.6 | −5.7 |
| 2020-03 | early | −12.4 | −10.1 | −15.6 | −15.3 | −15.4 | −15.3 | −14.0 | −14.0 | −14.1 | −14.0 | −11.6 | −15.2 |
| 2020-04 | early | +12.8 | +14.5 | +9.6 | +9.3 | +9.3 | +9.3 | +6.9 | +8.3 | +8.3 | +8.2 | +5.6 | +8.7 |
| 2020-05 | early | +4.8 | +6.5 | +4.8 | +4.8 | +4.8 | +4.8 | +4.4 | +4.4 | +4.4 | +4.4 | +3.4 | +4.7 |
| 2020-06 | early | +2.0 | +4.0 | +2.5 | +2.7 | +2.7 | +2.7 | +2.8 | +2.4 | +2.4 | +2.4 | +2.1 | +2.8 |
| 2020-07 | early | +5.6 | +7.2 | +4.6 | +4.6 | +4.6 | +4.6 | +4.5 | +4.2 | +4.3 | +4.2 | +3.8 | +4.6 |
| 2020-08 | early | +7.2 | +9.6 | +4.1 | +3.8 | +3.8 | +3.8 | +3.1 | +3.5 | +3.5 | +3.5 | +2.3 | +3.5 |
| 2020-09 | early | −3.8 | −4.8 | −2.2 | −2.1 | −2.1 | −2.1 | −1.7 | −1.8 | −1.8 | −1.8 | −1.2 | −1.9 |
| 2020-10 | early | −2.7 | −3.2 | −0.9 | −0.7 | −0.7 | −0.7 | −0.8 | −0.7 | −0.7 | −0.7 | −0.2 | −0.7 |
| 2020-11 | early | +10.9 | +8.4 | +11.3 | +11.2 | +11.1 | +11.1 | +9.1 | +10.2 | +10.2 | +10.2 | +7.4 | +10.5 |
| 2020-12 | early | +3.8 | +3.1 | +5.0 | +5.2 | +5.1 | +5.1 | +5.0 | +4.7 | +4.7 | +4.7 | +4.0 | +5.1 |
| 2021-01 | early | −1.0 | −1.1 | +1.3 | +1.6 | +1.6 | +1.6 | +0.9 | +1.1 | +1.2 | +1.1 | +0.9 | +1.2 |
| 2021-02 | early | +2.8 | +1.6 | +2.5 | +2.2 | +2.2 | +2.2 | +1.6 | +2.0 | +2.0 | +2.0 | +0.7 | +2.1 |
| 2021-03 | early | +4.4 | +2.1 | +2.1 | +1.5 | +1.6 | +1.5 | +0.6 | +1.8 | +1.8 | +1.8 | +0.8 | +1.1 |
| 2021-04 | early | +5.3 | +7.0 | +3.0 | +2.7 | +2.7 | +2.6 | +2.7 | +2.4 | +2.4 | +2.4 | +1.7 | +2.6 |
| 2021-05 | early | +0.7 | +0.2 | +1.6 | +1.6 | +1.6 | +1.6 | +1.8 | +1.7 | +1.7 | +1.7 | +1.5 | +1.7 |
| 2021-06 | early | +2.3 | +4.1 | +0.9 | +1.0 | +0.9 | +1.0 | +0.7 | +0.7 | +0.7 | +0.7 | +0.6 | +1.0 |
| 2021-07 | early | +2.4 | +2.1 | −0.3 | −0.6 | −0.6 | −0.6 | −0.3 | −0.3 | −0.3 | −0.3 | 0.0 | −0.5 |
| 2021-08 | early | +3.0 | +4.5 | +1.8 | +1.7 | +1.7 | +1.6 | +1.5 | +1.5 | +1.5 | +1.5 | +0.9 | +1.6 |
| 2021-09 | early | −4.7 | −6.0 | −3.6 | −3.5 | −3.5 | −3.5 | −3.3 | −3.2 | −3.2 | −3.2 | −2.2 | −3.3 |
| 2021-10 | early | +7.0 | +7.0 | +4.3 | +3.9 | +3.9 | +3.9 | +3.2 | +3.4 | +3.4 | +3.4 | +2.2 | +3.6 |
| 2021-11 | early | −0.7 | −0.1 | −2.4 | −2.6 | −2.6 | −2.6 | −2.1 | −2.5 | −2.4 | −2.5 | −1.9 | −2.5 |
| 2021-12 | early | +4.5 | +1.4 | +3.1 | +2.7 | +2.7 | +2.6 | +2.2 | +2.7 | +2.7 | +2.7 | +1.4 | +2.3 |
| 2022-01 | early | −5.2 | −8.2 | −4.9 | −4.8 | −4.8 | −4.8 | −4.4 | −4.1 | −4.1 | −4.1 | −3.2 | −4.7 |
| 2022-02 | early | −3.0 | −4.9 | −1.3 | −1.0 | −1.0 | −1.0 | −0.9 | −0.9 | −0.9 | −0.9 | −0.4 | −1.0 |
| 2022-03 | early | +3.7 | +3.3 | +1.4 | +1.0 | +1.1 | +1.1 | +0.3 | +1.1 | +1.1 | +1.1 | +0.3 | +0.7 |
| 2022-04 | early | −8.7 | −11.6 | −7.0 | −6.9 | −6.8 | −6.8 | −6.6 | −6.1 | −6.1 | −6.1 | −5.1 | −6.8 |
| 2022-05 | early | +0.2 | −1.3 | +1.0 | +1.1 | +1.0 | +1.1 | +0.9 | +1.1 | +1.1 | +1.1 | +0.9 | +1.0 |
| 2022-06 | early | −8.3 | −8.8 | −8.0 | −7.7 | −7.7 | −7.7 | −7.1 | −7.2 | −7.2 | −7.2 | −5.6 | −7.5 |
| 2022-07 | early | +9.2 | +9.1 | +6.3 | +5.8 | +5.8 | +5.8 | +4.9 | +5.3 | +5.3 | +5.3 | +3.9 | +5.5 |
| 2022-08 | early | −4.1 | −4.0 | −3.1 | −2.9 | −2.9 | −2.9 | −3.0 | −2.7 | −2.7 | −2.7 | −2.0 | −2.8 |
| 2022-09 | early | −9.2 | −8.2 | −8.8 | −8.7 | −8.7 | −8.7 | −7.9 | −8.2 | −8.2 | −8.2 | −6.7 | −8.4 |
| 2022-10 | early | +8.1 | +4.7 | +6.1 | +5.6 | +5.6 | +5.6 | +3.9 | +4.9 | +4.9 | +4.9 | +2.5 | +4.8 |
| 2022-11 | early | +5.6 | +5.2 | +6.8 | +6.8 | +6.8 | +6.8 | +6.8 | +6.6 | +6.6 | +6.6 | +5.4 | +6.7 |
| 2022-12 | early | −5.8 | −5.8 | −4.0 | −3.8 | −3.8 | −3.8 | −3.2 | −3.4 | −3.4 | −3.4 | −2.4 | −3.5 |
| 2023-01 | later | +6.3 | +7.3 | +7.4 | +7.3 | +7.3 | +7.3 | +7.2 | +6.6 | +6.7 | +6.7 | +5.3 | +7.4 |
| 2023-02 | later | −2.4 | −1.8 | −3.5 | −3.5 | −3.6 | −3.5 | −4.0 | −3.2 | −3.2 | −3.2 | −3.0 | −3.6 |
| 2023-03 | later | +3.7 | +5.9 | +0.7 | +0.6 | +0.6 | +0.6 | +1.7 | +0.6 | +0.6 | +0.6 | +0.8 | +1.0 |
| 2023-04 | later | +1.6 | +3.2 | +0.3 | +0.1 | +0.1 | +0.1 | +0.2 | +0.3 | +0.3 | +0.3 | +0.4 | +0.1 |
| 2023-05 | later | +0.4 | +2.6 | −2.2 | −2.2 | −2.2 | −2.3 | −1.9 | −2.2 | −2.2 | −2.2 | −1.8 | −2.0 |
| 2023-06 | later | +6.6 | +6.0 | +5.5 | +5.0 | +5.1 | +5.0 | +4.2 | +4.5 | +4.5 | +4.5 | +3.0 | +4.8 |
| 2023-07 | later | +3.2 | +4.2 | +3.9 | +3.8 | +3.9 | +3.8 | +3.5 | +3.4 | +3.4 | +3.4 | +2.6 | +3.8 |
| 2023-08 | later | −1.6 | −1.0 | −3.2 | −3.3 | −3.3 | −3.3 | −3.5 | −2.9 | −2.9 | −2.9 | −2.3 | −3.4 |
| 2023-09 | later | −4.8 | −3.2 | −4.1 | −3.9 | −3.9 | −3.9 | −3.8 | −3.4 | −3.5 | −3.4 | −2.7 | −3.8 |
| 2023-10 | later | −2.1 | −0.9 | −3.6 | −3.7 | −3.7 | −3.7 | −3.5 | −3.3 | −3.3 | −3.3 | −2.6 | −3.6 |
| 2023-11 | later | +9.1 | +8.2 | +8.1 | +7.9 | +7.9 | +7.8 | +7.7 | +7.1 | +7.1 | +7.1 | +5.9 | +7.9 |
| 2023-12 | later | +4.5 | +4.0 | +6.0 | +5.8 | +5.8 | +5.8 | +5.2 | +5.3 | +5.3 | +5.3 | +4.2 | +5.7 |
| 2024-01 | later | +1.7 | +4.8 | −1.2 | −1.5 | −1.4 | −1.5 | −1.7 | −1.2 | −1.2 | −1.2 | −1.2 | −1.6 |
| 2024-02 | later | +5.3 | +9.4 | +3.5 | +3.0 | +3.0 | +3.0 | +2.3 | +2.6 | +2.6 | +2.5 | +1.2 | +2.8 |
| 2024-03 | later | +3.2 | +2.9 | +3.4 | +3.1 | +3.1 | +3.1 | +2.8 | +2.9 | +2.9 | +2.9 | +2.2 | +2.9 |
| 2024-04 | later | −4.1 | −4.6 | −3.8 | −3.5 | −3.5 | −3.5 | −3.1 | −3.0 | −3.0 | −3.0 | −2.2 | −3.3 |
| 2024-05 | later | +5.0 | +6.9 | +3.7 | +3.5 | +3.4 | +3.4 | +3.1 | +3.1 | +3.1 | +3.2 | +2.3 | +3.3 |
| 2024-06 | later | +3.6 | +4.4 | 0.0 | −0.3 | −0.4 | −0.4 | −0.4 | −0.5 | −0.5 | −0.5 | −0.8 | −0.5 |
| 2024-07 | later | +1.2 | −1.5 | +3.3 | +3.2 | +3.3 | +3.3 | +2.6 | +3.1 | +3.1 | +3.1 | +2.4 | +3.0 |
| 2024-08 | later | +2.4 | +3.9 | +1.5 | +1.4 | +1.4 | +1.4 | +1.1 | +1.5 | +1.5 | +1.5 | +1.1 | +1.3 |
| 2024-09 | later | +2.1 | +2.1 | +2.3 | +2.4 | +2.4 | +2.4 | +2.6 | +2.3 | +2.3 | +2.3 | +2.1 | +2.5 |
| 2024-10 | later | −0.9 | −0.3 | −2.3 | −2.2 | −2.1 | −2.2 | −2.7 | −2.1 | −2.1 | −2.1 | −1.9 | −2.3 |
| 2024-11 | later | +5.9 | +4.9 | +4.3 | +3.9 | +3.9 | +3.8 | +2.4 | +3.3 | +3.3 | +3.3 | +1.9 | +3.4 |
| 2024-12 | later | −2.4 | −0.9 | −4.6 | −4.4 | −4.4 | −4.4 | −3.9 | −3.9 | −3.9 | −3.9 | −3.0 | −4.2 |
| 2025-01 | later | +2.8 | +5.4 | +3.2 | +3.1 | +3.1 | +3.1 | +2.8 | +2.9 | +2.9 | +2.9 | +2.3 | +3.0 |
| 2025-02 | later | −1.3 | −1.8 | −0.6 | −0.5 | −0.5 | −0.5 | +0.1 | 0.0 | 0.0 | 0.0 | +0.3 | −0.5 |
| 2025-03 | later | −5.6 | −7.3 | −2.5 | −2.1 | −2.1 | −2.1 | −1.2 | −1.6 | −1.6 | −1.6 | −0.6 | −1.8 |
| 2025-04 | later | −0.7 | +0.8 | −0.5 | −0.1 | −0.2 | −0.1 | +0.3 | +0.1 | +0.1 | +0.1 | +0.6 | +0.1 |
| 2025-05 | later | +6.3 | +8.3 | +4.4 | +4.2 | +4.2 | +4.2 | +3.7 | +3.7 | +3.7 | +3.7 | +2.8 | +4.1 |
| 2025-06 | later | +5.1 | +6.8 | +4.1 | +4.0 | +4.0 | +4.0 | +4.1 | +3.5 | +3.6 | +3.5 | +2.9 | +4.1 |
| 2025-07 | later | +2.2 | +3.2 | +0.7 | +0.6 | +0.6 | +0.5 | +0.2 | +0.5 | +0.5 | +0.5 | +0.5 | +0.5 |
| 2025-08 | later | +2.0 | +0.2 | +3.7 | +3.8 | +3.8 | +3.8 | +3.9 | +3.4 | +3.4 | +3.4 | +2.9 | +3.8 |
| 2025-09 | later | +3.6 | +2.6 | +3.1 | +3.1 | +3.1 | +3.1 | +4.2 | +2.4 | +2.5 | +2.5 | +2.5 | +3.4 |
| 2025-10 | later | +2.3 | +1.0 | +1.0 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +1.3 | +1.1 |
| 2025-11 | later | +0.2 | −0.1 | +0.8 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +0.9 | +0.2 | +0.8 |
| 2025-12 | later | +0.1 | +1.7 | +0.9 | +1.0 | +1.0 | +1.0 | +1.3 | +1.0 | +1.0 | +1.0 | +1.0 | +1.1 |
| 2026-01 | later | +1.5 | +1.9 | +4.4 | +4.4 | +4.4 | +4.4 | +5.1 | +4.2 | +4.2 | +4.2 | +4.6 | +4.6 |
| 2026-02 | later | −0.8 | −1.0 | +3.5 | +3.8 | +3.8 | +3.8 | +5.7 | +3.4 | +3.4 | +3.4 | +3.9 | +4.2 |
| 2026-03 | later | −5.0 | −6.2 | −6.4 | −6.5 | −6.5 | −6.5 | −8.9 | −5.5 | −5.5 | −5.5 | −5.7 | −7.2 |
| 2026-04 | later | +10.5 | +10.1 | +8.0 | +7.2 | +7.2 | +7.2 | +7.3 | +6.4 | +6.4 | +6.4 | +5.1 | +7.3 |
| 2026-05 | later | +5.3 | +3.7 | +4.3 | +3.9 | +3.8 | +3.8 | +4.8 | +2.9 | +3.0 | +3.0 | +3.2 | +4.2 |
| 2026-06 | later | −1.0 | +2.2 | +0.2 | −0.7 | −0.6 | −0.6 | −2.9 | −0.6 | −0.5 | −0.5 | −2.0 | −1.4 |
| 2026-07 | later | −0.1 | −3.2 | −2.5 | −1.9 | −1.9 | −1.9 | −3.6 | −1.3 | −1.3 | −1.3 | −2.6 | −2.4 |
| 2026-08 | later | +2.7 | +3.5 | +2.7 | +3.3 | +3.3 | +3.3 | +4.6 | +2.5 | +2.5 | +2.5 | +2.5 | +3.7 |
| 2026-09 | later | −0.3 | +2.6 | −2.9 | −3.3 | −3.3 | −3.3 | −3.5 | −3.2 | −3.2 | −3.2 | −3.5 | −3.3 |
| 2026-10 | later | −0.9 | −3.0 | −1.2 | −1.3 | −1.3 | −1.3 | −3.2 | −0.5 | −0.5 | −0.5 | −1.1 | −2.1 |
| 2026-11 (partial) | later | −3.3 | −2.7 | −3.5 | −3.4 | −3.4 | −3.4 | −3.9 | −2.8 | −2.8 | −2.8 | −2.6 | −3.5 |

### Table A3: calendar-quarter returns (%)

| Quarter | Period | S&P 500 | FCNTX | EW univ. | A1 | A2 | A3 | A4 | B1 | B2 | B3 | B4 | Prior |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2019Q4 (partial) | early | +0.3 | +0.2 | +0.2 | +0.2 | +0.2 | +0.2 | +0.1 | +0.2 | +0.2 | +0.2 | +0.1 | +0.2 |
| 2020Q1 | early | −19.6 | −13.6 | −22.7 | −22.0 | −22.1 | −22.0 | −19.4 | −20.0 | −20.0 | −20.0 | −15.3 | −21.4 |
| 2020Q2 | early | +20.5 | +26.9 | +17.7 | +17.6 | +17.6 | +17.6 | +14.7 | +15.7 | +15.8 | +15.7 | +11.5 | +17.0 |
| 2020Q3 | early | +8.9 | +11.8 | +6.4 | +6.4 | +6.4 | +6.4 | +5.8 | +5.9 | +6.0 | +5.9 | +4.8 | +6.2 |
| 2020Q4 | early | +12.1 | +8.2 | +15.8 | +16.1 | +16.1 | +16.0 | +13.6 | +14.6 | +14.6 | +14.5 | +11.5 | +15.4 |
| 2021Q1 | early | +6.2 | +2.6 | +6.0 | +5.4 | +5.4 | +5.4 | +3.2 | +5.0 | +5.0 | +5.0 | +2.4 | +4.5 |
| 2021Q2 | early | +8.5 | +11.7 | +5.6 | +5.3 | +5.3 | +5.3 | +5.3 | +4.9 | +4.9 | +4.9 | +3.9 | +5.3 |
| 2021Q3 | early | +0.6 | +0.4 | −2.1 | −2.5 | −2.4 | −2.5 | −2.2 | −2.0 | −2.0 | −2.0 | −1.4 | −2.3 |
| 2021Q4 | early | +11.0 | +8.3 | +5.0 | +3.9 | +3.9 | +3.9 | +3.2 | +3.6 | +3.6 | +3.6 | +1.6 | +3.4 |
| 2022Q1 | early | −4.6 | −9.8 | −4.8 | −4.8 | −4.8 | −4.8 | −5.0 | −4.0 | −4.0 | −4.0 | −3.3 | −5.0 |
| 2022Q2 | early | −16.1 | −20.4 | −13.5 | −13.1 | −13.1 | −13.1 | −12.4 | −11.9 | −11.9 | −11.9 | −9.6 | −13.0 |
| 2022Q3 | early | −4.9 | −3.8 | −6.0 | −6.1 | −6.1 | −6.1 | −6.3 | −5.9 | −6.0 | −6.0 | −5.0 | −6.1 |
| 2022Q4 | early | +7.6 | +3.8 | +8.8 | +8.5 | +8.5 | +8.5 | +7.5 | +8.0 | +8.1 | +8.1 | +5.5 | +7.9 |
| 2023Q1 | later | +7.5 | +11.5 | +4.3 | +4.2 | +4.1 | +4.1 | +4.8 | +3.9 | +3.9 | +3.9 | +3.0 | +4.5 |
| 2023Q2 | later | +8.7 | +12.3 | +3.4 | +2.8 | +2.8 | +2.7 | +2.3 | +2.5 | +2.5 | +2.5 | +1.5 | +2.7 |
| 2023Q3 | later | −3.3 | −0.1 | −3.5 | −3.5 | −3.4 | −3.5 | −3.9 | −3.0 | −3.0 | −3.0 | −2.5 | −3.5 |
| 2023Q4 | later | +11.7 | +11.5 | +10.4 | +9.9 | +9.9 | +9.9 | +9.3 | +9.0 | +9.0 | +9.1 | +7.5 | +9.9 |
| 2024Q1 | later | +10.6 | +18.0 | +5.7 | +4.6 | +4.7 | +4.6 | +3.4 | +4.3 | +4.3 | +4.3 | +2.2 | +4.1 |
| 2024Q2 | later | +4.3 | +6.5 | −0.3 | −0.5 | −0.5 | −0.5 | −0.5 | −0.5 | −0.5 | −0.4 | −0.7 | −0.5 |
| 2024Q3 | later | +5.9 | +4.5 | +7.3 | +7.2 | +7.2 | +7.2 | +6.5 | +7.1 | +7.1 | +7.1 | +5.8 | +6.9 |
| 2024Q4 | later | +2.4 | +3.6 | −2.8 | −2.9 | −2.8 | −2.8 | −4.3 | −2.8 | −2.8 | −2.8 | −3.0 | −3.1 |
| 2025Q1 | later | −4.3 | −4.1 | −0.1 | +0.5 | +0.4 | +0.5 | +1.6 | +1.2 | +1.2 | +1.2 | +1.9 | +0.6 |
| 2025Q2 | later | +10.9 | +16.5 | +8.3 | +8.2 | +8.2 | +8.2 | +8.2 | +7.4 | +7.4 | +7.4 | +6.5 | +8.5 |
| 2025Q3 | later | +8.1 | +6.1 | +7.6 | +7.7 | +7.6 | +7.6 | +8.5 | +6.4 | +6.5 | +6.4 | +6.0 | +7.9 |
| 2025Q4 | later | +2.7 | +2.6 | +2.7 | +2.9 | +2.8 | +2.8 | +3.1 | +2.7 | +2.7 | +2.7 | +2.6 | +3.0 |
| 2026Q1 | later | −4.3 | −5.3 | +1.1 | +1.3 | +1.3 | +1.3 | +1.2 | +1.8 | +1.8 | +1.8 | +2.5 | +1.2 |
| 2026Q2 | later | +15.2 | +16.7 | +12.8 | +10.7 | +10.6 | +10.6 | +9.3 | +8.9 | +9.0 | +8.9 | +6.3 | +10.2 |
| 2026Q3 | later | +2.3 | +2.8 | −2.8 | −2.0 | −2.0 | −2.0 | −2.7 | −2.1 | −2.1 | −2.1 | −3.7 | −2.2 |
| 2026Q4 (partial) | later | −4.2 | −5.7 | −4.7 | −4.7 | −4.6 | −4.6 | −6.9 | −3.3 | −3.3 | −3.3 | −3.7 | −5.5 |

