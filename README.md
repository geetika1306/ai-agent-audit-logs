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

Account deletion uses guarded tool execution, while refunds follow a separate path with their own order validation, eligibility checks, transaction handling, and approval requirements.

```text
                         User Request
                              |
                              v
                   AI Agent (LangGraph / Groq)
                              |
                  +-----------+-----------+
                  |                       |
                  v                       v
          Account Deletion              Refund
                  |                       |
                  v                       v
          Guarded Tool (@guarded)   Refund Validation
                  |                       |
                  v                       v
          Permission Checks       Ownership and Eligibility
                  |                       |
                  v                       v
          Human Approval          Order-State Validation
          (when required)                 |
                  |                       v
                  |                Human Approval
                  |                (when required)
                  |                       |
                  +-----------+-----------+
                              |
                              v
                    Controlled Operation
                              |
                              v
                    SQLite Transaction
                              |
                              v
                  HMAC-Protected Audit Logger
                              |
                   +----------+----------+
                   |                     |
                   v                     v
                Hash Chain         External Anchor
                   |                     |
                   +----------+----------+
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

The audit logger supports platform-specific file locking on Windows and Unix-like systems, including Linux. Deployment also requires correctly configured security files and persistent storage.

Requirements:

- Windows 10/11 or a compatible Linux environment.
- A Python version compatible with the installed dependencies.
- Git.
- A Groq API key.
- PowerShell, Windows Terminal, or a compatible shell.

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

On Linux, activate the environment using:

```bash
python3 -m venv .venv
source .venv/bin/activate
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

Keep generated secret keys and security configuration protected. Do not commit them to Git or regenerate them casually for an existing database, as doing so may prevent verification of previously signed records.

For deployed environments, configure the existing HMAC key and trusted external anchor through protected configuration and persistent storage. Do not generate a replacement key for an existing audit history.

## Running AuditPulse

### Start the AI agent

```powershell
python agent.py
```

Follow the prompts to interact with the agent.

### Start the dashboard

Open a second terminal, activate the same virtual environment, and run:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run dashboard.py
```

On Linux, activate the environment with `source .venv/bin/activate` before running:

```bash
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

Run the audit verification test as a Python module:

```powershell
python -m tests.test_audit
```

**Important:** Review the test's setup before running it against important data. Use isolated test databases and test secrets for regression and tampering tests.

## Security Testing

Run the guard test:

```powershell
python -m tests.guard_test
```

The `tests` directory must contain `__init__.py` for these module invocations.

Run the discovered unit tests:

```powershell
python -m unittest discover -s tests -v
```

Run the refund regression checks:

```powershell
python -m tests.real_guard_refund_test
```

Run the real LangGraph interrupt regression test:

```powershell
python -m tests.test_real_interrupt
```

Run the real account-deletion regression test:

```powershell
python -m tests.test_real_delete
```

Run the audit verification test:

```powershell
python -m tests.test_audit
```

Run the tampering test:

```powershell
python -m tests.tamper_test
```

Run a test only after checking whether it modifies a database or other project data. Prefer isolated test databases and test secrets for security regression testing.

## Test Coverage

The regression suite is intended to cover the following behaviors:

- Rejecting an order belonging to another user.
- Rejecting an order that has already been refunded.
- Rejecting an ineligible order.
- Denying an unapproved high-value refund.
- Successfully processing an eligible low-value refund.
- Processing a high-value refund after approval.
- Rejecting a duplicate refund attempt.
- Detecting audit-record tampering.
- Pausing and resuming human-approval workflows.
- Validating account-deletion behavior.
- Checking audit-chain integrity and external-anchor consistency.

Test results depend on the test environment, configuration, and database state. Run the relevant tests to verify behavior in your own environment.

## Security Design

### Guarded execution

Sensitive operations that use the guarded-tool mechanism can enforce permissions, validation, and approval requirements before execution. Account deletion follows this guarded execution path.

### Refund validation

Refund processing follows a separate workflow with order ownership checks, eligibility validation, order-state validation, and transaction handling. High-impact refunds can require human approval.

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
