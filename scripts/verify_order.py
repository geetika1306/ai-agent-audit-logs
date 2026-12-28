
from database import get_connection

with get_connection() as conn:
    row = conn.execute(
        """
        SELECT order_id, user_id, amount, status, eligible_for_refund
        FROM orders
        WHERE order_id = ? AND user_id = ?
        """,
        ("1002", "user_002"),
    ).fetchone()

    print("ORDER VERIFICATION:", dict(row) if row else "Order not found")
