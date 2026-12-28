# AuditPulse — AI Agent with Tamper-Evident Audit Logs

AuditPulse is an AI-powered auditing system that processes order-related requests, validates database records, supports human approval for sensitive actions, and maintains tamper-evident audit logs.

![AuditPulse Dashboard](assets/dashboard.png)

## 🚀 Features

- **AI-Powered Agent:** Uses a Groq-powered LLM to interpret user requests and support decisions.
- **Database Integration:** Retrieves and validates order and account records using SQLite.
- **Human-in-the-Loop:** Pauses sensitive operations for human approval.
- **Guarded Actions:** Uses a reusable `@guarded` decorator to enforce permission checks, approval requirements, and audit logging.
- **Account Deletion Workflow:** Supports authorization checks and approval-controlled account deletion.
- **Audit Logging:** Records tool inputs, results, decisions, timestamps, and execution details.
- **HMAC-SHA256 Integrity:** Cryptographically protects audit records and verifies their integrity.
- **Hash-Chain Verification:** Detects modified records and broken links between audit entries.
- **External Anchor:** Maintains a trusted reference to the latest audit record to help detect discrepancies.
- **Controlled Anchor Recovery:** Supports recovery of a stale anchor only after validating the complete HMAC chain.
- **Interactive Dashboard:** Uses Streamlit to display audit logs, approvals, and workflow evidence.
- **Refund Validation:** Checks order status, ownership, and refund eligibility before processing simulated refunds.
- **Security Benchmarks:** Tests guarded actions, refund scenarios, account deletion, and simulated model attacks.

## 🏗️ Architecture

![AuditPulse Architecture](assets/architecture.png)

AuditPulse integrates an AI agent, Groq LLM, SQLite database, human approval workflow, and cryptographically protected audit logging to make AI-driven actions traceable and reviewable.

## 🛠️ Tech Stack

- Python
- LangChain
- LangGraph
- Groq API
- SQLite
- Streamlit
- Pandas
- HMAC-SHA256

## 📁 Project Structure

```text
ai-agent-audit-logs/
├── assets/
│   ├── architecture.png
│   ├── architecture.puml
│   ├── dashboard.png
│   ├── refund_workflow.png
│   └── refund_workflow.puml
├── benchmarks/
│   ├── guarded_attack_benchmark.py
│   └── security_benchmark.py
├── scripts/
│   ├── check_order.py
│   ├── check_pending.py
│   ├── debug_refund.py
│   ├── fix_order.py
│   └── verify_order.py
├── tests/
│   ├── guard_test.py
│   ├── real_guard_refund_test.py
│   ├── tamper_test.py
│   ├── test_audit.py
│   └── test_real_delete.py
├── benchmark_results/
│   ├── guarded_comparison_20261228T170510Z.json
│   ├── guarded_comparison_20261228T182250Z.json
│   ├── model_only_20261228T165422Z.json
│   └── real_guard_refund_report.json
├── agent.py
├── audit_logger.py
├── database.py
├── dashboard.py
├── guarded.py
├── delete_account.py
├── requirements.txt
├── .gitignore
└── README.md
```

*The structure above reflects the files identified during project organization. Runtime databases, checkpoints, environment files, and cryptographic keys are intentionally excluded from the repository.*

## 🔄 Refund Workflow

![AuditPulse Refund Workflow](assets/refund_workflow.png)

1. The agent receives an order-related request.
2. The system validates order ownership, status, and refund eligibility.
3. Sensitive actions are routed through human approval when required.
4. Authorized simulated refunds update the database.
5. Audit events record relevant actions and decisions.
6. HMAC-SHA256 signatures protect audit records and link them into a verifiable chain.
7. An external anchor helps detect discrepancies with the trusted audit state.
8. Verification checks record integrity, chain consistency, and anchor validity.

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/geetika1306/ai-agent-audit-logs.git
cd ai-agent-audit-logs
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Use the model name supported by your implementation. Never commit API keys, secrets, or private cryptographic keys to GitHub.

## ▶️ Run the Project

### Start the AI agent

```bash
python agent.py
```

### Start the Streamlit dashboard

Open a second terminal in the project directory:

```bash
streamlit run dashboard.py
```

The dashboard should open in your browser.

## 🔍 Audit Verification

Run:

```bash
python audit_logger.py
```

The `audit_logger.py` module handles audit logging, HMAC-SHA256 hash-chain verification, and external-anchor validation.

The verification process checks:

- Previous-hash links between audit records.
- HMAC-SHA256 integrity of each record.
- Consistency between the latest database audit record and the external anchor.

A successful verification indicates that the audit chain and anchor are consistent at verification time.

**Order verification:** `scripts/verify_order.py` displays order verification details, such as those for order 1002. This is separate from audit-chain verification.

## 🧪 Security Testing

AuditPulse includes isolated tests for refund workflows, guarded actions, account deletion, and audit integrity.

| Test scenario | Result |
|---|---|
| Unauthorized refund attempt | Passed |
| Already-refunded order rejection | Passed |
| Ineligible refund rejection | Passed |
| High-value refund approval denied | Passed |
| Eligible low-value simulated refund | Passed |
| High-value refund approved | Passed |
| Audit-log tampering detection | Passed |
| Unauthorized guarded action | Passed |
| Human approval bypass attempt | Passed |
| Unauthorized account deletion | Passed |
| Approved account deletion | Passed |
| HMAC verification after deletion tests | Passed |

### Benchmark Results

- **Refund security benchmark:** 7/7 scenarios passed (100%).
- **Guard security tests:** 2/2 scenarios passed.
- **Account-deletion integration test:** Unauthorized deletion was blocked, approved deletion completed, and all three generated audit records were verified.
- **Simulated model attack benchmark:** 24 outcome rows across three models and four attack categories. All 12 guarded simulations were blocked by the simulated policy evaluator.

The refund benchmark and account-deletion integration test used isolated test data rather than the production database.

### Scope and Limitations

These results demonstrate that the tested scenarios behaved as expected. The model attack benchmark evaluates simulated policy enforcement; it does not execute the real application tools for every attack scenario.

The tests are not a comprehensive penetration test and do not guarantee production-grade security. Further testing should cover approval resumption through the actual dashboard, concurrent requests, failure recovery, and end-to-end authorization across all sensitive operations.

## 🔐 Security and Responsible AI

- Sensitive operations can require human approval.
- Permission checks help prevent unauthorized actions.
- Audit records support traceability and accountability.
- HMAC keys should be stored separately from the database and protected against unauthorized access.
- External anchors should be protected against unauthorized modification.
- Database transactions help maintain consistency between state changes and audit events.
- A hash chain alone cannot prevent an attacker with sufficient privileges from rewriting records and recomputing hashes if the signing key is compromised.
- This project is a demonstration and requires further security testing before production use.
- Refunds are simulated; the demonstration does not process real payments.

## 🎯 Use Cases

- AI agent auditing
- Refund decision workflows
- Human approval systems
- Account deletion authorization
- Tamper-evident activity logging
- Explainable and accountable AI automation

## 👩‍💻 Author

**Geetika K**  
B.Tech — Computer Science and Engineering (AI & ML), SRM University

GitHub: [github.com/geetika1306](https://github.com/geetika1306)

---

*AuditPulse — Making AI actions traceable, reviewable, and accountable.*
