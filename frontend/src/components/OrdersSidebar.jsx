export default function OrdersSidebar({ orders, onNewChat, onQuickPrompt, isStreaming }) {
  const quickPrompts = [
    "Check if ORD-101 is eligible for a refund, and if so, refund it.",
    "Can I get a refund for ORD-102? If not, what are my options?",
    "Please cancel my processing order ORD-103.",
    "Check the status of order ORD-999.",
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <h2>Support Ops</h2>
        <button className="new-chat-btn" onClick={onNewChat} disabled={isStreaming}>
          + New Chat
        </button>
      </div>

      <div className="sidebar-section">
        <h3>Live SQLite Orders</h3>
        <div className="orders-list">
          {orders.map((order) => (
            <div key={order.order_id} className="order-card">
              <div className="order-top">
                <strong>{order.order_id}</strong>
                <span className={`badge badge-${order.status}`}>{order.status}</span>
              </div>
              <div className="order-item">{order.item}</div>
              <div className="order-meta">
                <span>{order.customer_name}</span>
                <span>${order.amount.toFixed(2)}</span>
                <span>{order.days_since_delivery}d ago</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="sidebar-section">
        <h3>Demo Test Prompts</h3>
        <div className="prompts-list">
          {quickPrompts.map((prompt, idx) => (
            <button
              key={idx}
              className="prompt-btn"
              onClick={() => onQuickPrompt(prompt)}
              disabled={isStreaming}
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}