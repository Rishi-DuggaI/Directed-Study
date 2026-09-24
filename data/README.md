## Data: `clean_tech_etf_holdings.csv`

Portfolio holdings for 159 U.S.-registered technology-related ETFs and mutual
funds. Each row is one security held by one fund.

**Size:** 11,112 rows × 6 columns

### Columns

| Column | Type | Description |
|---|---|---|
| `etf_name` | string | Fund name. Not unique: two names ("Technology Fund", "Biotechnology Fund") are shared by different funds. |
| `etf_id` | string | SEC series identifier (e.g., `S000004452`). Missing for 6 funds (441 rows). |
| `stock_name` | string | Name of the held security as reported by the fund. Formatting is inconsistent across funds (e.g., "NVIDIA Corp", "NVIDIA Corp.", "NVIDIA CORPORATION"). 7 rows are blank. |
| `stock_cusip` | string | 9-character CUSIP of the held security. `000000000` is a placeholder used for securities without a reported CUSIP, mostly non-U.S. listings. |
| `portfolio_weight_pct` | float | Holding's weight as a percentage of the fund's net assets. |
| `position_value_usd` | float | Market value of the position. **Currently 0.0 for all rows; not populated.** |

### Fund coverage

Funds span broad information technology, semiconductors, software, biotechnology
and healthcare, and thematic strategies (AI, robotics, blockchain, space,
autonomous vehicles, nuclear, lithium/battery, clean technology). The set also
includes leveraged and inverse funds, two "ex-technology" index funds, one
high-yield bond fund, and several funds that hold other ETFs. Holdings per fund
range from 2 to 419.

### Known issues

- **Duplicate snapshots:** Some funds have their holdings listed twice (548
  duplicate fund–CUSIP rows), so their weights sum to roughly 160–212%.
- **Weights not summing to 100%:** Leveraged, inverse, and derivatives-based
  funds report only part of their exposure as holdings, so their weights can
  sum well below 100%.
- **Non-equity holdings:** Rows include cash, money market funds, Treasury
  bills, repurchase agreements, corporate bonds, and other ETFs or trusts.
- **Identifiers:** Placeholder CUSIPs and inconsistent security names mean the
  same company may not match across funds without cleaning.
- **No dates, dollar values, or fund AUM** are included.

----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
