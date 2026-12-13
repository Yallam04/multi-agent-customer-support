import json
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage

from database import init_db, get_all_orders, save_message, get_chat_history
from agents import supervisor_agent, extract_text

# Initialize SQLite tables on startup
init_db()

app = FastAPI(title="Multi-Agent Support API")

# Allow the React (Vite) frontend on localhost:5173 to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic request validation schema
class ChatRequest(BaseModel):
    thread_id: str = Field(..., min_length=1, description="Unique conversation session ID")
    message: str = Field(..., min_length=1, description="User prompt")

# Helper to format Server-Sent Events (SSE)
def sse_event(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"

TOOL_LABELS = {
    "ask_policy_specialist": "Consulting Policy Specialist (RAG)...",
    "ask_orders_specialist": "Consulting Orders Specialist (SQL)...",
}

@app.get("/api/health")
def health_check():
    return {"status": "ok"}

@app.get("/api/orders")
def list_orders():
    return get_all_orders()

@app.get("/api/history/{thread_id}")
def list_history(thread_id: str):
    return get_chat_history(thread_id)

@app.post("/api/chat")
def chat_stream(req: ChatRequest):
    # 1. Persist the user's message immediately
    save_message(req.thread_id, "user", req.message)

    def event_generator():
        config = {
            "configurable": {"thread_id": req.thread_id},
            "recursion_limit": 12,
        }
        final_answer = ""

        try:
            yield sse_event("status", {"node": "supervisor", "detail": "Supervisor analyzing request..."})

            # Stream updates as each LangGraph node finishes
            for event in supervisor_agent.stream(
                {"messages": [HumanMessage(content=req.message)]},
                config=config,
                stream_mode="updates",
            ):
                for node_name, output in event.items():
                    if not output or not output.get("messages"):
                        continue
                    msg = output["messages"][-1]

                    if node_name == "guardrail":
                        final_answer = extract_text(msg)
                        save_message(req.thread_id, "assistant", final_answer)
                        yield sse_event("message", {"content": final_answer})

                    elif node_name == "agent":
                        tool_calls = getattr(msg, "tool_calls", None)
                        if tool_calls:
                            for tc in tool_calls:
                                label = TOOL_LABELS.get(tc["name"], f"Running {tc['name']}...")
                                yield sse_event("status", {"node": "supervisor", "detail": label})
                        else:
                            final_answer = extract_text(msg)
                            save_message(req.thread_id, "assistant", final_answer)
                            yield sse_event("message", {"content": final_answer})

            yield sse_event("done", {"thread_id": req.thread_id})

        except Exception as e:
            yield sse_event("error", {"detail": str(e)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )