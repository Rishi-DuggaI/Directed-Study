import json
import pytest
import pandas as pd
from ga_operators import mutate, crossover, fitness

@pytest.fixture
def ga_data():
    with open("chromosomes/aum/overlap_t0p3_k2_seed42.json") as f:
        data = json.load(f)
    prices_df = pd.read_csv("data/etf_prices_all.csv", index_col=0, parse_dates=True)
    return data["canonical_order"], prices_df

# --- MUTATION TESTS ---
def test_mutate_length_preservation():
    chrom = "1010101010"
    assert len(mutate(chrom, 2)) == len(chrom)

def test_mutate_bit_flips():
    chrom = "0000000000"
    mutated = mutate(chrom, 3)
    assert mutated.count('1') == 3

def test_mutate_zero_flips():
    chrom = "111000"
    assert mutate(chrom, 0) == chrom

# --- CROSSOVER TESTS ---
def test_crossover_length_preservation():
    p1, p2 = "11111111", "00000000"
    c1, c2 = crossover(p1, p2, num_slices=2)
    assert len(c1) == len(p1) and len(c2) == len(p2)

def test_crossover_recombination():
    p1, p2 = "11111111", "00000000"
    c1, c2 = crossover(p1, p2, num_slices=1)
    assert c1 != p1 and c2 != p2

# --- FITNESS TESTS (2019 Data Only) ---
def test_fitness_all_ones(ga_data):
    universe, prices_df = ga_data
    all_ones = "1" * len(universe)
    score = fitness(all_ones, universe, start_date="2019-07-01", end_date="2019-09-27", prices_df=prices_df)
    assert isinstance(score, float)

def test_fitness_all_zeros(ga_data):
    universe, prices_df = ga_data
    all_zeros = "0" * len(universe)
    score = fitness(all_zeros, universe, start_date="2019-07-01", end_date="2019-09-27", prices_df=prices_df)
    assert score == 0.0

def test_fitness_valid_range(ga_data):
    universe, prices_df = ga_data
    sample_chrom = "1" + "0" * (len(universe) - 1)
    score = fitness(sample_chrom, universe, start_date="2019-07-01", end_date="2019-09-27", prices_df=prices_df)
    assert not pd.isna(score)
