# Retrieval Endpoints

All three RAG modes are served by a **single endpoint** that runs them concurrently on every request.

---

## POST `/api/concierge/chat`

Runs Simple RAG, HyDE, and Multi-Query in parallel (thread pool via `asyncio.gather`) and returns all three answers in one response.

### Request body

```json
{
  "message": "Can I still return within 14 days?",
  "sessionId": "abc-123",
  "conversationId": null
}
```

| Field               | Type              | Required | Description                                      |
|---------------------|-------------------|----------|--------------------------------------------------|
| `message`           | `string`          | yes      | The user question                                |
| `sessionId`         | `string`          | yes      | Client session identifier                        |
| `conversationId`    | `string \| null`  | no       | Echoed back; a new UUID is generated if omitted  |
| `verificationToken` | `string \| null`  | no       | Reserved for identity verification flows         |

### Response — `ConciergeReply`

```json
{
  "reply": "...",
  "hydeReply": "...",
  "multiQueryReply": "...",
  "conversationId": "550e8400-e29b-41d4-a716-446655440000",
  "requiresVerification": false,
  "escalatedToHuman": false,
  "suggestedProducts": null
}
```

| Field                 | RAG mode          | Source function            |
|-----------------------|-------------------|----------------------------|
| `reply`               | Simple RAG        | `ask_question()`           |
| `hydeReply`           | HyDE              | `ask_question_hyde()`      |
| `multiQueryReply`     | Multi-Query       | `ask_question_multi_query()` |
| `requiresVerification`| —                 | Hardcoded `false` (reserved) |
| `escalatedToHuman`    | —                 | Hardcoded `false` (reserved) |

### Pipeline initialization

The vector DB, RAG chain, retriever, and answer chain are loaded **once at startup** via the `lifespan` context manager in `app/main.py` and injected into each request through `request.app.state`. No re-initialization occurs per call.

Returns `503` if the pipeline was not initialized successfully at startup.

---

## Supporting routes

| Method | Route             | Description                        |
|--------|-------------------|------------------------------------|
| `GET`  | `/api/healthz`    | Server liveness check              |
| `GET`  | `/api/docs`       | Swagger UI — only when `ENABLE_API_DOCS` is truthy (off by default) |
| `GET`  | `/api/redoc`      | ReDoc — same `ENABLE_API_DOCS` gate |
| `GET`  | `/api/openapi.json` | Raw OpenAPI schema — same `ENABLE_API_DOCS` gate |

---

## Notes

- All three pipeline functions are synchronous; they run inside a shared `ThreadPoolExecutor(max_workers=4)` to avoid blocking the async event loop.
- If independent per-mode endpoints are needed (`/concierge/chat/simple-rag`, `/concierge/chat/hyde`, `/concierge/chat/multi-query`), the existing handler in `concierge.py` can be split with minimal changes.
