# AuditPulse — AI Agent with Secure Audit Logging

AuditPulse is a security-focused AI agent that executes controlled operations through guarded tools, enforces permission checks, supports human approval, and records actions in a tamper-evident audit log.

The project demonstrates how AI agents can be made more accountable through tool-level safeguards, transaction handling, HMAC-protected audit records, and human-in-the-loop decisions.

## Key Features

- **Guarded tool execution:** Controls access to sensitive operations using permission checks.
- **Human-in-the-loop approval:** Pauses sensitive actions until an authorized reviewer approves or denies them.
- **Tamper-evident audit logging:** Uses HMAC-SHA256 signatures and hash chaining to detect unauthorized modifications.
- **External audit anchoring:** Maintains an external anchor to help detect changes to the audit history.
- **Transactional refund processing:** Uses SQLite transactions and order-state validation to help prevent duplicate refunds.
- **Ownership and eligibility checks:** Rejects refunds for orders belonging to another user or orders that are ineligible.
- **Audit verification:** Checks audit-record integrity and reports verification results.
- **Interactive dashboard:** Provides a Streamlit interface for inspecting audit records and reviewing pending approvals.
- **Regression testing:** Includes tests for refund validation, duplicate requests, tampering, dashboard behavior, and approval workflows.

## Architecture

```text
User Request
     |
     v
AI Agent (LangGraph / Groq)
     |
     v
Guarded Tool (@guarded)
     |
     +--> Permission and Eligibility Checks
     |
     +--> Human Approval (when required)
     |
     v
SQLite Transaction
     |
     v
Controlled Operation
     |
     v
HMAC-Protected Audit Logger
     |
     +--> Hash Chain
     |
     +--> External Anchor
     |
     v
AuditPulse Streamlit Dashboard
```

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| AI model integration | Groq |
| Agent orchestration | LangChain and LangGraph |
| Database | SQLite |
| Dashboard | Streamlit |
| Audit integrity | HMAC-SHA256 and hash chaining |
| Testing | `unittest` and regression scripts |

## Project Structure

```text
ai-agent-audit-logs/
│
├── agent.py
├── audit_logger.py
├── database.py
├── dashboard.py
├── guarded.py
├── delete_account.py
├── setup_audit_security.py
├── requirements.txt
├── .env
├── .gitignore
│
├── tests/
│   ├── __init__.py
│   ├── guard_test.py
│   ├── real_guard_refund_test.py
│   ├── tamper_test.py
│   ├── test_audit.py
│   ├── test_real_delete.py
│   ├── test_real_interrupt.py
│   ├── test_dashboard_approval.py
│   ├── test_dashboard_approval_behavior.py
│   └── benchmark_results/
│
└── audit.db
```

*The structure shows the main files and tests; your local repository may contain additional files or generated artifacts.*

## Platform Requirements

**Currently supported platform: Windows.**

The project uses Windows-specific functionality, including `msvcrt` and the `APPDATA` environment variable. Linux and macOS are not supported without adapting those parts of the implementation.

Requirements:

- Windows 10 or Windows 11
- Python version compatible with the installed dependencies
- Git
- A Groq API key
- PowerShell or Windows Terminal

## Installation and Setup

### 1. Clone the repository

```powershell
git clone https://github.com/geetika1306/ai-agent-audit-logs.git
cd ai-agent-audit-logs
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run this command in the current terminal and retry:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root and add your Groq API key:

```env
GROQ_API_KEY=your_groq_api_key
```

Replace the placeholder with your own key. Never commit `.env` or expose API keys in source code, screenshots, logs, or public repositories.

### 5. Initialize audit security

Run the security setup script before launching the application:

```powershell
python setup_audit_security.py
```

This step is part of the fresh-install workflow because the project requires its audit-security configuration to be initialized before security-sensitive operations can run.

Keep any generated secret keys and security configuration protected. Do not commit them to Git or regenerate them casually for an existing database, as doing so may prevent verification of previously signed records.

## Running AuditPulse

### Start the AI agent

```powershell
python agent.py
```

Follow the prompts to interact with the agent.

### Start the dashboard

Open a second PowerShell terminal, activate the same virtual environment, and run:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run dashboard.py
```

Open the local URL printed in the terminal, usually:

```text
http://localhost:8501
```

The dashboard allows you to inspect audit information and, where configured, review pending human approvals.

## Audit Verification

Use the audit verification functionality provided by the project to check the integrity of recorded events.

The audit system is designed to detect changes to signed audit records and inconsistencies in the hash chain. Verification output should be reviewed before relying on the records.

To run the audit verification script used during testing:

```powershell
python tests/test_audit.py
```

**Important:** This script may operate on the configured project database. Review its setup before running it against important data. Use isolated test databases for regression and tampering tests.

## Security Testing

Run the guard test as a Python module:

```powershell
python -m tests.guard_test
```

The `tests` directory must contain `__init__.py` for this module invocation.

Run the discovered unit tests:

```powershell
python -m unittest discover -s tests -v
```

Run the refund regression and tampering checks:

```powershell
python tests/real_guard_refund_test.py
```

Run the real LangGraph interrupt regression test:

```powershell
python tests/test_real_interrupt.py
```

Run the audit verification test:

```powershell
python tests/test_audit.py
```

Run the remaining test scripts individually when required:

```powershell
python tests/tamper_test.py
python tests/test_real_delete.py
```

Run a test only after checking whether it modifies a database or other project data. Prefer isolated test databases and test secrets for security regression testing.

## Latest Verified Test Results

The following results reflect test output obtained during development. They are not a claim that every test script has been executed successfully in every environment.

| Test | Result |
|---|---|
| Dashboard unit tests | 5/5 passed |
| Refund regression and tampering checks | 8/8 passed |
| Real LangGraph interrupt regression | Passed |
| Production audit-chain verification | 105 HMAC-protected records verified with external anchor |

### Refund regression coverage

The refund regression checks covered:

- Rejecting an order belonging to another user.
- Rejecting an order that has already been refunded.
- Rejecting an ineligible order.
- Denying an unapproved high-value refund.
- Successfully processing an eligible low-value refund.
- Processing a high-value refund after approval.
- Rejecting a duplicate refund attempt.
- Detecting an audit-record tampering attempt.

The duplicate-refund regression confirmed that the first request succeeded and the subsequent request was rejected because the order was no longer in the delivered state.

The tampering regression detected an HMAC mismatch in the isolated test database.

### Human approval regression

The real LangGraph interrupt regression confirmed that:

- The operation paused for approval.
- The pending approval was audited without a false error.
- The workflow resumed after approval.
- The account-deletion operation completed.
- Three HMAC-protected audit records and the external anchor were verified.

### Audit-chain verification

The latest production audit-database verification reported 105 HMAC-protected audit records and a valid external anchor.

This result applies to the database and security configuration used during that run; it is not a guarantee about other databases or future executions.

## Security Design

### Guarded execution

Sensitive operations are wrapped in a guard that can enforce permissions, validation, and approval requirements before execution.

### Human approval

Operations requiring approval pause until a reviewer makes a decision. Approval should be restricted to authorized reviewers, and decisions should be auditable.

### Transactional operations

Refund processing uses SQLite transaction handling and validates order state to reduce the risk of duplicate or inconsistent operations.

### Tamper-evident audit records

Audit events are protected using HMAC-SHA256 signatures and a hash chain. Verification checks whether stored records remain consistent with the expected integrity information.

### External anchoring

An external anchor provides an additional integrity check for the audit history. The anchor's security depends on how it is stored and protected.

## Limitations and Future Improvements

AuditPulse is a development and demonstration project, not a certified production security platform.

Potential improvements include:

- Automated concurrent-request stress testing.
- Additional recovery and crash-consistency tests.
- Stronger authentication and reviewer authorization.
- More comprehensive access-control and privilege-escalation tests.
- Centralized, access-controlled secret management.
- Independent security review and penetration testing.
- Production-grade monitoring, deployment, and backup procedures.
- Testing against a wider range of failure and tampering scenarios.

Passing the included tests demonstrates the tested behavior only. It does not prove that the application is free from vulnerabilities.

## Responsible AI

AuditPulse demonstrates a safer pattern for AI-assisted operations by separating the agent's decision-making from permission checks, controlled execution, human approval, and audit logging.

The agent should not be treated as the sole authority for sensitive actions. Deterministic safeguards and authorized human review remain important, especially when operations can affect users or financial records.

Refunds in this project are simulated database operations; the project does not issue actual payments.

## Use Cases

The architecture can be adapted for demonstrations and prototypes involving:

- AI agents that invoke sensitive tools.
- Human approval for high-impact actions.
- Refund and order-management workflows.
- Auditable account-management operations.
- Tamper-evident application event logging.
- AI governance and accountability experiments.

## Author

**Geetika K**

BTech Computer Science and Engineering — Artificial Intelligence and Machine Learning  
SRM University

GitHub: [github.com/geetika1306](https://github.com/geetika1306)

---

*AuditPulse is an educational and development project. It is not a substitute for a professionally audited security system.*
