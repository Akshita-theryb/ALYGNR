# Change: read every document type, not only PDF

**Status:** done. The reader is `pdf_agent/document_reader.py`. The Streamlit app and `pipeline_walkthrough.ipynb`
(step 1) both use it. Image descriptions can be switched on in the app's sidebar or with `DESCRIBE_IMAGES` in `.env`.

This file covers **reading documents only**. Summaries, embeddings, Pinecone and the marketing foundation keep working
as they do now; they receive better text.

## What changes
| | Today | After the change |
|---|---|---|
| File types | PDF | PDF, Word, PowerPoint, Excel, images, HTML, CSV, Markdown, text |
| Tables | Read as loose lines of text | Kept as rows and columns |
| Scanned pages | Skipped | Read with OCR |
| Text inside pictures | Ignored | Read with OCR |
| PowerPoint charts and speaker notes | Not supported | Chart numbers and notes are read |
| Photos without text | Ignored | Ignored by default; can be described by a vision model |

```
Today:   PDF ──────► PyMuPDF ─────────────────────────────► pages ─► rest of the app

After:   any file ─► Docling ─► OCR for pictures ─► check ─► pages ─► rest of the app
                                                  for missed text
```

## How each type is read

| Input | One "page" is | Notes |
|---|---|---|
| PDF | a page | Keeps the real page number. |
| PowerPoint (`.pptx`) | a slide | Includes tables, chart numbers and speaker notes. |
| Word (`.docx`) | a part of about 6,000 characters | Word files do not store page numbers. |
| Excel (`.xlsx`) | a sheet | A large sheet is split, and each part repeats the table header. |
| Image (`.png`, `.jpg`, `.tiff`, `.bmp`, `.webp`) | the image | Read with OCR. |
| HTML, CSV, Markdown, text | a part of about 6,000 characters | |

## Libraries

| Library | Used for | New? |
|---|---|---|
| [Docling](https://docling-project.github.io/docling/) | Opens every format except plain text; finds headings, tables and pictures | Yes |
| RapidOCR | Reads text in pictures and scans | Yes, installed with Docling |
| PyMuPDF | Second check for text that Docling missed in PDFs | Already used |

All three run on this PC, so documents are not sent to an outside service for reading. Docling downloads its models the
first time it runs.

**Why a second check?** In testing, Docling left out a few lines, such as the title in an image. The check compares its
result with the PDF's own text, or with OCR for images and scans, and adds missing lines at the end of the page.

## Changes by file

| File | Change |
|---|---|
| `requirements.txt` | Add `docling`. |
| `pdf_agent/document_reader.py` | **New.** The reader from step 1 of the notebook: takes a file, returns its pages and a label for each, such as "slide 3". |
| `pdf_agent/pdf_loader.py` | Keep `Page` and `document_id`. Remove `extract_pages`, which the new reader replaces. |
| `pdf_agent/pipeline.py` | Use the new reader. Rename `ingest_pdf` to `ingest_document`. Store the page label with each vector. Reuse saved page text when a file is processed again, because reading is slower than before. |
| `pdf_agent/llm.py` | Prompts say "document" instead of "PDF". Add the optional image description. |
| `pdf_agent/config.py` | Add two settings: `DESCRIBE_IMAGES` (off by default) and `OLLAMA_VISION_MODEL`. |
| `pdf_agent/foundation.py` | Sources show the label ("slide 3") instead of "p. 3". Nothing else. |
| `app.py` | Accept the new file types. Show labels in summaries and sources. Show a clear message when a file cannot be read. |
| `.env.example`, `README.md` | Describe the new settings and file types. |

## Documents already in the app

- They stay as they are. Their summaries and vectors are not changed.
- To read an old PDF again with the new reader, delete it in the **Page summaries** tab and upload it again.

## Limits

- **Old Office files** (`.doc`, `.ppt`, `.xls`) must first be saved as `.docx`, `.pptx` or `.xlsx`.
- **Damaged or password-protected files** are not read. The app shows a message.
- **Reading is slower.** In the notebook, the 4-page UDS brochure took about 12 seconds. The first file takes longer
  while the models load.
- **Image descriptions are slow.** They took 55 to 87 seconds per image with `qwen3.8:27b` on this PC, so they are off by
  default. They are written by AI and marked as such in the text.
- **OCR makes mistakes.** Logos and icons in PDFs can add a few stray words.
- **Very short pages** (under 20 characters) are still skipped, as they are today.

## How it will be checked

1. Process one file of each type in the app. Compare the text with the original, including tables, pictures and notes.
2. Process the UDS brochure. The phone number and email on page 4 must be there.
3. Upload a damaged file and a `.doc` file. The app must show a message and keep working.
4. Open the documents already in the app. Their summaries and answers must still work.

So far the notebook has been tested with five small sample files in `inputs/`, the UDS brochure and a few problem files.
It has **not** yet been tested with real Word, PowerPoint or Excel files.

## Not part of this change

The notebook also corrects three problems in the marketing foundation step: correct entries being removed, claims such
as "Q1" being rejected, and made-up sources being accepted. Those are separate from reading documents and need their own
change in `pdf_agent/foundation.py`.
