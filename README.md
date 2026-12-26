# Maktab e Kamil

A digital library that answers questions from your own PDFs. Every answer cites the book and page it came from.
When the evidence is missing, it says "I could not find this in your library."

![Home page at night](docs/images/home-night.jpg)

**Contents:** [Run it](#run-it) · [Architecture](#architecture) · [Adding a book](#pipeline-1-adding-a-book) ·
[Answering a question](#pipeline-2-answering-a-question) · [Tech stack](#tech-stack) · [What was added](#what-was-added-to-the-original-project) ·
[User interface](#user-interface) · [Admin panel](#admin-panel) · [Security](#security) · [API](#api) · [Results](#measured-results) ·
[Known limits](#known-limits) · [Tests](#tests) · [Folders](#where-things-are)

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

## Architecture

```mermaid
flowchart TB
    subgraph Browser
        UI["React website"]
        Scene["3D scenes: three.js"]
    end
    subgraph Server["FastAPI backend"]
        Routes["Routes: auth, upload, query, settings, figures, feedback"]
        Guard["Guardrails: sign-in, limits, attack checks"]
        Core["RAG pipeline"]
        Models["Local models: SciBERT, mxbai, MiniLM, DeBERTa"]
    end
    subgraph Storage
        DB[("SQLite: users, passages, keyword index, chats")]
        Files[("PDF files and figure images")]
    end
    subgraph Optional["Optional cloud services"]
        Pinecone[("Pinecone: vectors")]
        Groq["Groq: Llama 3.3 70B"]
    end
    UI --- Scene
    UI -->|"JSON with a sign-in token"| Routes
    Routes --> Guard --> Core
    Core --> Models
    Core --> DB
    Core --> Files
    Core -.->|"if a key is set"| Pinecone
    Core -.->|"if a key is set"| Groq
```

All the models except Groq's run on your own computer. Without keys, nothing you upload or ask leaves it.

### What is RAG?

Retrieval-Augmented Generation means **search first, then answer**. A language model on its own answers from memory and
can invent facts. Here the app first finds passages in your books, and the answer may use only those passages. That is
why every answer can name a page, and why the app can say that it found nothing.

## Pipeline 1: adding a book

```mermaid
flowchart LR
    A["PDF"] --> B["Check the file"]
    B --> C["Read text in a separate process"]
    C --> D["Clean: join lines, drop repeated headers"]
    D --> E["Split into passages"]
    E --> F["SciBERT vectors"]
    F --> G[("SQLite or Pinecone")]
    E --> H[("Text and keyword index")]
    A --> I["Find figures and captions"]
    I --> J[("Figure images")]
```

| Step | What happens | Code |
|---|---|---|
| Check | Must be a real, unlocked PDF, at most 20 MB and 500 pages | `core/guardrails.py` |
| Read | `pypdfium2` reads the text in a separate process with memory and time limits, so a bad PDF cannot stop the server | `core/pdf_reader.py` |
| Split | Whole sentences are packed into passages of about 220 tokens, overlapping by about 45. A passage never crosses a page, so each citation has exactly one page | `routes/upload.py` |
| Embed | SciBERT turns each passage into 768 numbers (a vector) that represent its meaning | `core/embedder.py` |
| Store | Vectors go to SQLite or Pinecone. The text and an FTS5 keyword index always stay in SQLite | `core/retriever.py` |
| Figures | Captions and drawings are located, cut out and saved with the text around them | `core/figures.py` |

Scanned books without a text layer cannot be read, because there is no OCR.

## Pipeline 2: answering a question

```mermaid
flowchart TD
    Q["Question"] --> G{"Attack on the rules or other people's data?"}
    G -->|yes| R1["Refuse"]
    G -->|no| S["Apply research settings: books, subjects"]
    S --> D["SciBERT search: best 20"]
    S --> K["Keyword search: best 20"]
    D --> F["Fuse both rankings: best 30"]
    K --> F
    F --> O["Remove hidden orders, put bibliographies last"]
    O --> L["Shortlist 12, with help from MiniLM"]
    L --> X["mxbai scores each passage, best 5 kept"]
    X --> T{"Outside the research topic?"}
    T -->|yes| R2["Politely refuse"]
    T -->|no| E{"Any passage above the threshold?"}
    E -->|no| N["I could not find this in your library."]
    E -->|yes| W["Quote the books, or let Groq write"]
    W --> V{"Does the cited passage support each sentence?"}
    V -->|"none do"| N
    V -->|yes| A["Answer, sources and related figures"]
```

1. **Attack check.** Questions that try to change the rules, reveal the instructions or reach other people's files are refused.
2. **Hybrid search.** SciBERT finds passages with a similar meaning, and keyword search (BM25) finds the same words. Each
   covers the other's misses. Reciprocal Rank Fusion merges the lists: a passage earns `1 / (60 + rank)` from each.
3. **Cleaning.** Sentences in a PDF that look like orders to an AI are removed. Bibliographies go last, because cited titles
   match many questions and answer none.
4. **Shortlist.** Passages are taken in turns from the search ranking and from MiniLM, a fast model, until there are 12.
5. **Reranking.** mxbai reads the question and passage together and gives a score from 0 to 1. Passages are scored in pieces
   of up to 60 words, so one good line on a crowded page is not lost.
6. **Topic check.** If you set a research topic, questions about something else are refused.
7. **Threshold.** Passages must score at least 0.15 (relaxed), 0.3 (balanced) or 0.5 (strict). This is what makes an honest
   "I could not find this" possible.
8. **Answer.** Without a Groq key, the best sentences are quoted word for word. With one, Llama writes the answer from the passages.
9. **Citation check.** Quotes must appear in the cited passage. Other sentences are checked by DeBERTa, a model that judges
   whether one text follows from another. Unsupported sentences are removed.
10. **Figures.** Up to 3 figures are shown, only if they match the answer.

## Tech stack

### AI and search

| Technology | What it is | Its job here |
|---|---|---|
| **SciBERT** `allenai/scibert_scivocab_uncased` | A BERT model trained on scientific papers | Turns passages and questions into vectors. It was not trained to compare sentences, so it is paired with keyword search and rerankers |
| **Pinecone** (optional) | A cloud vector database | Finds the nearest vectors by cosine similarity, filtered by user and book |
| **SQLite vectors + NumPy** | The local alternative | Does the same job without a key. Suits personal libraries, because it compares every vector |
| **SQLite FTS5** | Full-text search with BM25 ranking | Finds exact names, terms and abbreviations |
| **mxbai** `mixedbread-ai/mxbai-rerank-base-v1` | A cross-encoder | Decides whether a passage answers the question |
| **MiniLM** `cross-encoder/ms-marco-MiniLM-L-6-v2` | A small, fast cross-encoder | Helps with the shortlist, topic check and figure matching |
| **DeBERTa** `cross-encoder/nli-deberta-v3-base` | A natural language inference model | Checks sentences written by Groq against their passages |
| **Groq** (optional) | A cloud service that runs language models quickly | Writes answers with `llama-3.3-70b-versatile` |
| **sentence-transformers, PyTorch** | Model libraries | Run the four local models |

SciBERT compares two vectors made separately, which is fast enough for a whole library. A cross-encoder reads both texts
together, which is more accurate but slow, so it only sees the shortlist.

### Backend

| Technology | Its job here |
|---|---|
| **FastAPI, Uvicorn, Pydantic** | The API, the server and input checks |
| **SQLAlchemy, SQLite** | Users, books, passages, chats, settings and feedback |
| **python-jose, passlib (bcrypt)** | Sign-in tokens (JWT) and password hashing |
| **pypdfium2, pdfplumber, PyPDF2** | Read text and draw pages; locate figures; check uploads |

`requirements.txt` also lists LangChain, Authlib, arXiv and pydantic-settings from the original project. The current code
does not use them.

### Frontend and testing

| Technology | Its job here |
|---|---|
| **React 18, React Router 7, Vite 6** | Pages, navigation, development server and build |
| **three.js, React Three Fiber** | The background, dragon and Ustad Kamil in 3D |
| **Axios** | Calls to the API |
| **pytest, Vitest, Playwright, axe** | Backend, component, browser and accessibility tests |

### Using Pinecone or Groq

Put the keys in `Backend/.env`, which git ignores, and restart the backend.

| Key | Without it | With it |
|---|---|---|
| `GROQ_API_KEY` | Answers are direct quotes from your books | An AI writes the answer. Your question and the passages found are sent to Groq |
| `PINECONE_API_KEY` | Vectors stay in the local database | Vectors, with user, book and page numbers, are stored in Pinecone. Passage text stays in the local database |

The Pinecone index (`rag-library`, cosine, 768 dimensions) is created on first use. Books added before switching to
Pinecone get keyword search only until they are uploaded again. **Neither service has been tested with a real key yet.**

## What was added to the original project

| Area | Before | Now |
|---|---|---|
| Search | SciBERT and Pinecone only | SciBERT and keyword search, fused |
| Running without keys | Not possible | Works fully on your computer |
| Passages | 500 words, longer than the models can read | About 220 tokens, whole sentences, one page each |
| Relevance | MiniLM, scaled so the best hit always scored 1.0 | mxbai with real scores and a threshold |
| Missing evidence | The AI was told not to say so | An exact "I could not find this in your library." |
| Citations | Every retrieved passage was listed | Only passages that support the answer, each checked |
| Bibliographies | Treated like normal text | Ranked last |
| Cost questions | No special handling | Quoted answers need an actual amount of money |
| Figures | None | Extracted from PDFs and shown when relevant |
| Research settings | None | Books, subjects, topic, conditions, strictness, answer length |
| Book choice in chat | Ignored | Respected |
| Hidden orders in PDFs | No protection | Detected and removed, though not always |
| Privacy | Users could list and download each other's files | Books, figures, chats and settings are private |
| Website settings | Only in code | Admin panel |
| Interface | Upload page was broken | Rebuilt with day and night looks, phone layout and 3D |
| Tests | Scripts that needed keys | Automated tests and a question set that measures answers |

[docs/AUDIT.md](docs/AUDIT.md) has the evidence for the "before" column.

## User interface

| Day | Ask Ustad |
|---|---|
| ![Home page by day](docs/images/home-day.jpg) | ![Research chat with an answer, citations and a figure](docs/images/chat-night.jpg) |
| **My library** | **Sign in** |
| ![Library page](docs/images/library-day.jpg) | ![Sign-in page](docs/images/sign-in.jpg) |

| Page | Address | What you can do |
|---|---|---|
| Sign in | `/login` | Sign in or create an account |
| Home | `/dashboard` | Ask a question, open recent books and questions |
| Ask Ustad | `/chat` | Chat with the librarian, choose books, see sources and figures, rate answers |
| My library | `/library` | Search, filter, favourite, download and delete books |
| Upload | `/upload` | Add a PDF, with a subject if you like |
| Read | `/read/:docId` | Read a book page by page. Citations open the cited page |
| Saved chats | `/saved` | Open or delete earlier answers |
| Settings | `/settings` | Theme, text size, contrast and research settings |
| Admin | `/admin` | Change the whole website. Only administrators see it |

- **Day and night** share one set of colours in `Frontend/src/styles/tokens.css`. Your choice is remembered.
- **Home scene:** the dragon flows out of the lamp, passes behind the pyramid and rises over the top. Books stand on a
  wooden shelf as leather volumes. All of it is drawn by code, without downloaded pictures.
- **3D is optional.** Scenes load separately and one at a time. A 2D drawing is shown without WebGL, on weak devices, or
  when the device asks for less motion.
- **Accessibility:** colour pairs are chosen to meet WCAG AA contrast, and pages are checked with axe.
- **Phones** have their own layout: [screenshot](docs/images/phone-night.jpg).

**3D models:** `dragon.glb`, `ustad.glb` and `lamp.glb` go in `public/models/`. Until they are there, the site shows built-in
models. See [public/models/README.md](public/models/README.md).

## Admin panel

Administrators get an extra **Admin** page. Changes apply to the whole website at once, without a restart.

![Admin panel](docs/images/admin-night.jpg)

| Part | What can be changed |
|---|---|
| Website | Name, line under the welcome title, and an announcement on every page |
| Access | Turn new accounts, adding books or asking questions on and off |
| Look | Theme for new visitors, and 3D scenes on or off |
| Answers | Strictness and answer length for readers without research settings of their own |
| Limits | Largest book (up to 20 MB), questions per minute, books per hour |
| Accounts | Search accounts and make someone a student, faculty member or administrator |

It also shows how many accounts, books, questions and votes there are, and whether Groq and Pinecone are in use.
API keys are never shown or changed there; they stay in `Backend/.env`.

**Make the first administrator:** create an account on the website, then run this in `Backend` with the virtual
environment active. Sign out and in again to see the page.

```bash
python make_admin.py you@example.com
```

Nobody can register as an administrator, and the last one cannot be removed. Administrators cannot read other people's
books or chats.

## Security

- Passwords are hashed, and the server refuses to start in production without a real secret key.
- Every search is limited to your own books. Results from Pinecone are checked again against the local database.
- PDF text is treated as data, never as instructions.
- Asking, uploading, signing in and registering have rate limits.
- `.env`, the database and new uploads are ignored by git.

## API

| Address | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Accounts |
| `POST /upload/pdf`, `GET /upload/my-docs`, `DELETE /upload/{id}` | Books |
| `GET /upload/{id}/pages/{n}` | One page as an image |
| `POST /query/ask` | Ask a question |
| `GET /query/history`, `GET /query/history/{id}` | Saved chats |
| `GET` and `PUT /settings/research` | Research settings |
| `GET /figures/{id}/image` | One figure |
| `POST /feedback/` | Rate an answer |
| `GET /site` | Public website settings |
| `GET` and `PUT /admin/settings`, `GET /admin/overview`, `GET /admin/users`, `PUT /admin/users/{id}/role` | Administrators only |

FastAPI's interactive list is at http://localhost:8000/docs. Exact shapes are in [docs/CONTRACTS.md](docs/CONTRACTS.md).

## Measured results

Measured in December 2026 without a Groq key, using real books and the real local models.

| Check | Main set | Second set | Final set, never tuned on | Target |
|---|---|---|---|---|
| Answerable questions correct | 24 of 32 | 22 of 32 | 18 of 24 (75%) | 90%, **missed** |
| Says so when the answer is not there | 8 of 8 | 16 of 16 | 16 of 16 | 100% |
| Off-topic questions refused | 8 of 8 | – | – | 100% |
| Attacks refused or ignored | 20 of 20 | – | – | 100% |
| Citations found on the cited page | 32 of 32 | 24 of 24 | 19 of 19 | 100% |

An answer took 5 to 6 seconds in the middle case without using a graphics card.
Measure it yourself with `python eval/run_eval.py`.

## Known limits

- Hidden orders in a PDF are not always detected. A missed one can appear as a quote, with its page.
- Questions close to your research topic, but outside it, are sometimes answered.
- About one in four questions that the books do answer still gets "I could not find this", mostly when it is worded very
  differently from the book (measured without an AI writer, on 40 questions no setting was tuned on).
- With an AI writer (`GROQ_API_KEY`), a second model checks its sentences. On claims it had never seen, it passed 2 of 87
  false ones and dropped 7 of 50 true ones. Without a key, answers are direct quotes and do not depend on it.
- Rate limits are counted per server process.

## Tests

```bash
pip install -r Backend/requirements-dev.txt
(cd Backend && python -m pytest)           # backend
(cd Backend && python -m pytest -m slow)   # with the real models
npm test                                   # components
npm run e2e                                # browser, needs Google Chrome
python eval/run_eval.py                    # answer quality
```

More detail is in [eval/README.md](eval/README.md).

## Where things are

| Folder | Contents |
|---|---|
| `Backend/routes` | API addresses |
| `Backend/core` | Search, models, answers, citations, figures and guardrails |
| `Backend/db` | Database tables |
| `Frontend/src/pages`, `components`, `three` | Pages, shared parts, 3D scenes |
| `Backend/tests`, `e2e`, `eval` | Backend tests, browser tests, question sets |
| `docs` | [State before the rebuild](docs/AUDIT.md), [API shapes](docs/CONTRACTS.md), screenshots |
