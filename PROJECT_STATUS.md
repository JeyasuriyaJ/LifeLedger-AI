# LifeLedger AI checkpoint

## Local workflows (2026-12-17)

The updated local Docker app is running at http://localhost:5173. User approval covered a backup followed by a local V9 upgrade. Inspection of the restored PostgreSQL copy showed V9 was already installed. No schema migration was needed. The API, web and worker images were rebuilt. The startup probe identified Ollama. Headless Chrome verified the saved demo account, session reload, custom insurance controls and opening a document. The demo API returned 11 documents.

The encrypted cold backup is in the ignored local folder `backups/pre-v9-20261217`. The folder name reflects the original plan. It contains V9, the RustFS volume, settings and verification instructions. Windows DPAPI requires the same user profile. The RAM-only PostgreSQL recovery script passed. Database totals before and after the rebuild matched across 25 users, 39 documents, 90 expenses, 12 payments, 9 assets, 15 bills and 36 extractions. All 36 completed originals matched their stored checksums.

Java 21 Maven verification and production frontend build passed. Frontend 32/32, Python worker 11/11, isolated HTTP and security 27/27. Worker recovery passed alone and repeatedly in the complete suite. Restart readiness and timeline diagnostics were added. The initial intermittent failure did not reproduce.

All 22 browser cases passed with OCR before additional assertions. A later full run spanning a multi-hour clock gap passed 21/22. Adjusted invoice preview timed out at two widths. A clean rerun passed that case at all three widths plus the revised subscription lifecycle and overview. The five-invoice example yielded a cited one-year warranty and no match for a nonexistent model. A split-line utility draft used the 3,000 INR balance rather than the 5,000 INR statement value. Wrapped item descriptions and zero delivery charges have synthetic regression coverage.

The live test API cited the 3,000 INR outstanding after a partial payment and a warranty end date. Local Ollama and local evidence each returned all 13 expected citations over 16 synthetic cases. Related search passed 7/7. The local mail catcher passed three tests. Automatic test database isolation resolved a collision between mail and historical schema checks. Combined mail and migration verification and the separate encrypted synthetic restore passed.

Custom insurance day intervals, scheduled subscription cancellation visibility and changes, single audit events for concurrent cancellation or archive retries, and five-resource archive isolation passed. Remaining financial rules and external integrations are listed in TODO.md.

## Batch review and related records (2026-12-15)

Final API run on disposable services: 23 of 24 HTTP and security checks passed. The worker outage recovery check failed with a queued job reporting SERVICE_UNAVAILABLE and a retry time. Recovery on the expected attempt remains unverified. Investigate fixture startup timing and job progression before declaring recovery reliable. The test database shut down.

The Windows launcher started the existing containers. Only the web and worker services were rebuilt. The live API and database remain at their earlier checkpoint. No persistent database migration or external deployment was attempted.

Documents accepts up to ten files at once. Individual upload failures are visible, duplicate content opens the existing file, and Review next moves to another document awaiting confirmation. Recognized item tables with shipping, GST or discounts use one combined expense draft only when printed totals reconcile. The user still chooses whether to save a financial record.

Assistant now recognizes common ways to ask about balances and appliances. Find related records uses a separate 45 MB all-minilm:22m model on the laptop. It ranks up to 20 owner-scoped candidates on demand and labels the results as possible matches. This is not a persistent pgvector index. The synthetic benchmark matched five paraphrases and returned no results for two unsupported queries. The demo distinguished the City Electricity bill from the payment record and showed ₹3,000 outstanding, ₹2,000 paid and ₹5,000 originally due. The details fit 390, 768 and 1360 pixel widths.

Verification included 30 frontend tests, 10 Python worker tests, Maven verification and all 22 isolated browser workflows, including the supplied Flipkart PDF and OCR. The preview proxy logged two transient timeouts during the passing browser suite. Both affected cases passed again separately without timeouts. The launcher checked both installed Ollama models.

The backend source rejects invalid enum, ID and schedule filters and accepts the specified day interval for custom insurance premiums. Isolated tests verified three ten-day occurrences, the inclusive end date, account isolation and preservation of generated obligations after clearing the schedule. This API feature requires the pending backend upgrade and editor support. Custom bill recurrence remains undecided.

## Receipt intake and local readiness (2026-12-12)

Final check after redaction changes: all 23 HTTP and security checks passed again in 181.8 seconds. The signed-in Docker demo displayed the expected ₹3,000 electricity balance in Assistant and the saved-email chooser in Documents. The web proxy returned one copy of each tested privacy header. The existing database was preserved.

The web container serves saved email imports, expanded invoice tables and explicit choices for ambiguous dates. In Documents, select **Import from a saved email**, choose an .eml file and select a receipt. Parsing stays in the browser. This is a manual file import, without background inbox access. Chrome checked that only the selected attachment was uploaded, using the content hash verified by the server.

The refreshed frontend passed 29 tests. All 20 browser workflows passed with the OCR fixture and the supplied marketplace invoice. After adding the two date-choice buttons, the stacked invoice, marketplace and document draft tests passed again. Tables with mismatched currency or unreconciled totals do not produce individual purchase drafts. No financial entry is saved until reviewed.

The Java 21 Maven build and the 23-test HTTP and security suite passed on isolated infrastructure. Catalog audit checks cover 12 resources, including changed field names, no-op edits and rejected writes. The suite also checks duplicate invoice sessions and concurrent saves. Three SMTP tests used a local mail sink. The V7 upgrade rehearsal passed. A combined browser and recovery run reported a recovery error. A standalone encrypted recovery rerun succeeded in 67 seconds with a disposable keyring, database and bucket. The first failure has not been conclusively explained.

All eight Python worker tests passed. Running `scripts/check_local_ranking.py` on the laptop returned the 13 expected citations in both modes across 16 synthetic queries. Local evidence matching took 0.01 seconds in total and Ollama took 25.4 seconds. The check compares citation sets, not rank order, general accuracy or real-world latency.

The Windows launcher succeeded against running containers. Initialization in a temporary directory refused to overwrite existing settings. The live proxy omitted synthetic query and referrer values from access logs. The backend validation and error redaction changes were checked on a disposable API. The installed API and persistent database have not been upgraded. The Compose API and Ollama health check definitions will apply on container recreation. No production delivery, staging rollout or public deployment was performed.

## Local Ollama integration (2026-12-12)

The development laptop uses the optional Compose profile with Ollama 0.40.22 and Qwen 2.5 0.5B on CPU. The model is stored in a named volume. The worker asks the model to rank up to four matching passages and validates the selected index. Competing matches remain visible. This is evidence retrieval with local ranking, not free-form generation.

Eight Python tests passed, including a synthetic 16-question local retrieval benchmark with 13 expected citations, all returned, and six no-match queries. In separate real Ollama checks, two single-record questions returned the correct citations and an unsupported appliance question returned none. The demo browser showed ₹3,000.00 outstanding for City Electricity, due 15 Dec 2026, partially paid, and a source link. Only the web and worker were rebuilt. The persistent API upgrade remains pending.

## Ledger interface (2026-12-12)

Obligations shows unpaid balances by currency, overdue counts, the next deadline, search and status filters. Overview puts outstanding balances first. Documents lists up to eight files directly, and record actions use a more compact layout. The web container and local Vite preview were rebuilt with matching asset names. The persistent API and database were left unchanged.

All 25 frontend tests and six isolated Chrome workflows passed on the refreshed build. These covered ledger and reminder controls including filters, marketplace invoice review, document drafts, reporting periods, lifecycle forms and ledger viewports. Separate demo checks opened a library file and verified no horizontal overflow on Obligations at 390 and 1320 pixels. The preview guard accepted the fresh build and rejected missing and stale test builds.

## Concurrent draft saves (2026-12-12)

The expense editor requests a transactional duplicate check on its first invoice save. The local Maven build and React build passed. On disposable services, three concurrent submissions of the same invoice, amount, date and currency created one expense. Two returned conflicts. A separate amount and an explicit override both succeeded. Chrome also passed the document draft workflow at three widths. The running Docker API still requires an approved upgrade to enforce this check.

## Invoice, citation and audit checks (2026-12-12)

Verified the updated source against disposable local services. The five-hour meter crossed the requested 30% remaining boundary between readings (37% then 28%). No persistent database migration or Compose rollout was performed.

- Identical receipt bytes under a new filename reopen the original active or archived document. A supported multi-item table produces individual drafts when the line totals reconcile with the stated currency and invoice total. English month names can populate the draft date. Chrome passed the final document draft and chat workflows, including active and archived duplicate uploads, in 102 seconds.
- The lexical assistant requires coverage of the meaningful question terms in a source label and passage. Tests cover missing products and mixed-script queries. This can decline paraphrased questions even when a relevant document exists.
- Catalog edits record changed field names without raw values. Field-specific validation covers monetary amounts, currency, UUIDs, calendar dates and booleans. Local failure-path checks covered rejected synthetic passwords and amounts in responses and server logs.
- Maven verification, 25 frontend tests, six worker tests and 18 HTTP/security cases passed. The latter ran in 239 seconds. Broader retrieval evaluation, other invoice layouts, concurrent expense creation, hosted checks and production recovery remain open.

## Customer workflow checks (2026-12-11)

The first visit now offers receipt upload, bill entry and expense tracking. Users can start a conversation by asking a question. The reminder picker uses the account time zone. The editor keeps its actions in view and displays related fields side by side on wider screens.

The frontend build and 23 Node checks passed. In isolated Chrome at 390, 768 and 1440 pixels, the five-page marketplace fixture produced five separate suggestions. Selecting the adapter created one pending expense with its PDF attached. Reopening the document and retrying the same amount, currency and date displayed a warning. Cancelling preserved one expense. The check matches active expenses linked to the same document and permits a deliberate second entry. It does not guarantee cross-device deduplication. The private PDF is supplied through TEST_MARKETPLACE_PDF and is excluded from source control.

Other passing browser checks included first visit, purchase and bill drafts, direct chat and citations, corrected and rejected evidence, validation focus, reminder editing, overview commitments and ledger viewports. Automatic date interpretation remains conservative for ambiguous dates.

Use the [Windows startup guide](README.md#start-lifeledger-on-windows) to run the local app. The dated checkpoints below document successive builds. Consult the [current checklist](TODO.md) for outstanding work.

## Local verification checkpoint (2026-12-09)

Feature work stopped when the five-hour meter showed 20% remaining. Verification used synthetic accounts, a disposable PostgreSQL cluster, private fixture services and headless Chrome. The regular Compose deployment and its database were not upgraded.

- Assets now show maintenance history, warranties and the source documents attached to either. Chrome opened the correct source at 390, 768 and 1440 pixels and verified that service history was scoped to the selected asset.
- Historical expenses retain the names of disabled categories and payment methods when edited. New records exclude those disabled choices. The editor focuses a field identified by the API, verified by correcting a missing purchase currency and saving in Chrome.
- The API returns field-specific validation for paired amounts and currencies, date ranges, incomplete subscription price edits and several catalog fields. Payment tests exercised competing expense and maintenance payments, rollback of an installment settlement after a simulated failure, and safe replay.
- Tesseract OCR now reports mean recognized-word confidence and the contributing word count. The scanned-document browser workflow and the digital-PDF review and citation HTTP workflow both passed. The assistant now excludes weaker matches when a record matches every search term. Five fixture questions cover specific appliance references, a broad query and insufficient evidence.
- Maven verification passed (4 tests), frontend build passed, all 21 frontend tests and all 5 worker tests passed. The complete HTTP suite passed all 16 cases in 144.736 seconds after a fixture retry was added for the authentication rate limit. The final two editor browser tests also passed on a dedicated API port. Hosted CI and production services remain unverified.

Next independent work includes expanding retrieval evaluation to absent products with similar wording and verifying field-level audit history. Open policy and production tasks are listed in [TODO](TODO.md).

## Contract and security checkpoint (2026-12-08)

The [contract audit](docs/CONTRACT_AUDIT.md) groups 112 PRD requirements and 121 tabulated API method/path pairs by domain, implementation and remaining gaps. The local source now has configurable per-account write, document and assistant limits. Payments expose the target label and identifier. The UI supports expense metadata, multiple document associations, optional chat titles and a read-only chat archive.

All 12 HTTP workflows plus the archived-chat Chrome test passed together in 141.224 seconds. The document draft test passed at three viewport sizes in 60.716 seconds, including linking a second source, removing it and reopening the remaining document. The three security integration checks plus the payment workflow passed together in 67.426 seconds. Four Java unit tests and 21 frontend tests passed. Credential checks cover the synthetic API fixture log. These results do not establish behavior of a production log collector.

Feature work paused when the five-hour usage meter reached 30% remaining. Four worker regressions also passed. All three check-only Docker images built successfully. Docker Desktop was started for these separate image builds. The workflow defines check-only container builds and pull-request dependency review. It has not been published or run on GitHub during this checkpoint. No Compose service recreation or persistent database migration was performed.

## Reports, document retrieval and sessions (2026-12-06)

Feature work paused when the five-hour usage window reached 20% remaining. The final 12 HTTP scenarios passed in 91.617 seconds on an isolated PostgreSQL database.

Scoped document passages and exact citations are implemented in V9. A disposable migration from V7 passed in 25.087 seconds and preserved a prior session and citation while indexing the corrected text of a historical extraction. The separate end-to-end test retrieved a late reference, reopened the passage and excluded rejected and archived documents from new questions. The extraction recovery test covered a worker restart and a temporarily unavailable object, including the three-attempt limit and successful manual retry.

The four new reporting endpoints cover expense and income series, category breakdown and monthly trends. PostgreSQL verification covered currency separation, exclusion of pending expenses, partial payments, period bounds, account isolation and system category names. Chrome verified period and deadline controls, category totals and monthly activity, plus mobile income filtering, sorting and paging. Active-session revocation and sign-out-everywhere passed a separate Chrome test. Three loopback mail tests passed, covering password reset and reminder delivery.

All 13 browser scenarios passed across two runs: 12 with the private PDF fixture and the opt-in scanned-document scenario with disposable containerized Tesseract. The latter checked PNG, JPEG, and scanned PDF review plus citation navigation in 37.340 seconds. Frontend build, 21 Node tests, Java verification and four worker tests passed. Document search, archive access and plain-text correction are available in the source build.

The running local Compose app was observed on migration V7. Automatic approval review blocked recreating the running services and migrating persistent data without specific authorization. The user-facing changes were exercised against disposable databases.

## Development checkpoint (2026-12-06)

Feature work paused when the five-hour window reached 20% remaining. The final combined run passed all 14 scenarios (11 HTTP and three headless Chrome) in 159.468 seconds and shut down its disposable database.

The Documents screen now shows the latest extraction attempt, its outcome, and the next scheduled retry when available. The owner-only processing-status endpoint returns an empty result before queueing. An unreadable PDF stops after one attempt and can be submitted for processing again. Flyway V8 adds diagnostic metadata. Disposable PostgreSQL, private worker and object-store tests covered migration from an empty database, missing upload content, cross-account denial and reprocessing.

List endpoints now validate supported sort fields and directions, and use a stable ID tie-breaker. The HTTP regression checks two-field income ordering across pages, invalid filters, invalid date ranges, session queries and account isolation. During a combined run, synthetic account creation hit the application's login limit. The fixture now honors the server's Retry-After header once. The 11 HTTP cases and Chrome document-chat case then passed together in 80.102 seconds. Chrome separately passed unreadable-document feedback and the confirmed/corrected/rejected evidence path in 32.273 seconds.

The assistant now scores overlapping excerpts and returns the matching excerpt from each candidate. Four worker tests passed, including the authenticated extraction error contract. An end-to-end test with the warranty reference after 80 lines of delivery text passed in 18.038 seconds, including citation identity and cross-account isolation. Retrieval still examines up to 4,000 characters per reviewed document. Full-document indexing and passage-level provenance remain open.

The local GitHub Actions workflow configures frontend, Java, worker and PostgreSQL HTTP checks. Its YAML parsed successfully. Local builds and 21 frontend tests, two backend tests and four worker tests passed. A hosted Actions run and clean dependency installation remain to be verified. The Docker Desktop Linux engine was unreachable during this checkpoint. Testing used disposable services and did not migrate the user's database.

### Previous baseline

Updated 2026-12-01 on Windows 11. The MVP is partially implemented. The four approved specifications in `docs/` remain the design baseline. This checkpoint preserves the working ledger and local document path alongside the verified browser ledger workflows.

## Recovery and browser verification (2026-12-01)

Work paused when the five-hour Codex window reported 10% remaining. Before the pause, both expanded browser tests passed against the local Compose app in 76.175 seconds. Each ran at all three viewport sizes, covering receipt and utility bill drafts with source navigation, insurance premiums, subscriptions, installment settlement, and manual reminder controls. No deployment was performed.

The encrypted backup command captures PostgreSQL at a consistent snapshot and pairs that snapshot with checksum-verified completed documents. Restore allocates a fresh database and bucket. A rehearsal using PostgreSQL 17, local S3 emulation, GnuPG and Spring Boot passed in 53.58 seconds. The restored account could sign in, view its ₹50 bill and ₹20 payment, download the identical original PDF and cite its confirmed reference. Another account received HTTP 404 for the private document. A change made after the backup stayed out of the restored ledger. The drill also verified that an existing archive survived a duplicate backup attempt, missing objects prevented publication and a truncated encrypted archive failed before destination creation. This measured a small synthetic fixture. Off-machine storage, scheduled production backups and a production-sized recovery exercise remain open.

The running Compose app passed category and payment method availability, income editing and archiving, asset warranties, maintenance completion, subscription price history and cancellation at 390 × 844, 768 × 1024 and 1440 × 900 in headless Chrome. The app health endpoint returned up after recovery testing. The README contains the backup and restore commands, and TODO.md tracks the remaining work.

## Initial checkpoint (2026-11-27)

| Workflow | What ran | Result |
| --- | --- | --- |
| A · Bill settlement | Registered and signed in through the public API. Created a ₹5,000 bill, waited for its generated obligation, recorded ₹2,000, read ₹3,000 outstanding, then recorded ₹3,000. Stopped and restarted the API against the same PostgreSQL database. | Paid status, zero outstanding, original bill and both payments survived. Retrying the same payment key returned the original payment. Reusing the key for a different amount, overpaying, and accessing another owner's obligation were rejected. |
| B · Budget accuracy | Created a completed INR expense and linked payment, a pending INR expense, a USD expense, and a category-specific monthly INR budget. | ₹400 spent against ₹1,000 produced ₹600 remaining and 40% utilization. The dashboard kept payment activity and USD totals separate. |
| C · Document evidence | Uploaded a generated text PDF via a presigned URL to a local S3 emulator, verified its checksum, waited for private FastAPI extraction, confirmed the extracted warranty reference, and asked the assistant for it. | The answer included the reference and cited the document. An unsupported question returned no citations. A second account could neither confirm the extraction, download the document, nor retrieve it through chat. The test used local evidence search. |
| Frontend smoke | Built the React application and served the generated bundle to headless Chrome using a fresh profile. | The sign-in screen rendered with email, password and account creation controls. Full browser interactions and responsive device checks remain pending. |

The final run applied migrations to a newly created disposable PostgreSQL 17 database. The acceptance suite restarts Spring Boot in workflow A. Database-service restart, backup restoration, and real S3 deployment have separate pending checks.

## Receipt and bill drafts, ledger workflows, and reminders (2026-12-01)

- Confirm a PDF or image extraction in Documents and open a purchase or bill draft. Labelled values become editable suggestions. Ambiguous or missing details can be filled in manually. Purchases begin as pending unless the user selects another status. Source document links are saved in the same database transaction as the draft.
- Bills, expenses, income, budgets, assets, insurance, and loans can be edited and soft-archived. Some record types restrict changes when history exists. Generated one-time bill obligations keep their original amount and date. New monthly and yearly bill schedules retain their calendar anchors. Insurance can schedule premium obligations. Users can enter the quoted principal and interest for each loan installment, then pay the generated obligation through the existing payment flow.
- Scheduled reminders can be disabled, enabled, rescheduled, or cancelled. Notification history can be archived and opened from the archive. Automatic in-app scheduling was verified for bills, subscriptions, insurance premiums, loan installments, warranties, maintenance, and budget periods. SMTP temporarily rejected reminder messages can be attempted up to three times. Explicit permanent rejection ends delivery, and unknown outcomes avoid automatic resends.
- Java 21 packaging and both Maven unit tests passed. All 21 Node checks and the Vite production build passed. Nine HTTP checks and two Chrome checks passed against disposable PostgreSQL and local document services. Three SMTP tests passed, including temporary rejection recovery, retry exhaustion, permanent rejection, password reset, and preference filtering.
- The local Compose instance is running at http://localhost:5173 using the existing named volumes. The API health endpoint reported up and Flyway recorded seven successful migrations. Four Compose Chrome checks passed for drafts and source links, ledger and reminder management, cited chat, and OCR on scanned PDFs, PNGs, and JPEGs. A follow-up verified automatic visibility of subscription and insurance obligations.
- Inbound receipt email service, production SMTP verification, automatic amortization, custom recurrence and refunds or reversals remain open.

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

## Post-review fixes (2026-11-28)

- High: `Editor.tsx` and `main.tsx` retain the original payment payload and idempotency key for the lifetime of the signed-in ledger. The Chrome regression closes and reopens the dialog after a committed response is lost. The existing transactional owner lock and unique PostgreSQL key are covered by concurrent replay, conflict and restart tests. Pending retries survive dialog dismissal and navigation within the signed-in ledger. A full page reload ends that in-memory state.
- Medium: `api.ts` passes decimal strings to Intl for exact formatting, retaining currency-specific minimum digits and up to four fractional digits. It also renews the bearer for logout once, signs out locally after a rejected refresh session, and reports transient refresh failures.
- UI: `main.tsx`, `Editor.tsx` and `style.css` add overdue and upcoming deadlines, a 30-second polling window after eligible source creation, payment methods and history labels, utilization bars, explicit budget states, and a single section-load lifecycle.
- Tests: `frontend/test-money.mjs`, `frontend/test-auth.mjs`, `PaymentServiceTest.java`, `AccountsTest.java`, `scripts/acceptance.py` and `scripts/browser_acceptance.py`. The production frontend build, 7 Node checks, 2 Maven tests and JAR build, and 2 worker tests passed. The final document-enabled HTTP suite passed all 4 tests in 54.252 seconds, including replay after API restart. Chrome passed against the final bundle at all 3 viewport sizes in 68.987 seconds. `git diff --check` passed.
- Runtime: Maven 3.9.11 used JDK 25.0.3 with compiler release 21. The default Java is 17 and an exact Java 21 runtime was unavailable.

## Reload-safe payment retries and dashboard balances (2026-11-28)

- `frontend/src/pendingPayments.ts`, `Editor.tsx` and `main.tsx` persist unresolved payment requests in account-scoped session storage before submission. The record contains the original key and request, including its target. Missing storage prevents a new submission. A successful or definitively rejected request removes the record, and sign-out clears the account's records. The browser tab is the persistence boundary and no authentication credentials are stored with the payment.
- `Analytics.java` and API specification section 19 add `outstandingByCurrency` to the existing upcoming-obligations response. PostgreSQL deducts linked payments and returns exact per-currency totals, counts and overdue amounts. Overview displays the result and retains the 30-day deadline list.
- The frontend production build, 7 Node tests, clean Maven package with 2 tests, 2 worker tests and diff check passed. All 5 document-enabled HTTP tests passed in 43.865 seconds, including exact mixed-currency totals, partial payments, exclusions and owner isolation. Chrome passed at all 3 viewport sizes in 61.175 seconds, covering committed responses lost before reload, pending submissions at reload, repeated retries, a simulated expired bearer followed by real renewal, new keys, sign-out cleanup and account switching. Maven ran on JDK 25.0.3 targeting Java 21. An exact Java 21 runtime remains unverified.

## Password-recovery response handling (2026-11-28)

The browser now accepts the empty HTTP 202 response from forgot-password and shows the existing generic confirmation. `frontend/src/api.ts` parses non-empty JSON responses and types the bodyless authentication endpoints as `Promise<void>`. The backend contract is unchanged.

The frontend production build and all 14 Node checks passed. `frontend/test-api.mjs` covers empty 202 and 204 responses, successful and malformed JSON, JSON and empty API errors, and network failure. The Chrome regression in `scripts/browser_acceptance.py` verified the same confirmation for existing and nonexistent addresses at 1440x900, 768x1024 and 390x844. The full Chrome suite passed both browser workflows in 92.194 seconds. `git diff --check` passed. Email delivery and reset-link redemption were outside this verification.

## Critical login blocker investigation (2026-11-28)

The live local Vite frontend at `http://127.0.0.1:5173` returns HTTP 200. Its `POST /api/v1/auth/login` and `POST /api/v1/auth/register` proxies both return HTTP 500, and direct access to `http://127.0.0.1:8080/api/v1/health` is refused because no Spring Boot process is listening on port 8080. PostgreSQL 17 and 18 services accept connections. A passwordless `psql` attempt to the documented `lifeledger` database failed with `fe_sendauth: no password supplied`; no account rows were read. No database or JWT settings are present in the current process, user, or machine environment.

Source inspection found the registration and login field names agree with the API contract, both registration and login use the same Spring Argon2 encoder, the documented public authentication endpoints are permitted by Spring Security, and the login token response matches the frontend expectation. Starting the rebuilt backend against PostgreSQL 17 on port 5432 reached the server, but PostgreSQL rejected authentication for role `lifeledger` with SQLSTATE `28P01`. A read-only connection attempt to PostgreSQL 18 on port 5433 also rejected that role credential. Flyway did not apply migrations, Spring Boot exited before opening port 8080, and no account rows were read or changed. The supplied value may be an app-account password rather than the PostgreSQL role password; no database password was changed.

The 14 existing frontend Node checks and the production frontend build passed. They do not exercise the unavailable API. Temurin JDK 21.0.13.1+2 was downloaded from the official Adoptium API into ignored `tmp/` and its SHA-256 was verified. Using the local Maven 3.9.11 distribution and project Maven cache, `mvn package` passed both existing backend tests and rebuilt the JAR. No new regression tests were added because no source defect was established. The actual-app Chrome flow, wrong-password and unknown-email checks, database persistence, migration status, refresh/reload, protected access, and logout remain unverified. Headless Chrome could not start its GPU process in this environment.

**Status: local access restored on an isolated database (2026-11-28).** The original PostgreSQL services and their data remain untouched. HTTP-level authentication passed through the live Vite proxy, and the Chrome sign-in, reload, logout, and sign-in-again flow passed.

## Local access restoration (2026-11-28)

The configured `lifeledger` credential continued to fail against the existing PostgreSQL instances, so a new PostgreSQL 17 cluster was initialized under ignored `tmp/pg-local-access`, bound only to `127.0.0.1:55432`. It contains a fresh UTF-8 `lifeledger` database. No role, database, or data on ports 5432 or 5433 was changed. The API applied all four Flyway migrations successfully.

The existing packaged JAR starts on the prepared Temurin JDK 21 runtime. A Maven rebuild attempt stopped before compilation because Windows denied rewriting the generated `backend/target/classes/application.properties`; the previously packaged JAR was used. The checkpoint records the backend tests passing; they were not rerun here. Spring health returns HTTP 200 at `http://127.0.0.1:8080/api/v1/health`. The existing Vite server returns HTTP 200 at `http://127.0.0.1:5173`. In Chrome, sign-in opened the protected empty Obligations view, a full page reload renewed the session and retained access, sign-out returned to the sign-in page, and sign-in succeeded again. The browser was left signed out.

Local authentication checks through the actual Vite proxy returned: registration 201; incorrect password 401; unknown email 401; login 200; protected profile 200; refresh and session rotation 200; logout 204; revoked-token access 401; sign-in after logout 200. A second test account resolved to its own profile. Flyway history contains successful versions 1–4 (`individual ledger`, `document associations`, `reminders`, and `extraction jobs and sources`).

This is a fresh database and has no existing ledger records. Register a new account at `http://127.0.0.1:5173`; accounts in the original databases are not present here. The backend and isolated PostgreSQL cluster were left running. Their randomly generated database/JWT settings remain in the running backend process environment; they were not written to a local secrets file, so a backend restart will need new local secret configuration.

## Overview reporting periods (2026-11-28)

Overview uses the existing dashboard summary to show completed spending and income by currency for month to date, last month, and year to date. The live API through Vite returned the expected INR and USD spending across the three ranges, excluded pending expenses, reported linked payments separately, and returned no totals for a second account. The production build and 18 frontend checks passed. Browser verification of the selector and a live income fixture remain pending.

## Browser verification on 2026-12-01

Three headless Chrome regressions passed on the running Compose stack. The assistant cited corrected text and excluded a rejected document. Overview switched spending and budget results between this month and last month while recent activity remained visible. Overview also displayed a newly created subscription, loan, and manually scheduled maintenance reminder. The checks created separate synthetic accounts.

## Reminder delivery verification

On 2026-12-01, a disposable PostgreSQL acceptance run verified automatic in-app reminder delivery. A warranty reminder produced one unread notification. A bill settled before delivery reached the cancelled reminder state without producing an inbox item. A separate account could neither see nor mark the notification. The Maven build and both Java unit tests passed. Compose now exposes the existing REMINDER_LEAD_DAYS opt-in setting and leaves it disabled by default.

## Local email verification

Two SMTP acceptance tests passed on 2026-12-01 against a disposable database and loopback mail catcher. Password reset sent a single-use link, changed the password, revoked the prior session, and returned the same public acknowledgement for a missing account. A scheduled maintenance email reached the correct recipient and a bill email with its preference disabled was cancelled without delivery. Notification access stayed account scoped. The regular Compose stack was not reconfigured for an external email provider.

## Scanned document verification

The regular Compose worker now includes English Tesseract and uses it for image uploads and image-only PDF pages. Digital PDFs continue to use their text layer. Two Chrome regressions passed against the running stack in 34.369 seconds. Synthetic PNG, JPEG, and image-only PDF uploads produced reviewable text. The image-only PDF supplied a confirmed reference that chat cited and reopened. The separate digital PDF regression still passed registration, session restoration, upload, confirmation, citation navigation, and sign-out.

## Current task

### Resumed on 2026-11-29

Docker Desktop and WSL 2 are now running. The regular Compose stack is available at `http://localhost:5173`. The original MinIO image pulls failed with HTTP 401, so the local stack uses RustFS and an AWS CLI bucket initialization container. Initialization exited successfully. PostgreSQL and the worker reported healthy, and Flyway applied all five migrations to the fresh Compose database. The API health endpoint returned HTTP 200 through nginx.

The Compose browser smoke test passed registration, session restoration after reload, PDF upload, extraction confirmation, a cited assistant answer, reopening the source document, and sign-out in 9.559 seconds. The stack remains running on separate named volumes. Accounts from other local PostgreSQL instances are not present in the Compose database. SMTP delivery, scanned-image OCR, and the remaining acceptance and product items are still open.

Headless Chrome passed registration, session restoration after reload, PDF upload through the browser, confirmation, a cited assistant answer, reopening the cited document, and sign-out. The acceptance test ran against disposable PostgreSQL, Vite preview, object storage, and the private worker. Its test database service shut down afterward. The Docker Compose stack was not run. Windows Package Manager reported installer error `0x80072ee2` while enabling WSL, and the direct WSL command still reported WSL absent.

The frontend now has a responsive ledger sidebar, updated account screens, an explicit retry when session restoration fails, a password visibility control, and an assistant workspace with a conversation selector, transcript, composer, and source links. The production frontend build passed.

An isolated PostgreSQL and private worker run passed all six HTTP acceptance cases in 51.125 seconds. Coverage includes reminder generation in the account time zone, occurrence deduplication after a time zone change, corrected extraction citation, rejected extraction exclusion, cross-account access, and logout after token expiration. The fixture shut down its disposable database. Browser verification of the refreshed interface, actual password reset email delivery, regular local private service configuration, and the remaining MVP items in TODO.md are open.

### Paused checkpoint (2026-11-28)

Automatic in-app reminder generation is implemented in source with Flyway migration V5. It is disabled by default. Set `REMINDER_LEAD_DAYS` to 0–30 to opt in to scheduling at 09:00 in the account time zone. The generator uses open obligations, warranty expiration, scheduled maintenance, and budget period end. The migration adds a unique occurrence key, and delivery rechecks whether the occurrence remains open. The live backend has not been restarted to load this change or apply V5.

The existing document acceptance workflow passed before it was extended. It verified upload, extraction confirmation, cited answers, and cross-account denial with disposable PostgreSQL, object storage, and the worker. The new correction and rejection assertions cover corrected citation text, rejected evidence exclusion, and unauthorized review. Their outcome has not been collected. The reminder acceptance case checks bill and warranty generation, local scheduling time, duplicate suppression after a timezone change, and owner isolation. Its outcome has not been collected either.

The rebuild reached compilation and unit tests in the regular backend directory, then Windows blocked repackaging the existing JAR. Before the pause, an isolated build and both targeted acceptance cases were started using an alternate JAR path and a disposable cluster. The harness is configured to stop that cluster when it exits. At the last known state the regular Vite and Spring Boot processes were serving the previous local setup. No regular service was restarted for this checkpoint.

On resume, collect the isolated build and acceptance output, fix any reported failures, then add browser verification and verify reminder delivery and stale occurrence handling. Review remaining document lifecycle and notification work in TODO.md before applying V5 to the regular local database.

Overview now shows budget performance for budgets that overlap the reporting period. Each card covers the full budget range. Recent activity uses the latest ten transactions across income, expenses, and payments. The live API through Vite passed income currency and date checks, budget overlap and utilization checks, and recent activity ordering and limit checks. The frontend production build passed. Browser verification of these Overview panels is pending.

The critical authentication blocker and browser sign-in/reload checks are resolved using an isolated fresh database. The live Vite frontend at `http://127.0.0.1:5173` now proxies to Spring Boot on port 8080; see the local access results above. Preserve the databases on ports 5432 and 5433.

## Implemented beyond the acceptance paths

- Spring Security bearer authentication, Argon2id hashing, rotating refresh sessions, session-bound CSRF checks on cookie operations, user preferences, and password reset with optional SMTP.
- Flyway-managed relational tables, scoped foreign keys, amount and target constraints, audit event writes, transaction locks, and payment idempotency.
- Initial API handlers for recurring commitments, assets, warranties, maintenance, insurance, loans/installments, reminders, notifications, conversations, private documents, and extraction review. These modules have partial coverage. Their presence in source does not establish complete contract compliance.
- Optional local PDF, Tesseract, local evidence search, and Ollama adapters. Operator configuration is required for integrations. No paid provider, external model, or real email recipient was used.

## Known bugs and limitations

1. Obligation polling covers the first 30 seconds after source creation in the signed-in ledger. If background generation takes longer, the Refresh button remains available. Subscription, insurance, and installment screens and their browser coverage remain pending. The dashboard currently covers overdue obligations, upcoming deadlines, and outstanding balances by currency.
2. The scheduler advances recurring dates from the previous occurrence. Monthly or yearly dates may drift after a short month when a stable anchor day is absent. Subscription cycle strings outside the implemented weekly/monthly/yearly set can be stored without generating a renewal. Some custom schedule rules are unresolved. Confirm semantics before changing financial schedules or performing any data repair.
3. Document extraction jobs can stay queued with the document shown as uploaded while working. Failed or disabled OCR needs clearer user-visible detail. Staging uploads need a retention decision. The tested path covered confirmation of a text PDF. Rejection, reviewed corrections, scanned PDFs/images, real object storage, and Ollama need independent tests.
4. Assistant retrieval ranks a bounded candidate set with SQL and token matching. It can return excerpts with weak relevance and covers a subset of authorized record types. The approved embedding/chunking design and vector retrieval are pending.
5. The generic listing and editing code needs a contract pass for filters, sorts, date windows, invalid input, nullable fields, and complete DTOs. Financial-change audit rows currently lack detailed change metadata. Automatic reminder generation from all required events, safe SMTP retry behavior, and the full analytics contract remain incomplete.
6. The expense API currently rejects transitions between different statuses pending a domain decision. Loan installment generation from terms, payment reversals, and document/financial retention have unresolved rules. No user response explicitly approving a policy or a paid provider was recorded.
7. No reproducible deployment stack, CI, PostgreSQL restore test, or production security sign-off exists. The current database access is largely JDBC; the approved JPA mapping, pgvector, Redis and STOMP design still needs reconciliation or implementation.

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

1. Add spending totals by currency and reporting period to Overview using the existing owner-scoped analytics API. Verify that linked payment rows do not inflate recognized spending.
2. Continue the dashboard in the order recorded in `TODO.md`. Keep amounts separate by currency and verify recognized spending independently from transfers.
3. Connect document upload, status, extraction review, rejection and sourced chat, then add browser workflow C. Continue the remaining modules and decision gates in `TODO.md`.
