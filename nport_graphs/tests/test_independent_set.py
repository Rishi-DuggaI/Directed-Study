"""Greedy Independent Set: hand-checked results on small graphs. Run:  python -m pytest tests -q"""

import pytest

from IS import independent_set as indep
from small_graphs import CAPITAL, EIGHT, PATH, STAR, TRIANGLE, graph


def test_path():
    # min: a (deg 1, beats e by name) -> removes a,b; then c (deg 1) -> removes c,d; then e
    assert indep.is_min_degree(PATH) == {"a", "c", "e"}
    # max: b (deg 2, beats c,d by name) -> removes a,b,c; then d -> removes d,e
    assert indep.is_max_degree(PATH) == {"b", "d"}


def test_star():
    assert indep.is_min_degree(STAR) == {"l1", "l2", "l3", "l4"}    # l1 removes the hub, other leaves become isolated
    assert indep.is_max_degree(STAR) == {"h"}


def test_triangle():
    assert indep.is_min_degree(TRIANGLE) == {"x"}
    assert indep.is_max_degree(TRIANGLE) == {"x"}


def test_eight_node():
    # min: H(1) kills G,H; F(1) kills E,F; D(1) kills C,D; A(1) kills A,B
    assert indep.is_min_degree(EIGHT) == {"A", "D", "F", "H"}
    # max: C (deg 3, first by name) kills A,B,C,D; then G (deg 3) kills E,F,G,H
    assert indep.is_max_degree(EIGHT) == {"C", "G"}
    # volume order B80 F70 D60 C50 H40 G30 E20 A10: B kills A,C; F kills E,G; D and H are still free
    assert indep.is_volume(EIGHT, CAPITAL) == {"B", "D", "F", "H"}


def test_gwmin_prefers_low_degree_mid_weight():
    # hub (w 1.0, deg 4): 1.0/5 = 0.20;  leaves (w 0.5, deg 1): 0.5/2 = 0.25 -> a leaf wins, the hub is deleted
    w = {"h": 1.0, "l1": 0.5, "l2": 0.5, "l3": 0.5, "l4": 0.5}
    s = indep.is_gwmin(STAR, w)
    assert s == {"l1", "l2", "l3", "l4"}
    assert sum(w[v] for v in s) == pytest.approx(2.0)          # vs 1.0 for {h}
    assert indep.gwmin_bound(STAR, w) == pytest.approx(1.2)      # 0.2 + 4 * 0.25
    assert sum(w[v] for v in s) >= indep.gwmin_bound(STAR, w)


def test_gwmin_ties_by_weight_then_name():
    # p: 0.4/2 = 0.2, q: 0.2/1 = 0.2 (isolated). Same ratio -> higher weight p first, then q.
    g = graph([("p", "r")], nodes=["q"])
    assert indep.is_gwmin(g, {"p": 0.4, "q": 0.2, "r": 0.01}) == {"p", "q"}
