import math
from typing import Optional

PLATFORM_WEIGHTS = {
    "clawhub":        0.25,
    "skills_sh":      0.25,
    "lobehub":        0.20,
    "skillsmp":       0.15,
    "agentskill":     0.10,
    "aiskill_market": 0.05,
}


def compute_normalized_score(raw_metric: Optional[float], max_metric: float) -> Optional[float]:
    """Map raw_metric to 0-100 using log10 scaling."""
    if raw_metric is None or max_metric <= 0:
        return None
    return min(100.0, math.log10(raw_metric + 1) / math.log10(max_metric + 1) * 100)


def compute_cross_platform_score(platform_scores: dict[str, Optional[float]]) -> Optional[float]:
    """Weighted average of per-platform normalized scores."""
    total_weight = 0.0
    weighted_sum = 0.0
    for platform, score in platform_scores.items():
        if score is None:
            continue
        weight = PLATFORM_WEIGHTS.get(platform, 0.0)
        weighted_sum += score * weight
        total_weight += weight
    if total_weight == 0:
        return None
    return weighted_sum / total_weight


def compute_rank_score(rank: int, total: int) -> float:
    """Fallback score when a platform provides no download/install stats.

    Uses log10 inverse scaling: rank 1 → 100, rank `total` → 0.
    This gives a spread similar to log10-normalised download counts, so
    rank-based scores can be compared alongside real metric-based scores
    without crowding the top of the chart.

    Examples (total=56171):
      rank 1    → 100.0
      rank 50   → 64.2
      rank 1000 → 36.8
      rank 56171→  0.0

    Meaningful only when the bulk fetch is sorted (e.g. sort=downloads).
    """
    if total <= 1:
        return 100.0
    if rank <= 0:
        rank = 1
    return max(0.0, 100.0 * (1.0 - math.log10(rank) / math.log10(total)))


def pick_raw_metric(downloads: Optional[int], installs: Optional[int], stars: Optional[int]) -> Optional[float]:
    """Choose the best available engagement signal as the raw metric."""
    for val in (downloads, installs, stars):
        if val is not None:
            return float(val)
    return None
