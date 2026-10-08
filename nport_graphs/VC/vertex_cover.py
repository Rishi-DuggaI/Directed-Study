"""
Greedy Vertex Cover heuristics.

Every function works on a deep copy, so the caller's graph is never changed.
Ties are always broken by ETF name (alphabetical), so results are deterministic.
"""

import copy

from common.graph_ops import delete_nodes, drop_isolated, edges


def greedy_vertex_cover(adj, pick):
    """Repeat until no edges remain: pick v (among ETFs that still have edges), add it, delete v and its edges."""
    g = copy.deepcopy(adj)
    drop_isolated(g)
    cover = set()
    while g:
        v = pick(g)
        cover.add(v)
        delete_nodes(g, {v})
        drop_isolated(g)
    return cover


def vc_max_degree(adj):
    """Pick the ETF with the largest current degree."""
    return greedy_vertex_cover(adj, lambda g: min(g, key=lambda v: (-len(g[v]), v)))


def vc_volume(adj, capital):
    """Pick the ETF with the highest capital among ETFs that still have edges."""
    return greedy_vertex_cover(adj, lambda g: min(g, key=lambda v: (-capital[v], v)))


def vc_min_degree(adj):
    """Pick the ETF v with the smallest current degree (among ETFs with edges), put all of v's remaining
    neighbors in the cover and delete them. v itself is left out: all its edges are now covered."""
    g = copy.deepcopy(adj)
    drop_isolated(g)
    cover = set()
    while g:
        v = min(g, key=lambda u: (len(g[u]), u))
        nbrs = set(g[v])
        cover |= nbrs
        delete_nodes(g, nbrs)
        drop_isolated(g)
    return cover


def vc_from_independent_set(adj, independent_set):
    """The complement of a maximal independent set is a vertex cover (used for VC_sharpe)."""
    return set(adj) - set(independent_set)


def vc_matching(adj):
    """Classic 2-approximation: build a maximal matching (edges in name order) and take both endpoints."""
    cover = set()
    for u, v in sorted(edges(adj)):
        if u not in cover and v not in cover:
            cover |= {u, v}
    return cover


def is_vertex_cover(adj, s):
    """Every edge has at least one endpoint in s."""
    return all(u in s or v in s for u, v in edges(adj))
