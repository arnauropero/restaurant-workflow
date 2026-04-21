# Restaurant Workflow AI

AI-powered WhatsApp assistant for restaurants. Customers chat via WhatsApp, an AI waiter handles reservations and menu questions, and each restaurant is a fully isolated tenant.

---

## What it does

- Customers send WhatsApp messages to a restaurant's number
- Claude (Anthropic) reads the message, calls tools if needed (check availability, book a table, get the menu), and replies naturally
- Each restaurant has its own persona, menu, and tool configuration
- Conversation history is persisted and summarized over time

---

## Stack

| Layer | Technology |
|---|---|
| API | FastAPI (async) |
| AI | Claude API — `claude-sonnet-4-6` |
| WhatsApp | Twilio |
| Database | PostgreSQL + SQLAlchemy (async) |
| Logging | structlog |

---

## Project Structure

```
app/
├── main.py              # App factory, middleware, lifespan
├── config.py            # All env vars via pydantic-settings
├── routes/
│   ├── webhook.py       # POST /webhook — Twilio entry point
│   └── admin.py         # Restaurant management + cost reporting
├── agent/
│   ├── loop.py          # Core agent loop
│   ├── types.py         # AgentContext, AgentRun, ToolCall
│   └── retry.py         # Exponential backoff on API errors
├── llm/
│   ├── prompts.py       # System prompt builder (injects today's date)
│   ├── tools.py         # Tool JSON schemas sent to Claude
│   └── structured.py    # Forced JSON output via tool_choice
├── tools/
│   ├── executor.py      # Routes Claude tool calls to implementations
│   ├── reservations.py  # create_reservation, check_availability
│   ├── menu.py          # get_menu
│   └── orders.py        # place_order (stub)
├── db/
│   ├── models.py        # Restaurant, Conversation, Reservation, MenuItem, CostRecord
│   ├── crud.py          # All DB reads/writes
│   └── session.py       # Async engine + session factory
├── services/
│   ├── conversation.py  # History windowing + rolling summarization
│   └── twilio.py        # Async message sending + 1600-char chunking
└── middleware/
    ├── twilio_auth.py   # HMAC-SHA1 signature validation
    └── logging.py       # Request logging with structlog
```

---

## Request Flow

```
Customer sends WhatsApp message
        ↓
Twilio POSTs to POST /webhook
        ↓
Middleware: validates X-Twilio-Signature
        ↓
Webhook: idempotency check (MessageSid) → resolve Restaurant by To number
        ↓
Returns HTTP 200 immediately ← Twilio needs this within 15s
        ↓
BackgroundTask: _process_message()
        ↓
Load Conversation → maybe summarize → build system prompt
        ↓
agent.run(AgentContext)
  ┌─────────────────────────────────────┐
  │  Call Claude API                    │
  │    ↓ stop_reason = tool_use         │
  │  Execute all tools in parallel      │
  │    ↓ feed results back              │
  │  Call Claude API again              │
  │    ↓ stop_reason = end_turn         │
  │  Return final text                  │
  └─────────────────────────────────────┘
        ↓
Save history + cost record to DB
        ↓
Send reply via Twilio → Customer receives WhatsApp message
```

---

## Agent Loop

The agent loop (`app/agent/loop.py`) is the core of the system. It:

1. Calls Claude with the conversation history and available tool schemas
2. If Claude returns `stop_reason = "tool_use"`, executes all requested tools **in parallel** via `asyncio.gather`
3. Feeds tool results back to Claude and repeats
4. Stops when Claude returns `stop_reason = "end_turn"` or hits the iteration cap

**Guarantees:**
- Wrapped in `asyncio.wait_for(timeout=55s)` — never exceeds Twilio's retry window
- Retries on 429 / 500 / 529 with exponential backoff
- Always returns an `AgentRun` — never raises to the caller
- Every tool call is recorded (name, input, output, duration, error flag)

---

## Multi-Tenancy

Each restaurant is a row in the `restaurants` table:

| Field | Purpose |
|---|---|
| `whatsapp_number` | Maps inbound Twilio `To` number to this tenant |
| `system_prompt` | Custom Claude persona for this restaurant |
| `tool_config` | `{"enabled_tools": ["get_menu", "create_reservation"]}` |
| `plan` | `free / pro / enterprise` — future billing gate |

All DB queries are scoped to `restaurant_id`. There is no shared state between tenants.

---

## Conversation Memory

- Full history stored as JSON in `Conversation.history`
- `MAX_HISTORY_TURNS` (default: 20) limits how many turns are sent to Claude per request
- When `turn_count >= SUMMARY_THRESHOLD_TURNS` (default: 15), Claude summarizes the old history into `Conversation.summary` and the list is trimmed
- The summary is injected as a synthetic message at the top of the context so Claude always has full background

---

## Reservation Validation

`create_reservation` validates before writing to DB:

- Date must be in `YYYY-MM-DD` format and not in the past
- Time must be in `HH:MM` format and within business hours (12:00–22:30)
- Party size: 1–20 guests
- Capacity: max 10 covers per time slot across all reservations
- Duplicate detection: same name + same date/time → rejected

---

## Tools Available to Claude

| Tool | What it does |
|---|---|
| `get_menu` | Fetches menu items from DB, grouped by category |
| `check_availability` | Checks covers available for a given slot |
| `create_reservation` | Validates inputs and writes a Reservation row |
| `place_order` | Stub — not yet implemented |

Claude reads each tool's `description` field to decide when to call it. Descriptions are written as instructions, not API docs.

---

## Running Locally

```bash
# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Fill in ANTHROPIC_API_KEY, DATABASE_URL, Twilio credentials

# Seed the database
python scripts/seed_db.py

# Start the server
uvicorn app.main:app --reload --port 8000

# Test the agent without Twilio or DB
python scripts/test_agent.py
```

### Simulate a WhatsApp message with curl

```bash
curl -X POST http://localhost:8000/webhook \
  -d "From=whatsapp%3A%2B34600000001" \
  -d "To=whatsapp%3A%2B14155238886" \
  -d "Body=Teniu+taula+per+a+2+persones+avui+a+les+20h%3F" \
  -d "MessageSid=SM_test_001" \
  -d "NumMedia=0"
```

> Set `APP_ENV=development` to skip Twilio signature validation during local testing.

---

## Environment Variables

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API access |
| `CLAUDE_MODEL` | Model ID (default: `claude-sonnet-4-6`) |
| `TWILIO_ACCOUNT_SID` | Twilio account |
| `TWILIO_AUTH_TOKEN` | Webhook signature validation |
| `TWILIO_WHATSAPP_NUMBER` | Sender number (`whatsapp:+1...`) |
| `DATABASE_URL` | `postgresql+asyncpg://...` |
| `APP_ENV` | `development` skips Twilio signature check |
| `MAX_TOOL_ITERATIONS` | Agent loop safety cap (default: 10) |
| `MAX_HISTORY_TURNS` | Conversation window size (default: 20) |
| `SUMMARY_THRESHOLD_TURNS` | When to trigger summarization (default: 15) |
