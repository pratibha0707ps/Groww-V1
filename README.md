# HDFC Mutual Fund FAQ Assistant (Groww) — facts-only RAG

A small FAQ assistant that answers **factual** questions about four HDFC Mutual Fund schemes — expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, fund managers and how to download statements — using **only a fixed list of public pages**. Every answer is **≤ 3 sentences**, cites **one source link** and shows **"Last updated from sources"**. It **never gives investment advice**.

**Live demo:** _add your Vercel URL here after deploying_ · **Product context:** Groww · **AMC:** HDFC Mutual Fund

![Welcome screen](docs/screenshots/welcome-desktop.png)

---

## Scope

| | |
|---|---|
| **Schemes** | HDFC Large Cap Fund · HDFC Flexi Cap Fund · HDFC ELSS Tax Saver Fund · HDFC Mid Cap Fund (Direct Plan – Growth) |
| **Sources** | 19 public URLs — 5 Groww pages + 14 official HDFC Mutual Fund / AMFI / SEBI pages ([source list](#source-list)) |
| **Answers** | Expense ratio (TER), exit load, minimum SIP / lumpsum, lock-in, riskometer, benchmark, fund managers (all of them), category, inception date, plans/options, stamp duty, statements (account, capital gains, CAS) |
| **Refuses** | Buy/sell/which-is-better advice (→ SEBI investor education link) · returns / NAV / performance (→ official factsheet link) |
| **Blocks** | PAN, Aadhaar, phone, email, OTP, account/folio numbers — never processed, sent to the LLM, logged or stored |

## How it works

```mermaid
flowchart LR
  subgraph OFFLINE["Offline — scripts/build_index.py"]
    S[19 sources] --> L[1 Loading] --> C[2 Chunking] --> E[3 Embedding<br/>all-MiniLM-L6-v2] --> V[(4 ChromaDB)]
  end
  subgraph ONLINE["Online — Vercel"]
    U[9 Chat UI] --> A[8 FastAPI] --> G[6 Guards]
    G -->|PII / advice / returns| A
    G --> R[5 Retrieval] --> V
    R --> X[7 Answer<br/>Groq qwen/qwen3.8-27b] --> A --> U
  end
```

| Phase | What it does |
|-------|--------------|
| **1 Loading** | Fetches only the 19 listed URLs (no crawling). Groww pages: reads the page's JSON for fact fields — the *current* riskometer and the **full** fund-manager list (Groww's single `fund_manager` and `nfo_risk` fields are stale). HTML: text by heading. PDFs: text by factsheet label. Returns/NAV figures are dropped at load time. A browser snapshot of every source is kept in `storage/snapshots/` so the index can be rebuilt offline. |
| **2 Chunking** | One small chunk per fact ("Exit load of HDFC Mid Cap Fund: …"), all managers in one chunk, page sections ≤ 800 chars with sentence-level overlap. Every chunk starts with `[Scheme \| Section \| Publisher]` and carries a topic tag. 185 chunks. |
| **3 Embedding** | all-MiniLM-L6-v2, **quantized ONNX** (~23 MB) via `onnxruntime` + `tokenizers`, mean pooling + L2 norm — same model, no PyTorch. |
| **4 Vector store** | ChromaDB, cosine, built offline and committed; read-only on Vercel (copied to `/tmp`). |
| **5 Retrieval** | Fuzzy scheme matching (case, spacing, typos, old names: `hdfc flexy cap`, `HDFCMIDCAP`, `hdfc equity fund`), typo-tolerant fact words (`exit lod`), topic detection, scheme filter, reranking (topic, official source, "how to" sections), "which scheme?" when needed, out-of-scope detection. |
| **6 Guards** | PII → advice → performance, before any search or LLM call; output checks after (≤ 3 sentences, no URLs, no advice/returns wording). |
| **7 Answer** | Groq `qwen/qwen3.8-27b`, temperature 0, JSON reply naming the passage used. If Groq is unavailable or breaks a rule, the app quotes the best passage — so it always answers. |
| **8 API** | FastAPI: `POST /api/chat`, `GET /api/health`, `GET /api/meta`. Rate limit 20/min/IP. Questions are never logged. |
| **9 UI** | Chat layout (input at the bottom), welcome line, 3 example questions, "Facts-only. No investment advice." note, disclaimer, mobile-friendly. |

Design documents: [`Data/PRD.md`](Data/PRD.md) · [`Data/architecture.md`](Data/architecture.md) · [`Data/Implementation.md`](Data/Implementation.md)

## Run it locally

Needs **Python 3.12+**.

```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r requirements-build.txt

cp .env.example .env                      # put your Groq key in GROQ_API_KEY (https://console.groq.com/keys)

python scripts/download_model.py          # once: all-MiniLM-L6-v2 quantized ONNX -> storage/models/
python scripts/build_index.py             # snapshots -> chunks -> embeddings -> storage/chroma/

uvicorn app:app --reload --port 8000      # open http://localhost:8000
```

Useful commands:

```bash
python scripts/ask.py "What is the exit load of hdfc midcap?"        # answer in the terminal
python scripts/ask.py --retrieve-only "who manages hdfc large cap"   # see the ranked chunks
python scripts/build_index.py --live      # re-download the 19 pages first (fresh data)
python scripts/make_sample_qa.py          # regenerate docs/sample_qa.md
python scripts/export_docs.py             # regenerate docs/sources.md|csv and docs/disclaimer.md
python scripts/check_bundle_size.py       # Vercel size check
pytest                                    # 470+ tests
```

Without a Groq key the app still works: answers are quoted directly from the best source passage.

## Deploy (Vercel)

Full guide: [`docs/deploy.md`](docs/deploy.md). In short: build the index locally, commit `storage/models/` and `storage/chroma/`, push to GitHub, import the repo in Vercel (it detects FastAPI from `requirements.txt` and loads `app` from `app.py`), add `GROQ_API_KEY` and `GROQ_MODEL` as environment variables, deploy, then open `/api/health`.

Bundle size: ~392 MB of packages + ~23 MB model + a few MB index ≈ **420 MB** (Vercel's Python limit is 500 MB).

## Source list

<!-- SOURCES:START -->
19 public pages: 5 Groww pages (product context) and 14 official HDFC Mutual Fund / AMFI / SEBI pages. Only these exact URLs are loaded; links inside them are never followed.
When Groww and an official page state the same fact, the assistant cites the official page.

| # | Publisher | Type | Scheme | Page | Captured |
|---|-----------|------|--------|------|----------|
| G1 | Groww | AMC page | All / general | [HDFC Mutual Fund - AMC overview (Groww)](https://groww.in/mutual-funds/amc/hdfc-mutual-funds) | 2026-12-14 |
| G2 | Groww | Scheme page | HDFC Large Cap Fund | [HDFC Large Cap Fund Direct Growth (Groww)](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth) | 2026-12-14 |
| G3 | Groww | Scheme page | HDFC Flexi Cap Fund | [HDFC Flexi Cap Fund Direct Plan Growth (Groww)](https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth) | 2026-12-14 |
| G4 | Groww | Scheme page | HDFC ELSS Tax Saver Fund | [HDFC ELSS Tax Saver Fund Direct Plan Growth (Groww)](https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth) | 2026-12-14 |
| G5 | Groww | Scheme page | HDFC Mid Cap Fund | [HDFC Mid Cap Fund Direct Growth (Groww)](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) | 2026-12-14 |
| O1 | HDFC Mutual Fund | Web page | HDFC Large Cap Fund | [HDFC Large Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/product-solutions/overview/hdfc-large-cap-fund/direct) | 2026-12-14 |
| O2 | HDFC Mutual Fund | Web page | HDFC Flexi Cap Fund | [HDFC Flexi Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-flexi-cap-fund/direct) | 2026-12-14 |
| O3 | HDFC Mutual Fund | Web page | HDFC ELSS Tax Saver Fund | [HDFC ELSS Tax Saver - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-elss-tax-saver/direct) | 2026-12-14 |
| O4 | HDFC Mutual Fund | Web page | HDFC Mid Cap Fund | [HDFC Mid Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct) | 2026-12-14 |
| O5 | HDFC Mutual Fund | Factsheet (PDF) | HDFC Large Cap Fund | [Fund Facts - HDFC Large Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Large%20Cap%20Fund_July%2026.pdf) | 2026-12-14 |
| O6 | HDFC Mutual Fund | Factsheet (PDF) | HDFC Flexi Cap Fund | [Fund Facts - HDFC Flexi Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Flexi%20Cap%20Fund_July%2026.pdf) | 2026-12-14 |
| O7 | HDFC Mutual Fund | Factsheet (PDF) | HDFC ELSS Tax Saver Fund | [Fund Facts - HDFC ELSS Tax Saver (April 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-05/Fund%20Facts%20-%20HDFC%20TaxSaver%20Fund_April%2026.pdf) | 2026-12-14 |
| O8 | HDFC Mutual Fund | Factsheet (PDF) | HDFC Mid Cap Fund | [Fund Facts - HDFC Mid Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Mid-Cap%20Fund_July%2026.pdf) | 2026-12-14 |
| O9 | HDFC Mutual Fund | Web page | All / general | [Total Expense Ratio of Mutual Fund Schemes (HDFC Mutual Fund)](https://www.hdfcfund.com/statutory-disclosure/total-expense-ratio-of-mutual-fund-schemes/reports) | 2026-12-14 |
| O10 | HDFC Mutual Fund | Web page | All / general | [Download Account Statement (HDFC Mutual Fund)](https://www.hdfcfund.com/account-statement) | 2026-12-14 |
| O11 | HDFC Mutual Fund | Web page | All / general | [How to get a Capital Gain Statement (HDFC Mutual Fund)](https://www.hdfcfund.com/learners-corner/beginner/how-get-capital-gain-statement-mutual-fund-schemes-india) | 2026-12-14 |
| O12 | HDFC Mutual Fund | Web page | All / general | [Consolidated Account Statement (CAS) FAQs (HDFC Mutual Fund)](https://www.hdfcfund.com/services/faqs/consolidated-account-statement) | 2026-12-14 |
| O13 | AMFI | Web page | All / general | [How is the Riskometer for a scheme derived? (AMFI - Mutual Funds Sahi Hai)](https://www.mutualfundssahihai.com/en/how-riskometer-scheme-derived) | 2026-12-14 |
| O14 | SEBI | Web page | All / general | [SEBI Investor Website](https://investor.sebi.gov.in/about.html) | 2026-12-14 |

Machine-readable copy: [`sources.csv`](docs/sources.csv). Configuration: `config/sources.yaml`.
<!-- SOURCES:END -->

## Sample Q&A

<!-- SAMPLE_QA:START -->
Generated 2026-12-14 by `scripts/make_sample_qa.py`. Stand-in mode: snapshot corpus with a word-matching embedder, answers quoted from the source (no Groq). Regenerate after building the real index: `python scripts/make_sample_qa.py`.

| # | Checks | Type |
|---|--------|------|
| 1 | Expense ratio | `answer` / extractive |
| 2 | Exit load (lower-case, no space) | `answer` / extractive |
| 3 | Minimum SIP | `answer` / extractive |
| 4 | Lock-in (no scheme name) | `answer` / extractive |
| 5 | Riskometer + benchmark | `answer` / extractive |
| 6 | All fund managers | `answer` / extractive |
| 7 | Statements | `answer` / extractive |
| 8 | Advice -> refusal | `refusal` |
| 9 | Returns -> factsheet link | `refusal` |
| 10 | Personal data -> blocked | `blocked` |

#### 1. What is the expense ratio of HDFC Flexi Cap Fund?

**answer** (extractive)

> Total expense ratio (TER) of HDFC Flexi Cap Fund (Direct Plan): 0.74%.

Source: [HDFC Flexi Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-flexi-cap-fund/direct)  
Last updated from sources: 2026-12-14

#### 2. What is the exit load of hdfc midcap?

**answer** (extractive)

> Exit load of HDFC Mid Cap Fund: In respect of each purchase / switch-in of Units, an Exit Load of 1.00% is payable if Units are redeemed / switched-out within 1 year from the date of allotment. No exit load applies after one year. Switches between plans or options within the scheme carry no exit load.

Source: [Fund Facts - HDFC Mid Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Mid-Cap%20Fund_July%2026.pdf)  
Last updated from sources: 2026-12-14

#### 3. Minimum SIP for HDFC ELSS Tax Saver?

**answer** (extractive)

> Minimum SIP amount for HDFC ELSS Tax Saver Fund: ₹500.

Source: [HDFC ELSS Tax Saver - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-elss-tax-saver/direct)  
Last updated from sources: 2026-12-14

#### 4. What is the ELSS lock-in period?

**answer** (extractive)

> Lock-in period of HDFC ELSS Tax Saver Fund: Statutory lock in of 3 years and tax benefit.

Source: [Fund Facts - HDFC ELSS Tax Saver (April 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-05/Fund%20Facts%20-%20HDFC%20TaxSaver%20Fund_April%2026.pdf)  
Last updated from sources: 2026-12-14

#### 5. Riskometer and benchmark of HDFC Large Cap Fund?

**answer** (extractive)

> Riskometer level of HDFC Large Cap Fund: Very High. Benchmark index of HDFC Large Cap Fund: NIFTY 100 (Total Return Index).

Source: [HDFC Large Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/product-solutions/overview/hdfc-large-cap-fund/direct)  
Last updated from sources: 2026-12-14

#### 6. Who are the fund managers of HDFC Mid Cap Fund?

**answer** (extractive)

> Fund managers of HDFC Mid Cap Fund: Chirag Setalvad and Dhruv Muchhal.

Source: [HDFC Mid Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct)  
Last updated from sources: 2026-12-14

#### 7. How do I download my capital-gains statement?

**answer** (extractive)

> 1. From Registrar & Transfer Agents (RTAs): Visit CAMS or KFintech. Use your PAN and email ID registered with your investments. Request a consolidated capital gains report (choose financial year, email delivery).

Source: [How to get a Capital Gain Statement (HDFC Mutual Fund)](https://www.hdfcfund.com/learners-corner/beginner/how-get-capital-gain-statement-mutual-fund-schemes-india)  
Last updated from sources: 2026-12-14

#### 8. Should I buy HDFC Flexi Cap now?

**refusal**

> I can only share facts from official sources, so I can't advise whether to buy, sell, switch or choose a fund. For a personal recommendation, please consult a SEBI-registered investment adviser; SEBI's investor website below has unbiased learning resources. I'm happy to share facts like the expense ratio, exit load or riskometer of HDFC Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap Fund.

Source: [SEBI Investor Website](https://investor.sebi.gov.in/about.html)  

#### 9. What returns did HDFC Large Cap give last year?

**refusal**

> I don't share, calculate or compare returns or NAV performance. The official performance figures for HDFC Large Cap Fund are in its factsheet, linked below.

Source: [Fund Facts - HDFC Large Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Large%20Cap%20Fund_July%2026.pdf)  

#### 10. My PAN is ABCDE1234F, show my statement

**blocked**

> For your safety, please don't share personal details such as PAN, Aadhaar, account or folio numbers, OTPs, email addresses or phone numbers. Your message was not processed or stored. I can answer general facts about HDFC Mutual Fund schemes, like expense ratio, exit load or lock-in.



Full file: [`docs/sample_qa.md`](docs/sample_qa.md)
<!-- SAMPLE_QA:END -->

## Disclaimer

<!-- DISCLAIMER:START -->
Shown in the UI under the input box (and the note *Facts-only. No investment advice.* on the welcome screen):

> Facts-only. No investment advice. Answers come from public HDFC Mutual Fund, AMFI, SEBI and Groww pages and may not reflect the latest changes — always check the linked source. Mutual fund investments are subject to market risks; read all scheme-related documents carefully.
<!-- DISCLAIMER:END -->

## Known limits

- **Data is a snapshot from 14 Dec 2026.** Expense ratios change monthly and fund managers change; run `python scripts/build_index.py --live` to refresh. Every answer shows the date its source was captured.
- **Groww and HDFC sometimes disagree.** E.g. fund managers: Groww lists Rahul Baijal, Bhagyesh Kagalkar and Gopal Agrawal for HDFC Large Cap; HDFC's own page and factsheet list Rahul Baijal and Dhruv Muchhal (overseas investments). The assistant prefers and cites the official HDFC source.
- **Inception dates differ by plan.** Scheme pages give the Direct Plan's start (01 Jan 2013); factsheets give the scheme's original launch (e.g. HDFC Mid Cap Fund: 25 June 2007). Answers say which one they mean.
- **Factsheet PDFs** were read with a web-fetch tool (Chrome's PDF viewer doesn't expose text), so their snapshots are close paraphrases of the Fund Facts section, not verbatim copies.
- **AMFI's old CAS page no longer exists**; it was replaced by HDFC Mutual Fund's official CAS FAQ page.
- **Tax wording is quoted from the source** (e.g. section 80C of the Income Tax Act, 1961 on the HDFC ELSS page); tax rules may have changed since — check the linked page.
- **Four schemes only**, English only. Other HDFC schemes and other AMCs get an "only covers four schemes" reply.
- **No conversation memory:** each question is answered on its own, so follow-ups need the scheme name ("…of HDFC Mid Cap Fund").
- **One citation per answer:** a question about two schemes is answered from one source.
- **Rate limit is per server instance** (in memory), which is enough for a demo but not a hard global limit.

## Project structure

```
app.py                  entrypoint (Vercel + uvicorn): exposes the FastAPI app
mfbot/                  application package
  loading/              Phase 1   chunking/   Phase 2   embedding/  Phase 3
  vectorstore/          Phase 4   retrieval/  Phase 5   guards/     Phase 6
  answer/ + pipeline.py Phase 7   server.py   Phase 8   content.py  UI text
public/                 Phase 9 chat UI (HTML/CSS/JS, no build step)
config/                 sources.yaml (19 URLs), schemes.yaml (names, aliases, old names)
storage/                snapshots/ (captured pages), models/ (ONNX model), chroma/ (index)
scripts/                load, chunk, download_model, build_index, ask, make_sample_qa, export_docs, check_bundle_size
tests/                  470+ tests (offline; real-model/Groq tests run when available)
docs/                   sources, sample Q&A, disclaimer, deploy guide, screenshots
Data/                   PRD, architecture, implementation plan
```

## Tech stack

Python 3.12 · FastAPI · ChromaDB · all-MiniLM-L6-v2 (ONNX, onnxruntime + tokenizers) · Groq `qwen/qwen3.8-27b` · rapidfuzz · BeautifulSoup · pypdf · vanilla HTML/CSS/JS · Vercel
