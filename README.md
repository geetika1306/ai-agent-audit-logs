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

If `requirements.txt` is available:

```bash
pip install -r requirements.txt
```

Otherwise, install the packages required by your implementation, including Streamlit, Pandas, LangChain, LangGraph, the relevant Groq integration, and `python-dotenv`.

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Use the model name configured in your actual implementation. Never commit API keys, secrets, or private cryptographic keys to GitHub.

## ▶️ Run the Project

### Start the dashboard

```bash
streamlit run dashboard.py
```

### Run the agent

```bash
python agent.py
```

Use the entry points and commands that match your actual implementation.

## 🔍 Audit Verification

Run the verification command from the project directory:

```powershell
python -c "from audit_logger import verify_audit_chain; print(verify_audit_chain())"
```

The verification process checks:

- Previous-hash links between audit records.
- HMAC-SHA256 integrity of each record.
- Consistency between the database's latest record and the external anchor.

A successful result indicates that the checked audit chain and anchor are consistent at verification time.

## 🧪 Security Testing

The following behaviors were tested in isolated or local demonstration environments:

| Test | Result |
|---|---|
| Valid audit-chain verification | Passed |
| Recovery of a stale external anchor | Passed |
| Detection of a corrupted audit HMAC | Passed |
| Refusal to recover a corrupted chain | Passed |
| Append-only database trigger blocks an UPDATE | Passed |
| Transaction rollback when audit insertion fails | Passed |

The isolated recovery test verified 89 audit records. The original local database was separately verified with 88 records at the time of that check.

These tests demonstrate tamper detection and controlled recovery in the tested scenarios. They do not constitute a complete security audit or guarantee production-grade security.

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
