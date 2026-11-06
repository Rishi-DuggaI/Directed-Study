import pandas as pd
from ga_operators import crossover, mutate
from run_ga import compute_multi_window_fitness, WINDOWS
import random
import math

# Load mock or actual ETF universe data
prices_df = pd.read_csv("data/etf_prices_all.csv", index_col=0, parse_dates=True)
etf_names = list(prices_df.columns)
chrom_len = len(etf_names)

print("=" * 60)
print("          UNIT TESTING INDIVIDUAL GA OPERATORS          ")
print("=" * 60)

# ------------------------------------------------------------------------------
# TEST 1: FITNESS EVALUATION OPERATOR
# ------------------------------------------------------------------------------
print("\n[TEST 1] Testing Fitness Evaluation Operator...")
test_chromosome = "1" * (chrom_len // 2) + "0" * (chrom_len - (chrom_len // 2))

second_test = ""
for i in range(len(test_chromosome)):
    second_test+= str(random.randint(0,1))

test_chromosome = second_test

fitness_score = -math.inf
bestscore = fitness_score
bestchromosome = test_chromosome

p = 0.05
for i in range(1000):
    second_test = ""
    for i in range(len(test_chromosome)):
        if random.random() < p:
            second_test+= "1"
        else:
            second_test+= "0"
    test_chromosome = second_test

    fitness_score = compute_multi_window_fitness(test_chromosome, etf_names, prices_df)

    if fitness_score > bestscore:
        bestscore = fitness_score
        bestchromosome = test_chromosome

fitness_score = bestscore 
test_chromosome = bestchromosome

print(f"  - Input Chromosome Length: {len(test_chromosome)}")
print(f"  - Active Bit Count (1s):   {test_chromosome.count('1')}")
print(test_chromosome)
print(f"  - Calculated Fitness Score: {fitness_score * 100:.2f}% Accumulated Return")
assert isinstance(fitness_score, float), "Fitness evaluation failed to return a float!"
print("  --> STATUS: FITNESS OPERATOR PASSED\n")

# ------------------------------------------------------------------------------
# TEST 2: CROSSOVER OPERATOR
# ------------------------------------------------------------------------------
print("[TEST 2] Testing Crossover Operator (2-point swap)...")

p = 0.5
second_test = ""
for i in range(chrom_len):
    if random.random() < p:
        second_test+= "1"
    else:
        second_test+= "0"
test_chromosome = second_test

parent_a = second_test
parent_b = "0" * chrom_len

child_a, child_b = crossover(parent_a, parent_b, num_slices=2)

print(f"  - Parent A Bits: {parent_a[:10]}...")
print(parent_a)
print(f"  - Parent B Bits: {parent_b[:10]}...")
print(parent_b)
print(f"  - Child A Bits:  {child_a[:10]}... (Total 1s: {child_a.count('1')})")
print(child_a)
print(f"  - Child B Bits:  {child_b[:10]}... (Total 1s: {child_b.count('1')})")
print(child_b)
assert len(child_a) == chrom_len and len(child_b) == chrom_len, "Crossover output length mismatch!"
assert child_a != parent_a and child_a != parent_b, "Crossover failed to mix parent genes!"
print("  --> STATUS: CROSSOVER OPERATOR PASSED\n")

# ------------------------------------------------------------------------------
# TEST 3: MUTATION OPERATOR
# ------------------------------------------------------------------------------
print("[TEST 3] Testing Mutation Operator (Bit flipping)...")
original_chrom = "0" * chrom_len
num_flips = 5

mutated_chrom = mutate(original_chrom, num_flips=num_flips)

flipped_count = mutated_chrom.count('1')
print(f"  - Original Active Bits: {original_chrom.count('1')}")
print(f"  - Mutated Active Bits:  {flipped_count}")
assert flipped_count == num_flips, f"Expected {num_flips} flips, but got {flipped_count}!"
print("  --> STATUS: MUTATION OPERATOR PASSED\n")

print("=" * 60)
print("      ALL 3 GA OPERATORS PASSED INDIVIDUAL UNIT TESTS      ")
print("=" * 60)