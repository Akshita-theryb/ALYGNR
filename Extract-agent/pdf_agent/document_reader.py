"""Read any supported file into pages: PDF, Word, PowerPoint, Excel, images, HTML, CSV, Markdown and text.

Docling opens the file and returns headings, text, tables and pictures in reading order. Text inside pictures and
scanned pages is read with OCR: RapidOCR on this PC by default, or a vision model on another Ollama server when an
`ocr` engine is passed (setting OCR_ON_SERVER). For PDFs and images, a second check (PyMuPDF text, or OCR) adds lines
that Docling left out, such as a title inside an image. Docling downloads its models on first use.

| Input                       | One "page" is                     |
|-----------------------------|-----------------------------------|
| PDF                         | a page (keeps its real number)    |
| PowerPoint (.pptx)          | a slide (tables, charts, notes)   |
| Excel (.xlsx)               | a sheet                           |
| Image                       | the image                         |
| Word, HTML, CSV, Markdown, text | a part of about 6,000 characters |

A long slide, sheet or image is split into parts; each piece of a split table repeats the table header.
"""

import io
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
import pymupdf
from PIL import Image

from .pdf_loader import Page

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

IMAGES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
UNITS = {".pdf": "page", ".pptx": "slide", ".xlsx": "sheet", ".docx": "part", ".html": "part", ".htm": "part",
         ".csv": "part", ".md": "part", ".txt": "part", **dict.fromkeys(IMAGES, "image")}
OLD_FORMATS = {".doc": ".docx", ".ppt": ".pptx", ".xls": ".xlsx"}
SUPPORTED_TYPES = sorted(suffix.lstrip(".") for suffix in UNITS)  # for file pickers
PART_CHARS = 6000
MIN_DESCRIBE_PIXELS = 200  # smaller pictures (icons, logos) are never sent to the vision model

# Images sent to an OCR server: small ones are enlarged so the model can read them, large ones are capped.
MIN_SERVER_OCR_PIXELS = 32  # pictures smaller than this on either side are icons; not sent to the server
ENLARGE_BELOW_LONG_SIDE = 1600
ENLARGE_TARGET_LONG_SIDE = 2000
MAX_LONG_SIDE = 4000
MAX_IMAGE_BYTES = 15 * 1024 * 1024

# Called with a PNG image; returns a description of it. Used for pictures that contain no text.
Describer = Callable[[bytes], str]
# Called with a PNG or JPEG image; returns its lines of text. When given, it replaces RapidOCR on this PC.
OcrEngine = Callable[[bytes], list[str]]


def unit_of(file_name: str) -> str:
    """What one page of this file is called: page, slide, sheet, image or part."""
    return UNITS.get(Path(file_name).suffix.lower(), "page")


# ---------- heavy objects, created once on first use ----------

def _quiet_model_loading() -> None:
    """Hide the "Loading weights: 100%" bars that transformers prints each time Docling loads a model."""
    try:
        from transformers.utils import logging as transformers_logging
    except ImportError:
        return
    transformers_logging.disable_progress_bar()


@lru_cache(maxsize=2)
def _converter(local_ocr: bool = True):
    """Docling converter. With `local_ocr` off, Docling does no OCR: the OCR server reads the pictures instead."""
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

    _quiet_model_loading()
    options = PdfPipelineOptions(do_ocr=local_ocr, do_table_structure=True, generate_picture_images=True,
                                 images_scale=2.0, ocr_options=RapidOcrOptions())
    # RapidOCR warns about every icon that has no text in it.
    for name in ("RapidOCR", "docling.models.stages.ocr.rapid_ocr_model"):
        logging.getLogger(name).addFilter(lambda record: record.levelno >= logging.ERROR)
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                                             InputFormat.IMAGE: ImageFormatOption(pipeline_options=options)})


@lru_cache(maxsize=1)
def _ocr():
    from rapidocr import RapidOCR

    return RapidOCR()


class _ServerWithFallback:
    """OCR on the server; if the server fails or times out, RapidOCR on this PC.

    After one failure the server is not asked again for the rest of the document, so a busy or unreachable server
    costs one timeout per document, not one per picture.
    """

    def __init__(self, ocr: OcrEngine):
        self.ocr = ocr
        self.failure = ""  # why the server was given up, for the stats

    def __call__(self, image: Image.Image) -> list[str]:
        if not self.failure:
            if min(image.size) < MIN_SERVER_OCR_PIXELS:
                return []
            try:
                return self.ocr(_image_for_server(image))
            except ValueError as e:
                self.failure = str(e)
                logging.getLogger(__name__).warning("%s Using RapidOCR on this PC for the rest of this document.", e)
        return _local_ocr_lines(image)


def _local_ocr_lines(image: Image.Image) -> list[str]:
    return list(_ocr()(np.array(image.convert("RGB"))).txts or [])


def _ocr_lines(image: Image.Image, ocr: "_ServerWithFallback | None" = None) -> list[str]:
    """Lines of text in a picture: with RapidOCR on this PC, or with the OCR server when given."""
    return _local_ocr_lines(image) if ocr is None else ocr(image)


def _image_for_server(image: Image.Image) -> bytes:
    """The image as PNG for the OCR server: small images enlarged, large ones scaled down and kept under 15 MB."""
    image = image.convert("RGB")
    long_side = max(image.size)
    if long_side < ENLARGE_BELOW_LONG_SIDE:
        scale = ENLARGE_TARGET_LONG_SIDE / long_side
    elif long_side > MAX_LONG_SIDE:
        scale = MAX_LONG_SIDE / long_side
    else:
        scale = 1
    if scale != 1:
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    if buffer.tell() > MAX_IMAGE_BYTES:  # too big as PNG: JPEG is much smaller
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


# ---------- Docling items -> text ----------

def _chart_table(item) -> str:
    """The numbers behind a PowerPoint chart, as a Markdown table, or an empty string."""
    chart = item.meta.tabular_chart if getattr(item, "meta", None) else None
    if not chart:
        return ""
    grid = chart.chart_data.grid
    rows = ["| " + " | ".join(cell.text for cell in row) + " |" for row in grid]
    return "\n".join(["Chart data:", rows[0], "|---" * len(grid[0]) + "|", *rows[1:]])


def _picture_text(item, doc, has_ocr: bool, describe: Describer | None, ocr: OcrEngine | None) -> str:
    """Text for one picture. `has_ocr`: Docling has already read the text inside it."""
    chart = _chart_table(item)
    image = item.get_image(doc)
    if chart or image is None:
        return chart
    lines = [] if has_ocr else _ocr_lines(image, ocr)
    if describe and not lines and not item.children and min(image.size) >= MIN_DESCRIBE_PIXELS:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, "PNG")
        lines = [f"[AI description of an image: {describe(buffer.getvalue())}]"]
    return "\n".join(lines)


def _item_text(item, doc, has_ocr: bool, describe: Describer | None, ocr: OcrEngine | None) -> str:
    from docling_core.types.doc import (ContentLayer, ListItem, PictureItem, SectionHeaderItem, TableItem,
                                        TextItem, TitleItem)

    if isinstance(item, TableItem):
        return item.export_to_markdown(doc)
    if isinstance(item, PictureItem):
        return _picture_text(item, doc, has_ocr, describe, ocr)
    if not isinstance(item, TextItem):
        return ""
    if isinstance(item, (TitleItem, SectionHeaderItem)):
        return f"## {item.text}"
    if isinstance(item, ListItem):
        return f"- {item.text}"
    if item.content_layer == ContentLayer.NOTES:
        return f"Speaker notes: {item.text}"
    # OCR turns icons into stray letters; drop those when they come from inside a picture.
    in_picture = item.parent and item.parent.cref.startswith("#/pictures")
    return "" if in_picture and len(re.findall(r"\w", item.text)) < 3 else item.text


def _pieces_by_page(item) -> list[tuple[int, str]]:
    """For a plain paragraph that runs onto another page, its text cut at each page, else an empty list.

    Docling joins a paragraph that continues on the next page into one item, with one position (and character span)
    per page. Filed under its first page only, the rest of the paragraph would sit on the wrong page.
    """
    from docling_core.types.doc import ListItem, SectionHeaderItem, TextItem, TitleItem

    provs = getattr(item, "prov", None) or []
    if (not isinstance(item, TextItem) or isinstance(item, (TitleItem, SectionHeaderItem, ListItem))
            or len({p.page_no for p in provs}) < 2):
        return []
    pieces: list[tuple[int, str]] = []
    for prov in provs:
        start, end = prov.charspan
        if pieces and pieces[-1][0] == prov.page_no:
            pieces[-1] = (prov.page_no, pieces[-1][1] + " " + item.text[start:end])
        else:
            pieces.append((prov.page_no, item.text[start:end]))
    # Spans that do not cover the text would lose words: keep the item whole then.
    if len(" ".join(text for _, text in pieces)) < len(item.text.strip()):
        return []
    return pieces


# ---------- splitting into parts ----------

def _split_block(block: str, limit: int) -> list[str]:
    """Cut a block that is too long. Each piece of a table repeats the table's header."""
    if len(block) <= limit:
        return [block]
    lines = block.split("\n")
    if not block.startswith("|") or len(lines) < 3:
        return [block[i:i + limit] for i in range(0, len(block), limit)]
    header, pieces, size = lines[:2], [[]], 0
    for line in lines[2:]:
        if pieces[-1] and size + len(line) > limit:
            pieces.append([])
            size = 0
        pieces[-1].append(line)
        size += len(line) + 1
    return ["\n".join(header + piece) for piece in pieces]


def _split_parts(blocks: list[str], limit: int = PART_CHARS) -> list[str]:
    """Join blocks into parts of about `limit` characters."""
    parts: list[str] = []
    for block in (piece for b in blocks for piece in _split_block(b, limit)):
        if parts and len(parts[-1]) + len(block) <= limit:
            parts[-1] += "\n\n" + block
        else:
            parts.append(block)
    return parts


# ---------- second check for text Docling missed ----------

_LIST_MARKER = re.compile(r"^\s*(\(?[0-9a-zA-Z]{1,3}[.)]|[•▪●◦·\-–])\s+")


def _squash(text: str) -> str:
    """Letters and digits only, lower case, no spaces.

    The PDF text layer and Docling space words differently: "De moc ra tic" for "Democratic", "Dutch-" + "speaking"
    on the next line for "Dutchspeaking". Without spaces both read the same.
    """
    return "".join(re.findall(r"\w+", text.lower()))


def _missing_lines(source_lines: list[str], text: str) -> list[str]:
    have = _squash(text)
    # Docling drops list numbers ("1. What are ..." becomes "What are ..."), so they are not compared.
    return [line.strip() for line in source_lines
            if (needle := _squash(_LIST_MARKER.sub("", line))) and needle not in have]


def _recover_pdf(data: bytes, blocks: dict[int, list[str]], ocr: OcrEngine | None) -> int:
    recovered = 0
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for number, texts in blocks.items():
            if not 1 <= number <= len(pdf):
                continue
            page = pdf[number - 1]
            lines = page.get_text("text").splitlines()
            if not any(line.strip() for line in lines):  # scanned page
                lines = _ocr_lines(page.get_pixmap(dpi=150).pil_image(), ocr)
            extra = _missing_lines(lines, "\n".join(texts))
            recovered += len(extra)
            texts.append("\n".join(extra))
    return recovered


def _scanned_pages(data: bytes) -> set[int]:
    """Numbers of PDF pages without a text layer."""
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        return {i for i, page in enumerate(pdf, start=1) if not page.get_text("text").strip()}


def _recover_image(data: bytes, blocks: dict[int, list[str]], ocr: OcrEngine | None) -> int:
    with Image.open(io.BytesIO(data)) as image:
        lines = _ocr_lines(image, ocr)
    texts = blocks.setdefault(1, [])
    extra = _missing_lines(lines, "\n".join(texts))
    texts.append("\n".join(extra))
    return len(extra)


# ---------- entry point ----------

def read_document(data: bytes, file_name: str, describe: Describer | None = None,
                  ocr: OcrEngine | None = None) -> tuple[list[Page], dict]:
    """Read a file into pages, each with a label such as "slide 3" or "sheet 2, part 1".

    `describe`: optional; when given, photos and diagrams without text are described by it (slow).
    `ocr`: optional; when given (an OCR server), it does all OCR instead of RapidOCR on this PC.
    Returns (pages, stats). Raises ValueError with a readable message when the file cannot be read.
    """
    suffix = Path(file_name).suffix.lower()
    if suffix in OLD_FORMATS:
        raise ValueError(f"{file_name}: the old {suffix} format is not supported. "
                         f"Save it as {OLD_FORMATS[suffix]} first.")
    if suffix not in UNITS:
        raise ValueError(f"{file_name}: {suffix or 'files without an extension'} is not supported. "
                         f"Supported: {', '.join(SUPPORTED_TYPES)}.")

    stats = {"tables": 0, "pictures": 0, "lines recovered": 0}
    blocks: dict[int, list[str]] = {}  # page number -> texts in reading order
    ocr = _ServerWithFallback(ocr) if ocr is not None else None
    if suffix == ".txt":
        text = data.decode("utf-8-sig", errors="replace")
        blocks[1] = [b.strip() for b in text.split("\n\n")]
    elif ocr is not None and suffix in IMAGES:
        # One call to the OCR server reads the whole image; Docling would add nothing.
        try:
            with Image.open(io.BytesIO(data)) as image:
                blocks[1] = ["\n".join(_ocr_lines(image, ocr))]
        except OSError as e:
            raise ValueError(f"{file_name} could not be opened; it may be damaged ({e})") from e
    else:
        from docling.datamodel.base_models import DocumentStream
        from docling_core.types.doc import ContentLayer, PictureItem, TableItem

        try:
            doc = _converter(local_ocr=ocr is None).convert(
                DocumentStream(name=file_name, stream=io.BytesIO(data))).document
        except Exception as e:
            raise ValueError(f"{file_name} could not be opened; it may be damaged or password-protected "
                             f"({type(e).__name__}: {e})") from e
        # With local OCR, Docling has read the text in PDF and image pictures itself. With an OCR server it has
        # not, so pictures are sent to the server, except on scanned PDF pages: those are read whole below.
        has_ocr = ocr is None and (suffix == ".pdf" or suffix in IMAGES)
        scanned = _scanned_pages(data) if ocr is not None and suffix == ".pdf" else set()
        layers = {ContentLayer.BODY, ContentLayer.FURNITURE, ContentLayer.NOTES}  # text, headers/footers, notes
        blocks = {number: [] for number in doc.pages}
        for item, _ in doc.iterate_items(traverse_pictures=True, included_content_layers=layers):
            stats["tables"] += isinstance(item, TableItem)
            stats["pictures"] += isinstance(item, PictureItem)
            pieces = _pieces_by_page(item)
            if pieces:  # a paragraph that Docling joined across pages: each page gets its own piece
                for number, piece in pieces:
                    blocks.setdefault(number, []).append(piece.strip())
                continue
            number = item.prov[0].page_no if getattr(item, "prov", None) else max(blocks, default=1)
            text = _item_text(item, doc, has_ocr or number in scanned, describe, ocr)
            blocks.setdefault(number, []).append(text.strip())
        if suffix == ".pdf":
            stats["lines recovered"] = _recover_pdf(data, blocks, ocr)
        elif suffix in IMAGES:
            stats["lines recovered"] = _recover_image(data, blocks, ocr)

    unit = UNITS[suffix]
    pages: list[Page] = []
    for number, texts in sorted(blocks.items()):
        texts = [t for t in texts if t]
        # PDF pages keep their real number, so they are never split.
        parts = ["\n\n".join(texts)] if suffix == ".pdf" else _split_parts(texts) or [""]
        for n, part in enumerate(parts, start=1):
            page_number = number if suffix == ".pdf" else len(pages) + 1
            if unit == "part":
                label = f"part {page_number}"
            else:
                label = f"{unit} {number}" + (f", part {n}" if len(parts) > 1 else "")
            pages.append(Page(page_number, part, label))
    if ocr is not None and ocr.failure:
        stats["ocr server failed"] = ocr.failure
    return pages, stats
