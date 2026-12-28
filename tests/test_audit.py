
import time

from database import initialize_database, get_connection
from audit_logger import log_event, verify_audit_chain


def read_order(order_id, user_id):
    start = time.perf_counter()

    with get_connection() as conn:
        order = conn.execute("""
            SELECT order_id, user_id, amount, status,
                   eligible_for_refund
            FROM orders
            WHERE order_id = ? AND user_id = ?
        """, (order_id, user_id)).fetchone()

    elapsed = (time.perf_counter() - start) * 1000

    result = dict(order) if order else None

    log_event(
        user_id=user_id,
        tool_name="read_orders",
        inputs={"order_id": order_id},
        result_summary=(
            "Order found" if result else "Order not found"
        ),
        tables_accessed=["orders"],
        records_accessed=[order_id] if result else [],
        latency_ms=elapsed,
    )

    return result


if __name__ == "__main__":
    initialize_database()

    order = read_order("1002", "user_002")
    print("Order result:", order)

    log_event(
        user_id="user_002",
        tool_name="refund_policy",
        inputs={"order_id": "1002"},
        result_summary="Refund requires human review",
        tables_accessed=[],
        records_accessed=[],
        decision="pending_approval",
        reason="Refund amount exceeds Rs 5000",
        confidence=0.98,
    )

    print("Audit verification:", verify_audit_chain())
