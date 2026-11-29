# Instagram Auto Reply

**English** | [Português](README.pt-BR.md)
> Replies privately to comments containing a keyword, without manual handling.

**What this project demonstrates**
- TypeScript and integration with a signature-protected webhook.
- Idempotent sending and an optional public reply.
- Privacy by design and 90-day retention.

The implementation is ready; production activation is awaiting Meta business verification.

## Demo

```text
{"event":"private_reply_sent","comment_id":"comment-fictional"}
{"event":"cleanup","deleted":1}
```

## How it works

```mermaid
sequenceDiagram
    participant C as Person
    participant I as Instagram
    participant W as Webhook
    participant V as Signature verification
    participant K as Keyword
    C->>I: Comments on a post
    I->>W: Sends event
    W->>V: Checks HMAC
    V->>K: Validates comment
    K->>I: Requests private DM
    I->>C: Delivers DM
```

- The webhook verifies the signature before parsing the event.
- A whole-word keyword match, ignoring accents and case, triggers the reply.
- The comment ID is reserved before sending; duplicates do not trigger another DM.
- A daily routine removes records older than 90 days and refreshes the token.

## Design decisions

- D1 stores only the comment ID, IGSID and date, without comment text or username.
- Failures are logged and acknowledged with HTTP 200; there is no retry, including after network failures, to avoid duplicates. The reservation also remains if sending fails.
- Token refresh keeps the token current in KV; the initial token is a secret and does not appear in logs.

<details>
<summary>Technical details: stack, setup and tests</summary>

Node 20+, pnpm, TypeScript, Vitest, Cloudflare Workers, D1 and KV.

1. Run `pnpm install --frozen-lockfile`, `pnpm typecheck` and `pnpm test`.
2. Create a D1 database and a KV namespace, fill in their IDs in `wrangler.jsonc` and apply `schema.sql` to D1.
3. Set `APP_SECRET`, `VERIFY_TOKEN` and `IG_TOKEN` as secrets. Set `KEYWORDS` (comma-separated), `DM_TEXT` and `PUBLIC_REPLY` (empty to disable) in the Worker environment. `.dev.vars.example` shows the names with fictitious values.
4. Register `/webhook` with Meta and enable comment events and the required permissions. The account must meet the platform requirements.

The cron refreshes the long-lived token and saves it in KV. Protect access to the namespace; when manually replacing the initial token, also remove the `instagram_token` key from KV to use the new secret. Tests run offline.
</details>
