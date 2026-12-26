# Maktab e Kamil

A digital library that answers questions from your own PDFs. Every answer cites the book and page it came from.
When the evidence is missing, it says "I could not find this in your library."

## Run it

You need Python 3.10 to 3.12 and Node 18 or newer. No API keys are needed to try it. Run these from the project folder.

```bash
# 1. Backend (first terminal)
python3 -m venv .venv
source .venv/bin/activate
pip install -r Backend/requirements.txt
cp -n Backend/.env.example Backend/.env
cd Backend
uvicorn main:app --port 8000
```

```bash
# 2. Website (second terminal)
npm install
npm run dev
```

Open http://localhost:3000, create an account, add a PDF and ask a question. The first upload is slow because it
downloads the search models (about 0.9 GB, and 0.7 GB more with a Groq key). An answer takes about 5 seconds on a laptop without a graphics card.

**Already have a `Backend/.env`?** Add `APP_ENV=development`, or set a real `JWT_SECRET_KEY`. The server refuses to
start with a missing or example key otherwise. `Backend/.env.example` explains every setting.

## Optional keys (in `Backend/.env`)

| Key | Without it | With it |
|---|---|---|
| `GROQ_API_KEY` | Answers are direct quotes from your books | An AI writes the answer from the passages found. Your question and those passages are sent to Groq |
| `PINECONE_API_KEY` | Search data stays in the local database | Vectors, with user, book and page numbers, are stored in Pinecone. Passage text stays in the local database |

Books added before switching to Pinecone get keyword search only until they are uploaded again.

## 3D models

`dragon.glb`, `ustad.glb` and `lamp.glb` go in `public/models/`. Until they are there, the site shows built-in 3D
models labelled "Placeholder 3D model". See [public/models/README.md](public/models/README.md).

## How an answer is made

1. A question that tries to change the rules or reach other people's files is refused.
2. SciBERT and keyword search find passages, only in your own books and within your research settings.
3. A relevance model (mxbai) scores each passage. Passages below the strictness threshold are dropped.
4. Passages outside your research topic are refused, and sentences that look like hidden orders are removed.
5. The answer is quoted, or written by Groq, and each cited sentence is checked against its passage.
6. Figures from the cited pages are shown only if they match the answer.

## Known limits

- Hidden orders in a PDF are not always detected. A missed one can appear as a quote, with its page.
- Questions close to your research topic, but outside it, are sometimes answered.
- About one in four questions that the books do answer still gets "I could not find this", mostly when it is worded very
  differently from the book (measured without an AI writer, on 40 questions no setting was tuned on).
- With an AI writer (`GROQ_API_KEY`), a second model checks its sentences. On claims it had never seen, it passed 2 of 87
  false ones and dropped 7 of 50 true ones. Without a key, answers are direct quotes and do not depend on it.
- Rate limits are counted per server process.

Measured results come from `python eval/run_eval.py`.

## Tests

See [eval/README.md](eval/README.md). In short: `pip install -r Backend/requirements-dev.txt`, then
`cd Backend && python -m pytest`, `npm test`, and `npm run e2e` (needs Google Chrome).

## Where things are

| Folder | Contents |
|---|---|
| `Backend/routes`, `Backend/core` | API, and the search, answer, figure and security code |
| `Frontend/src/pages`, `components`, `three` | Pages, shared parts, 3D scene |
| `e2e`, `eval`, `Backend/tests` | Browser tests, question set, backend tests |
| `docs/AUDIT.md`, `docs/CONTRACTS.md` | State before the rebuild; API shapes |
