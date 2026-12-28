
import time
from functools import wraps
from inspect import signature

from langgraph.types import interrupt

from audit_logger import log_event
from datetime import datetime, timezone

def guarded(
    *,
    action,
    permission_check,
    approval_required=None,
    approval_payload=None,
):
    """
    Guard an action with permission checks, optional human approval,
    and HMAC-protected audit logging through audit_logger.log_event.

    Callbacks:
      permission_check(bound, config) -> bool
      approval_required(bound, config) -> bool
      approval_payload(bound, config) -> dict
    """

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
                            value, (str, int, float, bool, list, dict, type(None))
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

            # 1. Permission check
            try:
                permitted = permission_check(bound, config)
            except Exception:
                permitted = False

            if not permitted:
                audit(
                    "denied",
                    f"{action} blocked by permission check",
                    "Permission check failed or raised an exception",
                )
                return f"Action blocked: permission denied for {action}."
            if action == "delete_account":
                thread_id = configurable.get("thread_id")

                if not thread_id:
                    audit(
                        "stopped",
                        "Account deletion stopped",
                        "Missing workflow thread ID",
                    )
                    return (
                        "Account deletion stopped: "
                        "missing workflow thread ID."
                    )

                from database import get_connection

                target_user_id = bound.arguments.get("target_user_id")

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
            # 2. Optional human approval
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

                audit(
                    "pending_approval",
                    f"{action} paused for human approval",
                    "Explicit reviewer approval required",
                )

                response = interrupt(payload)

                if not isinstance(response, dict) or response.get("approved") is not True:
                    audit(
                        "rejected",
                        f"{action} rejected",
                        "Human approval was not granted",
                    )
                    return f"Action cancelled: human approval denied for {action}."

            # 3. Execute the protected action
            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                audit(
                    "error",
                    f"{action} failed",
                    type(exc).__name__,
                )
                raise

            audit(
                "completed",
                f"{action} function returned",
                "Protected function executed; inspect its result for business success",
            )
            return result

        return wrapper

    return decorator
