# Shared contracts (frozen; propose changes in your final report, do not edit)

## API (JSON; Bearer auth; errors are always `{"detail": "<plain sentence>"}`; 429 adds `Retry-After`)
Documents, figures, history and settings are PRIVATE to their owner. Another user's id gives 404.

POST /query/ask  `{question: str, doc_ids?: int[]}` ->
`{query_id, question, answer, refused: bool, refusal_reason: null|"not_found"|"out_of_scope"|"injection"|"empty_library",
 mode: "llm"|"extractive", sources: Source[], figures: Figure[], response_time}`
- Source `{index, doc_id, filename, page, excerpt, score}`: only passages actually cited. `answer` cites as `[1]`, matching `index`.
  `score` is 0..1, sigmoid of the raw reranker logit. Never min-max scaled.
- Figure `{id, doc_id, filename, page, caption, url, score}`; `url` = `/figures/{id}/image` (needs auth: fetch as blob).
- not_found answer is exactly: `I could not find this in your library.`; refusals have `sources: []`, `figures: []`, HTTP 200.

GET /query/history -> `[{id, question, answer, refused, response_time, created_at}]`; GET /query/history/{id} -> full ask response + created_at
GET|PUT /settings/research -> `{doc_ids: int[], subjects: str[], topic: str, conditions: str, strictness: "relaxed"|"balanced"|"strict", answer_length: "short"|"medium"|"long"}` (empty lists = all)
GET /settings/research/options -> `{documents: [{id, filename, category}], subjects: str[]}`
POST /upload/pdf (multipart file, category, description) -> `{message, filename, pages, chunks, figures, document_id}`
GET /upload/docs/all, /upload/my-docs -> own documents only, each adds `page_count`
GET /upload/{id}/pages/{n} -> PNG of that page. GET /figures/{id}/image -> PNG
GET /site (no sign-in) -> `{site_name, tagline, announcement, allow_registration, uploads_enabled, asking_enabled, max_upload_mb, default_theme, show_3d}`
Administrators only (others get 403): GET|PUT /admin/settings -> the above plus `{questions_per_minute, uploads_per_hour, default_strictness, default_answer_length}`;
GET /admin/overview; GET /admin/users?search= -> `{total, users: [{id, name, email, role, books, questions}]}`; PUT /admin/users/{id}/role `{role}`
Existing auth, stats, delete, favourite, feedback routes keep their shapes. Self-registration: student or faculty only.

## Python interfaces (stubs exist; the owner fills them in, everyone else calls them)
See `core/context.py` (B), `core/figures.py` (C), `core/guardrails.py` (D), `core/citations.py` (A).
`scorer(query, texts) -> list[float]` = sigmoid scores. Two models give them, on different scales:
`get_reranker().score` (mxbai) judges whether a text answers the question; `get_matcher().score` (MiniLM) is what
the topic check and the figure check are calibrated on.
Environment: `VECTOR_BACKEND=pinecone|local` (default: pinecone if key set, else local); no GROQ_API_KEY -> extractive mode.

## Frontend
- Theme: `useTheme()` keeps its current fields. Day = `:root.light`, night = `:root` default. Colours only from `styles/tokens.css`.
- `src/three/index.jsx` (F): `<SceneBackground mode/>`, `<UstadKamil state="idle|listening|thinking|speaking" className/>`, `<DragonLamp className/>`.
  Each lazy-loads WebGL, shows a 2D SVG fallback, respects reduced motion, is `aria-hidden` and never blocks input.
- `components/ResearchSettings.jsx` (B): self-contained section placed in Settings by E.
- `components/RelatedFigures.jsx` `({figures})` (C): renders null for an empty list. Placed under Ustad Kamil by E.
- `pages/ReadPage.jsx` (C): route `/read/:docId?page=N`, shows the page image with previous/next.
- Routes: /login /dashboard(Home) /chat(Ask Ustad) /library /upload /saved /saved/:id /settings /read/:docId
- Models: `public/models/{dragon,ustad,lamp}.glb`, served at `/models/*.glb`.

## File ownership (edit nothing else)
- A: Backend/core/{retriever,embedder,reranker,generator,citations}.py, routes/{query,upload}.py, tests/test_rag*.py
- B: Backend/core/context.py, routes/settings.py, tests/test_context*.py; Frontend components/ResearchSettings.{jsx,css,test.jsx}
- C: Backend/core/figures.py, routes/figures.py, tests/test_figures*.py; Frontend components/RelatedFigures.{jsx,css,test.jsx}, pages/ReadPage.{jsx,css}
- D: Backend/core/guardrails.py, main.py, routes/{auth,feedback}.py, .env.example, tests/test_security*.py
- E: all other Frontend files, public/*.svg, Frontend/index.html
- F: Frontend/src/three/**, public/models/**
- G: e2e/**, eval/**, Backend/tests/conftest.py, tests/test_api*.py, playwright.config.js, vitest.config.js
- Lead: db/database.py, requirements.txt, package*.json, vite.config.js, docs/{AUDIT,CONTRACTS}.md, styles/tokens.css, apis/axios.js
