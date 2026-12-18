"""Full integration & end-to-end Playwright + Multi-Agent QA tests against a live local test site."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import pytest


class _MockTargetSiteHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/broken":
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h1>404 Not Found</h1>")
            return
        if self.path == "/api/status":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        html = """<!doctype html>
<html>
<head><title>Authorized QA Sandbox App</title></head>
<body>
  <h1>Welcome to QA Target</h1>
  <form action="/submit" method="post">
    <input type="email" name="user_email" required placeholder="Email" />
    <button type="submit">Submit</button>
  </form>
  <a href="/broken">Broken Link Check</a>
  <script>console.error("Simulated client error for QA detection");</script>
</body>
</html>"""
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, format, *args):
        return


@pytest.fixture(scope="module")
def target_server():
    server = HTTPServer(("127.0.0.1", 0), _MockTargetSiteHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def _auth_headers(client, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_authentication_rbac(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    # Unauthenticated access rejected
    assert client.get("/api/v1/projects").status_code == 401

    # Register a new QA engineer
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "tester1@autonomousqa.ai",
            "full_name": "Test Engineer One",
            "password": "Password@123",
        },
    )
    assert reg.status_code == 201

    eng_headers = _auth_headers(client, "tester1@autonomousqa.ai", "Password@123")
    # Non-admin cannot access admin user list
    assert client.get("/api/v1/auth/users", headers=eng_headers).status_code == 403

    admin_headers = _auth_headers(client, "admin@autonomousqa.ai", "Admin@123456")
    users_resp = client.get("/api/v1/auth/users", headers=admin_headers)
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 3


def test_full_autonomous_qa_pipeline_e2e(client, target_server):
    headers = _auth_headers(client, "admin@autonomousqa.ai", "Admin@123456")

    # 1. Create Project
    proj_resp = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": "Local Authorized Web App",
            "description": "End-to-end Playwright and LangGraph verification",
            "base_url": target_server,
            "permission_confirmed": True,
        },
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # 2. Scan website via Playwright Requirement Analysis Agent
    scan_resp = client.post(f"/api/v1/projects/{project_id}/scan", headers=headers)
    assert scan_resp.status_code == 200
    scan_data = scan_resp.json()["scan"]
    assert scan_data["title"] == "Authorized QA Sandbox App"
    assert scan_data["forms_count"] == 1
    assert len(scan_data["broken_links"]) >= 1

    # 3. Generate AI test cases from natural language prompt
    gen_resp = client.post(
        "/api/v1/test-cases/generate-ai",
        headers=headers,
        json={
            "project_id": project_id,
            "natural_language_prompt": "Verify the Welcome to QA Target heading is visible",
            "include_negative": True,
            "include_boundary": True,
            "max_cases": 5,
        },
    )
    assert gen_resp.status_code == 200
    assert gen_resp.json()["generated_count"] >= 3

    # 4. Trigger full LangGraph + Playwright execution
    exec_resp = client.post(
        "/api/v1/executions/run",
        headers=headers,
        json={"project_id": project_id, "execution_mode": "full_pipeline"},
    )
    assert exec_resp.status_code == 201
    execution = exec_resp.json()
    assert execution["status"] == "completed"
    assert execution["total_tests"] >= 3
    assert execution["passed_tests"] >= 1

    # 5. Verify results + screenshots persisted
    res_resp = client.get(f"/api/v1/executions/{execution['id']}/results", headers=headers)
    assert res_resp.status_code == 200
    results = res_resp.json()
    assert len(results) == execution["total_tests"]
    assert any(len(r["screenshots"]) > 0 for r in results)

    # 6. Verify Bug Detection & Analysis caught console error and broken link
    bugs_resp = client.get(f"/api/v1/bugs?project_id={project_id}", headers=headers)
    assert bugs_resp.status_code == 200
    bugs = bugs_resp.json()
    assert len(bugs) >= 1

    # 7. Verify PDF & CSV report generation and download
    reports_resp = client.get(f"/api/v1/reports?project_id={project_id}", headers=headers)
    assert reports_resp.status_code == 200
    reports = reports_resp.json()
    assert len(reports) == 1
    rep_id = reports[0]["id"]

    pdf_dl = client.get(f"/api/v1/reports/{rep_id}/download/pdf", headers=headers)
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"] == "application/pdf"

    csv_dl = client.get(f"/api/v1/reports/{rep_id}/download/csv", headers=headers)
    assert csv_dl.status_code == 200
    assert "test_result_id" in csv_dl.text

    # 8. Verify API endpoint testing
    api_cfg = client.post(
        "/api/v1/executions/api-configs",
        headers=headers,
        json={
            "project_id": project_id,
            "name": "Status Check",
            "endpoint_url": f"{target_server}/api/status",
            "http_method": "GET",
            "expected_status": 200,
        },
    )
    assert api_cfg.status_code == 201
    probe = client.post(
        f"/api/v1/executions/api-configs/{api_cfg.json()['id']}/test",
        headers=headers,
    )
    assert probe.status_code == 200
    assert probe.json()["status"] == "passed"

    # 9. Verify Dashboard Overview & AI Agents telemetry
    ov_resp = client.get("/api/v1/analytics/overview", headers=headers)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["total_projects"] >= 1
    assert ov_resp.json()["passed_tests"] >= 1

    agents_resp = client.get("/api/v1/agents", headers=headers)
    assert agents_resp.status_code == 200
    assert len(agents_resp.json()) == 7

    # 10. Verify Test Suites, Manual Test Case update/delete, Notifications, Recommendations, Schedules & Audit Logs
    suite_resp = client.post(
        "/api/v1/projects/suites",
        headers=headers,
        json={"project_id": project_id, "name": "API & Regression Suite", "suite_type": "regression"},
    )
    assert suite_resp.status_code == 201
    suite_id = suite_resp.json()["id"]

    suites_list = client.get(f"/api/v1/projects/{project_id}/suites", headers=headers)
    assert suites_list.status_code == 200
    assert any(s["id"] == suite_id for s in suites_list.json())

    manual_tc = client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project_id,
            "suite_id": suite_id,
            "title": "Manual Regression Probe",
            "test_type": "api",
            "priority": "high",
            "target_url": f"{target_server}/api/status",
            "expected_result": "HTTP 200 OK",
        },
    )
    assert manual_tc.status_code == 201
    tc_id = manual_tc.json()["id"]
    assert client.patch(f"/api/v1/test-cases/{tc_id}", headers=headers, json={"priority": "critical"}).status_code == 200

    temp_tc = client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={"project_id": project_id, "title": "Disposable Test Case"},
    )
    assert temp_tc.status_code == 201
    assert client.delete(f"/api/v1/test-cases/{temp_tc.json()['id']}", headers=headers).status_code == 204

    recs = client.get(f"/api/v1/analytics/recommendations?project_id={project_id}", headers=headers)
    assert recs.status_code == 200
    assert isinstance(recs.json(), list)

    notifs = client.get("/api/v1/notifications", headers=headers)
    assert notifs.status_code == 200
    assert len(notifs.json()) >= 1
    nid = notifs.json()[0]["id"]
    assert client.post(f"/api/v1/notifications/{nid}/read", headers=headers).json()["is_read"] is True

    sched = client.post(
        "/api/v1/schedules",
        headers=headers,
        json={"project_id": project_id, "suite_id": suite_id, "name": "Hourly Smoke", "cron_expression": "0 * * * *"},
    )
    assert sched.status_code == 201
    sid = sched.json()["id"]
    assert client.patch(f"/api/v1/schedules/{sid}/toggle", headers=headers).json()["is_active"] is False
    assert client.post(f"/api/v1/schedules/{sid}/run-now", headers=headers).status_code == 200

    audit = client.get("/api/v1/auth/audit-logs", headers=headers)
    assert audit.status_code == 200
    assert len(audit.json()) >= 2
