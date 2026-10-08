"""Greedy Vertex Cover: hand-checked results, plus validity of every IS/VC heuristic on random graphs
(cross-checked with networkx, which is used only for checking)."""

import networkx as nx
import pytest

from IS import independent_set as indep
from VC import vertex_cover as cover
from small_graphs import CAPITAL, EIGHT, PATH, STAR, TRIANGLE


def test_vertex_cover_hand_results():
    assert cover.vc_max_degree(PATH) == {"b", "d"}
    assert cover.vc_min_degree(PATH) == {"b", "d"}          # a -> add b; c -> add d
    assert cover.vc_matching(PATH) == {"a", "b", "c", "d"}  # matching a-b, c-d
    assert cover.vc_max_degree(STAR) == {"h"}
    assert cover.vc_min_degree(STAR) == {"h"}
    assert cover.vc_max_degree(TRIANGLE) == {"x", "y"}
    assert cover.vc_min_degree(TRIANGLE) == {"y", "z"}      # x -> add both neighbors
    # max: C(3); then E(3, beats G by name); then G(2); then A-B left -> A
    assert cover.vc_max_degree(EIGHT) == {"A", "C", "E", "G"}
    # min: H -> add G; F -> add E; D -> add C; A -> add B
    assert cover.vc_min_degree(EIGHT) == {"B", "C", "E", "G"}
    # volume: B, F, D, C, H, G (each still had an edge when picked)
    assert cover.vc_volume(EIGHT, CAPITAL) == {"B", "C", "D", "F", "G", "H"}


def test_vc_sharpe_is_complement():
    s = indep.is_min_degree(EIGHT)
    assert cover.vc_from_independent_set(EIGHT, s) == set(EIGHT) - s


def test_input_graph_not_modified():
    before = {k: set(v) for k, v in EIGHT.items()}
    indep.is_max_degree(EIGHT), cover.vc_min_degree(EIGHT), cover.vc_volume(EIGHT, CAPITAL)
    assert EIGHT == before


# ---------------------------------------------------------------- validity, cross-checked with networkx

@pytest.mark.parametrize("seed", range(5))
def test_random_graphs_valid(seed):
    G = nx.gnp_random_graph(60, 0.08, seed=seed)
    adj = {str(v): {str(u) for u in G[v]} for v in G}
    Gs = nx.relabel_nodes(G, str)
    cap = {v: (int(v) * 37) % 101 for v in adj}
    w = {v: 0.01 + ((int(v) * 13) % 97) / 100 for v in adj}
    for s in [indep.is_min_degree(adj), indep.is_max_degree(adj), indep.is_volume(adj, cap), indep.is_gwmin(adj, w)]:
        assert indep.is_maximal_independent(adj, s)
        assert Gs.subgraph(s).number_of_edges() == 0 and nx.is_dominating_set(Gs, s)
    for s in [cover.vc_min_degree(adj), cover.vc_max_degree(adj), cover.vc_volume(adj, cap), cover.vc_matching(adj)]:
        assert cover.is_vertex_cover(adj, s)
        H = Gs.copy()
        H.remove_nodes_from(s)
        assert H.number_of_edges() == 0
    assert sum(w[v] for v in indep.is_gwmin(adj, w)) >= indep.gwmin_bound(adj, w)
