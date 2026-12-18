import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n{2,}")


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """Split text into chunks of about `chunk_size` characters on sentence boundaries,
    carrying roughly `overlap` characters of trailing sentences into the next chunk."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s and s.strip()]

    # Hard-split any single sentence that is longer than a chunk.
    pieces: list[str] = []
    for s in sentences:
        while len(s) > chunk_size:
            pieces.append(s[:chunk_size])
            s = s[chunk_size - overlap:]
        pieces.append(s)

    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for piece in pieces:
        if current and length + len(piece) + 1 > chunk_size:
            chunks.append(" ".join(current))
            # Keep trailing sentences up to `overlap` characters for context.
            tail: list[str] = []
            tail_len = 0
            for prev in reversed(current):
                if tail_len + len(prev) > overlap:
                    break
                tail.insert(0, prev)
                tail_len += len(prev) + 1
            current, length = tail, tail_len
        current.append(piece)
        length += len(piece) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks
