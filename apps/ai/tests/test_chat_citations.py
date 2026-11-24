import pytest

from app.chat.citations import extract_citations


@pytest.mark.parametrize(
    ("answer", "excerpt_count", "expected"),
    [
        ("Wheat [1] and rye [2].", 2, ([1, 2], [])),
        ("See [1] and [7].", 5, ([1], [7])),
        ("No citations here.", 2, ([], [])),
        ("[1] … [1]", 2, ([1], [])),
        ("[1, 2]", 2, ([1, 2], [])),
        ("[ 1 , 3 ]", 2, ([1], [3])),
        ("[0]", 2, ([], [0])),
    ],
)
def test_extract_citations(answer, excerpt_count, expected):
    assert extract_citations(answer, excerpt_count) == expected
