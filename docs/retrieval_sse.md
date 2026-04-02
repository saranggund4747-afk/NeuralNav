# Retrieval streaming (`/query/stream`, `/ask/stream`)

`Content-Type: text/event-stream`. Each message is a **named SSE event** followed by a **JSON** `data:` line.

## Events

| Event   | When | `data` JSON |
|---------|------|-------------|
| `meta`  | Once at start | `{ "intent": str, "repo_keys": [str], "application": str \| null, "stats": object }` |
| `token` | Zero or more | `{ "t": "<delta text>" }` — concatenate all `t` for the full answer |
| `error` | On failure (then stream ends) | `{ "message": str }` |
| `done`  | Once after successful completion | `{}` |

## Example (curl)

```bash
curl -N -X POST http://localhost:8000/query/stream \
  -H "Content-Type: application/json" \
  -d '{"question":"Who calls train?","repo_url":"https://github.com/org/repo"}'
```

## Query scope

Same body as `POST /query`: exactly one of `application` (id from `config/applications.json`) or `repo_url`.

OpenAPI does not describe SSE bodies well; this file is the contract for clients.
