# LifeLedger AI — API Specification

**Status:** Draft, implementation baseline  
**API version:** v1  
**Public API owner:** Spring Boot (Java 21)  
**Internal AI service:** Python/FastAPI; private, never called directly by browsers

## 1. API Overview

The API exposes authenticated user operations for the MVP's personal financial and life-management records. It follows the PRD and `DATABASE_DESIGN.md`; household collaboration remains future scope. Every user-owned lookup and mutation is scoped to the authenticated principal. Client-supplied owner IDs are ignored/rejected for authorization.

- Base path: `/api/v1`; JSON request and response bodies use UTF-8.
- Resource paths are lowercase, plural nouns; action subpaths are reserved for explicit state transitions (`archive`, `cancel`, `read`, `confirm`).
- Dates are calendar dates encoded `YYYY-MM-DD`. Timestamps are ISO 8601 UTC, for example `2026-11-27T10:30:00Z`.
- UUIDs are JSON strings. Monetary values are decimal strings (never JSON floating-point numbers), with an ISO 4217 currency code alongside them.
- Public DTOs are independent of JPA entities. Unknown write fields are rejected with `400 MALFORMED_REQUEST`; never bind persistence entities directly.
- Pagination is zero-based: `page=0`, `size=20` by default; `size` must be 1–100 (maximum 100). Out-of-range values return `400`.
- List results accept repeatable `sort=field,direction` parameters (e.g. `sort=expenseDate,desc&sort=createdAt,desc`). Direction is `asc` or `desc`; only the allowed fields listed here are accepted. Each list has a stable `id,asc` tie-breaker if the supplied sort is not unique. Unknown fields/directions return `400`.
- Date filters `from` and `to` are inclusive calendar dates; `from <= to`. Resource-specific aliases (`dueFrom`, `renewalTo`) have the same inclusive semantics. Text filtering is literal case-insensitive substring matching unless an endpoint explicitly says exact; no wildcard syntax is accepted. Enum filters require exact supported values. Filters combine with AND; repeated filter parameters are invalid. Results are owner-scoped before filtering and pagination.
- Allowed sorting fields: expenses `expenseDate,amount,merchant,status,createdAt`; income `incomeDate,amount,source,createdAt`; categories `name,type,createdAt`; budgets `periodStart,periodEnd,amount,createdAt`; payment methods `name,createdAt`; bills `provider,nextDueDate,amount,createdAt`; subscriptions `provider,nextRenewalDate,status,createdAt`; price history `effectiveFrom,amount,createdAt`; assets `name,category,purchaseDate,createdAt`; warranties `provider,startDate,endDate,createdAt`; maintenance `maintenanceDate,status,cost,createdAt`; insurance policies `insurer,startDate,endDate,status,createdAt`; loans `lender,startDate,endDate,principal,createdAt`; installments `sequenceNumber,dueDate,status`; obligations `dueDate,amountDue,status,createdAt`; payments `paymentDate,amount,createdAt`; documents `createdAt,fileName,status`; extractions `createdAt,status`; reminders `scheduledAt,status,createdAt`; notifications `createdAt,readAt,channel`; conversations `updatedAt,createdAt`; messages `createdAt`; sessions `createdAt,lastUsedAt,expiresAt`. Analytics endpoints do not support sorting unless stated.
- `PATCH` is partial update: omitted fields stay unchanged; explicit `null` clears only nullable fields. `PUT` is reserved for complete replacement where explicitly specified; this contract uses PATCH for mutable resources.
- POST that creates a resource returns `201 Created` with a `Location` header. Asynchronous processing returns `202 Accepted`. Successful reads/updates return `200`; successful action with no representation may return `204`.
- Mutating authenticated requests require a short-lived signed JWT access token in `Authorization: Bearer <token>`, except registration, login, refresh, and forgot-password. Account status is checked on every authenticated request.
- Refresh uses an opaque rotating token in an HttpOnly, Secure, SameSite cookie. Cookie name/path/domain and SameSite policy are deployment configuration decisions. Refresh and logout endpoints require CSRF protection (e.g. CSRF token header plus cookie) when cookie-based refresh is enabled. Access token is not stored in a cookie by this contract.
- Payment creation requires `Idempotency-Key`; retries with the same key and same normalized request return the original result, while a changed payload for that key returns `409 IDEMPOTENCY_CONFLICT`.
- A successful business operation can include `meta.requestId`; errors always include it. Do not return stack traces, token hashes, provider secrets, or storage internals.

### Shared ownership and security

Authentication derives `ownerUserId` from the Spring Security principal. Every resource lookup must include owner scope; unknown IDs and foreign-owned IDs should normally both return `404` to avoid resource enumeration. MVP requests do not select a household. Do not accept `ownerUserId` as a write field. Household scope requires future membership authorization and is not enabled by these endpoints.

For all resource endpoints below, authentication is required unless the row explicitly says Public or cookie/CSRF auth. UUID path parameters are required. Default success/error envelopes and statuses are defined in sections 22–23; resource tables state endpoint-specific statuses or exceptions. PATCH bodies contain only the exact writable fields listed and are partial. Create DTOs use required fields unless marked optional. Read DTOs contain the listed fields plus `id`, `createdAt`, `updatedAt` when applicable; never return internal owner IDs.

**Lifecycle rules:** archive is soft and preserves financial, payment, obligation, document, and audit history. Cancel prevents future activity but preserves generated and settled history. DELETE is used only when explicitly safe below; it never cascades into financial history. Every collection endpoint for an archive-capable resource accepts `archived=true|false` (default `false`): false excludes archived rows; true returns only archived rows. Non-archivable resources use their own active/revoked/read filters. Archived records remain accessible by GET-by-ID to their owner and include `archivedAt`; only missing/hard-deleted or out-of-scope records return 404. Archived recurring sources generate no future obligations; archived reminder sources generate no new reminders, and pending unsent reminders for them are cancelled. Already generated obligations, payments, reminders, and audit history remain readable. Unless noted, text filters are case-insensitive substring matches; `merchant`, `provider`, `source`, and `category` use that rule. IDs and enum filters are exact. Filters combine with AND.

## 2. Authentication APIs

| Method and path | Auth | Request | Success | Rules and errors |
|---|---|---|---|---|
| `POST /api/v1/auth/register` | Public | `{ "email": "a@example.com", "password": "...", "displayName": "A" }` | `201` user profile; no password/hash | Email normalized and unique; password policy and rate limits. `400`, `409`, `422`, `429`. |
| `POST /api/v1/auth/login` | Public | `{ "email": "a@example.com", "password": "..." }` | `200` `{ "data": { "accessToken": "...", "tokenType": "Bearer", "expiresAt": "...", "user": {...} } }`; sets refresh cookie | Generic invalid-credential `401`; rate limited. No refresh token in body. |
| `POST /api/v1/auth/refresh` | Refresh cookie + CSRF | No body | `200` new access token; rotates cookie/session | Old refresh session revoked and new one persisted atomically. Replay/revoked/expired token `401`; CSRF failure `403`. |
| `POST /api/v1/auth/logout` | Access + CSRF | No body | `204`; expires cookie | Revokes current refresh session. Idempotent logout. |
| `POST /api/v1/auth/logout-all` | Access + CSRF | No body | `204` | Revokes all user's active refresh sessions. |
| `POST /api/v1/auth/forgot-password` | Public | `{ "email": "a@example.com" }` | `202` generic acknowledgement | Same response whether account exists. Never return/send reset token through API response; rate-limit. |
| `POST /api/v1/auth/reset-password` | Public reset token | `{ "token": "...", "newPassword": "..." }` | `204` | Token hash lookup, expiry and single-use consumption; revoke all active refresh sessions. Invalid/expired/consumed `400` or generic `422`. |
| `GET /api/v1/auth/sessions` | Access | Pagination | `200` session list (IDs, created/last-used/expiry, current flag; no token/hash) | Only current user's sessions. |
| `DELETE /api/v1/auth/sessions/{sessionId}` | Access + CSRF | UUID path | `204` | Revokes selected owned session; current session revocation is allowed. Foreign/missing `404`. |

Security rules: passwords are hashed with Argon2id or approved equivalent. Access JWTs are short-lived; refresh tokens are opaque, random, hashed at rest, expiring, rotated, and revocable. Never log credentials, raw tokens, reset links, or session cookies. Exact password policy, JWT claims/signing, refresh-cookie attributes and reset delivery are unresolved configuration decisions.

## 3. User and Profile APIs

| Method/path | Request/query | Success | Validation/authorization |
|---|---|---|---|
| `GET /api/v1/users/me` | — | `200` `{id,email,displayName,timezone,status,createdAt}` | Own profile only; omit password hash. |
| `PATCH /api/v1/users/me` | `{ "displayName": "..." }` | `200` profile | Only `displayName` is writable. |
| `GET /api/v1/users/me/preferences` | — | `200` preferences object | Returns timezone, the only general preference currently defined. |
| `PATCH /api/v1/users/me/preferences` | `{ "timezone":"Asia/Calcutta" }` | `200` preference DTO | Validate IANA timezone and reject unknown keys. Use the notification preferences endpoints in section 18 for notification settings. |

## 4. Category APIs

For the implemented MVP API, `type` is exactly `expense`. Expense categories are implemented and expense records may reference only `expense` categories. Income categorization is **deferred** because `income_entries` has no category relationship in the current database schema. The API does not accept or return income categories or `categoryId` on income records until that schema relationship is added. System expense categories are read-only and visible to all users; custom categories belong to their creator.

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/categories` | `type`, `active`, pagination | `200` list | Includes active system categories plus caller-owned categories; never other users' categories. |
| `POST /api/v1/categories` | `{ "name":"Groceries", "type":"expense" }` | `201` category | Name required and nonblank; type constrained to supported category types; new category is user-owned and active. |
| `GET /api/v1/categories/{categoryId}` | UUID | `200` category | Own or approved system category only. |
| `PATCH /api/v1/categories/{categoryId}` | `{ "name":"...", "active":false }` | `200` category | System categories cannot be renamed/deleted by users. Disabling does not rewrite historical expenses. |
| `DELETE /api/v1/categories/{categoryId}` | UUID | `204` | Only if deletion is explicitly safe and category is unused; otherwise `409`. Prefer disabling to preserve history. System categories are not deletable. |

Category DTO: `{ "id":"uuid", "name":"Groceries", "type":"expense", "system":false, "active":true, "createdAt":"...", "updatedAt":"..." }`. Create fields: `name:string` required, `type:"expense"` required. PATCH fields: `name:string?`, `active:boolean?`; `type` is immutable. DELETE returns `409 CATEGORY_IN_USE` when referenced; otherwise permanently deletes only the unused custom category. Prefer `active:false` to preserve selection history.

## 5. Expense APIs

Expense required fields follow PRD FR-EXP-002: `amount`, `currency`, `expenseDate`, `categoryId`, and `status`. Optional fields: `paymentMethodId`, `merchant`, `description`, `tags`, `location`, and document associations. Supported statuses: `pending`, `completed`, `cancelled`, `refunded`.

Expense DTO fields: `amount:string` positive decimal, `currency:string` ISO 4217, `expenseDate:string` date, `categoryId:UUID`, `status:enum`, `paymentMethodId:UUID|null`, `merchant:string|null`, `description:string|null`, `tags:string[]` (default `[]`), `location:string|null`, `documentIds:UUID[]` (default `[]`). PATCH accepts these same fields optionally; status transitions follow the rules below. Responses also include identifiers and timestamps.

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/expenses` | `from`, `to`, `categoryId`, `paymentMethodId`, `merchant`, `status`, `archived`, pagination/sort | `200` page | Search/filter only caller's records; merchant uses shared case-insensitive substring rule. |
| `POST /api/v1/expenses` | Expense fields below | `201` expense | Positive decimal amount string; valid ISO currency; owned or system category; optional payment method must belong to user. Does not create a payment. |
| `GET /api/v1/expenses/{expenseId}` | UUID | `200` expense | Caller-owned only. |
| `PATCH /api/v1/expenses/{expenseId}` | `amount?`, `currency?`, `expenseDate?`, `categoryId?`, `status?`, `paymentMethodId?`, `merchant?`, `description?`, `tags?`, `location?`, `documentIds?` | `200` expense | Validate resulting resource; category/method/document ownership enforced. Corrections audited; amount, currency, and status changes must preserve linked payments as described below. |
| `POST /api/v1/expenses/{expenseId}/archive` | Empty body | `200` archived expense | Sets archived state; does not delete linked payment/audit history. |

Create example:

```json
{
  "amount": "1250.50",
  "currency": "INR",
  "expenseDate": "2026-11-26",
  "categoryId": "11111111-1111-4111-8111-111111111111",
  "status": "completed",
  "paymentMethodId": null,
  "merchant": "Market",
  "description": "Weekly groceries",
  "tags": ["home"],
  "location": null,
  "documentIds": []
}
```

Response includes `id`, those fields, `createdAt`, `updatedAt`, and `archivedAt`. Expense and payment are different facts: creating an expense never creates a payment. A completed expense may later be associated with payment(s) only through the payment API; no automatic duplicate spending entry is created.

Status behavior: `pending` is recorded but not completed; `completed` is realized expense activity; `cancelled` is excluded from expense totals; `refunded` remains visible as refunded history and is excluded from gross expense totals (refund amounts are not inferred as income). Analytics include only `completed` by default; status-filtered views can include other states. Archived records are excluded from analytics by default and remain accessible in historical record reads. Moving to/from completed, cancelled, or refunded is audited. A refund does not delete the original expense or implicitly create an income/payment record. A payment association does not cause the expense to be counted twice.

Expense PATCH must reject an amount below the sum of existing linked payments with `409 PAYMENT_EXCEEDS_OUTSTANDING`. While linked payments exist, reject currency changes and any status change that would invalidate the payment associations with `409 PAYMENT_TARGET_UPDATE_CONFLICT`. In the current contract, an expense with linked payments must remain `completed` when patched. Preserve all linked payments without modifying or deleting them.

## 6. Income APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/income` | `from`, `to`, `source`, pagination/sort | `200` page | Scope to user. |
| `POST /api/v1/income` | `{ "amount":"50000.00", "currency":"INR", "incomeDate":"2026-11-01", "source":"Salary", "description":null }` | `201` income | Amount positive decimal string, currency valid, date required, source required. |
| `GET /api/v1/income/{incomeId}` | UUID | `200` income | Caller-owned only. |
| `PATCH /api/v1/income/{incomeId}` | `amount?`, `currency?`, `incomeDate?`, `source?`, `description?` | `200` income | Result must retain required amount/currency/date/source; corrections auditable. |
| `POST /api/v1/income/{incomeId}/archive` | Empty | `200` archived income | Soft archive; history retained. |

Income DTO: `amount:string`, `currency:string`, `incomeDate:YYYY-MM-DD`, `source:string`, `description:string|null`; PATCH accepts these fields optionally. Response adds `id`, timestamps, and `archivedAt`.

## 7. Budget APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/budgets` | `from`, `to`, `categoryId`, pagination | `200` page | Currency-aware; null category indicates whole-period budget. |
| `POST /api/v1/budgets` | `{ "periodStart":"2026-11-01", "periodEnd":"2026-12-01", "categoryId":null, "amount":"30000.00", "currency":"INR" }` | `201` budget | Positive amount; end exclusive in calculations and after start; optional category must be authorized. No duplicate budget for same scope/period/category/currency (`409`). |
| `GET /api/v1/budgets/{budgetId}` | UUID | `200` budget | Caller-owned only. |
| `PATCH /api/v1/budgets/{budgetId}` | `periodStart?`, `periodEnd?`, `categoryId?:UUID|null`, `amount?`, `currency?` | `200` budget | Validate final combination and uniqueness. |
| `POST /api/v1/budgets/{budgetId}/archive` | Empty | `200` budget | Historical performance remains available. |
| `GET /api/v1/budgets/{budgetId}/performance` | — | `200` `{budget,spent,remaining,utilization}` | Backend calculates using expense policy; monetary values strings. `spent` and `remaining` are currency-specific. |

Budget DTO: `periodStart`, `periodEnd` (exclusive), `categoryId:UUID|null` (null means whole-period), `amount:string`, `currency:string`; response adds `id`, timestamps, `archivedAt`. Performance DTO: `{budgetId,currency,budgetAmount,spentAmount,remainingAmount,utilizationPercent,from,to}`; percent is a decimal string, all money values strings.

### Concurrent invoice drafts

The expense editor requests `POST /api/v1/expenses?checkInvoice=true` for an invoice draft. The API locks the attached documents in stable order within the save transaction. An active expense with any shared document, matching expense date, currency and numeric amount returns `409 DUPLICATE_INVOICE_EXPENSE`. A user who confirms a separate expense can use the ordinary POST route. Manual entries retain the existing behavior.

## 8. Payment Method APIs

Catalog update audit entries store a sorted list of changed field names in `change_metadata.changedFields`. Repeating an identical edit records an empty list. The metadata omits submitted values.

New expense and payment associations require active references. Editing an expense may retain its existing inactive category or payment method. Replaying the same successful payment with the original idempotency key returns its original result even if the payment method was subsequently disabled.

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/payment-methods` | `active`, pagination | `200` list | Caller-owned only. |
| `POST /api/v1/payment-methods` | `{ "name":"Debit card" }` | `201` method | Name required. Do not accept card number, security code, banking credentials, or secrets. |
| `GET /api/v1/payment-methods/{paymentMethodId}` | UUID | `200` method | Caller-owned only; `404` out of scope. |
| `PATCH /api/v1/payment-methods/{paymentMethodId}` | `{ "name":"...", "active":false }` | `200` method | Historical transactions retain their references. |
| `DELETE /api/v1/payment-methods/{paymentMethodId}` | UUID | `204` | Only if unused; otherwise `409`, or deactivate via PATCH. Never cascade-delete payments. |

Payment method DTO: `{id,name,active,createdAt,updatedAt}`. Create fields: `name:string`; PATCH fields: `name?:string`, `active?:boolean`. DELETE permanently removes only an unused method.

## 9. Bill APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/bills` | `active`, `dueFrom`, `dueTo`, pagination | `200` page | Caller-owned only. |
| `POST /api/v1/bills` | Provider, nullable account label, amount string, currency, due date, recurrence, `documentIds?` | `201` bill | One-time or recurring; recurrence must be internally consistent and use user timezone for local schedule. |
| `GET /api/v1/bills/{billId}` | UUID | `200` bill | Caller-owned only. |
| `PATCH /api/v1/bills/{billId}` | `provider?`, `accountLabel?:string|null`, `amount?`, `currency?`, `nextDueDate?:date|null`, `recurrence?`, `active?`, `documentIds?` | `200` bill | Updates preserve generated obligations and recorded payments. A generated one-time obligation locks the bill amount, currency, due date and recurrence. |
| `POST /api/v1/bills/{billId}/archive` | Empty | `200` bill | Prevents future generation; preserves history. |

Bill is a service relationship; each due instance is an obligation. Generation is asynchronous/idempotent and database uniqueness prevents duplicate source occurrence obligations. Exact recurrence syntax and whether schedule changes revise a pending obligation are unresolved.

Bill DTO: `provider:string`, `accountLabel:string|null`, `amount:string`, `currency:string`, `nextDueDate:date|null`, `recurrence:{frequency,interval,dayOfMonth?,monthOfYear?,timeZone}|null`, `active:boolean`, `documentIds:UUID[]`. `frequency` is `weekly|monthly|yearly|custom`; fields not applicable to the selected frequency are omitted. Response adds ID/timestamps/archive time. The `custom` interval grammar remains unresolved.

## 10. Subscription APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/subscriptions` | `status`, `renewalFrom`, `renewalTo`, pagination | `200` page | Status: `active`, `trial`, `paused`, `cancelled`. |
| `POST /api/v1/subscriptions` | `{provider,plan,billingCycle,currency,nextRenewalDate,amount}` | `201` subscription and initial price record | Provider, cycle, currency and next date required; amount required for initial effective price. |
| `GET /api/v1/subscriptions/{subscriptionId}` | UUID | `200` subscription | Caller-owned only. |
| `PATCH /api/v1/subscriptions/{subscriptionId}` | `provider?`, `plan?:string|null`, `billingCycle?`, `currency?`, `nextRenewalDate?`, `status?`, `newPrice?:{amount,currency,effectiveFrom}` | `200` subscription | Price change creates a new effective price; do not overwrite history. |
| `POST /api/v1/subscriptions/{subscriptionId}/cancel` | Optional `{ "effectiveDate":"YYYY-MM-DD" }` | `200` subscription | Idempotent; no future obligations after effective cancellation; already-created/history obligations remain. |
| `GET /api/v1/subscriptions/{subscriptionId}/price-history` | Pagination | `200` price entries | Effective ranges ordered; historical values immutable through ordinary API. |

Subscription DTO: `provider:string`, `plan:string|null`, `billingCycle:string`, `currency:string`, `nextRenewalDate:date`, `status:active|trial|paused|cancelled`, `currentPrice:{amount:string,currency,effectiveFrom}`; response adds ID/timestamps/archive time. Price history DTO: `id,amount,currency,effectiveFrom,effectiveTo|null,createdAt`. PATCH `newPrice` appends a history row and sets the active price; `newPrice` must not be combined with a separate `currency` update.

## 11. Asset APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/assets` | `category`, `archived`, pagination/sort | `200` page | Caller-owned records only. |
| `POST /api/v1/assets` | `{name,category,purchaseDate?,purchaseAmount?,purchaseCurrency?,identifier?,location?}` | `201` asset | Optional purchase amount/currency must be supplied together and amount is positive. Informational only; never auto-creates expense/payment/depreciation. |
| `GET /api/v1/assets/{assetId}` | UUID | `200` asset including warranty/maintenance summaries | Associations remain owner-scoped. |
| `PATCH /api/v1/assets/{assetId}` | `name?`, `category?`, `purchaseDate?:date|null`, `purchaseAmount?:string|null`, `purchaseCurrency?:string|null`, `identifier?:string|null`, `location?:string|null` | `200` asset | Validate ownership and purchase amount/currency pairing. |
| `POST /api/v1/assets/{assetId}/archive` | Empty | `200` asset | Preserve associated records. |

Asset DTO: `name:string`, `category:string`, `purchaseDate:date|null`, `purchaseAmount:decimal-string|null`, `purchaseCurrency:ISO-4217|null`, `identifier:string|null`, `location:string|null`; response adds ID/timestamps/archive time and warranty/maintenance summaries. Purchase amount is informational only.

## 12. Warranty and Maintenance APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/assets/{assetId}/warranties` | pagination | `200` list | Asset must belong to caller. |
| `POST /api/v1/assets/{assetId}/warranties` | `{provider,coverage?,startDate,endDate?,documentIds?}` | `201` warranty | End date cannot precede start; document links must be owned. |
| `GET /api/v1/warranties/{warrantyId}` | UUID | `200` warranty | Caller-owned only; `404` if not found/out of scope. |
| `PATCH /api/v1/warranties/{warrantyId}` | `provider?`, `coverage?:string|null`, `startDate?`, `endDate?:date|null`, `documentIds?` | `200` warranty | Caller-owned; validate date range. |
| `GET /api/v1/maintenance` | `assetId`, date range, `status`, pagination | `200` page | Caller-owned only. |
| `POST /api/v1/maintenance` | `{assetId?,maintenanceDate,status,cost?,currency?,provider?,notes?,documentIds?}` | `201` record | Cost and currency supplied together; positive cost. May create reminder. |
| `GET /api/v1/maintenance/{maintenanceId}` | UUID | `200` record | Caller-owned only. |
| `PATCH /api/v1/maintenance/{maintenanceId}` | `assetId?:UUID|null`, `maintenanceDate?`, `status?`, `cost?:decimal-string|null`, `currency?:ISO-4217|null`, `provider?:string|null`, `notes?:string|null`, `documentIds?` | `200` record | Payment is not created by changing status/cost; create payment explicitly. With linked payments, reject cost below their sum with `409 PAYMENT_EXCEEDS_OUTSTANDING`. Reject clearing cost or changing currency (including clearing it) with `409 PAYMENT_TARGET_UPDATE_CONFLICT`. Preserve all linked payments without modifying or deleting them. |

Warranty DTO: `assetId:UUID`, `provider:string`, `coverage:string|null`, `startDate:date`, `endDate:date|null`, `documentIds:UUID[]`; response adds ID/timestamps/archive time. PATCH accepts `provider?`, `coverage?:string|null`, `startDate?`, `endDate?:date|null`, `documentIds?`. Maintenance DTO: `assetId:UUID|null`, `maintenanceDate:date`, `status:scheduled|completed|cancelled`, `cost:decimal-string|null`, `currency:ISO-4217|null`, `provider:string|null`, `notes:string|null`, `documentIds:UUID[]`; cost and currency must be jointly null or present and positive. Response adds ID/timestamps and related payment summary, if any; PATCH accepts same fields optionally.

Reminder and payment associations are represented as related resources/summary IDs; a maintenance record's cost is not itself a cash payment. A maintenance record may omit cost and currency, but both fields must be non-null before it can receive a payment (section 16). Deletion endpoints are omitted because PRD requires history and gives no physical-delete permission.

## 13. Insurance APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/insurance-policies` | `status`, `category`, date filters, pagination | `200` page | Caller-owned only. |
| `POST /api/v1/insurance-policies` | `{ "insurer":"...", "policyNumber":null, "category":"health", "coverage":{"description":"..."}, "insuredParties":["..."], "startDate":"2026-01-01", "endDate":null, "status":"active", "premiumSchedule":{"amount":"1000.00","currency":"INR","frequency":"monthly","interval":1,"nextDueDate":"2026-12-01","timeZone":"Asia/Calcutta"} }` | `201` policy | Required fields per PRD; private policy data. Schedule occurrences become obligations. |
| `GET /api/v1/insurance-policies/{policyId}` | UUID | `200` policy | Caller-owned only. |
| `PATCH /api/v1/insurance-policies/{policyId}` | `insurer?`, `policyNumber?:string|null`, `category?`, `coverage?:{description:string}|null`, `insuredParties?:string[]`, `startDate?`, `endDate?:date|null`, `status?:active|expired|cancelled`, `premiumSchedule?:{amount,currency,frequency,interval,nextDueDate,timeZone}|null` | `200` policy | Does not delete generated obligation/payment history. |
| `POST /api/v1/insurance-policies/{policyId}/archive` | Empty | `200` policy | Stops future schedule generation according to policy; history retained. |

Insurance DTO: `insurer:string`, `policyNumber:string|null`, `category:string`, `coverage:{description:string}|null`, `insuredParties:string[]`, `startDate:date`, `endDate:date|null`, `status:active|expired|cancelled`, `premiumSchedule:{amount:decimal-string,currency:ISO-4217,frequency:weekly|monthly|yearly|custom,interval:positive-integer,nextDueDate:date,timeZone:IANA-zone}|null`; response adds ID/timestamps/archive time and associated obligation summaries. Unsupported policy attributes (coverage limits, exclusions, claims and beneficiary structures) are not accepted in MVP. For `custom`, interval is a count of days; otherwise it is a count of the stated frequency unit.

## 14. Loan APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/loans` | `status`, pagination | `200` page | Caller-owned only. |
| `POST /api/v1/loans` | `{lender,principal,currency,interestRate?,startDate,endDate?,paymentFrequency}` | `201` loan | Principal positive decimal string; interest rate decimal string when present and nonnegative. No unsupplied amortization assumptions. |
| `GET /api/v1/loans/{loanId}` | UUID | `200` loan | Caller-owned only. |
| `PATCH /api/v1/loans/{loanId}` | `lender?`, `principal?`, `currency?`, `interestRate?:decimal-string|null`, `startDate?`, `endDate?:date|null`, `paymentFrequency?`, `status?` | `200` loan | Does not silently rewrite installments or payments; schedule terms do not regenerate existing history. |
| `POST /api/v1/loans/{loanId}/archive` | Empty | `200` loan | Preserves repayment history and obligations. |
| `POST /api/v1/loans/{loanId}/installments` | `{dueDate,principalDue,interestDue}` | `201` installment | Adds the supplied installment to an active caller-owned loan in the loan currency and creates one linked obligation. Principal and interest are nonnegative decimals with a positive combined total. |
| `GET /api/v1/loans/{loanId}/installments` | `status`, `dueFrom`, `dueTo`, pagination/sort | `200` page | Loan must be caller-owned. |
| `GET /api/v1/loans/{loanId}/installments/{installmentId}` | UUIDs | `200` installment with optional obligation summary | Installment must belong to path loan and caller. |

Loan DTO: `lender:string`, `principal:decimal-string`, `currency:ISO-4217`, `interestRate:decimal-string|null`, `startDate:date`, `endDate:date|null`, `paymentFrequency:string`, `status:string`; response adds ID/timestamps/archive time. Installment DTO: `{id,sequenceNumber,dueDate,principalDue,interestDue,currency,status,obligation}`. `principalDue` and `interestDue` are required nonnegative decimal strings; `amountDue` is their server-calculated sum (decimal string), and currency is ISO 4217. Installment `status` is `upcoming|overdue|paid`; `partially_paid` is represented by the linked obligation status, not installment status. `obligation` is null or `{id,status,paidAmount,outstandingAmount}`. Installment read is owner-scoped via its loan.

Repayment chain is strictly **Loan → Loan Installment → Obligation → Payment**. No installment-to-payment endpoint or direct FK is exposed. Installments and payments remain distinct. Their expected/paid status is derived or transactionally synchronized as documented for obligations.

## 15. Obligation APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/obligations` | `status`, `dueFrom`, `dueTo`, `sourceType`, pagination/sort | `200` page | Status supports `upcoming`, `overdue`, `partially_paid`, `paid`, `cancelled`; overdue can be computed against current date/timezone policy. |
| `GET /api/v1/obligations/{obligationId}` | UUID | `200` obligation plus payment summaries | Caller-owned only; include outstanding amount calculated server-side. |
| `PATCH /api/v1/obligations/{obligationId}` | `dueDate?`, `amountDue?`, `currency?` | `200` obligation | Cannot set status/source or mark paid; validate currency and source, audit changes. Amount/date editing is allowed only while no payment exists; otherwise `409 OBLIGATION_HAS_PAYMENTS`. |
| `POST /api/v1/obligations/{obligationId}/cancel` | `{ "reason": "..." }` optional | `200` cancelled obligation | Cannot cancel paid or partially paid obligation (`409 OBLIGATION_HAS_PAYMENTS`). Never deletes payment history. |

Paid status is set only by payment allocation and transactionally consistent payment processing, not by arbitrary client PATCH.

Obligation DTO: `id,dueDate,amountDue,currency,status,sourceType,sourceId,paidAmount,outstandingAmount,payments[]`; statuses are `upcoming|overdue|partially_paid|paid|cancelled`. `paidAmount` and `outstandingAmount` are backend-calculated decimal strings. Source types: `bill|subscription|insurance_policy|loan_installment`. Cancel body is `{ "reason": "..." }` with optional reason; cancelled obligations with any payment cannot be cancelled (`409`) unless a future reversal policy is defined.

## 16. Payment APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/payments` | `from`, `to`, `obligationId`, `expenseId`, `maintenanceId`, pagination/sort | `200` page | Scope before filtering. Payments are actual activity, not expected obligations. |
| `POST /api/v1/payments` | Header `Idempotency-Key`; body below | `201` payment (or original response on exact retry) | Positive amount, valid currency/date; references owned; currency matches linked records. Maintenance targets require non-null cost and currency. Obligation update occurs in same DB transaction. |
| `GET /api/v1/payments/{paymentId}` | UUID | `200` payment with links | Caller-owned only. |

Example body:

```json
{
  "amount": "2500.00",
  "currency": "INR",
  "paymentDate": "2026-11-27",
  "paymentMethodId": null,
  "obligationId": "22222222-2222-4222-8222-222222222222",
  "expenseId": null,
  "maintenanceId": null
}
```

Payment DTO: `amount:decimal-string`, `currency:ISO-4217`, `paymentDate:date`, `paymentMethodId:UUID|null`, and target IDs `obligationId:UUID|null`, `expenseId:UUID|null`, `maintenanceId:UUID|null`. Response adds `id`, `createdAt`, and the single `target` summary (`type`, `id`, and human-readable `label`). Payment list, detail, history and idempotent replay expose the same fields. Exactly one target ID must be non-null: obligation OR expense OR maintenance. No target is `422 PAYMENT_TARGET_REQUIRED`; more than one target is `422 PAYMENT_TARGET_CONFLICT`. Thus each payment references at most one obligation and cannot combine an obligation with an expense or maintenance record. All targets must belong to caller and have matching currency. Payment method, when supplied, must belong to caller. Expense-target payments require a `completed`, unarchived expense. For a maintenance target, reject payment creation with `422 PAYMENT_TARGET_NOT_PAYABLE` if either `cost` or `currency` is null. This API restriction is stricter than the database's nullable FK shape and is enforced as a domain invariant.

An obligation may be settled by multiple payments; each reduces outstanding balance and can transition `upcoming`/`overdue` to `partially_paid` or `paid`. Reject payment amount greater than the remaining obligation balance (`409 PAYMENT_EXCEEDS_OUTSTANDING`). Since a payment has exactly one target, partial obligation settlement is multiple payment rows each targeting the same obligation. Multiple payment rows may also target the same expense; this represents installments against that one expense. Each expense-target payment must not exceed `expense.amount - sum(existing payments targeting that expense)`; excess is `409 PAYMENT_EXCEEDS_OUTSTANDING`. The expense amount remains the recognized expense total regardless of settlement count or sum. Each maintenance-target payment must not exceed `maintenance.cost - sum(existing payments targeting that maintenance record)`; excess is `409 PAYMENT_EXCEEDS_OUTSTANDING`. Do not create another expense to represent partial settlement. An exact idempotent retry returns the same payment; same key with different request is `409 IDEMPOTENCY_CONFLICT`.

Expense totals are calculated from qualifying expense records only, never from payment rows. Payments are cash-settlement activity and may be shown in payment summaries separately; they never add to expense analytics even when multiple payment rows reference the same expense. Expense amount is the recognized expense amount; sum of related payment amounts is settlement progress only and is not substituted for the expense amount. Obligations are expected amounts, not realized expenses. No FX conversion is implied.

## 17. Document APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `POST /api/v1/documents/upload-session` | `{ "fileName":"receipt.pdf", "mimeType":"application/pdf", "sizeBytes":12345 }` | `201` `{documentId,uploadUrl,uploadHeaders,expiresAt}` | Authenticated owner only; presigned private upload, temporary URL, upload status `pending_upload`. Validate declared and actual content. |
| `POST /api/v1/documents/{documentId}/complete` | `{ "contentHash":"<sha256>" }` | `202` document status | Verify uploaded object, ownership/key, MIME, size and SHA-256. Duplicate content detected and reported. |
| `GET /api/v1/documents` | `fileName` (case-insensitive substring), `status`, `from`, `to`, `archived`, pagination | `200` page | Own metadata only. |
| `GET /api/v1/documents/{documentId}` | UUID | `200` metadata and extraction status | Never expose permanent public URL. |
| `GET /api/v1/documents/{documentId}/download` | UUID | `200` short-lived redirect/URL response | Reauthorize owner then issue short-lived presigned download. No public bucket URLs. |
| `POST /api/v1/documents/{documentId}/process` | Optional `{ "force": false }` | `202` job/status | Queues idempotent processing; cannot bypass ownership or retry policy. |
| `GET /api/v1/documents/{documentId}/processing-status` | none | `200` latest job or `data: null` before queueing | Owner only. Returns `id`, `status`, `attempts`, `createdAt`, `errorCode` and `retryAt`. A permanently unreadable file reports `UNREADABLE_DOCUMENT`. |
| `GET /api/v1/documents/{documentId}/extractions` | pagination | `200` extraction metadata/results | Owner-scoped; unconfirmed extraction is not authoritative financial data. |
| `POST /api/v1/documents/{documentId}/extractions/{extractionId}/confirm` | Optional reviewed corrections object | `200` confirmed extraction/result | Explicit user confirmation; preserves provider/model provenance and review history. Creating/linking financial entities requires their normal APIs or explicit supported confirmation flow. |
| `POST /api/v1/documents/{documentId}/extractions/{extractionId}/reject` | Optional `{ "reason":"..." }` | `200` rejected extraction | Does not delete source document. |
| `POST /api/v1/documents/{documentId}/archive` | Empty | `200` archived metadata | No physical deletion implied. |

Document DTO: `id,fileName,mimeType,sizeBytes,contentHash,status,createdAt,updatedAt,archivedAt,extractions[]`; do not return `objectKey` or permanent storage URLs. Upload-session response fields: `documentId,uploadUrl,uploadHeaders,expiresAt`. Extraction DTO: `id,documentId,provider,model,version,status,result,confidence,error,createdAt,confirmedAt,rejectedAt`; sensitive extracted contents are returned only to the owner. Confirm body: `{ "corrections": {} }` optional object; reject body: `{ "reason": "..." }` optional string. Process response identifies queued status/job without exposing internal worker details.

For Tesseract OCR, `confidence` contains `meanWordScore` (0–100) and `scoredWords` (the count contributing to that mean). Digital text extraction and historical or unscored OCR results can return null. The score describes the original recognition pass. User review controls whether the assistant may cite the document.

Allowed PRD file types are PDF, JPEG, PNG. Maximum size and MIME allowlist detail remain configurable unresolved decisions. Object storage is private. Upload status follows system design (`pending_upload`, `uploaded`, `processing`, `processed`, `needs_review`, `failed`, `cancelled`). Spring Boot owns public endpoints; it may call authenticated private FastAPI processing APIs internally. Never return internal service URLs or credentials.

## 18. Reminder and Notification APIs

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/reminders` | `status`, `scheduledFrom`, `scheduledTo`, pagination | `200` page | Own reminders only. |
| `POST /api/v1/reminders` | `{sourceType,sourceId,scheduledAt,channel?}` | `201` reminder | Source must be owned and eligible; schedule timestamp UTC. Generation idempotent. |
| `GET /api/v1/reminders/{reminderId}` | UUID | `200` reminder | Caller-owned only. |
| `PATCH /api/v1/reminders/{reminderId}` | `{scheduledAt?,enabled?}` | `200` reminder | Only user-editable preferences; ownership enforced. |
| `DELETE /api/v1/reminders/{reminderId}` | UUID | `204` | Removes/cancels user's reminder only; delivery/audit history retention policy applies. |
| `GET /api/v1/notifications` | `unread`, `channel`, `archived` (default `false`), pagination | `200` page | In-app/email delivery state visible only to recipient. |
| `GET /api/v1/notifications/{notificationId}` | UUID | `200` notification | Caller-owned recipient only. |
| `PATCH /api/v1/notifications/{notificationId}/read` | Empty | `200` notification | Sets `readAt`; idempotent. |
| `POST /api/v1/notifications/{notificationId}/archive` | Empty | `200` notification | Sets `archivedAt` once for the caller-owned notification. |
| `POST /api/v1/notifications/read-all` | Empty | `204` | Marks caller's matching in-app notifications read. |
| `GET /api/v1/notification-preferences` | — | `200` preference object | Includes configured in-app/email choices only. |
| `PATCH /api/v1/notification-preferences` | Partial channel/type preferences | `200` preferences | Email only if configured; supported fields and keys are defined below. |

Reminder DTO: `id,sourceType,sourceId,scheduledAt,status,channel,createdAt,updatedAt`; create fields `sourceType,sourceId,scheduledAt,channel?`, PATCH fields `scheduledAt?,enabled?`. `sourceType` is one of `bill|subscription|insurance_policy|loan_installment|warranty|maintenance|budget`. Notification DTO: `id,reminderId|null,channel,status,readAt,archivedAt,createdAt`. Notification preferences DTO is `{channels:{inApp:boolean,email:boolean},byReminderType:{bill:{inApp:boolean,email:boolean},subscription:{inApp:boolean,email:boolean},insurancePremium:{inApp:boolean,email:boolean},loanInstallment:{inApp:boolean,email:boolean},warranty:{inApp:boolean,email:boolean},maintenance:{inApp:boolean,email:boolean},budget:{inApp:boolean,email:boolean}}}`. These seven `byReminderType` keys are the complete supported MVP preference keys; no arbitrary keys are accepted. All channel fields are required on GET; PATCH accepts any subset of channel flags and/or type entries; omitted values remain unchanged. `DELETE /reminders/{id}` cancels the reminder, retaining delivery/audit history; it does not delete notifications.

Channels in MVP are in-app and email when configured. Notification generation/delivery states are persisted; delivery may be asynchronous. Do not promise email delivery success synchronously.

Document search dates include the full start and end dates in the account time zone. The filename filter matches literal text without regard to case.

## 19. Dashboard and Analytics APIs

All calculations are server-side, bounded by date filters, scoped by owner, and currency-aware. No endpoint combines currencies into a single monetary total without an explicitly supported conversion policy. Expense totals include `completed` only by default, exclude `pending`, `cancelled`, and `refunded`; linked payment rows never increase expense totals. Analytics DTOs return `{currency,from,to,amount,...}` records with decimal strings; grouped endpoints return arrays by period/category/currency.

| Method/path | Query | Success and rules |
|---|---|---|
| `GET /api/v1/dashboard/summary` | `from`, `to`, optional `currency` | `200` `{from,to,totals:[{currency,completedExpenseAmount,incomeAmount,paymentAmount}],upcomingObligationCount,overdueObligationCount,activeSubscriptionCount,activeLoanCount}`; dates required. |
| `GET /api/v1/dashboard/upcoming-obligations` | `days` (default 30 per PRD), optional `asOf` date | `{asOf,days,items:[obligation DTO],outstandingByCurrency:[OutstandingBalance]}`; overdue items included. |
| `GET /api/v1/dashboard/recent-transactions` | `limit` 1–100, default 20 | `{items:[{type,id,date,amount,currency,description,status}]}` with type `expense|income|payment`; payment activity does not become expense activity. |
| `GET /api/v1/analytics/expenses` | `from`, `to`, `currency?`, `categoryId?` | `{from,to,totals:[{currency,amount,count}],series:[{date,categoryId,amount,count}]}`; completed only, grouped by currency where not filtered. |
| `GET /api/v1/analytics/income` | `from`, `to`, `currency?` | `{from,to,totals:[{currency,amount,count}],series:[{date,amount,count}]}`. |
| `GET /api/v1/analytics/category-breakdown` | `from`, `to`, `currency?` | `{from,to,items:[{categoryId,categoryName,currency,amount,count}]}`; no FX conversion. |
| `GET /api/v1/analytics/monthly-trends` | `from`, `to`, `metrics?` enum list `expenses,income,payments` | `{from,to,items:[{month,currency,expenseAmount,incomeAmount,paymentAmount}]}`. |
| `GET /api/v1/analytics/budget-performance` | `from`, `to`, `budgetId?` | `{from,to,budgets:[{budgetId,currency,budgetAmount,spentAmount,remainingAmount,utilizationPercent}]}`; expenses only per expense policy. |
| `GET /api/v1/analytics/savings-summary` | `from`, `to`, `currency?` | `{currency,from,to,incomeAmount,expenseAmount,savingsAmount}` per currency; MVP savings is recorded income minus completed expenses, grouped by currency, with no cross-currency conversion. |

`OutstandingBalance` contains `currency`, `outstandingAmount` and `overdueAmount` (decimal strings), and integer `obligationCount`, `overdueCount`, and `upcomingCount`. The total and total count are a snapshot of all current positive, open obligations, including dates beyond the selected horizon. Overdue dates precede `asOf`. Upcoming counts and the upcoming items cover `asOf` through `asOf + days`, inclusive. `asOf` classifies due dates and does not reconstruct historical balances. Paid, cancelled, and archived obligations are excluded. The calculation deducts payments linked to each obligation and groups the results by currency.

## 20. AI Assistant APIs

The browser communicates only with Spring Boot. Spring Boot authenticates internal calls to the private FastAPI AI service, passes resolved user scope, validates sources/results, and persists conversation history. AI cannot directly mutate authoritative financial records.

| Method/path | Request/query | Success | Rules |
|---|---|---|---|
| `GET /api/v1/ai/conversations` | pagination, optional `archived` | `200` list | Caller-owned conversations. |
| `POST /api/v1/ai/conversations` | `{ "title":"Spending question" }` optional title | `201` conversation | Created under principal scope. |
| `GET /api/v1/ai/conversations/{conversationId}` | UUID | `200` conversation with messages summary | Caller-owned only. |
| `POST /api/v1/ai/conversations/{conversationId}/messages` | `{ "content":"How much did I spend this month?" }` | `200` completed answer or `202` processing handle if asynchronous | Store user message; response includes assistant message, state, citations. Rate/usage limits configurable. |
| `GET /api/v1/ai/conversations/{conversationId}/messages` | pagination | `200` ordered messages | Caller-owned only. |
| `POST /api/v1/ai/conversations/{conversationId}/archive` | Empty | `200` conversation | Soft archive; history retained. |

Example response:

```json
{
  "data": {
    "id": "33333333-3333-4333-8333-333333333333",
    "status": "completed",
    "answer": "Your recorded expenses total ...",
    "citations": [{"type":"expense","id":"44444444-4444-4444-8444-444444444444","label":"Groceries, 2026-11-26"}]
  },
  "meta": {"requestId":"req_123"}
}
```

New document citations include the confirmed extraction ID (`extractionId`), its zero-based Unicode character offset (`startOffset`), and the quoted text (`excerpt`). Reopening a conversation returns the original passage. Legacy citations remain readable without a recorded passage. Archiving a document excludes it from new answers.

Conversation detail includes `messageSummary.messageCount` and `messageSummary.lastMessageAt` (null for an empty conversation). Archived conversations retain their messages and citations and reject new messages.

Citation references are rechecked for caller ownership before response. Insufficient evidence is stated; generated suggestions never create or change records without explicit user action through normal APIs. Streaming strategy, retention, model/provider, and configurable usage limits remain unresolved.

## 21. Health and System APIs

Spring Boot Actuator operational endpoints: `/actuator/health/liveness` and `/actuator/health/readiness` (outside `/api/v1`, as defined in SYSTEM_DESIGN). They are for orchestrators/authorized operations, not general user APIs. Public exposure, if any, is limited to non-sensitive liveness. Readiness and component details require internal network/authentication. Never expose environment variables, credentials, database URLs, or infrastructure topology. No FastAPI health endpoint is public.

## 22. Standard Response Formats

Authentication/user DTO fields: registration request `{email:string,password:string,displayName:string}`; login `{email:string,password:string}`; token response `{accessToken:string,tokenType:"Bearer",expiresAt:UTC timestamp,user:{id,email,displayName,timezone,status}}` and refresh cookie only (no refresh token in JSON). Refresh returns the same token response minus credentials. Forgot-password request `{email}` always returns generic accepted. Reset request `{token,newPassword}`. Session DTO `{id,createdAt,lastUsedAt,expiresAt,current,revokedAt|null}`. Profile PATCH accepts only `{displayName?}`. General preferences DTO is `{timezone:string}`; only `PATCH /api/v1/users/me/preferences` accepts optional `timezone`. Read and update notification settings exclusively through `/api/v1/notification-preferences` (section 18). Email is not writable through profile PATCH.

### Standard error codes

| HTTP | Code | Meaning |
|---|---|---|
| 400 | `MALFORMED_REQUEST` | Invalid JSON, path/query syntax, unknown field, or unsupported sort/filter. |
| 401 | `UNAUTHENTICATED` | Missing, invalid, expired, revoked credential or invalid login; login response is generic. |
| 403 | `FORBIDDEN` | Authenticated but disallowed operation or failed CSRF check. |
| 404 | `NOT_FOUND` | Missing or caller-inaccessible resource. |
| 409 | `CONFLICT` | State/uniqueness conflict; use specific codes such as `IDEMPOTENCY_CONFLICT`, `CATEGORY_IN_USE`, `PAYMENT_EXCEEDS_OUTSTANDING`, `OBLIGATION_HAS_PAYMENTS`. |
| 409 | `PAYMENT_EXCEEDS_OUTSTANDING` | A payment exceeds the remaining balance, or an expense or maintenance update reduces the amount or cost below the sum of linked payments. |
| 409 | `PAYMENT_TARGET_UPDATE_CONFLICT` | With linked payments present, an update would change the target currency, clear maintenance cost, or make the expense status incompatible with those payments. |
| 422 | `VALIDATION_ERROR` | Valid JSON but field/domain constraints fail; details identify field and message. |
| 422 | `PAYMENT_TARGET_NOT_PAYABLE` | Maintenance payment rejected when the target record has a null `cost` or `currency`. |
| 429 | `RATE_LIMITED` | Request limit exceeded; `Retry-After` supplied when available. |
| 500 | `INTERNAL_ERROR` | Unexpected server failure; no internals in response. |
| 503 | `SERVICE_UNAVAILABLE` | Temporary dependency/service unavailability. |

Authentication example (`401`):

```json
{"error":{"code":"UNAUTHENTICATED","message":"Authentication is required","details":[],"requestId":"req_123"}}
```

Authorization example (`403`):

```json
{"error":{"code":"FORBIDDEN","message":"Operation is not permitted","details":[],"requestId":"req_123"}}
```

Validation example (`422`):

```json
{"error":{"code":"VALIDATION_ERROR","message":"Request validation failed","details":[{"field":"amount","message":"Must be a positive decimal string"}],"requestId":"req_123"}}
```

Conflict example (`409`):

```json
{"error":{"code":"IDEMPOTENCY_CONFLICT","message":"Idempotency key was already used with a different request","details":[],"requestId":"req_123"}}
```

Rate-limit example (`429`, with `Retry-After: 30`):

```json
{"error":{"code":"RATE_LIMITED","message":"Too many requests","details":[],"requestId":"req_123"}}
```

Single-resource success:

```json
{
  "data": {"id":"uuid","amount":"1250.50","currency":"INR"},
  "meta": {"requestId":"req_123"}
}
```

Paginated success:

```json
{
  "data": [],
  "pagination": {"page":0,"size":20,"totalElements":100,"totalPages":5},
  "meta": {"requestId":"req_123"}
}
```

Error:

```json
{
  "error": {
    "code":"VALIDATION_ERROR",
    "message":"Request validation failed",
    "details":[{"field":"amount","message":"Must be positive"}],
    "requestId":"req_123"
  }
}
```

Validation errors may include multiple field details. Do not include rejected secrets or sensitive submitted values in messages. Error `details` may be empty for non-validation failures.

## 23. HTTP Status Codes

- `200 OK`: successful read/update/action with a representation.
- `201 Created`: resource created; include `Location`.
- `202 Accepted`: asynchronous work accepted (document processing, AI job).
- `204 No Content`: successful delete/revoke/read action with no representation.
- `400 Bad Request`: malformed JSON, invalid query/path format, or invalid request structure.
- `401 Unauthorized`: missing/invalid/expired authentication.
- `403 Forbidden`: authenticated but disallowed action, CSRF failure, or policy denial.
- `404 Not Found`: absent or out-of-scope resource.
- `409 Conflict`: uniqueness/state/idempotency conflict.
- `422 Unprocessable Entity`: structurally valid request failing domain validation.
- `429 Too Many Requests`: rate limit; include `Retry-After` where known.
- `500 Internal Server Error`: unexpected failure with request ID only.
- `503 Service Unavailable`: temporary dependent-service unavailability.

## 24. Security and Authorization Rules

- Spring Security validates short-lived signed access JWTs and account status before protected operations.
- Refresh token rotation/revocation is persisted in `auth_sessions`; tokens are hashed at rest. Password reset tokens are hashed, one-use, and expiring. Logout and password reset revoke appropriate sessions.
- Authenticated identity is derived from the security principal; never trust client-provided owner IDs. Every repository access applies owner and, when introduced, authorized household scope. Foreign IDs do not reveal resource existence.
- Validate input with Bean Validation and domain checks; database constraints remain authoritative. Use transactional service operations for payments plus obligation updates and other state transitions.
- Apply rate limits to authentication, AI, uploads, and mutations. Configure CORS for approved frontend origins. Protect cookie-based refresh operations against CSRF.
- Internal Spring Boot-to-FastAPI calls use a strong service credential or signed short-lived service token with audience/expiry. AI retrieval always has owner/household scope. FastAPI is not a browser-facing API.
- Presigned upload/download URLs are short-lived and object keys are ownership-checked. Validate MIME and file content server-side; client-declared MIME is not trusted. Storage remains private.
- Payment create requires idempotency. Recurring obligation and reminder generation are also idempotent.
- Do not store or accept banking credentials or card CVC/security codes. Avoid logging passwords, bearer/refresh/reset tokens, document contents, and provider secrets.

## 25. Unresolved API Decisions

1. Refresh-cookie deployment attributes, JWT signing/key rotation, access-token lifetime, CSRF token transport, password policy, email verification, and reset delivery/token lifetime.
2. Detailed upload size limit, presigned URL lifetime, duplicate-upload response behavior, and document retention/deletion policy. Allowed source types remain PDF, JPEG, and PNG per PRD.
3. Currency allowlist/rounding policy; future FX conversion is out of scope until explicitly supported. API groups currencies and does not silently convert.
4. Recurrence grammar/timezone edge cases and whether schedule edits revise already-generated pending obligations.
5. Loan amortization schedule calculation and payment-frequency vocabulary; obligation generation policy for each source.
6. Email provider and delivery contract. Reminder source types and preference keys are defined for MVP in section 18.
7. AI sync/async/streaming mode, retention, provider/model, usage limits, and final citation schema.
8. Household API and membership/role permissions remain future scope and are not part of MVP.
9. Refund/reversal workflow and payment correction behavior; current contract preserves records and does not define a reversal endpoint. A defined payment correction or reversal workflow is required before allowing currency changes or expense status changes that would otherwise invalidate existing payment associations.
10. An unpaid pending expense can become completed or cancelled. Additional status changes depend on the refund and reversal workflow above.

## Validation and source alignment

- Endpoint groups cover all PRD MVP domains and requested paths: authentication, user/profile, categories, expenses, income, budgets, payment methods, bills, subscriptions, assets, warranties/maintenance, insurance, loans/installments, obligations, payments, documents, reminders/notifications, dashboard/analytics, AI, and health.
- Income categorization is deferred because the database has no income-category relationship; income DTOs expose no category field.
- One payment has exactly one target. Multiple partial payment rows may target the same expense, while expense analytics count the expense amount once and never add its payment rows.
- Archive-aware collection endpoints share one archived filter; archived resources remain owner-readable by ID and cannot generate future obligations or reminders.
- Insurance coverage/premium schedule, installment status and amounts, and notification preference fields/keys now have explicit MVP DTOs; unsupported insurance attributes are excluded.
- Expense required and optional fields/statuses match PRD FR-EXP-002–005. Expense creation does not create payment records.
- Loans follow `Loan → Loan Installment → Obligation → Payment`; there is no direct installment-payment association. Payments update obligation state transactionally.
- Database ownership rules, UUID IDs, UTC timestamps, amount strings backed by PostgreSQL NUMERIC/Java BigDecimal, archive semantics, document metadata/private storage, and unresolved vector dimension are respected.
- Spring Boot is the public API; FastAPI remains private as required by SYSTEM_DESIGN.
- Conflict/limitation: the database payment table permits nullable obligation/expense/maintenance references in a shape that can hold more than one target, while this API enforces exactly one target per payment. The stricter API invariant must also be enforced in service/database validation at implementation time. Income categorization is deferred until its database relationship exists. Other unspecified product details are listed above rather than silently assumed.

---

**End of API Specification**
