"""evaluate_out_of_sample.py on hand-checked inputs. Run:  python -m pytest tests -q"""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import evaluate_out_of_sample as oos   # noqa: E402


def chromosome_file(tmp_path, name, universe, baskets):
    """Write a minimal chromosomes.py-style file and return its path."""
    chromosomes = [{"num_selected": len(b), "etfs": sorted(b),
                    "bits": "".join("1" if v in b else "0" for v in universe)} for b in baskets]
    path = tmp_path / name
    path.write_text(json.dumps({"canonical_order": universe, "chromosomes": chromosomes}))
    return path


# ---------------------------------------------------------------- mapping and union

def test_bit_i_maps_to_etf_i(tmp_path):
    path = chromosome_file(tmp_path, "a.json", ["A", "B", "C", "D"], [{"A", "C"}])
    data = oos.read_chromosome_file(path)
    assert data["chromosomes"][0]["bits"] == "1010"
    assert oos.mapping_example(data, positions=2) == "bit 0=1 -> A, bit 1=0 -> B"


def test_mapping_errors_are_caught():
    data = {"canonical_order": ["A", "B", "C"], "chromosomes": [{"num_selected": 1, "etfs": ["A"], "bits": "10"}]}
    with pytest.raises((AssertionError, ValueError)):
        oos.check_chromosome_mapping(data, "short bits")
    data["chromosomes"][0]["bits"] = "010"          # bit 1 = B, but the saved list says A
    with pytest.raises(AssertionError):
        oos.check_chromosome_mapping(data, "wrong ETF")


def test_union_counts_across_files_with_different_universes(tmp_path):
    first = chromosome_file(tmp_path, "a.json", ["A", "B", "C", "D"], [{"A", "C"}, {"A", "D"}])
    second = chromosome_file(tmp_path, "b.json", ["A", "C", "E"], [{"C", "E"}])   # shorter universe
    counts, num_chromosomes, universe = oos.count_selections([first, second])
    assert counts == {"A": 2, "C": 2, "D": 1, "E": 1}      # B is never selected
    assert num_chromosomes == 3
    assert universe == {"A", "B", "C", "D", "E"}


def test_freeze_refuses_a_changed_selection(tmp_path):
    path = tmp_path / "historical_selection.csv"
    selection = pd.DataFrame({"etf_id": ["A", "C"], "chromosomes_selecting": [2, 1]})
    oos.freeze_selection(selection, path)
    oos.freeze_selection(selection, path)             # same selection again: fine
    with pytest.raises(SystemExit):
        oos.freeze_selection(pd.DataFrame({"etf_id": ["A"], "chromosomes_selecting": [2]}), path)


# ---------------------------------------------------------------- data status and portfolios

DAYS = pd.to_datetime(["2022-12-30", "2023-01-03", "2023-01-04"])
WINDOW = pd.DataFrame({"FULL": [10.0, 15.0, 20.0],          # +100%
                       "ENDS": [10.0, 11.0, None],           # stops trading after +10%
                       "LATE": [None, 5.0, 6.0],             # first price after the cutoff
                       "EMPTY": [None, None, None]}, index=DAYS)


@pytest.mark.parametrize("etf, ticker, expected", [
    ("FULL", "FULL", "full"), ("ENDS", "ENDS", "partial_ended_early"), ("LATE", "LATE", "partial_started_late"),
    ("EMPTY", "EMPTY", "no_data"), ("GONE", "GONE", "no_data"), ("S000012345", None, "no_ticker")])
def test_data_status(etf, ticker, expected):
    assert oos.data_status(etf, ticker, WINDOW) == expected


def test_buy_and_hold_keeps_a_fund_that_stops_as_cash():
    value = oos.buy_and_hold_value(WINDOW, ["FULL", "ENDS"])
    # day 1: (1.5 + 1.1) / 2;  day 2: FULL doubled, ENDS held at its last value 1.1
    assert value.tolist() == pytest.approx([1.0, 1.3, 1.55])


def test_buy_and_hold_needs_a_price_at_the_cutoff():
    with pytest.raises(AssertionError):
        oos.buy_and_hold_value(WINDOW, ["FULL", "LATE"])
