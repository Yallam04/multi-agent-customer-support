export default function ChatInput({ input, setInput, isStreaming, onSend, onStop }) {
  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() || isStreaming) return;
    onSend(input.trim());
  };

  return (
    <form className="chat-input-bar" onSubmit={handleSubmit}>
      <input
        type="text"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder="Ask about an order (e.g., ORD-101, ORD-102, ORD-103)..."
        disabled={isStreaming}
      />
      {isStreaming ? (
        <button type="button" className="stop-btn" onClick={onStop}>
          Stop
        </button>
      ) : (
        <button type="submit" className="send-btn" disabled={!input.trim()}>
          Send
        </button>
      )}
    </form>
  );
}