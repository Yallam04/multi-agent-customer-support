import { useEffect, useRef } from "react";

export default function ChatWindow({ messages, statusText, isStreaming }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, statusText]);

  return (
    <div className="chat-window">
      {messages.length === 0 && !isStreaming && (
        <div className="empty-state">
          <h3>Multi-Agent Support Assistant</h3>
          <p>
            Ask about an order or refund policy. The Supervisor will delegate to the
            <strong> Policy Specialist (RAG)</strong> and <strong>Orders Specialist (SQL)</strong>.
          </p>
        </div>
      )}

      {messages.map((msg, index) => (
        <div key={index} className={`message-row ${msg.role}`}>
          <div className={`bubble ${msg.role}`}>
            <div className="bubble-role">
              {msg.role === "user" ? "You" : "Support Supervisor"}
            </div>
            <div className="bubble-content">{msg.content}</div>
          </div>
        </div>
      ))}

      {isStreaming && statusText && (
        <div className="status-pill">
          <span className="pulse-dot" />
          {statusText}
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}