"""Project management and autonomous website scanning routes."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import RequirementAnalysisAgent
from app.api.deps import get_authorized_project, get_current_user, require_roles
from app.core.logging import record_audit_log
from app.core.url_validator import UnsafeTargetURLError, validate_target_url
from app.db.models import Project, TestSuite, User
from app.db.session import get_db
from app.schemas import ProjectCreate, ProjectOut, ProjectUpdate, TestSuiteCreate, TestSuiteOut

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(Project)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    return query.order_by(Project.id.desc()).all()


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    if not payload.permission_confirmed:
        raise HTTPException(
            status_code=400,
            detail="You must confirm ownership or authorization before registering a target URL.",
        )
    try:
        safe_url = validate_target_url(payload.base_url)
    except UnsafeTargetURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    project = Project(
        owner_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        base_url=safe_url,
        permission_confirmed=True,
        status="active",
        scan_summary={},
    )
    db.add(project)
    db.flush()
    # Create a default functional suite for convenience
    db.add(
        TestSuite(
            project_id=project.id,
            name="Core Functional & Regression Suite",
            description="Default automated test suite",
            suite_type="functional",
        )
    )
    db.commit()
    db.refresh(project)
    record_audit_log(
        db,
        action="project_create",
        resource_type="project",
        resource_id=str(project.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"base_url": safe_url},
    )
    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_authorized_project(project_id, db, current_user)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, db, current_user)
    if payload.base_url is not None:
        try:
            project.base_url = validate_target_url(payload.base_url)
        except UnsafeTargetURLError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.permission_confirmed is not None:
        project.permission_confirmed = payload.permission_confirmed
    if payload.status is not None:
        project.status = payload.status
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, db, current_user)
    db.delete(project)
    db.commit()
    return None


@router.post("/{project_id}/scan")
async def scan_project_website(
    project_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    """Run Playwright Requirement Analysis Agent to crawl DOM, forms, links, and layout health."""
    project = get_authorized_project(project_id, db, current_user)
    try:
        validate_target_url(project.base_url)
    except UnsafeTargetURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Force a fresh scan
    project.scan_summary = {}
    db.commit()
    agent = RequirementAnalysisAgent()
    result = await agent.run(db, project)
    project.last_scanned_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(project)
    return {
        "project": ProjectOut.model_validate(project),
        "scan": result["scan"],
        "workflows": result["workflows"],
        "ai_mode": result["ai_mode"],
    }


@router.get("/{project_id}/suites", response_model=list[TestSuiteOut])
def list_suites(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_authorized_project(project_id, db, current_user)
    return (
        db.query(TestSuite)
        .filter(TestSuite.project_id == project_id)
        .order_by(TestSuite.id.asc())
        .all()
    )


@router.post("/suites", response_model=TestSuiteOut, status_code=status.HTTP_201_CREATED)
def create_suite(
    payload: TestSuiteCreate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    get_authorized_project(payload.project_id, db, current_user)
    suite = TestSuite(**payload.model_dump())
    db.add(suite)
    db.commit()
    db.refresh(suite)
    return suite
