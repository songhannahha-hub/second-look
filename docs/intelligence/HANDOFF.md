# React and TypeScript handoff · local AI API v1

> Round 6A connected React through a separate service. See [the merchant desk](../desk/README.md). The `/ai` API below still works as described.

The prototype remains separate. Treat the server as the only source of order versions, quantities, possible plans, prices, permissions, reservations and approvals. Remove client-side interpretation and planning when connecting it. The API has no send, confirm, reserve, grant, refund or cancellation endpoint. Keep the trusted v1 commands service off the public network.

Use the local OpenAPI document at /openapi.json for request types. [Example JSON](examples.json) captures mock HTTP bodies from an existing version 3 draft. The initial two lines are synthetic setup. No keys or customer records from production are required.

| Method and route | Contract |
|---|---|
| GET /ai/status | mode, model, recorded_examples. Live indicates configured transport only |
| POST /ai/sessions | No body. Returns a secret session, version 0 and mode. Supply X-Session on every remaining route |
| POST /ai/chats | Common fields plus name. Use a unique URL-safe chat ID. Seeded chats 0, 1 and 2 already have pending messages |
| POST /ai/messages | Common fields plus text and optional reply_to_offer index. Simulated buyer intake only. Returns version and pending message indices |
| GET /ai/chats/{chat} | Version, order, messages, draft, open and answered questions, conditions, preferences, current offer index, pending queue and merchant_only_history |
| POST /ai/jobs | Common fields plus action and a private question for ask. Synchronous. Jobs persist results separately and leave the workspace version unchanged |
| DELETE /ai/jobs/{key} | Discard an in-flight job and block later stages. A provider request may already be running |
| POST /ai/review | Common fields plus proposal_key. Only after a human checks the entire provisional interpretation. Applies the exact stored valid draft reading at the matching version. Returns version and order |
| GET /ai/usage | Session calls, input and output tokens, micro-USD held or charged, session limit |

Common fields are key (new opaque ID per intent), chat and expected (integer workspace version, shared across chats). Reuse the exact key and payload only for transport duplicates. On workspace updates fetch current state. For a new conversation at version 0 send these bodies to chats, messages and jobs in order.

```json
[
  {"chat":"c9","key":"c1","expected":0,"name":"Demo"},
  {"chat":"c9","key":"m1","expected":1,"text":"Shop có nhận in logo không?"},
  {"chat":"c9","key":"j1","expected":2,"action":"respond"}
]
```

## Result handling

```ts
type Mode = "live" | "offline" | "model_unavailable" | "budget_exhausted"
          | "mock" | "recorded_example"
type JobResult = {
  key: string
  chat: string
  version: number
  mode: Mode
  interpretation?: {
    valid: boolean
    reason?: string
    spans: {message:number, start:number, end:number}[]
    analysis: Record<string, unknown>
    proposal: Record<string, unknown>
    preview?: Record<string, unknown>
  }
  reply?: {
    language: "en" | "vi"
    en: string
    vi: string
    review_required: true
    sources: Record<string, [string,string]>
    private_checks: string[]
    basis: {order_revision:number|null, shop_revision:number,
            question_messages:number[], provisional:boolean}
  }
  private?: {
    advisory_only:true
    question:string
    answer:{text:string, sources:string[], missing:string[]}
    results:Record<string,unknown>
    route:Record<string,unknown>
  }
}
```

- Use read for a preview, reread to request a fresh interpretation, respond to read and compose together. Later generation reuses the latest same-version reading. Process pending messages oldest first. A valid preview is still a proposal. A hypothetical preview is a simulation. Use Array.from(message.text).slice(start,end).join("") for evidence because JavaScript string offsets count UTF-16 code units. Render untrusted text as plain text.
- Generate with generate, regenerate, shorten, more_concise, friendlier or professional. Translate and explain reuse the current reply, so select its other language or expand sources and basis. Only reply.vi or reply.en belongs in the customer composer after explicit selection. Preserve unsent edits by session and chat. Copying is never evidence of sending.
- Use ask with question for private help. Keep the entire private object, merchant_only_history, evidence, unknowns and checks off customer surfaces. Show results.trial separately from the operational order. Its optional draft_vi is an unsent suggestion. Prior trials may be displayed with their version but stale trials cannot be reused. Serialize private turns and wait for completion before submitting follow-ups.
- For each chat track the latest requested job key, version and editing state. Ignore superseded responses even at the same version. Show pending, cancel and retry controls. A new message invalidates the old version. Avoid replaying a cached response over fresh edits. Recordings, if added later, must use recorded_example. No recordings are served today. Mock output is test-only.
- HTTP 401 means unknown session. HTTP 422 means request validation failed. HTTP 409 includes blocked, stale, stale_trial, running, key_reused, cancelled, invalid_output, invalid_reference, invalid_evidence, unsupported_claim, review_required and context_limit. Refresh stale data, correct the input or escalate for human review. HTTP 429 means budget_exhausted. HTTP 503 covers offline, timeout and model_unavailable. Never display simulated success. A failed two-stage job may incur the first call's cost. A new attempt needs a new key.
- The application has no trusted channel adapter yet. Pending authority decisions and unread content need a separate authenticated operator workflow. In a future rollout connect real identities, inbox delivery receipts, escalation and evidence review through the backend. Do not expose generic engine commands in React.
