# LifeLedger AI development checklist

For installation and the first demo, follow the [Windows startup guide](README.md#start-lifeledger-on-windows). Checked items below record completed verification.

Last checkpoint 2026-12-01. See [project status](PROJECT_STATUS.md) for test evidence, known issues, and resume instructions. A checked item records a specific verified result.

## Verified baseline

- [x] Build the Spring Boot JAR targeting Java 21 and migrate an empty PostgreSQL database.
- [x] Verify bill creation, obligation generation, partial settlement, full settlement, retry handling, cross-owner denial, and API restart persistence.
- [x] Verify category budget utilization, linked expense payments, pending expense exclusion, and separate INR/USD totals.
- [x] Verify private upload, PDF text extraction, owner confirmation, cited evidence, and insufficient-evidence behavior using local test services.
- [x] Run worker tests covering service authentication and disabled-provider behavior.
- [x] Build the React client and render the account entry point in headless Chrome.

- [x] Verify A and B through Chrome at desktop, tablet and Android widths, including payment replay, API restart, session refresh, payment history, sign-out, second-account isolation and category budget performance.

## Resume here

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

At the 10% five-hour checkpoint on 2026-12-01, the next independent task is to automate the existing frontend, Java and worker regression tests in CI. Open product and external-service items are listed below.

- [x] Rehearse encrypted ledger and completed-document backup on synthetic data. Restore into fresh destinations, sign in again, verify a partial payment and source bytes, and retrieve a citation. Automated off-machine backups, production cutover and recovery objectives remain open.

- [x] Verify English OCR for PNG, JPEG, and image-only PDFs in Chrome against Compose. Verify confirmation and citation navigation, plus the existing digital PDF workflow.

- [x] Run the Docker Compose stack. Verify all five migrations, browser registration and session restoration, PDF upload and extraction confirmation, cited chat, source navigation, and sign-out against the bundled services.

- [x] Verify in Chrome that subscriptions and insurance premiums generate visible obligations, and that a quoted loan installment can be recorded and paid.

- [ ] Audit each PRD requirement and API endpoint against implementation. Complete DTOs, ownership checks, pagination, filters, archive behavior, validations, analytics and audit history. Add tests for concurrent and interrupted operations.
- [ ] Resolve custom recurrence, automated amortization, and refunds or reversals. Preserve existing obligations and payments throughout.
- [ ] Finish document job observability and evaluate optional live updates. Reminder delivery and its SMTP retry policy have passed against the local mail sink.
- [ ] Connect and verify an inbound receipt email service for automatic intake.
- [ ] Complete approved document and retrieval architecture, including owner-scoped chunking, embeddings, citations, provenance and job observability. Verify malformed files, storage failure, and disabled integrations.
- [ ] Validate session rotation/revocation, password reset, CSRF, rate limits, log redaction, archive isolation, and worker authentication through integration tests.
- [ ] Resolve JPA mapping coverage and the planned PostgreSQL/pgvector, Redis and WebSocket/STOMP integration. Obtain approval for any proposed architectural change.
- [ ] Configure recurring encrypted backups, off-machine storage, key recovery, and retention. Test the production-sized restore and cutover against the 24-hour recovery point and four-hour recovery time targets. The local synthetic encrypted restore drill passed.
- [ ] Finish reproducible local provisioning, CI, deployment instructions, secret configuration, health checks, and staging verification. Repeat the full acceptance suite on a clean Windows installation with Java 21.
- [ ] Update the README and this checklist at each verified stage. Complete the MVP only after the documented functionality, persistence, and end-to-end acceptance checks pass.

## Decisions still requiring the user

Record approvals before implementing new financial semantics, changing database relationships, introducing automated financial actions, selecting a provider with meaningful trade-offs, or applying deletion/retention policy. Open items include the custom bill recurrence grammar, changes to existing repeating schedules, loan amortization, reversals, and document retention. New monthly and yearly bills retain their original calendar anchors. Generated one-time obligations retain their existing terms. Unpaid pending expenses can be completed or cancelled. No FX conversion, household collaboration, paid provider, or external deployment has been approved for this MVP.

