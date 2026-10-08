"""
Greedy Independent Set heuristics.

Every function works on a deep copy, so the caller's graph is never changed.
Ties are always broken by ETF name (alphabetical), so results are deterministic.
"""

import copy

from common.graph_ops import delete_nodes


def greedy_independent_set(adj, pick):
    """Repeat until the graph is empty: pick v, add it to the set, delete v and all its neighbors."""
    g = copy.deepcopy(adj)
    chosen = set()
    while g:
        v = pick(g)
        chosen.add(v)
        delete_nodes(g, {v} | g[v])
    return chosen


def is_min_degree(adj):
    """Pick the ETF with the smallest current degree."""
    return greedy_independent_set(adj, lambda g: min(g, key=lambda v: (len(g[v]), v)))


def is_max_degree(adj):
    """Pick the ETF with the largest current degree."""
    return greedy_independent_set(adj, lambda g: min(g, key=lambda v: (-len(g[v]), v)))


def is_volume(adj, capital):
    """Pick ETFs in decreasing order of capital (capital: {etf: number})."""
    return greedy_independent_set(adj, lambda g: min(g, key=lambda v: (-capital[v], v)))


def is_gwmin(adj, w):
    """Weighted greedy (GWMIN): pick the ETF with the highest w(v) / (current degree + 1).
    Ties: higher w first, then name."""
    return greedy_independent_set(adj, lambda g: min(g, key=lambda v: (-w[v] / (len(g[v]) + 1), -w[v], v)))


def gwmin_bound(adj, w):
    """GWMIN guarantee: the weight of its independent set is at least sum over all v of w(v) / (deg(v) + 1),
    using degrees in the original graph."""
    return sum(w[v] / (len(adj[v]) + 1) for v in adj)


def is_independent(adj, s):
    """No two ETFs in s are adjacent."""
    return all(not (adj[v] & s) for v in s)


def is_maximal_independent(adj, s):
    """Independent, and every ETF outside s has a neighbor in s (nothing more can be added)."""
    return is_independent(adj, s) and all(adj[v] & s for v in adj if v not in s)
