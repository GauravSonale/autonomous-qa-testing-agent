"""Background cron scheduler for automated recurring test executions."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.agents.orchestrator import (
    BugDetectionAndAnalysisOrchestrator,
    RequirementAnalysisAgent,
    TestCaseGenerationAgent,
)
from app.core.logging import logger
from app.core.url_validator import validate_target_url
from app.db.models import Project, TestCase, TestExecution, TestSchedule
from app.db.session import SessionLocal


def compute_next_run(cron_expression: str, base_time: Optional[datetime] = None) -> datetime:
    """Parse common 5-field cron expressions to compute the next UTC execution timestamp."""
    now = base_time or datetime.now(timezone.utc)
    parts = (cron_expression or "0 2 * * *").strip().split()
    if len(parts) != 5:
        return now + timedelta(days=1)

    minute_part, hour_part, *_ = parts
    if minute_part.startswith("*/"):
        try:
            interval = max(1, int(minute_part[2:]))
            return now + timedelta(minutes=interval)
        except ValueError:
            return now + timedelta(hours=1)
    if hour_part.startswith("*/"):
        try:
            interval = max(1, int(hour_part[2:]))
            return now + timedelta(hours=interval)
        except ValueError:
            return now + timedelta(hours=1)

    try:
        target_min = 0 if minute_part == "*" else int(minute_part)
        target_hour = now.hour if hour_part == "*" else int(hour_part)
        candidate = now.replace(hour=target_hour % 24, minute=target_min % 60, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1 if hour_part != "*" else 0, hours=1 if hour_part == "*" else 0)
        return candidate
    except ValueError:
        return now + timedelta(days=1)


async def execute_schedule_job(schedule_id: int) -> Optional[int]:
    """Execute a single TestSchedule record and update its last_run_at / next_run_at timestamps."""
    db = SessionLocal()
    try:
        sched = db.query(TestSchedule).filter(TestSchedule.id == schedule_id).first()
        if not sched:
            return None
        project = db.query(Project).filter(Project.id == sched.project_id).first()
        if not project:
            return None

        validate_target_url(project.base_url)
        query = db.query(TestCase).filter(TestCase.project_id == project.id)
        if sched.suite_id:
            query = query.filter(TestCase.suite_id == sched.suite_id)
        cases = query.all()
        if not cases:
            req_out = await RequirementAnalysisAgent().run(db, project)
            cases, _ = await TestCaseGenerationAgent().generate(db, project, req_out["workflows"], max_cases=5)

        execution = TestExecution(
            project_id=project.id,
            suite_id=sched.suite_id,
            triggered_by_id=project.owner_id,
            execution_mode="full_pipeline",
            status="queued",
            total_tests=len(cases),
        )
        db.add(execution)
        db.commit()
        db.refresh(execution)

        await BugDetectionAndAnalysisOrchestrator().execute_pipeline(db, execution, project, cases)

        now = datetime.now(timezone.utc)
        sched.last_run_at = now
        sched.next_run_at = compute_next_run(sched.cron_expression, now)
        db.commit()
        return execution.id
    except Exception as exc:
        logger.error("Scheduled execution %s failed: %s", schedule_id, exc)
        return None
    finally:
        db.close()


class BackgroundScheduleRunner:
    """Lightweight asyncio loop checking for due TestSchedule records every 30 seconds."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._running = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while self._running:
            await asyncio.sleep(30)
            if not self._running:
                break
            try:
                await self.tick()
            except Exception as exc:
                logger.debug("Scheduler tick error: %s", exc)

    async def tick(self) -> None:
        db = SessionLocal()
        due_ids: list[int] = []
        try:
            now = datetime.now(timezone.utc)
            active = db.query(TestSchedule).filter(TestSchedule.is_active == True).all()  # noqa: E712
            for sched in active:
                if sched.next_run_at is None:
                    sched.next_run_at = compute_next_run(sched.cron_expression, now)
                    db.commit()
                else:
                    next_at = sched.next_run_at
                    if next_at.tzinfo is None:
                        next_at = next_at.replace(tzinfo=timezone.utc)
                    if next_at <= now:
                        due_ids.append(sched.id)
        finally:
            db.close()

        for sid in due_ids:
            await execute_schedule_job(sid)


schedule_runner = BackgroundScheduleRunner()
