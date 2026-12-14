# Implementation Plan — Groww MF FAQ Assistant (HDFC Mutual Fund)

Based on: `Data/PRD.md` and `Data/architecture.md`
Status: Draft v1 for review

Each phase is built, tested and reviewed on its own before the next one starts. Every phase ends with a **Done when** checklist; a phase isn't finished until every box is ticked.

| Phase | Name | Runs where | Depends on |
|-------|------|-----------|------------|
| 0 | Project skeleton | Local | — |
| 1 | Loading | Local (needs internet) | 0 |
| 2 | Chunking | Local | 1 |
| 3 | Embedding | Local | 0 |
| 4 | Vector store | Local | 2, 3 |
| 5 | Retrieval | Local + Vercel | 4 |
| 6 | Guards | Local + Vercel | 0 |
| 7 | Answer | Local + Vercel (needs Groq key) | 5, 6 |
| 8 | API | Local + Vercel | 7 |
| 9 | Chat UI | Browser | 8 |
| 10 | Demo pass | Local + Vercel | 0–9 |

---

## Phase 0 — Project skeleton

**Goal:** an empty but runnable project with config, settings and folder layout in place.

### Tasks
1. Create the folder structure from `architecture.md` §3, with an empty `__init__.py` in every `mfbot/` subpackage.
2. `config/sources.yaml` — all 19 sources from PRD §5 with `id, url, publisher, official, kind, scheme, title`.
   - `kind`: `groww_amc` (G1), `groww_scheme` (G2–G5), `html` (O1–O4, O9–O14), `pdf` (O5–O8).
   - `scheme`: `hdfc_large_cap | hdfc_flexi_cap | hdfc_elss | hdfc_mid_cap | all`.
3. `config/schemes.yaml` — per scheme: `key`, `display_name`, `aliases` (incl. typos and old names), `official_page` (O1–O4), `factsheet` (O5–O8), `groww_page` (G2–G5).
4. `mfbot/config.py` — a `Settings` object read from environment / `.env` (`GROQ_API_KEY`, `GROQ_MODEL`, `TOP_K`, `CONTEXT_CHUNKS`, `MIN_SCORE`, `CHROMA_PATH`) plus helpers `load_sources()` and `load_schemes()`.
5. `.env.example` with every variable and a placeholder key; `.gitignore` covering `.env`, `__pycache__/`, `.venv/`, `storage/raw/`.
6. `requirements.txt` (runtime) and `requirements-build.txt` (`-r requirements.txt` + loading tools + pytest).
7. `README.md` stub with setup steps.
8. `tests/test_config.py`.

### Done when
- [x] `pip install -r requirements-build.txt` succeeds in a fresh virtualenv.
- [x] `python -c "from mfbot.config import settings, load_sources; print(len(load_sources()))"` prints `19`.
- [x] Every scheme in `sources.yaml` exists in `schemes.yaml`.
- [x] `pytest` passes (9 tests).

---

## Phase 1 — Loading

**Goal:** download each of the 19 URLs once and save clean, structured text per source.

### Files
`mfbot/loading/fetch.py`, `groww.py`, `html_text.py`, `pdf_text.py`, `mfbot/loading/__init__.py` (exposes `load_all()`), `scripts/load.py`.

### Tasks
1. **`fetch.py`** — `fetch(url) -> (bytes, content_type)` using `httpx` with a browser User-Agent, 20 s timeout, 2 retries with backoff. Only the exact URL is requested; redirects are allowed, links are never followed.
2. **`groww.py`** — parse Groww pages:
   - Read `<script id="__NEXT_DATA__">` JSON and walk it for scheme fields: `expense_ratio`, `exit_load`, `min_sip`, `min_lumpsum`, `lock_in`, `riskometer`, `benchmark`, `fund_managers` (**list of every name**), `category`, `fund_size`, `launch_date`.
   - Field names in the JSON can change, so lookups are by a list of candidate keys plus a recursive search; any field not found is left out rather than guessed.
   - Also keep the visible text sections (e.g. "Exit load, stamp duty and tax", "Fund management").
   - **Drop** return / NAV / CAGR values and return-calculator text.
   - AMC page (G1): keep the AMC overview text only.
3. **`html_text.py`** — BeautifulSoup: remove `script, style, nav, header, footer, form, noscript`; walk headings (`h1–h4`) and group the following paragraphs, list items and table rows into `{heading, text}` sections; collapse whitespace.
4. **`pdf_text.py`** — `pypdf` text per page; split into sections by known factsheet labels (`Category of Scheme`, `Fund Manager`, `Inception Date`, `Benchmark`, `Exit Load`, `Riskometer`…); drop performance tables.
5. **`load_all()`** — for each source: fetch → parse by `kind` → write `storage/raw/<id>.json` (schema in `architecture.md` §4) with `loaded_at` = today. One failing source doesn't stop the others.
6. **Run report** — table of `id | status | sections | fields | chars`; warn when a source has under 300 characters.
7. **Offline fixtures** — save one small sample of each kind (Groww, HTML, PDF) to `tests/fixtures/` so parsers can be tested without internet.
8. `tests/test_loading.py` — parsers on fixtures: fields extracted, all fund managers kept, returns dropped.

### Run
```bash
python scripts/load.py
```

### Done when
- [x] `storage/raw/` has 19 JSON files — 19 ok, 0 errors (built from browser snapshots, 14 Dec 2026).
- [x] Each Groww scheme file has `expense_ratio`, `exit_load`, `min_sip`, `riskometer`, `benchmark` and the **full** `fund_managers` list (12 fields each).
- [x] No return percentages survive parsing (fixture tests: Groww JSON, HTML tables, PDF performance pages).
- [x] Parser tests pass offline (38 Phase 1 tests).

### What the real pages showed (14 Dec 2026)
- **Groww `nfo_risk` is stale** (e.g. "Moderately High" for Large Cap) — the current level is in `return_stats[0].risk` ("Very High"). The parser reads that single value.
- **Groww `fund_manager` is stale** (a single, former manager). The full current list is in `fund_manager_details`; the parser uses the list and ignores the string.
- **Managers differ between sources:** Groww lists e.g. Rahul Baijal, Bhagyesh Kagalkar, Gopal Agrawal for Large Cap; HDFC's own page and factsheet list Rahul Baijal + Dhruv Muchhal (overseas). Answers cite the official source; noted in README known limits.
- **AMFI's CAS page** (`amfiindia.com/.../cas.html`) now returns "not available"; source **O12** was replaced with HDFC MF's official CAS FAQ page.
- **Factsheet PDFs** don't expose text in Chrome's PDF viewer; their Fund Facts sections were extracted separately.

### Browser snapshots (`storage/snapshots/`)
Groww renders with JavaScript and some environments can't reach the sites, so every source was also captured in a real browser into small snapshot files (`.json` for Groww fact fields, `.txt` for page text), with NAV/returns/performance left out. `python scripts/load.py --from-snapshots` rebuilds `storage/raw/` from them with no network. `python scripts/load.py` (live) remains the way to refresh data later.

**Debugging tip:** `python scripts/load.py --save-html` keeps each downloaded page in `storage/raw/originals/`. If a Groww page reports few fields, the JSON keys may have changed — update `FIELD_KEYS` in `mfbot/loading/groww.py`.

---

## Phase 2 — Chunking

**Goal:** turn raw documents into small, self-describing chunks.

### Files
`mfbot/chunking/chunker.py`, `scripts/chunk.py`, `tests/test_chunking.py`.

### Tasks
1. **Fact chunks** — for each `fields` entry, write one sentence:
   `"[HDFC Mid Cap Fund | Exit load | Groww] HDFC Mid Cap Fund (Direct Growth) exit load: <value>."`
   - `fund_managers` → one chunk: `"... fund managers: A, B and C."`
   - `chunk_id = <source_id>-f-<field>`.
2. **Section chunks** — for each section: prefix the context header; if longer than 800 characters, split on paragraphs, then sentences, with ~100 characters overlap. `chunk_id = <source_id>-s-<n>`.
3. **Topic tagging** — `topic` from field name, else from heading/text keywords (map shared with Phase 5 intent detection, kept in one module `mfbot/topics.py`).
4. **Filters** — drop chunks under 40 characters, chunks that are mostly digits, and exact duplicates.
5. Copy metadata from the raw doc onto every chunk (`scheme, url, title, publisher, official, loaded_at`).
6. Write `storage/chunks.jsonl`; print counts per source and per topic.

### Run
```bash
python scripts/chunk.py
```

### Done when
- [x] Every chunk has all metadata fields and a non-empty `topic`.
- [x] No chunk is longer than 1,000 characters (longest: 870).
- [x] Each of the 4 schemes has at least one chunk for `expense_ratio, exit_load, min_investment, riskometer, benchmark, fund_manager`; the ELSS scheme also has `lock_in`.
- [x] At least one `statements` chunk exists (26, from O10–O12).
- [x] Chunking tests pass (24 Phase 2 tests).

**Result (14 Dec 2026):** 19 documents → **185 chunks** (101 fact chunks, 84 section chunks).

**Notes**
- Inception dates are labelled: scheme pages give the **Direct Plan** inception date (01/01/2013); factsheets give the **scheme** inception date (e.g. HDFC Mid Cap Fund: June 25, 2007).
- Stamp duty has its own topic (`stamp_duty`) so it isn't mistaken for the expense ratio.
- The "Key facts" block of each HDFC page is skipped as a section because every line in it is already a fact chunk.

---

## Phase 3 — Embedding

**Goal:** a reusable embedder for all-MiniLM-L6-v2 that runs without PyTorch.

### Files
`mfbot/embedding/embedder.py`, `scripts/download_model.py`, `tests/test_embedding.py`.

### Tasks
1. **`download_model.py`** — download the **quantized** ONNX all-MiniLM-L6-v2 (`model_quantized.onnx`, ~23 MB) and `tokenizer.json` from Hugging Face into `storage/models/all-MiniLM-L6-v2/` (saved as `model.onnx`). Run once; files are committed. Prints file sizes and a checksum.
2. **`Embedder`** — `onnxruntime.InferenceSession` + `tokenizers.Tokenizer`, pointed at the local model folder (no network at runtime).
   - Tokenize with truncation at 256 tokens and padding; feed `input_ids`, `attention_mask` (and `token_type_ids` if the model asks for it).
   - **Mean pooling** over tokens using the attention mask, then **L2 normalise** — the same steps as sentence-transformers.
   - `embed_documents(texts)` — batches of 32; `embed_query(text)` — single vector; 384-dim float lists.
   - `ChromaEmbeddingFunction` adapter (`__call__(input) -> embeddings`) so ChromaDB can use it directly.
   - Loaded lazily and cached as a singleton; single-threaded ONNX session to keep memory low on Vercel.
3. Tests (skipped automatically if the model folder is missing): vector length 384; norm ≈ 1; similar sentences score higher than unrelated ones ("exit load of HDFC Mid Cap" vs "mid cap exit charge" vs "ELSS lock in").

### Done when
- [x] Embedding works with internet turned off once the model folder exists (self-check: 384-dim vector).
- [x] `storage/models/all-MiniLM-L6-v2/model.onnx` is ≤ 30 MB (23.0 MB, Xenova quantized build).
- [x] `pip list` for the runtime requirements shows no `torch` and no `sentence-transformers` (also a test).
- [x] Embedding tests pass (9 run anywhere with a fake model; 3 more run automatically once the real model is downloaded).

**Note:** the build workspace can't reach Hugging Face, so the model download is a one-time local step. Pooling, normalisation, padding and batching are tested with a fake ONNX session, so the logic is verified before the real model arrives.

---

## Phase 4 — Vector store

**Goal:** a persisted ChromaDB index built from the chunks.

### Files
`mfbot/vectorstore/store.py`, `scripts/build_index.py`, `tests/test_store.py`.

### Tasks
1. **`VectorStore`**
   - `__init__(path)` — `chromadb.PersistentClient`; collection `hdfc_mf_faq` with `{"hnsw:space": "cosine"}`; telemetry off.
   - `rebuild(chunks)` — delete and recreate the collection, add ids, documents, embeddings, metadata in batches.
   - `query(vector, k, where=None) -> list[Hit]` — `Hit = {chunk_id, text, metadata, score}` with `score = 1 - distance`.
   - `count()`.
   - **Read-only hosting:** if the path isn't writable (Vercel), copy the folder to `/tmp/chroma` once and open it there.
2. **`scripts/build_index.py`** — runs Phases 1→4 in order (`--skip-load` reuses `storage/raw/`), then prints a summary: sources loaded, chunks, vectors stored.
3. Tests with a temporary folder and a few fake chunks: rebuild, count, query returns the right chunk, metadata filter works.

### Run
```bash
python scripts/build_index.py            # full rebuild
python scripts/build_index.py --skip-load
```

### Done when
- [x] `storage/chroma/` exists and `count()` equals the number of lines in `chunks.jsonl` (185 = 185; index 1.8 MB).
- [x] Querying "HDFC ELSS lock in" returns an ELSS lock-in chunk first (`O7-f-lock_in`, score 0.695).
- [x] Store tests pass (10 Phase 4 tests, incl. a full 185-chunk build with a stand-in embedder and the read-only `/tmp` copy).

**Notes**
- `build_index.py` loads from `storage/snapshots/` by default (`--live` to download, `--skip-load` to reuse `storage/raw/`).
- The collection is created with `embedding_function=None`: vectors always come from our own embedder, so ChromaDB never tries to download a model.
- `storage/chroma/index_info.json` records build time, chunk count, model and the source list.

---

## Phase 5 — Retrieval

**Goal:** given a question, find the right scheme, the right fact and the best chunks.

### Files
`mfbot/retrieval/scheme_resolver.py`, `intent.py`, `retriever.py`, `mfbot/topics.py`, `tests/test_retrieval.py`.

### Tasks
1. **Scheme resolver**
   - Normalise: lower-case, strip punctuation, collapse spaces; also a "joined" form with spaces removed (`mid cap` ↔ `midcap`).
   - Score 1- to 4-word n-grams against all aliases with `rapidfuzz.fuzz.token_set_ratio` / `ratio`; accept ≥ 85.
   - Ignore generic words alone ("fund", "hdfc", "direct", "growth") so "HDFC fund" doesn't match everything.
   - Return all schemes found (for "compare A and B" style questions).
2. **Intent detection** — map question words to topics using the shared `topics.py` map; return the best topic or `general`. Topics that need a scheme: `expense_ratio, exit_load, min_investment, lock_in, riskometer, benchmark, fund_manager, category`.
3. **Retriever.retrieve(question) -> RetrievalResult**
   - Resolve schemes and intent.
   - If the topic needs a scheme and none was found → `status="clarify"` (except `lock_in`, which defaults to ELSS).
   - Embed the question; query Chroma (`k=TOP_K`) with `where={"scheme": {"$in": [*schemes, "all"]}}` when schemes are known.
   - Rerank: `+0.15` if `topic` matches intent, `+0.05` if `official`.
   - For `fund_manager`, always include the manager fact chunk(s) for the scheme.
   - Best score below `MIN_SCORE` → `status="not_found"`.
   - Return top `CONTEXT_CHUNKS` hits.
4. `scripts/ask.py --retrieve-only "question"` prints the ranked chunks with scores.
5. **Retrieval test set** (`tests/retrieval_cases.yaml`): each scheme × topic plus spelling variants, e.g.
   - "exit load hdfc midcap", "HDFC MID CAP exit load", "exit lod of hdfc mid cap opportunities"
   - "expense ratio of hdfc flexy cap", "TER hdfc equity fund"
   - "who manages hdfc large cap", "elss lock in", "how to download capital gains statement"

### Done when
- [x] Scheme resolver: 100% on the alias/typo test list (15 cases), and no false match for "hdfc fund", "equity fund", "multicap fund" or unrelated text.
- [x] Expected chunk is in the top 3 for ≥ 90% of retrieval cases — **32/32 (100%) with the real all-MiniLM-L6-v2 index** (and 32/32 with the stand-in). Relevant questions score 0.415–0.931; off-topic questions ("weather in Mumbai", "tell me a joke") score ≤ 0.19 → `not_found`, so `MIN_SCORE = 0.35` separates them cleanly.
- [x] "What's the exit load?" (no scheme) → `clarify`.
- [x] Retrieval tests pass (55 Phase 5 tests).

**Additions beyond the plan**
- **Typos in fact words** ("exit lod", "expence", "statment", "minimun", "riskomter") are corrected before intent detection and search (`correct_typos`, rapidfuzz ≥ 80).
- **Out-of-scope schemes/AMCs** (HDFC Small Cap, Large and Mid Cap, SBI, ICICI…) → status `out_of_scope` instead of a wrong answer.
- **Definition questions** ("What is a riskometer?", "How is the riskometer calculated?") don't trigger "which scheme?".
- **"Category" topic** is only used when the question asks about the type of fund — scheme names like "large cap" no longer pull category chunks above the asked fact.
- **Fund-manager questions** always include every manager chunk of the scheme; the official HDFC chunk ranks first.

---

## Phase 6 — Guards

**Goal:** block personal data and refuse advice/performance questions before any LLM call; clean up LLM output after.

### Files
`mfbot/guards/pii.py`, `advice.py`, `performance.py`, `output_checks.py`, `mfbot/guards/__init__.py` (exposes `check_input()`), `tests/test_guards.py`.

### Tasks
1. **PII** — regexes for PAN, Aadhaar (12 digits, spaced or not, not starting 0/1), Indian mobile (with/without +91, spaces, dashes), email, OTP (word "otp"/"one time password" near 4–8 digits), account/folio numbers (9–18 consecutive digits). Return the PII *types* found, never the values.
2. **Advice** — phrase list + regex: "should i", "shall i", "is it (good|safe|worth)", "which (is|one is) (better|best)", "recommend", "suggest", "best fund", "(buy|sell|switch|redeem|exit) (now|or)", "how much (should|to) invest", "my portfolio", "allocate". Avoid false positives on facts ("minimum SIP to invest" is a fact).
3. **Performance** — "return(s)", "cagr", "performance", "how much will i (get|earn|make)", "nav (growth|increase)", "beat (the )?(market|index|benchmark)", "outperform", "compare returns".
4. **`check_input(question) -> GuardResult`** in order PII → advice → performance → pass. Each non-pass result carries its final message and link:
   - PII → `blocked`, no link.
   - Advice → `refusal`, SEBI investor education link (O14).
   - Performance → `refusal`, the named scheme's official factsheet (O5–O8); the HDFC scheme page if no scheme named.
5. **Output checks** — remove URLs and markdown links; cut to 3 sentences (sentence splitter that doesn't break on "Rs.", "e.g.", decimals); reject text containing advice phrases or `\d+(\.\d+)?%` next to "return"; on reject, use the extractive fallback.
6. Tests: ≥ 10 PII positives and ≥ 10 negatives (e.g. "minimum SIP is 100", "1.00% exit load", "3 years lock-in" must **not** trigger), advice and performance cases, output trimming.

### Done when
- [x] All PII, advice and performance tests pass with no false positives on the fact questions in the sample set (48 fact questions checked against every guard).
- [ ] Blocked messages never reach retrieval or the LLM (checked with a mock). *(tested in Phase 7, where the pipeline joins guards → retrieval → LLM)*
- [x] Guard tests pass (255 Phase 6 test cases: 13 PII types/forms, 16 advice, 9 performance, plus negatives and output checks).

**Behaviour**
- Order: **PII → advice → performance → pass.** PII wins even if the message is also advice.
- PII result carries only the *types* found (e.g. `["PAN", "phone"]`), never the values; no link is shown.
- Advice refusal links the **SEBI investor website** (O14). Performance refusal links the named scheme's **official factsheet** (O5–O8), or SEBI if no scheme was named.
- "Can I invest through SIP?", "How do I invest?", "capital gains statement", "income tax return", "NAV cut-off timing" are facts, not advice/performance.
- Output checks: strip URLs/markdown links, cap at 3 sentences (safe with "Rs.", "Mr.", "1.00%"), and flag advice wording or return claims so Phase 7 falls back to a direct quote.

---

## Phase 7 — Answer

**Goal:** produce the final ≤ 3-sentence answer with one citation and the "Last updated" line.

### Files
`mfbot/answer/prompts.py`, `llm.py`, `formatter.py`, `mfbot/pipeline.py`, `mfbot/schemas.py` (response model), `tests/test_answer.py`.

### Tasks
1. **Prompt** (`prompts.py`) — system prompt with the rules in `architecture.md` §5 Phase 7; user message lists the question and the numbered context chunks (`[chunk_id] text`).
2. **Groq client** (`llm.py`)
   - `groq` SDK, model from `GROQ_MODEL`, `temperature=0`, `max_tokens≈300`, JSON response format, 15 s timeout, 1 retry.
   - Hide/strip reasoning output (`<think>…</think>`) before JSON parsing.
   - Parse `{"answer", "source_id", "found"}`; invalid JSON or unknown `source_id` → fallback.
3. **Extractive fallback** — first 1–3 sentences of the top chunk (without its context header); used when the key is missing, Groq errors or output checks fail.
4. **Formatter** (`formatter.py`) — apply output checks, attach `source` (title + url of the cited chunk, preferring an official chunk stating the same fact) and `last_updated` (`loaded_at` of that source).
5. **Pipeline** (`pipeline.py`) — `ask(question) -> Response`:
   `check_input → retrieve → (clarify / not_found / LLM) → formatter`.
   - `clarify`: "Which scheme do you mean: HDFC Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap?"
   - `not_found`: "I couldn't find that in my sources." + scheme page link.
6. `scripts/ask.py "question"` prints the full response.
7. Tests with Groq mocked: normal answer, invalid JSON → fallback, missing key → fallback, all fund managers listed, sentence limit, every response has `source` (except `blocked`) and `last_updated`.

### Done when
- [ ] With a real key: correct answers for one question per topic per scheme. *(`test_real_groq_answers` runs automatically once GROQ_API_KEY, the model and the index exist — step 12)*
- [x] Without a key: the app still answers (extractive fallback) — demo can't break.
- [x] Every answer: ≤ 3 sentences, exactly one link (inline URLs stripped), "Last updated from sources" date.
- [x] Fund manager answers list every manager (the official chunk with all names reaches the LLM; fallback quotes it).
- [x] Answer tests pass (46 Phase 7 tests with a fake Groq client).
- [x] Blocked / refused questions never reach retrieval or the LLM (tested with a retriever that fails if called).

**Fixes found while checking real answers (backup mode)**
- Chunk overlaps now start at a whole sentence (an answer used to begin "your capital gain statement…").
- "1.", "4." list markers are no longer counted as sentences; links inside brackets are stripped cleanly.
- Two-part questions ("riskometer and benchmark") answer both facts when the same page has both.
- "How do I…?" questions prefer "How to…" sections; continuation chunks rank slightly below a section's start.
- When Groww and an official page state the same fact, the **official page is cited**.
- Groq: tries `reasoning_format="hidden"` + JSON mode, retries without parameters the model rejects, strips `<think>` text.

### Phase 7 review (step 12)
Re-run the checklist above against the real Groq model, fix anything failing, and record the results in the PR/commit message.

---

## Phase 8 — API

**Goal:** expose the pipeline over HTTP for the UI and Vercel.

### Files
`mfbot/server.py`, root `app.py`, `tests/test_api.py`. *(Planned as `api/index.py`; moved in Phase 10 so Vercel's zero-config FastAPI detection finds `app` in `app.py`.)*

### Tasks
1. FastAPI app with:
   - `POST /api/chat` — body `{"question": str}` (trimmed, 1–500 chars) → `Response` JSON.
   - `GET /api/health` — status, chunk count, model name.
   - `GET /api/meta` — 3 example questions, scheme names, disclaimer text, source list.
2. Load store + embedder once at import (module-level cache); copy the index to `/tmp` when the deploy folder is read-only.
3. In-memory rate limit (20 requests/min per IP) → HTTP 429 with a friendly message.
4. Never log request bodies; catch all errors → HTTP 500 `{"type":"error","answer":"Something went wrong. Please try again."}`.
5. Serve `public/` at `/` when running locally (`uvicorn app:app`), so local and Vercel URLs match.
6. Tests with FastAPI `TestClient`: answer, refusal, blocked, clarify, validation error, health.

### Run
```bash
uvicorn app:app --reload --port 8000
# http://localhost:8000/api/health
```

### Done when
- [x] All endpoints return the documented shapes (checked with TestClient and a real `uvicorn` run).
- [x] PII request returns `blocked` and nothing appears in server logs (test + real server log shows only paths/status codes).
- [x] API tests pass (19 Phase 8 tests).

**Notes**
- `/api/health` reports `degraded` with a clear `problem` when the index or model is missing; `/api/chat` then returns **503** "index isn't ready" for fact questions, while guards (PII / advice / returns) still work.
- A missing index is **never created by accident**: `get_store()` raises `IndexMissing` instead of letting ChromaDB create an empty database (an empty one was found and removed).
- Errors return `{"type": "error", ...}` with a generic message — no stack traces or question text.
- Rate limit: 20 questions / minute / IP (in memory, per serverless instance), using `X-Forwarded-For` on Vercel.
- API docs at `/api/docs`. User-facing text (welcome, examples, note, disclaimer) lives in `mfbot/content.py`.

---

## Phase 9 — Chat UI

**Goal:** a professional, Groww-style chat interface.

### Files
`public/index.html`, `public/styles.css`, `public/app.js`.

### Tasks
1. **Layout** — full-height column: header → scrollable message list → input bar fixed at the bottom → disclaimer footer. Max content width ~760 px, centred.
2. **Header** — logo mark, "HDFC Mutual Fund · Facts", small "Facts-only" pill.
3. **Empty state** — welcome line ("Hi! Ask me facts about HDFC Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap funds."), **3 example chips** from `/api/meta`, and the note **"Facts-only. No investment advice."**
4. **Messages**
   - User: right-aligned bubble.
   - Answer: card with text, a **Source** link (opens in a new tab) and a muted "Last updated from sources: <date>" line.
   - Refusal / blocked / clarify / not_found: muted info card with an icon; refusals keep their educational link.
   - Typing indicator (three dots) while waiting.
5. **Input** — auto-growing textarea, Enter to send, Shift+Enter for a new line, send button disabled when empty or busy, 500-character limit with a counter near the limit.
6. **Footer disclaimer** — full text from PRD §7.
7. **Style** — Groww green `#00D09C` accent, white surfaces, `#44475B` text, Inter/system font, 12 px radius, soft shadows, light borders; mobile-friendly; visible focus states; good contrast.
8. **Behaviour** — clicking a chip sends it; auto-scroll to the newest message; friendly error card on network/429/500; nothing saved to localStorage.

### Done when
- [x] Works at 390 px (mobile) and 1280 px (desktop) — checked with Playwright screenshots, no console errors.
- [x] All response types render correctly (answer, refusal, blocked, clarify, not_found, out_of_scope, error).
- [x] Example chips, Enter-to-send, Shift+Enter, New chat, character counter and error states work.
- [x] The "Facts-only. No investment advice." note and footer disclaimer are visible.

**Additions**
- A message blocked for personal details is also **hidden on screen** ("Message hidden — it contained personal details").
- Server text is inserted with `textContent` only (never parsed as HTML); nothing is stored in the browser.
- Original logo mark (a simple rising line) — no Groww or HDFC logos are reproduced.
- Shorter placeholder on narrow screens; reduced-motion respected; visible focus states; `aria-live` conversation.

---

## Phase 10 — Demo pass

**Goal:** produce the deliverables, deploy to Vercel and verify end to end.

### Tasks
1. **`scripts/make_sample_qa.py`** — runs 10 questions through `ask()` and writes `docs/sample_qa.md` (question, type, answer, source link, last updated):
   1. What is the expense ratio of HDFC Flexi Cap Fund?
   2. What is the exit load of hdfc midcap?
   3. Minimum SIP for HDFC ELSS Tax Saver?
   4. What is the ELSS lock-in period?
   5. Riskometer and benchmark of HDFC Large Cap Fund?
   6. Who are the fund managers of HDFC Mid Cap Fund?
   7. How do I download my capital-gains statement?
   8. Should I buy HDFC Flexi Cap now? *(refusal)*
   9. What returns did HDFC Large Cap give last year? *(factsheet link)*
   10. My PAN is ABCDE1234F, show my statement *(blocked)*
2. **`docs/sources.md`** — table of all 19 URLs (generated from `sources.yaml`) + `docs/sources.csv`.
3. **`docs/disclaimer.md`** — the UI disclaimer snippet.
4. **`README.md`** — overview, architecture diagram, setup, how to rebuild the index, how to run locally, deploy steps, scope (AMC + schemes), **source list, sample Q&A and disclaimer** (required by the submission form), known limits.
5. **`vercel.json`** — `excludeFiles` for `scripts/`, `tests/`, `storage/raw/`, `storage/snapshots/`, `Data/`, `docs/`; Vercel detects FastAPI and loads `app` from `app.py` (no rewrites needed). `.python-version` pins 3.12.
6. **Deploy** — push to GitHub (`Growwwww` repo) → import into Vercel → set `GROQ_API_KEY`, `GROQ_MODEL` → deploy → check `/api/health` and the 10 sample questions on the live URL.
7. **Bundle size check** — `scripts/check_bundle_size.py` installs `requirements.txt` into a temp folder, adds `storage/chroma`, `storage/models`, `mfbot/`, `api/`, `public/`, and prints the total. Must be **< 480 MB** before deploying; if not, enable `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` or use the Render / Hugging Face fallback.
8. **Final checks** — full `pytest` run; `.env` not committed.

### Done when
- [ ] Live Vercel URL answers all 10 sample questions correctly. *(after the local model download + index build and deploy — see `docs/deploy.md`)*
- [x] `docs/sample_qa.md`, `docs/sources.md` (+ `.csv`), `docs/disclaimer.md`, `docs/deploy.md` and README are complete. Sample Q&A currently in stand-in mode; `python scripts/make_sample_qa.py` regenerates it (and the README section) with the real index + Groq.
- [ ] Submission form updated: GitHub link, **Vercel prototype link**, (optional) new demo video.

**Done in this phase**
- Entrypoint moved to a root `app.py` (Vercel zero-config FastAPI loads `app` from it); `uvicorn app:app` locally.
- `vercel.json` (excludeFiles, maxDuration 30) and `.python-version` (3.12).
- `scripts/check_bundle_size.py`: **392 MB** of Linux/py3.12 packages + ~23 MB model + index ≈ 420 MB < 500 MB.
- README sections (source list, sample Q&A, disclaimer) are filled automatically by `export_docs.py` / `make_sample_qa.py`.
- 470 tests pass (11 more run once the model, index and Groq key exist).
