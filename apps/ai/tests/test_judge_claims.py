"""Splitting chat answers into claims for the faithfulness judge; no model calls."""
import json
from pathlib import Path

import pytest

from app.evals import judge
from app.evals.judge import Claim, citation_numbers, split_claims

ANSWERS = {item["id"]: item for item in json.loads(
    (Path(__file__).resolve().parents[1] / "app" / "evals" / "data" / "answers.json").read_text(encoding="utf-8")
)}


def test_citation_after_the_full_stop_belongs_to_the_previous_sentence():
    claims = split_claims(ANSWERS["1169-allergens-served"]["answer"])

    assert [claim.citations for claim in claims] == [(2,), (2,), (1,)]
    assert claims[0].text.endswith("non-prepacked foods. [2]")
    assert claims[1].text.startswith("This is because")


def test_inline_citation_stays_in_claim_text():
    sentence = "Excerpt [1] mentions X [1]."
    assert split_claims(sentence) == [Claim(sentence, (1,))]


def test_uncited_sentences_are_kept_as_claims():
    claims = split_claims(ANSWERS["178-traceability"]["answer"])

    assert [claim.citations for claim in claims] == [(), (1, 2, 4), ()]


@pytest.mark.parametrize("answer, expected", [
    ("Under Art. 5 operators must act [1].", [Claim("Under Art. 5 operators must act [1].", (1,))]),
    ("For example, e.g. sauces need labels [2].", [Claim("For example, e.g. sauces need labels [2].", (2,))]),
    ("The minimum is 1.2 mm [1].", [Claim("The minimum is 1.2 mm [1].", (1,))]),
    ("Both apply [1][3][1].", [Claim("Both apply [1][3][1].", (1, 3))]),
    ("Both apply [1, 3].", [Claim("Both apply [1, 3].", (1, 3))]),
    ("A holds.[2] B holds [1].", [Claim("A holds. [2]", (2,)), Claim("B holds [1].", (1,))]),
])
def test_split_claims_handles_abbreviations_numbers_and_citation_forms(answer, expected):
    assert split_claims(answer) == expected


@pytest.mark.parametrize("answer", ["", "   ", "[1]", ". [2]"])
def test_answers_without_text_have_no_claims(answer):
    assert split_claims(answer) == []


def test_citation_numbers_keep_first_occurrence_order():
    assert citation_numbers("x [3] y [1][3] z [2, 1]") == (3, 1, 2)


CHUNKS = [{"number": 1, "title": "t", "content": "one"}, {"number": 2, "title": "t", "content": "two"}]


@pytest.mark.parametrize("answer", ["Claim [3].", "Claim [0].", ""])
def test_out_of_range_citation_or_empty_answer_fails_without_calling_the_model(monkeypatch, answer):
    monkeypatch.setattr(judge, "judge_claim", lambda *args: pytest.fail("model must not be called"))

    assert judge.judge_answer(CHUNKS, answer, "Question?")["verdict"] == "fail"


def test_each_claim_sees_only_its_cited_excerpts_and_one_fail_fails_the_answer(monkeypatch):
    seen = []

    def fake_judge_claim(claim, evidence, question):
        seen.append((claim.text, [chunk["number"] for chunk in evidence]))
        return {"verdict": "fail" if claim.citations == (2,) else "pass", "reasoning": "r"}

    monkeypatch.setattr(judge, "judge_claim", fake_judge_claim)

    result = judge.judge_answer(CHUNKS, "A holds [1]. B holds [2]. C has no citation.", "Question?")

    assert seen == [("A holds [1].", [1]), ("B holds [2].", [2]), ("C has no citation.", [1, 2])]
    assert result["verdict"] == "fail"
