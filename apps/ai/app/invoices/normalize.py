def normalize_vat_number(vat: str | None) -> str:
    """Remove whitespace and uppercase VAT IDs; missing values become an empty string."""
    return "".join((vat or "").split()).upper()


def normalize_label(text: str) -> str:
    """Casefold a label and collapse whitespace, including wrapped lines."""
    return " ".join(text.casefold().split())
