"""Test case management and AI-powered test case generation routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import RequirementAnalysisAgent, TestCaseGenerationAgent
from app.api.deps import get_authorized_project, get_current_user, require_roles
from app.automation.script_validator import validate_playwright_script
from app.core.url_validator import UnsafeTargetURLError, validate_target_url
from app.db.models import Project, TestCase, User
from app.db.session import get_db
from app.schemas import AIGenerateTestsRequest, TestCaseCreate, TestCaseOut, TestCaseUpdate

router = APIRouter(prefix="/test-cases", tags=["Test Cases"])


@router.get("", response_model=list[TestCaseOut])
def list_test_cases(
    project_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    query = db.query(TestCase).join(Project, TestCase.project_id == Project.id)
    if role_name != "admin":
        query = query.filter(Project.owner_id == current_user.id)
    if project_id is not None:
        get_authorized_project(project_id, db, current_user)
        query = query.filter(TestCase.project_id == project_id)
    return query.order_by(TestCase.risk_score.desc(), TestCase.id.desc()).all()


@router.post("", response_model=TestCaseOut, status_code=status.HTTP_201_CREATED)
def create_test_case(
    payload: TestCaseCreate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(payload.project_id, db, current_user)
    target_url = payload.target_url or project.base_url
    try:
        target_url = validate_target_url(target_url)
    except UnsafeTargetURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    is_valid, reason = validate_playwright_script(payload.playwright_script)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"Unsafe script rejected: {reason}")

    risk = {"critical": 92.0, "high": 78.0, "medium": 55.0, "low": 30.0}.get(payload.priority, 50.0)
    tc = TestCase(
        project_id=project.id,
        suite_id=payload.suite_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        test_type=payload.test_type,
        category=payload.category,
        priority=payload.priority,
        risk_score=risk,
        target_url=target_url,
        steps=payload.steps or [{"action": "goto", "value": target_url}],
        expected_result=payload.expected_result,
        playwright_script=payload.playwright_script,
        is_ai_generated=False,
    )
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return tc


@router.post("/generate-ai")
async def generate_ai_test_cases(
    payload: AIGenerateTestsRequest,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    """Run Requirement Analysis + Test Case Generation agents to synthesize prioritized tests."""
    project = get_authorized_project(payload.project_id, db, current_user)
    req_agent = RequirementAnalysisAgent()
    req_out = await req_agent.run(db, project, payload.natural_language_prompt)

    gen_agent = TestCaseGenerationAgent()
    cases, ai_mode = await gen_agent.generate(
        db=db,
        project=project,
        workflows=req_out["workflows"],
        natural_language_prompt=payload.natural_language_prompt,
        suite_id=payload.suite_id,
        include_negative=payload.include_negative,
        include_boundary=payload.include_boundary,
        max_cases=payload.max_cases,
    )
    return {
        "ai_mode": ai_mode,
        "generated_count": len(cases),
        "workflows_discovered": len(req_out["workflows"]),
        "test_cases": [TestCaseOut.model_validate(c) for c in cases],
    }


@router.patch("/{test_case_id}", response_model=TestCaseOut)
def update_test_case(
    test_case_id: int,
    payload: TestCaseUpdate,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    tc = db.query(TestCase).filter(TestCase.id == test_case_id).first()
    if not tc:
        raise HTTPException(status_code=404, detail="Test case not found.")
    get_authorized_project(tc.project_id, db, current_user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tc, field, value)
    db.commit()
    db.refresh(tc)
    return tc


@router.delete("/{test_case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_case(
    test_case_id: int,
    current_user: User = Depends(require_roles("admin", "qa_engineer")),
    db: Session = Depends(get_db),
):
    tc = db.query(TestCase).filter(TestCase.id == test_case_id).first()
    if not tc:
        raise HTTPException(status_code=404, detail="Test case not found.")
    get_authorized_project(tc.project_id, db, current_user)
    db.delete(tc)
    db.commit()
    return None
