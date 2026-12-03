# Did our ETF basket beat the S&P 500? An out-of-sample backtest, 2023–2026

## 1. Executive summary

**No. The basket trailed the S&P 500 by a wide margin.** We froze an ETF basket at the close on
**30 December 2022**, using only information available by then. We then held it unchanged until **18 November 2026**,
the last day in our data. Over that time the basket returned **+52.7%**, and the S&P 500 (with dividends reinvested)
returned **+101.1%**. That is a shortfall of **48.4 percentage points**: $10,000 grew to $15,268 in the basket and to
$20,112 in the index.

**The basket was less risky, but not enough to make up for the lower return.** Its worst fall from a peak was
−13.3%, against −18.7% for the S&P 500, and it was a little less volatile. After adjusting for risk, it still
earned less: a Sharpe ratio of 0.57 against 1.00.

**The lead was rare and came late.** Over all 723 trailing 12-month periods, the basket led the S&P 500 in 159
of them (22%), and every one of those periods ends between 13 November 2025 and 8 September 2026. It won only
one calendar year, 2025, by 3.5 points.

**Comparing with our own ETF universe makes the picture slightly worse, not better.** An equal-weight portfolio
of all 962 ETFs we could have bought returned +59.6%. So the selection also trailed the funds it was chosen from, by
6.9 points. The basket's shortfall against the S&P 500 is not only a case of "diversified ETFs lagged large US stocks";
picking within the universe also cost return. The selection was designed to avoid redundant funds, not to forecast
returns, and on that goal it did what it was built to do (section 4).

---

## 2. What we tested

### How the basket was chosen

The project builds ETF baskets in which no two funds are too similar. We started from the 1,240 ETFs that filed
holdings with the SEC (Form N-PORT) for the fourth quarter of 2019. Two ETFs count as "too similar" when at least 30%
of their portfolios are the same securities. The generator then went down the list from largest to smallest fund
(by assets under management), each time picking one of the two largest remaining funds at random and dropping every
fund too similar to it. The result is a basket of about 600 ETFs with no overlapping pair.

Each basket is stored as a **chromosome**: a string of 1,240 zeros and ones, one per ETF in alphabetical order,
where 1 means "in the basket". The format is meant for a later genetic-algorithm step.

### Which chromosome, and the selection rule

The repository's default chromosome file, used by every script in the project, holds 5 such baskets (chromosomes
0–4). They differ only in which of about 15 large funds the random step picked. We chose between them with the
project's own scoring rule (the `ga.fitness` function), using only data before the cutoff:

- **Rule:** the Sharpe ratio of an equal-weight portfolio of the basket's ETFs, rebalanced daily, with a 0%
  risk-free rate, measured on daily prices from 1 Oct 2019 to 30 Dec 2022. The highest score wins; an exact
  tie would go to the lowest chromosome number.
- **Result:** chromosome **1** scored 0.3769, and the other four scored 0.3762–0.3769. There was no exact tie, but the
  margin was 0.0002, so this is effectively a coin toss. It does not matter for the result. All 5 baskets returned
  between +52.5% and +52.7% in the holdout (section 5).
- **Decoding:** chromosome 1 has 602 ones. We checked that position *i* maps to the *i*-th ETF of the sorted 1,240-ETF
  list, that this list is identical to the fund list and the similarity graph it was built from, and that the decoded
  funds equal the list saved with the chromosome. For example, positions 0–4 are `1,0,0,0,1`: AADR in, AAXJ, ACWI and
  ACWX out, AFDM in.

### Dates, and what "2019–2022" and "2022–2026" mean

Our two price files share one day, 30 Dec 2022. That day is used only as the starting price for the holdout, never
as a return in both periods.

| Date | What happens |
|---|---|
| 30 Sep / 31 Oct 2019 | Holdings dates of the SEC filings used to build the basket |
| 7 Nov – 30 Dec 2019 | Those filings became public (SEC filing dates). Everything the basket needs was public by 30 Dec 2019. |
| 1 Oct 2019 – 30 Dec 2022 | Training prices used to choose among the 5 chromosomes |
| **30 Dec 2022, close** | **Cutoff.** The basket is frozen and bought at this close. Last date of selection data. |
| **3 Jan 2023** | **First holdout return** (30 Dec close to 3 Jan close) |
| **18 Nov 2026** | Last date in the data; end of the holdout (974 daily returns, 3.9 years) |

### How it was held

- **Equal weights, buy-and-hold.** Of the 602 selected ETFs, 459 had a price on 30 Dec 2022; each got 1/459 of the
  money (0.22%). The basket was never rebalanced, and no trading costs were charged. The project documents no other
  weighting rule for a held portfolio; its scoring rule uses daily rebalancing, which we test as a variant.
- **The basket stayed fixed.** No fund was added or removed after the cutoff.

### The two benchmarks, and the question each answers

| Benchmark | What it answers |
|---|---|
| **S&P 500 Total Return index** (Yahoo `^SP500TR`) | Would a reader have done better simply owning the US large-cap market? |
| **Eligible universe, equal weight**: all 962 of the 1,240 ETFs with a price on 30 Dec 2022, held exactly like the basket | Did *choosing* within our ETF list add value, compared with buying all of it? |

All three start at $10,000 at the 30 Dec 2022 close and use the same 975 trading dates, in US dollars, with
dividends reinvested.

### What the result can and cannot claim

- **Verified:** the basket was built from 2019 filings, and the chromosome file was committed to the repository on
  22 Oct 2026, four weeks before the holdout prices were first added (19 Nov 2026). The selection rule above reads
  only pre-cutoff prices, and the script freezes the basket to disk before it reads any later price.
- **Not verifiable:** why this particular chromosome file (one of 112 in the repository) became the project default.
  That choice was made in 2026, by people who had lived through 2023–2026 markets. An earlier evaluation in the repository had
  also already compared a closely related basket (the union of these 5 chromosomes) with a US stock benchmark over the
  same holdout. We found no sign that holdout results changed the selection: the 5 candidates perform almost identically.
  Still, this is a **retrospective holdout test**, not a pre-registered one. One script in the repository
  (`run_ga.py`) defines a fitness over windows that run into 2023–2024. Its output was never saved and plays no part
  here.

---

## 3. Full-period results

**Definitions.**
- **CAGR** (compound annual growth rate) is the constant yearly return that would turn $10,000 into the ending value
  over the same time.
- **Sharpe ratio** is the return earned above cash, divided by the size of the day-to-day ups and downs; higher means
  more reward per unit of risk. We use the 13-week US Treasury bill yield as the cash rate (average 4.5% a year over
  the holdout; cash compounded to +18.4%). Daily figures are annualized with 252 trading days.
- **Maximum drawdown** is the largest fall from a previous high to a later low, measured on the daily portfolio value.

**Scorecard, 30 Dec 2022 close to 18 Nov 2026 close**

| | Selected basket | S&P 500 (total return) | Eligible universe (EW) |
|---|---|---|---|
| Holdings | 459 ETFs | index | 962 ETFs |
| Ending value of $10,000 | **$15,268** | **$20,112** | $15,959 |
| Cumulative return | **+52.7%** | **+101.1%** | +59.6% |
| Basket minus benchmark | – | **−48.4 pp** | **−6.9 pp** |
| CAGR | 11.5% | 19.7% | 12.8% |
| Mean daily return (arithmetic) | 0.047% | 0.076% | 0.052% |
| Annualized volatility | 12.9% | 14.8% | 13.4% |
| Sharpe ratio (T-bill rate) | 0.57 | 1.00 | 0.64 |
| Maximum drawdown | −13.3% | −18.7% | −14.7% |
| Peak → trough | 18 Feb → 8 Apr 2025 | 19 Feb → 8 Apr 2025 | 18 Feb → 8 Apr 2025 |
| Back to previous peak | 19 May 2025 | 26 Jun 2025 | 6 Jun 2025 |

*pp = percentage points. With a 0% cash rate, as the project's own code uses, the Sharpe ratios are 0.91, 1.29 and
0.97: lower for the basket in every case.*

![Growth of $10,000 in the selected basket, the S&P 500 total return index and the equal-weight eligible universe, 30 Dec 2022 to 18 Nov 2026](../Volume_IS/out_of_sample/backtest/figures/growth_of_10000.png)

*Figure 1. Growth of $10,000. The S&P 500 pulls away from the start of 2023, and the basket never closes the gap. The
basket and the eligible universe move almost together, with the basket slightly lower for most of the period.*

![Drawdown of each portfolio from its previous peak; all three reach their worst point on 8 April 2025](../Volume_IS/out_of_sample/backtest/figures/drawdowns.png)

*Figure 2. Drawdowns. All three hit their worst point in the same April 2025 sell-off. The basket fell least (−13.3%
against −18.7%) and recovered its previous high about five weeks before the S&P 500.*

**The trade-off.** The basket was the safer ride: lower volatility (12.9% against 14.8%), a shallower worst fall, and a
faster recovery. But it gave up much more return than it saved in risk. Its Sharpe ratio of 0.57 is well below the S&P
500's 1.00, so even an investor who cares about risk-adjusted return would have preferred the index here. Against the
eligible universe, the basket was marginally less volatile and fell slightly less, but it also earned less, and its
Sharpe ratio was lower (0.57 against 0.64).

---

## 4. Where the results held up

### Calendar years

| Year | Dates | Selected | S&P 500 | Universe | Selected − S&P 500 | Selected − universe |
|---|---|---|---|---|---|---|
| 2023 | full year (3 Jan – 29 Dec) | +13.8% (−11.2%) | +26.3% (−9.9%) | +15.0% (−11.5%) | −12.5 pp | −1.1 pp |
| 2024 | full year (2 Jan – 31 Dec) | +7.2% (−6.3%) | +25.0% (−8.4%) | +9.9% (−6.9%) | −17.8 pp | −2.7 pp |
| 2025 | full year (2 Jan – 31 Dec) | **+21.4%** (−13.3%) | +17.9% (−18.7%) | +19.6% (−14.7%) | **+3.5 pp** | **+1.7 pp** |
| 2026 | **partial: 2 Jan – 18 Nov** | +3.1% (−9.9%) | +8.1% (−8.9%) | +5.6% (−9.1%) | −4.9 pp | −2.5 pp |

*Return, with the largest fall within that year in brackets. Each year runs from the previous year's last close.
Compounding the four yearly returns gives the full-period results exactly.*

- **Strongest period: 2025.** It was the only year the basket beat both benchmarks. It also lost less in the April
  sell-off.
- **Weakest period: 2024.** The S&P 500 gained 25% while the basket gained 7%, a gap of 17.8 points in one year. 2023
  was the second-worst year at −12.5 points. Most of the full-period shortfall was built in these first two years.
- **The smaller drawdowns were not consistent.** Within 2023 and 2026 the basket fell *further* than the S&P 500
  (−11.2% against −9.9%, and −9.9% against −8.9%). Its risk advantage comes mainly from the 2025 sell-off.

### Rolling 12-month periods

![Trailing 12-month return of the selected basket minus each benchmark, in percentage points, for windows ending 3 Jan 2024 to 18 Nov 2026](../Volume_IS/out_of_sample/backtest/figures/rolling_12m_difference.png)

*Figure 3. Rolling 12-month lead or lag. Above zero, the basket beat the benchmark over the preceding 252 trading days.
Against the S&P 500 (orange) the basket was behind in every window ending in 2024, by up to 20.6 points. It moved ahead
only in windows ending between 13 Nov 2025 and 8 Sep 2026, and even then not continuously.*

| | S&P 500 | Eligible universe |
|---|---|---|
| Windows (252 trading days, ending 3 Jan 2024 – 18 Nov 2026) | 723 | 723 |
| Windows in which the basket led | **159 (22.0%)** | **218 (30.2%)** |
| Led, windows ending in 2024 / 2025 / 2026 | 0 of 251 / 28 of 250 / 131 of 222 | 0 of 251 / 141 of 250 / 77 of 222 |
| Median difference | −4.6 pp | −1.4 pp |
| Worst window (end date) | −20.6 pp (12 Mar 2024) | −4.2 pp (11 Nov 2024) |
| Best window (end date) | +11.4 pp (20 Feb 2026) | +3.7 pp (28 Jan 2026) |

**The outperformance was concentrated, not widespread.** Against the S&P 500, 94 of the 159 leading windows are one
unbroken stretch ending 3 Dec 2025 – 20 Apr 2026. Against the universe, 161 of 218 end between 15 Aug 2025 and
7 Apr 2026. Both point to the same period, centred on 2025.

Consecutive windows share 251 of their 252 days, so these counts describe consistency over time. They are not 723
independent trials, and they should not be read as a statistical test.

### Diversification outcome (separate from performance)

The project's own measure is the number of **linked pairs**: pairs of funds in a basket whose 2019 portfolios
overlap by at least 30% (the sum, over shared securities, of the smaller of the two weights).

| Basket | ETFs | Linked pairs | ETFs with at least one too-similar partner in the basket |
|---|---|---|---|
| Selected (all 602 ones) | 602 | **0** | 0 |
| Selected, held (priced at cutoff) | 459 | **0** | 0 |
| Eligible universe | 962 | 5,811 | 675 (70%) |

The basket fully met its design goal: no two of its funds substantially duplicate each other. The equal-weight
universe, by contrast, holds many near-copies. This measures redundancy in the 2019 holdings; we did not re-measure it
on current holdings.

---

## 5. Conclusion and limitations

**Did the portfolio beat the S&P 500?** No. +52.7% against +101.1% from 30 Dec 2022 to 18 Nov 2026, a 48.4-point
shortfall, with a lower Sharpe ratio (0.57 against 1.00). It did have a smaller maximum drawdown (−13.3% against
−18.7%).

**Did it improve on the eligible ETF universe?** No. It trailed the equal-weight universe by 6.9 points, with a lower
Sharpe ratio (0.57 against 0.64) and a slightly smaller maximum drawdown (−13.3% against −14.7%).

**How consistent was the result?** The underperformance was consistent; the outperformance was not. The basket led
the S&P 500 in 1 of 4 calendar years (2025) and in 22% of rolling 12-month windows, all ending between
13 Nov 2025 and 8 Sep 2026. It never led in a window ending in 2024.

**Checks that do not change the answer**

| Variant | Cumulative return | vs S&P 500 | vs universe |
|---|---|---|---|
| **Primary: chromosome 1, buy-and-hold** | **+52.7%** | **−48.4 pp** | **−6.9 pp** |
| Other chromosomes in the file (0, 2, 3, 4) | +52.5% to +52.7% | −48.6 to −48.4 pp | −7.0 to −6.9 pp |
| Union of all 5 (earlier evaluation's basket) | +52.9% | −48.2 pp | −6.7 pp |
| Daily rebalancing (project's scoring convention), basket and universe both rebalanced | +55.4% | −45.7 pp | −7.3 pp* |
| SPY (adjusted close) instead of the index: SPY +100.2% | +52.7% | −47.5 pp | – |

*\*Daily-rebalanced basket +55.4% against daily-rebalanced universe +62.7%.*

**Limitations that matter**

- **Missing funds (survivorship).** 143 of the 602 selected ETFs could not be held: 116 have no ticker in the
  2026 SEC list (closed or merged funds), 17 have a ticker but no Yahoo prices, and 10 only started trading after the
  cutoff (mostly mutual funds that later became ETFs). In the universe, 278 of 1,240 are missing for the same reasons.
  Some of the closed funds were probably still trading on 30 Dec 2022 and closed later, and leaving them out could push
  either result up or down. The missing share is similar in the basket (24%) and the universe (22%), so the comparison
  between them is less affected than the comparison with the S&P 500. Missing funds are excluded, never counted as a 0%
  return.
- **Prices.** ETF returns use Yahoo Finance adjusted closes, which reinvest dividends and reflect fund fees. The S&P 500
  index has no fees, and SPY, which does, returned 0.9 points less. One fund in the universe, DFEN, has a single bad
  price on 3 Jun 2024 that reverses the next day. Its one-day effect on the 962-fund universe is about 0.07%, and it has
  no effect on cumulative returns. One held fund, INDS, lacks a price on 24 Oct 2025; its previous price is carried.
- **Idealized trading.** The portfolio is bought at the 30 Dec 2022 closing price, with no trading costs, no taxes, and
  no rebalancing over nearly four years.
- **One window.** 2023–2026 was led by large US stocks. A diversified basket of bond, international and sector funds
  would be expected to lag in that environment. A different period could give a different ranking against the S&P 500.
  It would not obviously change the shortfall against our own universe.
- **Retrospective test** (section 2): the selection used no holdout data, but the choice of chromosome file was made
  in 2026.

---

## 6. Reproduction

From the repository's `Volume_IS/` folder, with the project's Python environment (pandas, numpy, matplotlib; yfinance
only for the optional download):

```bash
cd Volume_IS
python backtest_vs_sp500.py
```

This run used `~/Downloads/etf_graphs/directed_study/.venv/bin/python backtest_vs_sp500.py`. It takes a few seconds,
reruns every check below, and gives byte-identical CSVs on a rerun. Add `--download-benchmarks` only to refresh the
S&P 500 data on purpose; that changes an input.

**Code**
- [Volume_IS/backtest_vs_sp500.py](../Volume_IS/backtest_vs_sp500.py): the entry point (selection, freeze, backtest,
  metrics, checks)
- [Volume_IS/plot_backtest.py](../Volume_IS/plot_backtest.py): the charts, drawn from the saved CSVs
- Reused: [Volume_IS/ga.py](../Volume_IS/ga.py) (`fitness`, `selected_etfs`, `load_prices`),
  [Volume_IS/evaluate_out_of_sample.py](../Volume_IS/evaluate_out_of_sample.py) (chromosome checks, data status),
  [Volume_IS/chromosomes.py](../Volume_IS/chromosomes.py) (the generator)

**Inputs**
- [chromosomes/aum/overlap_t0p3_k2_seed42.json](../Volume_IS/chromosomes/aum/overlap_t0p3_k2_seed42.json): the 5
  candidate chromosomes
- [output_all/nodes.csv](../Volume_IS/output_all/nodes.csv) (ETF list) and
  [output_all/adjacency_lists/overlap_t0p3.json](../Volume_IS/output_all/adjacency_lists/overlap_t0p3.json) (similarity graph)
- [data/etf_prices_2019_2022.csv](../Volume_IS/data/etf_prices_2019_2022.csv) (training) and
  [data/etf_prices_2022_2026.csv](../Volume_IS/data/etf_prices_2022_2026.csv) (holdout): Yahoo adjusted closes,
  downloaded 19 Nov 2026
- [data/benchmarks_2022_2026.csv](../Volume_IS/data/benchmarks_2022_2026.csv): `^SP500TR`, `^GSPC`, SPY adjusted
  close and the `^IRX` T-bill yield from Yahoo, downloaded 3 Dec 2026

**Outputs** in [Volume_IS/out_of_sample/backtest/](../Volume_IS/out_of_sample/backtest/)

| File | Contents |
|---|---|
| `candidates.csv` | The 5 chromosomes, their training scores, and which one was selected |
| `universe.csv` | **The frozen basket.** All 1,240 ETFs with bit position, ticker, the selected bit, cutoff eligibility, and initial weights for the basket and the universe. A rerun stops if the basket would change. |
| `daily_series.csv` | Daily value, return and drawdown for all three series; SPY; daily T-bill rate |
| `summary_full_period.csv` | The scorecard in section 3 |
| `calendar_years.csv` | The yearly table in section 4 |
| `rolling_12m.csv`, `rolling_12m_summary.csv` | Every rolling window and the counts in section 4 |
| `sensitivity.csv` | The variants in section 5 |
| `diversification.csv` | Linked-pair counts |
| `run_info.json` | Dates, conventions, data checks, and SHA-256 hashes of every input |
| `figures/` | The three charts |

**Checks the script runs every time:** the bit-to-ETF mapping (above); weights sum to 1; all series start at $10,000
on the same date; ETF and benchmark trading dates match exactly; every holding has a price at the cutoff; cumulative
return equals ending value ÷ $10,000 − 1; the daily returns and the four yearly returns each compound to the
full-period return; the reported maximum drawdown equals the minimum of the drawdown series; and the earlier
evaluation's union-basket and VTI results are reproduced exactly.
