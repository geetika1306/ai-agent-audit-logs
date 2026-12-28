from database import get_connection

with get_connection() as conn:
    row = conn.execute("""
        SELECT order_id, user_id, amount, status, eligible_for_refund
        FROM orders
        WHERE order_id = '1002'
          AND user_id = 'user_002'
    """).fetchone()

    print(dict(row) if row else "Order not found")