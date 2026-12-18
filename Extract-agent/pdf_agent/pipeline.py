"""Ingestion: any document -> page text (Docling) -> per-page summary (Ollama) -> chunks -> embeddings -> Pinecone,
and PostgreSQL (pgvector) too when it is switched on.

A "page" is a PDF page, a slide, a sheet, an image or a part of a longer text; see document_reader.py.
The page text and the summaries are cached on disk per document, so if processing a long file is
interrupted, re-running it resumes from the first page that has not been summarised yet.

Each stored page records the databases that hold its vectors ("stores"), and so does each document in the
registry. Pages stored before this existed are in Pinecone only. A page missing from a database that is switched
on now is added to it from its saved summary, without asking the LLM again.
"""

import json
import time
from importlib import metadata
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator

from .chunker import chunk_text
from .config import CACHE_DIR, REGISTRY_FILE, Settings
from .document_reader import IMAGES, read_document
from .foundation import (check_evidence, evidence_request, load_pages, remove_all_foundations, remove_foundation,
                         save_pages, save_read_info, stored_doc_ids)
from .llm import OllamaLLM, ServerOCR
from .pdf_loader import Page, document_id
from .vector_store import PINECONE, STORE_NAMES, VectorStores

MIN_PAGE_CHARS = 20  # pages with less text than this (blank / image-only) are skipped


@dataclass
class PageResult:
    page: int
    total: int
    summary: str
    chunks: int
    skipped: bool = False
    cached: bool = False
    label: str = ""
    evidences: list[dict] | None = None  # key points for the foundation; None when the model gave none


def _summarise(page: Page, total: int, llm: OllamaLLM) -> tuple[str, list[dict] | None]:
    """Summary of the page and up to 10 evidences for the foundation, in one LLM call.

    If the model's JSON is unusable, a plain summary is written instead and the evidences are None: the
    foundation then reads this page itself.
    """
    instructions, schema = evidence_request()
    try:
        data = llm.summarize_with_evidence(page.text, page.label, total, instructions, schema)
        summary = str(data["summary"]).strip()
        if summary:
            return summary, check_evidence(data["evidences"], page)
    except (ValueError, TypeError, KeyError):
        pass
    return llm.summarize_page(page.text, page.label, total), None


def load_evidence(doc_id: str) -> dict[int, list[dict]]:
    """Evidences saved with the summaries: page number -> evidences.

    Pages too short to summarise count as having none. Pages summarised before evidences existed are left
    out, so the foundation reads them itself.
    """
    return {int(number): entry.get("evidences", []) for number, entry in load_summaries(doc_id).items()
            if "evidences" in entry or entry.get("skipped")}


def read_pages(file_bytes: bytes, file_name: str, settings: Settings, llm: OllamaLLM) -> tuple[str, list[Page]]:
    """Return (document id, pages). Text read before is reused, because reading with OCR is slow.

    Raises ValueError with a readable message when the file cannot be read.
    """
    doc_id = document_id(file_bytes)
    pages = load_pages(doc_id)
    if pages is None:
        describe = llm.describe_image if settings.describe_images else None
        ocr = ServerOCR(settings) if settings.ocr_on_server else None  # None: RapidOCR on this PC
        start = time.time()
        pages, stats = read_document(file_bytes, file_name, describe, ocr)
        save_pages(doc_id, pages)
        save_read_info(doc_id, _read_info(file_name, settings, stats, time.time() - start))
    return doc_id, pages


def _read_info(file_name: str, settings: Settings, stats: dict, seconds: float) -> dict:
    """How a file was read, in words, for the extracted-text view."""
    suffix = Path(file_name).suffix.lower()
    if suffix == ".txt":
        reader = "Plain text (no library needed)"
    elif settings.ocr_on_server and suffix in IMAGES:
        reader = "Whole image read by the OCR server"
    else:
        reader = f"Docling {_version('docling')}" + (" + PyMuPDF second check" if suffix == ".pdf" else "")
    if settings.ocr_on_server:
        ocr = f"vision model {settings.ocr_server_model} on the OCR server"
        if stats.get("ocr server failed"):
            ocr += " (it failed; RapidOCR on this PC read the rest)"
    else:
        ocr = "RapidOCR on this PC"
    return {"file_name": file_name, "reader": reader, "ocr": ocr,
            "pictures_described": settings.describe_images, "seconds": round(seconds, 1),
            "stats": stats, "created": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}


def _version(package: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return ""



# ---------- local cache & document registry ----------

def _cache_path(doc_id: str):
    return CACHE_DIR / f"{doc_id}.json"


def load_summaries(doc_id: str) -> dict[str, dict]:
    path = _cache_path(doc_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save_summaries(doc_id: str, summaries: dict[str, dict]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(doc_id).write_text(json.dumps(summaries, indent=2, ensure_ascii=False), encoding="utf-8")


def load_registry() -> dict[str, dict]:
    if REGISTRY_FILE.exists():
        return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    return {}


def _save_registry(registry: dict[str, dict]) -> None:
    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def is_direct(info: dict) -> bool:
    """True for a document read only for the foundation: it has no summaries and nothing in Pinecone."""
    return info.get("flow") == "direct"


def _page_stores(entry: dict) -> set[str]:
    """The databases holding a stored page's vectors. Pages stored before PostgreSQL was added are in Pinecone."""
    return set(entry.get("stores", [PINECONE])) if entry.get("stored") and not entry.get("skipped") else set()


def stores_of(doc_id: str) -> set[str]:
    """The databases that may hold the document's vectors, which must be deleted with it."""
    info = load_registry().get(doc_id)
    if info:
        return set() if is_direct(info) else set(info.get("stores", [PINECONE]))
    found = set().union(*map(_page_stores, load_summaries(doc_id).values()))  # leftover files: ask its pages
    return found or ({PINECONE} if _cache_path(doc_id).exists() else set())


def missing_stores(doc_ids, store: VectorStores | None) -> list[str]:
    """Names of the databases holding vectors of these documents that are not connected now."""
    connected = set(store.names) if store else set()
    needed = set().union(*(stores_of(d) for d in doc_ids)) if doc_ids else set()
    return [STORE_NAMES[n] for n in STORE_NAMES if n in needed - connected]


def _not_connected(names: list[str]) -> ValueError:
    return ValueError(f"{' and '.join(names)} {'is' if len(names) == 1 else 'are'} not connected, so the vectors "
                      "stored there cannot be deleted. Fix the status in the sidebar first.")


def remove_document(doc_id: str, store: VectorStores | None) -> None:
    """Delete a document everywhere: its vectors in every database, summaries, evidences, page text, findings,
    the foundation results it is part of, and its entry in the list of documents."""
    if stores_of(doc_id):
        missing = missing_stores([doc_id], store)
        if missing:
            raise _not_connected(missing)
        store.delete_document(doc_id)  # first, so a failure here leaves everything else in place for a retry
    _cache_path(doc_id).unlink(missing_ok=True)
    remove_foundation(doc_id)
    registry = load_registry()
    registry.pop(doc_id, None)
    _save_registry(registry)


def leftover_doc_ids() -> list[str]:
    """Documents that are no longer in the list, but still have saved files, e.g. after an interrupted run."""
    on_disk = {path.stem for path in CACHE_DIR.glob("*.json")} | stored_doc_ids()
    return sorted(on_disk - set(load_registry()))


def remove_everything(store: VectorStores | None) -> None:
    """Delete every document: all vectors in this app's Pinecone namespace and PostgreSQL table, and all saved
    files."""
    missing = missing_stores([*load_registry(), *leftover_doc_ids()], store)
    if missing:
        raise _not_connected(missing)
    if store is not None:
        store.delete_all()
    for path in CACHE_DIR.glob("*.json"):
        path.unlink()
    remove_all_foundations()
    _save_registry({})


# ---------- ingestion ----------

def _vectors(doc_id: str, file_name: str, number: int, label: str, summary: str, settings: Settings,
             llm: OllamaLLM) -> list[dict]:
    """The summary's chunks with their embeddings and metadata, ready for any of the databases."""
    chunks = chunk_text(summary, settings.chunk_size, settings.chunk_overlap)
    embeddings = llm.embed(chunks)
    return [
        {
            "id": f"{doc_id}-p{number}-c{i}",
            "values": emb,
            "metadata": {
                "doc_id": doc_id,
                "file_name": file_name,
                "page": number,
                "label": label,
                "chunk_index": i,
                "total_chunks": len(chunks),
                "text": chunk,
            },
        }
        for i, (chunk, emb) in enumerate(zip(chunks, embeddings))
    ]


def _mark_stores(doc_id: str, names: list[str]) -> None:
    """Record in the registry that the document has vectors in these databases. Done before storing, so a
    deletion after an interrupted run still cleans every database."""
    registry = load_registry()
    info = registry[doc_id]
    known = set() if is_direct(info) else set(info.get("stores", [PINECONE]))
    info["stores"] = sorted(known | set(names))
    _save_registry(registry)


def _add_to_missing_stores(doc_id: str, file_name: str, key: str, entry: dict, summaries: dict, settings: Settings,
                           llm: OllamaLLM, store: VectorStores) -> int:
    """Store an already stored page in the databases that lack it, from its saved summary. Returns its chunks."""
    have = _page_stores(entry)
    missing = [n for n in store.names if n not in have]
    if entry.get("skipped") or not missing:
        return entry["chunks"]
    vectors = _vectors(doc_id, file_name, int(key), entry.get("label", f"page {key}"), entry["summary"], settings,
                       llm)
    store.upsert(vectors, only=missing)
    summaries[key] = {**entry, "chunks": len(vectors), "stores": sorted(have | set(missing))}
    _save_summaries(doc_id, summaries)
    return len(vectors)


def pages_missing_from(doc_id: str, store: VectorStores) -> int:
    """How many stored pages of the document lack vectors in one of the connected databases."""
    return sum(1 for entry in load_summaries(doc_id).values()
               if entry.get("stored") and not entry.get("skipped") and set(store.names) - _page_stores(entry))


def copy_to_stores(doc_id: str, settings: Settings, llm: OllamaLLM, store: VectorStores) -> Iterator[int]:
    """Add a processed document's pages to the connected databases that lack them, e.g. to PostgreSQL after
    switching it on. Uses the saved summaries: no upload and no LLM call, only embeddings. Yields after each page."""
    file_name = load_registry()[doc_id]["file_name"]
    summaries = load_summaries(doc_id)
    _mark_stores(doc_id, store.names)
    for key in sorted(summaries, key=int):
        if summaries[key].get("stored"):
            _add_to_missing_stores(doc_id, file_name, key, summaries[key], summaries, settings, llm, store)
        yield int(key)


def ingest_document(
    file_bytes: bytes,
    file_name: str,
    settings: Settings,
    llm: OllamaLLM,
    store: VectorStores,
) -> Iterator[PageResult]:
    """Process the document page by page, yielding a PageResult after each page is stored in every database."""
    doc_id, pages = read_pages(file_bytes, file_name, settings, llm)
    total = len(pages)
    summaries = load_summaries(doc_id)

    registry = load_registry()
    previous = registry.get(doc_id, {})
    registry[doc_id] = {
        "file_name": file_name,
        "pages": total,
        "status": "processing",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        # Keep the databases of an earlier run: they may hold pages that are not stored again now.
        "stores": sorted(set(previous.get("stores", [PINECONE] if previous and not is_direct(previous) else []))
                         | set(store.names)),
    }
    _save_registry(registry)

    for page in pages:
        key = str(page.number)
        entry = summaries.get(key)

        # Already summarised and stored on a previous run: only add it to databases that lack it.
        if entry and entry.get("stored"):
            chunks = _add_to_missing_stores(doc_id, file_name, key, entry, summaries, settings, llm, store)
            yield PageResult(page.number, total, entry["summary"], chunks, entry.get("skipped", False),
                             cached=True, label=page.label, evidences=entry.get("evidences"))
            continue

        if len(page.text) < MIN_PAGE_CHARS:
            summaries[key] = {"summary": "", "chunks": 0, "stored": True, "skipped": True, "label": page.label}
            _save_summaries(doc_id, summaries)
            yield PageResult(page.number, total, "", 0, skipped=True, label=page.label)
            continue

        if entry:  # summarised on an earlier run that stopped before storing
            summary, evidences = entry["summary"], entry.get("evidences")
        else:
            summary, evidences = _summarise(page, total, llm)
        saved = {"summary": summary, **({"evidences": evidences} if evidences is not None else {}),
                 "label": page.label}
        summaries[key] = {**saved, "chunks": 0, "stored": False}
        _save_summaries(doc_id, summaries)

        vectors = _vectors(doc_id, file_name, page.number, page.label, summary, settings, llm)
        store.upsert(vectors)

        summaries[key] = {**saved, "chunks": len(vectors), "stored": True, "stores": store.names}
        _save_summaries(doc_id, summaries)
        yield PageResult(page.number, total, summary, len(vectors), label=page.label, evidences=evidences)

    registry = load_registry()
    registry[doc_id]["status"] = "done"
    registry[doc_id]["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _save_registry(registry)


def read_for_foundation(file_bytes: bytes, file_name: str, settings: Settings, llm: OllamaLLM) -> str:
    """Direct flow: keep the page text for the foundation, with no summaries, embeddings or Pinecone.

    Returns the document id. A document already processed by the full pipeline keeps its entry.
    """
    doc_id, pages = read_pages(file_bytes, file_name, settings, llm)
    registry = load_registry()
    if doc_id not in registry or is_direct(registry[doc_id]):
        registry[doc_id] = {
            "file_name": file_name,
            "pages": len(pages),
            "status": "foundation only",
            "flow": "direct",
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        _save_registry(registry)
    return doc_id


# ---------- retrieval ----------

def retrieve(question: str, llm: OllamaLLM, store: VectorStores, top_k: int = 6, doc_id: str | None = None):
    """Search the database chosen for questions (store.search) for the chunks closest to the question."""
    vector = llm.embed([question])[0]
    matches = store.query(vector, top_k=top_k, doc_id=doc_id)
    context = "\n\n".join(f"[{m.metadata['file_name']} — {match_label(m)}]\n{m.metadata['text']}" for m in matches)
    return matches, context


def match_label(match) -> str:
    """Where a match comes from, such as "slide 3". Vectors stored before labels existed give "page N"."""
    return match.metadata.get("label") or f"page {int(match.metadata['page'])}"
