# Tech fund overlap: holdings network and k-means clusters

Interactive visualizations of how 151 technology-related ETFs and mutual funds overlap in their stock holdings.

**Live demo:** https://YOUR-USERNAME.github.io/etf-overlap/

- **Graph G (stock network):** each node is a stock, sized by how many funds hold it; each edge is the number of funds that hold both stocks.
- **k-means (fund clusters):** each dot is a fund, placed by its first two principal components and coloured by cluster. Switch k from 2 to 8.

## Run it yourself

```bash
git clone https://github.com/YOUR-USERNAME/etf-overlap.git
cd etf-overlap
pip install -r requirements.txt
python src/analysis.py      # rebuilds docs/index.html
```

Then open `docs/index.html` in a browser. No server needed.

## How it works

| File | What it does |
|---|---|
| `src/clean.py` | Loads the CSV, removes cash, bonds, fund-of-fund lines and duplicate snapshots, and merges spelling variants and share classes of the same company |
| `src/analysis.py` | Builds the fund × stock matrix, computes Graph G, runs k-means (written from scratch, with k-means++ seeding and 20 restarts) for k = 2 to 8, and writes the page |
| `src/template.html` | The D3 page; data is injected at build time |
| `docs/index.html` | The built page, served by GitHub Pages |

Graph G is the stock projection of the bipartite fund–stock graph: node size is a column sum of the membership matrix **B**, and edge weights are entries of **BᵀB**. For k-means, each fund's portfolio-weight vector is normalized to unit length (so distance behaves like cosine similarity), reduced to 10 principal components, and clustered.

## Data: `data/clean_tech_etf_holdings.csv`

Portfolio holdings for 159 U.S.-registered technology-related funds, one row per security held by one fund (11,112 rows).

| Column | Description |
|---|---|
| `etf_name` | Fund name (not unique) |
| `etf_id` | SEC series identifier; missing for 6 funds |
| `stock_name` | Held security's name; spelling varies across funds |
| `stock_cusip` | 9-character CUSIP; `000000000` is a placeholder, mostly for non-U.S. listings |
| `portfolio_weight_pct` | Holding's weight as a percentage of the fund's net assets |
| `position_value_usd` | Not populated (0.0 in every row) |

Known issues: some funds list their holdings twice, leveraged and inverse funds report only part of their exposure, and the file has no dates, dollar values, or fund AUM.
