import re


_CITATION_GROUP = re.compile(r"\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]")


def extract_citations(answer: str, excerpt_count: int) -> tuple[list[int], list[int]]:
    """Return sorted, unique in-range and out-of-range citation numbers.

    Recognizes separate citations such as [1][2] and grouped citations such as [1, 2].
    Any bracketed number counts as a citation, so a year such as [2011] can
    trigger a false warning when it falls outside the excerpt range.
    """
    numbers = {
        int(number)
        for group in _CITATION_GROUP.findall(answer)
        for number in group.split(",")
    }
    valid = []
    invalid = []
    for number in sorted(numbers):
        if 1 <= number <= excerpt_count:
            valid.append(number)
        else:
            invalid.append(number)
    return valid, invalid
