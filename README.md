# Resume & Job Description RAG Assistant

Upload your resume and a job description, then ask questions about the fit. Every answer
is drawn from your own documents, and every claim carries a citation you can click to see
the exact passage it came from.

The point of the project is the retrieval, not the chat box. If the documents do not
support an answer, the system says so instead of filling the gap.

> **Status: Slice A.** Documents, retrieval, grounded chat with citations, and the
> dashboard are built and tested. Job-match scoring, the ATS analyser, interview-question
> generation, and resume improvement are designed but not yet implemented — see
> [Roadmap](#roadmap). One known retrieval gap is documented honestly in
> [Known limitations](#known-limitations).

---

## What it does today

- **Upload** PDF, DOCX, TXT, and Markdown — as a resume, job description, company info,
  interview prep, or other.
- **Parse and chunk** by *semantic section*, so a passage is labelled `Skills` or
  `Requirements` rather than `chunk 7`.
- **Embed and index** with a local Hugging Face model into ChromaDB. No document text
  leaves your machine except the retrieved passages sent to Groq at question time.
- **Ask questions** and get an answer grounded in the retrieved passages, with `[1]`,
  `[2]` markers you can click to open the exact source text.
- **Stay private.** Every query is filtered by user id at a single choke point. One
  account cannot see, search, or delete another's documents.

### The citation model

This is the part worth looking at. A retrieved passage is shown under a highlighter swipe
in the source panel, with its filename, section, page, chunk id, and similarity score —
so a claim in the answer is traceable to a specific place in a specific document.

If retrieval finds nothing above the similarity floor, the language model is **never
called**. The system returns:

> I couldn't find enough evidence in your uploaded documents to answer this confidently.

That path exists so the product cannot bluff.

---

## Architecture

```mermaid
flowchart TD
    U[User] --> R[Register / Login · JWT]
    R --> UP[Upload document]

    subgraph Ingest [Ingestion · synchronous]
        UP --> P[Parse · PDF/DOCX/TXT/MD]
        P --> C[Clean text]
        C --> CH[Section-aware chunking<br/>800 chars / 150 overlap]
        CH --> E[HF embeddings · CPU]
    end

    E --> V[(ChromaDB<br/>vectors only)]
    CH --> M[(MySQL<br/>chunk text + metadata)]

    Q[Question] --> HY

    subgraph Retrieve [Hybrid retrieval]
        HY[Dense + BM25] --> RRF[Reciprocal rank fusion]
        RRF --> FL[Similarity floor]
        FL --> MMR[MMR diversity]
        MMR --> QT[Per-type quota]
    end

    V --> HY
    QT --> G{Any evidence?}
    G -- no --> NE[Honest refusal<br/>LLM never called]
    G -- yes --> LLM[Groq · grounded prompt]
    LLM --> A[Answer + citations]
    M --> A
```

**Layering.** Routes are thin — validate, inject the user, call one service, return a
schema. Services own the logic. `app/rag/` is a standalone package that imports nothing
from FastAPI or SQLAlchemy, which is what makes chunking and retrieval testable without a
running server.

**Storage split.** MySQL is the system of record: users, documents, chunk *text* and
metadata, chat history. ChromaDB stores vectors only. Chunk text lives in MySQL as well
so clicking a citation is a plain database read, not a second vector query.

---

## Retrieval

Plain top-k similarity search fails this product in a specific way: ask *"which
requirements am I missing?"* and a long resume fills every slot, so no job-description
chunk is retrieved and the answer is confidently one-sided.

Four mechanisms address that:

| Mechanism | Fixes |
|---|---|
| **Hybrid dense + BM25**, fused by reciprocal rank | Embeddings blur exact tokens — `Kubernetes`, `Temporal`, `c++`. BM25 catches them. |
| **Similarity floor** | Weak matches are dropped, not padded in to reach `top_k`. |
| **MMR diversity** | Five near-identical chunks of one Skills block cannot crowd out everything else. |
| **Per-document-type quota** | A resume-vs-JD question always retrieves both sides. |

Ranks are fused rather than scores, because cosine similarity sits in `[0, 1]` while BM25
is unbounded and corpus-dependent — there is no principled way to add them.

### One hard-won detail

Section headings are kept **inside** the chunk body, not only in metadata. A Requirements
block listing `Docker and Kubernetes` scored **0.000** on BM25 against a question about
requirements, purely because the word "requirements" never appeared in its text. Both
rankers failed for the same reason, and adding BM25 alone changed nothing. Carrying the
canonical heading into the body took that chunk from unretrievable to `0.240`.

---

## Tech stack

**Backend** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, MySQL 8 (PyMySQL),
ChromaDB 1.5, sentence-transformers, langchain-text-splitters, rank-bm25, Groq, PyJWT,
passlib/bcrypt.

**Frontend** — React 18, Vite, TypeScript, Tailwind CSS v4, Axios, React Router, Lucide.

**Testing** — pytest against a real MySQL test database with a fake embedder and fake LLM
injected for determinism; Vitest and React Testing Library on the frontend.

```
172 backend tests · 22 frontend tests · zero warnings
```

---

## Project structure

```
RAG_PRO/
├── backend/
│   ├── app/
│   │   ├── api/         thin routers: auth, documents, chat, dashboard
│   │   ├── core/        config, security, logging, exceptions
│   │   ├── models/      SQLAlchemy ORM (10 tables)
│   │   ├── schemas/     Pydantic contracts
│   │   ├── services/    business logic
│   │   ├── rag/         parsers · chunker · embedder · vector_store
│   │   │                lexical · retriever · prompts · llm · chain
│   │   └── database/    engine, session, get_db
│   ├── tests/
│   ├── scripts/         create_database.sql, init_db.py
│   └── main.py
├── frontend/src/
│   ├── components/      ui/ · documents/ · chat/
│   ├── pages/           Login, Register, Dashboard, Documents, Chat, Settings
│   ├── context/         Auth, Theme, Toast
│   ├── services/        typed API clients
│   └── styles/          tokens.css — the whole palette
├── docs/superpowers/    the approved design spec and implementation plan
├── samples/             resume, job description, company info
└── .env.example
```

---

## Running it locally

### Prerequisites

- Python **3.12** (3.9 and 3.13+ will not work — see [Notes](#notes-and-gotchas))
- Node 20+
- MySQL 8 running locally

### 1. Database

Generate a password, then create the schema and a scoped user:

```sql
CREATE DATABASE IF NOT EXISTS resume_rag      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS resume_rag_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'rag_app'@'localhost' IDENTIFIED BY 'your-generated-password';
GRANT ALL PRIVILEGES ON resume_rag.*      TO 'rag_app'@'localhost';
GRANT ALL PRIVILEGES ON resume_rag_test.* TO 'rag_app'@'localhost';
FLUSH PRIVILEGES;
```

The grants are scoped to two schemas deliberately, so the application user cannot reach
anything else on the instance.

### 2. Configuration

```bash
cp .env.example .env
```

Fill in three values. Everything else has a working default.

| Variable | How to get it |
|---|---|
| `MYSQL_PASSWORD` | the password you just generated |
| `JWT_SECRET` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `GROQ_API_KEY` | free key from [console.groq.com](https://console.groq.com) |

`.env` is gitignored. It is the only place a secret should ever live.

### 3. Backend

```bash
cd backend
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt  # macOS/Linux

.venv/Scripts/python.exe scripts/init_db.py     # creates the 10 tables
.venv/Scripts/python.exe -m uvicorn main:app --reload --port 8000
```

The first run downloads the embedding model (~90MB) and PyTorch (~2.5GB), so allow time.
Swagger UI is at `http://localhost:8000/docs`.

### 4. Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

Vite proxies `/api` to port 8000, so no backend URL is compiled into the bundle.

### 5. Try it

Register, upload `samples/sample_resume.txt` as **Resume** and
`samples/sample_job_description.txt` as **Job description**, then ask:

> Which requirements from the job description are missing from my resume?

You should get an answer citing both files, with clickable `[n]` markers. Then ask
something the documents cannot support — *"Do I have experience with Haskell?"* — and
confirm it declines rather than inventing.

### Tests

```bash
cd backend  && .venv/Scripts/python.exe -m pytest -m "not slow"   # 172
cd frontend && npm test                                           # 22
```

`-m "not slow"` skips the one test that downloads the real embedding model.

---

## Configuration reference

| Variable | Default | Notes |
|---|---|---|
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | 384 dimensions |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | 131k context |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `150` | applied within a section, never across |
| `RETRIEVAL_TOP_K` | `6` | passages sent to the model |
| `SIMILARITY_THRESHOLD` | `0.15` | tuned for MiniLM; below this a chunk is dropped |
| `MMR_LAMBDA` | `0.6` | relevance vs diversity |
| `PER_TYPE_QUOTA` | `3` | max chunks from one document type |
| `MAX_UPLOAD_MB` | `10` | |

---

## API

All routes are under `/api`. Everything except register and login requires
`Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/register` | create an account, returns a token |
| `POST` | `/auth/login` | exchange credentials for a token |
| `GET` | `/auth/me` | current user |
| `POST` | `/documents/upload` | multipart upload; parses, chunks, embeds, indexes |
| `GET` | `/documents` | list, filter by `document_type`, search by filename |
| `GET` | `/documents/{id}` | document with its chunks |
| `DELETE` | `/documents/{id}` | removes rows, vectors, and the stored file |
| `POST` | `/chat` | ask a question, returns answer + sources |
| `GET` | `/chat` | list conversations |
| `GET` | `/chat/{id}` | one conversation with full history |
| `DELETE` | `/chat/{id}` | delete a conversation |
| `GET` | `/dashboard` | counts and recent activity |
| `GET` | `/health` | liveness |

Every failure returns the same envelope:

```json
{ "error": { "code": "not_found", "message": "Document not found.", "details": {} } }
```

A chat response looks like:

```json
{
  "session_id": 1,
  "answer": "The job description requires Docker and Kubernetes [2]...",
  "grounded": true,
  "latency_ms": 1840,
  "sources": [
    {
      "index": 2,
      "filename": "sample_job_description.txt",
      "section": "Requirements",
      "page": null,
      "chunk_id": "11:3",
      "similarity": 0.24,
      "content": "Requirements\nJava and Spring Boot, 3+ years..."
    }
  ]
}
```

`index` matches the `[n]` markers in `answer` — the alignment is structural, not
coincidental, so a citation always points at the passage it claims to.

---

## Security

- Passwords hashed with bcrypt; never logged, never returned.
- JWT with a pinned algorithm list, so a token cannot smuggle in `alg: none`.
- **Every** vector query passes through one function that applies the `user_id` filter.
  There is no second place a filter is built.
- Another user's resource returns **404, not 403**, so an endpoint cannot confirm that an
  id exists.
- Failed logins run bcrypt on both paths, so response *time* does not reveal what the
  identical error message conceals.
- Validation errors strip the submitted value before responding — a rejected password is
  never echoed back.
- Logs redact API keys, `user:password@host` connection strings, and exception tracebacks.

---

## Known limitations

Stated plainly, because a README that only lists strengths is not useful.

- **Resume-side retrieval on comparison questions is incomplete.** For *"which
  requirements am I missing?"* the system reliably retrieves the job description's
  Requirements block but may miss the resume's Skills block, and can then state that the
  resume omits skills it actually lists. The answer is honest about what was retrieved —
  it does not fabricate — but the retrieval is wrong. The likely fix is retrieving each
  side with its own targeted sub-query rather than the raw user question.
- **Scanned PDFs are rejected.** Image-only documents produce no text; there is no OCR.
- **Uploads are read fully into memory** before the size cap is applied.
- **Ingestion is synchronous.** Fine at this scale, and it keeps the status contract
  honest, but a very large document blocks its request.
- `/settings` overflows horizontally at 360px.

---

## Roadmap

**Slice B** — job match scoring, ATS-style analysis, skill extraction and normalisation,
interview question generation, resume improvement suggestions, and the job-application
workspace. Scores will be computed deterministically in Python with the language model
writing only the prose, so the same inputs always produce the same number.

**Slice C** — dashboard analytics and charts, Docker Compose, expanded test coverage.

Docker is **not** included yet. It was specified but never written or verified, and
shipping an untested compose file would be worse than shipping none.

---

## Notes and gotchas

**Python 3.12 specifically.** On 3.13+ `chroma-hnswlib` has no prebuilt Windows wheel and
pip falls back to compiling C++. ChromaDB 1.5 avoids that dependency at runtime, but the
pinned stack is verified on 3.12.

**MySQL passwords are percent-encoded** with `quote`, not `quote_plus`. The latter encodes
a space as `+`, which SQLAlchemy's URL parser does not decode back — a password containing
a space would silently fail authentication.

**The similarity floor is model-specific.** `0.15` suits all-MiniLM-L6-v2, whose cosine
similarities for genuinely related passages sit around 0.2–0.4. Change the embedding model
and this needs retuning.

---

## Design documents

The full design and the 20-task implementation plan are in `docs/superpowers/`. They
record the decisions *and* the rejected alternatives — why approach B over plain top-k,
why deterministic scoring over letting the model assign numbers, and why 404 rather than
403 on owner-scoped lookups.

---

## License

No license file yet — all rights reserved by default. Add one before reusing this.
