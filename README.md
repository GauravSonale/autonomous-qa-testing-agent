# Autonomous QA Testing Agent

**AI-Powered Intelligent Software Testing and Automation Platform**

An industry-grade, full-stack autonomous QA engineering platform combining a **Next.js + TypeScript + Tailwind CSS** SaaS dashboard, a **FastAPI + SQLAlchemy + Alembic** backend, **PostgreSQL + Redis**, **LangGraph 7-agent orchestration**, **OpenAI integration** (with safe deterministic fallback), and **Playwright** browser automation.

---

## Key Capabilities

- **7-Agent LangGraph Orchestration**:
  1. **Requirement Analysis Agent**: Crawls target URLs via Playwright, inspects forms, links, and layout signals, and extracts testable workflows.
  2. **Test Case Generation Agent**: Converts workflows and natural-language requirements into positive, negative, edge, and boundary-value test cases with risk scores.
  3. **Autonomous Execution Agent**: Executes prioritized test cases in isolated headless Chromium sessions with self-healing locators and screenshot capture.
  4. **Bug Detection Agent**: Captures functional failures, broken links, console errors, failed network requests (4xx/5xx), and UI layout/accessibility issues.
  5. **Bug Analysis Agent**: Deduplicates defects by fingerprint, assigns severity, identifies root causes, and proposes actionable fixes.
  6. **Regression Testing Agent**: Compares runs against historical baselines to surface newly introduced and reopened regressions.
  7. **Reporting Agent**: Generates audit-ready **PDF** and **CSV** execution reports and records analytics history.
- **Security by Design**: JWT access/refresh tokens, bcrypt password hashing, RBAC (`admin`, `qa_engineer`, `viewer`), SSRF & cloud metadata blocking, AST validation of AI-generated Playwright scripts, sliding-window rate limiting, and audit logs.
- **Real-Time Telemetry**: WebSocket streaming of live execution events and interactive Recharts analytics.

---

## Quick Start (Docker Compose - Recommended)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
   *(Optional: add `OPENAI_API_KEY` in `.env` for live GPT-powered synthesis; otherwise `AI_MODE=auto` safely runs in deterministic mode without pretending external LLM calls occurred.)*

2. Launch PostgreSQL, Redis, Backend (with automatic Alembic migrations), and Frontend:
   ```bash
   docker compose up --build
   ```

3. Open the platform:
   - **Dashboard**: `http://localhost:3000`
   - **Swagger API Docs**: `http://localhost:8000/docs`
   - **Default Seeded Admin**: `admin@autonomousqa.ai` / `Admin@123456`
   - **Default Seeded QA Engineer**: `qa@autonomousqa.ai` / `Engineer@123`

---

## Local Development Setup

### Backend (FastAPI + Playwright + Alembic)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium

# Run database migrations
alembic upgrade head

# Start API server
uvicorn app.main:app --reload --port 8000
```

### Frontend (Next.js 15 + React 19 + Tailwind CSS)
```bash
cd frontend
npm install
npm run dev
```

### Running the Automated Test Suite
```bash
# Backend unit, integration, security, and live Playwright E2E tests
cd backend
pytest -v

# Frontend component tests & production build check
cd frontend
npm run test
npm run build
```

---

## Documentation Index

- [Architecture Documentation](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Future Upgrade & Plugin Guide](docs/FUTURE_UPGRADES.md)
