# LifeLedger AI — Database Design

**Status:** Draft baseline  
**Database:** PostgreSQL 16+ with pgvector  
**Backend mapping:** Java 21 LTS, Spring Boot, Spring Data JPA, Hibernate, Flyway

## 1. Scope and design principles

PostgreSQL is the authoritative store for identity, financial records, expected obligations, actual payments, document metadata, assistant history, reminders, and audit history. The MVP is single-user: every user-owned row is scoped to one `owner_user_id`. Optional household scope is reserved for future sharing; no household collaboration behavior is implied for the MVP.

The source PRD requires expense and income tracking, categories and budgets, bills, subscriptions and historical prices, assets, warranties, maintenance, insurance, loans and installments, obligations and payments, documents and extraction review, AI conversations and embeddings, notifications, and auditability. The tables below cover these requirements. `API_SPECIFICATION.md` is currently empty, so API-specific field nullability cannot be independently confirmed.

Design rules:

- Use UUID primary keys (`UUID` in PostgreSQL); generate in the application or with PostgreSQL `gen_random_uuid()` consistently.
- Store instants as `TIMESTAMPTZ`, normalized to UTC; use `DATE` for calendar dates such as due dates, purchase dates, and expense dates.
- Use `NUMERIC`, never floating-point, for money and rates used in calculations. Map money to Java `BigDecimal`.
- Use ISO 4217 three-letter currency codes (`CHAR(3)` or `VARCHAR(3)` with application validation); this design does not perform FX conversion.
- Use explicit foreign keys, check constraints, and indexes. Avoid database cascades that silently erase financial or audit history.
- Persist enum-like states as constrained `VARCHAR` values unless a later migration decision explicitly adopts PostgreSQL enum types.
- User-facing financial records are archived/cancelled rather than physically deleted. Authentication tokens may be purged after their retention period; audit rows are append-only.

## 2. Entity relationship diagram

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : owns
    USERS ||--o{ PASSWORD_RESET_TOKENS : owns
    USERS ||--o{ HOUSEHOLD_MEMBERSHIPS : joins
    HOUSEHOLDS ||--o{ HOUSEHOLD_MEMBERSHIPS : includes
    USERS ||--o{ CATEGORIES : owns
    USERS ||--o{ EXPENSES : owns
    CATEGORIES ||--o{ EXPENSES : classifies
    PAYMENT_METHODS ||--o{ EXPENSES : optional_method
    USERS ||--o{ INCOME_ENTRIES : owns
    USERS ||--o{ BUDGETS : owns
    CATEGORIES o|--o{ BUDGETS : optional_category
    USERS ||--o{ BILLS : owns
    USERS ||--o{ SUBSCRIPTIONS : owns
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_PRICES : price_history
    USERS ||--o{ ASSETS : owns
    ASSETS ||--o{ WARRANTIES : covered_by
    ASSETS ||--o{ MAINTENANCE_RECORDS : maintained
    USERS ||--o{ INSURANCE_POLICIES : owns
    USERS ||--o{ LOANS : owns
    LOANS ||--o{ LOAN_INSTALLMENTS : schedules
    USERS ||--o{ OBLIGATIONS : owns
    BILLS o|--o{ OBLIGATIONS : source
    SUBSCRIPTIONS o|--o{ OBLIGATIONS : source
    INSURANCE_POLICIES o|--o{ OBLIGATIONS : source
    LOAN_INSTALLMENTS o|--o| OBLIGATIONS : source
    OBLIGATIONS ||--o{ PAYMENTS : settled_by
    EXPENSES o|--o{ PAYMENTS : actual_expense
    MAINTENANCE_RECORDS o|--o{ PAYMENTS : actual_cost
    USERS ||--o{ PAYMENTS : owns
    USERS ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ DOCUMENT_EXTRACTIONS : processed_as
    DOCUMENTS ||--o{ DOCUMENT_ENTITY_LINKS : linked_to
    USERS ||--o{ AI_CONVERSATIONS : owns
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : chunked_as
    USERS ||--o{ REMINDERS : owns
    OBLIGATIONS o|--o{ REMINDERS : due_for
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : actor
```

`o|` denotes an optional relationship. The diagram omits shared ownership semantics: all user-owned foreign keys must have matching owner scope, as specified in section 4. For a loan, the required chain is **Loan → Loan Installment → Obligation → Payment**. A loan installment has one obligation at most; an obligation can have multiple payments to support partial settlement. It is not directly linked to a payment.

## 3. Tables and principal columns

Every user-owned table includes `owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT`. Where future household ownership is supported, it also has nullable `household_id UUID REFERENCES households(id) ON DELETE RESTRICT`; null means the MVP user's personal scope. Timestamps below generally mean `created_at TIMESTAMPTZ NOT NULL` and `updated_at TIMESTAMPTZ NOT NULL`, maintained in UTC. Soft-archivable entities have nullable `archived_at TIMESTAMPTZ`.

### 3.1 Identity and future household scope

- **users**: `id`, normalized unique `email`, `password_hash`, `display_name`, `timezone` (IANA zone), `status`, timestamps. Password hash stores Argon2id or approved equivalent output, never a plaintext password. Unique index on normalized email.
- **auth_sessions**: `id`, `owner_user_id`, `refresh_token_hash BYTEA` (or fixed-format hex), `expires_at TIMESTAMPTZ`, nullable `revoked_at TIMESTAMPTZ`, `replaced_by_session_id UUID NULL`, `created_at`, `last_used_at`. Unique token hash; index `(owner_user_id, expires_at)` and active-session lookup. Store only a cryptographic hash of each opaque refresh token. Rotation creates a new session and revokes the old one transactionally.
- **password_reset_tokens**: `id`, `owner_user_id`, unique `token_hash`, `expires_at TIMESTAMPTZ`, nullable `consumed_at TIMESTAMPTZ`, `created_at`. Store only a cryptographic token hash. Enforce one-time consumption in a transaction; index by owner and expiry.
- **households** (reserved): `id`, `name`, `created_by_user_id`, timestamps, nullable `archived_at`.
- **household_memberships** (future only): `id`, `household_id`, `owner_user_id` (member user), `role`, `joined_at`, nullable `left_at`; unique active membership per `(household_id, owner_user_id)` using a partial unique index. Not needed to enable MVP multi-user collaboration.

### 3.2 Core finance

- **categories**: `id`, ownership/scope columns, `name`, `category_type` (at least expense; income categories may be supported), `is_system`, `is_active`, timestamps. A system category has no owner and is seeded/managed by the application; user categories have an owner. Keep the uniqueness rule separate for system and user rows with partial unique indexes.
- **payment_methods**: `id`, ownership/scope columns, `name`, `is_active`, timestamps. No card security code or banking credential fields.
- **expenses**: `id`, scope, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, `expense_date DATE NOT NULL`, `category_id UUID NOT NULL`, nullable `payment_method_id`, nullable `merchant`, `description`, `location`, `status NOT NULL` constrained to `pending`, `completed`, `cancelled`, `refunded`, nullable `archived_at`, timestamps. Tags are a many-to-many relation through `expense_tags` (or a documented PostgreSQL array if API semantics require it); documents use `document_entity_links`. Category, currency, amount, date, and status are required per PRD; payment method, merchant, description, tags, location, and documents are optional. Index owner/scope with date, status, category, and payment method for filtering and date-based summaries.
- **income_entries**: `id`, scope, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, `income_date DATE NOT NULL`, `source TEXT NOT NULL`, nullable `description`, nullable `archived_at`, timestamps.
- **budgets**: `id`, scope, `period_start DATE NOT NULL`, `period_end DATE NOT NULL`, nullable `category_id`, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, timestamps, nullable `archived_at`; `CHECK (period_end > period_start)`. Null category represents a whole-period budget. A partial unique index prevents duplicate whole-period budgets per scope/currency; a second partial unique index prevents duplicates per scope/category/currency.
- **bills**: `id`, scope, `provider`, nullable `account_label`, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, `next_due_date DATE`, recurrence fields (frequency/interval and optional local scheduling rule), status, timestamps, nullable `archived_at`. A bill is the service relationship; each expected occurrence is an obligation.
- **subscriptions**: `id`, scope, `provider`, nullable `plan`, `billing_cycle`, `currency CHAR(3) NOT NULL`, `next_renewal_date DATE`, status constrained to `active`, `trial`, `paused`, `cancelled`, timestamps, nullable `archived_at`.
- **subscription_prices**: `id`, scope, `subscription_id`, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, `effective_from DATE NOT NULL`, nullable `effective_to DATE`, `created_at`; `CHECK (effective_to IS NULL OR effective_to > effective_from)`. Preserve history; prevent overlapping effective ranges for the same subscription using a PostgreSQL exclusion constraint over a `daterange` (requires `btree_gist`) or enforce the equivalent transactionally. This extension choice is a migration decision.

### 3.3 Assets, maintenance, insurance, and loans

- **assets**: `id`, scope, `name`, `category`, nullable `purchase_date`, nullable `purchase_amount NUMERIC(20,4)`, nullable `purchase_currency CHAR(3)`, nullable `identifier`, nullable `location`, timestamps, nullable `archived_at`. Purchase amount is informational and creates no automatic expense, payment, or depreciation entry.
- **warranties**: `id`, scope, `asset_id`, `provider`, nullable `coverage`, `start_date DATE`, nullable `end_date DATE`, timestamps, nullable `archived_at`; check end date is not before start date.
- **maintenance_records**: `id`, scope, nullable `asset_id`, `maintenance_date DATE`, status (scheduled/completed/cancelled), nullable `cost NUMERIC(20,4)`, nullable `currency CHAR(3)`, nullable `provider`, `notes`, timestamps, nullable `archived_at`. Cost and currency must either both be null or both present; a completed maintenance payment, if recorded, is represented through `payments`.
- **insurance_policies**: `id`, scope, `insurer`, nullable `policy_number`, `category`, nullable `coverage` (structured JSONB only if API contract requires structured values), nullable insured-party details, `start_date DATE`, nullable `end_date DATE`, premium schedule fields, timestamps, nullable `archived_at`. Premium occurrences are obligations; payments do not replace policy or obligation history.
- **loans**: `id`, scope, `lender`, `principal NUMERIC(20,4) NOT NULL CHECK (principal > 0)`, `currency CHAR(3) NOT NULL`, nullable `interest_rate NUMERIC(9,6) CHECK (interest_rate >= 0)`, `start_date DATE NOT NULL`, nullable `end_date DATE`, `payment_frequency`, status, timestamps, nullable `archived_at`; end date must not precede start date.
- **loan_installments**: `id`, scope, `loan_id`, `sequence_number`, `due_date DATE NOT NULL`, `principal_due NUMERIC(20,4)` and `interest_due NUMERIC(20,4)` (nonnegative; default zero if the schedule contract requires), `currency CHAR(3) NOT NULL`, status/schedule metadata, timestamps, nullable `archived_at`; unique `(loan_id, sequence_number)` and, if the domain guarantees it, `(loan_id, due_date)`. Installments are expected schedule rows, not payments.

### 3.4 Obligations and actual payments

- **obligations**: `id`, scope, `due_date DATE NOT NULL`, `amount_due NUMERIC(20,4) NOT NULL CHECK (amount_due > 0)`, `currency CHAR(3) NOT NULL`, status constrained to `upcoming`, `overdue`, `partially_paid`, `paid`, `cancelled`, `source_type`, nullable source foreign keys (`bill_id`, `subscription_id`, `insurance_policy_id`, `loan_installment_id`), nullable `recurrence_key`, timestamps, nullable `archived_at`. Exactly one supported source FK must be populated (enforced by a check constraint). For installment obligations, `loan_installment_id` points to an existing installment and the installment points to its loan. The source FK is authoritative; `source_type` must agree with it. Recurring uniqueness uses partial unique indexes by source and recurrence occurrence, not a nullable composite UNIQUE (see section 5). Preserve cancelled and paid rows.
- **payments**: `id`, scope, `amount NUMERIC(20,4) NOT NULL CHECK (amount > 0)`, `currency CHAR(3) NOT NULL`, `payment_date DATE NOT NULL`, nullable `payment_method_id`, nullable `obligation_id`, nullable `expense_id`, nullable `maintenance_record_id`, `idempotency_key`, `created_at`, nullable `archived_at`. Check that at most one of `expense_id` and `maintenance_record_id` is populated; obligations may additionally be populated to record the settlement allocation. Currency must match the linked obligation/expense/maintenance currency. A payment linked to an obligation reduces its outstanding balance and updates obligation status in the same transaction. For split settlement, multiple payments can reference one obligation; for one payment allocated across obligations, add a separate `payment_allocations` relation rather than duplicating the payment. Unique `(owner_user_id, idempotency_key)` when key is not null.

**No double counting:** expenses are user-entered expense facts; payments are cash settlement facts; obligations are expected amounts. Dashboard expense totals aggregate expenses according to the agreed expense status/date policy and must not also count payments linked to those expenses. Obligation outstanding totals use due less allocated payments and do not count as expenses. For a bill, subscription, insurance premium, or loan obligation with no separate expense row, a payment remains a payment and is not silently copied into `expenses`. If the product later needs expense reporting for settled obligations, define an explicit source-to-expense posting policy and enforce one source identity; do not sum both records as independent spending. Asset purchase amounts remain informational.

### 3.5 Documents, AI, reminders, notifications, audit

- **documents**: `id`, scope, private `object_key`, original filename, MIME type, byte size, SHA-256 content hash, upload/processing status, timestamps, nullable `archived_at`. Store metadata only; object bytes remain in private storage. Unique content hash per owner may be a partial unique index if duplicate behavior is one document per owner/hash.
- **document_extractions**: `id`, scope, `document_id`, provider/model/version, processing status, structured result `JSONB`, nullable confidence `JSONB`/numeric, nullable error details, created/updated timestamps, nullable `confirmed_at`, nullable `rejected_at`. Preserve provenance and review state.
- **document_entity_links**: `id`, scope, `document_id`, `entity_type`, `entity_id`, `created_at`. Because a polymorphic `entity_id` cannot have a normal FK to several tables, implement typed link tables or a registry with real FKs before production; do not claim a polymorphic column is FK-enforced.
- **ai_conversations**: `id`, scope, `title`, timestamps, nullable `archived_at`.
- **ai_messages**: `id`, scope, `conversation_id`, `role`, `content`, `created_at`, nullable model/provider metadata. Message source citations should be normalized in `ai_message_sources` with source type/id and validated source ownership.
- **document_chunks**: `id`, scope, `document_id`, `chunk_index`, text or object reference, content metadata/hash, embedding vector, model/provider identifier, timestamps. pgvector column dimension is intentionally unresolved until provider and model are selected; see section 8. All retrieval indexes and queries must include owner and future household scope.
- **reminders**: `id`, scope, nullable `obligation_id`, reminder type, scheduled time, status, lead-time rule, timestamps; idempotency key unique per scope. Warranty, maintenance, and budget reminders need a typed source reference or dedicated FK as entities require.
- **notifications**: `id`, scope, nullable `reminder_id`, channel (`in_app` or `email`), delivery status, nullable `read_at`, nullable `archived_at`, timestamps; unique idempotency identity for reminder/channel.
- **audit_logs**: `id`, `owner_user_id` (actor), optional `household_id`, action, entity type/id, structured change metadata `JSONB`, request/correlation id, `occurred_at TIMESTAMPTZ`. Append-only to the application role; exclude credentials, raw tokens, and sensitive document contents.

## 4. Relationships, foreign keys, ownership, and deletion

Every FK that links two user-owned records must enforce that both rows have the same `owner_user_id` and compatible `household_id`; a plain FK on `id` alone does not prove ownership. Implement with composite candidate keys and composite FKs, for example a unique `(id, owner_user_id, household_id)` on parent and matching child FK, with nullable household handled consistently. For personal scope, both household IDs are null; a `NULLS NOT DISTINCT` candidate key or separate personal/household constraint strategy may be required. PostgreSQL row-level security can be an additional defense, but does not replace application authorization or relational ownership constraints.

In particular enforce:

- `expenses.category_id` and optional payment method belong to same owner/scope, except approved system categories.
- `loan_installments.loan_id`, `obligations.loan_installment_id`, and `payments.obligation_id` retain matching ownership and currency.
- All optional source FKs on obligations belong to the same owner/scope and exactly one source is present.
- `payments.expense_id`, maintenance reference, obligation, and method cannot be cross-user references.
- Document links, extractions, chunks, conversation messages, reminders, and notifications share the document/conversation/owner scope.
- Household membership and household-scoped records cannot be accepted based on a client-supplied household UUID alone; authorization must verify active membership. MVP requests derive owner ID from the authenticated principal.

Use `ON DELETE RESTRICT` for financial, user-owned, and audit relationships. User removal should follow an explicit account deletion/retention workflow that archives or anonymizes records as legally and productually defined, not cascade-delete financial history. Dependent nonfinancial join rows may use `ON DELETE CASCADE` only when their parent deletion is itself authorized and allowed (for example, an unconfirmed extraction draft); default to restrict until specified. Never cascade-delete payments, obligations, audit records, or documents silently.

## 5. PostgreSQL constraints and indexes

### Nullable uniqueness and recurring obligations

PostgreSQL's default UNIQUE constraint treats NULL values as distinct. Do not use a nullable `(owner_user_id, household_id, source_id, recurrence_key)` unique constraint and assume it prevents duplicates. Use one of:

1. Separate partial unique indexes for each source type, e.g. on `(owner_user_id, household_id, bill_id, recurrence_key) WHERE bill_id IS NOT NULL` (and corresponding subscription, insurance, and loan-installment indexes); or
2. PostgreSQL 15+ `UNIQUE NULLS NOT DISTINCT` where treating null scope as a single personal scope is intended, while still using separate typed source constraints.

For `loan_installment_id`, enforce at most one obligation per installment with a partial unique index `WHERE loan_installment_id IS NOT NULL`. Recurring source indexes must include an unambiguous occurrence key derived from the source and scheduled period/due date. Do not rely on application pre-checks for idempotency.

Other indexes and checks:

- Unique normalized user email; unique session/reset token hashes; indexes on expiry and owner for cleanup and lookup.
- Owner/scope + business-date indexes for expenses, income, obligations, payments, loans/installments, and documents; index all frequently joined FK columns.
- Check positive amounts where records represent positive values, valid date ranges, allowed statuses, currency pairing, and exactly-one obligation source.
- Unique subscription price boundaries as decided; prevent duplicate category/budget/recurrence identities with partial unique indexes where nullable fields are involved.
- Add GIN indexes only for JSONB or tags queries that the API needs. Add pgvector indexes only after embedding model/dimension and query operators are selected.
- Use database uniqueness for payment idempotency and reminder generation; reject reuse of an idempotency key with a different request payload at the application boundary.

## 6. Hibernate and Java mapping

- Map PostgreSQL `NUMERIC(p,s)` to `BigDecimal`, with precision/scale declared in mappings and Bean Validation aligned to database checks. Never map money to `double` or `float`.
- Map UUID to `java.util.UUID`; map `DATE` to `LocalDate`, `TIMESTAMPTZ` to `Instant` (or `OffsetDateTime` with UTC normalization), and local recurrence wall time with an IANA `ZoneId` stored separately.
- Use explicit enum string mappings and align values with database checks. Avoid ordinal enum persistence.
- Use lazy relationships by default and avoid serializing entity graphs as API responses. Repositories and services must include owner/scope predicates.
- Use `@Version` optimistic locking for mutable concurrent records where stale writes would lose user changes. Financial corrections should create audit history.
- Keep database constraints authoritative. JPA validation and service checks improve error messages but do not replace FK, unique, or check constraints.
- pgvector mapping may require a Hibernate type/extension supported by the chosen versions; keep embedding persistence behind a focused repository and decide provider/model/dimension before fixing the column shape.

## 7. Flyway migration and Hibernate schema management

Flyway is the sole owner of production schema evolution. Versioned Flyway migrations establish extensions (including pgvector), tables, constraints, indexes, and any reference data in dependency order. Migrations are committed and reviewed with the application change, run once through a controlled deployment step, and recorded in Flyway's schema history table. Prefer forward corrective migrations; production migrations are not automatically reversed. For large future changes, use expand/migrate/contract steps compatible with rolling application deployment.

Hibernate maps the schema to Java entities and repositories; it must not create or alter production schema. Configure Hibernate schema handling as validation (or none in production), never `create`, `update`, or `create-drop`. During development, validate mappings against a database built by Flyway. Flyway owns constraints that JPA cannot accurately express, including partial indexes, `NULLS NOT DISTINCT`, exclusion constraints, pgvector indexes, and any composite ownership constraints.

## 8. Unresolved database decisions

1. **Embedding provider, model, and vector dimension:** intentionally unresolved. Do not select a `vector(n)` dimension until the provider/model is chosen; migration strategy for later model changes (separate embedding table/model versions versus replacement) also remains open.
2. **API contract and expense nullability:** `API_SPECIFICATION.md` is empty. PRD explicitly requires amount, currency, expense date, category, and status; payment method, merchant, description, tags, location, and document references are optional. Confirm any additional API constraints when that specification is written.
3. **Original entity definition recovery:** the current `DATABASE_DESIGN.md` was empty, so there were no prior table/column definitions available to preserve. Review this baseline against any external/original schema before implementation.
4. **Household representation:** whether household scope is a nullable `household_id` on each row or a separate ownership/scope model, and the composite-FK strategy for personal null scope.
5. **Payment-to-expense semantics:** PRD permits completed expenses to be associated with actual payment records, but does not say if payment amount must equal expense amount, whether partial/multiple payments are allowed, or whether one payment can settle multiple expenses. Baseline supports multiple payments per obligation and one explicit expense reference per payment; introduce allocations if split settlement is required.
6. **Obligation generation details:** recurrence-key format, source ownership for insurance premium schedules, and whether an installment always creates exactly one obligation. This design supports zero or one obligation per installment, with a unique partial index.
7. **System categories:** seeding and authorization rules for shared default categories, including how they coexist with owner/scope composite FKs.
8. **Currency validation and precision:** currency allowlist/reference table and whether `NUMERIC(20,4)` is sufficient for all supported currencies and rate calculations.
9. **Tags and document entity links:** normalize tags and use typed FK link tables, or confirm API query requirements before choosing arrays/polymorphic links.
10. **Data retention/deletion:** account erasure, authentication-token retention, document retention, and legal retention of financial/audit history.
11. **Insurance insured parties and coverage shape, loan installment amortization/status fields, and reminder source coverage:** settle exact structured fields from product/API requirements before migrations.
12. **pgvector version/index type and operational tuning:** choose after the embedding model and representative workload are known.

## 9. Validation against source documents

- **ERD and tables:** the ERD's principal links match the table descriptions. Loan repayment is represented only as Loan → Loan Installment → Obligation → Payment. Expenses can optionally reference a payment in the payment direction; expense and payment remain separate facts.
- **Foreign keys:** every named FK target is defined in this document. `document_entity_links` is explicitly flagged because a polymorphic target cannot be backed by a conventional FK; implement typed tables/registry before claiming referential integrity.
- **PostgreSQL uniqueness:** nullable uniqueness is handled with partial indexes or `NULLS NOT DISTINCT`, not a nullable composite UNIQUE assumption.
- **Java/Spring compatibility:** UUID, `BigDecimal`, `LocalDate`, and UTC `Instant` mappings are compatible with Java 21, Spring Data JPA, and Hibernate; Flyway owns DDL.
- **PRD conflicts:** no intentional feature removal. Expense required/optional fields match PRD FR-EXP-002 through FR-EXP-004. The source `SYSTEM_DESIGN.md` aligns on PostgreSQL/pgvector, Spring Data JPA/Hibernate/Flyway, UTC timestamps, monetary `NUMERIC`, owner scoping, and unresolved embedding dimensions. The API specification is empty, so no API conflict can be assessed; field nullability beyond PRD cannot be validated.

---

**End of Database Design**
