# AuditPulse — AI Agent with Tamper-Evident Audit Logs

AuditPulse is an AI-powered audit system that processes order-related requests, checks database records, supports human approval for sensitive actions, and maintains tamper-evident audit logs.
![AuditPulse Dashboard](dashboard.png)
## 🚀 Features

- **AI-Powered Agent:** Uses Groq-powered LLMs to interpret user requests.
- **Database Integration:** Retrieves and validates order details using SQLite.
- **Human-in-the-Loop:** Requires human approval before executing sensitive actions.
- **Audit Logging:** Records tool inputs, results, decisions, timestamps, and other execution details.
- **Hash-Chain Verification:** Detects unauthorized modifications to audit records.
- **Interactive Dashboard:** Uses Streamlit to display audit logs and workflow evidence.
- **Refund Validation:** Checks order status and refund eligibility before processing requests.
## 🏗️ Architecture

![AuditPulse Architecture](architecture.png)

AuditPulse combines an AI agent, Groq LLM, SQLite order database,
human approval workflow, and hash-chain audit logging to support
traceable and reviewable AI actions.
## 🛠️ Tech Stack

- Python
- LangChain
- LangGraph
- Groq API
- SQLite
- Streamlit
- Pandas

## 📁 Project Structure

```text
ai-agent-audit-logs/
├── agent.py
├── audit_logger.py
├── database.py
├── dashboard.py
├── test_audit.py
├── verify_order.py
├── check_order.py
├── check_pending.py
├── debug_refund.py
├── fix_order.py
├── audit.db
├── checkpoints.sqlite
├── .env
├── .gitignore
└── README.md
```
## 🔄 Refund Workflow

![AuditPulse Refund Workflow](refund_workflow.png)

The workflow validates order eligibility, requests human approval for sensitive actions, updates the database when authorized, and records decisions in the audit log.
## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/ai-agent-audit-logs.git
cd ai-agent-audit-logs
```

### 2. Create a virtual environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

Install the Python packages required by the project:

```bash
pip install langchain langgraph langchain-openai python-dotenv streamlit pandas
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Replace the placeholder with your own Groq API key. Never upload your `.env` file or expose your API key publicly.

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

Run the audit verification script to check the integrity of recorded audit entries:

```bash
python verify_order.py
```

The hash-chain verification checks whether audit records remain consistent with their stored hashes and previous-record links.

## 🔐 Security and Responsible AI

- Sensitive operations can require human approval.
- Audit records support traceability and accountability.
- API keys and secrets should remain in environment variables.
- Hash-chain verification helps identify changes to logged records.
- This project is a demonstration and should undergo security testing before production use.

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