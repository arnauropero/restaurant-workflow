# 🍽️ Restaurant Workflow AI

> AI-powered WhatsApp assistant for restaurants — built with FastAPI, Claude (Anthropic), and Twilio.

Customers chat naturally via WhatsApp. The AI waiter handles reservations, answers menu questions, and responds in the customer's language. Each restaurant is a fully isolated tenant with its own persona, menu, and configuration.

<p align="center">
  <img src="docs/images/landing-laptop.png" width="480">
  <img src="docs/images/whatsapp-demo.png" width="220">
</p>

**[Live product page →](https://arnauropero.github.io/restaurant-workflow/)**

---

## ✨ Features

- 🤖 **AI waiter** powered by Claude — natural, multilingual conversations
- 📅 **Smart reservations** — validates dates, times, capacity, and duplicates
- 🍕 **Menu queries** — fetches live data, never invents dishes or prices
- 💬 **Conversation memory** — persists history per user, summarizes when needed
- 🏪 **Multi-restaurant** — one backend serves unlimited restaurants, fully isolated
- 🔒 **Secure** — Twilio signature validation on every inbound message
- 📊 **Cost tracking** — token usage recorded per restaurant for billing

---

## 🏗️ Architecture

```
app/
├── agent/          # Core AI loop — retry, timeout, parallel tool execution
├── llm/            # Claude prompts, tool schemas, structured output
├── tools/          # Tool implementations (menu, reservations, orders)
├── db/             # SQLAlchemy models, async session, CRUD operations
├── routes/         # FastAPI routes — webhook + admin
├── services/       # Twilio sending, conversation memory management
└── middleware/     # Signature validation, structured logging
```

---

## 🔄 How It Works

```
Customer sends WhatsApp message
         ↓
Twilio  →  POST /webhook
         ↓
Validate signature → Idempotency check → Resolve restaurant
         ↓
Return 200 immediately (Twilio requires < 15s)
         ↓
Background task:
  Load conversation → Summarize if needed → Build system prompt
         ↓
  ┌─── Agent Loop ──────────────────────────────┐
  │  Call Claude                                │
  │    ↓ tool_use → run tools in parallel       │
  │    ↓ end_turn → return reply                │
  └─────────────────────────────────────────────┘
         ↓
Save history + cost → Send WhatsApp reply
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI (async) |
| AI | Claude API (`claude-sonnet-4-6`) |
| WhatsApp | Twilio |
| Database | PostgreSQL + SQLAlchemy async |
| Logging | structlog |
| Testing | pytest + pytest-asyncio |

---

## 🚀 Getting Started

### 1. Clone & install

```bash
git clone https://github.com/your-username/restaurant-workflow.git
cd restaurant-workflow

python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Fill in your `.env`:

```env
ANTHROPIC_API_KEY=sk-ant-...
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/restaurant_db
APP_ENV=development
```

### 3. Seed the database

```bash
python scripts/seed_db.py
```

### 4. Run the server

```bash
uvicorn app.main:app --reload --port 8000
```

### 5. Test without Twilio

```bash
# Interactive terminal chat against real Claude
python scripts/test_agent.py
```

### 6. Simulate a WhatsApp message

```bash
curl -X POST http://localhost:8000/webhook \
  -d "From=whatsapp%3A%2B34600000001" \
  -d "To=whatsapp%3A%2B14155238886" \
  -d "Body=Do+you+have+a+table+for+2+tonight+at+8pm%3F" \
  -d "MessageSid=SM_test_001" \
  -d "NumMedia=0"
```

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/webhook` | Twilio inbound WhatsApp messages |
| `GET` | `/health` | Health check |
| `POST` | `/admin/restaurants` | Create a new restaurant tenant |
| `GET` | `/admin/restaurants/{id}/costs` | Token usage per restaurant |

---

## 🧰 Tools Available to the AI

| Tool | Description |
|---|---|
| `get_menu` | Fetches live menu items grouped by category |
| `check_availability` | Checks free covers for a date/time slot |
| `create_reservation` | Validates and creates a confirmed reservation |
| `place_order` | *(coming soon)* |

---

## 🧪 Running Tests

```bash
pytest                          # all tests
pytest tests/test_agent/ -v     # agent loop only
pytest tests/test_tools/ -v     # tool implementations only
```

---

## ⚙️ Key Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API access | — |
| `CLAUDE_MODEL` | Model to use | `claude-sonnet-4-6` |
| `TWILIO_AUTH_TOKEN` | Webhook signature validation | — |
| `DATABASE_URL` | PostgreSQL connection string | — |
| `APP_ENV` | `development` skips signature check | `development` |
| `MAX_TOOL_ITERATIONS` | Agent loop safety cap | `10` |
| `MAX_HISTORY_TURNS` | Conversation window size | `20` |
| `SUMMARY_THRESHOLD_TURNS` | When to summarize history | `15` |

---

## 📁 Project Docs

- [`docs/PROJECT.md`](docs/PROJECT.md) — detailed architecture and design decisions
- [`.env.example`](.env.example) — all environment variables with descriptions

---

## 🗺️ Roadmap

- [ ] Alembic database migrations
- [ ] Order flow implementation
- [ ] Rate limiting per sender
- [ ] Admin authentication
- [ ] Stripe billing integration
- [ ] Restaurant onboarding flow
- [ ] Monitoring & alerting

---

<p align="center">Built with Claude · FastAPI · Twilio</p>
