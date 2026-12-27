# Twiggy Genie — AI Food Ordering & Remote MCP Platform

Twiggy Genie is a full-stack AI food-ordering platform built on **FastAPI**, the **official MCP Python SDK (`mcp` v2 Streamable HTTP)**, **Gemini API tool-calling**, and **Next.js 15**. Users can order safely from any MCP-capable client (Claude Desktop, Cursor, MCP Inspector) or via Twiggy's own **Genie** web assistant.

---

## Features Implemented

### Mandatory (M1–M6)
- **M1 Auth & Profile**: Email/password signup & login, editable profile (address, city, diet `veg | jain | eggetarian | nonveg`, allergens, budget), per-user cart/order/session isolation, and `POST /api/eval/token` for automated evaluation users.
- **M2 Commerce API**: Seeded from `twiggy_genie_v1/` preserving exact IDs (`R001`–`R120`, `D0001`–`D3000`). Supports filters for cuisine, veg/diet, price, rating, and Haversine-based delivery ETA (`prep_minutes + travel_time`), closed-restaurant enforcement (`is_open: false`), and an asynchronous order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **M3 Remote MCP Server (`/mcp`)**: Streamable HTTP endpoint authenticated per user with Bearer JWTs, exposing typed input/output Pydantic schemas for:
  `search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **M4 Genie Agent**: Multi-turn conversational ordering backed by the same MCP tools, clarifying questions for ambiguous requests, and mandatory `preview_order` + user `"yes"` before `place_order`.
- **M5 Code-Level Guardrails**: Deterministic enforcement in `app/guardrails.py` & `app/services/commerce.py`:
  - Strictly blocks dishes containing user allergens (tag + dish-name regex check).
  - Strictly enforces user diet (`veg`, `jain`, `eggetarian`, `nonveg`).
  - Blocks orders from closed restaurants.
  - Requires server-side unexpired `confirmation_id` from `preview_order` and double confirmation above `₹2,000`.
  - Sanitizes prompt injections in restaurant `description` fields and isolates untrusted data.
- **M6 Evals**: End-to-end eval script (`backend/evals/run_evals.py`) executing intents from `twiggy_genie_v1/intents.json`.

### Good-to-Have (G1–G3) & Bonus
- **G1**: Streaming SSE chat replies with collapsible MCP tool-call trace + live cart panel.
- **G2**: Preference memory from past orders (`"Order my usual from ..."`).
- **G3**: Live order status pushed via SSE (`/api/events/orders` and `/api/orders/{id}/events`) into the chat and live tracker.
- **Bonus**: Voice ordering (`Web Speech API` speech-in & speech-out), Hinglish support, time-of-day & weather suggestions, and shareable **Group Orders** (`/group/[code]`).

---

## Local Quickstart

### 1. Configure Environment
```bash
cp .env.example .env
# Add your NVIDIA_API_KEY in .env (defaults to qwen/qwen4-35b-a3b via NVIDIA's OpenAI-compatible API)
```

### 2. Start Backend & Remote MCP Server
```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```
- API Docs: `http://localhost:8000/docs`
- MCP Endpoint: `http://localhost:8000/mcp`

### 3. Start Next.js Genie Web App
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

---

## Getting a Test Bearer Token & Connecting an MCP Client

`POST /api/eval/token` creates a fresh, isolated evaluation user for every call. Send a JSON profile with `diet` (`veg`, `jain`, `eggetarian`, or `nonveg`), `allergens` (array), `city`, and `budget`; the response includes a `token` plus the created `user_id` and `profile`. Use the token as the Bearer token for `/mcp` and other authenticated API routes.

For a local backend, create a fresh test user and token:
```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
The response shape is:
```json
{
  "token": "<JWT_BEARER_TOKEN>",
  "user_id": "usr_<fresh-id>",
  "profile": { "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500 }
}
```
The returned JWT is the value to send in `Authorization: Bearer <JWT_BEARER_TOKEN>` when connecting an MCP client.

### MCP Inspector / Cursor / Claude Desktop (Streamable HTTP)
- **Transport**: Streamable HTTP
- **URL**: `http://localhost:8000/mcp` (or your deployed backend URL + `/mcp`)
- **Header**: `Authorization: Bearer <JWT_BEARER_TOKEN>`

Example Cursor `mcp.json` entry:
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <JWT_BEARER_TOKEN>"
      }
    }
  }
}
```

---

## Running Tests & M6 Evals

### Automated Tests
```bash
cd backend
.venv/bin/python -m pytest -v
```

### M6 End-to-End Evaluation Script
```bash
cd backend
NVIDIA_API_KEY=your_nvidia_api_key_here LLM_MODEL=qwen/qwen4-35b-a3b .venv/bin/python evals/run_evals.py --limit 25
```
This runs the first 25 sample intents against a fresh in-process backend database. To evaluate a deployed backend, add `--base-url https://your-backend.example.com`. Results are saved to `backend/evals/latest_results.json` by default.

#### Observed Eval Run (25 intents, NVIDIA-hosted Qwen)
| Metric | Value |
| --- | --- |
| Model | `qwen/qwen4-35b-a3b` |
| Intents Evaluated | 25 / 25 |
| Task Success | 25/25 (100.0%) |
| Constraint Violations | 0 |
| Avg Tool Calls / Intent | 2.44 |
| Avg Latency | 14,041.3 ms |
| Cost | $0.0 |

The evaluator's recorded run is also checked in at [`backend/evals/latest_results.json`](backend/evals/latest_results.json). The script reports estimated cost; this recorded NVIDIA run reports `$0.0`.

---

## Deployment Notes
- **Backend + `/mcp`**: Deploy `backend/Dockerfile` to Render, Railway, or Fly.io with `NVIDIA_API_KEY`, `LLM_MODEL=qwen/qwen4-35b-a3b`, a strong `JWT_SECRET`, and a persistent PostgreSQL `DATABASE_URL` (Prisma Postgres, Neon, or Supabase). The backend uses SQLAlchemy with Psycopg 3 (`postgresql+psycopg://`) from `backend/requirements.txt`; it does not use Prisma ORM.
- **Frontend**: Deploy `frontend/` to Vercel with `NEXT_PUBLIC_API_URL` pointing to your deployed backend URL.
- See [ARCHITECTURE.md](./ARCHITECTURE.md) for system design, guardrail architecture, and walkthrough details.
# accio
