# System Architecture

## High-Level Topology

```
+-------------------------------------------------------------------+
|                     Next.js 15 SaaS Dashboard                     |
|  Overview | Projects | Agents | Cases | Execution | Bugs | Reports|
+-------------------------+-----------------------+-----------------+
                          | REST (HTTPS/JSON)     | WebSocket (/ws)
                          v                       v
+-------------------------------------------------------------------+
|                    FastAPI Application Layer                       |
|  JWT + RBAC | Rate Limiter | SSRF Validator | AST Script Guard     |
+-------------------------+-----------------------+-----------------+
                          |                       |
          +---------------+---------------+       +-----------------+
          v                               v                         v
+-------------------+         +-----------------------+   +---------+
| PostgreSQL +      |         | LangGraph Orchestrator|   |  Redis  |
| Alembic (17 tables|         | 7 Specialized Agents  |   | Cache / |
| normalized schema)|         +-----------+-----------+   | RateLim |
+-------------------+                     |               +---------+
                                          v
                              +-----------------------+
                              | Playwright Automation |
                              | Headless Chromium +   |
                              | Self-Healing Locators |
                              +-----------------------+
```

## Normalized Database Schema (17 Tables)
`roles`, `users`, `projects`, `test_suites`, `test_cases`, `test_executions`, `test_results`, `bugs`, `screenshots`, `ai_agents`, `agent_tasks`, `reports`, `notifications`, `execution_history`, `api_configurations`, `test_schedules`, `audit_logs`.

## Security Architecture
- **SSRF Guard (`app/core/url_validator.py`)**: Blocks cloud metadata hosts (`169.254.169.254`, `metadata.google.internal`), non-HTTP(S) schemes, embedded URL credentials, private RFC1918 ranges, and disables localhost scanning unless explicitly configured via `ALLOW_LOCALHOST_TESTING=true`.
- **AST Script Guard (`app/automation/script_validator.py`)**: Statically inspects AI-generated Playwright scripts before storage/execution to block `os`, `subprocess`, `eval`, `exec`, and filesystem mutations.
- **Session Isolation**: Every execution spawns an isolated Playwright browser context (`browser.new_context()`).
