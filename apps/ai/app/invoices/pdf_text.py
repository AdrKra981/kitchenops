from collections import Counter
from pathlib import Path
from typing import Literal

import pdfplumber


MIN_FONT_SIZE = 2.0
NEAR_WHITE_THRESHOLD = 0.95
DARK_BACKGROUND_THRESHOLD = 0.5


def _color_brightness(color: object) -> float | None:
    """Return approximate brightness in [0, 1], or None for unsupported colors."""
    if color is None:
        return 0.0  # An unspecified PDF fill defaults to black.

    if isinstance(color, (int, float)):
        components = (color,)
    elif isinstance(color, (tuple, list)):
        components = color
    else:
        return None

    if len(components) not in (1, 3, 4):
        return None
    if any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not 0 <= value <= 1
        for value in components
    ):
        return None

    if len(components) == 1:
        return float(components[0])
    if len(components) == 3:
        return sum(components) / 3

    cyan, magenta, yellow, black = components
    return sum((1 - component) * (1 - black) for component in (cyan, magenta, yellow)) / 3


def _color_reason(color: object) -> Literal["white", "unknown"] | None:
    """Classify white and unsupported colors; None means a known non-white fill."""
    brightness = _color_brightness(color)
    if brightness is None:
        return "unknown"
    return "white" if brightness >= NEAR_WHITE_THRESHOLD else None


def _on_dark_background(char, page) -> bool:
    """Check for a filled dark rectangle fully containing the character.

    Background paths in page.curves are unsupported, so white text on them is
    rejected for review rather than assumed visible.
    """
    for rect in page.rects:
        if not rect.get("fill"):
            continue
        if not (
            rect["x0"] <= char["x0"] <= char["x1"] <= rect["x1"]
            and rect["top"] <= char["top"] <= char["bottom"] <= rect["bottom"]
        ):
            continue
        brightness = _color_brightness(rect.get("non_stroking_color"))
        if brightness is not None and brightness <= DARK_BACKGROUND_THRESHOLD:
            return True
    return False


def _hidden_reason(char, page) -> str | None:
    """Return the first reason for rejecting a character, or None if it is visible."""
    if char["size"] < MIN_FONT_SIZE:
        return "tiny font"
    color_reason = _color_reason(char.get("non_stroking_color"))
    if color_reason == "white" and not _on_dark_background(char, page):
        return "white text"
    if color_reason == "unknown":
        return "unknown color"

    left, top, right, bottom = page.bbox
    if not (
        left <= char["x0"] <= char["x1"] <= right
        and top <= char["top"] <= char["bottom"] <= bottom
    ):
        return "off page"

    return None


def extract_visible_text(path: Path | str) -> tuple[str, list[str]]:
    """Extract visible text and aggregate rejection warnings by page and reason.

    This heuristic does not detect text covered by rectangles or text in background
    images; it reduces risk but does not eliminate it. Dark background paths in
    page.curves are unsupported, so white text on them is rejected for review.
    """
    texts: list[str] = []
    warnings: list[str] = []

    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            dropped: Counter[str] = Counter()

            def keep_object(obj) -> bool:
                if obj["object_type"] != "char":
                    return True
                reason = _hidden_reason(obj, page)
                if reason is None:
                    return True
                dropped[reason] += 1
                return False

            filtered_page = page.filter(keep_object)
            # Extract here: keep_object closes over this iteration's page and dropped.
            texts.append(filtered_page.extract_text() or "")
            warnings.extend(
                f"page {page_number}: {count} chars dropped ({reason})"
                for reason, count in dropped.items()
            )

    text = "\n\n".join(texts)
    if not text.strip():
        warnings.append("no text layer (scanned PDF?)")
    return text, warnings
