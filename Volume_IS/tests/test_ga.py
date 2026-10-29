"""fitness, mutate and crossover from ga.py, on hand-checked inputs. Run:  python -m pytest tests -q"""

import json
import math
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ga   # noqa: E402

UNIVERSE = ["A", "B", "C", "D"]
DAYS = pd.date_range("2019-01-01", periods=5, freq="D")
# A rises 1%/day, B falls 1%/day, C is flat, D has no prices
PRICES = pd.DataFrame({"A": [100 * 1.01 ** i for i in range(5)],
                       "B": [100 * 0.99 ** i for i in range(5)],
                       "C": [50.0] * 5}, index=DAYS)


# ---------------------------------------------------------------- fitness

def test_selected_etfs_follow_universe_order():
    assert ga.selected_etfs("1010", UNIVERSE) == ["A", "C"]
    with pytest.raises(ValueError):
        ga.selected_etfs("101", UNIVERSE)
    with pytest.raises(ValueError):
        ga.selected_etfs("10a0", UNIVERSE)


def test_equal_weight_metrics_by_hand():
    # A + C: daily return (0.01 + 0) / 2 = 0.005 every day, so no volatility and no drawdown
    r = ga.fitness_report("1010", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES)
    assert r["num_selected"] == 2 and r["num_priced"] == 2 and r["num_days"] == 4
    assert r["metrics"]["ann_return"] == pytest.approx(252 * 0.005)
    assert r["metrics"]["ann_volatility"] == pytest.approx(0, abs=1e-12)
    assert r["metrics"]["max_drawdown"] == pytest.approx(0)


def test_drawdown_and_weighted_fitness():
    # B alone: value 0.99^4 at the end -> drawdown 1 - 0.99^4
    r = ga.fitness_report("0100", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES,
                          weights={"ann_return": 1.0, "max_drawdown": 2.0})
    assert r["metrics"]["max_drawdown"] == pytest.approx(0.99 ** 4 - 1)
    assert r["fitness"] == pytest.approx(252 * -0.01 + 2 * (0.99 ** 4 - 1))


def test_date_range_is_respected():
    # only days 3-5 -> 2 returns
    r = ga.fitness_report("1000", UNIVERSE, DAYS[2], DAYS[4], prices=PRICES)
    assert (r["start"], r["end"], r["num_days"]) == ("2019-01-03", "2019-01-05", 2)


def test_etfs_without_prices_are_skipped_and_reported():
    r = ga.fitness_report("1001", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES)
    assert r["num_priced"] == 1 and r["etfs_without_prices"] == ["D"]
    assert ga.fitness("0001", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES) == float("-inf")
    assert ga.fitness("0000", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES) == float("-inf")


def test_unknown_metric_rejected():
    with pytest.raises(ValueError):
        ga.fitness("1000", UNIVERSE, DAYS[0], DAYS[-1], prices=PRICES, weights={"alpha": 1})


def test_real_chromosome_file():
    f = json.loads((ROOT / "chromosomes" / "sharpe" / "corr_t0p9_k1_seed42.json").read_text())
    r = ga.fitness_report(f["chromosomes"][0]["bits"], f["canonical_order"], "2018-10-01", "2019-09-30")
    assert r["num_selected"] == f["chromosomes"][0]["num_selected"]
    assert r["num_priced"] == r["num_selected"]          # correlation graphs contain only priced ETFs
    assert math.isfinite(r["fitness"])


# ---------------------------------------------------------------- mutation

@pytest.mark.parametrize("num_flips", [0, 1, 7, 20])
def test_mutate_flips_exactly_num_flips_bits(num_flips):
    parent = "0110100111" * 2
    child = ga.mutate(parent, num_flips, random.Random(num_flips))
    assert len(child) == len(parent)
    assert sum(a != b for a, b in zip(parent, child)) == num_flips


def test_mutate_is_reproducible_and_checks_input():
    assert ga.mutate("0" * 50, 5, random.Random(1)) == ga.mutate("0" * 50, 5, random.Random(1))
    with pytest.raises(ValueError):
        ga.mutate("0101", 5)
    with pytest.raises(ValueError):
        ga.mutate("0121", 1)


# ---------------------------------------------------------------- crossover

def test_crossover_alternates_segments():
    p1, p2 = "0" * 12, "1" * 12
    c1, c2 = ga.crossover(p1, p2, 3, random.Random(0))
    # all-0 vs all-1 parents: each child reads as 0-run, 1-run, 0-run (resp. 1, 0, 1), complementary
    assert len(c1) == len(c2) == 12
    assert all(a != b for a, b in zip(c1, c2))
    assert c1[0] == "0" and c1[-1] == "0"
    assert sum(a != b for a, b in zip(c1, c1[1:])) == 2


@pytest.mark.parametrize("num_slices", [1, 2, 5, 12])
def test_crossover_keeps_every_bit_from_one_parent(num_slices):
    rng = random.Random(num_slices)
    p1 = "".join(rng.choice("01") for _ in range(12))
    p2 = "".join(rng.choice("01") for _ in range(12))
    c1, c2 = ga.crossover(p1, p2, num_slices, rng)
    for i in range(12):
        assert {c1[i], c2[i]} == {p1[i], p2[i]}
    if num_slices == 1:
        assert (c1, c2) == (p1, p2)


def test_crossover_checks_input():
    with pytest.raises(ValueError):
        ga.crossover("0101", "010", 2)
    with pytest.raises(ValueError):
        ga.crossover("0101", "0101", 5)
    with pytest.raises(ValueError):
        ga.crossover("0101", "0101", 0)
