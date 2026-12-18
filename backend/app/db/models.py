"""Normalized relational database schema for Autonomous QA Testing Agent."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=False, default="")
    permissions = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    projects = relationship("Project", back_populates="owner", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="user")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    base_url = Column(String(512), nullable=False)
    permission_confirmed = Column(Boolean, default=False, nullable=False)
    status = Column(String(40), default="active", nullable=False, index=True)
    scan_summary = Column(JSON, nullable=False, default=dict)
    last_scanned_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    owner = relationship("User", back_populates="projects")
    test_suites = relationship("TestSuite", back_populates="project", cascade="all, delete-orphan")
    test_cases = relationship("TestCase", back_populates="project", cascade="all, delete-orphan")
    test_executions = relationship("TestExecution", back_populates="project", cascade="all, delete-orphan")
    bugs = relationship("Bug", back_populates="project", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="project", cascade="all, delete-orphan")
    api_configurations = relationship("APIConfiguration", back_populates="project", cascade="all, delete-orphan")
    test_schedules = relationship("TestSchedule", back_populates="project", cascade="all, delete-orphan")


class TestSuite(Base):
    __tablename__ = "test_suites"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=False, default="")
    suite_type = Column(String(50), default="functional", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="test_suites")
    test_cases = relationship("TestCase", back_populates="suite")
    test_schedules = relationship("TestSchedule", back_populates="suite")


class TestCase(Base):
    __tablename__ = "test_cases"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    suite_id = Column(Integer, ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(240), nullable=False)
    description = Column(Text, nullable=False, default="")
    test_type = Column(String(40), default="functional", nullable=False, index=True)  # functional, ui, api, regression
    category = Column(String(40), default="positive", nullable=False)  # positive, negative, edge, boundary
    priority = Column(String(20), default="medium", nullable=False, index=True)  # critical, high, medium, low
    risk_score = Column(Float, default=50.0, nullable=False)
    target_url = Column(String(512), nullable=False, default="")
    steps = Column(JSON, nullable=False, default=list)
    expected_result = Column(Text, nullable=False, default="")
    playwright_script = Column(Text, nullable=False, default="")
    self_healing_locators = Column(JSON, nullable=False, default=list)
    is_ai_generated = Column(Boolean, default=False, nullable=False)
    status = Column(String(30), default="ready", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project = relationship("Project", back_populates="test_cases")
    suite = relationship("TestSuite", back_populates="test_cases")
    test_results = relationship("TestResult", back_populates="test_case", cascade="all, delete-orphan")


class TestExecution(Base):
    __tablename__ = "test_executions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    suite_id = Column(Integer, ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True, index=True)
    triggered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    execution_mode = Column(String(40), default="browser", nullable=False)  # browser, api, full_pipeline
    status = Column(String(30), default="queued", nullable=False, index=True)  # queued, running, completed, failed
    total_tests = Column(Integer, default=0, nullable=False)
    passed_tests = Column(Integer, default=0, nullable=False)
    failed_tests = Column(Integer, default=0, nullable=False)
    skipped_tests = Column(Integer, default=0, nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    ai_summary = Column(Text, nullable=False, default="")
    regression_summary = Column(JSON, nullable=False, default=dict)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    project = relationship("Project", back_populates="test_executions")
    results = relationship("TestResult", back_populates="execution", cascade="all, delete-orphan")
    bugs = relationship("Bug", back_populates="execution")
    agent_tasks = relationship("AgentTask", back_populates="execution", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="execution", cascade="all, delete-orphan")
    history_records = relationship("ExecutionHistory", back_populates="execution", cascade="all, delete-orphan")


class TestResult(Base):
    __tablename__ = "test_results"

    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    test_case_id = Column(Integer, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, index=True)  # passed, failed, error, skipped
    duration_ms = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=False, default="")
    logs = Column(JSON, nullable=False, default=list)
    console_errors = Column(JSON, nullable=False, default=list)
    network_failures = Column(JSON, nullable=False, default=list)
    broken_links = Column(JSON, nullable=False, default=list)
    ui_issues = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    execution = relationship("TestExecution", back_populates="results")
    test_case = relationship("TestCase", back_populates="test_results")
    screenshots = relationship("Screenshot", back_populates="test_result", cascade="all, delete-orphan")


class Bug(Base):
    __tablename__ = "bugs"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="SET NULL"), nullable=True, index=True)
    test_result_id = Column(Integer, ForeignKey("test_results.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(240), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(50), default="functional", nullable=False, index=True)  # functional, ui, network, console, broken_link, regression
    severity = Column(String(20), default="medium", nullable=False, index=True)  # critical, high, medium, low
    status = Column(String(30), default="open", nullable=False, index=True)  # open, acknowledged, resolved, reopened
    fingerprint = Column(String(64), nullable=False, index=True)
    root_cause = Column(Text, nullable=False, default="")
    suggested_fix = Column(Text, nullable=False, default="")
    debug_info = Column(JSON, nullable=False, default=dict)
    is_regression = Column(Boolean, default=False, nullable=False)
    occurrence_count = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project = relationship("Project", back_populates="bugs")
    execution = relationship("TestExecution", back_populates="bugs")

    __table_args__ = (
        Index("ix_bugs_project_fingerprint", "project_id", "fingerprint"),
    )


class Screenshot(Base):
    __tablename__ = "screenshots"

    id = Column(Integer, primary_key=True, index=True)
    test_result_id = Column(Integer, ForeignKey("test_results.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path = Column(String(512), nullable=False)
    caption = Column(String(255), nullable=False, default="")
    diff_score = Column(Float, nullable=True)
    baseline_path = Column(String(512), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    test_result = relationship("TestResult", back_populates="screenshots")


class AI_Agent(Base):
    __tablename__ = "ai_agents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False, index=True)
    agent_key = Column(String(60), unique=True, nullable=False)
    role = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    status = Column(String(30), default="idle", nullable=False)  # idle, active, error
    capabilities = Column(JSON, nullable=False, default=list)
    total_runs = Column(Integer, default=0, nullable=False)
    last_run_at = Column(DateTime(timezone=True), nullable=True)

    tasks = relationship("AgentTask", back_populates="agent", cascade="all, delete-orphan")


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    task_name = Column(String(160), nullable=False)
    status = Column(String(30), default="pending", nullable=False, index=True)
    input_payload = Column(JSON, nullable=False, default=dict)
    output_payload = Column(JSON, nullable=False, default=dict)
    duration_ms = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    agent = relationship("AI_Agent", back_populates="tasks")
    execution = relationship("TestExecution", back_populates="agent_tasks")


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(240), nullable=False)
    summary = Column(Text, nullable=False, default="")
    metrics = Column(JSON, nullable=False, default=dict)
    pdf_path = Column(String(512), nullable=True)
    csv_path = Column(String(512), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="reports")
    execution = relationship("TestExecution", back_populates="reports")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    level = Column(String(20), default="info", nullable=False)  # info, success, warning, error
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="notifications")


class ExecutionHistory(Base):
    __tablename__ = "execution_history"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    pass_rate = Column(Float, default=0.0, nullable=False)
    total_tests = Column(Integer, default=0, nullable=False)
    passed_tests = Column(Integer, default=0, nullable=False)
    failed_tests = Column(Integer, default=0, nullable=False)
    bugs_detected = Column(Integer, default=0, nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    execution = relationship("TestExecution", back_populates="history_records")


class APIConfiguration(Base):
    __tablename__ = "api_configurations"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(140), nullable=False)
    endpoint_url = Column(String(512), nullable=False)
    http_method = Column(String(10), default="GET", nullable=False)
    headers = Column(JSON, nullable=False, default=dict)
    payload_template = Column(JSON, nullable=False, default=dict)
    expected_status = Column(Integer, default=200, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="api_configurations")


class TestSchedule(Base):
    __tablename__ = "test_schedules"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    suite_id = Column(Integer, ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(160), nullable=False)
    cron_expression = Column(String(80), nullable=False, default="0 2 * * *")
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("Project", back_populates="test_schedules")
    suite = relationship("TestSuite", back_populates="test_schedules")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(80), nullable=False)
    resource_id = Column(String(80), nullable=True)
    ip_address = Column(String(64), nullable=True)
    details = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="audit_logs")
