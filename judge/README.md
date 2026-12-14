# Judge

Serves [LiquidAI/d1-2B](https://huggingface.co/LiquidAI/d1-2B) over HTTP. The backend scheduler
sends it batches of traces and a project's rules; it answers how likely each rule is true for each
trace.

## Run it

```sh
cd judge
uv run uvicorn server:app --host 127.0.0.1 --port 8100
```

Then point the backend at it with `JUDGE_URL=http://127.0.0.1:8100`.

The first start downloads the model (a few GB) into the Hugging Face cache. The server picks the
fastest device it finds:

| Machine | Device | Speed |
|---|---|---|
| NVIDIA GPU | `cuda` | Fast. Use this for real traffic. |
| Apple Silicon, run directly (not in Docker) | `mps` | Fine for a few hundred traces at a time. |
| Anything else | `cpu` | Works, but slow. Good for trying Decant out. |

The judge can run on any machine the backend can reach. Only `JUDGE_URL` has to point at it.

## Contract

One call is one batch from one project.

### `POST /grade`

```json
{
  "triggers": [{"type": "noul", "instructions": "<yes/no question>"}],
  "traces":   [[{"role": "...", "content": "..."}]]
}
```

| Field | Rules |
|---|---|
| `triggers` | 1 to 15 items, shared by every trace. `type` is always `"noul"` for now. `instructions` is a full question where **yes = bad**. |
| `traces` | 1 to 500 items. Each is one trace as a message list, oldest first. |
| `role` | `"system"`, `"user"`, `"assistant"` or `"tool"`. |
| `content` | Plain text, never empty. Tool calls appear as `[tool call] name({...})`, images as `[image]`, files as `[file]`. Reasoning/thinking is already removed. |

- **Input + output projects:** each trace is the system prompt (if any), the conversation, then the reply.
- **Output-only projects:** each trace holds only the reply message(s) (role `assistant`).
- A batch never mixes the two modes.
- The backend trims size first: system ≤ 8K chars, conversation ≤ 60K chars, reply ≤ 40K chars.

Response:

```json
[[0.91, 0.04, 0.02], [0.12, 0.08, 0.01]]
```

- One row per trace, in the same order as `traces`.
- One number per trigger, in the same order as `triggers`: the probability the answer is **yes**, 0 to 1.
- The backend rejects anything else (wrong row count, wrong column count, values outside 0..1, NaN)
  and retries the batch 10 minutes later. Nothing is written in that case.

The backend marks a trace **bad** if any of its numbers is ≥ 0.5.

### `GET /health`

```json
{"status": "ok", "model": "LiquidAI/d1-2B@<revision>"}
```

The backend calls this on startup and records the model string with every grade.
