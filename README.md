# DocuMind AI

DocuMind AI is a document question-answering API. It extracts text from uploaded files, splits the text into chunks, creates Gemini embeddings, searches for relevant chunks with PostgreSQL and pgvector, and uses Gemini to answer with citations.

The current repository contains the backend API. The `frontend/` directory is empty.

## Features

- Upload PDF, DOCX, and TXT documents (maximum size: 20 MB per file).
- Extract text and retain PDF page numbers. Scanned PDFs require OCR, which is not included.
- Split extracted text into overlapping chunks and create 768-dimensional embeddings.
- Search embedded chunks by cosine similarity, optionally limiting the search to selected documents.
- Return answers with source citations and retrieval scores.
- Delete a document and its related database records.

## Requirements

- Python 3.10 or later.
- PostgreSQL with the pgvector extension installed and enabled.
- A Google Gemini API key with access to the embedding and text-generation models used by the application.

The application expects `gemini-embedding-001` for embeddings and currently sets the generation model to `gemini-3.5-flash` in `backend/app/generation.py`.

## Setup

### 1. Create a Python environment

From the repository root, run these commands in PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install "psycopg[binary]"
```

`psycopg` is the PostgreSQL driver used by the configured SQLAlchemy URL. It is listed separately because it is not currently included in `requirements.txt`.

### 2. Configure environment variables

Still in the `backend/` directory:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require
GEMINI_API_KEY=your_gemini_api_key
```

Use the connection string supplied by your PostgreSQL provider. The database must have pgvector enabled; if you manage the database directly, enable it with:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Keep `.env` private. It is ignored by Git; commit only `.env.example`. `GEN_MODEL` appears in the example file but is not currently read by the application; change the constant in `backend/app/generation.py` to select a different generation model.

### 3. Create database tables

From `backend/`:

```powershell
python create_table.py
```

This creates the tables defined by the SQLAlchemy models. It does not install or enable the PostgreSQL pgvector extension.

### 4. Start the API

From `backend/`:

```powershell
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Interactive OpenAPI documentation is at `http://127.0.0.1:8000/docs`; the alternative documentation UI is at `http://127.0.0.1:8000/redoc`.

## Document processing

Upload and process a document with the API:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents" `
  -F "file=@C:\path\to\document.pdf"
```

The response contains a `document_id`. Process, split, and embed it in one request:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents/{document_id}/ingest"
```

The document moves through these states:

```text
uploaded -> processed -> chunked -> embedded
```

Only embedded documents can be searched. The individual processing endpoints are also available:

1. `POST /documents/{document_id}/process` — extract text into pages.
2. `POST /documents/{document_id}/chunk` — split pages into chunks.
3. `POST /documents/{document_id}/embed` — create and store embeddings.

## API reference

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/documents` | Upload a PDF, DOCX, or TXT file. |
| `GET` | `/documents` | List documents and their processing status. |
| `GET` | `/documents/{document_id}/pages` | List extracted page previews. |
| `GET` | `/documents/{document_id}/chunks` | Retrieve chunks for a document. |
| `POST` | `/documents/{document_id}/process` | Extract document text. |
| `POST` | `/documents/{document_id}/chunk` | Create text chunks. |
| `POST` | `/documents/{document_id}/embed` | Generate embeddings. |
| `POST` | `/documents/{document_id}/ingest` | Run the processing pipeline. |
| `DELETE` | `/documents/{document_id}` | Delete a document. |
| `GET` | `/search` | Retrieve relevant chunks. |
| `POST` | `/ask` | Generate an answer from retrieved chunks. |

### Search example

```text
GET /search?q=What%20is%20the%20minimum%20word%20count&k=5
```

Optional document filters can be repeated:

```text
GET /search?q=minimum%20word%20count&k=5&document_ids=<uuid>
```

### Ask request

The request model defines `question`, `k` (1–10, default 5), and optional `document_ids`:

```json
{
  "question": "Bài Task 2 cần viết ít nhất bao nhiêu từ?",
  "k": 5,
  "document_ids": ["00000000-0000-0000-0000-000000000000"]
}
```

The response includes `answer`, cited `sources`, and retrieval statistics. Sources contain the document name, page number, similarity score, and matching text.

## Known issues and limitations

- The current `/ask` handler accesses `body.document_id`, but the request model defines `document_ids`. As written, `/ask` can fail before retrieval. Align the handler with the request model before relying on this endpoint.
- The current `GET /documents/{document_id}/chunks` implementation does not return the assembled chunk list.
- PDF support extracts embedded text only; OCR is not implemented for scanned PDFs.
- There is no authentication or authorization. Do not expose this API publicly without adding access controls.
- Automated application tests are not currently provided. `backend/test_db.py` is a manual Gemini embedding check and requires a configured API key.

## Repository notes

- Uploads are stored locally under `backend/data/uploads/` and are excluded from Git.
- Virtual environments, `.env` files, local databases, caches, and generated runtime hooks are excluded by `.gitignore`.
- Do not commit credentials, uploaded documents, or local database files.