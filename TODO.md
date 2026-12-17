# LifeLedger AI development checklist

For installation and the first demo, follow the [Windows startup guide](README.md#start-lifeledger-on-windows). Checked items below record completed verification.

Last checkpoint 2026-12-17. See [project status](PROJECT_STATUS.md) for evidence and the verification environment.

## Local regression checks

- [x] Verify scheduled cancellation dates and editing at three screen widths. Final HTTP/security run passed 27/27. The interrupted invoice test passed on rerun.

- [x] Verify a five-invoice PDF yields the correct source for a printed warranty and no citation for an unknown model at three browser widths.
- [x] Check payment balance and warranty expiry answers through HTTP. Reject unsupported warranty dates on records without an end date.
- [x] Isolate historical schema checks from current-schema mail checks. Repeat the encrypted local restore.
- [x] Verify a single audit entry for concurrent archive and cancellation retries. Check future subscription cancellation replay and field ownership.
- [x] Review split-line invoice values and utility amounts payable. Check that a statement value of INR 5,000 does not override a payable balance of INR 3,000.

- [x] Check archive ownership, timestamp stability and list visibility for five ledger resources.
- [x] Verify wrapped pipe-table descriptions and zero-price delivery using synthetic invoice tests and a browser PDF workflow.

- [x] Worker outage passed alone and in the 24-test HTTP/security run. Added restart readiness and retry diagnostics. The earlier timeout did not reproduce.

## Verified baseline

- [x] Rebuild web and worker, run all 22 browser cases including the review queue and adjusted invoice, and repeat the two cases with transient preview timeouts.

- [x] Verify unpaid-first ordering, obligation search and filters, document access, invoice review and responsive layouts on the refreshed frontend. Reject missing or stale Vite builds before browser checks.

- [x] Build the Spring Boot JAR targeting Java 21 and migrate an empty PostgreSQL database.
- [x] Verify bill creation, obligation generation, partial settlement, full settlement, retry handling, cross-owner denial, and API restart persistence.
- [x] Verify category budget utilization, linked expense payments, pending expense exclusion, and separate INR/USD totals.
- [x] Verify private upload, PDF text extraction, owner confirmation, cited evidence, and insufficient-evidence behavior using local test services.
- [x] Run worker tests covering service authentication and disabled-provider behavior.
- [x] Build the React client and render the account entry point in headless Chrome.

- [x] Verify A and B through Chrome at desktop, tablet and Android widths, including payment replay, API restart, session refresh, payment history, sign-out, second-account isolation and category budget performance.

## Resume here

- [x] Verify simultaneous invoice draft saves under PostgreSQL. Three competing submissions produced one expense, and the explicit separate-expense route remained available.

- [x] Record changed field names on catalog updates and verify expense edits, unchanged values, rejected writes and owner isolation on disposable PostgreSQL.
- [x] Verify absent-appliance questions and matching Tamil and Hindi terms against synthetic evidence with expected citation IDs.
- [x] Parse itemized receipt tables with printed column headings and matching grand totals. Recognize printed English month names and warn on ambiguous numeric dates.

- [x] Verify onboarding, direct chat, local reminder scheduling and a real multi-invoice PDF at three viewport widths. Confirm one saved expense and a duplicate warning on retry.
- [x] Support additional seller labels and stacked, tabbed, spaced and delimited multi-item tables. Test explicit date choices, concurrent duplicate uploads with distinct IDs and simultaneous expense saves on disposable services.
- [x] Upload up to ten documents in sequence, show individual errors and reuse existing content on duplicate uploads. Test totals with shipping, GST and a coupon on a synthetic receipt.
- [ ] Expand coverage with consented merchant examples, including wrapped descriptions, zero-value adjustments and nonstandard totals.

- [x] Verify retention of inactive category and payment method references, exclusion from new choices, and editing historical expenses in Chrome.
- [x] Verify competing expense and maintenance payments and rollback/retry after a simulated failure during installment settlement.
- [x] Verify field-specific responses for paired monetary fields, budget dates and malformed subscription price changes. Correct a missing purchase currency in Chrome.
- [x] Open warranty and service documents from an asset at phone, tablet and desktop widths.
- [x] Show Tesseract confidence during review and exclude weaker citations when a full lexical match exists.
- [x] Check missing appliances, ambiguous matches and multilingual questions on a 16-question synthetic household dataset. Verify Ollama in Compose and a signed-in demo balance question.
- [x] Compare the returned citations of both retrieval modes on 16 synthetic questions, including ambiguous queries. Both returned all 13 expected citations.
- [x] Run on-demand embedding search with local MiniLM. Verify five synthetic paraphrases, two unsupported questions and a demo balance citation.
- [ ] Measure ranking order and retrieval quality on representative, permissioned household documents beyond the synthetic fixtures.
- [x] Verify changed fields, rejected writes and identical updates for 12 catalog resources. Exercise loan rate precision, insurance coverage, tags, invalid dates, missing statuses and incomplete amount/currency pairs.
- [x] Check invalid catalog filters and calendar schedule fields. Rehearse custom day-based insurance premiums and preservation of generated history in an isolated API.
- [x] Verify custom premium intervals on an isolated upgraded API at three browser widths.
- [ ] Extend negative contract checks to remaining lifecycle transitions.

- [x] Verify payment target labels through create/replay, list, detail and obligation history.
- [x] Verify expense tags, location and editing multiple linked documents in Chrome at three widths.
- [x] Verify archived chat history, read-only access, new named conversations and the conversation summary contract.

- [x] Add four currency-separated financial reports, category charts, monthly activity, selectable deadline horizon, and recently uploaded documents.
- [x] Add expense and income filters, sorting and paging. Verify the mobile workflow against 21 income entries.
- [x] Verify individual session revocation and sign-out-everywhere in Chrome. Verify password reset and reminder email behavior using synthetic accounts and a local mail catcher.
- [x] Verify editable OCR text and citation navigation for scanned PDF, JPEG and PNG with a disposable Tesseract container. Verify filename search and archive navigation in Chrome.

- [x] Turn reviewed receipt and utility statement extractions into prefilled purchase or bill drafts. Verify both drafts in Chrome, save with their original document links, and reopen a linked document from the ledger.
- [x] Add ledger edits and soft archives, quoted loan installments, and insurance premium schedules. Verify the pending-to-completed expense path, bill archive, reminder management, and installment payment in Chrome. Verify payment preservation and account ownership via HTTP.
- [x] Cover all seven automatic in-app reminder sources, notification archiving, and bounded retries on explicit temporary SMTP rejection. Verify with a disposable PostgreSQL database and loopback mail catcher.

- [x] Verify automatic reminder scheduling, deduplication and owner isolation, plus corrected and rejected extraction evidence against the isolated services. All six HTTP acceptance cases passed on 2026-11-29.
- [x] Verify automatic in-app reminder delivery and stale occurrence handling on disposable PostgreSQL. A warranty reminder produced one notification and a settled bill produced none. Verified account isolation and marking as read. Automatic generation remains opt-in through `REMINDER_LEAD_DAYS`.

- [x] **Local authentication blocker resolved using a fresh isolated database.** The existing PostgreSQL instances on ports 5432 and 5433 were not changed. The new loopback-only PostgreSQL 17 cluster applied all four migrations, and the API is running with Temurin JDK 21. Through the live Vite proxy, registration, invalid credentials, login, protected profile access, refresh/session rotation, logout/revocation, sign-in again, and distinct account profiles returned the expected results. Chrome rendered the sign-in page. See `PROJECT_STATUS.md` for URLs and the fresh-database limitation.
- [x] Complete form-driven Chrome login, page reload/session restoration, protected ledger access, logout, and sign-in again against the local app. The browser was left signed out.

- [x] Verify the generic forgot-password confirmation for empty HTTP 202 responses at desktop, tablet and phone widths.

- [x] Verify reload-safe payment retries and server-calculated dashboard balances in the HTTP and Chrome acceptance suites.

- [x] Verify the post-review payment retry, exact display, expired logout, bill obligation refresh, payment method, budget utilization and responsive changes.

- [x] Add overdue obligations and upcoming deadlines to Overview and verify the dashboard at all three browser widths.
- [x] Verify spending totals by currency and reporting period through the live API, including payment separation and account isolation.
- [x] Add income, budget performance, and recent activity to Overview and verify their data through the live API.
- [x] Verify Overview period switching, budget cards, and recent activity in Chrome against the Compose stack.
- [x] Add active subscriptions and loans plus scheduled warranty, insurance, and maintenance reminders to Overview. Verify the data through the live API.
- [x] Verify Overview shows active subscriptions and loans and a manually scheduled maintenance reminder in Chrome.
- [x] Verify password reset and reminder email delivery with a loopback SMTP catcher. Both acceptance scenarios passed.
- [ ] Verify production SMTP delivery with a configured sender and provider.
- [x] Implement browser entry points for document upload, processing and extraction review, conversation history, and citation navigation. The isolated document and evidence API acceptance check passed.
- [x] Verify registration, session restoration, document upload and confirmation, cited chat, citation navigation, and sign-out through headless Chrome and the isolated local stack.
- [x] Verify browser correction and rejection through the regular Compose stack. The assistant cited corrected evidence and excluded the rejected source.
- [x] Add the first screens for subscriptions and price history, asset warranties, maintenance, insurance, loans and read-only installments, reminders, profile, time zone, and notification preferences. Verify the data endpoints through Vite.
- [x] Add subscription cancellation and manual reminder scheduling and rescheduling. Verify cancellation and reminder creation and rescheduling through Vite.
- [x] Verify category and payment method availability, income edits and archive, asset warranty edits, maintenance completion, subscription price history and cancellation in Chrome at 390, 768, and 1440 pixels.
- [x] Verify receipt and bill drafts, linked source navigation, insurance premiums, subscription obligations, loan installments and reminder management at all three widths. Both parameterized Chrome tests passed against Compose.

## Remaining MVP and verification

- [x] Add a local CI workflow for frontend build/tests, Maven verification, worker tests and HTTP acceptance against PostgreSQL 17. Verify YAML structure and local test commands.
- [x] Define a CI build matrix for the three application images and a dependency review for pull requests. Parse the workflow and verify its three matrix entries locally.
- [ ] Verify hosted builds and dependency-review results after publishing the workflow.
- [x] Show extraction attempts, retry scheduling and safe failure feedback. Verify owner isolation, missing uploads, unreadable PDF rejection, manual reprocessing and Chrome error presentation.
- [x] Validate supported list parameters, multi-field ordering and stable income pagination. Check invalid date ranges and private account results.
- [x] Return a matching excerpt from within reviewed document evidence and verify a warranty reference beyond the first 640 characters through the API.
- [x] Index the full reviewed text in owner-scoped passages. Verify a reference beyond character 4,000, correction, rejection, archive exclusion, historical citations and reloaded passage text. Physical page coordinates and vector retrieval remain open.
- [x] Rehearse V7 to V9 with historical confirmed/rejected extractions and legacy citations on a disposable PostgreSQL database.
- [x] User approved local backup and V9 upgrade. Restored copy already contained V9. Rebuilt app, verified live counts, checksums, sign-in and session recovery.

- [x] Rehearse encrypted ledger and completed-document backup on synthetic data. Restore into fresh destinations, sign in again, verify a partial payment and source bytes, and retrieve a citation. Automated off-machine backups, production cutover and recovery objectives remain open.

- [x] Verify English OCR for PNG, JPEG, and image-only PDFs in Chrome against Compose. Verify confirmation and citation navigation, plus the existing digital PDF workflow.

- [x] Run the Docker Compose stack. Verify all five migrations, browser registration and session restoration, PDF upload and extraction confirmation, cited chat, source navigation, and sign-out against the bundled services.

- [x] Verify in Chrome that subscriptions and insurance premiums generate visible obligations, and that a quoted loan installment can be recorded and paid.

- [x] Map the 112 numbered PRD requirements and 121 tabulated API routes by domain to implementation and available evidence. See [contract audit](docs/CONTRACT_AUDIT.md).
- [ ] Close the outstanding behavioral gaps from that audit and verify each applicable endpoint contract. Complete DTOs, ownership checks, pagination, filters, archive behavior, validations, analytics and audit history. Add tests for concurrent and interrupted operations.
- [ ] Resolve custom recurrence, automated amortization, and refunds or reversals. Preserve existing obligations and payments throughout.
- [x] Verify recovery on the second attempt after a worker outage, three attempts when the fixture original is unavailable, and manual recovery after restoring the original. Optional live updates remain open. Reminder delivery and its SMTP retry policy have passed against the local mail sink.
- [x] Import selected attachments from saved .eml files locally. Verify explicit selection, digest and review at three browser widths.
- [ ] Connect and verify an inbound receipt email service for automatic intake after provider approval.
- [ ] Complete approved document and retrieval architecture, including owner-scoped chunking, embeddings, citations, provenance and job observability. Verify malformed files, storage failure, and disabled integrations.
- [x] Verify session rotation, rejection of the old session, missing-CSRF rejection, synthetic credential redaction in normal API logs, per-account mutation quotas, upload quotas and assistant quotas. Verify that concurrent requests share a budget and the next minute resets it.
- [x] Check failed writes, invalid filters and credentials in local API logs and responses. Verify Nginx access logs omit query and referrer markers.
- [ ] Verify production error logs, provider configuration and scale limits.
- [ ] Resolve JPA mapping coverage and the planned PostgreSQL/pgvector, Redis and WebSocket/STOMP integration. Obtain approval for any proposed architectural change.
- [ ] Configure recurring encrypted backups, off-machine storage, key recovery, and retention. Test the production-sized restore and cutover against the 24-hour recovery point and four-hour recovery time targets. The local synthetic encrypted restore drill passed.
- [x] Provide a Windows initializer and launcher. Verify the no-overwrite guard, active container checks, private storage readiness, API, web, database and Ollama model discovery.
- [ ] Verify cold startup on a clean Windows installation, hosted CI, deployment instructions, secret configuration and staging. Repeat the full acceptance suite with Java 21.
- [ ] Update the README and this checklist at each verified stage. Complete the MVP only after the documented functionality, persistence, and end-to-end acceptance checks pass.

## Decisions still requiring the user

Record approvals before implementing new financial semantics, changing database relationships, introducing automated financial actions, selecting a provider with meaningful trade-offs, or applying deletion/retention policy. Open items include the custom bill recurrence grammar, changes to existing repeating schedules, loan amortization, reversals, and document retention. New monthly and yearly bills retain their original calendar anchors. Generated one-time obligations retain their existing terms. Unpaid pending expenses can be completed or cancelled. No FX conversion, household collaboration, paid provider, or external deployment has been approved for this MVP.

