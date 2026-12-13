import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "support.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Lets us convert rows cleanly to Python dicts
    return conn

def init_db():
    with get_connection() as conn:
        # 1. Orders table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                item TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL,
                days_since_delivery INTEGER NOT NULL
            )
        """)

        # 2. Chat history table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 3. Composite index for fast thread history lookups (avoids full table scans)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_chat_thread
            ON chat_messages (thread_id, id)
        """)

        # 4. Seed sample orders if the table is empty
        count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("ORD-101", "Ahmed", "Mechanical Keyboard", 85.00, "delivered", 10),
                    ("ORD-102", "Sara", "Noise-Cancelling Headphones", 220.00, "delivered", 45),
                    ("ORD-103", "Omar", "USB-C Monitor", 310.00, "processing", 0),
                ],
            )
        conn.commit()

# --- Order CRUD Helpers ---
def get_all_orders() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY order_id ASC").fetchall()
        return [dict(r) for r in rows]

def get_order(order_id: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id.upper(),)
        ).fetchone()
        return dict(row) if row else None

def update_order_status(order_id: str, new_status: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?",
            (new_status, order_id.upper()),
        )
        conn.commit()
        return cursor.rowcount > 0

# --- Chat History Helpers ---
def save_message(thread_id: str, role: str, content: str):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO chat_messages (thread_id, role, content) VALUES (?, ?, ?)",
            (thread_id, role, content),
        )
        conn.commit()

def get_chat_history(thread_id: str) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT role, content, created_at FROM chat_messages WHERE thread_id = ? ORDER BY id ASC",
            (thread_id,),
        ).fetchall()
        return [dict(r) for r in rows]

if __name__ == "__main__":
    init_db()
    print("Database initialized! Current orders:")
    for order in get_all_orders():
        print(" ", order)