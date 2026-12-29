
import secrets
from pathlib import Path
from typing import TypedDict

import audit_logger
import database
from delete_account import delete_account
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command


TEST_DIR = Path(__file__).resolve().parent / "test_interrupt_data"


class TestState(TypedDict, total=False):
    target_user_id: str
    result: str


def delete_node(state: TestState, config):
    result = delete_account.func(
        target_user_id=state["target_user_id"],
        config=config,
    )
    return {"result": result}


def main():
    TEST_DIR.mkdir(parents=True, exist_ok=True)

    # Isolate all database and security files from production.
    database.DB_PATH = TEST_DIR / "test.db"
    audit_logger.KEY_PATH = TEST_DIR / "test.key"
    audit_logger.ANCHOR_PATH = TEST_DIR / "test_anchor.json"
    audit_logger.LOCK_PATH = TEST_DIR / "test.lock"

    # Start with fresh test files.
    for path in (
        database.DB_PATH,
        audit_logger.KEY_PATH,
        audit_logger.ANCHOR_PATH,
        audit_logger.LOCK_PATH,
        TEST_DIR / "checkpoints.sqlite",
    ):
        if path.exists():
            path.unlink()

    audit_logger.KEY_PATH.write_bytes(secrets.token_bytes(32))
    database.initialize_database()

    builder = StateGraph(TestState)
    builder.add_node("delete_account", delete_node)
    builder.set_entry_point("delete_account")
    builder.add_edge("delete_account", END)

    config = {
        "configurable": {
            "thread_id": "real-interrupt-test",
            "demo_user_id": "user_001",
        }
    }

    with SqliteSaver.from_conn_string(
        str(TEST_DIR / "checkpoints.sqlite")
    ) as checkpointer:
        graph = builder.compile(checkpointer=checkpointer)

        # First invocation must pause at the real interrupt.
        paused = graph.invoke(
            {"target_user_id": "user_001"},
            config=config,
        )

        assert paused.get("__interrupt__"), (
            f"Expected a real LangGraph pause, got: {paused}"
        )

        with database.get_connection() as conn:
            status = conn.execute(
                "SELECT status FROM accounts WHERE user_id = ?",
                ("user_001",),
            ).fetchone()["status"]

            request = conn.execute(
                """
                SELECT status FROM pending_account_deletions
                WHERE thread_id = ?
                """,
                ("real-interrupt-test",),
            ).fetchone()

            events_before_resume = conn.execute(
                """
                SELECT decision, result_summary
                FROM audit_logs
                WHERE tool_name = 'guarded:delete_account'
                """
            ).fetchall()

        assert status == "active", (
            "Account changed before approval"
        )
        assert request is not None and request["status"] == "pending", (
            f"Expected pending approval, got: {request}"
        )

        assert any(
            row["decision"] == "pending_approval"
            for row in events_before_resume
        ), "Missing pending_approval audit event"

        assert not any(
            row["decision"] == "error"
            and "approval interrupted" in (row["result_summary"] or "").lower()
            for row in events_before_resume
        ), "Normal approval pause was incorrectly logged as an error"

        print("PASS: Real LangGraph interrupt paused for approval.")
        print("PASS: Pending approval was audited without a false error.")

        # Resume the same graph/thread with explicit approval.
        resumed = graph.invoke(
            Command(
                resume={
                    "approved": True,
                    "reviewer": "integration_test",
                    "reason": "Regression test approval",
                }
            ),
            config=config,
        )

        with database.get_connection() as conn:
            status = conn.execute(
                "SELECT status FROM accounts WHERE user_id = ?",
                ("user_001",),
            ).fetchone()["status"]

            request = conn.execute(
                """
                SELECT status FROM pending_account_deletions
                WHERE thread_id = ?
                """,
                ("real-interrupt-test",),
            ).fetchone()

        assert not resumed.get("__interrupt__"), (
            f"Graph unexpectedly paused again: {resumed}"
        )
        assert status == "deleted", f"Unexpected account status: {status}"
        assert request is not None and request["status"] == "approved", (
            f"Unexpected approval request: {request}"
        )

        valid, message = audit_logger.verify_audit_chain()
        assert valid, f"Audit verification failed: {message}"

        print("PASS: Approval resumed and account deletion completed.")
        print("PASS:", message)

    print("\nALL REAL INTERRUPT REGRESSION CHECKS PASSED.")
    print("Isolated test files:", TEST_DIR)


if __name__ == "__main__":
    main()
