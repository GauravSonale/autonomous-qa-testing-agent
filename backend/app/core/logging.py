"""Structured logging and security audit logging utilities."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session


def configure_logging(debug: bool = True) -> logging.Logger:
    """Configure root logger for structured operational visibility."""
    level = logging.DEBUG if debug else logging.INFO
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)

    root = logging.getLogger("autonomous_qa")
    root.setLevel(level)
    if not root.handlers:
        root.addHandler(handler)
    root.propagate = False
    return root


logger = configure_logging()


def record_audit_log(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    """Persist an immutable audit log entry for security-sensitive operations."""
    from app.db.models import AuditLog

    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        details=details or {},
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    db.commit()
    logger.info(
        "AUDIT %s",
        json.dumps(
            {
                "user_id": user_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "ip_address": ip_address,
            }
        ),
    )
