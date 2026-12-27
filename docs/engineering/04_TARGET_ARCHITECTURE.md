# Target architecture for a Vietnamese garment desk

Keep a modular FastAPI application. Add a versioned interpretation and order layer between intake and the existing review engine. The model may propose a reading or phrase a question. Only deterministic code may change the order, validate inventory or issue an approval. The first release remains read-only against real commerce systems.

## Data flow and ownership

| Boundary | Contract and failure behavior |
|---|---|
| Intake | Authenticate merchant and staff. Append a message with tenant, channel, external ID, thread, order reference, verified role, timestamp, original text and reply target. Deduplicate on source ID and reject conflicting duplicates. Preserve corrections as events. Quarantine unverifiable PO uploads. |
| Interpretation | Rules or an opt-in structured reader emits versioned proposals with operation, line references, original spans, modality, negation, uncertainty and question references. Distinguish purchase, after-sales, inquiry, conditional, hypothetical and mixed turns. Keep untrusted text separate from instructions. Validate quotations and speaker authority before reduction. |
| Conversation memory | Persist propositions and open questions with IDs, audience, topic, originating turn and resolution evidence. Bind “ừ” only to a clear preceding proposition. Preserve independent new questions. If several orders or revisions fit, ask the merchant to select one. |
| Order reducer | Replay accepted operations from a versioned snapshot. Support set, add, subtract, move, replace, revoke and confirm. Validate units, nonnegative counts, total and source availability atomically. Reject stale bases. Keep the last valid order visible beside unresolved proposals and block approval while material ambiguity remains. |
| Catalog | A requested line contains buyer terms, color, size, unit and quantity. Store candidate IDs, match status and confirmed SKU separately. Use merchant aliases and versioned size/color tables. For an unsupported mix, show alternatives and seek explicit acceptance before replacing lines. |
| Business facts | Typed read-only adapters return value, source, effective time, expiry, currency and scope for inventory, transfer, price, discount, shipping zone, cutoff and return policy. Resolve dates in the merchant timezone. Never assume the next Friday, destination, fee or a delivery guarantee when the required context is absent. |
| Permission and planning | Keep signed restrictions above buyer terms. Require verified revision to relax a PO. Represent an explicit conditional grant as predicates with true, false or unknown results. Both parcel ETAs and incremental fee must be proven for F07. Unknown blocks reliance on the grant. A failed predicate escalates the fallback for review. |
| Inventory | Expand confirmed SKUs into component demand per hub. For every component and hub, total allocated units across all lines must fit free units after QC, reservations and holds. Retain whole-pack rules, source restrictions, transfer timing and outcome-aware clarification. Start with the single-card adapter. Reject multi-line approval until a joint allocator and atomic reservation pass contention tests. |
| Merchant assistant | Answer “Why can’t I promise Friday?” using the current revision, cited message and retrieved cutoff or missing fact. Read-only tools enforce tenant scope. Distinguish questions for dispatch, merchant and customer. Allow correction with an audit reason but never let staff assert buyer consent. |
| Customer drafts | Compose from open questions independently of fulfillment action. Use grounded Vietnamese templates first, optional constrained rewriting later. Compare every amount, date and commitment with the fact set. Fall back to a clarification on mismatch. No auto-send. |
| Simulation | Fork the base revision in memory, apply hypothetical changes and return differences and blockers. Never append an operative change, place a hold or mint an approval. Promotion requires explicit confirmation and fresh validation. |
| Approval | Retain token checks, revision binding and idempotent apply. Bind every line, permission, PO, policy, reader, catalog and expiring fact version. Recheck stock inside the reservation transaction. Require authenticated approval per effect. For external systems use durable pending records, idempotent requests and reconciliation before retrying ambiguous outcomes. |

### Example replay

F01 stores black 5 and white 10 with no resolved SKU. F02 confirms those lines and opens a before-Friday inquiry. F03 moves two units from white to black in one revision, conserving 15. F04 adds an overdue fee question. F05 grants two deliveries and asks for a total. Neither permission nor confirmation supplies a price. If destination is missing, a safe draft is “Em xin lỗi vì để anh chờ. Anh cho em xin quận/huyện nhận hàng để em kiểm tra phí giao hai lần và báo tổng tiền cho anh nhé.” Keep the deadline question visible until resolved.

## State, recovery and cost

Use SQLite for local fixtures. For shared operation introduce durable tenant-scoped tables for messages, proposals, revisions, facts, approvals, reservations, drafts and an audit log. Move to transactional PostgreSQL before concurrent multi-instance writes. Use expected revisions and idempotency keys on edits, a consistent snapshot for views, and case-scoped client request IDs. After timeout, reconcile by operation ID. On conflict reload and offer to reapply the unsent draft. On session expiry prevent cross-account restoration. Encrypt sensitive storage and define retention and deletion before collecting real text.

Version reader caches by tenant, thread digest, schema, prompt and model. Reuse readings for stock changes. Default offline to deterministic parsing with visible abstention. Require explicit consent, redaction and per-tenant spend reservation before live work. Cap tokens, concurrency, daily spend and wall time. Keep unknown charges reserved. Expose unavailable readers and let the operator explicitly choose another. Record pseudonymous revision IDs, error types, cache hits, latency, token cost, unsupported claims and human corrections. Keep raw conversations out of telemetry.

## Frontend decision

Retain index.html and CSS. Split app.js into transport, normalized case state, composer, queue, evidence, line editor and draft views. Preserve safe text rendering, accessibility and the existing browser suite. A typed component framework would help with nested editors and shared asynchronous state but introduces a build pipeline, dependency updates and keyboard/mobile regression risk. Reconsider after measuring recurring synchronization defects and component reuse. Neither option fixes missing server-side order semantics.
