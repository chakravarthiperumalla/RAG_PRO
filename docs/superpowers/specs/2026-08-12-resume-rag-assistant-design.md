# Resume & Job Description RAG Assistant — Design

Date: 2026-08-12
Status: Approved
Location: `D:\Projects\RAG_PRO`

## 1. Purpose

A web application that lets a job seeker upload their resume, a job description,
company information and interview-prep material, then answers questions about job fit
using retrieval-augmented generation grounded strictly in those documents.

Every claim the system makes about the user's skills or experience must be traceable to
an uploaded document. The system never invents skills, experience, certifications,
projects, education or employer requirements. When retrieval finds no supporting
evidence, the system says so rather than answering from the language model's prior
knowledge.

## 2. Verified environment

Confirmed on the target machine before this design was written:

| Component | State |
|---|---|
| Target directory | `D:\Projects\RAG_PRO`, empty, git initialised for this project |
| Node | v24.15.0 |
| npm | 11.12.1 |
| MySQL | 8.0.33, service `MySQL80` running, root login verified |
| Git | present |
| winget | present |
| Python | 3.9.13 and 3.14.4 present; **3.12 to be installed** |
| Docker | **not installed** |

Two consequences follow from this table and are treated as constraints, not surprises:

- Python 3.12 must be installed before backend work begins. 3.14 has no PyTorch or
  onnxruntime wheels, so local Hugging Face embeddings are impossible on it; 3.9 is past
  end of life and newer LangChain and ChromaDB releases increasingly require >= 3.10.
- `docker-compose.yml` will be written to specification but **cannot be executed or
  verified** on this machine. The local (non-Docker) run path is the tested one. The
  README states this plainly rather than implying the Docker path has been exercised.

The MySQL instance already hosts 33 unrelated databases. This project creates exactly one
new database, `resume_rag`, plus `resume_rag_test` for the test suite, and modifies
nothing else.

## 3. Decisions

Recorded with their reasoning so they are not relitigated later.

| Decision | Choice | Why |
|---|---|---|
| Backend runtime | Python 3.12 | Full wheel support across torch, sentence-transformers, ChromaDB, LangChain |
| Embeddings | Local `sentence-transformers` on CPU | Free, offline, no rate limit; genuinely demonstrates Hugging Face embeddings |
| Frontend language | TypeScript | Backend schema drift becomes a compile error rather than a runtime `undefined` |
| Scoring | Hybrid — deterministic numbers, LLM prose | Same inputs always produce the same score, and the derivation is explainable |
| Theming | Light and dark, toggle in Settings | Built on CSS custom-property tokens from the first component |
| Retrieval | Approach B (scoped + thresholded + quota'd + MMR) | See section 6 |
| Vector store | ChromaDB embedded `PersistentClient` | No Docker available; no separate service to run |
| Delivery | Three slices, each independently runnable | Each slice ends with something the user can click |

### Rejected alternatives

- **Plain top-k retrieval.** A long resume can occupy every slot, so a resume-versus-JD
  question retrieves no JD chunks and answers confidently from one side only.
- **Hybrid BM25 + vector with cross-encoder rerank.** Highest retrieval quality and it
  catches exact tokens that embeddings blur, but it adds a second index to keep in sync
  and a second model to load (~90MB, +200-400ms per query). The retriever sits behind an
  interface so this can be added later if quality proves insufficient. Not in scope now.
- **LLM computes all scores.** Far less code, but the same resume and JD score
  differently across runs and the number cannot be explained or defended.
- **Fully deterministic analysis with no LLM.** Perfectly reproducible but the
  recommendations degrade into templated text.

## 4. Architecture

Two separate applications communicating over REST.

```
RAG_PRO/
├─ backend/
│  ├─ app/
│  │  ├─ api/         thin HTTP routes, one module per resource
│  │  ├─ core/        config, security, logging, exceptions
│  │  ├─ models/      SQLAlchemy ORM
│  │  ├─ schemas/     Pydantic request/response contracts
│  │  ├─ services/    business logic
│  │  ├─ rag/         parsers, chunker, embedder, vector_store, retriever, prompts, chains
│  │  ├─ database/    session, engine, migrations
│  │  └─ utils/
│  ├─ tests/
│  ├─ requirements.txt
│  └─ main.py
├─ frontend/
│  ├─ src/{components,pages,layouts,services,hooks,context,utils}/
│  ├─ package.json
│  └─ vite.config.ts
├─ chroma_data/        vector persistence (gitignored)
├─ uploads/            original files (gitignored)
├─ samples/            sample resume, JD, company doc for testing
├─ docs/
├─ .env.example
├─ docker-compose.yml
└─ README.md
```

### Layering rules

- **Routes are thin.** A route validates input, injects the authenticated user, calls one
  service method, and returns a Pydantic schema. No business logic in `api/`.
- **Services own logic** and are the only layer that touches both the database and `rag/`.
- **`rag/` is standalone.** It imports nothing from FastAPI and knows nothing about HTTP.
  This is what makes chunking and retrieval testable without a running server.
- **Dependency injection** supplies the DB session, current user, and RAG components, so
  tests substitute fakes without patching module globals.

### Storage split

MySQL is the system of record. ChromaDB stores vectors only.

- **MySQL:** users, documents, document_chunks (including chunk *text* and its metadata),
  job_applications, job_matches, skills, document_skills, chat_sessions, chat_messages,
  analysis_results.
- **ChromaDB:** one collection, embeddings plus a metadata mirror
  (`user_id`, `document_id`, `document_type`, `filename`, `page`, `chunk_id`, `section`).

Embeddings are never stored in MySQL. Chunk text is deliberately stored in MySQL as well
as Chroma so the citation panel can display source text without a vector query.

## 5. Data flow

```mermaid
flowchart TD
    U[User] --> R[Register / Login  JWT]
    R --> UP[Upload document]
    UP --> P[Parse  PDF / DOCX / TXT / MD]
    P --> C[Clean text]
    C --> CH[Section-aware chunking]
    CH --> E[HF embeddings  CPU]
    E --> V[(ChromaDB)]
    CH --> M[(MySQL document_chunks)]
    Q[User question] --> QE[Embed query]
    QE --> RET[Retriever B]
    V --> RET
    RET --> G[Groq LLM  grounded prompt]
    G --> A[Answer + citations]
    M --> A
```

## 6. Retrieval — approach B

The retriever is the component that makes the anti-hallucination contract hold.

1. **Hard `user_id` filter.** Applied inside a single choke-point function that is the
   only code path issuing a Chroma query. Isolation cannot be forgotten at a call site
   because there is only one call site.
2. **Optional scoping** by `document_type` or job application, so a question about a
   specific application does not retrieve another application's job description.
3. **Similarity floor.** Configurable threshold. Chunks below it are dropped, not padded
   in to reach `top_k`.
4. **Per-document-type quota.** A resume-versus-JD question is guaranteed chunks from
   both sides, so one long document cannot monopolise the context window.
5. **MMR diversity pass.** Prevents five near-identical chunks of the same Skills section
   from crowding out everything else.
6. **Empty-result path.** If nothing clears the floor, the LLM is never called. The
   system returns the explicit "not enough evidence in your uploaded documents" response.

`top_k`, the similarity threshold, quotas and the MMR lambda are all configurable through
environment variables.

## 7. Chunking

Chunking is section-aware rather than blind fixed-size splitting.

- Detect resume sections (Skills, Experience, Education, Projects, Certifications) and
  job-description sections (Responsibilities, Requirements, Qualifications) using heading
  heuristics.
- Split *within* each detected section using a recursive character splitter at
  `chunk_size = 800`, `chunk_overlap = 150`, both configurable.
- Carry the section label into chunk metadata.

The section label is what turns a citation from `Resume.pdf — chunk 7` into
`Resume.pdf — Skills`, which is the difference between a usable and a useless citation.

## 8. Citations

- `chunk_id` is deterministic: `{document_id}:{chunk_index}`.
- Chunk text lives in MySQL, so clicking a citation opens the source panel from a normal
  database read.
- Every RAG response returns a `sources` array of `{document_id, filename, page, section,
  chunk_id}`.
- The frontend renders inline citation markers that open a side panel showing the source
  document, section, and the actual retrieved text.

## 9. Scoring engine

Numbers are computed in Python; the language model writes only prose, and is given the
computed facts so it cannot contradict them.

- A YAML skill taxonomy with an alias table normalises variants
  (`React.js | React JS | ReactJS -> React`; `Amazon Web Services -> AWS`).
- Categories: Programming Languages, Frameworks, Databases, Cloud, DevOps, AI/ML, Tools,
  Soft Skills.
- Embedding similarity catches near-misses the alias table does not cover, above a
  configurable threshold, reported as *partially matched* rather than matched.
- Sub-scores (skills, experience, education, projects, certifications) are computed by
  explicit rules and combined with documented weights into the overall score.
- Groq then writes concerns, recommendations, resume rewrites and interview questions,
  grounded on the computed result and the retrieved chunks.

Where the resume contains no evidence for a requirement, the output says
"Not found in the provided documents" rather than inferring it.

The ATS score is labelled **"Estimated ATS-style compatibility"** everywhere it appears,
in both the API response and the UI, and is never presented as a real vendor's score.

## 10. Security

- JWT authentication; passwords hashed, never logged.
- Every document, chunk, analysis and chat row is scoped to `user_id` at the query layer.
- The Chroma choke-point function makes cross-user vector retrieval structurally
  impossible rather than merely unlikely.
- Upload validation: extension and MIME allowlist, size limit, empty-document rejection,
  corrupt-file handling.
- Secrets only in `.env`, which is gitignored from the first commit. Only the dedicated
  `rag_app` MySQL user's credentials go in `.env`; the root password is used once,
  interactively, to create the database and that user, and is never written to a file.
- CORS restricted to the frontend origin.
- The Groq API key supplied during planning was pasted in plaintext into a chat
  transcript. The README instructs the user to rotate it at console.groq.com once the
  project is working.

## 11. Error handling

One exception hierarchy — `DocumentParseError`, `EmbeddingError`, `VectorStoreError`,
`LLMError`, `NoRelevantContextError`, `AuthError` — mapped by FastAPI exception handlers
to a single JSON error envelope.

Covered failure modes: invalid file type, empty document, corrupt PDF, Groq API failure,
embedding failure, ChromaDB failure, MySQL connection failure, invalid or expired JWT,
missing document, and no relevant retrieval results.

LLM and embedding calls use bounded retry with backoff. A Groq outage produces a clear
503, never a fabricated answer.

Logging records uploads, processing, retrieval, API requests, errors and LLM failures. It
never records API keys, passwords, or full document contents.

## 12. Testing

- **Backend:** pytest against a separate `resume_rag_test` database, with a fake embedder
  and fake LLM injected through dependency injection so chunking, retrieval and RAG
  assertions are deterministic and cost nothing. Coverage: authentication, upload,
  parsing, chunking, retrieval, RAG response shape, job matching, ATS analysis, and
  user-isolation tests proving one user cannot reach another's documents or vectors.
- **Frontend:** Vitest and React Testing Library over login, upload, dashboard, job
  analysis and chat.
- **Fixtures:** sample resume, job description and company document committed in
  `samples/`.

## 13. Delivery slices

| Slice | Contents | Verified by |
|---|---|---|
| **A** | Config, MySQL schema, JWT auth, upload and parsing (PDF/DOCX/TXT/MD), section chunking, HF embeddings, ChromaDB, retriever B, Groq RAG chat with citations, and the UI for those | Register, upload a real resume and JD, ask a question, click a citation |
| **B** | Job match analysis, ATS analyser, skill engine, interview question generator, resume improvement, job application workspace | Run all five engines against real documents |
| **C** | Dashboard analytics and charts, both themes polished, backend and frontend tests, Docker files, README | `pytest`, `npm test`, reading the README |

Each slice ends with a report of what was built, which files changed, how to run it, and
any issues found.

## 14. Open items

- The exact Groq model id is confirmed against the live `/models` endpoint during Slice A
  rather than assumed from memory, then recorded as `GROQ_MODEL` in `.env`.
- `docker-compose.yml` ships unverified, as stated in section 2.
