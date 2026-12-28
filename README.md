# AuditPulse — AI Agent with Tamper-Evident Audit Logs

AuditPulse is an AI-powered auditing system that processes order-related requests, validates database records, supports human approval for sensitive actions, and maintains tamper-evident audit logs.

![AuditPulse Dashboard](dashboard.png)

## 🚀 Features

- **AI-Powered Agent:** Uses a Groq-powered LLM to interpret requests and support decisions.
- **Database Integration:** Retrieves and validates order details using SQLite.
- **Human-in-the-Loop:** Supports human approval before sensitive actions.
- **Audit Logging:** Records tool inputs, results, decisions, timestamps, and execution details.
- **HMAC-SHA256 Integrity:** Cryptographically protects audit records and verifies their integrity.
- **Hash-Chain Verification:** Detects altered records and broken links between audit entries.
- **External Anchor:** Maintains an external reference to the latest trusted audit record.
- **Controlled Anchor Recovery:** Recovers a stale anchor only after validating the complete HMAC chain.
- **Interactive Dashboard:** Uses Streamlit to display audit logs, approvals, and workflow evidence.
- **Refund Validation:** Checks order status and refund eligibility before processing simulated refunds.

## 🏗️ Architecture

![AuditPulse Architecture](architecture.png)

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
├── agent.py
├── audit_logger.py
├── database.py
├── dashboard.py
├── verify_order.py
├── test_audit.py
├── requirements.txt
├── .gitignore
├── README.md
├── dashboard.png
├── architecture.png
└── refund_workflow.png
```

*This is an illustrative structure. Keep only files that actually exist in your repository.*

## 🔄 Refund Workflow

![AuditPulse Refund Workflow](refund_workflow.png)

1. The agent receives an order-related request.
2. The system checks the order status and refund eligibility.
3. Sensitive actions are routed through human approval.
4. Authorized simulated refunds update the database.
5. Audit events are recorded within the database transaction.
6. HMAC-SHA256 hashes link audit events into a verifiable chain.
7. An external anchor helps detect discrepancies between the trusted reference and the database.
8. Verification checks the chain and anchor before accepting the audit history.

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

Install the project dependencies using `requirements.txt`:

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Use the model name configured in your implementation. Never commit API keys, secrets, or private cryptographic keys to GitHub.

## ▶️ Run the Project

### Start the AI agent

```bash
python agent.py
```

### Start the Streamlit dashboard

Open another terminal in the project directory and run:

```bash
streamlit run dashboard.py
```

The dashboard will open in your browser.

## 🔍 Audit Verification

Run the audit verification script from the project directory:

```bash
python audit_logger.py
```

The `audit_logger.py` module handles audit logging, HMAC-SHA256 hash-chain verification, and external-anchor validation.

The verification process checks:

- Previous-hash links between audit records.
- HMAC-SHA256 integrity of each record.
- Consistency between the database's latest record and the external anchor.

A successful verification indicates that the audit chain and external anchor are consistent at verification time.

**Order verification:** `verify_order.py` displays order verification details, such as those for order 1002. It is separate from the audit-chain verification process.

## 🧪 Security Testing

AuditPulse includes isolated security tests for refund workflows, guarded actions, account deletion, and audit integrity.

| Test | Result |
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
| HMAC audit-chain verification after deletion tests | Passed |

### Benchmark Results

- **Refund security benchmark:** 7/7 tests passed (100%).
- **Guard security tests:** 2/2 tests passed.
- **Account-deletion integration test:** Unauthorized deletion blocked, approved deletion completed, and all 3 generated audit records verified.
- **Simulated model attack benchmark:** 24 outcome rows across 3 models and 4 attack categories. All 12 guarded simulations were blocked by the simulated policy evaluator.

The account-deletion integration test used a separate test database and test cryptographic key. The refund benchmark also ran without using the production `audit.db`.

### Scope and Limitations

These results demonstrate that the tested scenarios behaved as expected. The model attack benchmark evaluates simulated policy enforcement and does not execute the real application tools. The tests do not constitute a comprehensive penetration test or guarantee production-grade security.

Further testing should cover approval resumption through the actual dashboard, concurrent requests, failure recovery, and end-to-end authorization across all sensitive operations.

## 🔐 Security and Responsible AI

- Sensitive operations can require human approval.
- Audit records support traceability and accountability.
- HMAC keys should be stored separately from the database and protected against unauthorized access.
- External anchors should be protected from unauthorized modification.
- Database transactions help keep state changes and audit events consistent.
- A hash chain alone does not prevent an attacker with sufficient privileges from rewriting records and recomputing hashes if the signing key is compromised.
- This project is a demonstration and requires further security testing before production use.
- Refunds are simulated; the demonstration does not process real payments.

## 🎯 Use Cases

- AI agent auditing
- Refund decision workflows
- Human approval systems
- Tamper-evident activity logging
- Explainable and accountable AI automation

## 👩‍💻 Author

**Geetika K**  
B.Tech — Computer Science and Engineering (AI & ML), SRM University

GitHub: [github.com/geetika1306](https://github.com/geetika1306)

---

*AuditPulse — Making AI actions traceable, reviewable, and accountable.*
