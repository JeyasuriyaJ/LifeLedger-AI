# LifeLedger AI — Product Requirements Document

**Document Status:** Draft — Initial Development Baseline  
**Version:** 1.1  
**Product:** LifeLedger AI  
**Scope:** MVP and Future Roadmap

---

## 1. Product Overview

LifeLedger AI is a centralized personal life and financial intelligence platform that allows individuals to manage, organize, monitor, and understand their financial activities and important personal records from one application.

The platform combines financial record management, recurring commitment tracking, document management, financial analytics, and an AI-powered assistant.

Users can manage expenses, income, budgets, household bills, subscriptions, assets, warranties, insurance policies, loans, EMIs, payments, and important documents.

An AI assistant helps users understand their financial information by answering natural-language questions using their own stored records and documents.

### Product Vision

Become a trusted personal life-ledger that helps individuals understand their financial position, manage upcoming commitments, and preserve important financial information.

### MVP Account Model

The MVP supports individual user accounts.

The architecture must reserve the possibility of future household sharing, but multi-user household collaboration is excluded from the MVP.

---

## 2. Problem Statement

Personal financial information is distributed across banking applications, merchants, insurers, lenders, emails, physical documents, and spreadsheets.

Users commonly face the following problems:

- Forgetting upcoming bills and renewals.
- Losing track of subscriptions and recurring payments.
- Having difficulty understanding monthly expenses.
- Losing warranties, insurance policies, receipts, and loan statements.
- Confusing expected payments with payments already completed.
- Maintaining financial records across multiple applications.
- Having no unified view of financial commitments.
- Spending time manually searching through financial documents.
- Being unable to quickly answer questions about their own financial records.

LifeLedger AI addresses these problems by providing one centralized, searchable, auditable platform.

---

## 3. Target Users

### 3.1 The Busy Earner

An individual managing income, expenses, subscriptions, and EMIs who wants a consolidated financial overview.

### 3.2 The Household Organizer

An individual maintaining household bills, assets, warranties, and recurring commitments.

### 3.3 The Prepared Planner

An individual who wants to organize insurance policies, warranties, receipts, and important financial documents.

### 3.4 The Budget-Conscious User

An individual who wants to monitor spending, manage budgets, and understand financial trends.

---

## 4. Product Objectives

The MVP must:

1. Provide reliable manual financial record management.
2. Track actual expenses and payments.
3. Manage recurring bills and subscriptions.
4. Track loans and scheduled installments.
5. Manage assets, warranties, insurance, and maintenance.
6. Organize important documents.
7. Surface upcoming and overdue obligations.
8. Provide useful financial analytics.
9. Provide an AI assistant grounded in the user's records.
10. Maintain data privacy, ownership, and auditability.

---

## 5. Functional Requirements

### 5.1 Authentication and Account Management

- FR-AUTH-001: Users can register using email and password.
- FR-AUTH-002: Users can securely log in and log out.
- FR-AUTH-003: Passwords must be hashed using Argon2id or an equivalent secure password-hashing algorithm.
- FR-AUTH-004: Access tokens must be short-lived.
- FR-AUTH-005: Refresh tokens must support rotation and revocation.
- FR-AUTH-006: Users can view and update their profiles.
- FR-AUTH-007: Users can initiate password-reset workflows.
- FR-AUTH-008: Sensitive account operations may require re-authentication.
- FR-AUTH-009: Users can revoke active sessions.

### 5.2 Dashboard and Analytics

- FR-DASH-001: Display total expense metrics for selected periods.
- FR-DASH-002: Display income and payment summaries where applicable.
- FR-DASH-003: Display expense totals by category.
- FR-DASH-004: Display upcoming obligations within a configurable horizon, defaulting to 30 days.
- FR-DASH-005: Display overdue obligations.
- FR-DASH-006: Display recurring commitment summaries.
- FR-DASH-007: Display active loan information and upcoming installments.
- FR-DASH-008: Display recent transactions and documents.
- FR-DASH-009: Provide financial charts and trends.
- FR-DASH-010: Dashboard calculations must be performed by the backend.
- FR-DASH-011: Support date-based filtering.

### 5.3 Expense Management

- FR-EXP-001: Users can create, view, update, and archive expenses.
- FR-EXP-002: Required fields include amount, currency, expense date, category, and status.
- FR-EXP-003: Payment method is optional.
- FR-EXP-004: Optional fields include merchant, description, tags, location, and document references.
- FR-EXP-005: Supported statuses are pending, completed, cancelled, and refunded.
- FR-EXP-006: Users can filter expenses by date, category, payment method, merchant, and status.
- FR-EXP-007: Expenses support pagination and sorting.
- FR-EXP-008: Completed expenses may be associated with actual payment records.
- FR-EXP-009: Financial corrections must preserve audit history.

### 5.4 Income Management

- FR-INC-001: Users can record income entries.
- FR-INC-002: Income records contain amount, currency, date, source, and description.
- FR-INC-003: Users can update and archive income records.
- FR-INC-004: Income records support filtering and date-based summaries.

### 5.5 Categories and Budgets

- FR-CAT-001: The system provides default expense categories.
- FR-CAT-002: Users can create and rename custom categories.
- FR-CAT-003: Users can disable categories.
- FR-BUD-001: Users can create monthly budgets.
- FR-BUD-002: Budgets may be category-specific or whole-month budgets.
- FR-BUD-003: Display actual spending and remaining budget.
- FR-BUD-004: Identify overspending.
- FR-BUD-005: Provide budget utilization charts.

### 5.6 Household Bills

- FR-BILL-001: Users can create, update, and archive bills.
- FR-BILL-002: Bills store provider, account label, amount, currency, due date, and recurrence information.
- FR-BILL-003: Bills may be recurring or one-time.
- FR-BILL-004: A bill represents a financial service or merchant relationship.
- FR-BILL-005: An obligation represents an expected payment instance.
- FR-BILL-006: Recording a payment must update the associated obligation consistently.

### 5.7 Subscription Management

- FR-SUB-001: Users can manage subscriptions.
- FR-SUB-002: Subscription information includes provider, plan, billing cycle, currency, next renewal date, and status.
- FR-SUB-003: Subscription prices must preserve historical effective periods.
- FR-SUB-004: Each expected renewal generates at most one obligation.
- FR-SUB-005: A subscription may have multiple historical payments.
- FR-SUB-006: Cancelled subscriptions must not generate future obligations.
- FR-SUB-007: Support active, trial, paused, and cancelled states.

### 5.8 Asset Management

- FR-AST-001: Users can register personal and household assets.
- FR-AST-002: Asset information includes name, category, purchase date, purchase amount, identifier, and location.
- FR-AST-003: Assets may be associated with multiple warranties and maintenance records.
- FR-AST-004: Asset details must display associated documents and warranties.
- FR-AST-005: Asset purchase values are informational and do not automatically create accounting or depreciation entries.

### 5.9 Warranty and Maintenance Management

- FR-WAR-001: Users can store warranty provider, coverage, start date, and end date.
- FR-WAR-002: Users can associate documents with warranties.
- FR-WAR-003: The system can generate reminders before warranty expiry.
- FR-WAR-004: Users can maintain scheduled and completed maintenance records.
- FR-WAR-005: Maintenance records may include cost, provider, notes, and documents.
- FR-WAR-006: Completed maintenance may be associated with an actual payment.

### 5.10 Insurance Management

- FR-INS-001: Users can manage insurance policies.
- FR-INS-002: Policy information includes insurer, policy number, category, coverage, insured parties, and dates.
- FR-INS-003: Policies support recurring premium schedules.
- FR-INS-004: Premium schedules generate expected obligations.
- FR-INS-005: Recording premium payments must preserve the original obligation history.
- FR-INS-006: Users can associate insurance documents with policies.

### 5.11 Loan and EMI Management

- FR-LOAN-001: Users can register loans.
- FR-LOAN-002: Loan information includes lender, principal, currency, interest rate, start date, end date, and payment frequency.
- FR-LOAN-003: Users can maintain scheduled installments.
- FR-LOAN-004: Each loan may have multiple installments.
- FR-LOAN-005: An installment may be associated with an actual payment.
- FR-LOAN-006: Expected installments and actual payments must remain separate records.
- FR-LOAN-007: Display upcoming, paid, and overdue installments.
- FR-LOAN-008: Preserve repayment history.

### 5.12 Document Management

- FR-DOC-001: Users can upload PDF, JPEG, and PNG documents.
- FR-DOC-002: Source files must be stored in private object storage.
- FR-DOC-003: PostgreSQL stores document metadata rather than the original file bytes.
- FR-DOC-004: Uploaded documents may be processed asynchronously using OCR.
- FR-DOC-005: The system stores extraction status, structured results, confidence, and processing errors.
- FR-DOC-006: Users can review, confirm, or reject extracted information.
- FR-DOC-007: Documents can be associated with multiple supported entities.
- FR-DOC-008: Duplicate uploads are detected using a content hash.
- FR-DOC-009: Users can search, filter, and organize documents.

### 5.13 AI Financial Assistant

- FR-AI-001: Users can create conversations.
- FR-AI-002: Users can ask financial questions using natural language.
- FR-AI-003: Answers must use the user's own authorized financial records and documents.
- FR-AI-004: Responses must provide source references where supporting records exist.
- FR-AI-005: Cross-user data retrieval is prohibited.
- FR-AI-006: Conversation history must be retained and accessible to the user.
- FR-AI-007: The assistant must communicate uncertainty when information is insufficient.
- FR-AI-008: AI-generated suggestions must not silently modify financial records.
- FR-AI-009: Any AI-proposed financial record creation or modification requires explicit user confirmation.

### 5.14 Notifications and Reminders

- FR-NOT-001: Support reminders for bills, subscriptions, insurance premiums, loan installments, warranties, maintenance, and budgets.
- FR-NOT-002: Users can configure reminder preferences.
- FR-NOT-003: MVP notification channels include in-app notifications and email when configured.
- FR-NOT-004: Reminder generation must be idempotent.
- FR-NOT-005: Notification delivery state must be recorded.
- FR-NOT-006: Users can mark notifications as read and archive them.

### 5.15 Payments and Obligations

- FR-PAY-001: Users can record actual payments.
- FR-PAY-002: Payments contain amount, currency, payment date, and optional payment method.
- FR-PAY-003: Payments may be associated with obligations.
- FR-PAY-004: Payment creation must support idempotency.
- FR-PAY-005: Payment creation and obligation status updates must be transactionally consistent.
- FR-OBL-001: The system maintains expected financial obligations.
- FR-OBL-002: Obligations support upcoming, overdue, partially paid, paid, and cancelled states.
- FR-OBL-003: Duplicate recurring obligations must be prevented.
- FR-OBL-004: Paid obligations remain available in historical records.

---

## 6. Non-Functional Requirements

### Security

- TLS for data in transit.
- Encryption at rest through infrastructure controls.
- Secure password hashing.
- Least-privilege database credentials.
- Environment-based secret management.
- Server-side authorization.
- Input validation.
- Rate limiting.
- Private document storage.

### Privacy

- All user-owned resources must have explicit ownership.
- AI retrieval must respect ownership scope.
- Documents are private by default.
- No banking credentials or card security codes may be stored.

### Performance

- Target standard list/detail API latency: below 500 ms at the 95th percentile, excluding AI and OCR processing.
- Document processing must be asynchronous.
- Analytics must use bounded date ranges and server-side aggregation.

### Availability and Recovery

- Target 99.9% monthly availability for core CRUD and authenticated reads, excluding planned maintenance.
- Target recovery point objective: 24 hours.
- Target recovery time objective: 4 hours.
- Automated backups and tested restoration procedures are required.

### Auditability

- High-risk financial operations must produce audit records.
- Financial history must not be silently destroyed or overwritten.
- Important state transitions must be traceable.

### Observability

- Structured application logs.
- Request identifiers.
- Job identifiers.
- Error monitoring.
- Performance metrics.
- Dependency monitoring.

---

## 7. MVP Scope

### Included in MVP

1. Email/password authentication.
2. User profiles and preferences.
3. Expense management.
4. Income management.
5. Categories and budgets.
6. Payment methods.
7. Household bills.
8. Subscription management.
9. Asset management.
10. Warranties and maintenance.
11. Insurance policies.
12. Loans and EMI schedules.
13. Actual payments and expected obligations.
14. Document upload and OCR extraction review.
15. AI financial assistant with owner-scoped retrieval.
16. Notifications and reminders.
17. Financial analytics.
18. Audit logging and soft archiving.

### Excluded from MVP

- Bank account linking.
- Automatic bank transactions.
- Investment portfolio management.
- Tax filing and tax advice.
- Insurance claim processing.
- Real-time payment execution.
- Multi-user household collaboration.
- Native Android and iOS applications.
- Full multi-currency conversion.
- Financial product recommendations or guaranteed investment outcomes.

---

## 8. Future Roadmap

Potential future enhancements:

- Household creation and invitations.
- Shared financial records.
- Bank and card integrations.
- Transaction auto-categorization.
- Merchant matching.
- Mobile applications.
- Push notifications.
- Multi-currency conversion.
- Net-worth tracking.
- Investment tracking.
- Smart recurring transaction detection.
- Advanced document redaction.
- User-confirmed automated actions.

These are future enhancements, not MVP commitments.

---

## 9. User Stories and Acceptance Criteria

### US-001: Registration and Login

As a new user, I want to register and authenticate securely.

Acceptance:
- Valid registration creates a user account.
- Duplicate email registration is rejected.
- Login issues a short-lived access token.
- Refresh sessions can be revoked.

### US-002: Add an Expense

As a user, I want to record an expense.

Acceptance:
- Amount must be a valid positive decimal.
- Currency must be valid.
- Category must exist and belong to the user or be an approved system category.
- Expense date must be valid.
- The expense appears in the correct period's dashboard totals.

### US-003: Upload a Document

As a user, I want to upload a financial document.

Acceptance:
- Only allowed file types are accepted.
- Document metadata is stored.
- Source bytes are stored privately.
- Processing status is visible.
- The original document is preserved.

### US-004: Review Extracted Information

As a user, I want to review AI-extracted document fields.

Acceptance:
- Extraction results are displayed for review.
- Unconfirmed extracted information does not silently become authoritative financial data.
- Confirmation preserves extraction provenance.

### US-005: View Upcoming Obligations

As a user, I want to see upcoming and overdue payments.

Acceptance:
- Obligations are sorted by due date.
- Cancelled obligations are excluded from outstanding totals.
- Paid obligations remain in historical records.

### US-006: Record a Payment

As a user, I want to record a payment.

Acceptance:
- Amount, currency, and date are validated.
- Duplicate requests do not create duplicate payments.
- Associated obligation status is updated consistently.
- Payment history is preserved.

### US-007: Ask the AI Assistant

As a user, I want to ask questions about my financial information.

Acceptance:
- Retrieved records belong to the authenticated user.
- Answers cite supporting records when available.
- Insufficient evidence is communicated clearly.
- Questions do not modify financial records.

### US-008: Manage Subscriptions

As a user, I want to track recurring subscriptions.

Acceptance:
- Subscription status is maintained.
- Historical prices are preserved.
- At most one obligation is generated per renewal instance.

### US-009: Track a Loan

As a user, I want to monitor loan installments.

Acceptance:
- Loan and installment information are stored separately.
- Actual payments remain separate records.
- Upcoming and overdue installments are displayed correctly.

### US-010: Manage Notifications

As a user, I want to control my reminders.

Acceptance:
- User preferences are respected.
- Duplicate reminder delivery is prevented.
- Delivery state is recorded.

---

## 10. Product Constraints and Assumptions

### Constraints

- MVP does not integrate with financial institutions.
- OCR and LLM extraction require user review.
- Email notifications depend on an external provider.
- AI responses are informational assistance, not professional accounting, legal, or financial advice.
- The Java Spring Boot backend is a modular monolith.

### Assumptions

- One authenticated user owns their MVP records.
- Household sharing is future scope.
- Dates are displayed using the user's timezone.
- Database timestamps use UTC.
- Currency is represented using ISO 4217 codes.
- No live foreign-exchange conversion is included in MVP.
- Documents are private by default.

### Unresolved Product Decisions

1. Source-document retention and deletion policy.
2. Maximum document size and MIME allowlist.
3. LLM provider and fallback policy.
4. Email delivery provider.
5. Document-specific extraction confidence thresholds.

These decisions must be resolved before the dependent features are implemented.

---

## 11. Success Metrics

The following are proposed MVP targets, not measured results:

- 70% of MVP users create at least five structured records in their first seven days.
- 60% of uploaded documents reach processed or needs-review status successfully.
- 80% of suggested extracted fields are accepted or corrected in a validation sample.
- 95% of generated obligations are unique and correctly dated in automated tests.
- 99% idempotent payment creation behavior under duplicate requests.
- Less than 1% unexpected API 5xx responses under normal operating conditions.
- 95% of AI answers are traceable to authorized sources or explicitly indicate insufficient information.

---

## 12. Definition of Done

A feature is complete only when:

1. Its documented requirements are implemented.
2. Input validation is implemented.
3. Authorization and ownership checks are implemented.
4. Relevant audit requirements are satisfied.
5. Error and edge cases are handled.
6. Automated tests pass.
7. Documentation is updated.
8. No known critical data-integrity issue remains.

AI-generated financial changes must require explicit user confirmation before persistence.

---

**End of Product Requirements Document**