"""Pydantic schemas for request/response validation across all API v1 routes."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    role_id: int
    role_name: str = ""
    created_at: datetime


class UserRoleUpdate(BaseModel):
    role_name: str = Field(..., pattern="^(admin|qa_engineer|viewer)$")
    is_active: Optional[bool] = None


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    base_url: str = Field(..., min_length=4, max_length=512)
    permission_confirmed: bool = Field(
        default=True,
        description="User confirms ownership or explicit authorization to test target URL.",
    )


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = None
    base_url: Optional[str] = None
    permission_confirmed: Optional[bool] = None
    status: Optional[str] = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: int
    name: str
    description: str
    base_url: str
    permission_confirmed: bool
    status: str
    scan_summary: dict[str, Any]
    last_scanned_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class TestSuiteCreate(BaseModel):
    project_id: int
    name: str = Field(..., min_length=2, max_length=160)
    description: str = ""
    suite_type: str = Field(default="functional", pattern="^(functional|ui|api|regression)$")


class TestSuiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    name: str
    description: str
    suite_type: str
    created_at: datetime


class TestStep(BaseModel):
    action: str = Field(..., description="goto, click, fill, assert_text, assert_status, wait, screenshot")
    selector: Optional[str] = None
    value: Optional[str] = None
    fallbacks: list[str] = Field(default_factory=list)
    description: str = ""


class TestCaseCreate(BaseModel):
    project_id: int
    suite_id: Optional[int] = None
    title: str = Field(..., min_length=2, max_length=240)
    description: str = ""
    test_type: str = Field(default="functional", pattern="^(functional|ui|api|regression)$")
    category: str = Field(default="positive", pattern="^(positive|negative|edge|boundary)$")
    priority: str = Field(default="medium", pattern="^(critical|high|medium|low)$")
    target_url: str = ""
    steps: list[dict[str, Any]] = Field(default_factory=list)
    expected_result: str = ""
    playwright_script: str = ""


class TestCaseUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    steps: Optional[list[dict[str, Any]]] = None
    expected_result: Optional[str] = None


class TestCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    suite_id: Optional[int]
    title: str
    description: str
    test_type: str
    category: str
    priority: str
    risk_score: float
    target_url: str
    steps: list[dict[str, Any]]
    expected_result: str
    playwright_script: str
    self_healing_locators: list[Any]
    is_ai_generated: bool
    status: str
    created_at: datetime


class AIGenerateTestsRequest(BaseModel):
    project_id: int
    suite_id: Optional[int] = None
    natural_language_prompt: str = Field(
        default="",
        description="Optional natural language specification to convert into test cases.",
    )
    include_negative: bool = True
    include_boundary: bool = True
    max_cases: int = Field(default=6, ge=1, le=20)


class ExecutionTriggerRequest(BaseModel):
    project_id: int
    suite_id: Optional[int] = None
    test_case_ids: Optional[list[int]] = None
    execution_mode: str = Field(default="full_pipeline", pattern="^(browser|api|full_pipeline)$")


class TestExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    suite_id: Optional[int]
    execution_mode: str
    status: str
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    duration_ms: int
    ai_summary: str
    regression_summary: dict[str, Any]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime


class TestResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    execution_id: int
    test_case_id: int
    status: str
    duration_ms: int
    error_message: str
    logs: list[Any]
    console_errors: list[Any]
    network_failures: list[Any]
    broken_links: list[Any]
    ui_issues: list[Any]
    created_at: datetime


class BugUpdate(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|acknowledged|resolved|reopened)$")
    severity: Optional[str] = Field(default=None, pattern="^(critical|high|medium|low)$")


class BugOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    execution_id: Optional[int]
    test_result_id: Optional[int]
    title: str
    description: str
    category: str
    severity: str
    status: str
    fingerprint: str
    root_cause: str
    suggested_fix: str
    debug_info: dict[str, Any]
    is_regression: bool
    occurrence_count: int
    created_at: datetime


class APIConfigCreate(BaseModel):
    project_id: int
    name: str = Field(..., min_length=2, max_length=140)
    endpoint_url: str
    http_method: str = Field(default="GET", pattern="^(GET|POST|PUT|PATCH|DELETE|HEAD)$")
    headers: dict[str, str] = Field(default_factory=dict)
    payload_template: dict[str, Any] = Field(default_factory=dict)
    expected_status: int = Field(default=200, ge=100, le=599)


class APIConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    name: str
    endpoint_url: str
    http_method: str
    headers: dict[str, Any]
    payload_template: dict[str, Any]
    expected_status: int
    created_at: datetime


class ScheduleCreate(BaseModel):
    project_id: int
    suite_id: Optional[int] = None
    name: str = Field(..., min_length=2, max_length=160)
    cron_expression: str = "0 2 * * *"
    is_active: bool = True


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    suite_id: Optional[int]
    name: str
    cron_expression: str
    is_active: bool
    last_run_at: Optional[datetime]
    next_run_at: Optional[datetime]
    created_at: datetime


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    execution_id: int
    title: str
    summary: str
    metrics: dict[str, Any]
    pdf_path: Optional[str]
    csv_path: Optional[str]
    created_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    message: str
    level: str
    is_read: bool
    created_at: datetime


class AIAgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    agent_key: str
    role: str
    description: str
    status: str
    capabilities: list[str]
    total_runs: int
    last_run_at: Optional[datetime]


class DashboardOverviewOut(BaseModel):
    total_projects: int
    total_test_cases: int
    passed_tests: int
    failed_tests: int
    pending_tests: int
    detected_bugs: int
    test_coverage: float
    automation_success_rate: float
    ai_mode: str
    recent_executions: list[TestExecutionOut]
    severity_breakdown: dict[str, int]
    trend_series: list[dict[str, Any]]
