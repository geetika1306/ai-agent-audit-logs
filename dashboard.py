
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
import time


from database import DB_PATH, get_connection, initialize_database
from audit_logger import verify_audit_chain, log_event
from agent import build_agent


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = BASE_DIR / "checkpoints.sqlite"

st.set_page_config(
    page_title="AuditPulse | AI Agent Control Center",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_THEME = st.get_option("theme.base") or "light"
PLOTLY_TEMPLATE = (
    "plotly_dark" if APP_THEME == "dark" else "plotly_white"
)

initialize_database()


# =========================================================
# THEME-AWARE STYLING
# =========================================================

st.markdown("""
<style>
.stApp {
    font-family: 'DM Sans', sans-serif;
}

.block-container {
    max-width: 1800px;
    padding: 1.2rem 2rem 2rem;
}

[data-testid="stSidebar"] {
    background: var(--secondary-background-color);
    border-right: 1px solid #88888835;
}

.brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 4px 18px;
    border-bottom: 1px solid #88888835;
    margin-bottom: 16px;
}

.brand-icon {
    background: var(--primary-color);
    color: white;
    width: 34px;
    height: 34px;
    border-radius: 6px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    font-weight: 800;
}

.brand-title {
    font-size: 17px;
    font-weight: 800;
    color: var(--text-color);
}

.brand-caption {
    font-size: 10px;
    color: var(--text-color);
    opacity: .65;
}

.nav-label {
    color: var(--text-color);
    opacity: .65;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: .1em;
    margin: 20px 8px 8px;
}

.crumb {
    font-size: 12px;
    color: var(--text-color);
    opacity: .65;
    margin-bottom: 12px;
}

.page-title {
    color: var(--text-color);
    font-size: 36px;
    font-weight: 800;
    letter-spacing: -.035em;
    margin: 0;
}

.page-desc {
    color: var(--text-color);
    opacity: .7;
    font-size: 14px;
    line-height: 1.6;
    margin: 8px 0 22px;
}

.panel {
    background: var(--secondary-background-color);
    border: 1px solid #88888835;
    border-radius: 9px;
    padding: 18px;
    margin-bottom: 12px;
}

.topbar {
    background: var(--secondary-background-color);
    border: 1px solid #88888835;
    border-radius: 8px;
    padding: 12px;
    margin-bottom: 12px;
}

.facet-heading {
    color: var(--text-color);
    opacity: .65;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: .08em;
    margin: 14px 0 7px;
}

.facet-row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    padding: 7px 0;
    font-size: 11px;
    border-bottom: 1px solid #88888825;
}

.status-good {
    display: inline-block;
    background: #16845b20;
    color: #28b77a;
    border: 1px solid #28b77a80;
    border-radius: 4px;
    padding: 5px 8px;
    font-size: 10px;
    font-weight: 800;
}

.status-bad {
    display: inline-block;
    background: #c6282820;
    color: #ff7777;
    border: 1px solid #ff777780;
    border-radius: 4px;
    padding: 5px 8px;
    font-size: 10px;
    font-weight: 800;
}

div[data-testid="stButton"] button {
    border-radius: 7px;
    font-weight: 650;
    min-height: 40px;
}

[data-testid="stDataFrame"] {
    border: 1px solid #88888835;
    border-radius: 8px;
    overflow: hidden;
}

hr {
    border-color: #88888835;
}

footer {
    visibility: hidden;
}
</style>
""", unsafe_allow_html=True)


# =========================================================
# DATABASE AND AUDIT HELPERS
# =========================================================

def load_logs():
    if not Path(DB_PATH).exists():
        return pd.DataFrame()

    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            "SELECT * FROM audit_logs ORDER BY id DESC",
            conn,
        )


def load_orders():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM orders ORDER BY order_id"
        ).fetchall()

    return pd.DataFrame([dict(row) for row in rows])


def load_pending_approvals():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT *
            FROM pending_approvals
            WHERE status = 'pending'
            ORDER BY created_at ASC
        """).fetchall()

    return [dict(row) for row in rows]
def load_pending_account_deletions():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT *
            FROM pending_account_deletions
            WHERE status = 'pending'
            ORDER BY created_at ASC
        """).fetchall()

    return [dict(row) for row in rows]

def page_header(section, title, description):
    st.markdown(
        f'<div class="crumb">{section}　›　{title}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<h1 class="page-title">{title}</h1>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="page-desc">{description}</div>',
        unsafe_allow_html=True,
    )


def classify_event(row):
    text = " ".join(
        str(row.get(col, "") or "")
        for col in ("decision", "result_summary", "reason")
    ).lower()

    if any(word in text for word in (
        "rejected", "denied", "error", "failed",
        "blocked", "ineligible", "pending approval"
    )):
        return "Flagged"

    return "OK"


def check_integrity():
    try:
        result = verify_audit_chain()

        if isinstance(result, tuple):
            return result[0], str(result[1])

        return bool(result), str(result)

    except Exception as exc:
        return False, str(exc)


# =========================================================
# HUMAN APPROVAL WORKFLOW
# =========================================================


def resolve_approval(item, approved, reviewer, reason):
    thread_id = item["thread_id"]
    now = datetime.now(timezone.utc).isoformat()

    # Prevent duplicate reviews
    with get_connection() as conn:
        changed = conn.execute(
            """
            UPDATE pending_approvals
            SET status = 'processing',
                reviewer = ?,
                reviewer_reason = ?
            WHERE thread_id = ? AND status = 'pending'
            """,
            (reviewer, reason, thread_id),
        ).rowcount

    if changed != 1:
        st.warning(
            "This request has already been handled. Refresh the page."
        )
        return

    try:
        config = {
            "configurable": {
                "thread_id": thread_id,
                "demo_user_id": item["user_id"],
            }
        }

        # Resume the paused LangGraph workflow
        with SqliteSaver.from_conn_string(
            str(CHECKPOINT_PATH)
        ) as checkpointer:
            agent = build_agent(checkpointer)

            result = agent.invoke(
                Command(
                    resume={
                        "approved": bool(approved),
                        "reviewer": reviewer,
                        "reason": reason,
                    }
                ),
                config=config,
            )

        print("RESUMED WORKFLOW RESULT:", result)

        refund_completed = False

        # Verify and update the actual SQLite order record
        with get_connection() as conn:
            order = conn.execute(
                """
                SELECT amount, status, eligible_for_refund
                FROM orders
                WHERE order_id = ? AND user_id = ?
                """,
                (item["order_id"], item["user_id"]),
            ).fetchone()

            print(
                "ORDER AFTER APPROVAL:",
                dict(order) if order else None,
            )

            if not order:
                raise RuntimeError("Order not found.")

            if approved:
                if (
                    order["status"] == "refunded"
                    and int(order["eligible_for_refund"]) == 0
                ):
                    refund_completed = True

                elif (
                    order["status"] == "delivered"
                    and int(order["eligible_for_refund"]) == 1
                    and float(order["amount"]) == float(item["amount"])
                ):
                    updated = conn.execute(
                        """
                        UPDATE orders
                        SET status = 'refunded',
                            eligible_for_refund = 0
                        WHERE order_id = ?
                          AND user_id = ?
                          AND amount = ?
                          AND status = 'delivered'
                          AND eligible_for_refund = 1
                        """,
                        (
                            item["order_id"],
                            item["user_id"],
                            item["amount"],
                        ),
                    ).rowcount

                    refund_completed = updated == 1

                if not refund_completed:
                    raise RuntimeError(
                        "Refund could not be verified. "
                        "Check the order status and workflow checkpoint."
                    )

        final_status = "approved" if approved else "rejected"

        if approved:
            response_text = (
                f"Simulated refund completed for order "
                f"{item['order_id']}. No real payment was made."
            )
        else:
            response_text = (
                f"Refund request for order "
                f"{item['order_id']} was rejected."
            )

        # Finalize the current request
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE pending_approvals
                SET status = ?,
                    reviewed_at = ?,
                    reviewer = ?,
                    reviewer_reason = ?
                WHERE thread_id = ?
                """,
                (
                    final_status,
                    now,
                    reviewer,
                    reason,
                    thread_id,
                ),
            )

            # Automatically close duplicate requests only
            # after a refund has been successfully verified.
            if approved and refund_completed:
                duplicate_reason = (
                    f"Duplicate request closed automatically: "
                    f"order {item['order_id']} was already refunded."
                )

                conn.execute(
                    """
                    UPDATE pending_approvals
                    SET status = 'rejected',
                        reviewed_at = ?,
                        reviewer = ?,
                        reviewer_reason = ?
                    WHERE order_id = ?
                      AND user_id = ?
                      AND thread_id != ?
                      AND status IN ('pending', 'processing')
                    """,
                    (
                        now,
                        "system",
                        duplicate_reason,
                        item["order_id"],
                        item["user_id"],
                        thread_id,
                    ),
                )

        # Record the current decision in the audit trail
        log_event(
            user_id=item["user_id"],
            tool_name="human_approval_dashboard",
            inputs={
                "thread_id": thread_id,
                "order_id": item["order_id"],
                "amount": item["amount"],
                "reviewer": reviewer,
                "reviewer_reason": reason,
            },
            result_summary=response_text,
            tables_accessed=[
                "pending_approvals",
                "orders",
            ],
            records_accessed=[item["order_id"]],
            decision=final_status,
            reason=reason or f"Refund {final_status} by reviewer",
            confidence=1.0,
            latency_ms=0,
        )

        st.session_state["approval_result"] = (
            final_status,
            item["order_id"],
        )

        st.success(response_text)

        if approved and refund_completed:
            st.info(
                "Any duplicate pending requests for this order "
                "and user have been closed automatically."
            )

    except Exception as exc:
        # Restore the current request if completion failed
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE pending_approvals
                SET status = 'pending'
                WHERE thread_id = ? AND status = 'processing'
                """,
                (thread_id,),
            )

        st.error(f"Could not complete approval safely: {exc}")

# =========================================================
# LOAD DATA
# =========================================================

logs = load_logs()
orders = load_orders()

if not logs.empty:
    logs["event_status"] = logs.apply(classify_event, axis=1)

    for column in (
        "tool_name", "user_id", "decision",
        "reason", "result_summary"
    ):
        if column in logs.columns:
            logs[column] = logs[column].fillna("").astype(str)


# =========================================================
# SIDEBAR NAVIGATION
# =========================================================

with st.sidebar:
    st.markdown("""
    <div class="brand">
        <div class="brand-icon">✓</div>
        <div>
            <div class="brand-title">AuditPulse</div>
            <div class="brand-caption">AI AGENT CONTROL CENTER</div>
        </div>
    </div>
    <div style="background:var(--secondary-background-color);
                border:1px solid #88888835;border-radius:8px;
                padding:13px;margin-bottom:16px">
        <b>🟦 Refund Agent</b><br>
        <span style="font-size:11px;opacity:.7">
            Local workspace · FY2026
        </span>
    </div>
    """, unsafe_allow_html=True)

    st.markdown(
        '<div class="nav-label">WORKSPACE</div>',
        unsafe_allow_html=True,
    )

    
    pages = [
        "Overview",
        "Agents",
        "Controls",
        "Testing",
        "Evidence",
        "Findings",
        "Library",
        "Settings",
    ]

    evidence_pages = [
        "Evidence explorer",
        "Audit log",
        "Human approvals",
    ]

    params = st.query_params

    saved_nav = params.get("page", "Overview")
    saved_evidence = params.get("evidence", "Audit log")

    if saved_nav not in pages:
        saved_nav = "Overview"

    if saved_evidence not in evidence_pages:
        saved_evidence = "Audit log"

    nav = st.radio(
        "Workspace",
        pages,
        index=pages.index(saved_nav),
        label_visibility="collapsed",
        key="workspace_navigation",
    )

    evidence_page = st.radio(
        "Evidence",
        evidence_pages,
        index=evidence_pages.index(saved_evidence),
        label_visibility="collapsed",
        key="evidence_navigation",
    )

    st.query_params["page"] = nav
    st.query_params["evidence"] = evidence_page
    st.divider()
    st.caption("⚙ Local workspace")
    st.caption("AuditPulse · Refund workflow demo")

# =========================================================
# TOP BAR
# =========================================================

top_left, top_right = st.columns([7, 2])

with top_left:
    st.markdown(
        '<div style="font-size:12px;opacity:.75">'
        '● FY2026 · Q4</div>',
        unsafe_allow_html=True,
    )

with top_right:
    st.markdown(
        '<div style="text-align:right;font-size:12px;'
        'opacity:.75">◉ Admin reviewer</div>',
        unsafe_allow_html=True,
    )


# =========================================================
# OVERVIEW
# =========================================================

if nav == "Overview":
    page_header(
        "Workspace",
        "Overview",
        "Monitor refund workflows, audit integrity and recent activity.",
    )

    pending_count = len(load_pending_approvals())
    chain_ok, chain_message = check_integrity()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Audit events", len(logs))
    c2.metric("Orders tracked", len(orders))
    c3.metric("Pending approvals", pending_count)
    c4.metric(
        "Audit chain",
        "Verified" if chain_ok else "Check needed",
    )

    st.subheader("Recent activity")

    if logs.empty:
        st.info("No audit events recorded yet.")
    else:
        columns = [
            c for c in [
                "timestamp", "user_id", "tool_name",
                "decision", "result_summary"
            ] if c in logs.columns
        ]

        st.dataframe(
            logs[columns].head(10),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Orders")

    if not orders.empty:
        st.dataframe(
            orders,
            use_container_width=True,
            hide_index=True,
        )


# =========================================================
# AGENTS
# =========================================================

elif nav == "Agents":
    page_header(
        "Workspace",
        "Agents",
        "Inspect the refund agent and its recorded tool activity.",
    )

    tool_count = (
        logs["tool_name"].nunique()
        if not logs.empty and "tool_name" in logs.columns
        else 0
    )

    a, b, c = st.columns(3)
    a.metric("Configured agent", "Refund Agent")
    b.metric("Tool types observed", tool_count)
    c.metric("Recorded events", len(logs))

    st.subheader("Tool activity")

    if logs.empty:
        st.info("No tool activity recorded yet.")
    elif "tool_name" in logs.columns:
        usage = (
            logs["tool_name"]
            .value_counts()
            .rename_axis("Tool")
            .reset_index(name="Calls")
        )

        st.dataframe(
            usage,
            use_container_width=True,
            hide_index=True,
        )

        fig = px.bar(
            usage,
            x="Tool",
            y="Calls",
            template=PLOTLY_TEMPLATE,
        )

        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)


# =========================================================
# CONTROLS
# =========================================================

elif nav == "Controls":
    page_header(
        "Workspace",
        "Controls",
        "Review the safeguards configured for refund processing.",
    )

    controls = [
        (
            "High-value refund review",
            "Refunds above ₹5,000 require human approval.",
        ),
        (
            "Refund eligibility",
            "Already-refunded or ineligible orders should be blocked.",
        ),
        (
            "Audit integrity",
            "The hash-chain verifier checks audit record integrity.",
        ),
        (
            "Append-only audit records",
            "Database triggers are intended to prevent audit edits.",
        ),
        (
            "Simulated payments",
            "This demo does not issue real payments.",
        ),
    ]

    for title, description in controls:
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(description)

    st.info(
        "These controls describe the project configuration. "
        "They are not an independent security certification."
    )


# =========================================================
# TESTING
# =========================================================


elif nav == "Testing":
    page_header(
        "Workspace",
        "AI Refund Tester",
        "Submit a simulated refund request to the AI agent and review its decision.",
    )

    st.info(
        "Testing uses the online dashboard database. "
        "Refunds above ₹5,000 require human approval. No real payment is made."
    )

    st.subheader("Submit a refund request")

    with st.form("ai_refund_test_form"):
        order_id = st.text_input(
            "Order ID",
            placeholder="e.g. 1002",
        ).strip()

        user_id = st.text_input(
            "User ID",
            placeholder="e.g. user_002",
        ).strip()

        request = st.text_area(
            "Request to the AI agent",
            value="Check this order and process a refund if eligible.",
        )

        submitted = st.form_submit_button(
            "Run AI Refund Agent",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not order_id or not user_id or not request.strip():
            st.error("Enter the order ID, user ID, and request.")
        else:
            with get_connection() as conn:
                order = conn.execute(
                    """
                    SELECT order_id, user_id, amount, status,
                           eligible_for_refund
                    FROM orders
                    WHERE order_id = ? AND user_id = ?
                    """,
                    (order_id, user_id),
                ).fetchone()

            if not order:
                st.error(
                    "Order not found for this user in the online database."
                )
            else:
                st.subheader("Order verification")
                st.json(dict(order))

                thread_id = f"dashboard-test-{time.time_ns()}"
                config = {
                    "configurable": {
                        "thread_id": thread_id,
                        "demo_user_id": user_id,
                    }
                }

                try:
                    with st.spinner("AI agent is processing your request..."):
                        with SqliteSaver.from_conn_string(
                            str(CHECKPOINT_PATH)
                        ) as checkpointer:
                            agent = build_agent(checkpointer)
                            result = agent.invoke(
                                {
                                    "messages": [
                                        {
                                            "role": "user",
                                            "content": request.strip()
                                            + f"\nOrder ID: {order_id}"
                                            + f"\nUser ID: {user_id}",
                                        }
                                    ]
                                },
                                config=config,
                            )

                    st.subheader("AI Agent Result")

                    if result.get("__interrupt__"):
                        st.warning(
                            "Human approval is required. "
                            "Open Evidence → Human approvals to review it."
                        )
                        st.code(thread_id, language="text")
                    else:
                        messages = result.get("messages", [])
                        if messages:
                            st.write(messages[-1].content)
                        else:
                            st.json(result)

                    st.caption(f"Test workflow ID: {thread_id}")

                except Exception as exc:
                    st.error(f"Agent test failed: {exc}")

    st.divider()
    st.subheader("Audit integrity")

    if st.button("Run audit integrity test"):
        ok, message = check_integrity()
        if ok:
            st.success(message)
        else:
            st.error(message)

    current_logs = load_logs()
    if not current_logs.empty:
        st.subheader("Recent events")
        st.dataframe(
            current_logs.head(20),
            use_container_width=True,
            hide_index=True,
        )

# =========================================================
# HUMAN APPROVALS
# =========================================================

elif nav == "Evidence" and evidence_page == "Human approvals":
    page_header(
        "Evidence",
        "Human approvals",
        "Review pending simulated refunds and record your decision.",
    )

    reviewer = st.text_input(
        "Reviewer name / ID",
        value="admin_reviewer",
        key="approval_reviewer",
    )

    pending = load_pending_approvals()

    st.metric("Pending requests", len(pending))

    if not pending:
        st.success("No refunds are waiting for review.")

    for item in pending:
        with st.container(border=True):
            st.subheader(
                f"Order {item['order_id']} · "
                f"₹{float(item['amount']):,.2f}"
            )

            st.write(f"User ID: `{item['user_id']}`")
            st.write(f"Request ID: `{item['thread_id']}`")
            st.write(f"Submitted: {item['created_at']}")

            reason = st.text_input(
                "Review note",
                value="Verified order and refund eligibility",
                key=f"approval_reason_{item['thread_id']}",
            )

            approve_col, reject_col = st.columns(2)

            with approve_col:
                if st.button(
                    "✓ Approve refund",
                    key=f"approve_{item['thread_id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    if not reviewer.strip():
                        st.error("Enter a reviewer name.")
                    else:
                        resolve_approval(
                            item,
                            True,
                            reviewer.strip(),
                            reason.strip(),
                        )
                        st.rerun()

            with reject_col:
                if st.button(
                    "✕ Reject refund",
                    key=f"reject_{item['thread_id']}",
                    use_container_width=True,
                ):
                    if not reviewer.strip():
                        st.error("Enter a reviewer name.")
                    else:
                        resolve_approval(
                            item,
                            False,
                            reviewer.strip(),
                            reason.strip(),
                        )
                        st.rerun()

# ACCOUNT DELETION APPROVALS

    st.divider()
    st.subheader("Account deletion approvals")

    with get_connection() as conn:
        deletion_requests = conn.execute("""
            SELECT *
            FROM pending_account_deletions
            WHERE status = 'pending'
            ORDER BY created_at ASC
        """).fetchall()

    deletion_requests = [
        dict(row) for row in deletion_requests
    ]

    if not deletion_requests:
        st.info("No account deletions are waiting for review.")

    for item in deletion_requests:
        with st.container(border=True):
            st.write(f"**Account:** {item['user_id']}")
            st.caption(f"Request ID: {item['thread_id']}")
            st.caption(f"Submitted: {item['created_at']}")

            deletion_reason = st.text_input(
                "Review note",
                value="Verified account deletion request",
                key=f"delete_reason_{item['thread_id']}",
            )

            approve_col, reject_col = st.columns(2)

            with approve_col:
                approve_deletion = st.button(
                    "Approve deletion",
                    key=f"approve_delete_{item['thread_id']}",
                    type="primary",
                    use_container_width=True,
                )

            with reject_col:
                reject_deletion = st.button(
                    "Reject deletion",
                    key=f"reject_delete_{item['thread_id']}",
                    use_container_width=True,
                )

            if approve_deletion or reject_deletion:
                if not reviewer.strip():
                    st.error("Enter a reviewer name.")
                else:
                    approved = approve_deletion

                    try:
                        with SqliteSaver.from_conn_string(
                            str(CHECKPOINT_PATH)
                        ) as checkpointer:
                            agent = build_agent(checkpointer)

                            result = agent.invoke(
                                Command(
                                    resume={
                                        "approved": approved,
                                        "reviewer": reviewer.strip(),
                                        "reason": deletion_reason.strip(),
                                    }
                                ),
                                config={
                                    "configurable": {
                                        "thread_id": item["thread_id"],
                                        "demo_user_id": item["user_id"],
                                    }
                                },
                            )

                        with get_connection() as conn:
                            conn.execute("""
                                UPDATE pending_account_deletions
                                SET status = ?,
                                    reviewed_at = ?,
                                    reviewer = ?,
                                    reviewer_reason = ?
                                WHERE thread_id = ?
                                  AND status = 'pending'
                            """, (
                                "approved" if approved else "rejected",
                                datetime.now(timezone.utc).isoformat(),
                                reviewer.strip(),
                                deletion_reason.strip(),
                                item["thread_id"],
                            ))

                        st.success(
                            "Account deletion approved."
                            if approved
                            else "Account deletion rejected."
                        )
                        st.rerun()

                    except Exception as exc:
                        st.error(f"Could not resolve request: {exc}")
# =========================================================
# EVIDENCE EXPLORER
# =========================================================

elif nav == "Evidence" and evidence_page == "Evidence explorer":
    page_header(
        "Evidence",
        "Evidence explorer",
        "Search and inspect the evidence collected by your agent.",
    )

    if logs.empty:
        st.info("No evidence records found.")
    else:
        search = st.text_input(
            "Search evidence",
            placeholder="Search users, tools, decisions or events...",
        )

        filtered = logs.copy()

        if search.strip():
            searchable = [
                c for c in [
                    "user_id", "tool_name", "decision",
                    "reason", "result_summary"
                ] if c in filtered.columns
            ]

            text_blob = (
                filtered[searchable]
                .fillna("")
                .astype(str)
                .agg(" ".join, axis=1)
            )

            filtered = filtered[
                text_blob.str.contains(
                    search.strip(),
                    case=False,
                    na=False,
                )
            ]

        st.write(f"**{len(filtered)} records found**")

        st.dataframe(
            filtered,
            use_container_width=True,
            hide_index=True,
        )


# =========================================================
# AUDIT LOG
# =========================================================

elif nav == "Evidence" and evidence_page == "Audit log":
    page_header(
        "Evidence",
        "Audit log",
        "Every system read, tool call, decision and escalation. "
        "Append-only: search is a view, never an edit.",
    )

    if logs.empty:
        st.warning("No audit records found. Run python agent.py first.")
        st.stop()

    chain_ok, chain_message = check_integrity()

    search_col, period_col, export_col = st.columns([4, 1.5, 1.2])

    with search_col:
        query = st.text_input(
            "Search audit events",
            placeholder="Search tools, users, decisions or events...",
            label_visibility="collapsed",
        )

    with period_col:
        period = st.selectbox(
            "Time period",
            ["Last 30 days", "Last 7 days", "All time"],
            label_visibility="collapsed",
        )

    with export_col:
        csv_data = logs.to_csv(index=False).encode("utf-8")

        st.download_button(
            "↓ Export CSV",
            data=csv_data,
            file_name="audit_log.csv",
            mime="text/csv",
            use_container_width=True,
        )

    badge_class = "status-good" if chain_ok else "status-bad"
    badge_text = (
        "✓ CHAIN VERIFIED"
        if chain_ok
        else "⚠ CHAIN CHECK FAILED"
    )

    st.markdown(
        f'<div class="topbar">'
        f'<b>AUDIT LOG</b>　'
        f'<span class="{badge_class}">{badge_text}</span>'
        f'<br><span style="font-size:11px;opacity:.7">'
        f'{chain_message}</span></div>',
        unsafe_allow_html=True,
    )

    filtered = logs.copy()

    if "timestamp" in filtered.columns:
        filtered["_parsed_time"] = pd.to_datetime(
            filtered["timestamp"],
            errors="coerce",
            utc=True,
        )

        if period != "All time":
            days = 7 if period == "Last 7 days" else 30
            cutoff = (
                pd.Timestamp.now(tz="UTC")
                - pd.Timedelta(days=days)
            )

            filtered = filtered[
                filtered["_parsed_time"] >= cutoff
            ]

    if query.strip():
        searchable = [
            c for c in [
                "user_id", "tool_name", "decision",
                "reason", "result_summary"
            ] if c in filtered.columns
        ]

        text_blob = (
            filtered[searchable]
            .fillna("")
            .astype(str)
            .agg(" ".join, axis=1)
        )

        filtered = filtered[
            text_blob.str.contains(
                query.strip(),
                case=False,
                na=False,
            )
        ]

    st.markdown(
        f"**{len(filtered)} events** of {len(logs)} total"
        "　 · 🟢 OK　 🟠 Flagged / denied / error"
    )

    if not filtered.empty and "timestamp" in filtered.columns:
        chart_data = filtered.copy()

        chart_data["_parsed_time"] = pd.to_datetime(
            chart_data["timestamp"],
            errors="coerce",
            utc=True,
        )

        chart_data = chart_data.dropna(subset=["_parsed_time"])

        if not chart_data.empty:
            chart_data["Time"] = (
                chart_data["_parsed_time"]
                .dt.strftime("%m-%d %H:%M")
            )

            chart_data = (
                chart_data.groupby("Time", sort=False)
                .size()
                .reset_index(name="Events")
                .tail(40)
            )

            fig = px.bar(
                chart_data,
                x="Time",
                y="Events",
                template=PLOTLY_TEMPLATE,
            )

            fig.update_layout(
                height=130,
                margin=dict(l=5, r=5, t=5, b=5),
                showlegend=False,
                xaxis_title=None,
                yaxis_title=None,
            )

            st.plotly_chart(
                fig,
                use_container_width=True,
                config={"displayModeBar": False},
            )

    facet_col, table_col = st.columns([1.1, 4.5], gap="medium")

    with facet_col:
        st.markdown('<div class="panel">', unsafe_allow_html=True)

        st.markdown(
            '<div class="facet-heading">AGENT / TOOL</div>',
            unsafe_allow_html=True,
        )

        if "tool_name" in filtered.columns:
            for name, count in filtered["tool_name"].value_counts().head(7).items():
                st.markdown(
                    f'<div class="facet-row"><span>{name}</span>'
                    f'<span>{count}</span></div>',
                    unsafe_allow_html=True,
                )

        st.markdown(
            '<div class="facet-heading">EVENT STATUS</div>',
            unsafe_allow_html=True,
        )

        filtered = filtered.copy()
        filtered["Status"] = filtered.apply(classify_event, axis=1)

        for name, count in filtered["Status"].value_counts().items():
            st.markdown(
                f'<div class="facet-row"><span>{name}</span>'
                f'<span>{count}</span></div>',
                unsafe_allow_html=True,
            )

        st.markdown("</div>", unsafe_allow_html=True)

    with table_col:
        st.subheader("Audit events")

        display_columns = [
            c for c in [
                "id", "timestamp", "tool_name",
                "decision", "result_summary", "latency_ms"
            ] if c in filtered.columns
        ]

        display = filtered[display_columns].copy()

        display.rename(columns={
            "id": "ID",
            "timestamp": "TIME (UTC)",
            "tool_name": "AGENT / TOOL",
            "decision": "KIND",
            "result_summary": "EVENT",
            "latency_ms": "LATENCY",
        }, inplace=True)

        if "EVENT" in display.columns:
            display["EVENT"] = (
                display["EVENT"].astype(str).str.slice(0, 150)
            )

        st.dataframe(
            display,
            use_container_width=True,
            hide_index=True,
            height=420,
        )

        with st.expander("Inspect an audit event"):
            if "id" in filtered.columns:
                selected_id = st.selectbox(
                    "Event ID",
                    filtered["id"].tolist(),
                )

                row = filtered[
                    filtered["id"] == selected_id
                ].iloc[0]

                for column in (
                    "user_id", "tool_name", "decision",
                    "reason", "result_summary", "inputs",
                    "previous_hash", "entry_hash"
                ):
                    if column in row.index:
                        st.markdown(f"**{column.replace('_', ' ').title()}**")
                        st.write(str(row[column]))


# =========================================================
# FINDINGS
# =========================================================

elif nav == "Findings":
    page_header(
        "Workspace",
        "Findings",
        "Inspect events that may need additional review.",
    )

    if logs.empty:
        st.info("No audit events available.")
    else:
        flagged = logs[
            logs.apply(classify_event, axis=1) == "Flagged"
        ]

        c1, c2 = st.columns(2)
        c1.metric("Flagged events", len(flagged))
        c2.metric("Total audit events", len(logs))

        if flagged.empty:
            st.success("No potentially flagged events found.")
        else:
            st.dataframe(
                flagged,
                use_container_width=True,
                hide_index=True,
            )


# =========================================================
# LIBRARY
# =========================================================

elif nav == "Library":
    page_header(
        "Workspace",
        "Library",
        "Export audit records for reports and project demonstrations.",
    )

    if logs.empty:
        st.info("No audit records available to export.")
    else:
        csv_data = logs.to_csv(index=False).encode("utf-8")

        st.download_button(
            "↓ Download audit records",
            data=csv_data,
            file_name="audit_records.csv",
            mime="text/csv",
            type="primary",
        )

        st.subheader("Available evidence")
        st.write(f"Audit records: {len(logs)}")
        st.write(f"Orders: {len(orders)}")


# =========================================================
# SETTINGS
# =========================================================

elif nav == "Settings":
    page_header(
        "Workspace",
        "Settings",
        "Local project configuration.",
    )

    st.markdown("### Database")
    st.code(str(DB_PATH))

    st.markdown("### Workflow checkpoints")
    st.code(str(CHECKPOINT_PATH))

    st.markdown("### Application")
    st.write("Theme:", APP_THEME)
    st.write("Dashboard: AuditPulse")
    st.caption("API keys are not displayed on this page.")
