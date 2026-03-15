"""Tests for trend scoring, lifecycle classification, and velocity."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from analysis.trend_scorer import score_trends, aggregate_raw_data_points, ScoreComponents
from analysis.lifecycle_classifier import classify, LifecycleStage, is_reportable, is_fading
from analysis.velocity_calculator import compute_velocity, compute_day_over_day
from analysis.trend_categorizer import categorize, TrendCategory
from analysis.gender_classifier import classify as classify_gender


class TestTrendScorer:
    def test_basic_scoring(self):
        stats = [{"keyword": "denim", "frequency": 10, "engagement": 200, "velocity": 0.5, "authority": 0.8}]
        scored = score_trends(stats)
        assert len(scored) == 1
        assert 0 <= scored[0].final_score <= 100

    def test_scores_sum_to_100_max(self):
        stats = [{"keyword": "silk", "frequency": 999, "engagement": 999999, "velocity": 1.0, "authority": 1.0}]
        scored = score_trends(stats)
        assert scored[0].final_score <= 105  # allow novelty bonus

    def test_empty_input(self):
        assert score_trends([]) == []

    def test_ranking_order(self):
        stats = [
            {"keyword": "a", "frequency": 100, "engagement": 1000, "velocity": 0.8, "authority": 0.9},
            {"keyword": "b", "frequency": 1,   "engagement": 10,   "velocity": 0.0, "authority": 0.3},
        ]
        scored = score_trends(stats)
        assert scored[0].keyword == "a"
        assert scored[0].final_score > scored[1].final_score

    def test_sub_scores_present(self):
        stats = [{"keyword": "linen", "frequency": 5, "engagement": 50, "velocity": 0.2, "authority": 0.7}]
        scored = score_trends(stats)
        sub = scored[0].sub_scores
        assert "frequency" in sub
        assert "engagement" in sub
        assert "velocity" in sub
        assert "authority" in sub

    def test_aggregate_raw_data(self):
        raw = [
            {"raw_keyword": "denim", "engagement_value": 100, "source_authority": 0.9, "source_name": "vogue", "context_text": ""},
            {"raw_keyword": "denim", "engagement_value": 50,  "source_authority": 0.6, "source_name": "asos",  "context_text": ""},
            {"raw_keyword": "linen", "engagement_value": 80,  "source_authority": 0.8, "source_name": "elle",  "context_text": ""},
        ]
        stats = aggregate_raw_data_points(raw)
        assert len(stats) == 2
        denim = next(s for s in stats if s["keyword"] == "denim")
        assert denim["frequency"] == 2
        assert denim["engagement"] == 150


class TestLifecycleClassifier:
    def test_peak(self):         assert classify(80, 0.1)  == LifecycleStage.PEAK
    def test_rising(self):       assert classify(50, 0.2)  == LifecycleStage.RISING
    def test_emerging(self):     assert classify(20, 0.5)  == LifecycleStage.EMERGING
    def test_declining(self):    assert classify(70, -0.2) == LifecycleStage.DECLINING
    def test_stable(self):       assert classify(20, 0.05) == LifecycleStage.STABLE
    def test_declining_beats_peak(self): assert classify(90, -0.5) == LifecycleStage.DECLINING

    def test_is_reportable(self):
        assert is_reportable(LifecycleStage.PEAK)
        assert is_reportable(LifecycleStage.RISING)
        assert is_reportable(LifecycleStage.EMERGING)
        assert not is_reportable(LifecycleStage.DECLINING)

    def test_is_fading(self):
        assert is_fading(LifecycleStage.DECLINING)
        assert not is_fading(LifecycleStage.PEAK)


class TestVelocityCalculator:
    def test_rising(self):
        v = compute_velocity(80, [40, 45, 50, 55, 60, 65, 70])
        assert v > 0

    def test_falling(self):
        v = compute_velocity(20, [80, 75, 70, 65, 60, 55, 50])
        assert v < 0

    def test_no_history(self):
        assert compute_velocity(50, []) == 0.0

    def test_capped_at_1(self):
        v = compute_velocity(1000, [1, 1, 1, 1, 1, 1, 1])
        assert v == 1.0

    def test_day_over_day(self):
        assert compute_day_over_day(110, 100) == pytest.approx(0.1, abs=0.01)
        assert compute_day_over_day(90,  100) == pytest.approx(-0.1, abs=0.01)
        assert compute_day_over_day(50,  0)   == 1.0


class TestTrendCategorizer:
    def test_colors(self):       assert categorize("beige")       == TrendCategory.COLORS
    def test_fabrics(self):      assert categorize("cashmere")    == TrendCategory.FABRICS
    def test_silhouettes(self):  assert categorize("oversized")   == TrendCategory.SILHOUETTES
    def test_patterns(self):     assert categorize("floral")      == TrendCategory.PATTERNS
    def test_aesthetics(self):   assert categorize("quiet luxury")== TrendCategory.AESTHETICS
    def test_brands(self):       assert categorize("zara")        == TrendCategory.BRANDS
    def test_accessories(self):  assert categorize("tote")        == TrendCategory.ACCESSORIES
    def test_unknown(self):      assert categorize("xyz123")      == TrendCategory.UNCATEGORIZED


class TestGenderClassifier:
    def test_womenswear_keyword(self): assert classify_gender("dress", ["vogue"]) == "womenswear"
    def test_menswear_source(self):    assert classify_gender("suit", ["gq"])     == "menswear"
    def test_unisex_default(self):     assert classify_gender("denim", ["google_trends"]) == "unisex"
