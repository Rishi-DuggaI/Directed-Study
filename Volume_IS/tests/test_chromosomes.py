"""Window-based randomized greedy chromosomes on small hand-checked graphs. Run:  python -m pytest tests -q"""

import random
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "nport_graphs" / "tests"))

import chromosomes as ch                          # noqa: E402  (also puts nport_graphs on sys.path)
from IS import independent_set as indep           # noqa: E402
from small_graphs import CAPITAL, EIGHT, PATH, STAR, TRIANGLE   # noqa: E402

# PATH is a-b-c-d-e; give it AUMs so the order is c, a, e, b, d
PATH_AUM = {"a": 40, "b": 20, "c": 50, "d": 10, "e": 30}
SHARPE_W = {"A": 0.2, "B": 0.9, "C": 0.5, "D": 0.4, "E": 1.0, "F": 0.3, "G": 0.6, "H": 0.01}


@pytest.mark.parametrize("adj", [PATH, STAR, TRIANGLE, EIGHT])
def test_k1_equals_existing_greedy(adj):
    aum = CAPITAL if adj is EIGHT else {v: ord(v[-1]) for v in adj}
    w = SHARPE_W if adj is EIGHT else {v: 0.5 for v in adj}
    expected = {"aum": indep.is_volume(adj, aum), "min_degree": indep.is_min_degree(adj),
                "max_degree": indep.is_max_degree(adj), "sharpe": indep.is_gwmin(adj, w)}
    for rank, want in expected.items():
        baskets, attempts = ch.generate(adj, ch.rank_key(rank, aum, w), k=1, n=5, seed=0, max_attempts=100)
        assert baskets == [want] and attempts == 1, rank


def test_k1_aum_hand_checked():
    # AUM order B80 F70 D60 C50 H40 G30 E20 A10: B kills A,C; F kills E,G; D and H are still free
    baskets, _ = ch.generate(EIGHT, ch.rank_key("aum", CAPITAL), 1, 1, 0, 10)
    assert baskets == [{"B", "D", "F", "H"}]


def test_k2_path_all_outcomes():
    # window {c, a}: c -> removes b, d; then {a, e} -> a then e, or e then a: {a, c, e}
    #                a -> removes b; then {c, e}: c -> {a, c, e}; e -> removes d, then {c} -> {a, c, e}
    # so k=2 with AUM ranking can only produce {a, c, e} here
    baskets, _ = ch.generate(PATH, ch.rank_key("aum", PATH_AUM), k=2, n=3, seed=1, max_attempts=50)
    assert baskets == [{"a", "c", "e"}]


def test_k2_max_degree_path_all_outcomes():
    # degrees a1 b2 c2 d2 e1: window {b, c}
    #   b -> removes a, b, c; d-e left (deg 1 each), window {d, e}: {b, d} or {b, e}
    #   c -> removes b, c, d; a and e left isolated: {a, c, e}
    baskets, _ = ch.generate(PATH, ch.rank_key("max_degree"), k=2, n=5, seed=3, max_attempts=100)
    assert set(baskets) == {frozenset("bd"), frozenset("be"), frozenset("ace")}


@pytest.mark.parametrize("rank", ["aum", "min_degree", "max_degree", "sharpe"])
def test_k3_baskets_are_unique_and_maximal(rank):
    baskets, _ = ch.generate(EIGHT, ch.rank_key(rank, CAPITAL, SHARPE_W), k=3, n=10, seed=7, max_attempts=200)
    assert len(set(baskets)) == len(baskets) >= 1
    for b in baskets:
        assert indep.is_maximal_independent(EIGHT, set(b))


def test_same_seed_same_output():
    key = ch.rank_key("min_degree")
    assert ch.generate(EIGHT, key, 3, 5, 11, 100) == ch.generate(EIGHT, key, 3, 5, 11, 100)


def test_isolated_etf_always_selected():
    adj = {"x": {"y"}, "y": {"x"}, "lonely": set()}
    for rank in ["aum", "min_degree", "max_degree", "sharpe"]:
        key = ch.rank_key(rank, {"x": 3, "y": 2, "lonely": 1}, {"x": 1.0, "y": 0.5, "lonely": 0.01})
        assert "lonely" in ch.window_random_independent_set(adj, key, 3, random.Random(0))


def test_encoding_and_verify():
    canonical = sorted(PATH)
    c = {"num_selected": 3, "etfs": ["a", "c", "e"], "bits": ch.encode({"a", "c", "e"}, canonical)}
    assert c["bits"] == "10101"
    ch.verify(PATH, canonical, [c])
    with pytest.raises(AssertionError):     # a-b adjacent
        ch.verify(PATH, canonical, [{"num_selected": 2, "etfs": ["a", "b"], "bits": ch.encode({"a", "b"}, canonical)}])
    with pytest.raises(AssertionError):     # bits disagree with the list
        ch.verify(PATH, canonical, [{"num_selected": 2, "etfs": ["a", "c"], "bits": "10101"}])


def test_missing_aum(tmp_path):
    nodes = tmp_path / "nodes.csv"
    nodes.write_text("node_id,net_assets,num_holdings\na,5,1\nb,,1\nc,3,1\nd,2,1\ne,1,1\n")
    with pytest.raises(SystemExit, match="unavailable for 1 of 5"):
        ch.load_aum(nodes, set(PATH))


def test_daily_sharpe():
    # returns +1%, -0.5%, +1%, -0.5%: mean 0.25%, std 0.866% -> sqrt(252) * 0.2887 = 4.58
    prices = pd.DataFrame({"X": [100, 101, 100.495, 101.49995, 100.9925], "Y": [1, 1, 1, 1, 1],
                           "Z": [10, None, None, None, 11]})
    s = ch.daily_sharpe(prices, min_days=3)
    assert s["X"] == pytest.approx(252 ** 0.5 * 0.0025 / 0.0086603, rel=1e-3)
    assert s["Y"] is None          # zero std
    assert s["Z"] is None          # too few days
