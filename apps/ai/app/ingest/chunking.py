def chunk_text(text: str, max_chars: int = 1500) -> list[str]:
    """Pack paragraphs with last-paragraph overlap when it fits the character limit."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    chunks: list[str] = []
    current: list[str] = []
    current_length = 0

    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        for start in range(0, len(paragraph), max_chars):
            part = paragraph[start : start + max_chars]
            if current and current_length + 2 + len(part) > max_chars:
                chunks.append("\n\n".join(current))
                overlap = current[-1]
                if len(overlap) + 2 + len(part) <= max_chars:
                    current = [overlap]
                    current_length = len(overlap)
                else:
                    current = []
                    current_length = 0

            if current:
                current_length += 2
            current.append(part)
            current_length += len(part)

    if current:
        chunks.append("\n\n".join(current))
    return chunks
