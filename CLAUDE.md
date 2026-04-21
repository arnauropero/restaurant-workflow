# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Multi-tenant AI backend for restaurant WhatsApp automation. Each restaurant is an independent tenant with its own system prompt, tool config, and conversation history. Built on FastAPI + Claude API + Twilio.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run dev server
uvicorn app.main:app --reload --port 8000

# Run a single test
pytest tests/path/to/test_file.py::test_name -v

# Run all tests
pytest

# Lint / format
ruff check .
ruff format .
```

## Architecture

```
app/
├── main.py                  # FastAPI app factory, lifespan, middleware registration
├── config.py                # pydantic-settings — all env vars live here, loaded via get_settings()
├── routes/
│   ├── webhook.py           # POST /webhook — Twilio inbound handler (returns immediately, enqueues work)
│   └── admin.py             # POST /admin/restaurants, GET /admin/restaurants/{id}/costs
├── agent/
│   ├── loop.py              # run(ctx) — production agent loop (parallel tools, retry, timeout)
│   ├── types.py             # AgentContext (input), AgentRun (output), ToolCall (trace record)
│   └── retry.py             # call_with_retry() — exponential backoff on 429/500/529
├── llm/
│   ├── client.py            # legacy run_agentic_loop() — superseded by agent/loop.py
│   ├── prompts.py           # build_system_prompt(), SUMMARY_PROMPT
│   ├── tools.py             # Tool JSON schemas for Claude; get_tool_schemas(enabled) filters per restaurant
│   └── structured.py        # detect_and_respond() — forced structured JSON output via tool_choice
├── tools/
│   ├── executor.py          # Dispatches Claude tool_use calls (match/case router)
│   ├── reservations.py      # create_reservation (capacity check + DB write), check_availability
│   ├── menu.py              # get_menu — queries MenuItem, groups output by category
│   └── orders.py            # place_order (stub)
├── db/
│   ├── session.py           # Async SQLAlchemy engine, AsyncSessionLocal, get_db() dependency
│   ├── models.py            # Restaurant, Conversation, Reservation, MenuItem, ProcessedMessage, CostRecord
│   └── crud.py              # All DB operations; no raw SQL outside this file
├── services/
│   ├── conversation.py      # History windowing, rolling summarization, message helpers
│   └── twilio.py            # send_whatsapp_message() wrapper
└── middleware/
    ├── twilio_auth.py        # Validates X-Twilio-Signature on /webhook (bypassed in development)
    └── logging.py            # structlog request logging with request_id and restaurant_id context
```

## Critical Data Flow

```
POST /webhook
  → idempotency check (ProcessedMessage table by MessageSid)
  → resolve Restaurant by inbound Twilio number (To field)
  → BackgroundTasks.add_task(_process_message)   ← returns 200 immediately
  → _process_message():
      → load/create Conversation
      → maybe_summarize() if turn_count >= threshold
      → build_system_prompt() with restaurant persona
      → agent.run(AgentContext) with per-restaurant tool subset
          → loop: Claude → tool_use → execute tools in parallel → tool_results → Claude → end_turn
          → retries on 429/500/529, capped at MAX_TOOL_ITERATIONS, wrapped in asyncio.timeout
      → persist updated history + cost record
      → send_whatsapp_message()
```

## Multi-Tenancy

- `Restaurant.whatsapp_number` — maps inbound Twilio `To` to a tenant
- `Restaurant.system_prompt` — per-restaurant Claude persona
- `Restaurant.tool_config` — `{"enabled_tools": ["get_menu", "make_reservation"]}` controls which tools are active
- `Restaurant.plan` — `free | pro | enterprise` for future billing gates
- All DB queries filter by `restaurant_id`; never query cross-tenant

## Conversation Memory

- History stored as JSON in `Conversation.history` (list of Claude message dicts)
- `MAX_HISTORY_TURNS` caps how much history is sent to Claude per request
- At `SUMMARY_THRESHOLD_TURNS`, `maybe_summarize()` condenses old turns into `Conversation.summary` and trims the list
- Summary is prepended as a synthetic user/assistant exchange so Claude has full context

## Agent Loop (`app/agent/`)

**Entry point:** `await agent.run(ctx: AgentContext) -> AgentRun` — never raises, always returns.

| File | Responsibility |
|---|---|
| `types.py` | `AgentContext` (input config), `AgentRun` (result + trace), `ToolCall` (per-tool record) |
| `loop.py` | The cycle: call Claude → parallel tool execution → feed results back → repeat |
| `retry.py` | Wraps Anthropic API calls with exponential backoff on 429/500/529 |

**Key guarantees:**
- All tool calls in a single Claude turn run via `asyncio.gather` — no sequential waiting
- `asyncio.wait_for(timeout=55s)` wraps the entire run — stays under Twilio's retry window
- `AgentRun.timed_out` and `AgentRun.hit_iteration_limit` tell you why a run failed
- Every tool call is recorded in `AgentRun.tool_calls` with input, output, duration, and error flag

## Structured Output Pattern

`app/llm/structured.py` — use this when you need guaranteed JSON back from Claude.

- Forces a single tool call via `tool_choice={"type": "tool", "name": "respond"}` — Claude cannot return plain text
- Validates output with Pydantic (`StructuredResponse`) — catches type mismatches immediately
- On `ValidationError`: feeds the error back to Claude and retries (up to `max_retries`)
- On total failure: returns a safe `StructuredResponse` fallback — never raises to the caller
- `safe_parse_json()` is a utility for stripping markdown fences and extracting JSON from prose

**Do not** ask Claude to "return JSON" in a prompt string — use `tool_choice` instead.

## Twilio Integration

**Incoming:** `POST /webhook` receives URL-encoded form data from Twilio.
- `From` = customer WhatsApp number, `To` = restaurant Twilio number, `Body` = message text
- `NumMedia > 0` means a media file was attached — `Body` may be empty
- Signature validated by `TwilioSignatureMiddleware` using HMAC-SHA1 on the full public URL

**Outgoing:** `services/twilio.py → send_whatsapp_message(to, body)`
- Wraps the sync Twilio SDK with `asyncio.to_thread` — never blocks the event loop
- Chunks replies longer than 1600 chars (WhatsApp hard limit) — each chunk is a separate send
- `send_error_message(to)` is a best-effort fallback that swallows all exceptions

**Error handling in `_process_message`:**
- Entire pipeline is wrapped in `try/except` — unhandled errors log `exc_info=True` and call `send_error_message`
- The background task cannot propagate errors to the HTTP response; this is the only safety net

**Middleware gotcha:** Uses `urllib.parse.parse_qs` (not `str.split`) to parse the form body — required for URL-encoded values that contain `=` characters (base64, tokens, etc.).

## Key Design Rules

- **Never block the event loop** — all DB, HTTP, and Anthropic calls must be `await`ed
- **Tool schemas in `llm/tools.py`, implementations in `tools/`** — never mix them
- **All DB writes go through `crud.py`** — no `db.add()` in routes or services
- **Prompt caching** — system prompt uses `cache_control: {"type": "ephemeral"}` in every Claude call
- **Twilio signature validation** is active in non-development environments — don't disable it

## Environment Variables

See `.env.example` for the full list. Key ones:

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API access |
| `TWILIO_AUTH_TOKEN` | Used to validate webhook signatures |
| `DATABASE_URL` | `postgresql+asyncpg://...` format required |
| `MAX_TOOL_ITERATIONS` | Safety cap on agentic loop (default 10) |
| `SUMMARY_THRESHOLD_TURNS` | When to trigger conversation summarization |
