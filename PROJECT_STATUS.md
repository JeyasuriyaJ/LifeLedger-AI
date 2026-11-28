# LifeLedger AI checkpoint

Updated 2026-11-28 on Windows 11. The MVP is partially implemented. The four approved specifications in `docs/` remain the design baseline. This checkpoint preserves the working ledger and local document path alongside the verified browser ledger workflows.

## Initial checkpoint (2026-11-27)

| Workflow | What ran | Result |
| --- | --- | --- |
| A · Bill settlement | Registered and signed in through the public API. Created a ₹5,000 bill, waited for its generated obligation, recorded ₹2,000, read ₹3,000 outstanding, then recorded ₹3,000. Stopped and restarted the API against the same PostgreSQL database. | Paid status, zero outstanding, original bill and both payments survived. Retrying the same payment key returned the original payment. Reusing the key for a different amount, overpaying, and accessing another owner's obligation were rejected. |
| B · Budget accuracy | Created a completed INR expense and linked payment, a pending INR expense, a USD expense, and a category-specific monthly INR budget. | ₹400 spent against ₹1,000 produced ₹600 remaining and 40% utilization. The dashboard kept payment activity and USD totals separate. |
| C · Document evidence | Uploaded a generated text PDF via a presigned URL to a local S3 emulator, verified its checksum, waited for private FastAPI extraction, confirmed the extracted warranty reference, and asked the assistant for it. | The answer included the reference and cited the document. An unsupported question returned no citations. A second account could neither confirm the extraction, download the document, nor retrieve it through chat. The test used local evidence search. |
| Frontend smoke | Built the React application and served the generated bundle to headless Chrome using a fresh profile. | The sign-in screen rendered with email, password and account creation controls. Full browser interactions and responsive device checks remain pending. |

The final run applied migrations to a newly created disposable PostgreSQL 17 database. The acceptance suite restarts Spring Boot in workflow A. Database-service restart, backup restoration, and real S3 deployment have separate pending checks.

## Initial checkpoint verification

| Check | Environment / command | Outcome |
| --- | --- | --- |
| Backend package | Maven 3.9.11 `package`, Spring Boot 3.5.8, release target 21 using JDK 25.0.3 | Passed. The backend currently uses a separate HTTP test harness. Maven reported no Java unit tests. Exact JDK 21 runtime remains unverified. |
| HTTP acceptance | Python 3.10, `TEST_WITH_DOCUMENTS=1 python scripts/acceptance.py` with the test environment in the README | 3 passed in 33.772 seconds. Moto supplied S3, and the real FastAPI and Spring Boot processes handled requests. |
| Worker tests | In `ai-service/`, `python -m unittest -v test_service` | 2 passed. Service authentication, grounded evidence, insufficient evidence, and the disabled provider were exercised. pypdf emitted an ARC4 deprecation warning from its cryptography dependency. |
| Frontend package | Node 24.13.1, `npm.cmd run build` | TypeScript passed and Vite built the production bundle. |
| Browser | Local static server and Chrome headless DOM check | Passed sign-in screen render. |

The integration harness shut down its API, worker, and storage emulator. The isolated PostgreSQL cluster under `tmp/pg-check` was stopped after verification. The checkpoint contains source, migrations, dependency declarations, tests, and instructions. Local credentials, test databases, browser profiles, logs, virtual environments, and compiled outputs are ignored.

## Browser integration follow-up (2026-11-28)

Rebuilt the Maven package using JDK 25.0.3 and the React bundle. All three document-enabled HTTP workflows passed in 49.355 seconds against a separate PostgreSQL 17 database. Both worker unit tests passed. The worker still reports the pypdf ARC4 deprecation and Maven reports an Unsafe deprecation on this JDK.

Headless Chrome completed both ledger workflows at 1440x900, 768x1024 and 390x844 in one parameterized test (72.882 seconds). Retrying a payment after a deliberately lost success response left one partial payment. After final settlement, an API restart and browser reload recovered both payments and the paid status through session refresh. Each width verified sign-out, a second account's empty ledger, and INR 400 spent / 600 remaining / 40% used with a linked payment, a pending expense and a USD expense.

The first browser run reproduced a blank screen at all three widths when switching from a populated Bills view to Obligations. `frontend/src/main.tsx` now clears old rows when switching sections and displays the remaining amount from budget performance. An intermediate test restarted the API before settlement completed because a substring assertion matched the partial balance. The passing test waits for exact zero outstanding and paid status before restart. `scripts/browser_acceptance.py` shares the API fixture from `scripts/acceptance.py` and uses the proxy target in `frontend/vite.config.js`. The README documents the command.

## Current task

Implement the prioritized dashboard. The React shell connects registration, sign-in, bills, obligations, payments, expenses, income, budgets, categories, and payment methods to the real API. The obligations view shows expected, paid, and outstanding amounts, settlement status, and individual payments. The UI uses INR as its initial entry currency, formats amounts by each record's currency, and accepts explicit currency codes. The server defaults new accounts to Asia/Kolkata. The prioritized dashboard, other module screens, and browser coverage beyond A and B are unfinished.

## Implemented beyond the acceptance paths

- Spring Security bearer authentication, Argon2id hashing, rotating refresh sessions, session-bound CSRF checks on cookie operations, user preferences, and password reset with optional SMTP.
- Flyway-managed relational tables, scoped foreign keys, amount and target constraints, audit event writes, transaction locks, and payment idempotency.
- Initial API handlers for recurring commitments, assets, warranties, maintenance, insurance, loans/installments, reminders, notifications, conversations, private documents, and extraction review. These modules have partial coverage. Their presence in source does not establish complete contract compliance.
- Optional local PDF, Tesseract, local evidence search, and Ollama adapters. Operator configuration is required for integrations. No paid provider, external model, or real email recipient was used.

## Known bugs and limitations

1. Workflow A currently requires a manual browser refresh after background generation. Full dashboard ordering, the other resource views, document review, and assistant chat still need browser implementation and end-to-end tests.
2. The scheduler advances recurring dates from the previous occurrence. Monthly or yearly dates may drift after a short month when a stable anchor day is absent. Subscription cycle strings outside the implemented weekly/monthly/yearly set can be stored without generating a renewal. Some custom schedule rules are unresolved. Confirm semantics before changing financial schedules or performing any data repair.
3. Document extraction jobs can stay queued with the document shown as uploaded while working. Failed or disabled OCR needs clearer user-visible detail. Staging uploads need a retention decision. The tested path covered confirmation of a text PDF. Rejection, reviewed corrections, scanned PDFs/images, real object storage, and Ollama need independent tests.
4. Assistant retrieval ranks a bounded candidate set with SQL and token matching. It can return excerpts with weak relevance and covers a subset of authorized record types. The approved embedding/chunking design and vector retrieval are pending.
5. The generic listing and editing code needs a contract pass for filters, sorts, date windows, invalid input, nullable fields, and complete DTOs. Financial-change audit rows currently lack detailed change metadata. Automatic reminder generation from all required events, safe SMTP retry behavior, and the full analytics contract remain incomplete.
6. The expense API currently rejects transitions between different statuses pending a domain decision. Loan installment generation from terms, payment reversals, and document/financial retention have unresolved rules. No user response explicitly approving a policy or a paid provider was recorded.
7. No reproducible deployment stack, CI, PostgreSQL restore test, or production security sign-off exists. The current database access is largely JDBC; the approved JPA mapping, pgvector, Redis and STOMP design still needs reconciliation or implementation. Monetary display in React uses JavaScript Number and needs precision tests for the largest supported amounts.

## Files saved

The repository had no commits when work began. The initial checkpoint includes the original four specifications plus the implementation. Grouped inventory follows.

| Directory | Files |
| --- | --- |
| Root | `.gitignore`, `README.md`, `PROJECT_STATUS.md`, `TODO.md` |
| Approved specifications (existing) | `docs/PRD.md`, `docs/SYSTEM_DESIGN.md`, `docs/DATABASE_DESIGN.md`, `docs/API_SPECIFICATION.md` |
| Backend build/config | `backend/pom.xml`, `backend/src/main/resources/application.properties` |
| Flyway under `backend/src/main/resources/db/migration/` | `V1__individual_ledger.sql`, `V2__document_associations.sql`, `V3__reminders.sql`, `V4__extraction_jobs_and_sources.sql` |
| Java under `backend/src/main/java/app/lifeledger/` | `LifeLedger.java`, `Api.java`, `Security.java`, `Accounts.java`, `Catalog.java`, `Records.java`, `LedgerApi.java`, `PaymentService.java`, `Schedule.java`, `Analytics.java`, `Reminders.java`, `PrivateServices.java`, `Documents.java`, `Assistant.java` |
| Frontend | `frontend/package.json`, `package-lock.json`, `index.html`, `tsconfig.json`, `vite.config.js`, `postcss.config.js`, `tailwind.config.js`; under `frontend/src/` are `main.tsx`, `Account.tsx`, `Editor.tsx`, `api.ts`, `forms.ts`, `style.css` |
| Worker | `ai-service/requirements.txt`, `service.py`, `test_service.py` |
| Integration tests | `scripts/acceptance.py`, `scripts/document_fixture.py` |

## Exact next steps

1. Implement the dashboard's overdue obligations and upcoming deadlines first. Inspect `Analytics.java` and API specification section 19, then connect the React overview to the owner-scoped endpoints. Verify overdue partial payments and upcoming due dates through the browser.
2. Continue the dashboard in the order recorded in `TODO.md`. Keep amounts separate by currency and verify recognized spending independently from transfers.
3. Connect document upload, status, extraction review, rejection and sourced chat, then add browser workflow C. Continue the remaining modules and decision gates in `TODO.md`.
