import random
import math
import pandas as pd
import numpy as np

def mutate(bit_string: str, num_flips: int) -> str:
    """Randomly flips `num_flips` distinct bits in a binary chromosome string."""
    length = len(bit_string)
    if num_flips < 0 or num_flips > length:
        raise ValueError(f"num_flips must be between 0 and chromosome length ({length}).")

    if num_flips == 0:
        return bit_string

    bits = list(bit_string)
    flip_indices = random.sample(range(length), num_flips)

    for idx in flip_indices:
        bits[idx] = '0' if bits[idx] == '1' else '1'

    return "".join(bits)


def crossover(parent1: str, parent2: str, num_slices: int) -> tuple[str, str]:
    """Generates two offspring by slicing parent chromosomes into `num_slices` segments and alternating them."""
    if len(parent1) != len(parent2):
        raise ValueError("Parent chromosomes must be of equal length.")

    length = len(parent1)
    if num_slices < 1 or num_slices >= length:
        raise ValueError(f"num_slices must be between 1 and {length - 1}.")

    split_points = sorted(random.sample(range(1, length), num_slices))
    boundaries = [0] + split_points + [length]

    child1_parts = []
    child2_parts = []

    for i in range(len(boundaries) - 1):
        start, end = boundaries[i], boundaries[i + 1]
        p1_seg = parent1[start:end]
        p2_seg = parent2[start:end]

        if i % 2 == 0:
            child1_parts.append(p1_seg)
            child2_parts.append(p2_seg)
        else:
            child1_parts.append(p2_seg)
            child2_parts.append(p1_seg)

    return "".join(child1_parts), "".join(child2_parts)


def fitness(
    bit_string: str,
    etf_universe: list[str],
    start_date: str,
    end_date: str,
    prices_df: pd.DataFrame
) -> float:
    """Calculates portfolio fitness (annualized Sharpe ratio) for selected ETFs within a date window.
    
    Returns 0.0 if no ETFs are selected or if price data is insufficient.
    """
    if len(bit_string) != len(etf_universe):
        raise ValueError("Chromosome length does not match etf_universe length.")

    # 1. Identify selected ETFs
    selected_etfs = [etf for bit, etf in zip(bit_string, etf_universe) if bit == '1']

    if not selected_etfs:
        return 0.0

    # 2. Filter available price columns and date range
    available_etfs = [etf for etf in selected_etfs if etf in prices_df.columns]
    if not available_etfs:
        return 0.0

    sub_prices = prices_df.loc[start_date:end_date, available_etfs].dropna(how='all')
    if len(sub_prices) < 2:
        return 0.0

    # 3. Compute equal-weighted portfolio daily returns
    daily_returns = sub_prices.pct_change().dropna(how='all')
    portfolio_daily_return = daily_returns.mean(axis=1)

    mean_ret = portfolio_daily_return.mean()
    std_ret = portfolio_daily_return.std()

    if pd.isna(std_ret) or std_ret == 0:
        return 0.0

    # 4. Annualized Sharpe Ratio (0% risk-free rate)
    annualized_sharpe = (mean_ret / std_ret) * math.sqrt(252)

    return max(0.0, float(annualized_sharpe))