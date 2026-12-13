import { useState, useEffect, useRef } from "react";
import OrdersSidebar from "./components/OrdersSidebar";
import ChatWindow from "./components/ChatWindow";
import ChatInput from "./components/ChatInput";
import "./App.css";

const API_BASE = "http://localhost:8000";

function getInitialThreadId() {
  let id = localStorage.getItem("support_thread_id");
  if (!id) {
    id = `thread-${Date.now()}`;
    localStorage.setItem("support_thread_id", id);
  }
  return id;
}

export default function App() {
  const [threadId, setThreadId] = useState(getInitialThreadId);
  const [messages, setMessages] = useState([]);
  const [orders, setOrders] = useState([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [statusText, setStatusText] = useState("");

  const abortControllerRef = useRef(null);

  const fetchOrders = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/orders`);
      if (res.ok) setOrders(await res.json());
    } catch (err) {
      console.error("Failed to fetch orders:", err);
    }
  };

  // Load orders once on mount
  useEffect(() => {
    fetchOrders();
  }, []);

  // Load persisted chat history whenever threadId changes
  useEffect(() => {
    let ignore = false;
    async function loadHistory() {
      try {
        const res = await fetch(`${API_BASE}/api/history/${threadId}`);
        if (res.ok && !ignore) {
          setMessages(await res.json());
        }
      } catch (err) {
        console.error("Failed to load history:", err);
      }
    }
    loadHistory();
    return () => {
      ignore = true;
    };
  }, [threadId]);

  const handleNewChat = () => {
    const newId = `thread-${Date.now()}`;
    localStorage.setItem("support_thread_id", newId);
    setThreadId(newId);
    setMessages([]);
    setStatusText("");
  };

  const handleStop = () => {
    abortControllerRef.current?.abort();
    setIsStreaming(false);
    setStatusText("");
  };

  const handleSend = async (text) => {
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setIsStreaming(true);
    setStatusText("Connecting to Supervisor...");

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thread_id: threadId, message: text }),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        throw new Error(`HTTP error ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || ""; // Keep incomplete trailing frame

        for (const frame of frames) {
          const lines = frame.split("\n");
          let eventType = "";
          let dataStr = "";

          for (const line of lines) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
            if (line.startsWith("data:")) dataStr = line.slice(5).trim();
          }

          if (!dataStr) continue;
          const payload = JSON.parse(dataStr);

          if (eventType === "status") {
            setStatusText(payload.detail);
          } else if (eventType === "message") {
            setMessages((prev) => [
              ...prev,
              { role: "assistant", content: payload.content },
            ]);
          } else if (eventType === "error") {
            setMessages((prev) => [
              ...prev,
              { role: "assistant", content: `Error: ${payload.detail}` },
            ]);
          } else if (eventType === "done") {
            // Sync live SQLite orders sidebar after agent finishes
            fetchOrders();
          }
        }
      }
    } catch (err) {
      if (err.name !== "AbortError") {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: `Connection error: ${err.message}` },
        ]);
      }
    } finally {
      setIsStreaming(false);
      setStatusText("");
    }
  };

  return (
    <div className="app-layout">
      <OrdersSidebar
        orders={orders}
        onNewChat={handleNewChat}
        onQuickPrompt={handleSend}
        isStreaming={isStreaming}
      />
      <main className="chat-main">
        <header className="chat-header">
          <h1>Multi-Agent Customer Support</h1>
          <span className="thread-tag">Session: {threadId}</span>
        </header>
        <ChatWindow
          messages={messages}
          statusText={statusText}
          isStreaming={isStreaming}
        />
        <ChatInput
          input={input}
          setInput={setInput}
          isStreaming={isStreaming}
          onSend={handleSend}
          onStop={handleStop}
        />
      </main>
    </div>
  );
}