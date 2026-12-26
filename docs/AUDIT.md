# Audit (Phase 0, 2026-12-26, commit cc1a768)

Method: read all backend and frontend code; ran the API with no keys; ran the real SciBERT + cross-encoder
models over the 8 PDFs in `Backend/storage`; opened every page in Chrome with a seeded demo user.

## Stack
React 18 + Vite 6 + react-router 7 | FastAPI + SQLAlchemy (SQLite) | PyPDF2 | SciBERT via sentence-transformers |
Pinecone | cross-encoder ms-marco-MiniLM-L-6-v2 | Groq (llama-3.3-70b).

| Area | Status | Evidence |
|---|---|---|
| Register, login, JWT | Works | exercised over HTTP |
| Dashboard, Chat, Library, Saved, Settings render | Works | opened in Chrome (AI layer stubbed) |
| Upload page | **Broken** | `Upload.jsx` reads `colors.text`; `ThemeContext` no longer provides `colors`. Blank screen |
| Upload/ask without a Pinecone key | **Broken** | bare 500 "Internal Server Error" |
| Fresh install | **Broken** | `email-validator` (needed by `EmailStr`) is not in requirements.txt |
| Saved chats "View" | **Faked** | button has no handler; API cuts answers to 300 characters |
| Document picked in chat | **Ignored** | `askQuestion()` sends only the question, never the filename |
| Relevance scores | **Faked** | min-max scaled per query, so the best hit is always 1.0. "What is the capital of France?" scored 1.00 (raw -11.22) |
| Dense retrieval | **Weak** | SciBERT is not a sentence-embedding model. "How does RAG reduce hallucination?" did not return the RAG paper in its top 3 |
| Chunking | **Weak** | 500-word chunks exceed the models' 512-token limit, so chunk ends are not seen |
| Refusing when evidence is missing | **Opposite** | prompt says "Do NOT say you cannot find information" |
| Citation checking | Missing | all retrieved chunks are listed as sources, cited or not |
| Figures, research settings, rate limits, injection defence | Missing | no code |
| Automated tests | Missing | only shell scripts needing a live, keyed server |

## Security
- Anyone can register as `admin` (confirmed: 200, role admin).
- `JWT_SECRET_KEY` falls back to `"changeme"`.
- `/upload/docs/all` lists, and `/upload/docs/{id}/download` serves, every user's files. Faculty can delete anyone's.
- Upload checks only the file extension, and reads the whole body before checking size.
- Errors return internal exception text.
- 8 uploaded PDFs in `Backend/storage` are committed to git. **Left in place**; the owner should decide.

## Not available here
- `GROQ_API_KEY`, `PINECONE_API_KEY`: real Groq answers and real Pinecone cannot be tested.
- `docs/design/`: absent. `maktab_day_night_all_pages.pdf` is the design reference (reference only; its art is not copied).
- `dragon.glb`, `ustad.glb`, `lamp.glb`: absent.

## Smallest changes proposed to the stack
1. No Pinecone key: a local vector store in SQLite behind the same `Retriever` interface.
2. No Groq key: "extractive" answers that quote retrieved sentences with citations, labelled as such in the UI.
3. SQLite FTS5 keyword search alongside SciBERT, because SciBERT alone misses relevant pages.
4. `pdfplumber` + `pypdfium2`: PyPDF2 cannot locate or render figures.
5. `three`, `@react-three/fiber`, `@react-three/drei`; Playwright, axe, vitest and pytest for tests.
