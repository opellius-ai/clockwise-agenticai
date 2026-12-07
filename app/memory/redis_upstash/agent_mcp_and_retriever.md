# Agent, MCP & Retriever — Architecture and Redis Session Integration

> **Historical design note (Milestone 3 planning).** Redis-backed memory is now
> implemented and live — see the README "Milestone 3" section and
> [`app/api/routes/concierge.py`](../../api/routes/concierge.py) for the current
> shape. The snippets below predate several later additions: the agent now has
> ten tools (not two — Price Range Search, Best Sellers, Appearance Search, and
> Require Sign In were added afterwards), the live RAG mode is `simple` (not
> HyDE), and the raw-turn window is 20 (not 6). Kept for the reasoning it records.

## Current Architecture (without memory)

```
POST /api/concierge/agent  { message, sessionId, conversationId }
        │
        └── build_crew(message, retriever, answer_chain)
                └── Agent(tools=[PolicyRAGTool, ProductDetailsTools])
                        ├── policy question  →  PolicyRAGTool  →  HyDE  →  Pinecone
                        └── product / order  →  ProductDetailsTools  →  MCP server
                                                                              ├── get_product_details
                                                                              ├── check_order_status
                                                                              └── place_order
```

Each request is stateless. The agent has no memory of prior turns in the same conversation.

---

## Files

| File | Role |
|---|---|
| `app/agents/customer_support_agent/crewai_crew_builder.py` | Builds the CrewAI Crew — agent, tools, task |
| `app/agents/customer_support_agent/crewai_agent_tools.py` | `PolicyRAGTool` (Pinecone/HyDE) + `ProductDetailsTools` (MCP) |
| `app/api/routes/concierge.py` | `POST /api/concierge/agent` endpoint — entry point for all requests |
| `app/memory/redis_upstash/upstash_session.py` | `UpstashSession` class — Redis read/write for conversation history |
| `app/memory/redis_upstash/conversation_history.py` | Helper functions: `get_history()`, `append_turn()`, `clear_history()` |

---

## How to Include Redis Sessions

### 1. Redis key

Use `conversationId` — not `sessionId` — as the Redis key. `sessionId` is a stable per-browser UUID that never changes, so it would accumulate all conversations ever. `conversationId` is `undefined` on the first message (backend generates a new UUID) then echoed back and reused for that conversation only.

```
chat:{conversationId}
```

Each entry in the Redis list is a prefixed string:
```
"User: <message>"
"AI: <reply>"
```

### 2. `UpstashSession` — what it does

Defined in `upstash_session.py`:

| Method | What it does |
|---|---|
| `get_items()` | Reads the last 6 messages (`lrange(-6, -1)`) and returns them as `[{"role": ..., "content": ...}]` |
| `add_items(items)` | Appends new turns and resets the TTL |
| `pop_item()` | Removes the last message (used for retries) |
| `clear_session()` | Deletes the key entirely |

TTL is set via `REDIS_CHAT_HISTORY_TTL_SECONDS` in `.env` (default 90 days).

### 3. Wiring into the API endpoint

In `app/api/routes/concierge.py`, the `/agent` handler becomes:

```python
from app.memory.redis_upstash.upstash_session import UpstashSession
from app.memory.redis_upstash.conversation_history import get_history, append_turn

@router.post("/agent", response_model=AgentReply)
async def concierge_agent(body: ConciergeChatInput, request: Request):
    retriever    = request.app.state.retriever
    answer_chain = request.app.state.answer_chain

    # 1. Load prior turns from Redis
    session_key = f"chat:{body.sessionId}"
    history = await get_history(session_key)          # list of {"role", "content"}

    # 2. Run the crew with history injected
    def run_crew():
        crew = build_crew(
            message=body.message,
            history=history,
            retriever=retriever,
            answer_chain=answer_chain,
        )
        return crew.kickoff()

    result = await loop.run_in_executor(_executor, run_crew)
    reply = _clean_agent_reply(str(result))

    # 3. Persist new turn
    await append_turn(session_key, "user", body.message)
    await append_turn(session_key, "assistant", reply)

    return AgentReply(reply=reply, conversationId=..., ...)
```

### 4. Injecting history into the CrewAI task

`build_crew()` in `crewai_crew_builder.py` accepts a `history` param and prepends it to the task description:

```python
def build_crew(message: str, history: list[dict] = None, retriever=None, answer_chain=None):
    history_text = ""
    if history:
        lines = [f"{t['role'].capitalize()}: {t['content']}" for t in history]
        history_text = "Prior conversation:\n" + "\n".join(lines) + "\n\n"

    task = Task(
        description=f"{history_text}Customer says: '{message}'",
        ...
    )
```

### 5. Redis initialisation at startup

In `app/main.py`, add to the `lifespan` context:

```python
from upstash_redis import Redis

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis(
        url=os.getenv("UPSTASH_REDIS_REST_URL"),
        token=os.getenv("UPSTASH_REDIS_REST_TOKEN"),
    )
    app.state.vector_db = load_vector_db()
    app.state.rag_chain, app.state.retriever, app.state.answer_chain = build_rag_chain(...)
    yield
```

---

## Full flow with memory

```
POST /api/concierge/agent  { message, sessionId }
        │
        ├── get_history("chat:{conversationId}")  →  Upstash Redis  →  last 6 turns
        │
        ├── build_crew(message, history=history, retriever, answer_chain)
        │       └── task description = prior turns + current message
        │               └── Agent decides which tool to use:
        │                       ├── PolicyRAGTool  →  HyDE  →  Pinecone
        │                       └── ProductDetailsTools  →  MCP server
        │
        ├── _clean_agent_reply(result)
        │
        ├── append_turn("chat:{conversationId}", "user", message)    →  Upstash Redis
        └── append_turn("chat:{conversationId}", "assistant", reply) →  Upstash Redis
```

---

## Environment variables required

```
UPSTASH_REDIS_REST_URL=https://...upstash.io
UPSTASH_REDIS_REST_TOKEN=...
REDIS_SESSION_TTL_SECONDS=2592000        # 30 days
REDIS_CHAT_HISTORY_TTL_SECONDS=7776000  # 90 days
```
