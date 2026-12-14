<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
  <img src="docs/logo-light.svg" alt="" height="56">
</picture>

# Decant

An open-source LLM gateway that records your traffic, grades it with a judge model, and turns the
good conversations into fine-tuning datasets. Self-hosted: your prompts and replies stay on your
infrastructure.


## What it does

- **Collect.** A drop-in gateway for the OpenAI and Anthropic APIs. Point your app at it and every
  call is recorded, streaming included.
- **Evaluate.** Describe what a bad reply looks like in plain English ("is rude to the user",
  "invents a price"). A local judge model checks new traffic against those rules.
- **Curate.** Build fixed datasets from the conversations the judge marked good, with a held-out
  test split.
- **Export.** Download each split as JSONL in the standard chat fine-tuning format, ready for OpenAI
  fine-tuning, TRL, Axolotl, Unsloth and similar tools.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/architecture-dark.svg">
  <img src="docs/architecture-light.svg" alt="Your app talks to the gateway with the same API it already uses; the gateway forwards each call to the model provider and records it. Traces, payloads and judge grades go to ClickHouse; projects, keys, rules and datasets live in Postgres. The web UI talks to the backend, which reads and writes both stores and exports JSONL datasets for fine-tuning. The scheduler sends waiting traces to the d1-2B judge and writes the grades back." width="100%">
</picture>

| Part | Folder | What it is |
|---|---|---|
| Gateway | `gateway/` | Proxies API calls and writes traces to ClickHouse |
| Backend | `backend/` | The API behind the web UI, plus the grading scheduler |
| Web UI | `frontend/` | React app, served by Caddy |
| Judge | `judge/` | [LiquidAI/d1-2B](https://huggingface.co/LiquidAI/d1-2B) over HTTP |
| Shared | `shared/` | Postgres models used by the gateway and backend |

## Quickstart

You need Docker with Compose and about 10 GB of free RAM. The judge takes about 8 GB of that,
because on CPU it runs the model in full precision; without the bundled judge, 2 GB is plenty.

```sh
git clone <repo-url> decant && cd decant
cp .env.example .env
```

Edit `.env`. At minimum change:

- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: the first account, created on first start.
- `SESSION_SECRET`: generate one with `openssl rand -hex 32`.
- `POSTGRES_PASSWORD` and `CLICKHOUSE_PASSWORD`.
- `UPSTREAM_OPENAI_URL` and `UPSTREAM_ANTHROPIC_URL` if you don't use the public APIs.

Then start it:

```sh
docker compose up -d
```

The first start downloads the judge model (about 4 GB). Open <http://localhost:8080>, sign in as
the admin, create a project, and create a gateway key on its Overview page. Then send a request:

```sh
curl http://localhost:4002/v1/chat/completions \
  -H "Authorization: Bearer $DECANT_KEY" \
  -H "x-provider-key: $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Say hello."}]}'
```

It appears under the project's **Traces** within a few seconds.

## Sending traffic

The gateway speaks the providers' own APIs, so existing clients work by changing the base URL.

| Endpoint | Provider |
|---|---|
| `POST /v1/chat/completions` | OpenAI Chat Completions |
| `POST /v1/responses` | OpenAI Responses |
| `POST /v1/messages` | Anthropic Messages |

Every request carries two keys:

- `Authorization: Bearer <project key>`: the Decant key that says which project the call belongs to.
- `x-provider-key: <provider key>`: your OpenAI or Anthropic key. The gateway passes it upstream and
  never stores it. Local model servers accept any placeholder.

With the OpenAI SDK, the project key goes in `api_key`:

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:4002/v1",
    api_key="<project key>",
    default_headers={"x-provider-key": "<OpenAI key>"},
)
client.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": "Hi"}])
```

Where calls go is set by `UPSTREAM_OPENAI_URL` and `UPSTREAM_ANTHROPIC_URL` (base URLs; the gateway
adds the path). Each key is limited to **60 requests per minute**.

## Evals

Each project has a list of rules (up to 15). Write each one as something that is **true when the
reply is bad**:

- "is rude or dismissive to the user"
- "does not answer what the user asked"
- "replies in a different language than the user wrote in"

The judge scores every rule for every trace. A trace is **bad** if any rule scores 0.5 or more,
otherwise **good**. You choose whether the judge reads the whole conversation or only the reply.

When grading runs:

- Automatically, once 500 traces are waiting or the oldest has waited an hour.
- Right away with **Grade now** on the project's Evals page.
- Only traces sent after the project's first rules were saved. Failed calls are never graded.

Speed depends on where the judge runs. On a 4-core CPU, expect roughly 500 to 1,500 traces an
hour. On a GPU it is far faster. If traffic outpaces the judge, traces queue up and are graded
oldest first.

## Datasets and export

A dataset is a fixed set of conversations to train on.

- **Conversations, not calls.** Chat APIs resend the history every turn, so Decant keeps only the
  last call of each conversation; it already contains every earlier turn.
- **Label policy.** Good conversations only by default. Ungraded ones can be included; a
  conversation with any turn graded bad never is.
- **Size and split.** Use all matching conversations or a fixed random sample, and choose the test
  share (5 to 50%, default 10%). The test split is held out for scoring a trained model later.
- **Fixed once created.** New traffic and new grades never change an existing dataset.

The New dataset page shows the result before you create it: train and test counts, training
tokens, the longest conversation and the length 95% of them fit under. Token counts are estimates
from the original model's own counts.

Each split downloads as JSONL, one conversation per line:

```json
{"messages": [{"role": "system", "content": "You are a support agent."}, {"role": "user", "content": "Where is my order?"}, {"role": "assistant", "content": "It shipped on Monday."}]}
```

The last message is the original model's reply, which is what a smaller model learns to produce.

## Configuration

All settings live in `.env`; [`.env.example`](.env.example) documents every one.

**Bundled or your own services.** `COMPOSE_PROFILES` picks what Compose runs:

| Profile | Runs | Leave it out to use |
|---|---|---|
| `postgres` | Postgres 16 | Any Postgres: self-hosted, Neon, Supabase, RDS |
| `redis` | Redis 7 | Any Redis |
| `clickhouse` | ClickHouse | Your own ClickHouse or ClickHouse Cloud (port 8443, `CLICKHOUSE_SECURE=true`) |
| `judge` | The d1 judge on CPU | A judge running elsewhere, set with `JUDGE_URL` |

Point the matching settings (`POSTGRES_*`, `REDIS_*`, `CLICKHOUSE_*`) at any service you bring
yourself.

**Where to run the judge.**

- **In Compose (default).** CPU only. `JUDGE_THREADS` caps its cores so the gateway and backend stay
  responsive.
- **On a GPU machine.** Run `judge/` there (see [`judge/README.md`](judge/README.md)) and set
  `JUDGE_URL` to it.
- **On a Mac.** Docker can't use the Apple GPU, so run the judge directly with
  `cd judge && uv run uvicorn server:app --port 8100` and set
  `JUDGE_URL=http://host.docker.internal:8100`.

## Running in production

- Set a long random `SESSION_SECRET` and strong database passwords.
- Put HTTPS in front of the web UI and gateway, and set `COOKIE_SECURE=true`.
- Expose only the web and gateway ports. Postgres, Redis and ClickHouse don't need to be public.
- Back up Postgres (accounts, rules, datasets) and ClickHouse (traces).
- Size the judge for your traffic: one 4-core CPU judge (about 8 GB RAM) handles roughly 500 to
  1,500 traces an hour.

## Upgrading

```sh
git pull
docker compose up -d --build
```

Database changes apply automatically on start, and your data is kept.

## Development

Requires [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/). The gateway and backend read
the repo-root `.env`, so point its database settings at services your machine can reach.

| Part | Run | Test |
|---|---|---|
| Backend API | `cd backend && uv run uvicorn app.main:app --port 8000` | `cd backend && uv run pytest` |
| Scheduler | `cd backend && uv run python -m app.scheduler` | |
| Gateway | `cd gateway && uv run uvicorn main:app --port 4002` | |
| Judge | `cd judge && uv run uvicorn server:app --port 8100` | |
| Web UI | `cd frontend && pnpm install && pnpm dev` (proxies `/api` to port 8000) | `pnpm build && pnpm lint` |

**Changing the database.** Edit `shared/decant_shared/models.py`, then:

```sh
cd backend
uv run alembic revision --autogenerate -m "what changed"
uv run alembic upgrade head
```

Read the generated file in `backend/migrations/versions/` before committing: Alembic treats a
renamed column as a drop plus an add, which would lose that column's data.

## Privacy and data

- Traces store full prompts and replies in your ClickHouse. Treat it like any store of user data.
- Provider keys are passed through to the provider and never stored.
- Gateway keys are stored only as hashes; the full key is shown once, when created.
- Decant itself sends data only to the upstream providers you configure. The judge downloads its
  model from Hugging Face on first start.

## Roadmap

Not built yet. Contributions welcome.

- [ ] Image support :- both in tracer & dataset
- [ ] Structured tool calls in exports
- [ ] Review datasets row by row: view, remove and edit conversations
- [ ] Near-duplicate removal when building datasets
- [ ] Exact token counts with the target model's tokenizer
- [ ] Configurable rate limits per key
- [ ] GPU judge image in Compose

## License

Apache License 2.0. See [LICENSE](LICENSE).

The judge model, [LiquidAI/d1-2B](https://huggingface.co/LiquidAI/d1-2B), has its own license. Check
its model card before using it commercially.
