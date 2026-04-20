"""Tests for metrics calculation."""

import math
import pytest
from pipeline.metrics import compute_normalized_score, compute_cross_platform_score, pick_raw_metric


class TestNormalizedScore:
    def test_zero_raw_gives_zero(self):
        assert compute_normalized_score(0, 1000) == 0.0

    def test_max_raw_gives_100(self):
        score = compute_normalized_score(1000, 1000)
        assert score == pytest.approx(100.0)

    def test_midpoint_is_between_0_and_100(self):
        score = compute_normalized_score(500, 1000)
        assert 0 < score < 100

    def test_log_scale(self):
        s1 = compute_normalized_score(10, 1000)
        s2 = compute_normalized_score(100, 1000)
        s3 = compute_normalized_score(1000, 1000)
        assert s1 < s2 < s3

    def test_none_raw_returns_none(self):
        assert compute_normalized_score(None, 1000) is None

    def test_zero_max_returns_none(self):
        assert compute_normalized_score(100, 0) is None

    def test_never_exceeds_100(self):
        score = compute_normalized_score(1_000_000, 100)
        assert score <= 100.0


class TestCrossPlatformScore:
    def test_single_platform(self):
        score = compute_cross_platform_score({"clawhub": 80.0})
        assert score == pytest.approx(80.0)

    def test_none_values_excluded(self):
        score = compute_cross_platform_score({"clawhub": 80.0, "skills_sh": None})
        # only clawhub contributes; total_weight = 0.25
        assert score == pytest.approx(80.0)

    def test_all_none_returns_none(self):
        assert compute_cross_platform_score({"clawhub": None, "skills_sh": None}) is None

    def test_weighted_average(self):
        # clawhub weight=0.25, skills_sh weight=0.25
        score = compute_cross_platform_score({"clawhub": 100.0, "skills_sh": 0.0})
        # (100*0.25 + 0*0.25) / 0.50 = 50
        assert score == pytest.approx(50.0)

    def test_empty_dict_returns_none(self):
        assert compute_cross_platform_score({}) is None


class TestPickRawMetric:
    def test_prefers_downloads(self):
        assert pick_raw_metric(500, 100, 50) == 500.0

    def test_falls_back_to_installs(self):
        assert pick_raw_metric(None, 100, 50) == 100.0

    def test_falls_back_to_stars(self):
        assert pick_raw_metric(None, None, 50) == 50.0

    def test_all_none_returns_none(self):
        assert pick_raw_metric(None, None, None) is None
