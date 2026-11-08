from math import sqrt
from statistics import stdev
from typing import TypedDict


def wilson_interval(
    k: int, n: int, z: float = 1.96
) -> tuple[float, float]:
    if n <= 0:
        raise ValueError("n must be greater than 0")
    if not 0 <= k <= n:
        raise ValueError("k must satisfy 0 <= k <= n")
    if z < 0:
        raise ValueError("z must be non-negative")

    p = k / n
    z2 = z**2
    denominator = 1 + z2 / n

    center = (p + z2 / (2 * n)) / denominator
    half = z * sqrt(p * (1 - p) / n + z2 / (4 * n**2)) / denominator

    return max(0.0, center - half), min(1.0, center + half)

class PairedDifference(TypedDict):
    fixed: int
    broken: int
    mean_diff: float
    ci: tuple[float, float]

def paired_difference(
    a: list[bool], b: list[bool], z: float = 1.96
) -> PairedDifference:
    """Paired comparison of B vs A on the same questions: mean_diff is B minus A.

    fixed counts A=False, B=True; broken counts A=True, B=False.

    Note: if all differences are equal (e.g. A and B identical on every question),
    stdev is 0 and the interval collapses to a single point - overconfident for small n.
    """
    if len(a) != len(b):
        raise ValueError("a and b must have the same length")
    if len(a) < 2:
        raise ValueError("At least 2 pairs of results are required")
    if z < 0:
        raise ValueError("z must be non-negative")

    n = len(a)
    d = [int(bi) - int(ai) for ai, bi in zip(a, b)]

    mean_diff = sum(d) / n
    half = z * stdev(d) / sqrt(n)

    return PairedDifference(
        fixed=d.count(1),
        broken=d.count(-1),
        mean_diff=mean_diff,
        ci=(mean_diff - half, mean_diff + half)
    )
    
