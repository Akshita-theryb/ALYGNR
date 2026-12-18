import json
import logging
import time
from dataclasses import replace
from pathlib import Path

import streamlit as st

from pdf_agent.audience import AUTO, detect_audience, load_audience
from pdf_agent.config import DEFAULT_MODELS, OLLAMA, PROVIDERS, Settings
from pdf_agent.foundation import (B2B, B2C, extract_foundation, has_pages, load_pages, load_read_info, load_result,
                                  section_markdown, to_markdown)
from pdf_agent.document_reader import SUPPORTED_TYPES, unit_of
from pdf_agent.llm import LLM, ServerOCR
from pdf_agent.pdf_loader import document_id
from pdf_agent.pg_store import PgVectorStore
from pdf_agent.pipeline import (copy_to_stores, ingest_document, is_direct, leftover_doc_ids, load_evidence,
                                 load_registry, load_summaries, match_label, missing_stores, pages_missing_from,
                                 read_for_foundation, read_pages, remove_document, remove_everything, retrieve,
                                 stores_of)
from pdf_agent.vector_store import PGVECTOR, PINECONE, STORE_NAMES, PineconeStore, VectorStores

st.set_page_config(page_title="Document Reader Agent", page_icon="📄", layout="wide")


class _ClosedConnectionFilter(logging.Filter):
    """Drop the ConnectionResetError (WinError 10054) that asyncio logs on Windows when a browser tab reloads or
    closes. It is a known, harmless Python issue; every other asyncio error is still logged."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        return not isinstance(error, ConnectionResetError)


_asyncio_logger = logging.getLogger("asyncio")
if not any(type(f).__name__ == "_ClosedConnectionFilter" for f in _asyncio_logger.filters):  # once per server
    _asyncio_logger.addFilter(_ClosedConnectionFilter())

MODE_LABELS = {AUTO: "Detect with AI", B2B: "Businesses (B2B)", B2C: "Consumers (B2C)"}
MODE_HELP = ("**Detect with AI**: the LLM reads the documents and decides, showing its reasons. Pick B2B or B2C "
             "yourself to override it.")
TYPES_TEXT = ("PDF, Word, PowerPoint, Excel, images, HTML, CSV, Markdown or text. "
              "Old .doc, .ppt and .xls files must first be saved as .docx, .pptx or .xlsx.")


# ---------- cached resources ----------

@st.cache_resource(show_spinner=False)
def get_llm(settings: Settings) -> LLM:
    return LLM(settings)


@st.cache_resource(show_spinner="Connecting to Pinecone…")
def get_pinecone(settings: Settings) -> PineconeStore:
    dim = get_llm(settings).embedding_dimension()
    return PineconeStore(settings, dimension=dim)


@st.cache_resource(show_spinner="Connecting to PostgreSQL…")
def get_pgvector(settings: Settings) -> PgVectorStore:
    dim = get_llm(settings).embedding_dimension()
    return PgVectorStore(settings, dimension=dim)


@st.cache_data(ttl=60, show_spinner="Checking the OCR server…")
def ocr_server_problem(host: str, model: str) -> str:
    """What is wrong with the OCR server, or an empty string. Checked at most once a minute."""
    try:
        ServerOCR(base.with_overrides(ocr_server_host=host, ocr_server_model=model)).check()
        return ""
    except ValueError as e:
        return str(e)


def show_evidences(evidences: list[dict] | None) -> None:
    """The key points saved with a page summary, from which the foundation is built."""
    if evidences is None:
        return
    if not evidences:
        st.caption("Evidences for the foundation: none on this page.")
        return
    lines = []
    for e in evidences:
        check = "" if e["verified"] else " _(quote not found word for word)_"
        lines.append(f"- **{e['section'].replace('_', ' ')}**: {e['finding']} — “{' '.join(e['quote'].split())}”"
                     f"{check}")
    st.markdown(f"**Evidences for the foundation ({len(evidences)})**\n\n" + "\n".join(lines))


def show_audience(a: dict) -> None:
    """The AI's B2B / B2C decision with its reasons."""
    mixed = " — sells to both; this is the main side" if a["mixed"] else ""
    lines = [f"- {r['signal']}: “{r['quote']}” ({r['source']})"
             + ("" if r["verified"] else " _(quote not found word for word)_") for r in a["reasons"]]
    text = (f"**AI decision: {MODE_LABELS[a['mode']]}**{mixed}\n\nConfidence: {a['confidence']} · Who pays: "
            f"{a['buyer'] or 'not stated'}\n\n" + "\n".join(lines))
    if a["confidence"] == "low":
        st.warning(text + "\n\nThe documents say little about the customers. Check this, or choose B2B or B2C "
                          "yourself above.")
    else:
        st.info(text)
    st.caption(f"Decided {a['created']} with {a['model']}.")


def show_foundation(result: dict, mode: str, key: str) -> None:
    """Show a saved foundation with its download buttons. `key` keeps the buttons apart when shown twice."""
    st.caption(f"Extracted {result['created']} with {result['model']}")
    if result["unread"]:
        st.warning("Some pages could not be read. Extract again to retry: " + "; ".join(result["unread"]))
    left, right = st.columns(2)
    left.download_button("Download Markdown", to_markdown(result), "foundation.md", "text/markdown",
                         key=f"{key}_md")
    right.download_button("Download JSON", json.dumps(result, indent=2, ensure_ascii=False),
                          "foundation.json", "application/json", key=f"{key}_json")
    for section_key, section in result["sections"].items():
        with st.expander(f"{section['label']} ({len(section['items'])})"):
            st.markdown(section_markdown(section_key, section, mode))


# ---------- sidebar: settings & health ----------

base = Settings()
with st.sidebar:
    st.header("Settings")
    providers = list(PROVIDERS)
    llm_provider = st.selectbox(
        "LLM provider", providers, format_func=PROVIDERS.get,
        index=providers.index(base.llm_provider) if base.llm_provider in providers else 0,
        help="Who writes the summaries, evidences, foundation and answers. Claude, OpenAI and Gemini are paid and "
             "need their API key in .env; the text of every page is then sent to them. Embeddings always stay on "
             "Ollama, so the stored vectors stay valid.")
    if llm_provider == base.llm_provider:
        model_default = base.llm_model
    else:
        model_default = base.ollama_llm_model if llm_provider == OLLAMA else DEFAULT_MODELS.get(llm_provider, "")
    llm_model = st.text_input("LLM model", model_default, key=f"llm_model_{llm_provider}",
                              placeholder="the provider's model name")
    llm_fallback = st.checkbox(
        f"If it fails, use {base.ollama_llm_model} on Ollama", base.llm_fallback,
        disabled=llm_provider == OLLAMA,
        help="When a call to the paid provider still fails after its retries, the local Ollama model "
             "(OLLAMA_LLM_MODEL) answers instead, so processing carries on.")
    embed_model = st.text_input("Ollama embedding model", base.embed_model)
    ollama_host = st.text_input("Ollama host", base.ollama_host)
    index_name = st.text_input("Pinecone index", base.pinecone_index)
    pgvector_enabled = st.checkbox(
        "Also store in PostgreSQL (pgvector)", base.pgvector_enabled,
        help="Every page is stored in Pinecone and in a PostgreSQL table with the pgvector extension, with the same "
             "ids and metadata. Documents processed earlier can be copied there in Manage documents.")
    pgvector_url = st.text_input("PostgreSQL URL", base.pgvector_url, type="password", disabled=not pgvector_enabled,
                                 placeholder="postgresql://user:password@localhost:5432/pdf_agent")
    pgvector_table = st.text_input("PostgreSQL table", base.pgvector_table, disabled=not pgvector_enabled)
    search_backend = st.radio(
        "Answer questions from", [PINECONE, PGVECTOR], format_func=STORE_NAMES.get, horizontal=True,
        index=1 if base.search_backend == PGVECTOR else 0, disabled=not pgvector_enabled,
        help="Both databases hold the same vectors; this picks the one searched in Ask the documents.")
    chunk_size = st.number_input("Chunk size (chars)", 200, 4000, base.chunk_size, step=50)
    chunk_overlap = st.number_input("Chunk overlap (chars)", 0, 1000, base.chunk_overlap, step=25)
    describe_images = st.checkbox(
        "Describe pictures without text", base.describe_images,
        help="A vision model describes photos and diagrams that contain no text. Slow: about a minute per "
             "picture. Text inside pictures is always read with OCR.")
    vision_model = st.text_input("Ollama vision model", base.vision_model, disabled=not describe_images)
    ocr_on_server = st.checkbox(
        "OCR on server", base.ocr_on_server,
        help="Read scanned pages and text in pictures with a vision model on another Ollama server, instead of "
             "RapidOCR on this PC. The pictures and scanned pages are sent to that server. Applies to documents read "
             "from now on; to read one again, delete it in Manage documents and upload it again.")
    ocr_server_host = st.text_input("OCR server", base.ocr_server_host, disabled=not ocr_on_server,
                                    placeholder="http://host:11434")
    ocr_server_model = st.text_input("OCR model", base.ocr_server_model, disabled=not ocr_on_server)

    settings = base.with_overrides(
        embed_model=embed_model,
        ollama_host=ollama_host,
        pinecone_index=index_name,
        chunk_size=int(chunk_size),
        chunk_overlap=int(chunk_overlap),
        vision_model=vision_model,
        ocr_server_host=ocr_server_host.strip(),
        ocr_server_model=ocr_server_model.strip(),
        pgvector_url=pgvector_url.strip(),
        pgvector_table=pgvector_table.strip(),
    )
    # with_overrides skips False and empty text, so the switches and the model (which may be empty) are set here.
    settings = replace(settings, llm_provider=llm_provider, llm_model=llm_model.strip(),
                       llm_fallback=llm_fallback and llm_provider != OLLAMA,
                       describe_images=describe_images, ocr_on_server=ocr_on_server,
                       pgvector_enabled=pgvector_enabled,
                       search_backend=search_backend if pgvector_enabled else PINECONE)

    st.divider()
    st.subheader("Status")
    llm = get_llm(settings)
    # ollama_ok: the writing model and the embedding model are both usable.
    ollama_ok = False

    def pulled(model: str, available: list[str]) -> bool:
        return any(a == model or a.startswith(model + ":") for a in available)

    try:
        available = llm.check()
        missing = [m for m in llm.ollama_models_needed() if not pulled(m, available)]
        problem = llm.provider_problem()
        if missing:
            st.warning(f"Ollama is running, but these models are not pulled: {', '.join(missing)}. "
                       f"Run `ollama pull {missing[0]}`.")
        elif problem:
            st.error(f"{PROVIDERS.get(settings.llm_provider, settings.llm_provider)}: {problem}")
        elif llm.uses_ollama:
            st.success("Ollama connected")
            ollama_ok = True
        else:
            st.success(f"{PROVIDERS[settings.llm_provider]}: `{settings.llm_model}` · Ollama embeddings connected")
            if settings.llm_fallback and not pulled(settings.ollama_llm_model, available):
                st.warning(f"The fallback model {settings.ollama_llm_model} is not pulled, so failed calls "
                           "will stop instead of falling back.")
            ollama_ok = True
    except Exception as e:
        st.error(f"Ollama not reachable at {settings.ollama_host}: {e}")

    # Every database that is switched on must be connected: each page is written to all of them.
    connected, all_connected = {}, True
    if not settings.pinecone_api_key:
        st.error("PINECONE_API_KEY missing in .env")
        all_connected = False
    elif ollama_ok:
        try:
            connected[PINECONE] = get_pinecone(settings)
            st.success(f"Pinecone index `{settings.pinecone_index}` ready")
        except Exception as e:
            st.error(f"Pinecone error: {e}")
            all_connected = False
    if settings.pgvector_enabled:
        if not settings.pgvector_url:
            st.error("PostgreSQL URL missing: set PGVECTOR_URL in .env or fill it in above")
            all_connected = False
        elif ollama_ok:
            try:
                connected[PGVECTOR] = get_pgvector(settings)
                st.success(f"PostgreSQL table `{settings.pgvector_table}` ready")
            except Exception as e:
                st.error(f"PostgreSQL error: {e}")
                all_connected = False
    # Deleting can go ahead with the databases that are connected; missing_stores says when one is needed.
    store = VectorStores(connected, settings.search_backend) if connected else None

    if settings.ocr_on_server:
        problem = ocr_server_problem(settings.ocr_server_host, settings.ocr_server_model)
        if problem:
            st.error(f"{problem} Documents that need OCR cannot be read until this is fixed.")
        else:
            st.success(f"OCR on server: `{settings.ocr_server_model}`")
    else:
        st.info("OCR on this PC (RapidOCR)")

ready = ollama_ok and all_connected and store is not None
STORES_TEXT = " and ".join(STORE_NAMES[n] for n in ([PINECONE, PGVECTOR] if settings.pgvector_enabled else [PINECONE]))

WRITER_TEXT = (f"a local Ollama model ({settings.llm_model})" if settings.llm_provider == OLLAMA
               else f"{PROVIDERS.get(settings.llm_provider, settings.llm_provider)} ({settings.llm_model})")

st.title("📄 Document Reader Agent")
st.caption("Upload a document → it is read with Docling (text, tables, charts, speaker notes, OCR for pictures and "
           f"scans) → {WRITER_TEXT} summarises every page, slide or sheet → the summaries are chunked, "
           f"embedded and stored in {STORES_TEXT} → ask questions about the document.")

tab_upload, tab_summaries, tab_foundation, tab_ask, tab_manage = st.tabs(
    ["Upload & process", "Page summaries", "Marketing foundation", "Ask the documents", "Manage documents"])


# ---------- tab 1: upload & process ----------

def show_extraction(doc_id: str, key: str) -> None:
    """The text the reader produced for one document, page by page: what the LLM is given to summarise."""
    pages = load_pages(doc_id)
    if pages is None:
        return
    info = load_read_info(doc_id)
    stats = (info or {}).get("stats", {})
    filled = [p for p in pages if p.text.strip()]
    cols = st.columns(5)
    cols[0].metric(f"{pages[0].label.split()[0].capitalize() if pages else 'Page'}s with text",
                   f"{len(filled)} / {len(pages)}")
    cols[1].metric("Characters", f"{sum(len(p.text) for p in pages):,}")
    cols[2].metric("Tables", stats.get("tables", "–"))
    cols[3].metric("Pictures", stats.get("pictures", "–"))
    cols[4].metric("Lines added by 2nd check", stats.get("lines recovered", "–"),
                   help="Lines that Docling missed and the second check (PyMuPDF text layer, or OCR) added back.")
    if info:
        described = " · pictures without text described by the LLM" if info.get("pictures_described") else ""
        st.caption(f"Read with **{info['reader']}** · OCR: {info['ocr']}{described} · "
                   f"{info['seconds']:.0f}s · {info['created']}")
        if stats.get("ocr server failed"):
            st.warning(f"The OCR server failed while reading: {stats['ocr server failed']}")
    else:
        st.caption("Read before this view existed, so how it was read was not saved.")
    empty = [p.label for p in pages if not p.text.strip()]
    if empty:
        st.caption("No text found on: " + ", ".join(empty))

    full_md = "\n\n".join(f"## {p.label.capitalize()}\n\n{p.text}" for p in pages)
    full_json = json.dumps({"reading": info, "pages": [{"number": p.number, "label": p.label, "text": p.text}
                                                       for p in pages]}, indent=2, ensure_ascii=False)
    name = Path((info or {}).get("file_name", doc_id)).stem
    left, mid, right = st.columns([2, 2, 3])
    left.download_button("Download text (.md)", full_md, f"{name}.extracted.md", "text/markdown", key=f"{key}_md")
    mid.download_button("Download JSON", full_json, f"{name}.extracted.json", "application/json", key=f"{key}_json")
    view = right.segmented_control("Show as", ["Formatted", "Raw text"], default="Formatted", key=f"{key}_view",
                                   label_visibility="collapsed")
    index = st.selectbox("Show", range(len(pages)), key=f"{key}_page",
                         format_func=lambda i: f"{pages[i].label.capitalize()} · {len(pages[i].text):,} characters")
    page = pages[index]
    with st.container(height=480, border=True):
        if not page.text.strip():
            st.caption("No text on this one.")
        elif view == "Raw text":
            st.code(page.text, language=None, wrap_lines=True)
        else:
            st.markdown(page.text)


def extraction_section(files: list, key: str) -> None:
    """Show what the reader extracted from the uploaded files, and let a file be read without processing it."""
    if not files:
        return
    st.divider()
    st.subheader("Extracted text")
    st.caption("The final output of the reader (Docling, OCR and the second check), exactly as the LLM receives it "
               "for each page. Tables are Markdown; pictures are marked, with their text read by OCR.")
    by_id = {document_id(f.getvalue()): f for f in files}
    doc_id = st.selectbox("File", list(by_id), format_func=lambda d: by_id[d].name, key=f"{key}_file") \
        if len(by_id) > 1 else next(iter(by_id))
    if has_pages(doc_id):
        show_extraction(doc_id, key)
        return
    st.info("Not read yet. Read it now to check the extraction before spending time on summaries; the text is "
            "saved, so processing it afterwards does not read it again.")
    if st.button("Read only: show the extracted text", key=f"{key}_read"):
        with st.spinner("Reading (the first file takes longer while the reading models load)…"):
            try:
                read_pages(by_id[doc_id].getvalue(), by_id[doc_id].name, settings, llm)
            except ValueError as e:
                st.error(str(e))
                return
        st.rerun()


def direct_flow() -> None:
    """Read the files and create the foundation straight away: no summaries, embeddings or Pinecone."""
    files = st.file_uploader("Upload all the documents of one company", type=SUPPORTED_TYPES,
                             accept_multiple_files=True, key="direct_files", help=TYPES_TEXT)
    choice = st.radio("The company sells to", [AUTO, B2B, B2C], horizontal=True, format_func=MODE_LABELS.get,
                      key="direct_mode", help=MODE_HELP)
    if not ollama_ok:
        st.warning("Fix the LLM / Ollama status in the sidebar before creating the foundation.")
    if files and st.button("Create foundation", type="primary", disabled=not ollama_ok):
        bar = st.progress(0.0, text="Reading documents…")
        try:
            documents = {}
            for n, f in enumerate(files):
                bar.progress(n / len(files) * 0.1, text=f"Reading {f.name}…")
                try:
                    documents[read_for_foundation(f.getvalue(), f.name, settings, llm)] = f.name
                except ValueError as e:  # this file cannot be read; go on with the others
                    st.warning(str(e))
            if not documents:
                raise ValueError("none of the files could be read")
            mode = choice
            if choice == AUTO:
                bar.progress(0.1, text="The AI is deciding whether the company sells to businesses or consumers…")
                mode = detect_audience(documents, llm)["mode"]
            # A document processed earlier by the full pipeline brings the evidences saved with its summaries.
            evidence = {d: load_evidence(d) for d in documents}
            for fraction, message in extract_foundation(documents, mode, llm, evidence):
                bar.progress(fraction, text=message)
            st.session_state.direct_result = (list(documents), mode, choice == AUTO)
        except Exception as e:
            st.error(f"Extraction stopped: {e}. Click **Create foundation** again to resume.")

    if "direct_result" in st.session_state:
        doc_ids, result_mode, by_ai = st.session_state.direct_result
        result = load_result(doc_ids, result_mode)
        if result:
            st.divider()
            if by_ai and (decision := load_audience(doc_ids)):
                show_audience(decision)
            show_foundation(result, result_mode, "direct")
    extraction_section(files or [], "direct_x")


def full_pipeline() -> None:
    uploaded = st.file_uploader("Upload a document", type=SUPPORTED_TYPES, help=TYPES_TEXT)
    if uploaded is not None:
        file_bytes = uploaded.getvalue()
        doc_id = document_id(file_bytes)
        cached = load_summaries(doc_id)
        done = sum(1 for v in cached.values() if v.get("stored"))
        if done:
            st.info(f"This file was seen before: {done} {unit_of(uploaded.name)}(s) already processed. "
                    "Processing will resume where it stopped.")

        if st.button("Process document", type="primary", disabled=not ready):
            progress = st.progress(0.0, text="Reading the document (the first file takes longer while the "
                                             "reading models load)…")
            live = st.container(height=420)
            start = time.time()
            total_chunks = 0
            try:
                for n, r in enumerate(ingest_document(file_bytes, uploaded.name, settings, llm, store), start=1):
                    total_chunks += r.chunks
                    elapsed = time.time() - start
                    progress.progress(n / r.total, text=f"{r.label.capitalize()} ({n}/{r.total}) · "
                                                        f"{total_chunks} chunks stored · {elapsed:.0f}s")
                    with live:
                        if r.skipped:
                            st.markdown(f"**{r.label.capitalize()}** — _skipped (no text)_")
                        else:
                            tag = " (from cache)" if r.cached else ""
                            found = f", {len(r.evidences)} evidence(s)" if r.evidences is not None else ""
                            with st.expander(f"{r.label.capitalize()} — {r.chunks} chunk(s){found}{tag}"):
                                st.write(r.summary)
                                show_evidences(r.evidences)
                progress.progress(1.0, text=f"Done · {total_chunks} chunks stored in {time.time() - start:.0f}s")
                st.success(f"Finished processing **{uploaded.name}**.")
            except ValueError as e:  # the reader's message for a file it cannot read
                st.error(str(e))
            except Exception as e:
                st.error(f"Processing stopped: {e}. Click **Process document** again to resume.")
        elif not ready:
            st.warning(f"Fix the LLM / Ollama / {STORES_TEXT} status in the sidebar before processing.")
        extraction_section([uploaded], "full_x")


with tab_upload:
    direct = st.checkbox(
        "Direct to foundation: skip summaries and the vector database",
        help="The document text goes straight to the LLM to create the marketing foundation. Much faster, and "
             "no vector database is needed, but you cannot browse summaries of these documents or ask questions about "
             "them.")
    if direct:
        direct_flow()
    else:
        full_pipeline()


# ---------- tab 2: page summaries ----------

registry = load_registry()
doc_labels = {d: f"{info['file_name']} ({info['pages']} {unit_of(info['file_name'])}(s), {info['status']})"
              for d, info in registry.items()}

# Widgets that may still point at a deleted document.
DOCUMENT_WIDGETS = ("direct_result", "sum_doc", "delete_docs", "delete_confirm", "delete_all_text")


def delete_documents(doc_ids: list[str]) -> None:
    """Delete documents, then reload the page with a message saying what happened."""
    deleted, errors = [], []
    for doc_id in doc_ids:
        name = registry.get(doc_id, {}).get("file_name", doc_id)
        try:
            remove_document(doc_id, store)
            deleted.append(name)
        except Exception as e:  # keep going; the rest can still be deleted
            errors.append(f"{name}: {e}")
    finish_delete(f"Deleted: {', '.join(deleted)}." if deleted else "", errors)


def finish_delete(message: str, errors: list[str] = ()) -> None:
    st.session_state.delete_report = (message, list(errors))
    for key in DOCUMENT_WIDGETS:
        st.session_state.pop(key, None)
    st.rerun()


def show_delete_report() -> None:
    # Read here, removed at the end of the script, so both tabs that show it can.
    message, errors = st.session_state.get("delete_report", ("", []))
    if message:
        st.success(message)
    if errors:
        st.error("Not deleted:\n\n" + "\n".join(f"- {e}" for e in errors))

with tab_summaries:
    show_delete_report()
    if not registry:
        st.info("No documents processed yet.")
    else:
        sel = st.selectbox("Document", list(doc_labels), format_func=doc_labels.get, key="sum_doc")
        direct_doc = is_direct(registry[sel])
        if direct_doc:
            st.info("This document was read for the marketing foundation only, so it has no page summaries. To add "
                    "them, upload it again with **Direct to foundation** unticked.")
        summaries = load_summaries(sel)
        query = st.text_input("Filter summaries", placeholder="keyword…", disabled=direct_doc)
        for page_no in sorted(summaries, key=int):
            s = summaries[page_no]
            if s.get("skipped"):
                continue
            if query and query.lower() not in s["summary"].lower():
                continue
            with st.expander(s.get("label", f"page {page_no}").capitalize()):
                st.write(s["summary"])
                show_evidences(s.get("evidences"))

        st.divider()
        if st.button("Delete this document", disabled=bool(missing_stores([sel], store)),
                     help="Deletes its vectors in Pinecone and PostgreSQL, summaries, evidences, page text and the "
                          "foundation "
                          "results it is part of. To delete several at once, use **Manage documents**."):
            delete_documents([sel])


# ---------- tab 3: marketing foundation ----------

with tab_foundation:
    if not registry:
        st.info("Process a document first.")
    else:
        st.caption("Extracts positioning, offerings, voice, proof points and the other Foundation sections. "
                   "Select all the documents of one company.")
        choice = st.radio("The company sells to", [AUTO, B2B, B2C], horizontal=True, format_func=MODE_LABELS.get,
                          help=MODE_HELP)
        chosen = st.multiselect("Documents", list(doc_labels), format_func=doc_labels.get)
        documents = {d: registry[d]["file_name"] for d in chosen}
        no_text = [registry[d]["file_name"] for d in chosen if not has_pages(d)]
        if no_text:
            st.warning("These documents were processed before this feature existed. Upload each one again and press "
                       "**Process document** (finished pages are skipped): " + ", ".join(no_text))

        # Detect with AI: decided once per set of documents and saved; "Detect again" asks the AI a second time.
        decision = load_audience(chosen) if choice == AUTO and chosen else None
        if choice == AUTO and chosen:
            if st.button("Detect again" if decision else "Detect B2B or B2C now",
                         disabled=not ollama_ok or bool(no_text),
                         help="Optional: see the AI's decision before extracting. Extract foundation also decides "
                              "first when needed."):
                try:
                    with st.spinner("The AI is reading the documents…"):
                        decision = detect_audience(documents, llm, refresh=decision is not None)
                except Exception as e:
                    st.error(f"The AI could not decide: {e}. Try again, or choose B2B or B2C yourself.")
            if decision:
                show_audience(decision)

        if st.button("Extract foundation", type="primary", disabled=not (ollama_ok and chosen) or bool(no_text)):
            bar = st.progress(0.0, text="Starting…")
            try:
                if choice == AUTO and not decision:
                    bar.progress(0.0, text="The AI is deciding whether the company sells to businesses or "
                                           "consumers…")
                    decision = detect_audience(documents, llm)
                    show_audience(decision)
                evidence = {d: load_evidence(d) for d in chosen}  # saved with the summaries
                for fraction, message in extract_foundation(documents, decision["mode"] if choice == AUTO else choice,
                                                            llm, evidence):
                    bar.progress(fraction, text=message)
            except Exception as e:
                st.error(f"Extraction stopped: {e}. Click **Extract foundation** again to resume.")

        mode = decision["mode"] if choice == AUTO and decision else (None if choice == AUTO else choice)
        result = load_result(chosen, mode) if chosen and mode else None
        if result:
            show_foundation(result, mode, "tab")


# ---------- tab 4: ask ----------

searchable = [d for d, info in registry.items() if not is_direct(info)]

with tab_ask:
    if not searchable:
        st.info("Process a document first, with **Direct to foundation** unticked.")
    else:
        scope_opts = ["__all__"] + searchable
        scope = st.selectbox("Search in", scope_opts,
                             format_func=lambda d: "All documents" if d == "__all__" else doc_labels[d])
        top_k = st.slider("Chunks to retrieve", 2, 20, 6)
        if store is not None:
            st.caption(f"Searching {STORE_NAMES[store.search]}.")

        if "history" not in st.session_state:
            st.session_state.history = []
        for msg in st.session_state.history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        question = st.chat_input("Ask a question about the documents", disabled=not ready)
        if question:
            st.session_state.history.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                matches, context = retrieve(question, llm, store, top_k=top_k,
                                            doc_id=None if scope == "__all__" else scope)
                if not matches:
                    answer = "No relevant content found in the vector database."
                    st.markdown(answer)
                else:
                    answer = st.write_stream(llm.answer(question, context))
                    with st.expander("Sources"):
                        for m in matches:
                            md = m.metadata
                            st.markdown(f"**{md['file_name']} — {match_label(m)}** "
                                        f"(chunk {int(md['chunk_index']) + 1}/{int(md['total_chunks'])}, "
                                        f"score {m.score:.3f})")
                            st.caption(md["text"])
            st.session_state.history.append({"role": "assistant", "content": answer})


# ---------- tab 5: manage documents ----------

def not_connected_text(doc_ids) -> str:
    """Why these documents cannot be deleted now, or an empty string."""
    missing = missing_stores(doc_ids, store)
    return (f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not connected, so the vectors stored "
            "there cannot be deleted. Fix the status in the sidebar." if missing else "")


def stored_in(doc_id: str, info: dict) -> str:
    if is_direct(info):
        return "page text only (foundation)"
    names = [STORE_NAMES[n] for n in STORE_NAMES if n in stores_of(doc_id)]
    return "summaries, evidences, page text, vectors in " + " and ".join(names)

with tab_manage:
    show_delete_report()
    leftovers = leftover_doc_ids()
    if not registry and not leftovers:
        st.info("No documents are stored.")

    if registry:
        st.subheader("Stored documents")
        st.dataframe(
            [{"file": info["file_name"],
              "size": f"{info['pages']} {unit_of(info['file_name'])}(s)",
              "stored": stored_in(doc_id, info),
              "status": info["status"],
              "updated": info["updated"]} for doc_id, info in registry.items()],
            hide_index=True, width="stretch")

        # Documents processed before PostgreSQL was switched on: copy their saved summaries there.
        if store is not None and all_connected and ollama_ok and len(store.names) > 1:
            behind = {d: n for d in searchable if (n := pages_missing_from(d, store))}
            if behind:
                st.info(f"{len(behind)} document(s) are not yet in every database: "
                        + ", ".join(f"{registry[d]['file_name']} ({n} {unit_of(registry[d]['file_name'])}(s))"
                                    for d, n in behind.items())
                        + ". Copying embeds their saved summaries again; the LLM is not used and nothing is "
                          "uploaded.")
                if st.button("Copy to all databases"):
                    bar = st.progress(0.0, text="Copying…")
                    errors = []
                    for n, doc_id in enumerate(behind):
                        name = registry[doc_id]["file_name"]
                        try:
                            for page in copy_to_stores(doc_id, settings, llm, store):
                                bar.progress(n / len(behind), text=f"Copying {name}, {unit_of(name)} {page}…")
                        except Exception as e:
                            errors.append(f"{name}: {e}")
                    st.session_state.delete_report = (
                        f"Copied {len(behind) - len(errors)} document(s) to {STORES_TEXT}." if len(errors) <
                        len(behind) else "", errors)
                    st.rerun()

        chosen = st.multiselect("Documents to delete", list(doc_labels), format_func=doc_labels.get,
                                key="delete_docs")
        problem = not_connected_text(chosen)
        if problem:
            st.warning(problem)
        st.caption("Deleting a document removes its vectors in Pinecone and PostgreSQL, its summaries and evidences, "
                   "its page text, and every marketing foundation it is part of.")
        confirm = st.checkbox("I understand that deleted documents cannot be restored", key="delete_confirm")
        if st.button(f"Delete {len(chosen)} document(s)", type="primary",
                     disabled=not chosen or not confirm or bool(problem)):
            delete_documents(chosen)

    if leftovers:
        st.divider()
        st.subheader("Leftover files")
        st.caption(f"{len(leftovers)} document(s) are no longer in the list but still have saved files, for "
                   "example after an interrupted run. Cleaning up deletes those files and their vectors.")
        problem = not_connected_text(leftovers)
        if problem:
            st.warning(problem)
        if st.button("Clean up leftover files", disabled=bool(problem)):
            errors = []
            for doc_id in leftovers:
                try:
                    remove_document(doc_id, store)
                except Exception as e:
                    errors.append(f"{doc_id}: {e}")
            finish_delete(f"Cleaned up {len(leftovers) - len(errors)} leftover document(s).", errors)

    if registry or leftovers:
        st.divider()
        with st.expander("Delete everything"):
            pg_text = (f", all rows of the PostgreSQL table `{settings.pgvector_table}`"
                       if store is not None and PGVECTOR in store.names else "")
            st.warning(f"This deletes **every** document: all vectors in the Pinecone namespace "
                       f"`{settings.pinecone_namespace}` of index `{settings.pinecone_index}`{pg_text}, and all "
                       "summaries, evidences, page text and marketing foundations. The Pinecone index and the "
                       "PostgreSQL table themselves are kept.")
            typed = st.text_input("Type DELETE to confirm", key="delete_all_text")
            if st.button("Delete everything", type="primary", disabled=typed.strip() != "DELETE"):
                try:
                    remove_everything(store)
                    finish_delete("Every document was deleted.")
                except Exception as e:  # st.rerun's signal is not an Exception, so it passes through
                    st.error(f"Not everything was deleted: {e}. Try again.")

# The delete or copy report has been shown in the tabs above; show it only once.
st.session_state.pop("delete_report", None)
