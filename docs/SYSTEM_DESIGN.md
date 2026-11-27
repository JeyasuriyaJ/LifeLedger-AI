# LifeLedger AI — System Design Document

**Document Status:** Draft — Updated for Java 21 LTS  
**Version:** 1.1  
**Architecture:** Modular Monolith + Separate AI Service

---

## 1. System Overview

LifeLedger AI uses the following architecture:

- React/Vite frontend.
- Java 21 LTS and Spring Boot modular-monolith backend.
- Separate Python/FastAPI AI service.
- PostgreSQL with pgvector.
- Spring Data JPA and Hibernate for database access.
- Flyway for database migrations.
- Redis for caching, locks, and ephemeral coordination.
- S3-compatible object storage for documents.
- Spring WebSocket with STOMP for real-time updates.
- Spring-managed background workers for asynchronous processing.
- Docker for deployment.
- GitHub Actions for CI/CD.

The main Spring Boot backend owns:

- Authentication and authorization.
- User and account management.
- Database transactions.
- Financial business rules.
- Document metadata.
- Payment and obligation management.
- Background job orchestration.
- API endpoints.
- Audit logging.

The Python AI service owns:

- OCR and layout extraction.
- Document classification.
- Structured information extraction.
- Embedding generation.
- Vector retrieval.
- LLM question answering.
- Source attribution.

The architecture avoids unnecessary microservices. The main application remains a modular monolith, while model-dependent workloads are separated into Python because of their different runtime and scaling requirements.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    U[User Browser] --> F[React/Vite Frontend]

    F -->|REST JSON| B[Spring Boot Backend]
    F -->|WebSocket STOMP| B

    B -->|Spring Data JPA| P[(PostgreSQL + pgvector)]

    B -->|Cache and locks| R[(Redis)]

    B -->|Job records and outbox| P

    B --> W[Spring Background Workers]

    W --> B

    B -->|Presigned upload/download| S[(S3-Compatible Storage)]

    B -->|Authenticated internal API| A[Python/FastAPI AI Service]

    A -->|Scoped retrieval| P
    A --> S

    A -->|OCR and LLM APIs| X[AI Providers]

    CI[GitHub Actions] --> C[Container Registry]
    C --> DEP[Deployments]
```

### Runtime Boundaries

- The browser never receives database credentials.
- The browser never receives AI provider credentials.
- Object storage access is provided through short-lived backend-issued presigned operations.
- The AI service is private and accepts authenticated backend service requests.
- PostgreSQL remains the system of record for financial records and document metadata.
- Object storage is the system of record for original document bytes.
- Redis is not an authoritative financial ledger.
- Background job state must be persisted in PostgreSQL.
- The Spring Boot backend remains responsible for user authentication and authorization.

### Communication Boundaries

1. Frontend communicates with Spring Boot through REST JSON.
2. Real-time updates use Spring WebSocket with STOMP.
3. Spring Boot communicates with FastAPI through authenticated internal HTTP APIs.
4. Spring Boot accesses PostgreSQL through Spring Data JPA.
5. The AI service uses scoped database access for authorized retrieval and communicates processing results back to the backend.
6. Spring Boot manages document and reminder job orchestration.

---

## 3. Technology Stack Justification

| Technology | Responsibility | Justification |
|---|---|---|
| React + Vite + TypeScript | Frontend | Component-based SPA and strong typing |
| Tailwind CSS | UI styling | Consistent responsive design |
| React Router | Navigation | Frontend route management |
| TanStack Query | Server state | Caching, invalidation, and API state management |
| Java 21 LTS | Main backend language | Mature, strongly typed backend ecosystem |
| Spring Boot | Main backend framework | Modular application development and production-ready integrations |
| Spring Web | REST APIs | HTTP controllers and request handling |
| Spring Security | Authentication and authorization | Centralized security configuration |
| Spring Data JPA | Database access | Repository abstraction and persistence |
| Hibernate | ORM | Relational object mapping |
| Flyway | Database migrations | Version-controlled schema changes |
| PostgreSQL | Primary database | Relational integrity and exact financial data |
| pgvector | Vector retrieval | Embedding storage and similarity search |
| Redis | Cache and coordination | Ephemeral caching and distributed locks |
| Spring WebSocket + STOMP | Real-time communication | Job and notification status updates |
| Spring-managed workers | Background processing | Scheduled and asynchronous job execution |
| Python + FastAPI | AI runtime | OCR, NLP, embedding, and LLM ecosystem |
| S3-compatible storage | Document storage | Private storage for large source files |
| Docker | Deployment | Reproducible environments |
| GitHub Actions | CI/CD | Automated builds, tests, and deployments |

### Stack Design Decisions

- Spring Boot is the only main application backend.
- FastAPI is a separate AI service, not a replacement for the main backend.
- PostgreSQL is the authoritative relational database.
- Spring Data JPA and Hibernate replace Prisma.
- Flyway replaces Prisma migrations.
- Spring-managed workers replace BullMQ.
- Spring WebSocket with STOMP replaces Socket.IO.

Avoid introducing additional services without a clear requirement.

---

## 4. Frontend Architecture

The frontend is organized by feature.

Recommended feature boundaries:

- auth
- dashboard
- expenses
- income
- categories
- budgets
- bills
- subscriptions
- payments
- assets
- warranties
- maintenance
- insurance
- loans
- documents
- assistant
- reminders
- notifications
- profile
- settings

### Frontend Responsibilities

- Route and feature-level access checks.
- Centralized API client.
- Access-token refresh handling.
- Consistent API error handling.
- TanStack Query for server-state caching and invalidation.
- Local form state and Zod validation.
- WebSocket subscriptions for document processing and notification updates.
- Responsive layouts and reusable UI components.

The frontend must not make authoritative financial calculations or authorization decisions.

It displays server-calculated values and handles:

- 400 — Bad Request
- 401 — Unauthorized
- 403 — Forbidden
- 404 — Not Found
- 409 — Conflict
- 422 — Unprocessable Entity
- 429 — Too Many Requests
- 500 and 5xx — Server Errors

---

## 5. Backend Architecture

The main backend uses Java 21 LTS and Spring Boot as a modular monolith.

### 5.1 Backend Modules

Recommended business modules:

- auth
- users
- households (reserved for future scope)
- categories
- expenses
- income
- budgets
- payment-methods
- payments
- bills
- subscriptions
- assets
- warranties
- maintenance
- insurance
- loans
- documents
- obligations
- reminders
- notifications
- analytics
- ai-assistant
- audit

### 5.2 Recommended Package Architecture

```text
backend/
│
├── src/
│   ├── main/
│   │   ├── java/
│   │   │   └── com/lifeledger/
│   │   │       ├── LifeLedgerApplication.java
│   │   │       │
│   │   │       ├── common/
│   │   │       │   ├── config/
│   │   │       │   ├── exception/
│   │   │       │   ├── security/
│   │   │       │   ├── response/
│   │   │       │   └── util/
│   │   │       │
│   │   │       ├── auth/
│   │   │       ├── users/
│   │   │       ├── expenses/
│   │   │       ├── income/
│   │   │       ├── categories/
│   │   │       ├── budgets/
│   │   │       ├── payments/
│   │   │       ├── bills/
│   │   │       ├── subscriptions/
│   │   │       ├── assets/
│   │   │       ├── warranties/
│   │   │       ├── maintenance/
│   │   │       ├── insurance/
│   │   │       ├── loans/
│   │   │       ├── documents/
│   │   │       ├── obligations/
│   │   │       ├── reminders/
│   │   │       ├── notifications/
│   │   │       ├── analytics/
│   │   │       ├── aiassistant/
│   │   │       └── audit/
│   │   │
│   │   └── resources/
│   │       ├── application.yml
│   │       └── db/
│   │           └── migration/
│   │
│   └── test/
│
├── pom.xml
└── Dockerfile
```

### 5.3 Module Internal Structure

Each business module should follow a consistent structure appropriate to its complexity.

Example:

```text
expenses/
│
├── controller/
│   └── ExpenseController.java
│
├── service/
│   └── ExpenseService.java
│
├── repository/
│   └── ExpenseRepository.java
│
├── entity/
│   └── Expense.java
│
├── dto/
│   ├── request/
│   └── response/
│
├── mapper/
│
└── validation/
```

### 5.4 Layer Responsibilities

**Controller Layer**
- Accept HTTP requests.
- Validate request structure.
- Extract authenticated user context.
- Return appropriate response DTOs.

**Service Layer**
- Implement business rules.
- Coordinate domain operations.
- Control transactions.
- Enforce state transitions.

**Repository Layer**
- Perform database operations.
- Apply ownership-aware queries.
- Use Spring Data JPA and custom queries where required.

**Entity Layer**
- Represent database-persisted domain records.
- Define relationships and persistence mappings.

**DTO Layer**
- Define request and response contracts.
- Prevent exposing internal persistence entities directly.

### 5.5 Transaction Rules

- Payment creation and obligation status updates occur in one database transaction.
- Subscription renewal generation is protected by database uniqueness constraints.
- Document metadata and upload-session creation are transactional where possible.
- Critical financial state transitions write audit records in the same transaction.
- Use `@Transactional` for application service operations that require atomicity.
- Never rely only on frontend validation for financial rules.

### 5.6 Background Processing

Use Spring-managed background workers.

Responsibilities include:

- Document extraction orchestration.
- Embedding-generation orchestration.
- Recurring obligation generation.
- Reminder generation.
- Notification delivery.
- Document maintenance jobs.

Use persisted job records and an outbox pattern for reliable event publication and retry handling.

Redis may support caching and coordination, but it must not become the only record of important jobs.

Failed jobs must retain their status, error information, and retry history.

---

## 6. Authentication and Authorization

Use Spring Security.

### Authentication

- Access token: short-lived signed JWT.
- Refresh token: opaque random token.
- Refresh tokens are stored as hashes in the database.
- Refresh sessions contain expiry and revocation information.
- Logout revokes the current refresh session.
- Password reset revokes existing refresh sessions as specified by the authentication policy.
- Password hashing uses Argon2id or an equivalent approved secure algorithm.

### Authorization

Every authenticated request must be authorized using the current user's identity.

Authorization sequence:

1. Validate access token.
2. Validate account status.
3. Derive user ID from the authenticated principal.
4. Ignore user IDs supplied in request bodies for ownership decisions.
5. Resolve allowed household scopes when household functionality is introduced.
6. Apply ownership predicates to database queries.
7. Return 404 or 403 according to the resource-access policy.

MVP resources must enforce:

`owner_user_id = authenticatedUserId`

Do not rely on obscurity of UUIDs as an authorization mechanism.

---

## 7. AI Service Architecture

The AI service uses Python and FastAPI.

It is deployed separately and remains private.

### AI Service Responsibilities

- Document download and MIME validation.
- OCR and layout extraction.
- Document classification.
- Structured field extraction.
- Embedding generation.
- Authorized vector retrieval.
- LLM response generation.
- Source attribution.
- Confidence and output validation.

### Service Authentication

- Spring Boot authenticates internal AI service calls.
- Use a strong service credential or signed service token.
- Include audience and expiry validation.
- Pass scoped user and household context.
- Do not expose the AI service directly to public browser requests.
- Do not expose provider credentials to Spring Boot clients or frontend code.

### Provider Architecture

OCR and LLM providers must be accessed through provider adapters.

Provider output is untrusted until validated.

Validate:

- Output schema.
- Confidence values.
- Source references.
- Owner scope.
- Extraction provenance.

The AI service must not independently make authoritative financial changes.

---

## 8. Database Architecture

PostgreSQL is the system of record.

### Database Technologies

- PostgreSQL.
- pgvector.
- Spring Data JPA.
- Hibernate.
- Flyway.

Flyway owns database schema migrations.

Hibernate is used for object-relational mapping, not as an uncontrolled production schema migration mechanism.

See `DATABASE_DESIGN.md` for exact tables, types, relationships, and constraints.

### Isolation Model

- MVP requires `owner_user_id` on all user-owned data.
- Future household scope uses optional `household_id`.
- Household membership and access are controlled by a centralized authorization service.
- AI retrieval must enforce effective owner and household scope.
- Vector queries must never omit scope predicates.

### Monetary Data

- Monetary values use `NUMERIC(20,4)` or the precision defined by the database specification.
- Java uses `BigDecimal` for monetary values.
- Never use `float` or `double` for authoritative financial calculations.
- Currency uses three-letter ISO 4217 codes.

### Date and Time

- Database timestamps use `TIMESTAMPTZ`.
- Application instants are handled in UTC.
- Date-only financial due dates use `DATE`.
- User timezone is used for display and recurrence scheduling.

---

## 9. API Communication Flow

```text
Frontend
   |
   v
Spring Security Filter Chain
   |
   v
Authentication and Authorization
   |
   v
Request Validation
   |
   v
Controller
   |
   v
Application Service
   |
   v
@Transactional Business Operation
   |
   +----> Spring Data JPA Repository
   |
   +----> Audit Record
   |
   +----> Persisted Background Job / Outbox
   |
   v
Response DTO
   |
   v
Frontend
```

### Communication Rules

- REST JSON is used for CRUD and queries.
- Spring Security protects authenticated endpoints.
- Bean Validation validates request DTOs.
- Ownership checks are enforced in service and repository operations.
- Payment creation supports `Idempotency-Key`.
- File upload uses backend-issued presigned URLs.
- WebSocket communicates status updates, not authoritative financial state.
- AI operations use authenticated internal APIs.

---

## 10. Document Upload and Processing Workflow

```mermaid
sequenceDiagram
    actor U as User
    participant F as Frontend
    participant B as Spring Boot
    participant P as PostgreSQL
    participant S as Object Storage
    participant W as Background Worker
    participant A as AI Service

    U->>F: Select document
    F->>B: POST /documents/upload-session
    B->>P: Create document metadata
    B->>S: Generate presigned PUT URL
    B-->>F: Document ID and upload URL

    F->>S: Upload original file
    F->>B: POST /documents/{id}/complete

    B->>P: Validate and mark uploaded
    B->>P: Create extraction job

    W->>A: Authenticated extraction request
    A->>S: Download private document
    A->>A: OCR and structured extraction
    A-->>B: Extraction result

    B->>P: Persist extraction and status
    B-->>F: Status update through WebSocket or polling
```

### Upload Validation

The backend must validate:

- Document ownership.
- Allowed MIME types.
- Maximum file size.
- Object key ownership.
- Upload completion.
- SHA-256 content hash.
- Object metadata and file integrity.

The original document is preserved in private object storage.

PostgreSQL stores document metadata, extraction records, and references.

Duplicate uploads are detected using content hashes and reported to the user.

---

## 11. OCR and LLM Extraction Pipeline

```mermaid
flowchart TD
    I[Uploaded Document] --> V[MIME, Size and Hash Validation]
    V --> O[OCR and Layout Extraction]
    O --> C[Text Cleaning]
    C --> E[Document Classification and Field Extraction]
    E --> S[Schema Validation and Confidence Scoring]
    S --> R[Return Extraction Result]
    R --> DB[Persist Extraction Metadata]
    DB --> H[Human Review]
    H -->|Confirm| ENT[Create or Link Entity]
    H -->|Reject| REJ[Mark Extraction Rejected]
```

### Processing States

- `pending_upload`
- `uploaded`
- `processing`
- `processed`
- `needs_review`
- `failed`
- `cancelled`

The extraction result must preserve:

- Source document ID.
- Extraction version.
- Provider and model metadata.
- Structured output.
- Confidence information.
- Processing errors.

OCR output is not automatically treated as confirmed user data.

Entity creation requires explicit user confirmation or a documented MVP-approved rule.

---

## 12. RAG Architecture

```mermaid
sequenceDiagram
    actor U as User
    participant B as Spring Boot
    participant A as AI Service
    participant P as PostgreSQL/pgvector
    participant L as LLM Provider

    U->>B: POST /ai/conversations/{id}/messages
    B->>P: Store user message
    B->>A: Question and resolved scope

    A->>P: Authorized vector and record retrieval
    P-->>A: Scoped chunks and source metadata

    A->>A: Construct grounded prompt
    A->>L: Submit prompt
    L-->>A: Generated answer

    A->>A: Validate sources and response
    A-->>B: Answer and citations

    B->>P: Store assistant message and sources
    B-->>U: Response payload
```

### Retrieval Sources

- Uploaded documents.
- Expenses.
- Obligations.
- Payments.
- Bills.
- Subscriptions.
- Loans.
- Insurance policies.
- Other authorized structured records.

### RAG Safeguards

- Retrieval requires owner scope.
- Every vector query includes scope predicates.
- Retrieved sources are checked before being included in responses.
- Context length and chunk counts are bounded.
- Responses include source references.
- Conflicting or insufficient evidence is communicated.
- Low-confidence answers may be marked `needs_user_review`.
- The AI assistant cannot directly execute financial database mutations in MVP.

---

## 13. Background Job Processing

Spring Boot manages background jobs.

### Background Job Categories

- `document-extraction`
- `embedding-generation`
- `obligation-generation`
- `reminder-generation`
- `notification-delivery`
- `data-archive`

### Processing Strategy

Use:

- Persisted job records.
- Transactional outbox pattern.
- Spring scheduling and asynchronous execution.
- Bounded retry policies.
- Exponential backoff.
- Job status tracking.
- Failure recording.
- Dead-letter or terminal failure handling.

### Reliability Rules

- Jobs must have stable identifiers.
- Repeated job execution must be idempotent.
- Important job state must be persisted in PostgreSQL.
- Redis must not be the only source of job state.
- Workers must recover safely after application restarts.
- Background workers must not bypass authorization or ownership rules.

The initial MVP can run workers within the Spring Boot deployment. Separate worker deployment can be considered later if workload requires it.

---

## 14. Recurring Payment and Reminder Workflow

```mermaid
flowchart TD
    S[Recurring Source] --> R[Recurring Rule]
    R --> G[Scheduled Spring Worker]
    G --> U{Unique Obligation Exists?}
    U -->|Yes| SK[Skip Creation]
    U -->|No| C[Create Obligation]
    C --> RM[Generate Reminder]
    RM --> P[User Notification Preferences]
    P --> CH{Enabled Channels?}
    CH -->|In-App| N[Create Notification]
    CH -->|Email| E[Create Email Job]
    E --> ED[Email Delivery Worker]
    N --> WS[WebSocket Update]
    ED --> DL[Record Delivery Status]
    C --> D[Due Date Reached]
    D --> OD[Overdue State]
```

### Scheduling Rules

- Recurring rules support weekly, monthly, yearly, and custom intervals.
- Invalid monthly dates resolve to the month's last valid day.
- Obligation identity is derived from source type, source ID, recurrence period, and due date.
- Reminder identity is derived from obligation ID, lead-time rule, and delivery channel.
- Recurrence generation respects the user's timezone.
- UTC is used for stored timestamps.
- Database uniqueness constraints prevent duplicate obligations.

---

## 15. Error Handling and Logging

### Standard Error Response

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "details": [
      {
        "field": "amount",
        "message": "Must be a positive decimal"
      }
    ],
    "requestId": "req_01J..."
  }
}
```

### Error Codes

- `VALIDATION_ERROR`
- `UNAUTHORIZED`
- `FORBIDDEN`
- `NOT_FOUND`
- `CONFLICT`
- `IDEMPOTENCY_CONFLICT`
- `RATE_LIMITED`
- `UPLOAD_ERROR`
- `AI_UNAVAILABLE`
- `DOCUMENT_PROCESSING_FAILED`
- `INTERNAL_ERROR`

### Spring Boot Implementation

Use:

- `@RestControllerAdvice` for centralized exception handling.
- Custom application exceptions.
- Bean Validation.
- Structured logging.
- Request correlation IDs.
- Appropriate HTTP status codes.

Logs include request ID, route, status, duration, and error code.

Sensitive document text, passwords, tokens, and provider secrets must never be logged.

Audit logs are stored separately and are append-only at the application level.

---

## 16. Security Architecture

- HTTPS/TLS terminates at the reverse proxy or load balancer.
- Spring Security protects application endpoints.
- JWT validation occurs before authenticated operations.
- Refresh tokens are opaque, hashed, expiring, and revocable.
- Passwords use Argon2id.
- CORS permits only configured frontend origins.
- Rate limiting applies to authentication, AI, upload, and mutation endpoints.
- Cookie-based refresh flows use appropriate CSRF protection.
- Secrets are stored in environment variables or secret-management systems.
- S3 documents use private buckets and short-lived presigned URLs.
- MIME validation is performed server-side.
- Client-provided MIME types are not trusted.
- No banking credentials or card CVC values are stored.
- Audit records contain actor, action, entity, entity ID, timestamp, and relevant change metadata.
- Backups are encrypted and access-controlled.

Malware scanning remains an operational decision that must be resolved before public production rollout.

---

## 17. Scalability Considerations

The MVP starts with one Spring Boot application and a background worker execution environment.

The design must remain horizontally scalable.

- Spring Boot API instances should be stateless.
- Session state is persisted in PostgreSQL.
- Redis supports shared cache and distributed coordination.
- Background workers can scale independently.
- PostgreSQL is vertically scaled first.
- Read replicas may be considered for analytics later.
- pgvector indexes are tuned after workload testing.
- AI service instances scale independently according to CPU, GPU, and provider throughput.
- Source documents remain in object storage.
- Analytics use bounded date ranges and server-side aggregation.
- Materialized views may be considered for future reporting workloads.
- Redis failure must not destroy authoritative financial or job state.

---

## 18. Deployment Architecture

```mermaid
flowchart LR
    CDN[Frontend Static Host or CDN] --> SPA[React SPA]
    SPA --> RP[Reverse Proxy or Load Balancer]

    RP --> API[Spring Boot API Instances]

    API --> PG[(PostgreSQL)]
    API --> RD[(Redis)]
    API --> OBJ[(S3-Compatible Storage)]
    API --> AIS[Private FastAPI AI Service]
    API --> WORKERS[Spring Background Workers]

    AIS --> PG
    AIS --> OBJ
```

### Environments

- `local`
- `test`
- `staging`
- `production`

### Deployment Requirements

- Staging should mirror production behavior sufficiently for end-to-end testing.
- Flyway migrations run through a controlled deployment step.
- Migrations must be reviewed and tested.
- CI runs compilation, tests, dependency checks, and Docker builds.
- Deployment rollback restores the application version.
- Database migrations are not automatically reversed unless explicitly designed to be reversible.

---

## 19. Operational Requirements

### Health Checks

Expose:

- `/actuator/health/liveness`
- `/actuator/health/readiness`

Use Spring Boot Actuator.

### Metrics

Monitor:

- HTTP request count.
- API latency.
- HTTP status codes.
- Database connection pool.
- Background job queue depth.
- Job success and retry counts.
- OCR duration.
- Vector search latency.
- LLM latency and token usage.
- Storage failures.
- AI provider failures.

### Alerts

Configure alerts for:

- Sustained 5xx responses.
- Database connection saturation.
- Background job failures.
- Long-running jobs.
- Object storage failures.
- AI provider failures.
- Backup failures.

### Backup Requirements

- Automated PostgreSQL backups.
- Point-in-time recovery where supported.
- Separate object-storage lifecycle and backup policies.
- Tested restoration procedures.

---

## 20. Unresolved Technical Decisions

The following decisions must be finalized before implementing their dependent features:

1. JWT signing and verification strategy and refresh-cookie implementation.
2. OCR provider and extraction implementation.
3. LLM provider and fallback strategy.
4. Embedding provider, model, and vector dimensions.
5. Local and production object-storage provider.
6. pgvector index type and HNSW parameters.
7. Email delivery provider.
8. Malware scanning requirement and implementation.
9. Background job retention and retry limits.
10. WebSocket authentication and reconnection strategy.

These decisions must be documented in `ARCHITECTURE_DECISIONS.md` when finalized.

---

**End of System Design Document**