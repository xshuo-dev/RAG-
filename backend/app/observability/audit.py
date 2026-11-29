"""Best-effort durable audit recording. Audit failure must not break business flow."""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.audit import AuditEvent
from app.observability.context import current_context
from app.observability.logs import get_logger

logger = get_logger("rag.audit")


def record_audit(
    db: Session | None,
    *,
    action: str,
    result: str = "success",
    resource_type: str = "",
    resource_id: str | int = "",
    actor_id: int | None = None,
    metadata: dict | None = None,
    client_ip: str = "",
    user_agent: str = "",
) -> None:
    context = current_context()
    payload = {
        "action": action,
        "result": result,
        "resource_type": resource_type,
        "resource_id": str(resource_id),
        "actor_id": actor_id if actor_id is not None else context.get("user_id"),
        "metadata": metadata or {},
    }
    try:
        if db is not None:
            _persist(db, payload, context, client_ip, user_agent)
        else:
            with SessionLocal() as session:
                _persist(session, payload, context, client_ip, user_agent)
    except Exception as exc:  # noqa: BLE001 audit must be best-effort
        logger.warning(
            "audit persistence failed: %s",
            type(exc).__name__,
            extra={"event": "audit.persistence_failed", "attributes": payload},
        )
        if db is not None:
            db.rollback()
    logger.info("audit event", extra={"event": "audit", "attributes": payload})


def _persist(db: Session, payload: dict, context: dict, client_ip: str, user_agent: str) -> None:
    event = AuditEvent(
        request_id=context.get("request_id", "")[:64],
        trace_id=context.get("trace_id", "")[:32],
        actor_id=payload["actor_id"],
        action=payload["action"][:64],
        resource_type=payload["resource_type"][:64],
        resource_id=payload["resource_id"][:64],
        result=payload["result"][:16],
        client_ip=client_ip[:64],
        user_agent=user_agent[:256],
        metadata_json=json.dumps(payload["metadata"], ensure_ascii=False, default=str)[:60000],
    )
    db.add(event)
    db.commit()

