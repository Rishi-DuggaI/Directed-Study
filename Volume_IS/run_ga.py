import json
import random
import numpy as np
import pandas as pd
from ga_operators import crossover, mutate

# --------------------------------------------------------------------------
# Multi-Window Date Windows
# --------------------------------------------------------------------------
WINDOWS = [
    ("2019-01-01", "2022-12-31"),
    ("2020-01-01", "2023-12-31"),
    ("2021-01-01", "2024-12-31")
]

def compute_multi_window_fitness(bit_string: str, etf_universe: list[str], prices_df: pd.DataFrame) -> float:
    """
    Task 2: Computes fitness by evaluating and accumulating portfolio returns
    across three rolling 3-year windows: (2019-2022), (2020-2023), and (2021-2024).
    """
    if bit_string.count('1') == 0:
        return -999.0
    
    selected_etfs = [ticker for bit, ticker in zip(bit_string, etf_universe) if bit == '1']
    valid_etfs = [t for t in selected_etfs if t in prices_df.columns]
    
    if not valid_etfs:
        return -999.0

    accumulated_return = 0.0
    valid_windows_count = 0

    for start_date, end_date in WINDOWS:
        # Filter price data present within the requested window
        period_prices = prices_df.loc[start_date:end_date, valid_etfs].dropna(axis=1, how='all')
        if period_prices.empty or len(period_prices) < 2:
            continue
        
        daily_returns = period_prices.pct_change().dropna()
        if daily_returns.empty:
            continue
            
        portfolio_daily_returns = daily_returns.mean(axis=1)
        cumulative_growth = (1 + portfolio_daily_returns).prod() - 1.0
        
        accumulated_return += cumulative_growth
        valid_windows_count += 1

    return float(accumulated_return) if valid_windows_count > 0 else -999.0


def generate_probabilistic_population(pop_size: int, chrom_len: int, p: float = 0.05) -> list[str]:
    """
    Task 1: Generates an initial population by iterating over each gene and setting
    it to 1 with probability p and 0 with probability (1 - p).
    """
    population = []
    for _ in range(pop_size):
        bits = ["1" if random.random() < 0.05 else "0" for _ in range(chrom_len)]
        population.append("".join(bits))
    return population


def tournament_selection(population: list[str], fitnesses: list[float], k: int = 3) -> str:
    """Selects a parent using k-way tournament selection based on fitness."""
    selected_indices = random.sample(range(len(population)), k)
    best_idx = max(selected_indices, key=lambda idx: fitnesses[idx])
    return population[best_idx]


def run_classical_ga(
    P: int = 100,             # Population size
    Pc: float = 0.8,            # Crossover probability
    Pm: float = 0.2,            # Mutation probability
    Gmax: int = 1000,           # Maximum number of generations
    p_prob: float = 0.05,        # Probability of setting gene to 1
    init_mode: str = "random"   # "random" or "independent_set"
) -> tuple[str, float]:
    """
    Task 3: Full implementation of Algorithm 1 (Lines 1 to 12).
    """
    with open("chromosomes/aum/overlap_t0p3_k2_seed42.json") as f:
        data = json.load(f)
    universe = data["canonical_order"]
    ind_chrom = data.get("chromosome", "1" * len(universe))
    prices_df = pd.read_csv("data/etf_prices_all.csv", index_col=0, parse_dates=True)
    chrom_len = len(universe)

    # Line 1: Generate initial population P(0) of size P
    # if init_mode == "random":
    population = generate_probabilistic_population(P, chrom_len, p=p_prob)
    # else: # Independent set mode
        # population = [ind_chrom] + [mutate(ind_chrom, num_flips=2) for _ in range(P - 1)]

    # for i in population:
    #     print(i)

    # Line 2: Evaluate fitness for each chromosome in P(0)
    fitnesses = [compute_multi_window_fitness(chrom, universe, prices_df) for chrom in population]

    # Line 3: t <- 0
    t = 0
    best_fitness = max(fitnesses)
    best_chromosome = population[np.argmax(fitnesses)]

    print(f"\n==================================================")
    print(f" GA RUN | Mode: {init_mode.upper()} | p={p_prob:.4f}")
    print(f"==================================================")
    print(f"Gen 0 | Best Accum. Return: {best_fitness * 100:.2f}% | Avg: {np.mean(fitnesses) * 100:.2f}%")

    # Line 4: While (t < Gmax) and (termination criterion not satisfied) do
    while t < Gmax:
        # Line 5: t <- t + 1
        t += 1
        offspring_population = []

        while len(offspring_population) < P:
            # Line 6: Select parent chromosomes from P(t-1) based on fitness
            parent1 = tournament_selection(population, fitnesses)
            parent2 = tournament_selection(population, fitnesses)

            # Line 7: Apply crossover with probability Pc to generate offspring
            if random.random() < Pc:
                child1, child2 = crossover(parent1, parent2, num_slices=2)
            else:
                child1, child2 = parent1, parent2

            # Line 8: Apply mutation with probability Pm to offspring
            if random.random() < Pm:
                child1 = mutate(child1, num_flips=2)
            if random.random() < Pm:
                child2 = mutate(child2, num_flips=2)

            offspring_population.extend([child1, child2])

        offspring_population = offspring_population[:P]

        # Line 9: Evaluate fitness of offspring
        offspring_fitnesses = [compute_multi_window_fitness(chrom, universe, prices_df) for chrom in offspring_population]

        # Line 10: Form new population P(t) using replacement strategy (Elitism Replacement)
        combined_pop = population + offspring_population
        combined_fits = fitnesses + offspring_fitnesses
        
        # Select top P performing chromosomes across parents + offspring
        top_indices = np.argsort(combined_fits)[::-1][:P]
        population = [combined_pop[i] for i in top_indices]
        fitnesses = [combined_fits[i] for i in top_indices]

        if fitnesses[0] > best_fitness:
            best_fitness = fitnesses[0]
            best_chromosome = population[0]

        print(best_chromosome)

        print(f"Gen {t:02d}/{Gmax} | Best Accum. Return: {best_fitness * 100:.2f}% | Top P Avg: {np.mean(fitnesses) * 100:.2f}%")

    # Line 11: end while
    
    print("\n--------------------------------------------------")
    print(f" FINAL RESULT ({init_mode.upper()})")
    print(f" Best Accumulated Return: {best_fitness * 100:.2f}%")
    print(f" Active ETFs Selected:    {best_chromosome.count('1')} / {chrom_len}")
    print("--------------------------------------------------")

    # Line 12: Return the best chromosome found during evolution
    return best_chromosome, best_fitness


def compare_initialization_methods():
    """Runs a direct comparison between Random Initialization and Independent Set Seeding."""
    with open("chromosomes/aum/overlap_t0p3_k2_seed42.json") as f:
        data = json.load(f)
    ind_chrom = data.get("chromosome", "")
    p_density = ind_chrom.count('1') / len(ind_chrom) if ind_chrom else 0.5

    print(f"Calculated Independent Set Bit Density (p): {p_density:.4f}")

    # Experiment A: Pure Random (p = 0.5)
    best_chrom_rand50, fit_rand50 = run_classical_ga(init_mode="random", p_prob=0.05)

    # Experiment B: Density-Matched Random (p = p_density)
    best_chrom_rand_dense, fit_rand_dense = run_classical_ga(init_mode="random", p_prob=p_density)

    # Experiment C: Independent Set Initial Population
    best_chrom_ind, fit_ind = run_classical_ga(init_mode="independent_set")

    print("\n==================================================")
    print("           EXPERIMENTAL COMPARISON SUMMARY        ")
    print("==================================================")
    print(f"1. Random Population (p=0.50):        {fit_rand50 * 100:.2f}% Accumulated Return")
    print(f"2. Random Population (p={p_density:.2f}):        {fit_rand_dense * 100:.2f}% Accumulated Return")
    print(f"3. Independent Set Seeding:          {fit_ind * 100:.2f}% Accumulated Return")
    print("==================================================")


if __name__ == "__main__":
    compare_initialization_methods()
