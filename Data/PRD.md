# PRD — Groww Mutual Fund FAQ Assistant (HDFC Mutual Fund)

**Project:** BuildHour29 / GrowwChatbot
**Milestone:** AI System Design, LLMs & Prompt Engineering — "Mutual Fund FAQs (Facts-Only Q&A)"
**Product context:** Groww (https://groww.in/)
**AMC in scope:** HDFC Mutual Fund
**Status:** Draft v1 for review

---

## 1. Problem

Retail investors on Groww ask the same factual questions about mutual fund schemes over and over: *What is the expense ratio? Is there an exit load? What is the minimum SIP? How long is the ELSS lock-in? What is the benchmark / riskometer? How do I download my capital-gains statement?*

The answers exist on public pages, but they are spread across scheme pages, factsheets and AMC/AMFI help pages. Support and content teams spend time answering these repetitive questions by hand, and generic chatbots risk giving opinions, quoting returns, or answering without a source.

## 2. Goal

Build a small, **facts-only** FAQ assistant that answers questions about a fixed set of HDFC Mutual Fund schemes using **only a curated set of public pages**, and cites **exactly one source link** in every answer. It must **never give investment advice**.

### Success criteria
| # | Criterion | How we check it |
|---|-----------|-----------------|
| S1 | Correct factual answers for the in-scope schemes | ≥ 9 of 10 sample questions in the Q&A file answered correctly |
| S2 | Every answer has exactly one source link from the corpus | Automated check on API responses |
| S3 | Every answer is ≤ 3 sentences and ends with "Last updated from sources: <date>" | Automated check |
| S4 | Advice / opinion / portfolio questions are refused politely with an educational link | All refusal test cases pass |
| S5 | PII is never accepted or stored | All PII test cases blocked; nothing written to logs |
| S6 | No returns are computed, quoted or compared | Performance questions get a factsheet link instead |
| S7 | Working hosted prototype | Public Vercel URL |

## 3. Users

| User | Need |
|------|------|
| Retail investor comparing schemes | Quick, trustworthy facts with a link to verify |
| Support / content team member | Consistent, sourced answers to repetitive questions |

## 4. Scope

### 4.1 Schemes (4)
| Category | Scheme (Direct Plan – Growth) |
|----------|------------------------------|
| Large Cap | HDFC Large Cap Fund |
| Flexi Cap | HDFC Flexi Cap Fund *(Groww URL slug still uses its old name, "hdfc-equity-fund")* |
| ELSS | HDFC ELSS Tax Saver Fund |
| Mid Cap | HDFC Mid Cap Fund |

### 4.2 Question types supported
- Expense ratio / TER
- Exit load
- Minimum SIP and minimum lumpsum
- Lock-in (ELSS) and tax-benefit section
- Riskometer level
- Benchmark index
- Fund manager(s) — **all** managers listed for the scheme, not just the first
- Fund category / scheme type / inception date
- How to download account statement / capital-gains statement / CAS
- General definitions (what is exit load, riskometer, TER, ELSS lock-in)

### 4.3 Out of scope
- Any recommendation ("should I buy/sell", "which is better", "is this good")
- Returns, NAV movement, CAGR, performance comparisons
- Schemes or AMCs outside the list above
- Personal account actions (fetching a user's statement, portfolio, transactions)
- Tax advice beyond quoting what the source says

## 5. Corpus (19 public URLs)

**Rule:** Only these URLs are loaded. Internal links found on these pages are **not** followed or scraped.

### 5.1 Groww pages (from the working doc)
| # | Page | URL |
|---|------|-----|
| G1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| G2 | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| G3 | HDFC Flexi Cap Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| G4 | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| G5 | HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

### 5.2 Official AMC / AMFI / SEBI pages
These satisfy the brief's "official public pages only" and 15–25 URL requirements, and cover questions the Groww scheme pages can't (statements, riskometer method, TER disclosures).

*All 19 pages were captured on 14 Dec 2026 into `storage/snapshots/` so the index can be rebuilt without network access.*

| # | Publisher | Type | URL |
|---|-----------|------|-----|
| O1 | HDFC MF | Scheme page — Large Cap | https://www.hdfcfund.com/product-solutions/overview/hdfc-large-cap-fund/direct |
| O2 | HDFC MF | Scheme page — Flexi Cap | https://www.hdfcfund.com/explore/mutual-funds/hdfc-flexi-cap-fund/direct |
| O3 | HDFC MF | Scheme page — ELSS | https://www.hdfcfund.com/explore/mutual-funds/hdfc-elss-tax-saver/direct |
| O4 | HDFC MF | Scheme page — Mid Cap | https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct |
| O5 | HDFC MF | Factsheet — Large Cap (Jul 2026) | https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Large%20Cap%20Fund_July%2026.pdf |
| O6 | HDFC MF | Factsheet — Flexi Cap (Jul 2026) | https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Flexi%20Cap%20Fund_July%2026.pdf |
| O7 | HDFC MF | Factsheet — ELSS (Apr 2026) | https://files.hdfcfund.com/s3fs-public/Others/2026-05/Fund%20Facts%20-%20HDFC%20TaxSaver%20Fund_April%2026.pdf |
| O8 | HDFC MF | Factsheet — Mid Cap (Jul 2026) | https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Mid-Cap%20Fund_July%2026.pdf |
| O9 | HDFC MF | TER disclosure | https://www.hdfcfund.com/statutory-disclosure/total-expense-ratio-of-mutual-fund-schemes/reports |
| O10 | HDFC MF | Account statement download | https://www.hdfcfund.com/account-statement |
| O11 | HDFC MF | Capital-gains statement guide | https://www.hdfcfund.com/learners-corner/beginner/how-get-capital-gain-statement-mutual-fund-schemes-india |
| O12 | HDFC MF | Consolidated Account Statement (CAS) FAQs *(replaces the AMFI CAS page, which no longer exists)* | https://www.hdfcfund.com/services/faqs/consolidated-account-statement |
| O13 | AMFI | How the riskometer is derived | https://www.mutualfundssahihai.com/en/how-riskometer-scheme-derived |
| O14 | SEBI | Investor education (refusal link) | https://investor.sebi.gov.in/about.html |

*Note: Groww is the product context, not the fund issuer. Where a fact appears on both a Groww page and an official HDFC page, the assistant should prefer the official page as the citation.*

## 6. Functional requirements

### FR1 — Answer factual queries
- Identify the **scheme** and the **fact** being asked.
- Retrieve the most relevant chunks from the corpus and answer **only** from them.
- If the corpus doesn't contain the answer, say so and link the most relevant scheme page. Never guess.

### FR2 — One citation per answer
- Exactly **one** source URL, shown as a clickable link under the answer.
- The link must be a URL from the corpus list in §5.

### FR3 — Answer format
- **≤ 3 sentences.**
- Ends with: `Last updated from sources: <date>` (the date the cited source was loaded).
- Neutral, plain language. Numbers quoted exactly as in the source.

### FR4 — Scheme name understanding
- Match scheme names regardless of **case, spacing, typos and short forms**, e.g. `hdfc flexy cap`, `HDFC MIDCAP`, `hdfc elss`, `hdfc tax saver`, `large cap`, `hdfc equity fund` (old Flexi Cap name), `mid cap opportunities` (old Mid Cap name).
- If the question names no scheme and the fact is scheme-specific, ask which of the 4 schemes the user means.

### FR5 — Fund managers
- When asked about fund managers, list **every** manager named in the source for that scheme, not only the first.

### FR6 — Refuse advice
- Detect opinion, recommendation or portfolio questions ("should I buy/sell", "which is better", "is it good", "where should I invest", "how much should I put").
- Reply with a polite, facts-only refusal **plus one educational link** (SEBI investor website or AMFI).

### FR7 — No performance claims
- Questions about returns, CAGR, NAV growth or comparing performance are **not** answered with numbers.
- Reply that the assistant doesn't share performance figures and link the scheme's **official factsheet**.

### FR8 — PII guard
- Detect PAN, Aadhaar, phone numbers, email addresses, OTPs and account/folio numbers in the input.
- Do **not** process, send to the LLM, log or store the message. Show a short notice asking the user to remove personal details.

## 7. UI requirements

- Professional, clean look that Groww could ship (Groww-style green accent, white surfaces, clear typography).
- **Chat layout like Claude / ChatGPT:** conversation on top, **input box fixed at the bottom**.
- Empty state shows:
  - A welcome line
  - **3 example questions** as clickable chips
  - The note **"Facts-only. No investment advice."**
- Each answer shows the text, the **source link**, and the **"Last updated from sources"** line.
- Refusals are visually distinct from answers (e.g. muted info style).
- Persistent **disclaimer snippet** in the footer:
  > *Facts-only. No investment advice. Answers come from public HDFC Mutual Fund, AMFI and SEBI pages and may not reflect the latest changes — always check the linked source. Mutual fund investments are subject to market risks; read all scheme-related documents carefully.*
- Works on mobile widths.

## 8. Technical requirements (from the working doc)

| Item | Choice |
|------|--------|
| RAG stages | Explicit, separate phases: **Loading → Chunking → Embedding → Vector store → Retrieval** (then Guards → Answer → API → UI) |
| Chunking | Chosen by the implementation (see architecture) |
| Embedding model | **all-MiniLM-L6-v2** |
| Vector DB | **ChromaDB** |
| LLM | **Groq**, model **`qwen/qwen3.8-27b`** |
| API key | `GROQ_API_KEY` from https://console.groq.com/keys, via `.env` (never committed) |
| Hosting | **Vercel** |

### Non-functional
- **Deployability:** the deployed bundle must fit Vercel's Python function limits. Embeddings and the Chroma index are built **offline** and shipped with the app; the server only reads the index and embeds the user's query. Avoid PyTorch in the runtime (use the ONNX build of all-MiniLM-L6-v2).
- **Latency:** answer in under ~5 s.
- **Privacy:** no chat logging of user text; no analytics on message content.
- **Reproducibility:** one command rebuilds the corpus and index.

## 9. Deliverables (from the brief)
1. Working prototype link (Vercel)
2. Source list (CSV/MD) of the URLs used
3. README: setup steps, scope (AMC + schemes), known limits
4. Sample Q&A file (5–10 queries with answers + links)
5. Disclaimer snippet used in the UI
6. GitHub repo (README includes source list, sample Q&A and disclaimer)

## 10. Risks & mitigations
| Risk | Mitigation |
|------|-----------|
| Groww pages are JavaScript-rendered, so plain HTML may miss data | Loader reads the embedded page data (Next.js JSON) as well as visible text; official HDFC pages back up the same facts |
| Facts (TER, managers) change monthly | Show "Last updated from sources" per answer; one command re-runs loading |
| Groww page counted as third-party by a grader | Prefer official HDFC/AMFI/SEBI URL as the citation when both have the fact |
| Vercel size limits | Offline indexing, ONNX embeddings, no PyTorch at runtime |
| LLM adds advice or extra sentences | Guards before and after the LLM: pre-filter refusals, post-check sentence count and link |

## 11. Implementation phases (to be detailed in Implementation.md)
0. Project skeleton
1. Loading
2. Chunking
3. Embedding
4. Vector store (ChromaDB)
5. Retrieval
6. Guards
7. Answer generation
8. API
9. Chat UI
10. Demo pass
