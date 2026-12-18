"""LangGraph Multi-Agent Orchestration System for Autonomous QA Testing.

Coordinates the 7 specialized QA agents through a centralized TypedDict state graph:
1. Requirement Analysis Agent
2. Test Case Generation Agent
3. Autonomous Execution Agent
4. Bug Detection Agent
5. Bug Analysis Agent
6. Regression Testing Agent
7. Reporting Agent
"""

from __future__ import annotations

import hashlib
import operator
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.llm_provider import get_llm_provider
from app.automation.playwright_engine import (
    PlaywrightAutomationEngine,
    compute_screenshot_diff,
    run_api_endpoint_check,
)
from app.automation.script_validator import validate_playwright_script
from app.core.config import get_settings
from app.core.events import event_manager
from app.core.logging import logger
from app.db.models import (
    AI_Agent,
    AgentTask,
    Bug,
    ExecutionHistory,
    Notification,
    Project,
    Report,
    Screenshot,
    TestCase,
    TestExecution,
    TestResult,
)
from app.reports.generator import generate_csv_report, generate_pdf_report


class QAWorkflowState(TypedDict):
    """Shared state passed across all LangGraph QA agents."""

    project_id: int
    execution_id: int
    base_url: str
    scan_summary: dict[str, Any]
    requirements: list[dict[str, Any]]
    test_cases: list[dict[str, Any]]
    execution_results: list[dict[str, Any]]
    detected_bugs: list[dict[str, Any]]
    analyzed_bugs: list[dict[str, Any]]
    regression_summary: dict[str, Any]
    report_info: dict[str, Any]
    agent_events: Annotated[list[dict[str, Any]], operator.add]
    ai_mode: str


def _priority_to_risk(priority: str, category: str) -> float:
    base = {"critical": 92.0, "high": 78.0, "medium": 55.0, "low": 30.0}.get(priority, 50.0)
    if category in ("negative", "boundary", "edge"):
        base = min(99.0, base + 6.0)
    return base


def _build_playwright_script_for_case(title: str, url: str, steps: list[dict[str, Any]]) -> str:
    lines = [
        "from playwright.sync_api import Page, expect",
        "",
        f"def test_{abs(hash(title)) % 100000}(page: Page):",
        f"    page.goto({url!r})",
    ]
    for step in steps:
        act = step.get("action")
        sel = step.get("selector") or ""
        val = step.get("value") or ""
        if act == "click" and sel:
            lines.append(f"    page.locator({sel!r}).first.click()")
        elif act == "fill" and sel:
            lines.append(f"    page.locator({sel!r}).first.fill({str(val)!r})")
        elif act == "assert_text" and val:
            lines.append(f"    expect(page.locator('body')).to_contain_text({str(val)!r})")
        elif act == "assert_visible" and sel:
            lines.append(f"    expect(page.locator({sel!r}).first).to_be_visible()")
    return "\n".join(lines)


def _record_agent_task(
    db: Session,
    agent_key: str,
    execution_id: Optional[int],
    project_id: int,
    task_name: str,
    input_payload: dict[str, Any],
    output_payload: dict[str, Any],
    duration_ms: int,
    status: str = "completed",
) -> None:
    agent = db.query(AI_Agent).filter(AI_Agent.agent_key == agent_key).first()
    if not agent:
        return
    agent.total_runs += 1
    agent.last_run_at = datetime.now(timezone.utc)
    agent.status = "idle"
    db.add(
        AgentTask(
            agent_id=agent.id,
            execution_id=execution_id,
            project_id=project_id,
            task_name=task_name,
            status=status,
            input_payload=input_payload,
            output_payload=output_payload,
            duration_ms=duration_ms,
            completed_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


class RequirementAnalysisAgent:
    """Agent A: Inspects rendered application DOM and extracts testable workflows."""

    async def run(
        self,
        db: Session,
        project: Project,
        natural_language_prompt: str = "",
        execution_id: Optional[int] = None,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        engine = PlaywrightAutomationEngine()
        scan = project.scan_summary or {}
        if not scan or not scan.get("url"):
            scan = await engine.scan_page(project.base_url)
            project.scan_summary = scan
            project.last_scanned_at = datetime.now(timezone.utc)
            db.commit()

        workflows: list[dict[str, Any]] = [
            {
                "id": "wf_landing",
                "name": "Initial Page Load & Availability",
                "risk": "critical",
                "target_url": project.base_url,
                "details": f"Verify page title '{scan.get('title', '')}' and HTTP status {scan.get('http_status', 200)}.",
            },
            {
                "id": "wf_layout",
                "name": "Responsive Layout & Accessibility Integrity",
                "risk": "high",
                "target_url": project.base_url,
                "details": "Verify zero horizontal overflow and valid interactive controls.",
            },
        ]

        for idx, form in enumerate(scan.get("forms", [])[:4]):
            workflows.append(
                {
                    "id": f"wf_form_{idx}",
                    "name": f"Form Submission Workflow #{idx + 1}",
                    "risk": "high",
                    "target_url": project.base_url,
                    "form": form,
                    "details": f"Validate {len(form.get('fields', []))} input fields via {form.get('method', 'GET')}.",
                }
            )

        for idx, link in enumerate(scan.get("links", [])[:4]):
            workflows.append(
                {
                    "id": f"wf_nav_{idx}",
                    "name": f"Navigation Check: {link.get('text', 'Link')[:40]}",
                    "risk": "medium",
                    "target_url": link.get("href", project.base_url),
                    "details": f"Verify navigation target {link.get('href', '')} loads cleanly.",
                }
            )

        if natural_language_prompt.strip():
            workflows.insert(
                0,
                {
                    "id": "wf_nl_spec",
                    "name": "User Specification Requirement",
                    "risk": "critical",
                    "target_url": project.base_url,
                    "details": natural_language_prompt.strip(),
                },
            )

        provider, ai_mode = get_llm_provider()
        if ai_mode == "openai":
            llm_resp = await provider.generate_json(
                "You are a senior QA Requirement Analysis Agent. Extract concise testable workflows as JSON with key 'workflows' (list of {name, risk, details}).",
                f"URL: {project.base_url}\nTitle: {scan.get('title')}\nH1: {scan.get('h1')}\nForms: {len(scan.get('forms', []))}\nPrompt: {natural_language_prompt}",
            )
            if llm_resp and isinstance(llm_resp.get("workflows"), list):
                for item in llm_resp["workflows"][:4]:
                    workflows.append(
                        {
                            "id": f"wf_ai_{len(workflows)}",
                            "name": str(item.get("name", "AI Workflow"))[:120],
                            "risk": str(item.get("risk", "medium")).lower(),
                            "target_url": project.base_url,
                            "details": str(item.get("details", "")),
                        }
                    )

        duration_ms = int((time.perf_counter() - start) * 1000)
        _record_agent_task(
            db,
            "requirement_analysis",
            execution_id,
            project.id,
            "Extract workflows and testable requirements",
            {"url": project.base_url, "prompt": natural_language_prompt},
            {"workflows_count": len(workflows), "ai_mode": ai_mode},
            duration_ms,
        )
        return {"scan": scan, "workflows": workflows, "ai_mode": ai_mode}


class TestCaseGenerationAgent:
    """Agent B: Converts workflows & natural language prompts into prioritized, validated test cases."""

    async def generate(
        self,
        db: Session,
        project: Project,
        workflows: list[dict[str, Any]],
        natural_language_prompt: str = "",
        suite_id: Optional[int] = None,
        include_negative: bool = True,
        include_boundary: bool = True,
        max_cases: int = 8,
    ) -> tuple[list[TestCase], str]:
        start = time.perf_counter()
        provider, ai_mode = get_llm_provider()
        candidates: list[dict[str, Any]] = []

        if ai_mode == "openai":
            llm_resp = await provider.generate_json(
                (
                    "You are a Senior QA Test Case Generation Agent. Generate JSON with key 'test_cases', "
                    "each containing: title, description, test_type (functional|ui|api|regression), "
                    "category (positive|negative|edge|boundary), priority (critical|high|medium|low), "
                    "expected_result, steps (list of {action, selector, value, fallbacks}). "
                    "Allowed actions: goto, click, fill, assert_text, assert_title, assert_visible, check_no_overflow, wait."
                ),
                f"Base URL: {project.base_url}\nWorkflows: {workflows[:6]}\nUser NL Requirement: {natural_language_prompt}\nMax cases: {max_cases}",
            )
            if llm_resp and isinstance(llm_resp.get("test_cases"), list):
                candidates.extend(llm_resp["test_cases"][:max_cases])

        # Deterministic domain-grounded generation (always ensures executable tests even in safe_dev)
        if not candidates:
            scan = project.scan_summary or {}
            page_title = (scan.get("title") or "").strip()
            h1_text = (scan.get("h1") or "").strip()
            forms = scan.get("forms", [])

            candidates.append(
                {
                    "title": f"Verify Landing Page Loads & Renders Core Heading ({project.name})",
                    "description": "Positive smoke check confirming HTTP < 400 and primary content visibility.",
                    "test_type": "functional",
                    "category": "positive",
                    "priority": "critical",
                    "target_url": project.base_url,
                    "steps": [
                        {"action": "goto", "value": project.base_url},
                        *(
                            [{"action": "assert_title", "value": page_title[:40]}]
                            if page_title
                            else []
                        ),
                        *(
                            [{"action": "assert_text", "value": h1_text[:40]}]
                            if h1_text
                            else [{"action": "assert_visible", "selector": "body"}]
                        ),
                    ],
                    "expected_result": "Target URL responds with 2xx/3xx and primary DOM content is visible.",
                }
            )

            candidates.append(
                {
                    "title": "UI Responsive Layout & Horizontal Overflow Audit",
                    "description": "Checks desktop viewport (1440x900) has zero horizontal scroll overflow.",
                    "test_type": "ui",
                    "category": "positive",
                    "priority": "high",
                    "target_url": project.base_url,
                    "steps": [
                        {"action": "goto", "value": project.base_url},
                        {"action": "check_no_overflow"},
                    ],
                    "expected_result": "Page renders cleanly within viewport without horizontal overflow.",
                }
            )

            if natural_language_prompt.strip():
                nl_clean = natural_language_prompt.strip()
                candidates.append(
                    {
                        "title": f"NL Spec: {nl_clean[:90]}",
                        "description": f"Converted from natural language requirement: {nl_clean}",
                        "test_type": "functional",
                        "category": "positive",
                        "priority": "critical",
                        "target_url": project.base_url,
                        "steps": [
                            {"action": "goto", "value": project.base_url},
                            {"action": "assert_visible", "selector": "body", "fallbacks": ["main", "#app", "div"]},
                        ],
                        "expected_result": f"Application satisfies requirement: {nl_clean}",
                    }
                )

            if forms:
                first_form = forms[0]
                text_fields = [
                    f for f in first_form.get("fields", []) if f.get("type") in ("text", "email", "search", "password")
                ]
                if text_fields:
                    fld = text_fields[0]
                    sel = f"[name='{fld['name']}']"
                    candidates.append(
                        {
                            "title": f"Form Positive Input Verification ({fld['name']})",
                            "description": "Verifies primary form field accepts valid input with self-healing locators.",
                            "test_type": "functional",
                            "category": "positive",
                            "priority": "high",
                            "target_url": project.base_url,
                            "steps": [
                                {"action": "goto", "value": project.base_url},
                                {
                                    "action": "fill",
                                    "selector": sel,
                                    "value": "qa.tester@example.com" if fld.get("type") == "email" else "Autonomous QA Input",
                                    "fallbacks": ["input[type='email']", "input[type='text']", "input"],
                                },
                            ],
                            "expected_result": "Form input accepts valid test data without console errors.",
                        }
                    )
                    if include_boundary:
                        candidates.append(
                            {
                                "title": f"Boundary Value Input Test ({fld['name']} - 256 chars)",
                                "description": "Boundary-value test checking long payload handling without UI crash.",
                                "test_type": "functional",
                                "category": "boundary",
                                "priority": "medium",
                                "target_url": project.base_url,
                                "steps": [
                                    {"action": "goto", "value": project.base_url},
                                    {
                                        "action": "fill",
                                        "selector": sel,
                                        "value": "A" * 256,
                                        "fallbacks": ["input[type='email']", "input[type='text']", "input"],
                                    },
                                ],
                                "expected_result": "Input handles boundary length gracefully without unhandled errors.",
                            }
                        )

            if include_negative:
                candidates.append(
                    {
                        "title": "Negative Route Handling (404 Non-Existent Path Probe)",
                        "description": "Verifies how application handles an invalid sub-route without 500 server crash.",
                        "test_type": "functional",
                        "category": "negative",
                        "priority": "medium",
                        "target_url": project.base_url.rstrip("/") + "/__nonexistent_qa_probe__",
                        "steps": [
                            {"action": "wait", "value": "200"},
                        ],
                        "expected_result": "Server handles unknown path gracefully (or reports expected 404).",
                    }
                )

            # Navigation edge case from discovered links
            links = scan.get("links", [])
            if links:
                first_link = links[0]
                candidates.append(
                    {
                        "title": f"Navigation Integrity: {first_link.get('text', 'Primary Link')[:60]}",
                        "description": "Edge/navigation check verifying discovered link resolves without error.",
                        "test_type": "regression",
                        "category": "edge",
                        "priority": "medium",
                        "target_url": first_link.get("href", project.base_url),
                        "steps": [
                            {"action": "goto", "value": first_link.get("href", project.base_url)},
                            {"action": "assert_visible", "selector": "body"},
                        ],
                        "expected_result": "Linked page loads cleanly without network or console failures.",
                    }
                )

        created: list[TestCase] = []
        for item in candidates[:max_cases]:
            title = str(item.get("title", "Generated Test Case"))[:235]
            steps = item.get("steps") or [{"action": "goto", "value": project.base_url}]
            target_url = item.get("target_url") or project.base_url
            priority = item.get("priority", "medium")
            category = item.get("category", "positive")
            script = _build_playwright_script_for_case(title, target_url, steps)
            is_valid, reason = validate_playwright_script(script)
            if not is_valid:
                logger.warning("Rejected unsafe AI-generated script: %s", reason)
                continue

            tc = TestCase(
                project_id=project.id,
                suite_id=suite_id,
                title=title,
                description=str(item.get("description", "")),
                test_type=item.get("test_type", "functional"),
                category=category,
                priority=priority,
                risk_score=_priority_to_risk(priority, category),
                target_url=target_url,
                steps=steps,
                expected_result=str(item.get("expected_result", "")),
                playwright_script=script,
                self_healing_locators=[
                    {"selector": s.get("selector"), "fallbacks": s.get("fallbacks", [])}
                    for s in steps
                    if s.get("selector")
                ],
                is_ai_generated=True,
                status="ready",
            )
            db.add(tc)
            created.append(tc)

        db.commit()
        for tc in created:
            db.refresh(tc)

        duration_ms = int((time.perf_counter() - start) * 1000)
        _record_agent_task(
            db,
            "test_generation",
            None,
            project.id,
            "Generate prioritized test cases",
            {"workflows": len(workflows), "prompt": natural_language_prompt},
            {"generated_count": len(created), "ai_mode": ai_mode},
            duration_ms,
        )
        return created, ai_mode


class BugDetectionAndAnalysisOrchestrator:
    """Runs LangGraph workflow: Execution -> Bug Detection -> Bug Analysis -> Regression -> Reporting."""

    def __init__(self) -> None:
        self.engine = PlaywrightAutomationEngine()

    def _compute_fingerprint(self, project_id: int, category: str, title: str) -> str:
        raw = f"{project_id}:{category}:{title.lower().strip()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    async def execute_pipeline(
        self,
        db: Session,
        execution: TestExecution,
        project: Project,
        test_cases: list[TestCase],
    ) -> TestExecution:
        settings = get_settings()
        artifacts_dir = settings.artifacts_path
        execution.status = "running"
        execution.started_at = datetime.now(timezone.utc)
        execution.total_tests = len(test_cases)
        db.commit()

        await event_manager.broadcast_execution_event(
            execution.id,
            "execution_started",
            {"project_id": project.id, "total_tests": len(test_cases)},
        )

        # Build LangGraph orchestration graph for this execution
        async def node_requirement_check(state: QAWorkflowState) -> dict[str, Any]:
            req_agent = RequirementAnalysisAgent()
            res = await req_agent.run(db, project, execution_id=execution.id)
            return {
                "scan_summary": res["scan"],
                "requirements": res["workflows"],
                "ai_mode": res["ai_mode"],
                "agent_events": [{"agent": "Requirement Analysis Agent", "status": "completed"}],
            }

        async def node_autonomous_execution(state: QAWorkflowState) -> dict[str, Any]:
            start = time.perf_counter()
            results_payload: list[dict[str, Any]] = []
            passed = 0
            failed = 0

            # Order by risk_score descending (Risk-Based Testing)
            ordered_cases = sorted(test_cases, key=lambda c: c.risk_score, reverse=True)

            for tc in ordered_cases:
                await event_manager.broadcast_execution_event(
                    execution.id,
                    "test_running",
                    {"test_case_id": tc.id, "title": tc.title},
                )
                shot_name = f"exec_{execution.id}_tc_{tc.id}.png"
                shot_path = str(artifacts_dir / "screenshots" / shot_name)

                if tc.test_type == "api":
                    api_res = await run_api_endpoint_check(tc.target_url or project.base_url)
                    res_data = {
                        "status": api_res["status"],
                        "duration_ms": api_res["duration_ms"],
                        "error_message": api_res["error_message"],
                        "logs": [f"HTTP {api_res['status_code']} (expected {api_res['expected_status']})"],
                        "console_errors": [],
                        "network_failures": []
                        if api_res["status"] == "passed"
                        else [{"url": tc.target_url, "status": api_res["status_code"]}],
                        "broken_links": [],
                        "ui_issues": [],
                        "screenshot_path": None,
                    }
                else:
                    res_data = await self.engine.execute_steps(
                        tc.target_url or project.base_url,
                        tc.steps or [],
                        shot_path,
                    )

                if res_data["status"] == "passed":
                    passed += 1
                else:
                    failed += 1

                tr = TestResult(
                    execution_id=execution.id,
                    test_case_id=tc.id,
                    status=res_data["status"],
                    duration_ms=res_data["duration_ms"],
                    error_message=res_data["error_message"],
                    logs=res_data["logs"],
                    console_errors=res_data["console_errors"],
                    network_failures=res_data["network_failures"],
                    broken_links=res_data["broken_links"],
                    ui_issues=res_data["ui_issues"],
                )
                db.add(tr)
                db.flush()

                if res_data.get("screenshot_path") and Path(res_data["screenshot_path"]).exists():
                    # Check previous screenshot baseline for visual regression diff
                    prev_shot = (
                        db.query(Screenshot)
                        .join(TestResult, Screenshot.test_result_id == TestResult.id)
                        .filter(TestResult.test_case_id == tc.id, TestResult.id != tr.id)
                        .order_by(Screenshot.id.desc())
                        .first()
                    )
                    diff_score = None
                    baseline = None
                    if prev_shot and Path(prev_shot.file_path).exists():
                        diff_score = compute_screenshot_diff(res_data["screenshot_path"], prev_shot.file_path)
                        baseline = prev_shot.file_path

                    db.add(
                        Screenshot(
                            test_result_id=tr.id,
                            file_path=res_data["screenshot_path"],
                            caption=f"{tc.title} ({res_data['status']})",
                            diff_score=diff_score,
                            baseline_path=baseline,
                        )
                    )

                db.commit()
                results_payload.append(
                    {
                        "test_result_id": tr.id,
                        "test_case_id": tc.id,
                        "test_title": tc.title,
                        "priority": tc.priority,
                        **res_data,
                    }
                )
                await event_manager.broadcast_execution_event(
                    execution.id,
                    "test_completed",
                    {"test_case_id": tc.id, "title": tc.title, "status": res_data["status"]},
                )

            execution.passed_tests = passed
            execution.failed_tests = failed
            execution.duration_ms = int((time.perf_counter() - start) * 1000)
            db.commit()

            _record_agent_task(
                db,
                "autonomous_execution",
                execution.id,
                project.id,
                "Execute browser and API test suite",
                {"total_tests": len(ordered_cases)},
                {"passed": passed, "failed": failed},
                execution.duration_ms,
            )
            return {
                "execution_results": results_payload,
                "agent_events": [{"agent": "Autonomous Execution Agent", "status": "completed"}],
            }

        async def node_bug_detection(state: QAWorkflowState) -> dict[str, Any]:
            start = time.perf_counter()
            raw_bugs: list[dict[str, Any]] = []
            scan = state.get("scan_summary", {})

            for bl in scan.get("broken_links", []):
                raw_bugs.append(
                    {
                        "category": "broken_link",
                        "title": f"Broken link detected: {bl.get('url', '')[:120]}",
                        "description": f"Link probe failed with status/error: {bl}",
                        "test_result_id": None,
                        "debug_info": bl,
                    }
                )

            for ui in scan.get("ui_issues", []):
                raw_bugs.append(
                    {
                        "category": "ui",
                        "title": f"UI Issue: {ui.get('type', 'layout')}",
                        "description": ui.get("message", "Layout issue detected."),
                        "test_result_id": None,
                        "debug_info": ui,
                    }
                )

            for r in state.get("execution_results", []):
                if r["status"] != "passed":
                    raw_bugs.append(
                        {
                            "category": "functional",
                            "title": f"Test Failure: {r['test_title'][:160]}",
                            "description": r.get("error_message") or "Assertion failed during execution.",
                            "test_result_id": r["test_result_id"],
                            "debug_info": {"logs": r.get("logs", []), "test_case_id": r["test_case_id"]},
                        }
                    )
                for ce in r.get("console_errors", []):
                    raw_bugs.append(
                        {
                            "category": "console",
                            "title": f"Console Error on {r['test_title'][:120]}",
                            "description": ce.get("text", "Uncaught browser console error"),
                            "test_result_id": r["test_result_id"],
                            "debug_info": ce,
                        }
                    )
                for nf in r.get("network_failures", []):
                    raw_bugs.append(
                        {
                            "category": "network",
                            "title": f"Failed Network Request ({nf.get('status')}) - {nf.get('url', '')[:100]}",
                            "description": f"Request {nf.get('method', 'GET')} {nf.get('url')} returned HTTP {nf.get('status')}.",
                            "test_result_id": r["test_result_id"],
                            "debug_info": nf,
                        }
                    )

            _record_agent_task(
                db,
                "bug_detection",
                execution.id,
                project.id,
                "Scan execution telemetry for defects",
                {"results_analyzed": len(state.get("execution_results", []))},
                {"raw_bugs_found": len(raw_bugs)},
                int((time.perf_counter() - start) * 1000),
            )
            return {
                "detected_bugs": raw_bugs,
                "agent_events": [{"agent": "Bug Detection Agent", "status": "completed"}],
            }

        async def node_bug_analysis(state: QAWorkflowState) -> dict[str, Any]:
            start = time.perf_counter()
            provider, ai_mode = get_llm_provider()
            saved_bugs: list[dict[str, Any]] = []

            for raw in state.get("detected_bugs", []):
                fp = self._compute_fingerprint(project.id, raw["category"], raw["title"])
                existing = (
                    db.query(Bug)
                    .filter(Bug.project_id == project.id, Bug.fingerprint == fp)
                    .first()
                )
                is_reopened = False
                if existing:
                    existing.occurrence_count += 1
                    existing.execution_id = execution.id
                    if existing.status == "resolved":
                        existing.status = "reopened"
                        existing.is_regression = True
                        is_reopened = True
                    db.commit()
                    saved_bugs.append(
                        {
                            "id": existing.id,
                            "title": existing.title,
                            "severity": existing.severity,
                            "category": existing.category,
                            "deduplicated": True,
                            "reopened": is_reopened,
                        }
                    )
                    continue

                severity = "medium"
                root_cause = "Unhandled application state or missing validation check."
                suggested_fix = "Inspect failing component/endpoint logs and add defensive validation."

                if raw["category"] in ("functional", "network") and "500" in raw["description"]:
                    severity = "critical"
                    root_cause = "Backend server returned an unhandled 5xx error."
                    suggested_fix = "Check backend stack trace, add exception handling, and verify upstream dependencies."
                elif raw["category"] == "functional":
                    severity = "high"
                    root_cause = f"Assertion or locator expectation failed: {raw['description'][:180]}"
                    suggested_fix = "Verify UI selector stability, response timing, and expected DOM state."
                elif raw["category"] == "broken_link":
                    severity = "medium"
                    root_cause = "Target route or static asset returned 4xx/unreachable."
                    suggested_fix = "Update broken href target or restore the missing route/resource."
                elif raw["category"] == "ui":
                    severity = "low" if "alt" in raw["title"].lower() else "medium"
                    root_cause = "CSS layout constraint or missing accessibility attribute."
                    suggested_fix = "Apply responsive container constraints (overflow-x / max-w-full) and aria/alt attributes."

                if ai_mode == "openai":
                    llm_fix = await provider.generate_json(
                        "You are a Senior Bug Analysis Agent. Return JSON with keys: severity (critical|high|medium|low), root_cause, suggested_fix.",
                        f"Bug: {raw['title']}\nCategory: {raw['category']}\nDetails: {raw['description']}",
                    )
                    if llm_fix:
                        severity = llm_fix.get("severity", severity)
                        root_cause = llm_fix.get("root_cause", root_cause)
                        suggested_fix = llm_fix.get("suggested_fix", suggested_fix)

                bug = Bug(
                    project_id=project.id,
                    execution_id=execution.id,
                    test_result_id=raw.get("test_result_id"),
                    title=raw["title"][:235],
                    description=raw["description"],
                    category=raw["category"],
                    severity=severity,
                    status="open",
                    fingerprint=fp,
                    root_cause=root_cause,
                    suggested_fix=suggested_fix,
                    debug_info=raw.get("debug_info", {}),
                    is_regression=False,
                )
                db.add(bug)
                db.commit()
                db.refresh(bug)
                saved_bugs.append(
                    {
                        "id": bug.id,
                        "title": bug.title,
                        "severity": bug.severity,
                        "category": bug.category,
                        "deduplicated": False,
                        "reopened": False,
                    }
                )

            _record_agent_task(
                db,
                "bug_analysis",
                execution.id,
                project.id,
                "Analyze root causes, severity, and deduplication",
                {"bugs_input": len(state.get("detected_bugs", []))},
                {"bugs_persisted": len(saved_bugs)},
                int((time.perf_counter() - start) * 1000),
            )
            return {
                "analyzed_bugs": saved_bugs,
                "agent_events": [{"agent": "Bug Analysis Agent", "status": "completed"}],
            }

        async def node_regression_check(state: QAWorkflowState) -> dict[str, Any]:
            start = time.perf_counter()
            prev_exec = (
                db.query(TestExecution)
                .filter(
                    TestExecution.project_id == project.id,
                    TestExecution.id != execution.id,
                    TestExecution.status == "completed",
                )
                .order_by(TestExecution.id.desc())
                .first()
            )
            reopened = [b for b in state.get("analyzed_bugs", []) if b.get("reopened")]
            new_bugs = [b for b in state.get("analyzed_bugs", []) if not b.get("deduplicated")]
            prev_failed = prev_exec.failed_tests if prev_exec else 0
            delta_failed = execution.failed_tests - prev_failed

            reg_summary = {
                "previous_execution_id": prev_exec.id if prev_exec else None,
                "previous_failed_tests": prev_failed,
                "current_failed_tests": execution.failed_tests,
                "failure_delta": delta_failed,
                "newly_introduced_bugs": len(new_bugs),
                "reopened_bugs": len(reopened),
                "recommendation": (
                    "Investigate newly introduced failures and reopened regressions immediately."
                    if (delta_failed > 0 or reopened)
                    else "Stability maintained compared to baseline execution."
                ),
            }
            execution.regression_summary = reg_summary
            db.commit()

            _record_agent_task(
                db,
                "regression_testing",
                execution.id,
                project.id,
                "Compare current run against baseline execution",
                {"previous_execution_id": reg_summary["previous_execution_id"]},
                reg_summary,
                int((time.perf_counter() - start) * 1000),
            )
            return {
                "regression_summary": reg_summary,
                "agent_events": [{"agent": "Regression Testing Agent", "status": "completed"}],
            }

        async def node_reporting(state: QAWorkflowState) -> dict[str, Any]:
            start = time.perf_counter()
            pass_rate = (
                round((execution.passed_tests / execution.total_tests) * 100.0, 2)
                if execution.total_tests > 0
                else 0.0
            )
            summary = (
                f"Executed {execution.total_tests} automated test(s) for '{project.name}': "
                f"{execution.passed_tests} passed, {execution.failed_tests} failed "
                f"({pass_rate}% pass rate) in {execution.duration_ms}ms. "
                f"Detected {len(state.get('analyzed_bugs', []))} bug signal(s)."
            )
            execution.ai_summary = summary
            execution.status = "completed"
            execution.completed_at = datetime.now(timezone.utc)
            db.commit()

            db.add(
                ExecutionHistory(
                    project_id=project.id,
                    execution_id=execution.id,
                    pass_rate=pass_rate,
                    total_tests=execution.total_tests,
                    passed_tests=execution.passed_tests,
                    failed_tests=execution.failed_tests,
                    bugs_detected=len(state.get("analyzed_bugs", [])),
                    duration_ms=execution.duration_ms,
                )
            )

            results_rows = (
                db.query(TestResult).filter(TestResult.execution_id == execution.id).all()
            )
            bugs_rows = db.query(Bug).filter(Bug.execution_id == execution.id).all()
            pdf_path = generate_pdf_report(project, execution, results_rows, bugs_rows)
            csv_path = generate_csv_report(project, execution, results_rows)

            report = Report(
                project_id=project.id,
                execution_id=execution.id,
                title=f"QA Execution Report #{execution.id} - {project.name}",
                summary=summary,
                metrics={
                    "pass_rate": pass_rate,
                    "total_tests": execution.total_tests,
                    "passed_tests": execution.passed_tests,
                    "failed_tests": execution.failed_tests,
                    "bugs_count": len(bugs_rows),
                    "duration_ms": execution.duration_ms,
                },
                pdf_path=pdf_path,
                csv_path=csv_path,
            )
            db.add(report)

            if execution.triggered_by_id:
                db.add(
                    Notification(
                        user_id=execution.triggered_by_id,
                        title=f"Test Run #{execution.id} Completed",
                        message=summary,
                        level="success" if execution.failed_tests == 0 else "warning",
                    )
                )
            db.commit()
            db.refresh(report)

            _record_agent_task(
                db,
                "reporting",
                execution.id,
                project.id,
                "Generate PDF/CSV QA reports and execution history",
                {"execution_id": execution.id},
                {"report_id": report.id, "pdf_path": pdf_path, "csv_path": csv_path},
                int((time.perf_counter() - start) * 1000),
            )
            await event_manager.broadcast_execution_event(
                execution.id,
                "execution_completed",
                {
                    "status": "completed",
                    "passed": execution.passed_tests,
                    "failed": execution.failed_tests,
                    "report_id": report.id,
                },
            )
            return {
                "report_info": {"report_id": report.id, "pdf_path": pdf_path, "csv_path": csv_path},
                "agent_events": [{"agent": "Reporting Agent", "status": "completed"}],
            }

        graph = StateGraph(QAWorkflowState)
        graph.add_node("requirement_check", node_requirement_check)
        graph.add_node("autonomous_execution", node_autonomous_execution)
        graph.add_node("bug_detection", node_bug_detection)
        graph.add_node("bug_analysis", node_bug_analysis)
        graph.add_node("regression_check", node_regression_check)
        graph.add_node("reporting", node_reporting)

        graph.add_edge(START, "requirement_check")
        graph.add_edge("requirement_check", "autonomous_execution")
        graph.add_edge("autonomous_execution", "bug_detection")
        graph.add_edge("bug_detection", "bug_analysis")
        graph.add_edge("bug_analysis", "regression_check")
        graph.add_edge("regression_check", "reporting")
        graph.add_edge("reporting", END)

        compiled = graph.compile()
        initial_state: QAWorkflowState = {
            "project_id": project.id,
            "execution_id": execution.id,
            "base_url": project.base_url,
            "scan_summary": project.scan_summary or {},
            "requirements": [],
            "test_cases": [],
            "execution_results": [],
            "detected_bugs": [],
            "analyzed_bugs": [],
            "regression_summary": {},
            "report_info": {},
            "agent_events": [],
            "ai_mode": settings.effective_ai_mode,
        }
        await compiled.ainvoke(initial_state)
        db.refresh(execution)
        return execution
