# Multi-Agent Customer Support System

A full-stack multi-agent customer support dashboard built with **React (Vite)**, **FastAPI (SSE)**, **LangGraph**, and **SQLite**. It uses a **Guardrail Node** and a **Supervisor (Sub-Agents as Tools)** architecture to coordinate a Policy Specialist (RAG) and an Orders Specialist (SQL) with durable conversation memory.

## Architecture & Workflow

![LangGraph Supervisor Workflow](backend/graph.png)

### Four-Layer Design
1. **Presentation Layer (React + Vite):** Two-pane dashboard with a live SQLite Orders sidebar, streaming chat interface, real-time sub-agent status pills, and an `AbortController` Stop button.
2. **API & Streaming Layer (FastAPI):** REST endpoints for orders and chat history plus a `POST /api/chat` Server-Sent Events (SSE) endpoint consumed via native `fetch()` + `ReadableStream`.
3. **Agentic Orchestration (LangGraph + Gemini API):**
   - **Guardrail Node:** Structured-output classifier at graph entry that short-circuits off-topic requests straight to `END`, saving tokens and avoiding unnecessary tool/RAG execution.
   - **Supervisor Agent:** Enforces cross-domain business rules (e.g., verifying policy eligibility before issuing refunds) and delegates to isolated sub-agents.
   - **Policy Sub-Agent (RAG):** Semantic search over company refund, cancellation, and warranty policies using vector embeddings.
   - **Orders Sub-Agent (SQL):** Executes strictly typed, parameterized SQLite queries (`lookup_order`, `refund_order`) validated with Pydantic—zero LLM-generated SQL.
4. **Persistence Layer (SQLite):**
   - `support.db`: Stores `orders` and indexed `chat_messages` (`idx_chat_thread`).
   - `checkpoints.db`: LangGraph `SqliteSaver` checkpointer for durable multi-turn thread memory across restarts.

## Tech Stack
- **Frontend:** React, Vite, native Fetch API (`ReadableStream`, `AbortController`)
- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **AI / Orchestration:** LangGraph, LangChain, Google Gemini API
- **Database:** SQLite (`sqlite3` + `langgraph-checkpoint-sqlite`)

## Local Setup

### 1. Clone the repository
```bash
git clone [https://github.com/Yallam04/multi-agent-customer-support.git](https://github.com/Yallam04/multi-agent-customer-support.git)
cd multi-agent-customer-support
```

### 2. Backend Setup
```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file inside `backend/` based on `.env.example`:
```env
GOOGLE_API_KEY=your_gemini_api_key_here
```

Start the FastAPI server:
```bash
uvicorn main:app --reload --port 8000
```

### 3. Frontend Setup
Open a second terminal:
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

## Demo Scenarios
- **Guardrail Check:** Ask *"How do I make a potato salad?"* — immediately blocked by the `guardrail` node before invoking the Supervisor or sub-agents.
- **Ineligible Refund (`ORD-102`):** Delivered 45 days ago (past the 30-day window). The Supervisor consults both specialists, declines the refund, and offers the 1-year warranty.
- **Live Order Cancellation (`ORD-103`):** Currently `processing`. The Orders Specialist updates SQLite, and the sidebar badge flips to `REFUNDED` in real time upon stream completion.
- **Durable Persistence:** Refresh the page (`F5`) and ask a follow-up question to verify both UI history (`support.db`) and LangGraph memory (`checkpoints.db`) persist across sessions.