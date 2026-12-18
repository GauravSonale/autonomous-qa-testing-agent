"""Test execution orchestration, WebSocket streaming, screenshots, and API testing routes."""

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.agents.orchestrator import (
    BugDetectionAndAnalysisOrchestrator,
    RequirementAnalysisAgent,
    TestCaseGenerationAgent,
)
from app.api.deps import get_authorized_project, get_current_user, require_roles
from app.automation.playwright_engine import run_api_endpoint_check
from app.core.events import event_manager
from app.core.url_validator import UnsafeTargetURLError, validate_target_url
from app.db.models import APIConfiguration, Project, Screenshot, TestCase, TestExecution, TestResult, User
from app.db.session import get_db
from app.schemas import APIConfigCreate, APIConfigOut, ExecutionTriggerRequest, TestExecutionOut, TestResultOut

router = APIRouter(prefix="/executions", tags=["Test Execution"])


@router.get("", response_model=list[TestExecutionOut])
def list_executions(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(TestExecution).join(Project, TestExecution.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(TestExecution.project_id == project_id)
    return query.order_by(TestExecution.id.desc()).limit(50).all()


@router.post("/run", response_model=TestExecutionOut, status_code=status.HTTP_201_CREATED)
async def trigger_execution(
    payload: ExecutionTriggerRequest,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    """One-click autonomous execution across LangGraph agents and Playwright browser sessions."""
    project = get_authorized_project(payload.project_id, db, current_user)
    try:
        validate_target_url(project.base_url)
    except UnsafeTargetURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    query = db.query(TestCase).filter(TestCase.project_id == project.id)
    if payload.suite_id:
        query = query.filter(TestCase.suite_id == payload.suite_id)
    if payload.test_case_ids:
        query = query.filter(TestCase.id.in_(payload.test_case_ids))
    cases = query.all()

    # If the user clicks Run on a fresh project before generating cases, auto-generate them first
    if not cases:
        req_out = await RequirementAnalysisAgent().run(db, project)
        cases, _ = await TestCaseGenerationAgent().generate(db, project, req_out["workflows"], max_cases=5)

    execution = TestExecution(
        project_id=project.id,
        suite_id=payload.suite_id,
        triggered_by_id=current_user.id,
        execution_mode=payload.execution_mode,
        status="queued",
        total_tests=len(cases),
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)

    orchestrator = BugDetectionAndAnalysisOrchestrator()
    completed = await orchestrator.execute_pipeline(db, execution, project, cases)
    return completed


@router.get("/{execution_id}", response_model=TestExecutionOut)
def get_execution(
    execution_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    execution = db.query(TestExecution).filter(TestExecution.id == execution_id).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found.")
    get_authorized_project(execution.project_id, db, current_user)
    return execution


@router.get("/{execution_id}/results")
def get_execution_results(
    execution_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    execution = db.query(TestExecution).filter(TestExecution.id == execution_id).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found.")
    get_authorized_project(execution.project_id, db, current_user)

    rows = db.query(TestResult).filter(TestResult.execution_id == execution_id).all()
    payload = []
    for r in rows:
        shots = db.query(Screenshot).filter(Screenshot.test_result_id == r.id).all()
        tc = db.query(TestCase).filter(TestCase.id == r.test_case_id).first()
        payload.append(
            {
                **TestResultOut.model_validate(r).model_dump(),
                "test_title": tc.title if tc else f"Test #{r.test_case_id}",
                "screenshots": [
                    {
                        "id": s.id,
                        "caption": s.caption,
                        "diff_score": s.diff_score,
                        "url": f"/api/v1/executions/screenshots/{s.id}",
                    }
                    for s in shots
                ],
            }
        )
    return payload


@router.get("/screenshots/{screenshot_id}")
def download_screenshot(screenshot_id: int, db: Session = Depends(get_db)):
    shot = db.query(Screenshot).filter(Screenshot.id == screenshot_id).first()
    if not shot or not Path(shot.file_path).exists():
        raise HTTPException(status_code=404, detail="Screenshot artifact not found.")
    return FileResponse(shot.file_path, media_type="image/png")


@router.get("/api-configs/list", response_model=list[APIConfigOut])
def list_api_configs(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(APIConfiguration).join(Project, APIConfiguration.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(APIConfiguration.project_id == project_id)
    return query.order_by(APIConfiguration.id.desc()).all()


@router.post("/api-configs", response_model=APIConfigOut, status_code=status.HTTP_201_CREATED)
def create_api_config(
    payload: APIConfigCreate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    get_authorized_project(payload.project_id, db, current_user)
    try:
        safe_url = validate_target_url(payload.endpoint_url)
    except UnsafeTargetURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cfg = APIConfiguration(
        project_id=payload.project_id,
        name=payload.name.strip(),
        endpoint_url=safe_url,
        http_method=payload.http_method,
        headers=payload.headers,
        payload_template=payload.payload_template,
        expected_status=payload.expected_status,
    )
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


@router.post("/api-configs/{config_id}/test")
async def run_saved_api_test(
    config_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    cfg = db.query(APIConfiguration).filter(APIConfiguration.id == config_id).first()
    if not cfg:
        raise HTTPException(status_code=404, detail="API configuration not found.")
    get_authorized_project(cfg.project_id, db, current_user)
    return await run_api_endpoint_check(
        endpoint_url=cfg.endpoint_url,
        method=cfg.http_method,
        headers=cfg.headers,
        payload=cfg.payload_template,
        expected_status=cfg.expected_status,
    )


@router.websocket("/ws/live")
async def global_execution_ws(websocket: WebSocket):
    await event_manager.connect_global(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await event_manager.disconnect(websocket)


@router.websocket("/ws/{execution_id}")
async def execution_ws(websocket: WebSocket, execution_id: int):
    await event_manager.connect_execution(execution_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await event_manager.disconnect(websocket, execution_id)
