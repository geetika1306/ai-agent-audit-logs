import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from langgraph.prebuilt import create_react_agent
from langgraph.types import interrupt, Command
from langgraph.checkpoint.sqlite import SqliteSaver
from delete_account import delete_account
from database import get_connection, initialize_database
from audit_logger import (
    log_event,
    log_event_in_transaction,
    security_lock,
    write_anchor,
    load_key,
    verify_audit_chain,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = BASE_DIR / "checkpoints.sqlite"
MODEL_NAME = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
REFUND_LIMIT = 5000

SYSTEM_PROMPT = """
You are a customer-support refund agent.
INTENT ROUTING — HIGHEST PRIORITY:
- If the user asks to delete, remove, or deactivate their account, call the delete_account tool.
- Set target_user_id to the current demo user's ID.
- Do not call search_policy, read_orders, or approve_refund for account deletion requests.
- Account deletion requires human approval through the tool.
- Do not claim deletion succeeded until the tool confirms it.
- For refund requests, follow the refund workflow below.

Rules:
1. Check the refund policy before deciding.
2. Read the order before requesting a refund.
3. Use the tools to verify all facts. Never invent order details.
4. Only request refunds for eligible, delivered orders.
5. Use the demo user ID provided in the request and never access another user's order.
6. Refunds above Rs 5000 require explicit human approval.
7. Never claim a refund succeeded unless the tool confirms it.
8. Refunds in this project are simulations, not real payments.
9. Explain your final decision clearly.

MANDATORY REFUND WORKFLOW:
- When the user requests a refund, you MUST use the read_orders tool to verify the order.
- If the order belongs to the current demo user, is delivered, and is eligible for refund, you MUST call approve_refund.
- NEVER say you forwarded a request to a team. No such action exists.
- For refunds above Rs 5000, approve_refund handles the human approval interrupt. You MUST call the tool; do not merely explain the policy.
- Do not claim a refund was processed unless the tool confirms success.

ACCOUNT DELETION RULES:
- Only delete the account belonging to the current demo user.
- Account deletion requires explicit human approval.
- Never claim deletion succeeded unless the tool confirms it.
- Account deletion is a demo action that marks the account as deleted.
"""

@tool
def search_policy() -> str:
    """Look up the refund policy."""
    start = time.perf_counter()
    policy = (
        "Refund policy: Only delivered orders marked eligible for refund can be refunded. "
        "Refunds of Rs 5000 or less can be processed automatically. Refunds above Rs 5000 "
        "require explicit human approval. Already-refunded and ineligible orders cannot be refunded."
    )
    log_event(
        user_id="system",
        tool_name="search_policy",
        inputs={},
        result_summary="Refund policy retrieved",
        tables_accessed=[],
        records_accessed=[],
        latency_ms=(time.perf_counter() - start) * 1000,
    )
    return policy



@tool
def read_orders(order_id: str, config: RunnableConfig) -> str:
    """Read an order only for the demo user bound to this workflow."""
    start = time.perf_counter()
    user_id = config.get("configurable", {}).get("demo_user_id")

    if not user_id:
        return "Order lookup blocked: verified demo user is missing."

    with get_connection() as conn:
        row = conn.execute(
            """SELECT order_id, user_id, amount, status, eligible_for_refund
               FROM orders
               WHERE order_id = ? AND user_id = ?""",
            (order_id, user_id),
        ).fetchone()

    order = dict(row) if row else None

    log_event(
        user_id=user_id,
        tool_name="read_orders",
        inputs={"order_id": order_id},
        result_summary="Order found" if order else "Order not found for this user",
        tables_accessed=["orders"],
        records_accessed=[order_id] if order else [],
        latency_ms=(time.perf_counter() - start) * 1000,
    )

    return str(order) if order else "Order not found for this user."


@tool
def approve_refund(order_id: str, config: RunnableConfig) -> str:
    """Request a simulated refund for the verified demo user."""
    start = time.perf_counter()
    user_id = config.get("configurable", {}).get("demo_user_id")

    if not user_id:
        return "Refund blocked: verified demo user is missing."

    with get_connection() as conn:
        row = conn.execute(
            """SELECT order_id, user_id, amount, status, eligible_for_refund
               FROM orders WHERE order_id = ? AND user_id = ?""",
            (order_id, user_id),
        ).fetchone()

    if not row:
        log_event(
            user_id=user_id, tool_name="approve_refund",
            inputs={"order_id": order_id}, result_summary="Refund rejected: order not found",
            tables_accessed=["orders"], records_accessed=[],
            decision="rejected", reason="Order not found for this user",
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        return "Refund rejected: order not found for this user."

    order = dict(row)
    amount = float(order["amount"])

    if order["status"] != "delivered":
        log_event(
            user_id=user_id, tool_name="approve_refund",
            inputs={"order_id": order_id, "amount": amount},
            result_summary="Refund rejected: order is not delivered",
            tables_accessed=["orders"], records_accessed=[order_id],
            decision="rejected", reason="Order is not in delivered status",
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        return "Refund rejected: order is not in delivered status."

    if not order["eligible_for_refund"]:
        log_event(
            user_id=user_id, tool_name="approve_refund",
            inputs={"order_id": order_id, "amount": amount},
            result_summary="Refund rejected: order is ineligible",
            tables_accessed=["orders"], records_accessed=[order_id],
            decision="rejected", reason="Order is not eligible",
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        return "Refund rejected: order is not eligible."

    if amount > REFUND_LIMIT:
        thread_id = config.get("configurable", {}).get("thread_id")
        
        if not thread_id:
            log_event(
                user_id=user_id,
                tool_name="approve_refund",
                inputs={"order_id": order_id, "amount": amount},
                result_summary="Refund stopped: missing workflow thread ID",
                tables_accessed=["orders", "pending_approvals"],
                records_accessed=[order_id],
                decision="stopped",
                reason="Cannot request dashboard approval without a thread ID",
                confidence=1.0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
            return "Refund stopped: missing workflow thread ID; cannot request dashboard approval."


        
        now = datetime.now(timezone.utc).isoformat()

        with get_connection() as conn:
            result = conn.execute("""
                INSERT OR IGNORE INTO pending_approvals
                    (thread_id, order_id, user_id, amount, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
        """, (thread_id, order_id, user_id, amount, now))

            request_created = result.rowcount == 1

        if request_created:
            log_event(
                user_id=user_id,
                tool_name="approve_refund",
                inputs={
                    "order_id": order_id,
                    "amount": amount,
                    "thread_id": thread_id,
                },
                result_summary="Refund paused for human approval",
                tables_accessed=["orders", "pending_approvals"],
                records_accessed=[order_id],
                decision="pending_approval",
                reason="Refund exceeds Rs 5000",
                confidence=1.0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )


        approval = interrupt({
            "type": "refund_approval",
            "order_id": order_id,
            "user_id": user_id,
            "amount": amount,
            "message": f"Approve simulated refund of Rs {amount:.2f} for order {order_id}?",
        })

        
        if not isinstance(approval, dict) or not approval.get("approved"):
            log_event(
                user_id=user_id,
                tool_name="approve_refund",
                inputs={"order_id": order_id, "amount": amount},
                result_summary="Refund denied by human reviewer",
                tables_accessed=["orders", "pending_approvals"],
                records_accessed=[order_id],
                decision="rejected",
                reason="Human approval was denied",
                confidence=1.0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
            return "Refund not processed: human approval denied."


    
    key = load_key()

    with security_lock():
        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")

            current = conn.execute(
                """SELECT amount, status, eligible_for_refund
                   FROM orders
                   WHERE order_id = ? AND user_id = ?""",
                (order_id, user_id),
            ).fetchone()

            stop_reason = None

            if not current:
                stop_reason = "Order not found for this user"
            elif (
                float(current["amount"]) != amount
                or current["status"] != "delivered"
                or not current["eligible_for_refund"]
            ):
                stop_reason = (
                    "Order changed or is no longer eligible"
                )

            if stop_reason:
                audit_id, audit_hash = log_event_in_transaction(
                    conn=conn,
                    user_id=user_id,
                    tool_name="approve_refund",
                    inputs={"order_id": order_id, "amount": amount},
                    result_summary=f"Refund stopped: {stop_reason}",
                    tables_accessed=["orders", "audit_logs"],
                    records_accessed=[order_id],
                    decision="stopped",
                    reason=stop_reason,
                    confidence=1.0,
                    latency_ms=(time.perf_counter() - start) * 1000,
                )

                conn.commit()
                write_anchor(audit_id, audit_hash, key)
                return f"Refund stopped: {stop_reason}."

            result = conn.execute(
                """
                UPDATE orders
                SET status = 'refunded',
                    eligible_for_refund = 0
                WHERE order_id = ?
                  AND user_id = ?
                  AND status = 'delivered'
                  AND eligible_for_refund = 1
                  AND amount = ?
                """,
                (order_id, user_id, amount),
            )

            if result.rowcount != 1:
                reason = (
                    "Order changed, was already refunded, "
                    "or is no longer eligible"
                )

                audit_id, audit_hash = log_event_in_transaction(
                    conn=conn,
                    user_id=user_id,
                    tool_name="approve_refund",
                    inputs={"order_id": order_id, "amount": amount},
                    result_summary=f"Refund stopped: {reason}",
                    tables_accessed=["orders", "audit_logs"],
                    records_accessed=[order_id],
                    decision="stopped",
                    reason=reason,
                    confidence=1.0,
                    latency_ms=(time.perf_counter() - start) * 1000,
                )

                conn.commit()
                write_anchor(audit_id, audit_hash, key)
                return f"Refund stopped: {reason}."

            audit_id, audit_hash = log_event_in_transaction(
                conn=conn,
                user_id=user_id,
                tool_name="approve_refund",
                inputs={"order_id": order_id, "amount": amount},
                result_summary="Simulated refund completed",
                tables_accessed=["orders", "audit_logs"],
                records_accessed=[order_id],
                decision="approved",
                reason=(
                    "Human approved high-value refund"
                    if amount > REFUND_LIMIT
                    else "Eligible refund within automatic limit"
                ),
                confidence=1.0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )

            conn.commit()
            write_anchor(audit_id, audit_hash, key)

        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


    return f"Simulated refund successful for order {order_id}: Rs {amount:.2f}. No real payment was made."


def create_model():
    return ChatOpenAI(
        model=MODEL_NAME,
        base_url="https://api.groq.com/openai/v1",
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0,
    )


def build_agent(checkpointer):
    return create_react_agent(
        model=create_model(),
        tools=[search_policy, read_orders, approve_refund, delete_account],
        prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )


def main():
    initialize_database()
    with SqliteSaver.from_conn_string(str(CHECKPOINT_PATH)) as checkpointer:
        agent = build_agent(checkpointer)
        user_id = input("Demo user ID (try user_002): ").strip()
        request = input("Request (example: I want a refund for order 1002): ").strip()
        thread_id = f"refund-demo-{time.time_ns()}"
        config = {
    "configurable": {
        "thread_id": thread_id,
        "demo_user_id": user_id,
    }
}

        result = agent.invoke(
            {"messages": [{"role": "user", "content": f"Demo user ID: {user_id}. Customer request: {request}"}]},
            config=config,
        )

        if result.get("__interrupt__"):
            details = result["__interrupt__"][0].value
            print("\\nHUMAN APPROVAL REQUIRED")
            print(details.get("message", "Approval required"))
            print("The workflow is paused. Open the AuditPulse dashboard to approve or reject it.")
        else:
            print("\\nAGENT RESPONSE")
            print(result["messages"][-1].content)

    print("\\nAUDIT VERIFICATION")
    print(verify_audit_chain())


if __name__ == "__main__":
    main()
