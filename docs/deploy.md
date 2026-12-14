# Deploying to Vercel

The app is a single FastAPI app (`app.py` → `mfbot/server.py`) that serves both the API and the chat UI. Vercel detects FastAPI from `requirements.txt`, loads the top-level `app` from `app.py`, and runs it as one Python function.

## 1. Build everything locally (once)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-build.txt

python scripts/download_model.py     # storage/models/all-MiniLM-L6-v2/  (~23 MB)
python scripts/build_index.py        # storage/chroma/                   (a few MB)
pytest                               # real-model tests now run too (and Groq ones if .env has a key)
python scripts/make_sample_qa.py     # refresh docs/sample_qa.md + README with real answers
python scripts/check_bundle_size.py  # must say OK (< 480 MB)
```

## 2. Commit and push

`storage/models/` and `storage/chroma/` **must be committed** — the deployed app only reads them and never downloads anything. `.env` must **not** be committed (it is in `.gitignore`).

```bash
git init                                  # if this folder isn't a repo yet
git add .
git status                                # check: storage/models + storage/chroma included, .env NOT included
git commit -m "HDFC MF facts-only RAG assistant"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main                   # add --force only if you mean to replace the old code
```

## 3. Create the Vercel project

Dashboard → **Add New… → Project** → import the GitHub repo.

| Setting | Value |
|---------|-------|
| Framework Preset | **FastAPI** (auto-detected; "Other" also works) |
| Root Directory | `./` (the folder containing `app.py`) |
| Build Command | *leave empty* (nothing to build — the index is committed) |
| Output Directory | *leave empty* |
| Install Command | *leave default* (Vercel installs `requirements.txt`) |
| Python version | 3.12 (pinned in `.python-version`) |

### Environment variables (Settings → Environment Variables)

| Name | Value | Required |
|------|-------|----------|
| `GROQ_API_KEY` | your key from https://console.groq.com/keys | Yes (without it the app quotes sources instead of using Groq) |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | Recommended |
| `TOP_K` | `8` | Optional |
| `CONTEXT_CHUNKS` | `3` | Optional |
| `MIN_SCORE` | `0.35` | Optional |
| `VERCEL_SUPPORT_LARGE_FUNCTIONS` | `1` | Only if the deploy fails on bundle size |

Add them for **Production** (and Preview if you use preview deployments), then **Deploy**. Environment variable changes need a redeploy to take effect.

### What `vercel.json` does

- `excludeFiles` keeps tests, scripts, design docs, raw downloads and snapshots out of the function bundle.
- `maxDuration: 30` gives the first (cold) request time to load the model and index.

No rewrites are needed: Vercel routes every request to the FastAPI app, which serves `/api/*` and the UI from `public/`.

## 4. Check the deployment

1. `https://<your-app>.vercel.app/api/health` should show `"status": "ok"`, `"chunks": 185`, `"llm_configured": true`, `"embedding_model_present": true`.
2. Open `https://<your-app>.vercel.app/` and ask the 10 questions from `docs/sample_qa.md`.
3. Vercel → Deployments → Logs: only paths and status codes appear (questions are never logged).

The first request after a while can take a few seconds (cold start: loading the ONNX model and index); later requests are fast.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Build error: function exceeds the size limit | Run `python scripts/check_bundle_size.py`; set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` and redeploy; or deploy to Render / Hugging Face Spaces (same code, `uvicorn app:app --host 0.0.0.0 --port $PORT`). |
| `/api/health` → `"problem": "search index not built"` | `storage/chroma/` wasn't committed. Run `scripts/build_index.py`, commit `storage/chroma`, push. |
| `"embedding_model_present": false` / 503 "index isn't ready" | `storage/models/all-MiniLM-L6-v2/` wasn't committed. Run `scripts/download_model.py`, commit, push. |
| Answers are direct quotes, not Groq-written | `GROQ_API_KEY` missing or invalid in Vercel; add it and redeploy. `llm_configured` in `/api/health` shows whether a key is set. |
| Groq model error | Check `GROQ_MODEL` against https://console.groq.com/docs/models; any current Groq chat model works. |
| 429 "Too many questions" | Rate limit is 20 questions/minute per user per instance; wait a minute. |

## Deploy from the command line (optional)

```bash
npm i -g vercel
vercel login
vercel                                  # first run links the project and creates a preview deployment
vercel env add GROQ_API_KEY production
vercel env add GROQ_MODEL production    # qwen/qwen3.8-27b
vercel --prod
```

## After deploying

Update the submission form: **GitHub link** = your repo, **working prototype link** = the Vercel URL. The demo video is optional once the prototype link works.
