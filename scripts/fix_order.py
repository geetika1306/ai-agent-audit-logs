import sqlite3
from database import DB_PATH

order_id = "1002"
user_id = "user_002"

print("Database:", DB_PATH)

conn = sqlite3.connect(DB_PATH)

try:
    cursor = conn.execute(
        """
        UPDATE orders
        SET status = 'refunded',
            eligible_for_refund = 0
        WHERE order_id = ?
          AND user_id = ?
          AND status = 'delivered'
          AND eligible_for_refund = 1
        """,
        (order_id, user_id),
    )

    conn.commit()

    if cursor.rowcount != 1:
        print("UPDATE FAILED: Order not found or state differs.")
    else:
        print("Order updated successfully.")

    result = conn.execute(
        """
        SELECT order_id, user_id, amount,
               status, eligible_for_refund
        FROM orders
        WHERE order_id = ? AND user_id = ?
        """,
        (order_id, user_id),
    ).fetchone()

    print("VERIFICATION:", result)

finally:
    conn.close()