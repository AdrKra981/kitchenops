from uuid import UUID

import pytest

from app.retrieval.fusion import reciprocal_rank_fusion


FIRST_ID = UUID(int=1)
SECOND_ID = UUID(int=2)
THIRD_ID = UUID(int=3)


def test_second_place_in_both_rankings_beats_first_place_in_one():
    result = reciprocal_rank_fusion([
        [FIRST_ID, SECOND_ID],
        [THIRD_ID, SECOND_ID],
    ])
    scores = dict(result)

    assert result[0][0] == SECOND_ID
    assert scores[FIRST_ID] == pytest.approx(1 / 61)
    assert scores[SECOND_ID] == pytest.approx(2 / 62)
    assert scores[SECOND_ID] > scores[FIRST_ID]


def test_empty_rankings_do_not_change_the_result():
    ranking = [FIRST_ID, SECOND_ID]

    assert reciprocal_rank_fusion([[], ranking, []]) == reciprocal_rank_fusion([ranking])
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[]]) == []


def test_first_place_uses_one_based_rank():
    result = reciprocal_rank_fusion([[FIRST_ID]])

    assert result == [(FIRST_ID, pytest.approx(1 / 61))]


def test_ties_are_stable_when_ranking_order_is_reversed():
    rankings = [[SECOND_ID], [FIRST_ID]]

    result = reciprocal_rank_fusion(rankings)

    assert result == reciprocal_rank_fusion(rankings[::-1])
    assert [chunk_id for chunk_id, _ in result] == [FIRST_ID, SECOND_ID]
    assert result[0][1] == result[1][1]


def test_duplicate_id_within_one_ranking_is_rejected():
    with pytest.raises(ValueError, match="Duplicate id"):
        reciprocal_rank_fusion([[FIRST_ID, SECOND_ID, FIRST_ID]])
