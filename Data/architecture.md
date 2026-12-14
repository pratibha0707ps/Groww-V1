# Architecture — Groww MF FAQ Assistant (HDFC Mutual Fund)

Based on: `Data/PRD.md`
Status: Draft v1 for review

---

## 1. Overview

The system is a **Retrieval-Augmented Generation (RAG)** assistant split into two halves:

1. **Offline indexing pipeline** (run on a laptop, not on Vercel)
   `Loading → Chunking → Embedding → Vector store`
   It produces a ready-made ChromaDB index that is committed with the app.

2. **Online query pipeline** (runs on Vercel)
   `Guards → Scheme & intent detection → Retrieval → Answer (Groq) → Output checks → UI`

Keeping the heavy work offline is what makes the app small enough for Vercel. At request time the server embeds only the user's question and reads the prebuilt index.

```mermaid
flowchart LR
  subgraph OFFLINE["Offline indexing (scripts/build_index.py)"]
    S[sources.yaml<br/>19 URLs] --> L[Phase 1<br/>Loading]
    L --> R[(storage/raw/*.json)]
    R --> C[Phase 2<br/>Chunking]
    C --> CH[(storage/chunks.jsonl)]
    CH --> E[Phase 3<br/>Embedding<br/>all-MiniLM-L6-v2 ONNX]
    E --> V[Phase 4<br/>Vector store]
    V --> DB[(storage/chroma/)]
  end

  subgraph ONLINE["Online query (Vercel)"]
    U[Chat UI<br/>Phase 9] -->|POST /api/chat| API[FastAPI<br/>Phase 8]
    API --> G[Phase 6<br/>Input guards]
    G -->|blocked / refused| API
    G --> RT[Phase 5<br/>Retrieval]
    RT --> DB
    RT --> A[Phase 7<br/>Answer via Groq]
    A --> OG[Output checks]
    OG --> API --> U
  end
```

---

## 2. Tech stack

| Layer | Choice | Why |
|-------|--------|-----|
| Language | Python 3.12 | Matches the RAG libraries; Vercel Python runtime |
| Loading | `httpx`, `beautifulsoup4`, `pypdf` | HTML pages, embedded page JSON, PDF factsheets |
| Embeddings | **all-MiniLM-L6-v2**, quantized ONNX build (~23 MB), run with `onnxruntime` + `tokenizers` and wrapped as a ChromaDB embedding function | Same model as the doc asks for, with **no PyTorch** and a 4× smaller model file, so the bundle fits Vercel |
| Vector DB | **ChromaDB** (`PersistentClient`, cosine distance) | Required by the doc |
| Fuzzy matching | `rapidfuzz` | Scheme names with typos or different capitalisation |
| LLM | **Groq**, `qwen/qwen3.8-27b`, temperature 0 | Required by the doc |
| API | FastAPI (one serverless function) | Simple and fast; works on Vercel |
| UI | Static HTML + CSS + vanilla JS | No build step; served by Vercel as static files |
| Tests | `pytest` | Guards, resolver, formatter, API |

Two requirement files keep the deployed bundle small:
- `requirements.txt` — **runtime only** (FastAPI, chromadb, onnxruntime, groq, rapidfuzz, pydantic)
- `requirements-build.txt` — runtime **plus** loading tools (httpx, bs4, pypdf) used only offline

---

## 3. Project structure

```
BuildHour29/
├── Problemstatement.txt
├── Data/                      # project documents
│   ├── PRD.md
│   ├── architecture.md
│   └── Implementation.md
├── config/
│   ├── sources.yaml           # the 19 URLs + metadata (single source of truth)
│   └── schemes.yaml           # scheme names, aliases, old names, factsheet + page URLs
├── mfbot/                     # application package
│   ├── config.py              # settings from env (.env)
│   ├── loading/               # Phase 1
│   │   ├── fetch.py           # download HTML / PDF (no link following)
│   │   ├── groww.py           # Groww page parser (embedded JSON + visible text)
│   │   ├── html_text.py       # generic HTML → clean text with headings
│   │   └── pdf_text.py        # PDF → text
│   ├── chunking/              # Phase 2
│   │   └── chunker.py
│   ├── embedding/             # Phase 3
│   │   └── embedder.py
│   ├── vectorstore/           # Phase 4
│   │   └── store.py
│   ├── retrieval/             # Phase 5
│   │   ├── scheme_resolver.py # fuzzy scheme detection
│   │   ├── intent.py          # which fact is being asked
│   │   └── retriever.py
│   ├── guards/                # Phase 6
│   │   ├── pii.py
│   │   ├── advice.py
│   │   ├── performance.py
│   │   └── output_checks.py
│   ├── answer/                # Phase 7
│   │   ├── prompts.py
│   │   ├── llm.py             # Groq client
│   │   └── formatter.py       # ≤3 sentences, one link, "Last updated"
│   └── pipeline.py            # ties Phases 5–7 together: ask(question) -> Response
├── app.py                     # entrypoint: exposes the FastAPI app (Vercel + uvicorn)
├── public/                    # Phase 9 — chat UI
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── scripts/
│   ├── build_index.py         # runs Phases 1–4 end to end
│   ├── ask.py                 # CLI: ask a question locally
│   └── make_sample_qa.py      # writes docs/sample_qa.md (Phase 10)
├── storage/                   # generated artifacts
│   ├── raw/                   # one JSON per loaded source
│   ├── chunks.jsonl
│   ├── chroma/                # persisted Chroma index (committed)
│   └── models/all-MiniLM-L6-v2/  # ONNX model files (committed)
├── docs/
│   ├── sources.md             # source list (deliverable)
│   ├── sample_qa.md           # 5–10 Q&As (deliverable)
│   └── disclaimer.md          # UI disclaimer (deliverable)
├── tests/
├── .env.example
├── requirements.txt
├── requirements-build.txt
├── vercel.json
└── README.md
```

> Generated files live in `storage/`, not `data/`. A `data/` folder next to `Data/` would clash on macOS and Windows, which ignore filename case.

---

## 4. Offline indexing pipeline

### Phase 1 — Loading (`mfbot/loading`)

**Input:** `config/sources.yaml`

```yaml
- id: G2
  url: https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth
  publisher: Groww
  official: false
  kind: groww_scheme        # groww_scheme | groww_amc | html | pdf
  scheme: hdfc_large_cap    # or "all"
  title: HDFC Large Cap Fund Direct Growth (Groww)
```

**Behaviour**
- Fetch **only** the listed URLs, with a browser-like User-Agent, a timeout and 2 retries. **No crawling** — links inside pages are ignored.
- Pick a parser by `kind`:
  - `groww_scheme` / `groww_amc`: Groww pages are rendered by JavaScript, so the parser reads the page's embedded JSON (`<script id="__NEXT_DATA__">`) for structured fields (expense ratio, exit load, min SIP, lock-in, riskometer, benchmark, fund managers, category) and also keeps the visible text.
  - `html`: strip nav/footer/scripts, keep headings, paragraphs, lists and tables as text.
  - `pdf`: extract text page by page with `pypdf`.
- Return returns or NAV figures are **dropped** at load time where they're clearly marked (performance tables), so they can't leak into answers.

**Output:** `storage/raw/<id>.json`

```json
{
  "id": "G2", "url": "...", "title": "...", "publisher": "Groww",
  "official": false, "scheme": "hdfc_large_cap",
  "loaded_at": "2026-12-14",
  "fields": {"expense_ratio": "...", "exit_load": "...", "fund_managers": ["...", "..."]},
  "sections": [{"heading": "Exit load", "text": "..."}]
}
```

A run report prints which sources succeeded, failed, or came back nearly empty.

### Phase 2 — Chunking (`mfbot/chunking`)

**Strategy: structure-aware chunks with a context header.**

Facts like "exit load" or "minimum SIP" are short and live under clear headings. Fixed-size chunks would mix several facts together and weaken retrieval, so:

1. **Fact chunks** — each structured field becomes its own small chunk, written as a full sentence:
   `HDFC Mid Cap Fund (Direct Growth) — Exit load: 1.00% if redeemed within 1 year of allotment; nil after 1 year.`
   - `fund_managers` is **one chunk listing every manager**, so answers never stop at the first name.
2. **Section chunks** — each heading section from HTML/PDF becomes a chunk. Sections longer than ~800 characters are split on paragraph, then sentence boundaries, with ~100 characters of overlap.
3. **Context header** — every chunk text starts with `[<Scheme name> | <Section> | <Publisher>]`. This tells the embedding model which scheme the text belongs to, so a question about the Mid Cap exit load doesn't match the Large Cap one.
4. Chunks under ~40 characters or that are mostly numbers (tables of returns) are dropped.

All-MiniLM-L6-v2 reads at most 256 tokens, so ~800 characters keeps every chunk inside the model's window.

**Chunk record** (`storage/chunks.jsonl`)

```json
{"chunk_id": "G2-f-exit_load", "source_id": "G2", "text": "[HDFC Large Cap Fund | Exit load | Groww] ...",
 "scheme": "hdfc_large_cap", "topic": "exit_load", "url": "...", "title": "...",
 "publisher": "Groww", "official": false, "loaded_at": "2026-12-14"}
```

`topic` comes from the field name or from heading keywords, one of: `expense_ratio, exit_load, min_investment, lock_in, tax, riskometer, benchmark, fund_manager, category, statements, general`.

### Phase 3 — Embedding (`mfbot/embedding`)

- Model: **all-MiniLM-L6-v2**, 384-dimensional vectors, **quantized (int8) ONNX** build (~23 MB instead of ~90 MB). Results for short fact questions are nearly identical to the full-precision model.
- Run with `onnxruntime` + `tokenizers`: tokenize → model → mean pooling → L2 normalise (the same steps sentence-transformers uses). Wrapped as a ChromaDB `EmbeddingFunction` so Chroma uses it directly.
- The model files (`model.onnx`, `tokenizer.json`) are saved to `storage/models/all-MiniLM-L6-v2/` once and loaded from there, so neither indexing nor the server downloads anything at runtime.
- `Embedder.embed(texts) -> list[list[float]]`, batched (batch size 32), vectors normalised.
- The same `Embedder` is used offline (documents) and online (the user's query), so both sides always match.

### Phase 4 — Vector store (`mfbot/vectorstore`)

- `chromadb.PersistentClient(path="storage/chroma")`, one collection `hdfc_mf_faq`, **cosine** distance.
- Each record stores the chunk's `id`, `text`, embedding and all metadata (scheme, topic, url, official, loaded_at…).
- Rebuilt from scratch on every `build_index.py` run, so there are no stale chunks.
- `store.query(vector, k, where=...)` returns chunks with similarity scores.
- **On Vercel** the deployed filesystem is read-only, so on cold start the index folder is copied to `/tmp/chroma` and opened from there.

---

## 5. Online query pipeline

```mermaid
sequenceDiagram
  participant UI
  participant API as FastAPI /api/chat
  participant G as Guards
  participant R as Retrieval
  participant LLM as Groq qwen3.8-27b
  UI->>API: {question}
  API->>G: check input
  alt PII found
    G-->>API: blocked (no LLM call, nothing stored)
  else advice / performance
    G-->>API: refusal + educational or factsheet link
  else factual
    G->>R: question
    R->>R: resolve scheme (fuzzy) + intent
    R->>R: Chroma search + rerank
    alt no scheme for a scheme-specific fact
      R-->>API: clarify ("Which scheme?")
    else nothing relevant
      R-->>API: not_found + scheme page link
    else
      R->>LLM: question + top chunks
      LLM-->>R: {answer, source_id}
      R->>G: output checks
      G-->>API: final answer
    end
  end
  API-->>UI: JSON response
```

### Phase 5 — Retrieval (`mfbot/retrieval`)

1. **Scheme resolver** (`scheme_resolver.py`)
   - Normalise the question: lower-case, drop punctuation, collapse spaces, join split words (`mid cap` → `midcap`).
   - Compare n-grams of the question against every alias in `config/schemes.yaml` with `rapidfuzz` (token-set ratio, threshold ≈ 85).
   - Aliases include short forms, common typos and **old names**:

     | Scheme | Example aliases |
     |--------|-----------------|
     | hdfc_large_cap | large cap, largecap, hdfc top 100, top100 |
     | hdfc_flexi_cap | flexi cap, flexicap, flexy cap, hdfc equity fund |
     | hdfc_elss | elss, tax saver, taxsaver, hdfc tax saver, 80c fund |
     | hdfc_mid_cap | mid cap, midcap, mid cap opportunities |
   - Returns one scheme, several (if the user names two), or none.

2. **Intent detection** (`intent.py`) — keyword/synonym map to the same `topic` labels used at chunking time, e.g. `ter|expense|charges|fees → expense_ratio`, `lock|locked|80c → lock_in`, `manager|who manages → fund_manager`, `statement|capital gain|cas → statements`.

3. **Search** (`retriever.py`)
   - Embed the question.
   - Query Chroma for the top **k = 8** with a metadata filter: `scheme ∈ {resolved scheme, "all"}`. With no scheme resolved, search everything.
   - **Rerank:** `score = similarity + 0.15 if topic matches intent + 0.05 if official source`.
   - Keep the top **3** chunks for the LLM. If the best score is below a threshold (≈ 0.35), return `not_found`.
   - If the intent is scheme-specific (exit load, TER…) but no scheme was resolved, return `clarify`.

4. **Citation choice:** the cited link is the chunk the LLM says it used. If both a Groww chunk and an official chunk state the same fact, the official one is preferred.

### Phase 6 — Guards (`mfbot/guards`)

Run **before** retrieval (input guards) and **after** the LLM (output checks). Input guards are plain rules, with no LLM call, so they are fast, free and predictable.

| Guard | Detects | Response |
|-------|---------|----------|
| **PII** (`pii.py`) | PAN `[A-Z]{5}\d{4}[A-Z]`; Aadhaar (12 digits, optionally spaced); Indian mobile (`(\+91)?[6-9]\d{9}`); emails; OTP wording + 4–8 digits; long account/folio numbers (9–18 digits) | `blocked`: "Please don't share personal details like PAN, Aadhaar, phone, email, OTP or account numbers. I can only answer general scheme facts." The message is not sent to the LLM, logged or stored. |
| **Advice** (`advice.py`) | "should I", "is it good/worth", "which is better/best", "recommend", "buy/sell/switch/redeem now", "how much should I invest", "my portfolio" | `refusal` + SEBI investor education link |
| **Performance** (`performance.py`) | returns, CAGR, "how much will I earn", NAV growth, "beat the market", "compare returns" | `refusal` + that scheme's **official factsheet** link (or the scheme page if none was named) |
| **Output checks** (`output_checks.py`) | LLM text with URLs, advice words, % return claims, > 3 sentences | Strip URLs, trim to 3 sentences, and fall back to a quote from the top chunk if the answer still fails |

### Phase 7 — Answer (`mfbot/answer`)

**Prompt rules (system prompt, `prompts.py`)**
- Answer **only** from the numbered context chunks; if they don't contain the answer, return `"found": false`.
- At most 3 sentences, plain and neutral. Quote numbers exactly.
- No advice, no opinions, no returns, no comparisons.
- When listing fund managers, list **all** names in the context.
- Don't include links; the app adds the citation.
- Reply as JSON: `{"answer": "...", "source_id": "<chunk_id>", "found": true}`

**Groq call (`llm.py`)**
- Model `qwen/qwen3.8-27b` (from env `GROQ_MODEL`), `temperature=0`, JSON response format, ~300 max tokens, 15 s timeout, 1 retry.
- Qwen models can emit a reasoning ("thinking") block; it is hidden through Groq's reasoning settings where supported and any `<think>…</think>` text is stripped before parsing.
- If Groq fails or the key is missing, an **extractive fallback** answers with the top chunk's first sentences, so the demo never breaks.

**Formatter (`formatter.py`)** builds the final reply:
```
<answer, ≤ 3 sentences>
Source: <title> — <url>
Last updated from sources: <loaded_at of the cited source>
```

### Response contract (shared by Phases 7–9)

```json
{
  "type": "answer | refusal | blocked | clarify | not_found",
  "answer": "HDFC ELSS Tax Saver has a lock-in period of 3 years ...",
  "source": {"title": "HDFC ELSS Tax Saver - Direct Plan", "url": "https://www.hdfcfund.com/..."},
  "last_updated": "2026-12-14",
  "scheme": "hdfc_elss",
  "topic": "lock_in"
}
```
`source` is always present: the cited page for answers, the educational or factsheet link for refusals, and a scheme page for `clarify` / `not_found`. It is `null` only for `blocked`.

---

## 6. API (Phase 8)

FastAPI app in `mfbot/server.py`, exposed as `app` by the root `app.py`, which Vercel's zero-config FastAPI support detects and runs as one function. *(Originally planned as `api/index.py`; moved in Phase 10 to match Vercel's current entrypoint rules.)*

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/chat` | Body `{"question": "..."}` (1–500 chars) → response contract above |
| `GET` | `/api/health` | `{"status": "ok", "chunks": <n>, "model": "..."}` |
| `GET` | `/api/meta` | Example questions, scheme list, disclaimer text, sources |

- The Chroma collection and embedder are loaded once per warm instance (module-level cache).
- Request bodies are **never logged**. Errors return a generic message.
- Simple per-IP rate limit (e.g. 20 requests/minute, in memory) to protect the Groq key.
- CORS limited to the app's own origin.

## 7. Chat UI (Phase 9)

- `public/index.html` + `styles.css` + `app.js`, no framework and no build step.
- **Layout:** header (logo, title "HDFC MF Facts", "Facts-only" badge) → scrolling conversation → **input bar fixed at the bottom** → disclaimer footer. Same pattern as Claude / ChatGPT.
- **Empty state:** welcome line, 3 example question chips, and the note "Facts-only. No investment advice."
- **Message styles:** user bubble right; answers as cards with the source link and "Last updated" line; refusals and PII notices in a muted info style.
- **Look:** Groww-style green accent (`#00D09C`), white surfaces, dark text, Inter / system font, rounded cards, subtle shadows; works on mobile.
- Typing indicator while waiting; Enter to send, Shift+Enter for a new line; input disabled while a request is running.
- Conversation lives only in the page (no storage); refreshing clears it.

---

## 8. Configuration

`.env` (copied from `.env.example`, never committed):

| Variable | Default | Purpose |
|----------|---------|---------|
| `GROQ_API_KEY` | — | Groq key from https://console.groq.com/keys |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | LLM model |
| `TOP_K` | `8` | Chunks fetched from Chroma |
| `CONTEXT_CHUNKS` | `3` | Chunks passed to the LLM |
| `MIN_SCORE` | `0.35` | Below this → `not_found` |
| `CHROMA_PATH` | `storage/chroma` | Index location |

## 9. Deployment (Vercel)

- Vercel detects FastAPI from `requirements.txt` and loads `app` from the root `app.py`; all routes (API + UI) go to it. `vercel.json` only sets `excludeFiles` and function limits.
- Committed with the repo: `storage/chroma/` (a few MB) and `storage/models/` (quantized model, ~23 MB).
- Excluded from the function bundle: `scripts/`, `tests/`, `storage/raw/`, `Data/`, `docs/`.
- Runtime installs only `requirements.txt` — **no PyTorch, no sentence-transformers**.
- Environment variables set in the Vercel dashboard: `GROQ_API_KEY`, `GROQ_MODEL`.
- Cold start: copy `storage/chroma` → `/tmp/chroma`, load model and collection once.

### Size budget (Vercel Python limit: 500 MB uncompressed)

| Part | Measured / expected |
|------|---------------------|
| Runtime packages (`requirements.txt`; ChromaDB pulls in kubernetes, grpc, onnxruntime, numpy…) | ~394 MB (measured) |
| Quantized all-MiniLM-L6-v2 | ~23 MB |
| Chroma index + app code + UI | < 10 MB |
| **Total** | **~425 MB** (≈ 75 MB headroom) |

- `scripts/check_bundle_size.py` installs the runtime requirements into a temp folder and reports the total before every deploy.
- **Fallback if Vercel still rejects the size:** set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` (Large Functions, up to 5 GB, beta), or deploy the same code unchanged to Render / Hugging Face Spaces.

## 10. Testing

| Level | What |
|-------|------|
| Unit | PII regexes (positive and negative cases), advice/performance detectors, scheme resolver (typos, case, old names), formatter (≤3 sentences, one link, date line) |
| Retrieval | For each scheme × topic, the expected chunk is in the top 3 |
| Answer | With the LLM mocked: JSON parsing, fallback path, all fund managers listed |
| API | `/api/chat` returns the response contract for answer / refusal / blocked / clarify |
| Demo (Phase 10) | `make_sample_qa.py` runs 10 questions end to end and writes `docs/sample_qa.md` |

## 11. Phase map

| Phase | Name | Main files | Output |
|-------|------|-----------|--------|
| 0 | Project skeleton | folders, `config/`, `.env.example`, requirement files | Runnable empty package |
| 1 | Loading | `mfbot/loading/*` | `storage/raw/*.json` |
| 2 | Chunking | `mfbot/chunking/chunker.py` | `storage/chunks.jsonl` |
| 3 | Embedding | `mfbot/embedding/embedder.py` | Vectors (ONNX model in `storage/models/`) |
| 4 | Vector store | `mfbot/vectorstore/store.py`, `scripts/build_index.py` | `storage/chroma/` |
| 5 | Retrieval | `mfbot/retrieval/*` | Top chunks for a question |
| 6 | Guards | `mfbot/guards/*` | Block / refuse / pass decisions |
| 7 | Answer | `mfbot/answer/*`, `mfbot/pipeline.py` | Final formatted answer |
| 8 | API | `mfbot/server.py` (+ root `app.py`) | `/api/chat`, `/api/health`, `/api/meta` |
| 9 | Chat UI | `public/*` | Chat interface |
| 10 | Demo pass | `scripts/make_sample_qa.py`, `docs/*`, `README.md` | Deliverables + deploy check |
