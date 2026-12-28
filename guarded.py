
import time
from functools import wraps
from inspect import signature
from datetime import datetime, timezone

from langgraph.types import interrupt
from audit_logger import log_event


def guarded(
    *,
    action,
    permission_check,
    approval_required=None,
    approval_payload=None,
):
    """Guard actions with permission checks, approval, and HMAC audit logs."""

    def decorator(func):
        sig = signature(func)

        @wraps(func)
        def wrapper(*args, **kwargs):
            started = time.perf_counter()
            bound = sig.bind_partial(*args, **kwargs)
            bound.apply_defaults()

            config = bound.arguments.get("config") or {}
            configurable = config.get("configurable", {})
            user_id = configurable.get("demo_user_id", "unknown")

            def audit(decision, summary, reason):
                log_event(
                    user_id=user_id,
                    tool_name=f"guarded:{action}",
                    inputs={
                        key: value
                        for key, value in bound.arguments.items()
                        if key != "config"
                        and isinstance(
                            value,
                            (str, int, float, bool, list, dict, type(None)),
                        )
                    },
                    result_summary=summary,
                    tables_accessed=[],
                    records_accessed=[],
                    decision=decision,
                    reason=reason,
                    confidence=1.0,
                    latency_ms=(time.perf_counter() - started) * 1000,
                )

            try:
                permitted = permission_check(bound, config)
            except Exception as exc:
                audit("denied", f"{action} permission check failed",
                      type(exc).__name__)
                return f"Action blocked: permission denied for {action}."

            if not permitted:
                audit("denied", f"{action} blocked",
                      "Permission check failed")
                return f"Action blocked: permission denied for {action}."

            thread_id = configurable.get("thread_id")
            target_user_id = bound.arguments.get("target_user_id")

            if action == "delete_account":
                if not thread_id:
                    audit("stopped", "Account deletion stopped",
                          "Missing workflow thread ID")
                    return "Account deletion stopped: missing workflow thread ID."

                from database import get_connection

                with get_connection() as conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO pending_account_deletions
                        (thread_id, user_id, status, created_at)
                        VALUES (?, ?, 'pending', ?)
                        """,
                        (
                            thread_id,
                            target_user_id,
                            datetime.now(timezone.utc).isoformat(),
                        ),
                    )

                    request = conn.execute(
                        """
                        SELECT user_id, status
                        FROM pending_account_deletions
                        WHERE thread_id = ?
                        """,
                        (thread_id,),
                    ).fetchone()

                    if not request or request["user_id"] != target_user_id:
                        audit("denied", "Deletion request conflict",
                              "Thread ID belongs to a different request")
                        return "Account deletion blocked: request conflict."

                    if request["status"] != "pending":
                        audit("stopped", "Deletion request is not pending",
                              f"Current request status: {request['status']}")
                        return "Account deletion stopped: request is not pending."

            if approval_required and approval_required(bound, config):
                payload = (
                    approval_payload(bound, config)
                    if approval_payload
                    else {
                        "type": "guarded_approval",
                        "action": action,
                        "user_id": user_id,
                        "message": f"Approve action: {action}?",
                    }
                )

                audit("pending_approval", f"{action} awaits approval",
                      "Explicit human approval required")

                try:
                    response = interrupt(payload)
                except Exception as exc:
                    audit("error", f"{action} approval interrupted",
                          type(exc).__name__)
                    raise

                approved = (
                    isinstance(response, dict)
                    and response.get("approved") is True
                )

                if action == "delete_account":
                    from database import get_connection

                    with get_connection() as conn:
                        conn.execute(
                            """
                            UPDATE pending_account_deletions
                            SET status = ?, reviewed_at = ?,
                                reviewer = ?, reviewer_reason = ?
                            WHERE thread_id = ? AND status = 'pending'
                            """,
                            (
                                "approved" if approved else "rejected",
                                datetime.now(timezone.utc).isoformat(),
                                str(response.get("reviewer", "human"))
                                if isinstance(response, dict) else "human",
                                str(response.get("reason", ""))
                                if isinstance(response, dict) else "",
                                thread_id,
                            ),
                        )

                if not approved:
                    audit("rejected", f"{action} rejected",
                          "Human approval was not granted")
                    return f"Action cancelled: human approval denied for {action}."

            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                audit("error", f"{action} execution failed",
                      type(exc).__name__)
                raise

            success = (
                isinstance(result, str)
                and (
                    result.startswith("Demo account ")
                    and " marked as deleted." in result
                )
            ) if action == "delete_account" else True

            audit(
                "completed" if success else "failed",
                f"{action} execution result",
                "Protected action succeeded" if success
                else "Protected function returned a failure result",
            )

            return result

        return wrapper

    return decorator
