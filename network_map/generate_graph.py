import pandas as pd
import networkx as nx
from pyvis.network import Network

print("1. Loading dataset...")
df = pd.read_csv("clean_tech_etf_holdings.csv").dropna(subset=['stock_name'])

name_map = {
    'NVIDIA Corp.': 'NVIDIA', 'NVIDIA Corp': 'NVIDIA', 'NVIDIA CORP': 'NVIDIA', 'NVIDIA CORPORATION': 'NVIDIA',
    'Alphabet Inc': 'Alphabet', 'Microsoft Corp.': 'Microsoft', 'Microsoft Corp': 'Microsoft',
    'Broadcom Inc': 'Broadcom', 'Apple Inc': 'Apple', 'Meta Platforms Inc': 'Meta'
}
df['clean_stock'] = df['stock_name'].replace(name_map).astype(str)
df_stocks = df[~df['clean_stock'].str.contains('Repurchase|Cash|Money Market|USD|Deposit', case=False, na=False)].copy()

etf_by_stock = df_stocks.groupby('clean_stock')['etf_id'].apply(set).to_dict()
all_stocks = list(etf_by_stock.keys())

G = nx.Graph()
for stock in all_stocks:
    count = len(etf_by_stock[stock])
    G.add_node(
        stock, 
        size=max(8, count * 1.5), 
        title=f"{stock} (Held by {count} ETFs)",
        label=stock
    )

etf_to_stocks = df_stocks.groupby('etf_id')['clean_stock'].unique().to_dict()
edge_weights = {}
for etf_id, stocks in etf_to_stocks.items():
    s_list = [str(s) for s in stocks if pd.notna(s)]
    for i in range(len(s_list)):
        for j in range(i + 1, len(s_list)):
            pair = tuple(sorted([s_list[i], s_list[j]]))
            edge_weights[pair] = edge_weights.get(pair, 0) + 1

# Filter for interactive map: keep pairs sharing >= 8 ETFs so browser renders cleanly
MIN_SHARED_ETFS = 8
for (s1, s2), w in edge_weights.items():
    if w >= MIN_SHARED_ETFS:
        G.add_edge(s1, s2, weight=w)

print(f"2. Graph prepared: {G.number_of_nodes()} stock nodes | {G.number_of_edges()} web edges.")

print("3. Computing positions in Python...")
pos = nx.spring_layout(G, k=0.3, iterations=30, seed=42)

for node in G.nodes():
    G.nodes[node]['x'] = float(pos[node][0] * 2500)
    G.nodes[node]['y'] = float(pos[node][1] * 2500)

print("4. Generating interactive HTML...")
net = Network(height="900px", width="100%", bgcolor="#111111", font_color="white")
net.from_nx(G)

# Explicitly disable physics & loading stabilization in vis.js
net.set_options("""
var options = {
  "physics": {
    "enabled": false,
    "stabilization": { "enabled": false }
  }
}
""")

net.save_graph("interactive_map.html")
print("SUCCESS: interactive_map.html created!")
