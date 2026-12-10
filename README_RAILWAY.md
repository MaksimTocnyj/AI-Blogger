# AI-Blogger MAX v27 — deployment and provider configuration

## What this build includes
- Persistent SQLite storage configured for Railway Volume `/data`. Existing local database files are intentionally not bundled in source archives; keep/restore private user data separately.
- Database tables for subscription plans, idempotent payment events, and AI usage logs.
- Four editable starter plans: Free (7-day trial), Day (10 ₽/1 day), Start (299 ₽/30 days), Pro (799 ₽/30 days), Genius (1500 ₽/30 days). Prices are defaults, not a payment checkout; edit them in `subscription_plans` or through a future admin UI.
- Four assistant modes: Math, Normal, Genius, and opt-in Swear mode with explicit user consent; other modes mask common profanity.
- AI gateway for OpenAI-compatible APIs; GigaChat is the fallback when `OPENAI_API_KEY` is not set.
- PBKDF2 password hashing for new passwords and automatic upgrade of legacy SHA-256 hashes after successful login.
- Payment-event uniqueness prevents duplicate payment application. Do not treat free-text donation messages as proof of a subscription purchase.
- TLS certificate verification enabled for outbound HTTP requests.

## Railway setup
1. Create a Railway Volume and mount it at `/data`.
2. Add environment variables from `.env.example` in Railway Variables. Set secrets in Railway only; do not commit them.
3. Enable Railway public networking/HTTPS. Set `MAX_WEBHOOK_SECRET` to a random 32-byte hex secret (for example, generate it locally with `openssl rand -hex 32`). If Railway does not expose `RAILWAY_PUBLIC_DOMAIN`, set `MAX_WEBHOOK_URL` to `https://YOUR-DOMAIN/webhook/max`.
4. Set `OWNER_USERNAME` and a strong `OWNER_PASSWORD` if creating a new owner account. Existing owner accounts in the migrated DB are preserved; change their password before exposing the service publicly.
5. Set `OWNER_MAX_USER_ID` to your numeric MAX user ID so your MAX account receives owner privileges. Configure either `OPENAI_API_KEY` + `OPENAI_MODEL`, or `GIGACHAT_AUTH_KEY`.
6. Deploy using the included `Procfile` (`uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`). The app exposes `/` as a health endpoint and `/webhook/max` for MAX events.

If `RAILWAY_PUBLIC_DOMAIN` or `MAX_WEBHOOK_URL` is configured, the app registers a MAX HTTPS webhook and requires `MAX_WEBHOOK_SECRET`. Without a public domain, it falls back to Long Polling for local development; that fallback cannot receive `bot_admin_permissions_changed`, so automatic channel binding will not work there.

## MAX-first account flow
- The first message from a MAX user creates/loads a persistent account bound to the MAX numeric user ID.
- Users no longer need to send a password in the MAX chat. Legacy `/blogger username password` login remains for compatibility with existing accounts.
- Set `OWNER_MAX_USER_ID` in Railway to promote the owner's MAX account. Do not guess this value; obtain it from a trusted MAX update/log for your own account.
- Chat history is stored in SQLite and the latest turns are sent to the configured AI provider as context.

## AI modes
- **Swear**: optional conversational profanity mode. It is off by default and requires an explicit in-chat consent action; users can revoke consent at any time. Other modes instruct the model not to swear and apply a server-side masking pass.
- **Math**: formulas, calculations, units, step-by-step reasoning.
- **Normal**: concise everyday assistant.
- **Genius**: deeper analysis, assumptions, risks, and an actionable plan.

The app does not train a foundation model or reproduce ChatGPT itself. It routes requests to the configured model API and applies mode-specific instructions. API usage is billed by the model provider; set provider-side spending limits and monitor the `ai_usage` table.

## Channel autopilot and donations
- Autoposting is off by default. A user must bind a MAX channel, grant the bot `read_all_messages` and `write` channel permissions, configure theme/time/timezone, have an active subscription, and explicitly enable `/autopilot`.
- Scheduled slots are persisted in `autopost_runs` and claimed once. To avoid duplicate posts when a network timeout occurs after MAX may already have accepted a post, a claimed slot is not automatically retried; inspect `/autopilot_status` and use a later slot or manual post after an ambiguous failure.
- In Railway webhook mode, `bot_admin_permissions_changed` identifies the admin who granted the bot permissions; the app fetches the channel `owner_id` and binds only that owner (not merely the admin who granted permissions), after confirming the event belongs to this bot and the bot has both `read_all_messages` and `write` permissions. Revoking write pauses the autopilot; removing the bot unbinds the channel.
- A channel URL is not a `chat_id`. The user can either use automatic webhook binding or provide a numeric `chat_id`; manual IDs are checked against MAX's `/chats/{chatId}/members/me` endpoint before saving.
- Each automatic post selects a new angle based on the channel theme and recent published posts. Illustrations are downloaded from the trusted Pollinations host and uploaded through MAX `/uploads` to obtain an attachment token. If upload fails, the app falls back to MAX external-URL attachment support; if MAX rejects the image, it retries as a text-only post.
- `/preview_next` generates the next editorial post and asks for manual approval. `/pillars`, `/avoid`, and `/tone` configure recurring content categories, excluded subjects, and writing voice; these settings feed both post generation and weekly strategy reviews. `/autopilot_status` reports the connection, schedule, post count, last post, and failed slots.
- `/donation` stores a creator's HTTPS support link and adds a call-to-action to their channel posts. This does not itself process or reconcile donations; the external donation provider owns checkout and payout.

## Subscription and payment caveats
The plan catalogue is stored in the database. A real subscription checkout, recurring card billing, refunds, provider webhook signature verification, tax handling, and user-facing admin plan editor are not included yet. The internal payment-application function only grants access for an existing active plan whose configured price exactly matches the verified amount, and rejects duplicate external payment IDs. Donatty polling must not grant subscriptions based solely on a free-text username in the donation message: that would allow a donor to name another account. Use a provider webhook with signed payment metadata and an idempotency key before activating a plan. This is not a recurring card subscription. Legacy donations without a stable external ID are ignored. Never treat a client-provided payment message as proof of payment.

The `/pay` command displays the owner-configured `PAYMENT_URL` when present. It does not activate a plan automatically. Before taking real payments, implement provider webhooks with signature verification and explicit plan selection.

## Local checks
Run `python -m compileall .` from the project directory. A local smoke test should also initialize a temporary SQLite DB, create a MAX-bound user, save/load history, and verify duplicate payment IDs are rejected. SQLite is intended for a single small Railway service; for horizontal scaling or high write volume, migrate to PostgreSQL before increasing replicas.

### Payment link
Set `PAYMENT_URL` to your own HTTPS checkout/payment page if you have one. Leaving it empty disables the payment link. This is only a displayed link: it does not verify payments or automatically activate/renew subscriptions. A signed provider webhook and server-side payment verification are still required.

### Long-term channel objectives
Use `/goal` to set a durable goal (e.g. one million subscribers), `/goal_update` to enter the current verified audience size, and `/goal_status` to inspect progress. Active objectives receive a weekly AI strategy review; its recommendations are saved and included in future post generation. `/goal_pause` pauses both the strategy loop and scheduled publishing; `/goal_resume` resumes the strategy but does not enable publishing automatically. Growth is not guaranteed, and metrics unavailable from MAX must be entered by the owner.

## Integration scope
MAX is the only implemented publishing destination in this build. Legacy service files for YouTube, Instagram, Dzen, Pinterest, LinkedIn, X and OK are placeholders and must not be advertised as working integrations. Analytics returns an explicit unavailable state until a verified source is connected; it does not invent demo subscriber or view counts.

## Observed channel metrics
The `/stat` view and weekly strategy review aggregate only view counts actually returned by MAX in publish responses. Missing view data stays unknown; no demo counts or estimated reach are inserted.

## Audience progress sync
When a numeric follower goal is set and a MAX channel is linked, `/goal_status` and the weekly review request `GET /chats/{chatId}` and use the returned `participants_count` if present. Daily snapshots are stored to calculate change between observations. Manual `/goal_update` remains a fallback when the API is unavailable.

## Creator advertising tools
`/ad_rates` and `/ad_contact` store the creator's rate card and advertiser contact. `/media_kit` refreshes channel title and participant count from MAX when available, then creates a shareable channel sales sheet from the channel theme, observed MAX participant count, observed average post views, publication count, rates and contact. `/adstext` collects a product brief and drafts a clearly marked native integration; it must not invent product claims, pricing, results or testimonials. This is a creator-side media kit, not an automated ad marketplace or payment processor.

## 30-day growth plan
`/smm` generates a 30-day channel growth strategy based on the saved objective, current audience snapshots, available views, content pillars, exclusions, tone, and recent posts. The result is stored as the active strategy and feeds future post generation. Set `/goal` first.


## v27: provider-neutral configuration and backups
- `AI_PROVIDER=auto|openai_compatible|gigachat` selects the text model backend. Keep the provider's API key in environment secrets. OpenAI-compatible endpoints can be switched with `OPENAI_BASE_URL` and `OPENAI_MODEL`; compatible does not mean every vendor implements identical model capabilities.
- `PAYMENT_PROVIDER=auto|none|yookassa` selects the payment adapter. `none` disables checkout. YooKassa remains the only implemented online payment adapter in this build; other payment providers require their own adapter and webhook verification.
- `POST /admin/backup` creates a consistent SQLite backup using SQLite's online backup API. Protect it with a long random `ADMIN_API_TOKEN` and send `Authorization: Bearer <token>`. Never expose this token in MAX messages or browser JavaScript.
- Optional S3-compatible remote backup can be configured with `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, and `R2_ENDPOINT`. Cloudflare R2 is one compatible option. If remote upload fails, the verified local backup is retained and the endpoint reports that remote upload did not complete.
- The live application database in this version is still SQLite at `DATABASE_PATH` (normally `/data/users.db` on a Railway Volume). R2 is for backup objects, not a live SQL database. Cloudflare D1 is NOT wired into this Python application yet; moving the live database to D1 requires a deliberate storage-layer migration and deployment rewrite, not just changing an API key.
- Cloudflare Workers is not a drop-in host for this existing FastAPI/SQLite process. This release does not claim that Railway can be removed or that the whole service runs free indefinitely. Always preserve `/data/users.db` and verify a backup before changing hosting providers.

### v27 environment additions
See `.env.example` for `AI_PROVIDER`, `PAYMENT_PROVIDER`, `ADMIN_API_TOKEN`, and optional R2 backup credentials. Leave `PAYMENT_PROVIDER=none` when no checkout provider is configured.
