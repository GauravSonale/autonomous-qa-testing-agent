"""Bug tracking, AI agents status, reports, analytics, schedules, and notifications routes."""

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.registry import extension_registry
from app.api.deps import get_authorized_project, get_current_user, require_roles
from app.core.config import get_settings
from app.core.scheduler import compute_next_run, execute_schedule_job
from app.db.models import (
    AI_Agent,
    AgentTask,
    Bug,
    ExecutionHistory,
    Notification,
    Project,
    Report,
    TestCase,
    TestExecution,
    TestSchedule,
    User,
)
from app.db.session import get_db
from app.schemas import (
    AIAgentOut,
    BugOut,
    BugUpdate,
    DashboardOverviewOut,
    NotificationOut,
    ReportOut,
    ScheduleCreate,
    ScheduleOut,
    TestExecutionOut,
)

bugs_router = APIRouter(prefix="/bugs", tags=["Bugs"])
agents_router = APIRouter(prefix="/agents", tags=["AI Agents"])
reports_router = APIRouter(prefix="/reports", tags=["Reports"])
analytics_router = APIRouter(prefix="/analytics", tags=["Analytics"])
schedules_router = APIRouter(prefix="/schedules", tags=["Schedules"])
notifications_router = APIRouter(prefix="/notifications", tags=["Notifications"])


@bugs_router.get("", response_model=list[BugOut])
def list_bugs(
    project_id: int | None = None,
    severity: str | None = None,
    status_filter: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(Bug).join(Project, Bug.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(Bug.project_id == project_id)
    if severity:
        query = query.filter(Bug.severity == severity)
    if status_filter:
        query = query.filter(Bug.status == status_filter)
    return query.order_by(Bug.id.desc()).all()


@bugs_router.patch("/{bug_id}", response_model=BugOut)
def update_bug(
    bug_id: int,
    payload: BugUpdate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    bug = db.query(Bug).filter(Bug.id == bug_id).first()
    if not bug:
        raise HTTPException(status_code=404, detail="Bug not found.")
    get_authorized_project(bug.project_id, db, current_user)
    if payload.status:
        bug.status = payload.status
    if payload.severity:
        bug.severity = payload.severity
    db.commit()
    db.refresh(bug)
    return bug


@agents_router.get("", response_model=list[AIAgentOut])
def list_ai_agents(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(AI_Agent).order_by(AI_Agent.id.asc()).all()


@agents_router.get("/tasks")
def list_agent_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tasks = db.query(AgentTask).order_by(AgentTask.id.desc()).limit(50).all()
    agents_map = {a.id: a.name for a in db.query(AI_Agent).all()}
    return [
        {
            "id": t.id,
            "agent_id": t.agent_id,
            "agent_name": agents_map.get(t.agent_id, "Agent"),
            "execution_id": t.execution_id,
            "project_id": t.project_id,
            "task_name": t.task_name,
            "status": t.status,
            "duration_ms": t.duration_ms,
            "output_payload": t.output_payload,
            "created_at": t.created_at,
        }
        for t in tasks
    ]


@agents_router.get("/extensions")
def list_future_extensions(_current_user: User = Depends(get_current_user)):
    return extension_registry.list_extensions()


@reports_router.get("", response_model=list[ReportOut])
def list_reports(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(Report).join(Project, Report.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(Report.project_id == project_id)
    return query.order_by(Report.id.desc()).all()


@reports_router.get("/{report_id}/download/{fmt}")
def download_report_file(
    report_id: int,
    fmt: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    get_authorized_project(report.project_id, db, current_user)

    if fmt == "pdf":
        if not report.pdf_path or not Path(report.pdf_path).exists():
            raise HTTPException(status_code=404, detail="PDF file unavailable.")
        return FileResponse(
            report.pdf_path,
            media_type="application/pdf",
            filename=Path(report.pdf_path).name,
        )
    if fmt == "csv":
        if not report.csv_path or not Path(report.csv_path).exists():
            raise HTTPException(status_code=404, detail="CSV file unavailable.")
        return FileResponse(
            report.csv_path,
            media_type="text/csv",
            filename=Path(report.csv_path).name,
        )
    raise HTTPException(status_code=400, detail="Format must be 'pdf' or 'csv'.")


@analytics_router.get("/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    role_name = current_user.role.name if current_user.role else ""

    proj_q = db.query(Project)
    if role_name != "admin":
        proj_q = proj_q.filter(Project.owner_id == current_user.id)
    projects = proj_q.all()
    project_ids = [p.id for p in projects]

    if not project_ids:
        return DashboardOverviewOut(
            total_projects=0,
            total_test_cases=0,
            passed_tests=0,
            failed_tests=0,
            pending_tests=0,
            detected_bugs=0,
            test_coverage=0.0,
            automation_success_rate=0.0,
            ai_mode=settings.effective_ai_mode,
            recent_executions=[],
            severity_breakdown={"critical": 0, "high": 0, "medium": 0, "low": 0},
            trend_series=[],
        )

    total_test_cases = (
        db.query(func.count(TestCase.id)).filter(TestCase.project_id.in_(project_ids)).scalar() or 0
    )
    execs = (
        db.query(TestExecution)
        .filter(TestExecution.project_id.in_(project_ids))
        .order_by(TestExecution.id.desc())
        .all()
    )
    passed = sum(e.passed_tests for e in execs)
    failed = sum(e.failed_tests for e in execs)
    pending = sum(e.total_tests for e in execs if e.status in ("queued", "running"))
    total_ran = passed + failed
    success_rate = round((passed / total_ran) * 100.0, 2) if total_ran > 0 else 0.0

    # Coverage estimate: distinct test cases executed out of total test cases
    executed_cases_count = (
        db.query(func.count(func.distinct(TestCase.id)))
        .filter(TestCase.project_id.in_(project_ids), TestCase.test_results.any())
        .scalar()
        or 0
    )
    coverage = round((executed_cases_count / total_test_cases) * 100.0, 2) if total_test_cases > 0 else 0.0

    bugs = db.query(Bug).filter(Bug.project_id.in_(project_ids)).all()
    sev = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for b in bugs:
        if b.severity in sev:
            sev[b.severity] += 1

    hist = (
        db.query(ExecutionHistory)
        .filter(ExecutionHistory.project_id.in_(project_ids))
        .order_by(ExecutionHistory.id.asc())
        .limit(20)
        .all()
    )
    trend = [
        {
            "label": f"Run #{h.execution_id}",
            "pass_rate": h.pass_rate,
            "passed": h.passed_tests,
            "failed": h.failed_tests,
            "bugs": h.bugs_detected,
            "duration_ms": h.duration_ms,
        }
        for h in hist
    ]

    return DashboardOverviewOut(
        total_projects=len(projects),
        total_test_cases=total_test_cases,
        passed_tests=passed,
        failed_tests=failed,
        pending_tests=pending,
        detected_bugs=len(bugs),
        test_coverage=coverage,
        automation_success_rate=success_rate,
        ai_mode=settings.effective_ai_mode,
        recent_executions=[TestExecutionOut.model_validate(e) for e in execs[:8]],
        severity_breakdown=sev,
        trend_series=trend,
    )


@analytics_router.get("/history")
def get_execution_history(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(ExecutionHistory).join(Project, ExecutionHistory.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(ExecutionHistory.project_id == project_id)
    rows = query.order_by(ExecutionHistory.id.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "execution_id": r.execution_id,
            "pass_rate": r.pass_rate,
            "total_tests": r.total_tests,
            "passed_tests": r.passed_tests,
            "failed_tests": r.failed_tests,
            "bugs_detected": r.bugs_detected,
            "duration_ms": r.duration_ms,
            "recorded_at": r.recorded_at,
        }
        for r in rows
    ]


@analytics_router.get("/recommendations")
def get_coverage_recommendations(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate AI/risk-based test coverage recommendations for user projects."""
    role_name = current_user.role.name if current_user.role else ""
    proj_q = db.query(Project)
    if role_name != "admin":
        proj_q = proj_q.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        proj_q = proj_q.filter(Project.id == project_id)
    projects = proj_q.all()

    recommendations: list[dict[str, str]] = []
    for p in projects:
        cases = db.query(TestCase).filter(TestCase.project_id == p.id).all()
        categories = {c.category for c in cases}
        types = {c.test_type for c in cases}
        scan = p.scan_summary or {}

        if not cases:
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "critical",
                    "area": "Initial Coverage",
                    "recommendation": "No test cases defined. Run AI Test Generation to synthesize baseline functional and UI tests.",
                }
            )
            continue
        if "negative" not in categories:
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "high",
                    "area": "Negative Testing",
                    "recommendation": "Add negative test cases (invalid inputs, 404/401 error paths) to validate defensive error handling.",
                }
            )
        if "boundary" not in categories:
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "medium",
                    "area": "Boundary Values",
                    "recommendation": "Add boundary-value tests for form fields (empty strings, max-length payloads).",
                }
            )
        if "api" not in types:
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "medium",
                    "area": "API Contract Coverage",
                    "recommendation": "Register backend API health/endpoint assertions under Automation to catch 4xx/5xx regressions early.",
                }
            )
        if scan.get("forms_count", 0) > 0 and not any("form" in c.title.lower() for c in cases):
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "high",
                    "area": "Form Validation",
                    "recommendation": f"Detected {scan['forms_count']} HTML form(s); verify required field validation and submission flows.",
                }
            )

        open_critical = (
            db.query(Bug)
            .filter(Bug.project_id == p.id, Bug.status.in_(["open", "reopened"]), Bug.severity.in_(["critical", "high"]))
            .count()
        )
        if open_critical > 0:
            recommendations.append(
                {
                    "project": p.name,
                    "priority": "critical",
                    "area": "Regression Risk",
                    "recommendation": f"{open_critical} open high/critical bug(s) require targeted regression verification after fix.",
                }
            )

    return recommendations


@schedules_router.get("", response_model=list[ScheduleOut])
def list_schedules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(TestSchedule).join(Project, TestSchedule.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    return query.order_by(TestSchedule.id.desc()).all()


@schedules_router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    get_authorized_project(payload.project_id, db, current_user)
    sched = TestSchedule(
        **payload.model_dump(),
        next_run_at=compute_next_run(payload.cron_expression),
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return sched


@schedules_router.patch("/{schedule_id}/toggle", response_model=ScheduleOut)
def toggle_schedule(
    schedule_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    sched = db.query(TestSchedule).filter(TestSchedule.id == schedule_id).first()
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    get_authorized_project(sched.project_id, db, current_user)
    sched.is_active = not sched.is_active
    db.commit()
    db.refresh(sched)
    return sched


@schedules_router.post("/{schedule_id}/run-now")
async def run_schedule_immediately(
    schedule_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    sched = db.query(TestSchedule).filter(TestSchedule.id == schedule_id).first()
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    get_authorized_project(sched.project_id, db, current_user)
    exec_id = await execute_schedule_job(schedule_id)
    if exec_id is None:
        raise HTTPException(status_code=500, detail="Scheduled execution failed.")
    return {"schedule_id": schedule_id, "execution_id": exec_id, "status": "completed"}


@schedules_router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    sched = db.query(TestSchedule).filter(TestSchedule.id == schedule_id).first()
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    get_authorized_project(sched.project_id, db, current_user)
    db.delete(sched)
    db.commit()
    return None


@notifications_router.get("", response_model=list[NotificationOut])
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.id.desc())
        .limit(30)
        .all()
    )


@notifications_router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif
