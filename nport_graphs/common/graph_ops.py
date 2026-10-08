"""
Small helpers shared by the Independent Set and Vertex Cover greedy algorithms.

A graph is a plain dict of sets:  {"XLK": {"VGT", "FTEC"}, "VGT": {"XLK"}, "FTEC": {"XLK"}, "ARKK": set()}
"""


def delete_nodes(g, nodes):
    """Delete `nodes` from g in place and remove them from every remaining neighbor list."""
    for v in list(nodes):
        for u in g.pop(v, set()):
            if u in g:
                g[u].discard(v)


def drop_isolated(g):
    """Delete nodes that no longer have any edges (used by vertex cover: they need no covering)."""
    for v in [v for v, nbrs in g.items() if not nbrs]:
        del g[v]


def edges(g):
    """Each undirected edge once, as a sorted tuple."""
    return {tuple(sorted((u, v))) for u, nbrs in g.items() for v in nbrs}
