# LifeLedger MVP contract audit

Updated on 9 December 2026 against the [PRD](PRD.md), [API specification](API_SPECIFICATION.md), [database design](DATABASE_DESIGN.md), source and [test checkpoint](../PROJECT_STATUS.md). The API tables list 121 method/path pairs across 23 top-level groups. Each group has a matching controller or catalog handler. The public health probe is additional. Route coverage alone does not establish correct behavior for every input.

| PRD requirement range | API groups and route count | Implementation and evidence | Outstanding verification or decisions |
|---|---|---|---|
| AUTH 001–009 | auth 9, users 4 | Accounts and Security handle profile, credentials, session rotation and recovery. Browser tests cover revocation. HTTP checks exercise CSRF, replay rejection and synthetic credential redaction. | Define when sensitive actions require fresh authentication. Validate production email delivery and operational logging. |
| DASH 001–011 | dashboard 3, analytics 6 | Analytics and Overview expose period totals, currency-specific trends, category spending, outstanding balances, activity and document navigation. Reporting and horizon changes have browser coverage. | Measure query performance on a production-sized ledger. |
| EXP 001–009, INC 001–004 | expenses 5, income 5 | Records and Editor handle creation, corrections, filtering, sorting, paging and soft archive. Receipt draft acceptance covers additional linked files, expense tags and location. | Field-name audit history passed for edits and repeated writes. Refund and reversal policy remains open. |
| CAT 001–003, BUD 001–005 | categories 5, budgets 6 | Catalog supports system and private categories. Budget totals use completed expenses, category scope and currency. HTTP and browser checks cover overspending and linked payments. | Inactive-reference edits, budget end dates and field-name audit checks passed. Additional filter and lifecycle combinations remain open. |
| BILL 001–006, SUB 001–007 | bills 5, subscriptions 6 | Schedule generates dated obligations. Subscriptions retain effective price history. Browser coverage includes cancellation, payment and source navigation. | Define custom recurrence and edits to existing schedules. |
| AST 001–005, WAR 001–006 | assets 7, warranties 2, maintenance 4 | Asset views expose warranty and maintenance histories with source-document navigation verified at three viewport widths. Asset values are informational. | Clarify direct asset-document associations in the API and data model. |
| INS 001–006 | insurance-policies 5 | Policy fields include insured parties, dates, coverage and premium schedules. Tests cover generated obligations and reminders. | FR-INS-006 asks for policy documents. The current policy DTO and link tables omit that relationship. Agree the contract before changing the schema. |
| LOAN 001–008 | loans 8 | Owner-scoped quoted installments link to obligations and payment history. Tests cover cross-owner denial and settlement. | Automatic amortization needs an agreed policy. |
| DOC 001–009, AI 001–009 | documents 11, ai 6 | Documents and Assistant implement private upload, OCR review, full reviewed passages, ownership checks, citation history and chat archive. Fixtures cover malformed files, worker recovery and storage loss. | Tesseract reports word-level mean and count. Both retrieval modes returned 13 expected citations across 16 synthetic queries. Browser checks cover manual .eml intake and date choices. Vector embeddings, broader retrieval evaluation and load tests remain open. |
| NOT 001–006 | reminders 5, notifications 5, notification-preferences 2 | Scheduled generation covers seven source types. Local mail acceptance checks delivery and bounded retry. | Live SMTP and production scheduling verification remain open. |
| PAY 001–005, OBL 001–004 | payments 3, obligations 4, payment-methods 5 | Transactions and idempotency keys preserve partial settlement and replay. Payment DTOs identify their target. Tests check date, amount, currency, ownership and target consistency. | Competing expense and maintenance payments and rollback at the final installment audit write passed on disposable PostgreSQL. Production-scale contention testing remains open. |

## Architecture and release gaps

The source uses Spring Boot, JDBC, PostgreSQL/Flyway, private S3-compatible storage and a Python worker. The assistant uses lexical passages from owner-scoped records and confirmed documents. The system design also calls for JPA coverage, vector retrieval, Redis and live updates. Their implementation or approved architectural disposition remains open. Production-scale restore, off-machine backups, hosted CI and staging checks are tracked in the [checklist](../TODO.md).

## Verification entry points

- `scripts/acceptance.py` exercises the live API and data invariants against a disposable database.
- `scripts/browser_acceptance.py` exercises the rendered financial, document, chat and account workflows.
- `scripts/security_acceptance.py` verifies account-scoped limits, session behavior and credential redaction in the fixture logs.
- `scripts/mail_acceptance.py`, `scripts/recovery_acceptance.py` and `scripts/migration_acceptance.py` cover local mail, encrypted recovery and upgrades respectively.
