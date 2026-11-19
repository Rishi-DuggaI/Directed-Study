# Did our 2019–2022 ETF selection hold up? An out-of-sample check

**Short answer.** We took the 609 ETFs selected by our historical chromosomes and froze the list at the
**30 Dec 2022** close. We then measured how it performed from **3 Jan 2023 to 18 Nov 2026**, the last date in
our data. An equal-weight portfolio of the selected ETFs **gained +52.9%**, which is a solid positive return.
Over the same dates the US stock market (VTI) **gained +97.6%**, so the list trailed it by **44.7 percentage
points**. It also trailed the ETFs we did *not* select by 12.9 points.

**Most important caveat:** the selection rule was built to pick *diversified* funds, not funds expected to
earn high returns. On top of that, the portfolio covers only **463 of the 609** selected ETFs (76%), because
the rest have no usable later prices. This is one evaluation window.

Full technical notes are in section 9 of [Volume_IS/README.md](../Volume_IS/README.md#9-out-of-sample-evaluation-20232026).

---

## 1. What we tested

- **Question:** if we fix a list of ETFs using only information available by the end of 2022, how does that
  list perform afterwards?
- **Why it matters:** a selection judged on the same data that produced it always looks good. Testing on
  later data that the selection never saw is the honest check.

| Date | What happens |
|---|---|
| 30 Sep / 31 Oct 2019 | holdings dates of the SEC filings used for selection (filed 7 Nov – 30 Dec 2019) |
| **30 Dec 2022** | **cutoff**: the last day of our 2019–2022 price data. The list is frozen here. |
| 30 Dec 2022 close → 3 Jan 2023 close | the first daily return counted in the evaluation |
| **18 Nov 2026** | **final data date**: the last day with a benchmark price |

---

## 2. How we selected and evaluated the ETFs

### Step 1: Historical data and the selection criterion
We started from the SEC's Q4 2019 N-PORT data set, in which every US fund lists its holdings. From it we
identified **1,240 ETFs**. For every pair of ETFs we computed their **weighted holdings overlap**: the share
of the portfolio that both funds hold. A pair counts as "too similar" when the overlap is **above 30%**. This
gives a similarity graph with 7,586 links, and 373 of the ETFs are similar to nothing.

> Code: [`nport_to_graphs.py`](../nport_graphs/graph_building/nport_to_graphs.py) builds the graph. The result
> is saved as [`overlap_t0p3.json`](../Volume_IS/output_all/adjacency_lists/overlap_t0p3.json) (each ETF and
> the ETFs it is too similar to). [`nodes.csv`](../Volume_IS/output_all/nodes.csv) holds each ETF's ticker,
> name and 2019 AUM.

**What "best" meant here.** There is no return target. The generator builds a basket in which **no two ETFs
are too similar**. Among the funds still allowed, it prefers the **largest by assets under management (AUM)**:
1. Rank the allowed ETFs by 2019 AUM.
2. Pick one of the top two at random.
3. Remove the pick and every ETF linked to it.
4. Repeat until nothing is left.

The result is a large, non-redundant basket of 600–602 ETFs, called a *maximal independent set*. Choosing
large funds also means choosing liquid ones. A basket like this is "best" in the sense of **diversification**,
not in the sense of expected return.

> Code: [`window_random_independent_set`](../Volume_IS/chromosomes.py#L102) decides which ETFs are selected.
> [`rank_key`](../Volume_IS/chromosomes.py#L87) defines the ranking (`aum` = largest first), and
> [`load_aum`](../Volume_IS/chromosomes.py#L56) reads AUM. [`verify`](../Volume_IS/chromosomes.py#L140)
> checks that no basket contains a linked pair.

### Step 2: Binary chromosomes
Each basket is stored as a **chromosome**: a string of 0s and 1s with one position per ETF. The positions
follow a fixed order called `canonical_order`: all 1,240 ETF IDs sorted alphabetically.

Tiny example: suppose the universe were `[AADR, AAXJ, ACWI]`. Then the chromosome `[1, 0, 1]` means
"AADR selected, AAXJ not, ACWI selected". The real chromosomes work the same way: position i always refers to
`canonical_order[i]`. The first bits of the real chromosome 0 are
`AADR=1, AAXJ=0, ACWI=0, ACWX=0, AFDM=1`.

Why this matters: if the bits and the ETF list ever got out of line by even one position, every later result
would be about the wrong funds. So the evaluation re-checks the mapping on every run. Each bit string must
have exactly 1,240 bits, and decoding it must give exactly the ETF list saved next to it.

> Code: [`encode`](../Volume_IS/chromosomes.py#L132) and [`decode`](../Volume_IS/chromosomes.py#L136)
> convert between baskets and bits. [`ga.selected_etfs`](../Volume_IS/ga.py#L62) is the decoder the GA uses.
> The evaluation checks the mapping in
> [`check_chromosome_mapping`](../Volume_IS/evaluate_out_of_sample.py#L49). The chromosomes we evaluated are in
> [`overlap_t0p3_k2_seed42.json`](../Volume_IS/chromosomes/aum/overlap_t0p3_k2_seed42.json); its
> `canonical_order` field is the ordered ETF universe.

### Step 3: The union
We evaluated the **5 chromosomes** in that file. It is the file that every other script in the repository
uses by default. The repository had no saved "final" list, so we adopted this rule, which is our own
assumption:

> **Union** = every ETF marked 1 in at least one of the 5 chromosomes, listed once, together with how many of
> the 5 selected it.

The union contains **609 unique ETFs**, and 594 of them appear in all 5 chromosomes. The five baskets differ
only in a few large funds that the random choice swapped, such as VTI vs VOO and IWR vs VO. We did *not*
pool all 112 saved chromosome files: their union covers 1,220 of the 1,240 ETFs, which is almost no
selection at all.

> Code: [`count_selections`](../Volume_IS/evaluate_out_of_sample.py#L70) builds the union. Each file is
> decoded with its own `canonical_order`.

### Step 4: Freezing the list
The script writes the union to `Volume_IS/out_of_sample/historical_selection.csv` **before it opens any
post-2022 price file**. If a later run would produce a different list, the script stops with an error. The
table keeps two historical numbers in separate columns, because they measure different things:
- `score_aum_usd_2019` is the **selection score**: the fund's 2019 AUM, which is what the ranking used.
- `hist_cumulative_return` is the fund's **return** over Oct 2019 – Dec 2022. The selection did *not* use it.

> Code: [`build_historical_selection`](../Volume_IS/evaluate_out_of_sample.py#L94) and
> [`freeze_selection`](../Volume_IS/evaluate_out_of_sample.py#L117).

**How the cutoff keeps future data out.**
- The selection itself only used 2019 holdings. They were public by early 2020, almost three years before
  the cutoff.
- The 30 Dec 2022 close is used only as the *starting* price. Every evaluation return ends after the cutoff,
  so no daily return is counted in both periods.

### Step 5: Matching the funds to later data
The ETFs are matched by ID. The ID is the fund's ticker from the SEC's ticker file, which is linked to the
fund's permanent SEC series ID. Every selected ETF stays in the results, and each gets a `data_status`:

| Status | Meaning | Count | In portfolio? |
|---|---|---|---|
| `full` | priced from the cutoff to the final date | 463 | yes |
| `partial_ended_early` | priced at the cutoff, stopped trading later | 0 | yes, held as cash after its last price |
| `partial_started_late` | no price at the cutoff; prices start in 2026 | 10 | no, flagged as an uncertain match |
| `no_data` | has a ticker, but no prices exist (closed, liquidated or matured) | 17 | no |
| `no_ticker` | fund no longer has a ticker; kept under its SEC series ID | 119 | no |

Missing funds are **listed and excluded, never counted as a 0% return**.
- **Ticker changes:** we did not trace ticker changes one by one. Instead, suspicious matches are flagged in a
  `match_note` column.
  - The 10 late starters look like mutual funds that converted to ETFs in 2026.
  - Three funds (ITA, QUAL, SOXX) have prices that differ between our two price downloads. This is consistent
    with stock splits between the downloads; each file is internally consistent, so their returns are
    unaffected.

> Code: [`data_status`](../Volume_IS/evaluate_out_of_sample.py#L131),
> [`match_note`](../Volume_IS/evaluate_out_of_sample.py#L147) and
> [`evaluate_each_etf`](../Volume_IS/evaluate_out_of_sample.py#L167). Prices are downloaded with
> [`fetch_prices.py`](../nport_graphs/graph_building/fetch_prices.py), and
> [`ga.load_prices`](../Volume_IS/ga.py#L45) maps tickers to ETF IDs.

### Step 6: Measuring performance
- **Return measure:** Yahoo Finance adjusted closing prices. These are adjusted for splits and dividends, so
  last ÷ first − 1 approximates total return with dividends reinvested.
- **Portfolio:** equal-weight buy-and-hold. We put the same dollar amount into each of the 463 priced ETFs at
  the 30 Dec 2022 close and never rebalanced. There are no trading costs.
- **Benchmark:** VTI (Vanguard Total Stock Market ETF), measured over exactly the same dates. VTI is a
  stock-only benchmark, while our list also holds bond, international and sector funds.
- **Second comparison:** the 499 ETFs from the same 2019 universe that were *not* selected, put in the same
  kind of portfolio.

> Code: [`buy_and_hold_value`](../Volume_IS/evaluate_out_of_sample.py#L195),
> [`portfolio_summary`](../Volume_IS/evaluate_out_of_sample.py#L224) and
> [`summarize_portfolio`](../Volume_IS/evaluate_out_of_sample.py#L203). Volatility, Sharpe ratio and drawdown
> come from [`ga.portfolio_metrics`](../Volume_IS/ga.py#L70).

---

## 3. Key metrics

All figures cover the period from the 30 Dec 2022 close to 18 Nov 2026.

| Metric | Observed | How to read it |
|---|---|---|
| Unique ETFs selected (union) | **609** (594 in all 5 chromosomes) | the frozen list; the 5 chromosomes nearly agree |
| Diversification at selection | **0** linked pairs within each chromosome (more than 30% overlap counts as linked) | this is the property that was selected for; each chromosome is checked by `verify` |
| Full data coverage | **463 / 609 (76%)** | these ETFs make up the portfolio |
| Partial coverage | **10** started late, 0 ended early | the late starters are excluded from the portfolio |
| No usable data | **136** (119 no ticker, 17 no prices) | listed by name, excluded, not counted as 0% |
| **Selected portfolio, cumulative return** | **+52.9%** *(463 of 609 ETFs)* | positive absolute return; 11.5% per year |
| **Benchmark VTI, cumulative return** | **+97.6%** (same dates) | the US stock market; 19.2% per year |
| **Gap vs benchmark** | **−44.7 percentage points** | the list did not beat the market |
| Not-selected ETFs, cumulative return | +65.8% *(499 ETFs)* | the list also trailed the funds it left out, by 12.9 points |
| Volatility (annualized) | 12.9% selected vs 15.2% VTI | the list moved less from day to day |
| Worst peak-to-trough fall (max drawdown) | −13.3% selected vs −19.3% VTI | the list fell less in its worst stretch |
| Sharpe ratio (0% risk-free rate) | 0.91 selected vs 1.23 VTI | VTI also earned more per unit of risk |
| Individual ETFs (the 463 fully covered) | 438 rose, 25 fell; 46 beat VTI; median +49.4% | most funds made money, few beat the market |

**Pending (not measured yet):**
- whether the 609-fund *union* is itself free of overlapping pairs (only each individual chromosome is
  checked);
- whether the funds were still diversified in 2026. Measuring that would need 2026 holdings for the same
  funds.

---

## 4. Interpretation

- **Positive return is not the same as beating the benchmark.** The list made money: +52.9%, and 438 of the
  463 priced funds rose. It still earned about 45 points less than VTI, and only 46 of the funds beat VTI on
  their own.
- **This is roughly what the selection rule predicts.** A large, equal-weighted basket of *dissimilar* funds
  holds many bond, international and sector ETFs. In 2023–2026, large US stocks led, so such a basket lags a
  US-stock index. In exchange it was less volatile and had a smaller drawdown.
- **The selection was never a return forecast.** It selected for low holdings overlap, with large funds
  preferred. This test therefore tells us how a diversified basket fared in one period. It does not tell us
  whether our diversification method "works". Whether the diversification itself persisted is still pending
  (see above).
- **The data gaps matter.** About a quarter of the selected funds are excluded. They include 6 iBonds funds
  that matured as designed, Russia funds frozen after 2022, and funds that simply closed. Closed funds often
  did poorly, but we cannot measure them, so the true result could be somewhat lower or higher. The
  not-selected comparison group has the same problem (132 excluded).
- **One window is one data point.** This is evidence about 2023–2026, a period dominated by US large-cap
  stocks. A different period, or one with weak US stocks, could rank the portfolios differently. It does not
  show that the method fails in general.

---

## 5. Where to go deeper

| Topic | File | Look for |
|---|---|---|
| Similarity graph construction | [`nport_graphs/graph_building/nport_to_graphs.py`](../nport_graphs/graph_building/nport_to_graphs.py) | overlap and Jaccard calculation |
| Chromosome generation and selection logic | [`Volume_IS/chromosomes.py`](../Volume_IS/chromosomes.py) | `window_random_independent_set`, `rank_key`, `generate`, `verify` |
| Bit ↔ ETF mapping | [`Volume_IS/chromosomes.py`](../Volume_IS/chromosomes.py#L132), [`Volume_IS/ga.py`](../Volume_IS/ga.py#L62) | `encode`, `decode`, `selected_etfs` |
| Ordered ETF universe and the chromosomes evaluated | [`chromosomes/aum/overlap_t0p3_k2_seed42.json`](../Volume_IS/chromosomes/aum/overlap_t0p3_k2_seed42.json) | `canonical_order`, `chromosomes[i].bits` |
| ETF names, tickers, AUM | [`Volume_IS/output_all/nodes.csv`](../Volume_IS/output_all/nodes.csv) | `node_id`, `ticker`, `net_assets` |
| Union, freeze, evaluation | [`Volume_IS/evaluate_out_of_sample.py`](../Volume_IS/evaluate_out_of_sample.py) | `count_selections`, `freeze_selection`, `evaluate_each_etf`, `portfolio_summary` |
| Tests of the evaluation | [`Volume_IS/tests/test_evaluate_out_of_sample.py`](../Volume_IS/tests/test_evaluate_out_of_sample.py) | mapping, union, coverage, buy-and-hold |
| Full methodology notes | [`Volume_IS/README.md`, section 9](../Volume_IS/README.md#9-out-of-sample-evaluation-20232026) | dates, missing data, output columns |

**Result tables.** The script writes these to `Volume_IS/out_of_sample/` on your machine; they are not in the
repository yet:
- `historical_selection.csv`: the frozen list, one row per ETF;
- `evaluation_by_etf.csv`: return, coverage and flags for each ETF;
- `evaluation_summary.csv`: the four portfolios;
- `run_info.json`: the dates, plus a hash of every input file.

**Reproduce the results** from the repository root. Both price files are required: the
`Volume_IS/data/etf_prices_2019_2022.csv` file and the `Volume_IS/data/etf_prices_2022_2026.csv` file. Use the
saved copies; a fresh download gives slightly different prices.
```bash
cd Volume_IS
python evaluate_out_of_sample.py
```
