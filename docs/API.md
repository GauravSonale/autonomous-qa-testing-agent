# API Reference (`/api/v1`)

Interactive OpenAPI/Swagger documentation is available at `http://localhost:8000/docs`.

| Domain | Method & Path | Description |
|---|---|---|
| System | `GET /api/v1/health` | Health check, DB connectivity, and active AI mode |
| Auth | `POST /api/v1/auth/register` | Register a new QA Engineer account |
| Auth | `POST /api/v1/auth/login` | Authenticate and obtain JWT access + refresh tokens |
| Auth | `GET /api/v1/auth/me` | Get authenticated user profile & role |
| Auth (Admin) | `GET /api/v1/auth/users` | List all platform users |
| Auth (Admin) | `PATCH /api/v1/auth/users/{id}` | Update user RBAC role or active status |
| Auth (Admin) | `GET /api/v1/auth/audit-logs` | View security audit trail |
| Projects | `GET /api/v1/projects` | List authorized projects |
| Projects | `POST /api/v1/projects` | Register target application URL (SSRF validated) |
| Projects | `POST /api/v1/projects/{id}/scan` | Run Playwright Requirement Analysis scan |
| Test Cases | `GET /api/v1/test-cases` | List risk-prioritized test cases |
| Test Cases | `POST /api/v1/test-cases` | Create manual test case |
| Test Cases | `POST /api/v1/test-cases/generate-ai` | Generate AI positive/negative/boundary tests |
| Executions | `POST /api/v1/executions/run` | Trigger 7-agent LangGraph + Playwright execution |
| Executions | `GET /api/v1/executions/{id}/results` | Inspect step logs, console/network errors, screenshots |
| Executions | `WS /api/v1/executions/ws/live` | Real-time execution telemetry stream |
| API Testing | `POST /api/v1/executions/api-configs` | Register API endpoint check |
| API Testing | `POST /api/v1/executions/api-configs/{id}/test` | Execute live HTTP assertion |
| Bugs | `GET /api/v1/bugs` | List detected & deduplicated bugs with root cause |
| Bugs | `PATCH /api/v1/bugs/{id}` | Update bug workflow status or severity |
| Agents | `GET /api/v1/agents` | View all 7 AI agents and run counters |
| Agents | `GET /api/v1/agents/extensions` | View registered plugin extension points |
| Reports | `GET /api/v1/reports` | List generated QA reports |
| Reports | `GET /api/v1/reports/{id}/download/{pdf\|csv}` | Download PDF or CSV report |
| Analytics | `GET /api/v1/analytics/overview` | Dashboard KPIs, trends, and severity breakdown |
| Analytics | `GET /api/v1/analytics/recommendations` | AI/risk-based test coverage recommendations |
| Schedules | `GET / POST / DELETE /api/v1/schedules` | Manage cron test schedules |
| Schedules | `PATCH /api/v1/schedules/{id}/toggle` | Pause or resume a scheduled regression run |
| Schedules | `POST /api/v1/schedules/{id}/run-now` | Trigger a scheduled regression suite immediately |
