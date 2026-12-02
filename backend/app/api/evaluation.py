"""R4 评估接口路由：数据集、样本、任务与指标目录。"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import evaluation_import_limiter, evaluation_task_limiter
from app.core.security import get_current_user
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.evaluation import (
    DatasetCreate,
    DatasetDetailOut,
    DatasetListResponse,
    DatasetOut,
    DatasetUpdate,
    EvalCaseIn,
    MessageOut,
    MetricCatalogOut,
    SampleImportIn,
    SampleListResponse,
    SampleOut,
    TaskCreate,
    TaskListResponse,
    TaskOut,
)
from app.services import evaluation_service as ev

router = APIRouter(prefix="/api/evaluation", tags=["评估"])


def _audit(db, request: Request, user: User, action: str, resource_type: str, resource_id) -> None:
    record_audit(
        db,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )


@router.get("/metrics/catalog", response_model=MetricCatalogOut)
def metric_catalog():
    """指标目录：区分本地确定性指标与需 LLM Judge 的指标。"""
    catalog = ev.metric_catalog()
    return MetricCatalogOut(**catalog)


@router.get("/datasets", response_model=DatasetListResponse)
def list_datasets(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    total, rows = ev.list_datasets(db, user, page, page_size)
    return DatasetListResponse(total=total, items=[DatasetOut.from_dataset(d) for d in rows])


@router.post("/datasets", response_model=DatasetOut, status_code=201)
def create_dataset(
    payload: DatasetCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    dataset = ev.create_dataset(db, user, payload.name, payload.description)
    _audit(db, request, user, "evaluation.dataset.create", "evaluation_dataset", dataset.id)
    return DatasetOut.from_dataset(dataset)


@router.get("/datasets/{dataset_id}", response_model=DatasetDetailOut)
def get_dataset(
    dataset_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    dataset = ev.get_dataset(db, user, dataset_id)
    total, samples = ev.list_samples(db, user, dataset_id, page=1, page_size=100)
    out = DatasetOut.from_dataset(dataset)
    return DatasetDetailOut(
        id=out.id,
        name=out.name,
        description=out.description,
        case_count=out.case_count,
        created_at=out.created_at,
        updated_at=out.updated_at,
        samples=[SampleOut.from_sample(s) for s in samples],
    )


@router.put("/datasets/{dataset_id}", response_model=DatasetOut)
def update_dataset(
    dataset_id: int,
    payload: DatasetUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    dataset = ev.update_dataset(db, user, dataset_id, payload.name, payload.description)
    _audit(db, request, user, "evaluation.dataset.update", "evaluation_dataset", dataset.id)
    return DatasetOut.from_dataset(dataset)


@router.delete("/datasets/{dataset_id}", response_model=MessageOut)
def delete_dataset(
    dataset_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    ev.delete_dataset(db, user, dataset_id)
    _audit(db, request, user, "evaluation.dataset.delete", "evaluation_dataset", dataset_id)
    return MessageOut(message="数据集已删除")


@router.get("/datasets/{dataset_id}/samples", response_model=SampleListResponse)
def list_samples(
    dataset_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    total, rows = ev.list_samples(db, user, dataset_id, page, page_size)
    return SampleListResponse(total=total, items=[SampleOut.from_sample(s) for s in rows])


@router.post("/datasets/{dataset_id}/samples", response_model=DatasetOut)
def add_samples(
    dataset_id: int,
    payload: EvalCaseIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    dataset = ev.add_samples(db, user, dataset_id, [payload.model_copy()])
    _audit(db, request, user, "evaluation.sample.add", "evaluation_dataset", dataset.id)
    return DatasetOut.from_dataset(dataset)


@router.post("/datasets/{dataset_id}/samples/import", response_model=DatasetOut)
def import_samples(
    dataset_id: int,
    payload: SampleImportIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    if not evaluation_import_limiter.allow(str(user.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "导入过于频繁，请稍后再试")
    dataset = ev.import_samples_json(db, user, dataset_id, payload.model_dump())
    _audit(db, request, user, "evaluation.sample.import", "evaluation_dataset", dataset.id)
    return DatasetOut.from_dataset(dataset)


@router.delete("/datasets/{dataset_id}/samples/{sample_id}", response_model=MessageOut)
def delete_sample(
    dataset_id: int,
    sample_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    ev.delete_sample(db, user, dataset_id, sample_id)
    _audit(db, request, user, "evaluation.sample.delete", "evaluation_sample", sample_id)
    return MessageOut(message="样本已删除")


@router.get("/tasks", response_model=TaskListResponse)
def list_tasks(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    dataset_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    total, rows = ev.list_tasks(db, user, dataset_id, page, page_size)
    return TaskListResponse(total=total, items=[TaskOut.from_task(t) for t in rows])


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(
    dataset_id: int,
    payload: TaskCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    if not evaluation_task_limiter.allow(str(user.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "评估任务创建过于频繁，请稍后再试")
    task = ev.create_task(db, user, dataset_id, payload.name, payload.top_k, payload.rerank_top_n)
    _audit(db, request, user, "evaluation.task.create", "evaluation_task", task.id)
    return TaskOut.from_task(task)


@router.post("/tasks/{task_id}/start", response_model=TaskOut)
def start_task(
    task_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    if not evaluation_task_limiter.allow(str(user.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "评估任务启动过于频繁，请稍后再试")
    task = ev.start_task(db, user, task_id)
    _audit(db, request, user, "evaluation.task.start", "evaluation_task", task.id)
    return TaskOut.from_task(task)


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(
    task_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return TaskOut.from_task(ev.get_task(db, user, task_id))


@router.get("/tasks/{task_id}/results")
def task_results(
    task_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return ev.task_results(db, user, task_id)


@router.get("/tasks/{task_id}/samples/{case_id}")
def sample_result(
    task_id: int,
    case_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return ev.sample_result(db, user, task_id, case_id)


@router.post("/tasks/{task_id}/cancel", response_model=TaskOut)
def cancel_task(
    task_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    task = ev.cancel_task(db, user, task_id)
    _audit(db, request, user, "evaluation.task.cancel", "evaluation_task", task.id)
    return TaskOut.from_task(task)


@router.delete("/tasks/{task_id}", response_model=MessageOut)
def delete_task(
    task_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    ev.delete_task(db, user, task_id)
    _audit(db, request, user, "evaluation.task.delete", "evaluation_task", task_id)
    return MessageOut(message="评估任务已删除")
