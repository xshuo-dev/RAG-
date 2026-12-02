"""R4 评估业务服务：数据集/样本管理 + 评估任务状态机与真实执行。"""
from __future__ import annotations

import json
import threading
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.errors import api_error
from app.evaluation.runner import evaluate_dataset
from app.evaluation.schema import EvalCase
from app.models.evaluation import EvaluationDataset, EvaluationSample, EvaluationTask
from app.models.user import User

TASK_PENDING = "PENDING"
TASK_RUNNING = "RUNNING"
TASK_COMPLETED = "COMPLETED"
TASK_FAILED = "FAILED"
TASK_CANCELLED = "CANCELLED"

# 本地确定性指标（无需 LLM Judge）
LOCAL_METRICS = (
    "hit_rate_at_k",
    "mrr_at_k",
    "ndcg_at_k",
    "context_precision_at_k",
    "context_recall",
)
# 需要真实 LLM Judge 的指标
JUDGE_METRICS = ("faithfulness", "answer_relevancy", "citation_accuracy")


def _load_json(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


def list_datasets(db: Session, user: User, page: int = 1, page_size: int = 20) -> tuple[int, list]:
    q = select(EvaluationDataset)
    if user.role != "admin":
        q = q.where(EvaluationDataset.created_by == user.id)
    total = db.scalar(select(func.count()).select_from(EvaluationDataset)) or 0
    if user.role != "admin":
        total = (
            db.scalar(
                select(func.count()).select_from(EvaluationDataset).where(
                    EvaluationDataset.created_by == user.id
                )
            )
            or 0
        )
    rows = db.scalars(
        q.order_by(EvaluationDataset.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return total, list(rows)


def create_dataset(db: Session, user: User, name: str, description: str = "") -> EvaluationDataset:
    name = (name or "").strip()
    if not name:
        raise api_error(400, "invalid_name", "数据集名称不能为空")
    dup = db.scalar(select(EvaluationDataset).where(EvaluationDataset.name == name))
    if dup is not None:
        raise api_error(409, "dataset_duplicate", "数据集名称已存在")
    dataset = EvaluationDataset(name=name, description=description or "", created_by=user.id)
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def get_dataset(db: Session, user: User, dataset_id: int) -> EvaluationDataset:
    dataset = db.get(EvaluationDataset, dataset_id)
    if dataset is None:
        raise api_error(404, "dataset_not_found", "数据集不存在")
    if user.role != "admin" and dataset.created_by != user.id:
        raise api_error(403, "dataset_forbidden", "无权访问该数据集")
    return dataset


def update_dataset(
    db: Session,
    user: User,
    dataset_id: int,
    name: str | None,
    description: str | None,
) -> EvaluationDataset:
    dataset = get_dataset(db, user, dataset_id)
    if name is not None:
        name = name.strip()
        if not name:
            raise api_error(400, "invalid_name", "数据集名称不能为空")
        dataset.name = name
    if description is not None:
        dataset.description = description
    db.commit()
    db.refresh(dataset)
    return dataset


def delete_dataset(db: Session, user: User, dataset_id: int) -> None:
    dataset = get_dataset(db, user, dataset_id)
    samples = db.scalars(select(EvaluationSample).where(EvaluationSample.dataset_id == dataset_id)).all()
    tasks = db.scalars(select(EvaluationTask).where(EvaluationTask.dataset_id == dataset_id)).all()
    for task in tasks:
        db.delete(task)
    for sample in samples:
        db.delete(sample)
    db.delete(dataset)
    db.commit()


def _apply_samples(db: Session, dataset: EvaluationDataset, cases: list[EvalCase], replace: bool) -> int:
    if replace:
        db.execute(
            delete(EvaluationSample).where(EvaluationSample.dataset_id == dataset.id)
        )
    else:
        db.execute(
            delete(EvaluationSample).where(
                EvaluationSample.dataset_id == dataset.id,
                EvaluationSample.case_id.in_([case.id for case in cases]),
            )
        )
    for index, case in enumerate(cases):
        db.add(
            EvaluationSample(
                dataset_id=dataset.id,
                case_id=case.id,
                question=case.question,
                category=case.category,
                evidence_groups_json=json.dumps(case.evidence_groups, ensure_ascii=False),
                reference_answer=case.reference_answer,
                should_refuse=case.should_refuse,
                tags_json=json.dumps(case.tags, ensure_ascii=False),
                sort_order=_next_sort_order(db, dataset.id, len(cases)) + index,
            )
        )
    db.commit()
    dataset.case_count = (
        db.scalar(
            select(func.count()).select_from(EvaluationSample).where(EvaluationSample.dataset_id == dataset.id)
        )
        or 0
    )
    db.commit()
    db.refresh(dataset)
    return dataset.case_count


def _next_sort_order(db: Session, dataset_id: int, incoming: int) -> int:
    """合并写入时把新样本排到现有样本之后，保持已录入样本顺序稳定。"""
    if incoming <= 0:
        return 0
    max_order = db.scalar(
        select(func.max(EvaluationSample.sort_order)).where(EvaluationSample.dataset_id == dataset_id)
    )
    return (max_order + 1) if max_order is not None else 0


def add_samples(
    db: Session, user: User, dataset_id: int, cases: list[EvalCase], *, replace: bool = False
) -> EvaluationDataset:
    dataset = get_dataset(db, user, dataset_id)
    if not cases:
        raise api_error(400, "no_samples", "至少需要一条样本")
    try:
        _apply_samples(db, dataset, cases, replace=replace)
    except ValueError as exc:
        raise api_error(400, "invalid_samples", str(exc)) from exc
    return dataset


def import_samples_json(db: Session, user: User, dataset_id: int, payload: dict) -> EvaluationDataset:
    get_dataset(db, user, dataset_id)
    raw = payload.get("cases")
    if not isinstance(raw, list) or not raw:
        raise api_error(400, "invalid_payload", "payload 需包含非空 cases 数组")
    try:
        cases = [EvalCase.model_validate(item) for item in raw]
    except ValueError as exc:
        raise api_error(400, "invalid_samples", str(exc)) from exc
    return add_samples(db, user, dataset_id, cases, replace=True)


def _sync_case_count(db: Session, dataset_id: int) -> int:
    """Keep ``dataset.case_count`` consistent with the actual sample rows."""
    dataset = db.get(EvaluationDataset, dataset_id)
    if dataset is None:
        return 0
    dataset.case_count = (
        db.scalar(
            select(func.count())
            .select_from(EvaluationSample)
            .where(EvaluationSample.dataset_id == dataset_id)
        )
        or 0
    )
    db.commit()
    return dataset.case_count


def list_samples(db: Session, user: User, dataset_id: int, page: int = 1, page_size: int = 50) -> tuple[int, list]:
    get_dataset(db, user, dataset_id)
    total = (
        db.scalar(select(func.count()).select_from(EvaluationSample).where(EvaluationSample.dataset_id == dataset_id))
        or 0
    )
    rows = db.scalars(
        select(EvaluationSample)
        .where(EvaluationSample.dataset_id == dataset_id)
        .order_by(EvaluationSample.sort_order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(rows)


def delete_sample(db: Session, user: User, dataset_id: int, sample_id: int) -> None:
    get_dataset(db, user, dataset_id)
    sample = db.get(EvaluationSample, sample_id)
    if sample is None or sample.dataset_id != dataset_id:
        raise api_error(404, "sample_not_found", "样本不存在")
    db.delete(sample)
    db.commit()
    _sync_case_count(db, dataset_id)


def create_task(db: Session, user: User, dataset_id: int, name: str, top_k: int, rerank_top_n: int) -> EvaluationTask:
    dataset = get_dataset(db, user, dataset_id)
    if dataset.case_count <= 0:
        raise api_error(409, "dataset_empty", "数据集没有样本，无法创建评估任务")
    task = EvaluationTask(
        dataset_id=dataset_id,
        name=name or f"评估任务-{dataset.name}",
        status=TASK_PENDING,
        top_k=top_k,
        rerank_top_n=rerank_top_n,
        total_cases=dataset.case_count,
        created_by=user.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def start_task(db: Session, user: User, task_id: int) -> EvaluationTask:
    task = db.get(EvaluationTask, task_id)
    if task is None:
        raise api_error(404, "task_not_found", "评估任务不存在")
    get_dataset(db, user, task.dataset_id)
    if task.status == TASK_RUNNING:
        raise api_error(409, "task_already_running", "任务正在运行中，防止重复启动")
    if task.status == TASK_COMPLETED:
        raise api_error(409, "task_already_completed", "任务已完成，不能重复启动")
    task.status = TASK_RUNNING
    task.progress = 0
    task.error = ""
    task.started_at = datetime.now(UTC)
    task.finished_at = None
    db.commit()
    db.refresh(task)

    def _worker() -> None:
        with SessionLocal() as session:
            _execute_task(session, task_id)

    threading.Thread(target=_worker, daemon=True).start()
    return task


def _update_progress(db: Session, task_id: int, done: int) -> None:
    """Persist per-case progress so long tasks are observable instead of 0/N."""
    task = db.get(EvaluationTask, task_id)
    if task is None or task.status == TASK_CANCELLED:
        return
    task.progress = done
    db.commit()


def _execute_task(db: Session, task_id: int) -> None:
    task = db.get(EvaluationTask, task_id)
    if task is None:
        return
    try:
        dataset = db.get(EvaluationDataset, task.dataset_id)
        if dataset is None:
            raise RuntimeError("数据集不存在")
        if task.status == TASK_CANCELLED:
            return
        sample_rows = db.scalars(
            select(EvaluationSample)
            .where(EvaluationSample.dataset_id == task.dataset_id)
            .order_by(EvaluationSample.sort_order)
        ).all()
        cases = [
            EvalCase(
                id=s.case_id,
                question=s.question,
                category=s.category,
                evidence_groups=_load_json(s.evidence_groups_json, []),
                reference_answer=s.reference_answer,
                should_refuse=s.should_refuse,
                tags=_load_json(s.tags_json, []),
            )
            for s in sample_rows
        ]
        owner = db.get(User, task.created_by) if task.created_by else None
        if owner is None:
            owner = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
        dataset_model = _to_eval_dataset(dataset, cases)
        report = evaluate_dataset(
            db,
            owner,
            dataset_model,
            top_k=task.top_k,
            rerank_top_n=task.rerank_top_n,
            with_judge=settings.evaluation_judge_enabled,
            progress_cb=lambda done, total: _update_progress(db, task_id, done),
        )
        report["judge_metrics_status"] = (
            "BLOCKED" if not settings.dashscope_api_key else "NOT VERIFIED"
        )
        # 取消是终态：worker 跑完后不能把状态覆盖回 COMPLETED。
        current = db.get(EvaluationTask, task_id)
        if current is None:
            return
        if current.status == TASK_CANCELLED:
            current.results_json = json.dumps(report, ensure_ascii=False)
            current.finished_at = current.finished_at or datetime.now(UTC)
            db.commit()
            return
        current.results_json = json.dumps(report, ensure_ascii=False)
        current.progress = current.total_cases
        current.status = TASK_COMPLETED
        current.finished_at = datetime.now(UTC)
        db.commit()
    except Exception as exc:  # noqa: BLE001 失败必须落库可定位
        task = db.get(EvaluationTask, task_id)
        if task is not None:
            task.status = TASK_FAILED
            task.error = f"{type(exc).__name__}: {str(exc)[:300]}"
            task.finished_at = datetime.now(UTC)
            db.commit()


def _to_eval_dataset(dataset: EvaluationDataset, cases: list[EvalCase]):
    from app.evaluation.schema import EvalDataset

    return EvalDataset(
        schema_version="1.0",
        dataset_id=dataset.name,
        version="1",
        created_at=dataset.created_at.isoformat() if dataset.created_at else "",
        description=dataset.description,
        cases=cases,
    )


def cancel_task(db: Session, user: User, task_id: int) -> EvaluationTask:
    task = db.get(EvaluationTask, task_id)
    if task is None:
        raise api_error(404, "task_not_found", "评估任务不存在")
    get_dataset(db, user, task.dataset_id)
    if task.status == TASK_COMPLETED:
        raise api_error(409, "task_not_cancelable", "已完成的任务不能取消")
    task.status = TASK_CANCELLED
    task.finished_at = datetime.now(UTC)
    db.commit()
    db.refresh(task)
    return task


def get_task(db: Session, user: User, task_id: int) -> EvaluationTask:
    task = db.get(EvaluationTask, task_id)
    if task is None:
        raise api_error(404, "task_not_found", "评估任务不存在")
    get_dataset(db, user, task.dataset_id)
    return task


def list_tasks(
    db: Session,
    user: User,
    dataset_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, list]:
    q = select(EvaluationTask)
    if user.role != "admin":
        # 非管理员只能看到自己数据集下的任务，避免跨用户枚举。
        owned = select(EvaluationDataset.id).where(EvaluationDataset.created_by == user.id)
        q = q.where(EvaluationTask.dataset_id.in_(owned))
    if dataset_id is not None:
        get_dataset(db, user, dataset_id)
        q = q.where(EvaluationTask.dataset_id == dataset_id)
    count_q = select(func.count()).select_from(q.subquery())
    total = db.scalar(count_q) or 0
    rows = db.scalars(
        q.order_by(EvaluationTask.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return total, list(rows)


def task_results(db: Session, user: User, task_id: int) -> dict:
    task = get_task(db, user, task_id)
    if not task.results_json:
        raise api_error(409, "task_no_results", "任务尚无结果")
    return _load_json(task.results_json, {})


def sample_result(db: Session, user: User, task_id: int, case_id: str) -> dict:
    results = task_results(db, user, task_id)
    for case in results.get("per_case", []):
        if case.get("id") == case_id:
            return case
    raise api_error(404, "sample_result_not_found", "未找到该样本的评估结果")


def delete_task(db: Session, user: User, task_id: int) -> None:
    task = get_task(db, user, task_id)
    if task.status == TASK_RUNNING:
        raise api_error(409, "task_running", "运行中的任务不能删除")
    db.delete(task)
    db.commit()


def metric_catalog() -> dict:
    """指标目录：区分本地确定性指标与需 LLM Judge 的指标。"""
    return {
        "local_deterministic": list(LOCAL_METRICS),
        "judge_required": list(JUDGE_METRICS),
        "judge_status": "BLOCKED" if not settings.dashscope_api_key else "NOT VERIFIED",
    }


def task_detail(db: Session, user: User, task_id: int) -> EvaluationTask:
    return get_task(db, user, task_id)

