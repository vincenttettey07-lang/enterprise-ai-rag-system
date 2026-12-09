# VinBase

An enterprise knowledge assistant for securely uploading company documents, indexing their contents, and answering employee questions with retrieval-augmented generation (RAG). VinBase combines role-based access control, document-level permissions, semantic and keyword retrieval, reranking, and Groq-hosted language models.

## Features

- JWT authentication and configurable public registration
- Administrator, custom-role, and employee access flows
- Department and role-based document permissions
- PDF, DOCX, TXT, image, and scanned-document ingestion
- OCR support through Tesseract
- Chunking, embeddings, ChromaDB vector search, and SQLite keyword search
- Hybrid candidate retrieval and reranking
- Query rewriting and grounded answer generation
- Natural responses to greetings, with company questions still grounded in retrieved documents
- Conversation history and source citations
- Background document-ingestion jobs with retries and lease renewal
- Audit and model-usage observability
- RAG quality and answer evaluation datasets and runners
- React employee/admin dashboard and FastAPI backend

## Architecture

```text
React/Vite UI
      |
      | HTTP / REST
      v
FastAPI API
  |-- Authentication and RBAC
  |-- Document administration
  |-- Employee and conversation APIs
  `-- Knowledge search and chat
      |
      +-- SQLite: users, roles, permissions, documents, chats, jobs
      +-- ChromaDB: document embeddings
      +-- Groq: chat, query rewriting, vision, and evaluation
      `-- Background worker: document ingestion
```

## Repository layout

```text
enterprise_ai_assistant/
├── backend/
│   ├── admin/
│   ├── auth/
│   ├── chat/
│   ├── ingestion/
│   ├── jobs/
│   ├── rag/
│   ├── database.py
│   ├── main.py
│   └── worker.py
├── frontend/react-app/
├── migrations/
├── tests/
├── .env.example
├── Dockerfile
└── requirements.txt
```

## Prerequisites

- Python 3.13 or 3.14
- Node.js 18 or newer
- npm
- Tesseract OCR for image/scanned-document ingestion
- A Groq API key

For OCR on Debian/Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y tesseract-ocr
```

## Local setup

### 1. Create the Python environment

```bash
cd enterprise_ai_assistant
python -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Set at least `JWT_SECRET_KEY` and `GROQ_API_KEY`. Generate a strong JWT secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 3. Apply database migrations

```bash
python -m alembic upgrade head
```

### 4. Create the initial administrator

```bash
python -m backend.create_admin
```

The script prompts for a full name, email, and a password of at least 12 characters.

### 5. Start the backend API

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

API documentation is available at:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health: `http://127.0.0.1:8000/health`
- Readiness: `http://127.0.0.1:8000/health/ready`

### 6. Start the background worker

In a second terminal:

```bash
cd enterprise_ai_assistant
source venv/bin/activate
python -m backend.worker
```

The worker processes document-ingestion jobs and is required for uploaded documents to become searchable.

### 7. Start the React frontend

In a third terminal:

```bash
cd enterprise_ai_assistant/frontend/react-app
npm install
npm run dev
```

Open the Vite URL printed in the terminal, normally `http://localhost:5173`.

The frontend proxies `/api` requests to `http://127.0.0.1:8000` by default. Override the proxy target with `API_PROXY_TARGET`, or build against a deployed API by setting `VITE_API_BASE_URL`.

## Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///enterprise_assistant.db` | SQLAlchemy database URL |
| `JWT_SECRET_KEY` | - | Secret used to sign access tokens |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Access-token lifetime |
| `LLM_PROVIDER` | `groq` | Configured language-model provider |
| `GROQ_API_KEY` | - | Groq API credential |
| `GROQ_CHAT_MODEL` | `llama-3.3-70b-versatile` | Answer-generation model |
| `GROQ_QUERY_REWRITE_MODEL` | `llama-3.3-70b-versatile` | Query-rewriting model |
| `GROQ_EVAL_MODEL` | `llama-3.3-70b-versatile` | Evaluation model |
| `GROQ_VISION_MODEL` | `meta-llama/llama-4-scout-17b-16e-instruct` | Image-description model |
| `GROQ_TIMEOUT_SECONDS` | `60` | Groq request timeout |
| `VISION_ENABLED` | `true` | Enables image extraction and vision descriptions |
| `ALLOW_PUBLIC_REGISTRATION` | `false` | Allows account creation through `/auth/register` |
| `CORS_ORIGINS` | - | Comma-separated frontend origins allowed to call the API |
| `WORKER_POLL_INTERVAL` | `2` | Seconds between empty worker queue polls |
| `VITE_API_BASE_URL` | `/api` | Browser-facing API base URL |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | Vite development proxy target |

Keep `.env` out of source control.

## Main API areas

| Area | Prefix | Purpose |
| --- | --- | --- |
| Authentication | `/auth` | Login, registration, invitations, and account data |
| Administration | `/admin` | Users, departments, roles, permissions, usage, and audit data |
| Documents | `/admin/documents` | Upload, indexing, lifecycle, and document permissions |
| Employee | `/employee` | Employee-facing account endpoints |
| Knowledge | `/knowledge` | Search the authorized company knowledge base |
| Chat | `/chat` | Generate grounded answers and manage conversations |

All protected endpoints require a bearer token:

```http
Authorization: Bearer <access-token>
```

### Login protection

The backend rate-limits login attempts in a rolling 15-minute window:

- Up to 5 attempts per account.
- Up to 30 attempts per client IP.

Blocked login requests receive HTTP `429` and a `Retry-After` header. Successful
authentication clears that account's prior attempts; attempts from successful
logins still count toward the client-IP limit. The limiter reserves attempts
under a database lock shared across workers and stores keyed HMAC identifiers
and timestamps, not raw email addresses or IP addresses. Apply the new database
migration with `python -m alembic upgrade head` before deploying this change.
When running behind a reverse proxy, configure Uvicorn to trust forwarded
headers only from that proxy; do not trust client-supplied forwarding headers.

Invalid credentials and inactive accounts return the same `401` response.
Failed password checks for unknown accounts also perform a password-hash
verification to reduce timing-based account enumeration.

## Administrator document management

Sign in using an administrator account, then open **Documents** in the administrator console. From this screen an administrator can:

- Upload PDF, DOCX, TXT, PNG, JPG/JPEG, WEBP, and TIFF files (maximum 20 MB per file).
- Choose who can access a document: all employees, administrators only, selected departments, selected roles, or a department-and-role combination.
- Queue uploaded files for indexing and see their current processing status. Keep the background worker running so queued files become searchable.
- Update access settings for existing documents.
- Replace a document with a new version while the current version remains active until the replacement finishes indexing.
- Review version history and soft-delete a document and its versions from the knowledge base.
- Retry processing for documents that have not completed indexing.

Uploads are validated against their file contents, and duplicate files are rejected. Failed uploads or indexing operations display an error in the administrator console; use **Jobs** to inspect and retry failed background work.

## Testing

Run the backend suite from the project directory:

```bash
cd enterprise_ai_assistant
source venv/bin/activate
python -m pytest -q
```

Build the frontend:

```bash
cd enterprise_ai_assistant/frontend/react-app
npm run build
```

Evaluation datasets are under `tests/evaluation/`. Run their utilities with:

```bash
python -m backend.rag.run_evaluation
python -m backend.rag.run_answer_evaluation
```

## Docker

The provided Compose deployment starts the API, ingestion worker, and React frontend:

```bash
cd enterprise_ai_assistant
cp .env.example .env
# Set a generated JWT_SECRET_KEY and GROQ_API_KEY in .env, then:
docker compose up -d --build
docker compose exec api python -m backend.create_admin
```

Create the initial administrator when prompted. Open `http://localhost`; the API is also available at `http://localhost:8000`, and `/api` on the frontend is proxied to it. Check readiness at `http://localhost:8000/health/ready`.

The deployment stores SQLite, uploads, logs, and ChromaDB in the `vinbase_data` named volume. Run database migrations automatically on API startup. A separate worker container processes queued ingestion jobs.

For a platform that does not use Compose, build and run the API and worker separately:

```bash
docker build -t enterprise-ai-rag-api .
docker run --rm -p 8000:8000 --env-file .env -v vinbase_data:/app/data enterprise-ai-rag-api
docker run --rm --env-file .env -v vinbase_data:/app/data enterprise-ai-rag-api python -m backend.worker
```

The Docker image includes Tesseract OCR. Mounting persistent storage preserves uploads and vector-store state when containers restart.

## Production notes

- Replace SQLite with a managed database if concurrent writes or multi-instance deployment are required.
- Mount persistent storage for `data/uploads`, `data/vector_store`, and `data/logs`.
- Use a secret manager instead of a plain `.env` file.
- Configure HTTPS and secure browser cookie/token handling at the deployment boundary.
- Run at least one dedicated worker for document-ingestion jobs.
- Add an administrative deployment for the React build or serve `frontend/react-app/dist` behind the API gateway.
- Configure log forwarding and monitoring for `/health/ready`, audit events, and job failures.

## Troubleshooting

### The API cannot connect to Groq

Confirm `GROQ_API_KEY` is set and that the configured chat, rewrite, evaluation, and vision model names are available to the account.

### Uploaded documents remain queued

Verify that `python -m backend.worker` is running and check worker logs for ingestion or OCR errors.

### A deployed frontend returns 404 when calling the API

The Vite `/api` proxy only runs during local development. For a static frontend deployment, either configure the web host to proxy `/api` to the FastAPI service, or set `VITE_API_BASE_URL` to the backend API origin when building the frontend (for example, `VITE_API_BASE_URL=https://api.example.com npm run build`). Rebuild and redeploy after changing this build-time setting. If the frontend and API use different origins, add the frontend origin to the API's `CORS_ORIGINS` setting.

### Readiness reports the vector store unavailable

Confirm that `data/vector_store/` is writable and that the process has permission to create and maintain ChromaDB files.

### OCR is unavailable

Install Tesseract and confirm `tesseract --version` succeeds in the API and worker environments.