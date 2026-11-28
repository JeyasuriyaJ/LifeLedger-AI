# LifeLedger AI

LifeLedger AI is a personal finance and record-management application. It brings spending, upcoming commitments, and financial documents into one place. An AI assistant is designed to answer questions using the user's authorized records and documents, with references to supporting evidence.

**Project status** · Partial implementation. The ledger API, private processing service, migrations, and initial React client are present. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for verified workflows and [TODO.md](TODO.md) for remaining MVP work.

## Problem statement

Financial information is scattered across bank apps, merchant portals, insurer and lender accounts, email, paper records, and spreadsheets. This makes it hard to see what is due, confirm what has been paid, understand spending trends, or find a receipt or warranty when it is needed.

## Project objectives

- Give individuals a searchable record of income, spending, payments, and upcoming commitments.
- Make overdue and upcoming obligations visible alongside budgets, recurring commitments, and spending trends.
- Preserve important documents and financial history, including the provenance of reviewed document extractions.
- Answer questions using evidence from the user's own data and communicate when that evidence is insufficient.
- Protect sensitive records through ownership checks, private storage, and auditable financial changes.

## Key features

### Planned MVP

- **Individual accounts** with email and password authentication, profile and preference management, password reset, and session revocation.
- **Manual financial tracking** for expenses, income, categories, monthly budgets, and payment methods. Dashboards and backend-calculated analytics cover spending, income, payments, and budget performance.
- **Recurring commitments** for household bills, subscriptions with price history, insurance premiums, and loan installments. The ledger tracks expected obligations and records actual payments.
- **Asset records** with warranties, maintenance history, and associated documents.
- **Private document management** for PDF, JPEG, and PNG uploads, with asynchronous OCR and user review of extracted information.
- **AI financial assistant** with conversation history, owner-scoped retrieval, and citations when supporting records are available. Any proposed financial change requires explicit user confirmation.
- **Reminders and notifications** delivered in-app and by email when configured. Audit logging and soft archiving preserve relevant history.

### Future scope

Potential enhancements include multi-user household collaboration with invitations and shared records, bank and card integrations, transaction auto-categorization, merchant matching, native mobile apps, push notifications, currency conversion, net-worth and investment tracking, recurring transaction detection, advanced document redaction, and user-confirmed automated actions. Household bills are part of the individual-account MVP. Household collaboration is future scope.

## Technology stack

| Layer | Planned technology |
| --- | --- |
| Frontend | React, Vite, TypeScript, Tailwind CSS |
| Backend | Java 21, Spring Boot, Spring Security, Spring Data JPA, Hibernate |
| Database | PostgreSQL as the primary database, pgvector for similarity search, Flyway for schema migrations |
| Cache and coordination | Redis |
| AI service | Python, FastAPI |
| Document storage | S3-compatible private object storage |
| Communication | REST API and Spring WebSocket with STOMP |
| Infrastructure | Docker and GitHub Actions |

## High-level system architecture

```mermaid
flowchart LR
    Web["React web app"] -->|"REST and WebSocket/STOMP"| API["Spring Boot public API"]
    API -->|"Financial records, metadata, and job state"| DB[("PostgreSQL + pgvector")]
    API -->|"Cache and coordination"| Cache[("Redis")]
    API -->|"Presigned document access"| Store[("Private S3-compatible storage")]
    API -->|"Authenticated internal HTTP"| AI["Private Python / FastAPI AI service"]
    AI -->|"Owner-scoped retrieval"| DB
    AI -->|"Authorized document processing"| Store
    AI -->|"OCR and model requests"| Providers["AI providers"]
```

Spring Boot is the public API and runs as a modular monolith. It handles user authentication, authorization, domain rules, and background job orchestration. The web app uses REST for application operations and WebSocket/STOMP for job and notification updates. Document transfers use short-lived, backend-issued presigned URLs.

FastAPI is a private internal service for document processing, embeddings, retrieval, and AI answers. Spring Boot authenticates internal requests, supplies the resolved user scope, and validates returned sources. PostgreSQL is the system of record for financial data, document metadata, and durable job state. Private object storage holds original document bytes, and Redis provides ephemeral caching and coordination.

## Financial domain model

| Concept | What it records | Example |
| --- | --- | --- |
| **Expense** | Recognized spending for a date, category, amount, currency, and status. Completed expenses contribute to expense analytics by default. | A completed grocery purchase. |
| **Obligation** | An expected payment instance with a due date and an outstanding balance. | A scheduled loan installment. |
| **Payment** | An actual transfer recorded with its amount, currency, and payment date. Each payment targets exactly one obligation, expense, or eligible maintenance record. | A partial payment toward the installment obligation. |

The separation lets the dashboard answer three different questions: how much was spent, what is still due, and how much was paid. Multiple payments can settle one obligation, and each payment updates the obligation in the same database transaction. An expense can also have multiple linked payments, while spending analytics count its recognized amount only once. A maintenance record can receive a payment when both its cost and currency are present, subject to the payment validation rules.

## Repository structure

- `backend/` contains the Spring Boot API and Flyway migrations.
- `frontend/` contains the React/Vite client.
- `ai-service/` contains the private FastAPI worker and its unit tests.
- `scripts/` contains the HTTP acceptance suite and its local document fixture.
- `docs/` contains the four approved design documents.

## Documentation

| Document | Contents |
| --- | --- |
| [Product requirements](docs/PRD.md) | MVP scope, user stories, acceptance criteria, and future enhancements |
| [System design](docs/SYSTEM_DESIGN.md) | Architecture, runtime boundaries, background processing, and deployment design |
| [Database design](docs/DATABASE_DESIGN.md) | Entity relationships, ownership, database constraints, and Flyway migration policy |
| [API specification](docs/API_SPECIFICATION.md) | Public API contracts, DTOs, validation, errors, and authorization rules |

## Run the current checkpoint on Windows

Install a full JDK supporting Java release 21, Maven 3.9, PostgreSQL 17, and Node.js 22 or 24 with npm. Set `JAVA_HOME` to the JDK. Start PostgreSQL and create a dedicated local database and login that owns its schema. The example below uses database and login name `lifeledger`. Flyway applies migrations on API startup. Retain the database and reuse the signing key across restarts.

In PowerShell, from the repository root, provide your database password and a random signing secret. Store them in your local secret configuration. For a first-run signing secret, the following command generates 32 random bytes without displaying them.

```powershell
$env:DATABASE_URL = 'jdbc:postgresql://127.0.0.1:5432/lifeledger'
$env:DATABASE_USER = 'lifeledger'
$env:DATABASE_PASSWORD = [Net.NetworkCredential]::new('', (Read-Host 'Database password' -AsSecureString)).Password
$key = New-Object byte[] 32
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($key)
$rng.Dispose()
$env:JWT_SECRET = [Convert]::ToBase64String($key)
Set-Location backend
mvn package
java -jar target/lifeledger-0.1.0.jar
```

In another terminal from the repository root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to Spring Boot on loopback port 8080. Register an account, create a bill with a due date, then open Obligations. Use Refresh after the background scheduler runs. Record payments in the same currency as the obligation.

### Optional local integrations

The core ledger starts with the database and JWT settings above. To process documents, provision a private S3-compatible bucket with browser PUT CORS limited to the frontend origin. Set `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, and `S3_SECRET_KEY` on the backend. Optional settings include `S3_PUBLIC_ENDPOINT` for the browser-reachable address and `S3_REGION`. The default upload limit is 10 MiB.

For the worker, install `ai-service/requirements.txt` in a Python virtual environment (Python 3.10 was used here). From `ai-service/`, run `python -m uvicorn service:app --host 127.0.0.1 --port 8001`. Set a random `INTERNAL_TOKEN` of at least 32 characters on both processes and `AI_SERVICE_URL=http://127.0.0.1:8001` on the backend before startup.

- The worker defaults to local PDF text extraction. `OCR_PROVIDER=disabled` disables extraction. The optional `tesseract` adapter requires a separately installed local executable.
- The assistant defaults to disabled. `AI_PROVIDER=local-evidence` enables local excerpt retrieval. The optional Ollama adapter requires an operator-supplied service and model, using `AI_PROVIDER=ollama`, `AI_MODEL`, and `OLLAMA_URL`. No model is downloaded by the app.
- SMTP is optional. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER`, `SMTP_PASSWORD`, and `PUBLIC_ORIGIN` as appropriate for your own TLS-enabled mail server. Live delivery remains unverified.

### Build and test

- In `frontend/`, run `npm.cmd ci` then `npm.cmd run build` for TypeScript and the production bundle.
- In `backend/`, run `mvn package`. The HTTP integration suite is a separate command.
- From the root, set `TEST_DATABASE_URL` to a **disposable** PostgreSQL database owned by `DATABASE_USER`. Set `DATABASE_PASSWORD` and `JWT_SECRET` as above. Run `python scripts/acceptance.py`. It starts and restarts a dedicated API on port 18184, creates test accounts, and leaves their records in that test database.
- For all three HTTP workflows, install the worker requirements. In a separate test venv install `moto[server,s3]==5.1.17`. Set `MOTO_PYTHON` to that venv's Python executable and `TEST_WITH_DOCUMENTS=1` before running the suite. The fixture starts private local services on ports 18185 and 18186. Optional `TEST_SERVER_LOG` takes a path for local debugging.
- For browser workflows A and B, build the frontend and backend first and install Chrome. In a test Python environment install `playwright==1.56.0`. With the same disposable database and signing settings, run `python scripts/browser_acceptance.py` from the root. Leave `TEST_WITH_DOCUMENTS` unset. The suite runs Vite preview on loopback port 18187 and restarts its own API on port 18184. Run it separately from the HTTP suite.
- In the worker environment, install `httpx==0.28.1` for the test client, then run `python -m unittest -v test_service` from `ai-service/`.

Deployment packaging, staging verification, and the complete browser experience remain pending. See [the checkpoint](PROJECT_STATUS.md) before resuming development or planning deployment.

## API documentation reference

The planned browser-facing REST API is versioned under `/api/v1` and served by Spring Boot. The contract covers authentication, financial records, documents, notifications, analytics, and the AI assistant. It defines request and response formats, pagination, domain errors, and idempotency for payment creation. See the [API specification](docs/API_SPECIFICATION.md).

## Security and privacy

- Spring Security is responsible for authentication and server-side authorization. The design calls for secure password hashing, short-lived access tokens, and rotating, revocable refresh sessions.
- Queries and AI retrieval are scoped to the authenticated owner. Spring Boot rechecks citations for ownership before returning them.
- The design requires TLS in transit, infrastructure-managed encryption at rest, least-privilege credentials, and private document storage. Presigned document access is short-lived and ownership-checked.
- Financial corrections preserve audit history. Extracted data requires review before it becomes authoritative, and AI-generated changes require explicit user confirmation.
- The application excludes storage of banking credentials and card security codes. Sensitive credentials and document content are excluded from application logs.

## Development roadmap

The following work is planned from the documented MVP scope and its dependencies. Implementation dates are **To be configured during implementation.**

1. Establish the application foundations, including accounts, ownership checks, and the Flyway-managed schema.
2. Build the financial ledger, commitment schedules, payment reconciliation, budgets, and analytics.
3. Add private document workflows, OCR review, reminders, and notification delivery.
4. Integrate the private AI service and verify owner-scoped retrieval and source attribution.

Open decisions include the expense status transition graph, external provider choices, and document retention. The [system design](docs/SYSTEM_DESIGN.md) and [API specification](docs/API_SPECIFICATION.md) track these decisions.

## Testing strategy

Planned automated coverage follows the PRD acceptance criteria and definition of done.

- Verify financial calculations, currency grouping, recurrence deduplication, partial settlement, payment idempotency, and transactional obligation updates.
- Verify authentication, session revocation, ownership isolation, private document access, and AI citation scoping.
- Verify upload validation, asynchronous extraction and review, and reminder deduplication and delivery state.
- Test Flyway migrations and validate persistence mappings against a migrated database. Exercise core flows end to end in staging and test backup restoration.

The proposed CI workflow includes compilation, automated tests, dependency checks, and Docker builds. Test frameworks and execution commands are **To be configured during implementation.**

## Contribution guidelines

For design changes, identify the affected requirement or contract and update the relevant specifications together. Record unresolved decisions explicitly. For implementation changes, follow the PRD definition of done, including validation, authorization, relevant audit requirements, edge-case handling, passing automated tests, and updated documentation. See the [product requirements](docs/PRD.md#12-definition-of-done).

## License

A project license has yet to be specified.
