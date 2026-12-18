"""Database seeding for default roles, AI agents, and initial admin account."""

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import AI_Agent, Role, User


DEFAULT_ROLES = [
    {
        "name": "admin",
        "description": "Full platform administration, user management, and global settings",
        "permissions": ["*"],
    },
    {
        "name": "qa_engineer",
        "description": "Create projects, generate AI tests, execute suites, and manage bugs",
        "permissions": [
            "projects:write",
            "tests:write",
            "executions:run",
            "bugs:write",
            "reports:read",
        ],
    },
    {
        "name": "viewer",
        "description": "Read-only access to dashboards, test history, and exported reports",
        "permissions": ["projects:read", "reports:read"],
    },
]

DEFAULT_AGENTS = [
    {
        "agent_key": "requirement_analysis",
        "name": "Requirement Analysis Agent",
        "role": "Analyzes target URLs, DOM workflows, forms, and user specifications",
        "description": "Extracts testable user journeys, forms, navigation flows, and risk areas.",
        "capabilities": ["url_crawling", "workflow_extraction", "requirement_parsing"],
    },
    {
        "agent_key": "test_generation",
        "name": "Test Case Generation Agent",
        "role": "Synthesizes positive, negative, edge, and boundary test cases",
        "description": "Creates prioritized test cases and validated Playwright test scripts.",
        "capabilities": ["positive_negative", "boundary_value", "risk_prioritization", "nl_to_test"],
    },
    {
        "agent_key": "autonomous_execution",
        "name": "Autonomous Execution Agent",
        "role": "Drives headless Chromium via Playwright with self-healing locators",
        "description": "Executes UI, functional, and API checks while capturing screenshots and logs.",
        "capabilities": ["playwright_browser", "self_healing_locators", "api_assertions"],
    },
    {
        "agent_key": "bug_detection",
        "name": "Bug Detection Agent",
        "role": "Detects functional failures, console errors, network 4xx/5xx, and UI defects",
        "description": "Inspects runtime telemetry, broken links, and visual diffs.",
        "capabilities": ["console_audit", "network_audit", "broken_link_check", "visual_diff"],
    },
    {
        "agent_key": "bug_analysis",
        "name": "Bug Analysis Agent",
        "role": "Performs root-cause analysis, severity scoring, and deduplication",
        "description": "Produces developer-friendly debugging notes and actionable fix suggestions.",
        "capabilities": ["root_cause_analysis", "severity_classification", "deduplication"],
    },
    {
        "agent_key": "reporting",
        "name": "Reporting Agent",
        "role": "Compiles executive summaries, evidence artifacts, PDF, and CSV reports",
        "description": "Generates structured audit-ready QA reports with pass/fail breakdowns.",
        "capabilities": ["pdf_export", "csv_export", "executive_summary"],
    },
    {
        "agent_key": "regression_testing",
        "name": "Regression Testing Agent",
        "role": "Compares historical runs to surface newly introduced and reopened bugs",
        "description": "Tracks stability trends and recommends targeted regression suites.",
        "capabilities": ["baseline_comparison", "reopened_bug_detection", "coverage_recommendation"],
    },
]


def seed_database(db: Session) -> None:
    """Idempotently populate required roles, AI agents, and default admin/demo user."""
    for role_data in DEFAULT_ROLES:
        existing = db.query(Role).filter(Role.name == role_data["name"]).first()
        if not existing:
            db.add(Role(**role_data))
    db.flush()

    for agent_data in DEFAULT_AGENTS:
        existing = db.query(AI_Agent).filter(AI_Agent.agent_key == agent_data["agent_key"]).first()
        if not existing:
            db.add(AI_Agent(**agent_data))

    admin_role = db.query(Role).filter(Role.name == "admin").first()
    engineer_role = db.query(Role).filter(Role.name == "qa_engineer").first()

    if admin_role and not db.query(User).filter(User.email == "admin@autonomousqa.ai").first():
        db.add(
            User(
                email="admin@autonomousqa.ai",
                full_name="Platform Administrator",
                hashed_password=hash_password("Admin@123456"),
                role_id=admin_role.id,
                is_active=True,
            )
        )

    if engineer_role and not db.query(User).filter(User.email == "qa@autonomousqa.ai").first():
        db.add(
            User(
                email="qa@autonomousqa.ai",
                full_name="Lead QA Engineer",
                hashed_password=hash_password("Engineer@123"),
                role_id=engineer_role.id,
                is_active=True,
            )
        )

    db.commit()
