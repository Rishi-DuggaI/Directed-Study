import pytest
import pandas as pd
from ga_operators import mutate, crossover, fitness

def test_mutate_length_and_flips():
    bit_string = "11110000"
    mutated = mutate(bit_string, 2)
    assert len(mutated) == len(bit_string)
    diffs = sum(1 for a, b in zip(bit_string, mutated) if a != b)
    assert diffs == 2

def test_crossover_length_preservation():
    p1, p2 = "11110000", "00001111"
    c1, c2 = crossover(p1, p2, 2)
    assert len(c1) == len(p1)
    assert len(c2) == len(p2)

def test_fitness_empty_portfolio():
    universe = ['A', 'B']
    df = pd.DataFrame({'A': [100, 102], 'B': [50, 51]}, index=pd.date_range('2019-01-01', periods=2))
    assert fitness('00', universe, '2019-01-01', '2019-01-02', df) == 0.0

def test_fitness_valid_calculation():
    universe = ['A', 'B']
    df = pd.DataFrame({'A': [100, 102, 105], 'B': [50, 51, 52]}, index=pd.date_range('2019-01-01', periods=3))
    score = fitness('11', universe, '2019-01-01', '2019-01-03', df)
    assert score > 0.0