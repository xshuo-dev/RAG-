"""Default workspace/KB provisioning and knowledge access checks."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.knowledge import KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User

DEFAULT_WORKSPACE_SLUG = "default"
DEFAULT_KB_SLUG = "default"


def ensure_default_scope(db: Session) -> KnowledgeBase:
    """Create and backfill the default scope without deleting any existing data."""
    workspace = db.scalar(select(Workspace).where(Workspace.slug == DEFAULT_WORKSPACE_SLUG))
    if workspace is None:
        workspace = Workspace(name="Default Workspace", slug=DEFAULT_WORKSPACE_SLUG)
        db.add(workspace)
        db.commit()
        db.refresh(workspace)

    kb = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.workspace_id == workspace.id,
            KnowledgeBase.slug == DEFAULT_KB_SLUG,
        )
    )
    if kb is None:
        kb = KnowledgeBase(
            workspace_id=workspace.id,
            name="Default Knowledge Base",
            slug=DEFAULT_KB_SLUG,
        )
        db.add(kb)
        db.commit()
        db.refresh(kb)

    docs = db.scalars(
        select(Document).where(
            (Document.workspace_id.is_(None)) | (Document.kb_id.is_(None))
        )
    ).all()
    for doc in docs:
        doc.workspace_id = workspace.id
        doc.kb_id = kb.id
    if docs:
        db.commit()

    if settings.auto_grant_default_kb:
        users = db.scalars(select(User).where(User.role != "admin")).all()
        for user in users:
            exists = db.scalar(
                select(KnowledgeBaseMember).where(
                    KnowledgeBaseMember.kb_id == kb.id,
                    KnowledgeBaseMember.user_id == user.id,
                )
            )
            if exists is None:
                db.add(KnowledgeBaseMember(kb_id=kb.id, user_id=user.id, permission="read"))
        db.commit()
    return kb


def accessible_kb_ids(db: Session, user: User) -> list[int]:
    if user.role == "admin":
        return list(db.scalars(select(KnowledgeBase.id).order_by(KnowledgeBase.id)).all())
    return list(
        db.scalars(
            select(KnowledgeBaseMember.kb_id)
            .where(KnowledgeBaseMember.user_id == user.id)
            .order_by(KnowledgeBaseMember.kb_id)
        ).all()
    )


def can_admin_kb(db: Session, user: User, kb_id: int) -> bool:
    if user.role == "admin":
        return True
    return (
        db.scalar(
            select(KnowledgeBaseMember).where(
                KnowledgeBaseMember.kb_id == kb_id,
                KnowledgeBaseMember.user_id == user.id,
                KnowledgeBaseMember.permission.in_(("write", "admin")),
            )
        )
        is not None
    )
