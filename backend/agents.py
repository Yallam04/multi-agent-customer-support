import sqlite3
from pathlib import Path
from typing import Annotated, TypedDict
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_core.tools import tool
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.sqlite import SqliteSaver

from database import init_db, get_order, update_order_status

load_dotenv()
init_db()

# Cleanly extract plain text from Gemini 3.5 structured responses
def extract_text(message) -> str:
    if isinstance(message.content, str):
        return message.content
    if isinstance(message.content, list):
        return "".join(
            block.get("text", "")
            for block in message.content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(message.content)

base_llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")

# ==========================================
# Reusable LangGraph Agent Builder
# ==========================================
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]

def build_agent_graph(tools: list, system_prompt: str, checkpointer=None):
    llm_with_tools = base_llm.bind_tools(tools)

    def agent_node(state: AgentState):
        msgs = [SystemMessage(content=system_prompt)] + state["messages"]
        return {"messages": [llm_with_tools.invoke(msgs)]}

    def should_continue(state: AgentState):
        return "tools" if state["messages"][-1].tool_calls else END

    builder = StateGraph(AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", should_continue, ["tools", END])
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)

# ==========================================
# SUB-AGENT 1: Policy Specialist (RAG)
# ==========================================
POLICY_DOCS = [
    Document(
        page_content="Refund Policy: Delivered items can be refunded within 30 days of delivery. Items delivered more than 30 days ago are NOT eligible for a refund.",
        metadata={"topic": "refunds"},
    ),
    Document(
        page_content="Cancellation Policy: Orders with status 'processing' can be cancelled immediately for a full refund.",
        metadata={"topic": "cancellations"},
    ),
    Document(
        page_content="Warranty Policy: All electronics include a 1-year hardware warranty covering manufacturing defects, even after the 30-day refund window.",
        metadata={"topic": "warranty"},
    ),
]

embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
vector_store = InMemoryVectorStore.from_documents(POLICY_DOCS, embeddings)

@tool
def search_company_policies(query: str) -> str:
    """Search the company's refund, cancellation, and warranty policies."""
    docs = vector_store.similarity_search(query, k=2)
    return "\n\n".join(doc.page_content for doc in docs)

policy_subagent = build_agent_graph(
    tools=[search_company_policies],
    system_prompt="You are a Policy Specialist. Always use search_company_policies to answer policy questions accurately and concisely.",
)

# ==========================================
# SUB-AGENT 2: Orders Specialist (SQLite)
# ==========================================
class OrderIdInput(BaseModel):
    order_id: str = Field(description="Order ID, e.g., 'ORD-101'")

@tool(args_schema=OrderIdInput)
def lookup_order(order_id: str) -> dict:
    """Fetch order details from the SQLite database."""
    order = get_order(order_id)
    return order if order else {"error": f"Order {order_id} not found."}

@tool(args_schema=OrderIdInput)
def refund_order(order_id: str) -> dict:
    """Mark an order as 'refunded' in the SQLite database."""
    order = get_order(order_id)
    if not order:
        return {"error": f"Order {order_id} not found."}
    if order["status"] == "refunded":
        return {"message": f"Order {order_id} is already refunded."}
    update_order_status(order_id, "refunded")
    return {
        "order_id": order_id,
        "new_status": "refunded",
        "amount_refunded": order["amount"],
    }

orders_subagent = build_agent_graph(
    tools=[lookup_order, refund_order],
    system_prompt="You are an Orders Database Specialist. Use lookup_order and refund_order to inspect or update orders accurately.",
)

# ==========================================
# SUPERVISOR AGENT (Sub-Agents as Tools)
# ==========================================
@tool
def ask_policy_specialist(question: str) -> str:
    """Delegate a question about refund, cancellation, or warranty policies to the Policy Sub-Agent."""
    result = policy_subagent.invoke(
        {"messages": [HumanMessage(content=question)]},
        config={"recursion_limit": 6},
    )
    return extract_text(result["messages"][-1])

@tool
def ask_orders_specialist(task: str) -> str:
    """Delegate order lookups or refund executions to the Orders Sub-Agent."""
    result = orders_subagent.invoke(
        {"messages": [HumanMessage(content=task)]},
        config={"recursion_limit": 6},
    )
    return extract_text(result["messages"][-1])

# Persistent SQLite Checkpointer for Supervisor memory
checkpoint_conn = sqlite3.connect(
    Path(__file__).parent / "checkpoints.db", check_same_thread=False
)
checkpointer = SqliteSaver(checkpoint_conn)

class GuardrailDecision(BaseModel):
    is_on_topic: bool = Field(
        description="True ONLY if the message is about orders, refunds, cancellations, warranties, or greetings/follow-ups about support."
    )

guardrail_llm = base_llm.with_structured_output(GuardrailDecision)

def guardrail_node(state: AgentState):
    last_user_msg = state["messages"][-1].content
    decision = guardrail_llm.invoke([
        SystemMessage(content="Classify if this message is related to customer support (orders, refunds, cancellations, warranties, or polite greetings)."),
        HumanMessage(content=str(last_user_msg)),
    ])
    if not decision.is_on_topic:
        return {
            "messages": [
                AIMessage(content="I can only assist with orders, refunds, cancellations, and warranty policies. How can I help with your order?")
            ]
        }
    return {}

def route_after_guardrail(state: AgentState):
    # If guardrail added an AIMessage refusal, stop immediately
    if isinstance(state["messages"][-1], AIMessage):
        return END
    return "agent"

def build_supervisor_graph(tools: list, system_prompt: str, checkpointer=None):
    llm_with_tools = base_llm.bind_tools(tools)

    def agent_node(state: AgentState):
        msgs = [SystemMessage(content=system_prompt)] + state["messages"][-10:]
        return {"messages": [llm_with_tools.invoke(msgs)]}

    def should_continue(state: AgentState):
        return "tools" if state["messages"][-1].tool_calls else END

    builder = StateGraph(AgentState)
    builder.add_node("guardrail", guardrail_node)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", ToolNode(tools))

    builder.add_edge(START, "guardrail")
    builder.add_conditional_edges("guardrail", route_after_guardrail, ["agent", END])
    builder.add_conditional_edges("agent", should_continue, ["tools", END])
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)

supervisor_agent = build_supervisor_graph(
    tools=[ask_policy_specialist, ask_orders_specialist],
    system_prompt=(
        "You are a Customer Support Supervisor managing two specialists:\n"
        "1. ask_policy_specialist: for company refund, cancellation, and warranty rules.\n"
        "2. ask_orders_specialist: for checking order status or issuing refunds in the database.\n"
        "Always check the relevant policy BEFORE telling the Orders Specialist to process a refund."
    ),
    checkpointer=checkpointer,
)

# ==========================================
# Phase 1 Verification Gate (Terminal Test)
# ==========================================
if __name__ == "__main__":
    config = {"configurable": {"thread_id": "test-thread-1"}, "recursion_limit": 12}
    prompt = "Hi, check if order ORD-102 is eligible for a refund. If yes, refund it; if not, tell me what my options are."
    print(f"User: {prompt}\n")

    for event in supervisor_agent.stream(
        {"messages": [HumanMessage(content=prompt)]},
        config=config,
        stream_mode="updates",
    ):
        for node_name, output in event.items():
            msg = output["messages"][-1]
            print(f"--- [{node_name}] ---")
            if getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    print(f"Delegating -> {tc['name']}({tc['args']})")
            else:
                print(extract_text(msg))