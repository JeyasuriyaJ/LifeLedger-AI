# LifeLedger AI development checklist

Last checkpoint 2026-11-28. See [project status](PROJECT_STATUS.md) for test evidence, known issues, and resume instructions. A checked item records a specific verified result.

## Verified baseline

- [x] Build the Spring Boot JAR targeting Java 21 and migrate an empty PostgreSQL database.
- [x] Verify bill creation, obligation generation, partial settlement, full settlement, retry handling, cross-owner denial, and API restart persistence.
- [x] Verify category budget utilization, linked expense payments, pending expense exclusion, and separate INR/USD totals.
- [x] Verify private upload, PDF text extraction, owner confirmation, cited evidence, and insufficient-evidence behavior using local test services.
- [x] Run worker tests covering service authentication and disabled-provider behavior.
- [x] Build the React client and render the account entry point in headless Chrome.

- [x] Verify A and B through Chrome at desktop, tablet and Android widths, including payment replay, API restart, session refresh, payment history, sign-out, second-account isolation and category budget performance.

## Resume here

- [ ] Implement the dashboard in this order: overdue obligations, upcoming deadlines, outstanding balances, spending, income, budgets, recurring commitments, recent activity, then warranty/insurance/maintenance reminders.
- [ ] Connect document upload, processing and review, conversation history, source navigation, and graceful disabled states to the browser. Exercise C including rejected and corrected extractions.
- [ ] Complete and verify screens for subscriptions and price history, assets, warranties, maintenance, insurance, loans/installments, notification preferences, reminders, and account settings. Support timezone changes and currency settings within the approved contract.

## Remaining MVP and verification

- [ ] Audit each PRD requirement and API endpoint against implementation. Complete DTOs, ownership checks, pagination, filters, archive behavior, validations, analytics and audit history. Add tests for concurrent and interrupted operations.
- [ ] Resolve recurrence edge cases, loan schedules and expense corrections with the user. Preserve existing obligations and payments throughout.
- [ ] Finish background job state, retries and deduplication, automatic reminders, notification delivery, and optional live updates. Verify email using a local mail sink first.
- [ ] Complete approved document and retrieval architecture, including owner-scoped chunking, embeddings, citations, provenance and job observability. Verify malformed files, storage failure, image OCR and disabled integrations.
- [ ] Validate session rotation/revocation, password reset, CSRF, rate limits, log redaction, archive isolation, and worker authentication through integration tests.
- [ ] Resolve JPA mapping coverage and the planned PostgreSQL/pgvector, Redis and WebSocket/STOMP integration. Obtain approval for any proposed architectural change.
- [ ] Add reproducible local provisioning, CI, deployment instructions, secret configuration, health checks, tested backup/restore, and staging verification. Repeat acceptance on exact Java 21 and a clean Windows installation.
- [ ] Update the README and this checklist at each verified stage. Complete the MVP only after the documented functionality, persistence, and end-to-end acceptance checks pass.

## Decisions still requiring the user

Record approvals before implementing new financial semantics, changing database relationships, introducing automated financial actions, selecting a provider with meaningful trade-offs, or applying deletion/retention policy. Open items include custom bill recurrence, schedule edits, month-end/leap-day behavior, loan amortization, expense transitions, reversals and document retention. No FX conversion, household collaboration, paid provider, or external deployment has been approved for this MVP.

