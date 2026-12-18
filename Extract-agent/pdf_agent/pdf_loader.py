import hashlib
from dataclasses import dataclass


@dataclass
class Page:
    number: int  # 1-based; for a PDF the real page number, otherwise the position in the document
    text: str
    label: str = ""  # where it is in the file, such as "page 3", "slide 2" or "sheet 1, part 2"

    def __post_init__(self):
        self.label = self.label or f"page {self.number}"


def document_id(file_bytes: bytes) -> str:
    """Stable id derived from the file contents, so re-uploading the same file is idempotent."""
    return hashlib.sha256(file_bytes).hexdigest()[:16]
