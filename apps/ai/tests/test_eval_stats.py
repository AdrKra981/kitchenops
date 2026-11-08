import pytest

from app.evals.stats import paired_difference, wilson_interval

def test_wilson_interval_47_of_50():
    assert wilson_interval(47, 50) == pytest.approx((0.84, 0.98), abs=0.01)

def test_wilson_interval_all_correct():
    assert wilson_interval(50, 50) == pytest.approx((0.93, 1.0), abs=0.01)


@pytest.mark.parametrize("k", [0, 30])
def test_wilson_interval_extreme_proportions_stay_in_unit_interval(k):
    lower, upper = wilson_interval(k, 30)

    assert 0.0 <= lower <= upper <= 1.0

def test_wilson_interval_empty_sample():
    with pytest.raises(ValueError):
        wilson_interval(0, 0)

def test_paired_difference():
    a = [False] * 5 + [True] * 2 + [True] * 93
    b = [True] * 5 + [False] * 2 + [True] * 93

    result = paired_difference(a, b)

    assert result["fixed"] == 5
    assert result["broken"] == 2
    assert result["mean_diff"] == pytest.approx(0.03)

    lower, upper = result["ci"]
    assert lower <= 0 <= upper

def test_paired_difference_different_lengths():
    with pytest.raises(ValueError):
        paired_difference([True, False], [True])

    
