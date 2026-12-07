import re

def split_into_chunks(
    text: str,
    chunk_size: int = 1800,
    overlap: int = 250
) -> list[str]:

    """
    Split text into smaller overlapping chunks.

    Prefer paragraph, sentence and word boundaries
    rather than cutting text at arbitrary positions.
    """

    if chunk_size <= 0:
        raise ValueError(
            "Chunk size must be greater than zero."
        )

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be at least zero and smaller than chunk size."
        )

    if not text or not text.strip():
        return []

    # Normalize unnecessary whitespace
    text = re.sub(r"[ \t]+", " ", text)

    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    ).strip()

    chunks = []

    start = 0
    text_length = len(text)

    while start < text_length:

        # Initial maximum chunk boundary
        end = min(
            start + chunk_size,
            text_length
        )

        # Try to find a natural boundary
        # within the last 40% of the chunk.
        if end < text_length:

            minimum_boundary = (
                start + int(chunk_size * 0.60)
            )

            separators = [
                "\n\n",
                "\n",
                ". ",
                "? ",
                "! ",
                "; ",
                " "
            ]

            for separator in separators:

                position = text.rfind(
                    separator,
                    minimum_boundary,
                    end
                )

                if position != -1:

                    end = position + len(separator)
                    break

        # Extract the current chunk
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        # Stop when we have reached the end
        if end >= text_length:
            break

        # Move backwards to preserve some overlap
        next_start = max(
            start + 1,
            end - overlap
        )

        # Avoid starting in the middle of a word
        while (
            next_start < end
            and not text[next_start].isspace()
        ):
            next_start += 1

        # Skip unnecessary whitespace
        while (
            next_start < end
            and text[next_start].isspace()
        ):
            next_start += 1

        # Guarantee forward progress
        if next_start <= start:
            next_start = end

        start = next_start

    return chunks