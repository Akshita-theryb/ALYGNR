# Document Reader Agent

Upload a document: PDF, Word, PowerPoint, Excel, an image, HTML, CSV, Markdown or text. It is read locally with
[Docling](https://docling-project.github.io/docling/), including tables, chart data, speaker notes and text inside
pictures and scans. A local Ollama model then summarises it page by page and, in the same call, lists up to 10 key
**evidences** per page for the marketing foundation. The summaries are chunked, embedded and stored in Pinecone and,
when switched on, also in PostgreSQL with pgvector. The Streamlit app lets you browse the summaries, ask questions, build a marketing foundation from the evidences, and
delete documents.

## The flow

A full architecture diagram with every step, where data is kept, the switches and measured timings is in
[docs/architecture.html](docs/architecture.html); open it in a browser.

```
                 ┌──────────────────────────── 1. READ (document_reader.py) ────────────────────────────┐
 any file ──►    │ Docling: headings, text, tables, chart data, speaker notes, pictures                 │
                 │ OCR for scans and text in pictures: RapidOCR here, or a vision model on an OCR server│
                 │ (flag OCR_ON_SERVER) · second check adds lines Docling missed                        │
                 │ optional: a vision model describes pictures without text                             │
                 └───────────────────────────────────────┬──────────────────────────────────────────────┘
                                                         ▼
                          pages, each with a label ("page 3", "slide 2", "sheet 1, part 2")
                          saved in data/foundation/<doc_id>.pages.json
                                                         │
              ┌──────────────────────────────────────────┴────────────────────────────┐
              ▼ Full pipeline                                                          ▼ Direct to foundation
   2. ONE LLM CALL PER PAGE (pipeline.py)                                   (no summaries, no vectors)
      summary + up to 10 evidences                                                     │
      (section, finding, quote; quote checked against the page)                        │
      saved together in data/cache/<doc_id>.json                                       │
              │                                                                        │
     ┌────────┴──────────────────────┐                                                 │
     ▼                               ▼                                                 ▼
 3. chunks ─► 4. embeddings     6. MARKETING FOUNDATION (foundation.py)
    ─► 5. Pinecone                 pages with saved evidences: the evidences only
       + PostgreSQL (pgvector,
         flag PGVECTOR_ENABLED)
     │                             pages without: read in batches for findings  ◄──────┘
     ▼                             then each section is written from the evidences/findings
 7. ASK: question ─► embedding ─► top-k chunks from Pinecone or PostgreSQL (SEARCH_BACKEND)
          ─► answer citing "file, slide 3"
```

## Setup

1. Install and start [Ollama](https://ollama.com), then pull the models:
   ```
   ollama pull llama3.1
   ollama pull nomic-embed-text
   ```
   Optional, only to describe pictures without text: a vision model such as `qwen3.8:27b`.
2. Create a free [Pinecone](https://www.pinecone.io) account and copy an API key.
3. Install the Python dependencies (Python 3.10+):
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   This installs Docling and RapidOCR, which pull in PyTorch; the download is large. Docling downloads its own models
   the first time a document is read.
4. Copy `.env.example` to `.env` and set `PINECONE_API_KEY` (and the model names if you use others).
5. Optional, to store the vectors in PostgreSQL too: start PostgreSQL with pgvector and set `PGVECTOR_ENABLED=true`.
   With Docker Desktop running, the included `docker-compose.yml` starts one on port 5433 (only reachable from this PC):
   ```
   docker compose up -d
   ```
   Any PostgreSQL 13+ with the pgvector extension works; put its address in `PGVECTOR_URL`.
6. Run the app:
   ```
   streamlit run app.py
   ```

The Pinecone index is created automatically (serverless, cosine) with the dimension of your embedding model. So is
the PostgreSQL table, with the `vector` extension and an HNSW cosine index.

### Settings (`.env`)

| Setting | Default | Meaning |
|---|---|---|
| `PINECONE_API_KEY`, `PINECONE_INDEX`, `PINECONE_CLOUD`, `PINECONE_REGION`, `PINECONE_NAMESPACE` | | Where the vectors are stored |
| `PGVECTOR_ENABLED` | `false` | **Flag:** `true` = also store every vector in PostgreSQL |
| `PGVECTOR_URL` | | For example `postgresql://postgres:postgres@localhost:5433/pdf_agent` |
| `PGVECTOR_TABLE` | `pdf_chunks` | Table for the vectors |
| `SEARCH_BACKEND` | `pinecone` | Which database answers questions: `pinecone` or `pgvector`. Both are always written to. |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server |
| `LLM_PROVIDER` | `ollama` | Who writes summaries, evidences, the foundation and answers: `ollama`, `anthropic`, `openai` or `google_genai`. See "Choosing the LLM". |
| `LLM_MODEL` | `OLLAMA_LLM_MODEL` with Ollama; `claude-sonnet-5-5` with Claude | The writing model's name. Required for OpenAI and Gemini. |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GOOGLE_API_KEY` | | API key for the chosen paid provider |
| `LLM_MAX_RETRIES`, `LLM_TIMEOUT` | `3`, `120` | Paid provider: retries per call, seconds to wait per call |
| `LLM_FALLBACK_TO_OLLAMA` | `false` | **Flag:** `true` = when a paid call still fails, `OLLAMA_LLM_MODEL` answers instead |
| `LLM_BASE_URL` | | Optional OpenAI-compatible server for `LLM_PROVIDER=openai` |
| `OLLAMA_LLM_MODEL` | `llama3.1` | The Ollama writing model (and the fallback model) |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Turns summary chunks into vectors |
| `DESCRIBE_IMAGES` | `false` | Describe photos and diagrams that contain no text (slow) |
| `OLLAMA_VISION_MODEL` | `qwen3.8:27b` | Model for those descriptions |
| `OCR_ON_SERVER` | `false` | **Flag:** `true` = OCR with a vision model on another Ollama server instead of RapidOCR on this PC |
| `OCR_SERVER_HOST` | | That server, for example `http://host:11445` |
| `OCR_SERVER_MODEL` | `qwen3.8-flash-next:125b-a6b-q4_K_M` | Vision model on that server |
| `OCR_NUM_CTX`, `OCR_NUM_PREDICT`, `OCR_KEEP_ALIVE`, `OCR_TIMEOUT` | `16384`, `8192`, `5m`, `120` | Context, output limit, how long the server keeps the model loaded, seconds to wait per image (after a failure or timeout, RapidOCR on this PC reads the rest of that document) |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `800`, `150` | Chunking of summaries |

Most of these can also be changed in the app's sidebar.

## Step 1: reading documents

| Input | One "page" is | What is read |
|---|---|---|
| PDF | a page (keeps its real number) | Text and tables; OCR for scanned pages and pictures |
| PowerPoint (`.pptx`) | a slide | Text, tables, chart numbers, speaker notes; OCR for pictures |
| Excel (`.xlsx`) | a sheet | Each sheet as a table |
| Image (`.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp`) | the image | OCR |
| Word (`.docx`), HTML, CSV, Markdown, text | a part of about 6,000 characters | Text and tables; OCR for pictures in Word |

- Tables are kept as Markdown tables. A long slide, sheet or text is split into parts, and each piece of a split table
  repeats the header row.
- **OCR on this PC or on a server:** by default, OCR runs locally with RapidOCR. With the flag `OCR_ON_SERVER=true`
  (or the **OCR on server** switch in the sidebar), every OCR step is sent to a vision model on another Ollama server
  instead:
  - an image file is read in one call
  - a scanned PDF page is read whole, in one call
  - pictures in PDF, Word and PowerPoint files are read one call each; icons under 32 pixels are skipped

  Small images are enlarged to 2,000 pixels on the long side so the model can read them, and images are kept under
  15 MB. In testing, each call took 17 to 38 seconds. The sidebar shows whether the server and model are available.
  The pictures and scanned pages leave this PC, and `http://` sends them unencrypted. The text of a document is saved
  after reading, so changing the switch only affects documents read from then on. To read one again, delete it and
  upload it again.
- **Second check:** for PDFs and images, the text is compared with the PDF's own text layer (or with OCR for scans and
  images). Lines Docling left out, such as a title inside an image, are added at the end of the page.
- **Extracted text view:** under **Upload & process**, the **Extracted text** section shows the reader's final output
  for the uploaded file, exactly as the LLM receives it. It works in both the full pipeline and Direct to foundation.
  - **Counts:** pages (or slides or sheets) with text, characters, tables, pictures, and lines added by the second check.
  - **How it was read:** for example "Docling 2.158.0 + PyMuPDF second check", which OCR was used, and how long it took.
  - **Each page:** pick one to see it formatted (tables rendered) or as raw text.
  - **Downloads:** the whole extraction as Markdown or JSON.
  - **Read only:** reads a new file without summarising it, so you can check the extraction first. The text is saved,
    and processing the file afterwards does not read it again. Until a file read this way is processed, it counts as a
    leftover in **Manage documents**, and **Clean up leftover files** deletes its saved text.
  - Documents read before this view existed show their text, but not how they were read.
- **Labels:** every page gets a label such as "slide 3". It is shown in summaries, stored with each vector, used when
  answers cite their source, and shown in foundation sources.
- **Not supported:** old `.doc`, `.ppt` and `.xls` files (save them as `.docx`, `.pptx` or `.xlsx` first), and damaged or
  password-protected files. The app shows a message and carries on with the other files.
- Reading is slower than plain text extraction, especially the first file while the models load. The text is saved, so a
  file is never read twice.

## Step 2: summary and evidences

Each page is sent to the LLM once. It returns a summary and up to 10 evidences, which are saved together:

```json
"3": {
  "summary": "The company offers a free site audit of one building, with a report within 5 working days.",
  "evidences": [
    {"section": "offers", "page": 3, "finding": "Bluepeak offers a free site audit of one building.",
     "quote": "BOOK A FREE SITE AUDIT", "verified": true}
  ],
  "label": "slide 3", "chunks": 1, "stored": true
}
```

- Each evidence is tagged with one foundation section. The sections of both B2B and B2C are offered, because the mode is
  chosen later.
- Evidences with an unknown section or no finding are dropped, and at most 10 are kept.
- `verified` says whether the quote is on the page word for word.
- If the model's JSON is unusable, a plain summary is written instead and the page has no evidences. The foundation then
  reads that page itself.
- Every page is stored in Pinecone, and in PostgreSQL when it is switched on, as soon as it is summarised. If processing stops (crash, closed tab), upload the same
  file and press **Process document** again: finished pages are skipped.
- Pages with less than 20 characters of text are skipped.
- Each vector has id `<doc_id>-p<page>-c<chunk>` and metadata `doc_id, file_name, page, label, chunk_index,
  total_chunks, text`. Both databases hold the same ids and metadata.

## Choosing the LLM: Ollama, Claude, OpenAI or Gemini

By default a local Ollama model writes everything. One setting moves the writing to a paid provider, through
LangChain; the rest of the app does not change.

```env
LLM_PROVIDER=anthropic          # ollama (default), anthropic, openai or google_genai
LLM_MODEL=claude-sonnet-5-5     # the provider's model name
ANTHROPIC_API_KEY=...           # or OPENAI_API_KEY / GOOGLE_API_KEY
```

The sidebar has the same choice (**LLM provider** and **LLM model**), so you can try a provider without editing `.env`.

**What the provider writes:** page summaries with evidences, the B2B / B2C decision, the marketing foundation, answers
in **Ask the documents**, and picture descriptions when **Describe pictures without text** is on.

**What stays on Ollama:**
- **Embeddings** (`nomic-embed-text`), so the vectors already in Pinecone and PostgreSQL stay valid and nothing has to
  be re-indexed. Ollama must still be running.
- **OCR**: RapidOCR on this PC, or the OCR server.

**Retries.** Each provider's SDK retries rate limits, timeouts and server errors, up to `LLM_MAX_RETRIES` times
(default 3), and waits up to `LLM_TIMEOUT` seconds (default 120) per call. If an answer is not usable JSON or misses a
field, LangChain asks once more before the page falls back to a plain summary, as it does with Ollama.

**Fallback to Ollama.** With `LLM_FALLBACK_TO_OLLAMA=true` (or the sidebar checkbox), a call that still fails after its
retries is answered by `OLLAMA_LLM_MODEL` on this PC, so a long document keeps going when the API is down or out of
credit. The app logs a warning each time. The saved "model" name still says the paid model for those pages.

**How each provider returns JSON:**

| Provider | Package | Method |
|---|---|---|
| Claude | `langchain-anthropic` | Structured outputs (`json_schema`). Limits such as "at most 10" are moved into the schema's description; the app enforces them anyway when it cleans the answer. |
| OpenAI | `langchain-openai` | Tool calling, not strict, so the schemas are sent as they are |
| Gemini | `langchain-google-genai` | JSON schema |

`LLM_BASE_URL` points the OpenAI provider at any OpenAI-compatible server (Azure, OpenRouter, vLLM, or Ollama's own
`http://localhost:11434/v1`).

**Before switching, know that:**
- **The text of every page is sent to the provider.** Check their data-retention terms before using client documents.
- **Each call is billed by tokens.** A 150-page document is very roughly 225,000 tokens in and 90,000 out for the
  summaries and evidences, before the foundation and questions. A small model (Claude Haiku, a GPT "mini", Gemini
  Flash) costs much less.
- **No temperature is sent to Claude or OpenAI**: Claude 5 models and many OpenAI reasoning models refuse one.
- **Saved work is kept.** Existing summaries are not written again. Foundation findings are saved per model, so the
  first foundation after a switch reads its pages again.

## PostgreSQL (pgvector)

With `PGVECTOR_ENABLED=true`, or **Also store in PostgreSQL (pgvector)** ticked in the sidebar, every page goes to
Pinecone *and* PostgreSQL. Pinecone works exactly as before.

- **Table:** one row per chunk: `id` (same as in Pinecone), `doc_id`, `file_name`, `page`, `label`, `chunk_index`,
  `total_chunks`, `text`, `embedding vector(<dim>)`, `created`. Indexes on `doc_id` and an HNSW cosine index on
  `embedding`.
- **Search:** the sidebar's **Answer questions from** (or `SEARCH_BACKEND`) picks which database answers questions. The
  score is 1 minus the cosine distance, the same as Pinecone's.
- **Processing needs both.** While PostgreSQL is switched on, processing and questions wait until both databases show
  as connected in the sidebar, so neither falls behind.
- **Documents processed earlier** are in Pinecone only. **Manage documents** lists them with **Copy to all
  databases**, which embeds their saved summaries again and stores them in PostgreSQL. It needs no upload and no LLM
  call. Processing the same file again does the same.
- **What is recorded:** each page in `data/cache/<doc_id>.json` has `stores` (for example `["pinecone", "pgvector"]`),
  and each document in `data/documents.json` too. Pages stored before this change count as Pinecone only.
- To look at the data: `docker exec -it pdf-agent-postgres psql -U postgres -d pdf_agent`, then
  `SELECT doc_id, label, left(text, 60) FROM pdf_chunks LIMIT 10;`.

## Marketing foundation

The **Marketing foundation** tab turns a company's documents into a structured profile. Select all the documents of
that company, choose who it sells to and press **Extract foundation**.

### B2B or B2C: detected by AI, or chosen by you

"The company sells to" has three options, in the **Marketing foundation** tab and in **Direct to foundation**:

| Option | What happens |
|---|---|
| **Detect with AI** (default) | The LLM decides from the documents, then the foundation is built for that side. |
| **Businesses (B2B)** | Your choice; no AI decision. |
| **Consumers (B2C)** | Your choice; no AI decision. |

- **What the AI reads:** the original page text, not the summaries, because signals such as "book a demo" or "add to
  cart" are lost in a summary. It samples up to 6 pages per document (the first two, then spread over the rest), about
  12,000 characters in all, and makes one LLM call.
- **What it answers:** B2B or B2C; a confidence (high, medium, low); whether the company sells to both, in which case it
  picks the main side; who pays; and 2–4 reasons, each with a quote and its source, such as "deck.pptx, slide 3".
- **Checks:** each quote is checked against the documents, and the ones not found word for word are marked. A "high"
  answer with no quote found is lowered to "medium". A "low" answer is shown as a warning suggesting you choose
  yourself.
- **When it runs:** press **Detect B2B or B2C now** to see the decision before extracting, or just press **Extract
  foundation**, which decides first when needed.
- **Saved:** the answer is stored once per set of documents in `data/foundation/<doc_ids>.audience.json`, and deleted
  with those documents. **Detect again** asks the AI a second time.
- **Overriding:** if you disagree, pick B2B or B2C instead. A foundation already built for one side is kept when you
  switch to the other.
- The code is in `pdf_agent/audience.py`. The notebook still uses its manual `MODE` setting.

**Where the facts come from**
- For pages summarised with evidences, the foundation uses **those evidences only**. The pages are not read again,
  which saves one LLM call per batch of pages.
- Pages without evidences are read in batches of about 8,000 characters, and the LLM lists findings with quotes. These
  are pages summarised before evidences existed, pages where the model's answer was unusable, and documents read with
  **Direct to foundation**.
- For each section, the LLM then merges the evidences and findings into final entries. Every entry must name the
  evidences it came from, or it is dropped.

### Two ways to get there

| | Full pipeline (default) | Direct to foundation |
|---|---|---|
| How | Upload a document, **Process document**, then use the **Marketing foundation** tab | Tick **Direct to foundation**, upload all the documents of one company, choose who it sells to (or **Detect with AI**), **Create foundation** |
| Steps | Summaries with evidences, chunks, embeddings, Pinecone (and PostgreSQL), then the foundation from the evidences | The page text goes straight to the foundation |
| Needs Pinecone / PostgreSQL | Yes | No |
| Page summaries and questions | Yes | No |

- A document read directly is listed as **foundation only**. It appears in the **Marketing foundation** tab, but not in
  **Ask the documents**.
- To add summaries and questions later, upload the same file with the box unticked. The foundation is kept.
- A document already processed in full brings its saved evidences when it is used in the direct flow.

### Sections

| Section (B2B) | B2C label | What is extracted |
|---|---|---|
| Positioning | What we stand for | One statement of who the company serves and why it is the better choice |
| Offerings | What we offer | Name, one-line description, type |
| Value pillars | Why people choose us | Up to five reasons, each with a buyer outcome and proof |
| Messaging rules | Messaging rules | Always / never rules, required or recommended |
| Company voice | How we sound | Traits of the company's own writing |
| Core problems | Desires and doubts | Problems with severity, or desires and doubts, and what answers each |
| Ideal customers | Who we're for | One or two customer types |
| Decision makers | The decision circle | People in the buying decision, what they care about and worry about |
| Industries | Not shown | Industries and their sectors |
| Proof points | Why they trust us | Evidence with its named source |
| Objectives | Objectives | Business objectives, each with a north-star outcome |
| Offers | Offers | Low-commitment asks such as "book a demo" |

- Every entry shows its file, label and quote, for example "deck.pptx, slide 3".
- Offerings and proof points are stricter: they use only verified quotes, and every number must appear on the page.
- Problems with no answer, proof points with no named source and pillars with no proof are flagged.
- A section the documents do not cover says "Not found in the documents".
- Review the result before using it: severity, voice and positioning are the model's judgement.
- Sections, fields and instructions are defined in `SECTIONS` in `pdf_agent/foundation.py`. Raise `PROMPT_VERSION` after
  changing what is collected, so cached findings are not reused.

## Managing and deleting documents

The **Manage documents** tab lists every stored document with its size, what is stored for it, status and last update.

| Action | What it does |
|---|---|
| **Delete selected documents** | Select one or more, tick the confirmation, press **Delete**. |
| **Clean up leftover files** | Removes files of documents that are no longer in the list, for example after an interrupted run, and their vectors. |
| **Copy to all databases** | Shown when PostgreSQL is on and some documents are only in Pinecone. Adds them to PostgreSQL from their saved summaries. |
| **Delete everything** | Type `DELETE` to confirm. Empties this app's Pinecone namespace and PostgreSQL table (the index and table are kept) and removes all saved data. |

Deleting a document removes:
- its vectors in Pinecone and PostgreSQL
- its summaries and evidences
- its page text and findings
- every marketing foundation it is part of
- its entry in the document list

The **Page summaries** tab also has a **Delete this document** button for the document shown.

- A document can only be deleted while every database holding its vectors is connected. Otherwise old vectors would
  stay and still turn up in answers. For example, a document stored in PostgreSQL cannot be deleted while PostgreSQL is
  switched off or down. Documents read with **Direct to foundation** can always be deleted.
- The databases are cleaned first. If that fails, the local files are kept, so you can simply try again.
- To read a document again from scratch, for example a PDF processed before Docling was added, delete it and upload it
  again.

## Files

| File | Role |
|---|---|
| `pdf_agent/document_reader.py` | Reads any supported file into labelled pages with Docling, OCR and the second check. |
| `pdf_agent/pdf_loader.py` | `Page` (number, text, label) and the document id (a hash of the file). |
| `pdf_agent/llm.py` | Every LLM call: summary with evidences, plain summary, image description, structured JSON, streamed answers. Ollama directly, or Claude / OpenAI / Gemini through LangChain with retries and an optional fallback. Embeddings (always Ollama). `ServerOCR` for OCR on another server. |
| `pdf_agent/chunker.py` | Splits each summary into overlapping, sentence-aligned chunks. |
| `pdf_agent/vector_store.py` | Pinecone index creation, upsert, query, delete one document, delete all; `VectorStores` writes to every database in use and searches one. |
| `pdf_agent/pg_store.py` | `PgVectorStore`: the same methods on a PostgreSQL table with pgvector. |
| `.streamlit/config.toml` | The app's look: light theme, white background, blue buttons. |
| `docker-compose.yml` | A local PostgreSQL 17 with pgvector on port 5433. |
| `pdf_agent/pipeline.py` | Ingestion (`ingest_document`), evidences (`load_evidence`), retrieval, the direct flow, copying to new databases (`copy_to_stores`) and deleting documents. |
| `pdf_agent/foundation.py` | Marketing foundation: sections, evidence request and checks, extraction, sources. |
| `pdf_agent/audience.py` | Decides B2B or B2C with the LLM from the documents ("Detect with AI"). |
| `pdf_agent/config.py` | Settings read from `.env`. |
| `app.py` | Streamlit UI: upload and process, page summaries, marketing foundation, ask, manage documents. |
| `pipeline_walkthrough.ipynb` | Runs every step on the files in `inputs/` and shows what each produces. Uses `data/notebook/` and its own Pinecone namespace, so the app's documents are not touched. Pinecone only. |

### Data on disk

| Path | Content |
|---|---|
| `data/documents.json` | The list of documents: file name, pages, status, flow, stores |
| `data/cache/<doc_id>.json` | Per page: summary, evidences, label, chunks, stored, stores |
| `data/foundation/<doc_id>.pages.json` | The page text and labels from step 1 |
| `data/foundation/<doc_id>.read.json` | How the file was read: reader, OCR, seconds, counts (shown in **Extracted text**) |
| `data/foundation/<doc_id>.<mode>.findings.json` | Findings for pages read without evidences, cached per batch |
| `data/foundation/<doc_ids>.<mode>.result.json` | A finished marketing foundation |
| `data/foundation/<doc_ids>.audience.json` | The AI's B2B / B2C decision with its reasons |

## What changed

| Change | Before | Now |
|---|---|---|
| File types | PDF only | PDF, Word, PowerPoint, Excel, images, HTML, CSV, Markdown, text |
| Reader | PyMuPDF text layer | Docling, OCR and a second check (`document_reader.py`) |
| Tables | Loose lines of text | Markdown tables, header repeated when split |
| Scanned pages and text in pictures | Skipped | Read with OCR |
| PowerPoint charts and speaker notes | Not read | Read |
| Places in the document | "page N" | Labels such as "slide 3" or "sheet 2" in summaries, vectors, answers and sources |
| Summary step | Summary only | Summary plus up to 10 evidences per page, in one LLM call, saved in the same JSON entry |
| Foundation | Always read every page again | Uses saved evidences; reads only pages without them |
| OCR | RapidOCR on this PC only | Flag `OCR_ON_SERVER` to use a vision model on another Ollama server |
| Deleting | One document at a time, in **Page summaries** | **Manage documents** tab: several at once, leftovers, everything; safe when Pinecone is down |
| Vector databases | Pinecone only | Pinecone, plus PostgreSQL with pgvector (flag `PGVECTOR_ENABLED`); search from either |
| B2B or B2C | Chosen by hand | **Detect with AI** (default), with reasons and quotes; choosing by hand still works |
| Seeing the extraction | Not possible in the app | **Extracted text** section in **Upload & process**: each page's final text, counts, how it was read, downloads, read-only option |
| LLM | Ollama only | Ollama by default, or Claude, OpenAI or Gemini through LangChain (`LLM_PROVIDER`), with retries and an optional fallback to Ollama; embeddings stay on Ollama |
| Ingestion function | `ingest_pdf` | `ingest_document`; `extract_pages` removed |
| Notebook | Its own copy of the reader | Uses the app's reader and evidences |
| Bug fix | Deleting a document could remove another document's files with a similar name | Exact document ids only |

**Documents already in the app** keep their summaries and vectors. Their pages have no evidences, so the foundation reads
those pages as before. To get Docling text and evidences, delete the document and upload it again.

More detail on the reader: [README_DOCUMENT_READING.md](README_DOCUMENT_READING.md).

## Timing

Speed depends on your machine and model. On a typical GPU, `llama3.1` (8B) takes a few seconds per page for the summary
and evidences, so 150 pages takes roughly 5–15 minutes. On CPU only it can be much slower; a smaller model such as
`llama3.2:3b` or `qwen2.5:3b` is faster. Reading with Docling adds a few seconds per document, plus up to a minute for
the first file while models load. Image descriptions take about a minute per picture, which is why they are off by
default.

## Other methods

This project summarises each page and embeds the summaries. Below are other ways to build a document question-answering
agent, with what they trade off. None of these are implemented here; each notes where the change would go.

### What to embed

| Method | How it works | Good for | Downside |
|---|---|---|---|
| **Summaries per page** (this project) | LLM summarises each page; summaries are chunked and embedded. | Broad questions ("what is chapter 3 about?"); small index. | Slow ingestion; exact figures, names and quotes can be lost in the summary. |
| **Raw text chunks** | Embed the page text directly, no LLM at ingestion. | Fast ingestion; exact facts and quotes. | Larger index; chunks can be noisy (headers, footers, tables). |
| **Both (hybrid)** | Store summaries and raw chunks, tagged by `type` in metadata. Retrieve from both. | Best answer quality. | Roughly twice the vectors. |
| **Hierarchical** | Embed summaries to find the right pages, then send those pages' full text to the LLM. | Precise answers with good page targeting. | Larger prompts at question time. |

To embed raw text instead of (or as well as) summaries, change `ingest_document` in `pdf_agent/pipeline.py` to call
`chunk_text(page.text, ...)` instead of chunking `summary`.

### Reading documents

| Method | Library | When to use |
|---|---|---|
| Structured conversion with OCR (this project) | `docling` + `rapidocr` | Every format; keeps tables, headings, charts and notes. |
| Text layer only | `PyMuPDF` | Plain digital PDFs when speed matters most. |
| Other converters | `unstructured`, `marker` | Alternatives to Docling for Markdown conversion. |
| Vision model per page | Ollama vision models given a page image | Handwriting and complex diagrams. Much slower. |

Changes go in `pdf_agent/document_reader.py`; `read_document` must still return pages with `number`, `text` and `label`.

### Vector store

| Store | Where it runs | Notes |
|---|---|---|
| Pinecone (this project) | Cloud | Managed; needs an API key and internet. |
| Chroma | Local (embedded) | `pip install chromadb`; no account, data on disk. Fully offline with Ollama. |
| FAISS | Local (in memory, saved to file) | Very fast; you manage metadata and deletes yourself. |
| Qdrant | Local (Docker) or cloud | Good metadata filtering. |
| pgvector (this project, optional) | PostgreSQL | Next to Pinecone; see "PostgreSQL (pgvector)" above. |

A replacement needs the same methods as `PineconeStore` in `pdf_agent/vector_store.py`: create index, upsert, query
(with an optional `doc_id` filter), delete by document and delete all.

### Language model

| Option | Notes |
|---|---|
| Ollama, local (this project) | Free, private, no internet needed. Speed depends on your hardware. |
| Hosted API: Claude, OpenAI, Gemini (built in, `LLM_PROVIDER`) | Much faster and usually better summaries and answers; paid per token, and the document leaves your machine. See "Choosing the LLM". |
| Long-context model, no retrieval | Send the whole document (or large sections) in one prompt. Simple and good for whole-document questions, but costly per question and limited by the model's context window. |

Another LangChain provider (Mistral, Bedrock, ...) is added in `pdf_agent/llm.py` and `PROVIDERS` in
`pdf_agent/config.py`. Embeddings stay on Ollama; if you change the embedding model you must re-index, because the
vector dimension changes.

### Better retrieval

- **Hybrid search**: combine vector search with keyword search (BM25, for example `rank_bm25`) so exact terms such as
  part numbers or names are found.
- **Re-ranking**: retrieve more chunks (for example `top_k=20`), then re-order them with a cross-encoder such as
  `bge-reranker` and keep the best 5–6.
- **Query rewriting**: ask the LLM to rephrase the question, or generate several versions, before embedding it.
- **Metadata filters**: restrict a search to a page range or one document using the `page`, `label` and `doc_id`
  metadata already stored on each vector.
