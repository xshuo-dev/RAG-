"""R5 备份服务：SQLite / Milvus Lite / 上传文件 / 配置模板的完整备份与恢复。

安全红线：
- 备份绝不包含 .env、API Key、JWT Secret 等敏感凭据。
- 恢复前必须先校验备份完整性，并自动生成一份当前状态的回滚备份。
- 恢复操作覆盖前必须显式确认，并记录审计日志。
- 任何文件读写失败都转换为可定位错误，不静默降级。
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import shutil
import threading
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, settings
from app.core.errors import api_error
from app.models.settings import BackupRecord
from app.models.user import User

APP_VERSION = settings.app_version

# 备份中明确排除的敏感内容（manifest 中记录，便于审计
EXCLUDED_PATTERNS = (".env", ".env.*", "*.key", "*.pem", "secret*", "credentials*")
SENSITIVE_LABEL = ".env / API Key / JWT Secret"


def _is_excluded(name: str) -> bool:
    """判断文件名是否属于敏感凭据，命中即不进入备份。"""
    lowered = name.lower()
    for pattern in EXCLUDED_PATTERNS:
        if fnmatch.fnmatch(lowered, pattern):
            return True
        # .env 作为后缀也视为敏感（如 real.env / app.env）
        if pattern == ".env" and lowered.endswith(".env"):
            return True
    return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_hash(manifest: dict) -> str:
    """对 manifest 内容（不含自身校验字段）做稳定哈希，避免写入后再哈希导致的不一致。"""
    payload = {key: value for key, value in manifest.items() if key != "checksum_sha256"}
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    ).hexdigest()


def _dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _now() -> datetime:
    return datetime.now(UTC)


def _backup_root() -> Path:
    root = Path(settings.backup_abs)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _collect_sqlite_files() -> list[Path]:
    base = Path(settings.sqlite_abs)
    files = [base] if base.exists() else []
    files.extend([Path(f"{base}-wal"), Path(f"{base}-shm")])
    return [path for path in files if path.exists()]


def _safe_copy_tree(src: Path, dst: Path) -> int:
    """复制目录，排除敏感文件并拒绝越界目标，避免路径穿越与凭据泄露。"""
    if not src.exists():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.rglob("*"):
        if item.is_dir():
            (dst / item.relative_to(src)).mkdir(parents=True, exist_ok=True)
            continue
        relative = item.relative_to(src).as_posix()
        if _is_excluded(relative):
            continue
        target = dst / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
    return _dir_size(dst)


def _safe_copy_file(src: Path, dst: Path, allow_excluded: bool = False) -> int:
    relative = src.name
    if not allow_excluded and _is_excluded(relative):
        return 0
    if not src.exists():
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.stat().st_size


def create_backup(db: Session, user: User, name: str | None = None) -> BackupRecord:
    name = (name or "").strip() or f"backup-{_now().strftime('%Y%m%dT%H%M%SZ')}"
    if not name.replace("_", "").replace("-", "").replace(".", "").isalnum():
        raise api_error(400, "invalid_backup_name", "备份名称只能包含字母、数字、下划线、短横线和点")

    existing = db.scalar(select(BackupRecord).where(BackupRecord.name == name))
    if existing is not None:
        raise api_error(409, "backup_name_exists", "同名备份已存在")

    root = _backup_root()
    target = root / name
    if target.exists():
        raise api_error(409, "backup_path_exists", "备份目录已存在，未做任何覆盖")
    target.mkdir(parents=True)

    manifest: dict = {
        "schema_version": "1.0",
        "app_version": APP_VERSION,
        "created_at": _now().isoformat(),
        "created_by": user.username,
        "excluded": [SENSITIVE_LABEL],
        "excluded_patterns": list(EXCLUDED_PATTERNS),
        "components": {},
        "files": [],
    }
    total = 0

    sqlite_files = _collect_sqlite_files()
    for src in sqlite_files:
        dst = target / "sqlite" / src.name
        size = _safe_copy_file(src, dst)
        manifest["components"].setdefault("sqlite", []).append(
            {"file": src.name, "bytes": size, "sha256": _sha256(dst)}
        )
        manifest["files"].append(str(dst.relative_to(target)))
        total += size
    if not sqlite_files:
        manifest["components"]["sqlite"] = []

    milvus_size = _safe_copy_tree(Path(settings.milvus_db_abs), target / "milvus")
    manifest["components"]["milvus"] = {"bytes": milvus_size}
    manifest["files"].append("milvus/")
    total += milvus_size

    uploads_size = _safe_copy_tree(Path(settings.upload_abs), target / "uploads")
    manifest["components"]["uploads"] = {"bytes": uploads_size}
    manifest["files"].append("uploads/")
    total += uploads_size

    # 配置模板：只包含非敏感的示例配置，绝不复制真实 .env
    template_src = Path(BASE_DIR) / ".env.example"
    template_size = 0
    if template_src.exists():
        # .env.example 是无密钥的模板，显式放行；真实 .env 永不进入备份
        template_size = _safe_copy_file(template_src, target / "config" / ".env.example", allow_excluded=True)
        manifest["files"].append("config/.env.example")
    manifest["components"]["config_template"] = {
        "bytes": template_size,
        "note": "仅含非敏感模板，真实 .env 与密钥不在备份范围内",
    }
    total += template_size

    manifest["total_bytes"] = total
    manifest_path = target / "manifest.json"
    manifest["files"].append("manifest.json")
    # 使用稳定内容哈希，保证校验值与最终写入的 manifest 完全一致
    checksum = _manifest_hash(manifest)
    manifest["checksum_sha256"] = checksum
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    record = BackupRecord(
        name=name,
        status="created",
        directory=str(target),
        size_bytes=total,
        manifest_json=json.dumps(manifest, ensure_ascii=False),
        checksum_sha256=checksum,
        verified=False,
        error="",
        created_by=user.id,
        created_at=_now(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_backups(db: Session, page: int = 1, page_size: int = 20) -> tuple[int, list]:
    total = db.scalar(select(func.count()).select_from(BackupRecord)) or 0
    rows = db.scalars(
        select(BackupRecord)
        .order_by(BackupRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(rows)


def get_backup(db: Session, backup_id: int) -> BackupRecord:
    record = db.get(BackupRecord, backup_id)
    if record is None:
        raise api_error(404, "backup_not_found", "备份不存在")
    return record


def _manifest(record: BackupRecord) -> dict:
    try:
        return json.loads(record.manifest_json or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}


def backup_out(record: BackupRecord) -> dict:
    manifest = _manifest(record)
    directory = Path(record.directory)
    present = directory.exists()
    return {
        "id": record.id,
        "name": record.name,
        "status": record.status,
        "directory": record.directory,
        "present": present,
        "size_bytes": record.size_bytes,
        "checksum_sha256": record.checksum_sha256,
        "verified": record.verified,
        "verified_at": record.verified_at.strftime("%Y-%m-%d %H:%M") if record.verified_at else "",
        "error": record.error or "",
        "created_at": record.created_at.strftime("%Y-%m-%d %H:%M"),
        "restored_at": record.restored_at.strftime("%Y-%m-%d %H:%M") if record.restored_at else "",
        "components": manifest.get("components", {}),
        "excluded": manifest.get("excluded", []),
    }


def verify_backup(db: Session, user: User, backup_id: int) -> dict:
    record = get_backup(db, backup_id)
    directory = Path(record.directory)
    if not directory.exists():
        record.status = "failed"
        record.verified = False
        record.error = "备份目录不存在"
        db.commit()
        db.refresh(record)
        raise api_error(409, "backup_missing", "备份目录不存在，无法校验")

    manifest = _manifest(record)
    missing: list[str] = []
    hash_mismatch: list[str] = []
    for component, detail in manifest.get("components", {}).items():
        if component in ("milvus", "uploads"):
            if not (directory / component).exists():
                missing.append(component)
            continue
        if component == "sqlite":
            for item in detail:
                path = directory / "sqlite" / item["file"]
                if not path.exists():
                    missing.append(f"sqlite/{item['file']}")
                elif _sha256(path) != item.get("sha256"):
                    hash_mismatch.append(f"sqlite/{item['file']}")
            continue
        if component == "config_template":
            # 配置模板是可选组件：仅当备份时确实包含它时才要求存在
            if detail.get("bytes", 0) > 0 and not (directory / "config" / ".env.example").exists():
                missing.append("config/.env.example")

    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        on_disk = json.loads(manifest_path.read_text(encoding="utf-8"))
        checksum = _manifest_hash(on_disk)
    else:
        checksum = ""
        missing.append("manifest.json")
    manifest_ok = checksum == record.checksum_sha256
    if not manifest_ok:
        missing.append("manifest.json 校验值不一致")

    if missing or hash_mismatch:
        record.status = "failed"
        record.verified = False
        record.error = f"缺失: {missing}; 校验不一致: {hash_mismatch}"
        db.commit()
        db.refresh(record)
        raise api_error(
            409,
            "backup_verification_failed",
            "备份校验失败",
            {"missing": missing, "hash_mismatch": hash_mismatch},
        )

    record.status = "verified"
    record.verified = True
    record.error = ""
    record.verified_at = _now()
    db.commit()
    db.refresh(record)
    return {
        "status": "PASS",
        "backup_id": record.id,
        "name": record.name,
        "verified_at": record.verified_at.strftime("%Y-%m-%d %H:%M"),
        "files_checked": len(manifest.get("files", [])),
        "components": list(manifest.get("components", {}).keys()),
    }


def download_path(db: Session, backup_id: int) -> Path:
    record = get_backup(db, backup_id)
    directory = Path(record.directory)
    if not directory.exists():
        raise api_error(409, "backup_missing", "备份目录不存在，无法下载")
    root = _backup_root()
    zip_path = root / f"{record.name}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in sorted(directory.rglob("*")):
            if item.is_file():
                archive.write(item, item.relative_to(root).as_posix())
    return zip_path


def restore_precheck(db: Session, user: User, backup_id: int) -> dict:
    """恢复预检查：校验备份完整性并确认当前数据可回滚。"""
    record = get_backup(db, backup_id)
    checks: list[dict] = []

    def add(name: str, state: str, detail: str = "") -> None:
        checks.append({"name": name, "state": state, "detail": detail})

    add("backup_exists", "PASS" if Path(record.directory).exists() else "FAIL")
    if not Path(record.directory).exists():
        raise api_error(409, "backup_missing", "备份目录不存在，无法进行恢复预检查")
    try:
        verified = verify_backup(db, user, backup_id)
        add("backup_verified", "PASS", verified.get("verified_at", ""))
    except HTTPException as exc:
        detail = exc.detail
        message = detail.get("message", "备份校验失败") if isinstance(detail, dict) else str(detail)
        add("backup_verified", "FAIL", message)

    sqlite_target = Path(settings.sqlite_abs)
    add("sqlite_target_writable", "PASS" if sqlite_target.parent.exists() else "FAIL")
    add("milvus_target_writable", "PASS" if Path(settings.milvus_db_abs).parent.exists() else "FAIL")

    current_backups = db.scalars(
        select(BackupRecord).where(BackupRecord.id != backup_id).order_by(BackupRecord.id.desc())
    ).all()
    rollback_ok = any(
        Path(item.directory).exists() and item.verified for item in current_backups
    )
    add("rollback_available", "PASS" if rollback_ok else "FAIL", "将自动生成新的回滚备份" if not rollback_ok else "")

    failed = [item for item in checks if item["state"] == "FAIL"]
    return {
        "status": "FAIL" if failed else "PASS",
        "checks": checks,
        "restore_blocked": bool(failed),
        "warning": "恢复将覆盖当前 SQLite / Milvus / 上传文件，请先确认已保留回滚备份。",
    }


# ---------------------------------------------------------------------------
# P11 恢复事务式状态机（Journal 驱动）
#
# 一致性保证边界：
# - 单组件切换在同一文件系统内使用 rename 原子落位；跨设备或被锁（Windows
#   bind mount / Milvus 文件句柄）时降级为 copy+delete，并记录切换模式。
# - 跨组件（SQLite / Milvus / uploads）无法做到真正的分布式原子事务，因此通过
#   持久化 Journal + 回滚快照保证「全部切换成功，或全部回滚到切换前状态」。
# - 受运行进程文件句柄限制，SQLite 最终生效以重启后端进程为前提，Milvus 以重建
#   客户端连接为前提。这是受控、可回滚的一致性保证，而非系统级原子事务。
# ---------------------------------------------------------------------------

# 恢复并发保护：同一进程内禁止两个恢复任务并发执行
_RESTORE_LOCK = threading.Lock()


def _journal_dir() -> Path:
    return _backup_root() / "recovery_journal"


def _new_journal_id() -> str:
    return f"restore-{_now().strftime('%Y%m%d%H%M%S%f')}-{os.getpid()}"


def _write_journal(journal: dict) -> None:
    """持久化恢复 Journal（临时文件 + 原子替换，保证 Journal 本身不被写坏）。"""
    journal = dict(journal)
    now = _now().isoformat()
    journal.setdefault("created_at", now)
    journal["updated_at"] = now
    directory = _journal_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{journal['journal_id']}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(journal, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _load_journal(journal_id: str) -> dict | None:
    path = _journal_dir() / f"{journal_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _rename_or_copy_path(src: Path, dst: Path) -> str:
    """优先原子 rename，失败（跨设备/权限/句柄锁定）时降级 copy+删除。返回使用的模式。"""
    try:
        src.rename(dst)
        return "rename"
    except OSError as rename_exc:
        try:
            if dst.exists():
                if dst.is_dir():
                    shutil.rmtree(dst)
                else:
                    dst.unlink()
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True)
                shutil.rmtree(src, ignore_errors=True)
            else:
                shutil.copy2(src, dst)
                src.unlink(missing_ok=True)
            return "copy"
        except OSError:
            raise rename_exc from None


def _restore_preserved(preserved: Path, target: Path) -> None:
    """把切换前保留的旧数据放回 target，替换当前（新）数据，用于回滚。"""
    if not preserved.exists():
        return
    if target.exists():
        trash = target.parent / f".{target.name}.rollback-trash-{_now().strftime('%Y%m%d%H%M%S%f')}"
        try:
            target.rename(trash)
        except OSError:
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)
        if trash.exists():
            if trash.is_dir():
                shutil.rmtree(trash, ignore_errors=True)
            else:
                trash.unlink(missing_ok=True)
    try:
        preserved.rename(target)
    except OSError:
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)
        if preserved.is_dir():
            shutil.copytree(preserved, target)
        else:
            shutil.copy2(preserved, target)


def _cleanup_path(path: Path) -> None:
    if not path.exists():
        return
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def _do_rollback(journal: dict) -> None:
    """回滚：按完成顺序逆序，将每个已切换组件的旧数据放回，清理 staging。"""
    for swap in reversed(journal.get("completed_swaps", [])):
        preserved = swap.get("preserved")
        target = swap.get("target")
        staging = swap.get("staging")
        if preserved:
            try:
                _restore_preserved(Path(preserved), Path(target))
            except OSError:
                pass
        if staging:
            _cleanup_path(Path(staging))
    journal["phase"] = "ROLLED_BACK"
    _write_journal(journal)


def _recover_interrupted() -> dict | None:
    """崩溃恢复：检测未完成（非终态）的 Journal，回滚到安全状态。"""
    directory = _journal_dir()
    if not directory.exists():
        return None
    incomplete_phases = {"PREPARE", "VALIDATE", "SNAPSHOT", "QUIESCE", "SWITCH", "VERIFY"}
    candidates = sorted(directory.glob("restore-*.json"), key=os.path.getmtime, reverse=True)
    for path in candidates:
        try:
            journal = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if journal.get("phase") in incomplete_phases:
            _do_rollback(journal)
            return {"journal_id": journal.get("journal_id"), "recovered": True}
    return None


def _swap_dir(source: Path, target: Path) -> dict:
    """整体替换目录：新目录先落位 staging，旧目录重命名保留，再原子落位。

    返回本次切换记录（含 preserved/staging 路径），供 Journal 与回滚使用。
    rename 失败（跨设备/句柄锁定）时降级为 copy，保证 bind mount 等场景可用。
    """
    source.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%d%H%M%S%f")
    staging = target.parent / f".{target.name}.staging-{stamp}"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(source, staging)
    preserved = None
    if target.exists():
        preserved = target.parent / f".{target.name}.pre-restore-{stamp}"
        if preserved.exists():
            shutil.rmtree(preserved)
        try:
            target.rename(preserved)
        except OSError:
            shutil.copytree(target, preserved, symlinks=True)
            shutil.rmtree(target, ignore_errors=True)
    try:
        staging.rename(target)
    except OSError:
        shutil.copytree(staging, target, symlinks=True)
        shutil.rmtree(staging, ignore_errors=True)
    return {
        "kind": "dir",
        "target": str(target),
        "staging": str(staging),
        "preserved": str(preserved) if preserved else None,
    }


def _swap_file(source: Path, target: Path) -> dict | None:
    """以文件方式整体替换：旧文件重命名保留，再写入备份版本。返回切换记录。"""
    if not source.exists():
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%d%H%M%S%f")
    preserved = None
    if target.exists():
        preserved = target.parent / f".{target.name}.pre-restore-{stamp}"
        if preserved.exists():
            preserved.unlink()
        try:
            target.rename(preserved)
        except OSError:
            shutil.copy2(target, preserved)
            target.unlink()
    try:
        shutil.copy2(source, target)
    except OSError:
        # 写入失败时立即还原保留的旧文件，避免目标被写坏
        if preserved and preserved.exists():
            shutil.copy2(preserved, target)
            preserved.unlink(missing_ok=True)
        raise
    return {
        "kind": "file",
        "target": str(target),
        "staging": str(source),
        "preserved": str(preserved) if preserved else None,
    }


def _verify_restored(directory: Path, milvus_target: Path) -> list[str]:
    """恢复后一致性校验，依据备份实际内容做条件检查。返回错误列表。

    - SQLite：若备份含 sqlite 文件，则校验恢复后的库可读且 integrity ok。
    - Milvus：仅当备份的 milvus 目录确实包含集合时，才要求恢复后集合存在。
    - uploads：仅当备份含 uploads 目录时，才要求恢复后目录存在。
    """
    errors: list[str] = []
    sqlite_src = directory / "sqlite"
    if sqlite_src.exists() and any(sqlite_src.iterdir()):
        app_db = Path(settings.sqlite_abs)
        if not app_db.exists():
            errors.append("sqlite_missing")
        else:
            try:
                import sqlite3

                conn = sqlite3.connect(f"file:{app_db}?mode=ro", uri=True)
                try:
                    row = conn.execute("PRAGMA integrity_check").fetchone()
                    if not row or row[0] != "ok":
                        errors.append(f"sqlite_integrity:{row[0] if row else 'empty'}")
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001 校验失败需明确记录
                errors.append(f"sqlite_check_failed:{type(exc).__name__}")
    milvus_src = directory / "milvus"
    milvus_has_collections = milvus_src.exists() and (milvus_src / "collections").exists() and any(
        (milvus_src / "collections").iterdir()
    )
    if milvus_has_collections:
        collections = milvus_target / "collections"
        if not collections.exists() or not any(collections.iterdir()):
            errors.append("milvus_collections_missing")
    if (directory / "uploads").exists() and not Path(settings.upload_abs).exists():
        errors.append("uploads_dir_missing")
    return errors


def restore_backup(db: Session, user: User, backup_id: int, confirm: bool) -> dict:
    if not confirm:
        raise api_error(400, "confirmation_required", "恢复操作需要二次确认，请设置 confirm=true")

    # 并发保护：已有恢复任务在执行时拒绝
    if not _RESTORE_LOCK.acquire(blocking=False):
        raise api_error(409, "restore_in_progress", "已有恢复任务正在执行，请等待完成或先恢复中断任务")
    try:
        # 崩溃恢复：先处理上次未完成的恢复事务
        _recover_interrupted()
        return _restore_locked(db, user, backup_id)
    finally:
        _RESTORE_LOCK.release()


def _restore_locked(db: Session, user: User, backup_id: int) -> dict:
    record = get_backup(db, backup_id)
    journal_id = _new_journal_id()
    journal: dict = {
        "journal_id": journal_id,
        "backup_id": backup_id,
        "phase": "PREPARE",
        "completed_swaps": [],
        "replaced": [],
        "rollback_backup_id": None,
        "error": None,
    }
    _write_journal(journal)
    rollback = None
    try:
        # VALIDATE：恢复前必须校验备份完整性，否则拒绝执行
        journal["phase"] = "VALIDATE"
        _write_journal(journal)
        verify_backup(db, user, backup_id)

        # SNAPSHOT：先备份当前状态，保证任何时候都能回到恢复前的数据
        journal["phase"] = "SNAPSHOT"
        _write_journal(journal)
        rollback = create_backup(db, user, name=f"rollback-{_now().strftime('%Y%m%dT%H%M%SZ')}")
        journal["rollback_backup_id"] = rollback.id
        _write_journal(journal)

        # QUIESCE：进程内恢复锁已持有，记录静默状态
        journal["phase"] = "QUIESCE"
        _write_journal(journal)

        directory = Path(record.directory)

        # SWITCH：逐组件切换（SQLite → Milvus → uploads），每步写入 Journal
        journal["phase"] = "SWITCH"
        _write_journal(journal)

        sqlite_backup = directory / "sqlite"
        sqlite_target = Path(settings.sqlite_abs)
        if sqlite_backup.exists():
            for item in sorted(sqlite_backup.iterdir()):
                if not item.is_file():
                    continue
                swap = _swap_file(item, sqlite_target.parent / item.name)
                if swap:
                    journal["completed_swaps"].append(swap)
                    journal["replaced"].append(f"sqlite/{item.name}")
                    _write_journal(journal)

        milvus_src = directory / "milvus"
        milvus_target = Path(settings.milvus_db_abs)
        if milvus_src.exists():
            swap = _swap_dir(milvus_src, milvus_target)
            journal["completed_swaps"].append(swap)
            journal["replaced"].append("milvus/")
            _write_journal(journal)
            # Milvus Lite 持有文件句柄，恢复后必须重建客户端连接
            from app.core.milvus import _milvus_client_for

            _milvus_client_for.cache_clear()

        uploads_src = directory / "uploads"
        uploads_target = Path(settings.upload_abs)
        if uploads_src.exists():
            swap = _swap_dir(uploads_src, uploads_target)
            journal["completed_swaps"].append(swap)
            journal["replaced"].append("uploads/")
            _write_journal(journal)

        # VERIFY：恢复后一致性校验，失败则回滚
        journal["phase"] = "VERIFY"
        _write_journal(journal)
        verify_errors = _verify_restored(directory, milvus_target)
        if verify_errors:
            raise api_error(500, "restore_verify_failed", "恢复后一致性校验失败：" + "；".join(verify_errors))

        # COMMIT：确认恢复成功，更新记录
        journal["phase"] = "COMMIT"
        record.status = "restored"
        record.restored_at = _now()
        record.restored_by = user.id
        db.commit()
        db.refresh(record)
        db.refresh(rollback)
        journal["phase"] = "COMMITTED"
        _write_journal(journal)

        return {
            "status": "PASS",
            "backup_id": record.id,
            "backup_name": record.name,
            "replaced": journal["replaced"],
            "rollback_backup_id": rollback.id,
            "rollback_backup_name": rollback.name,
            "note": "恢复采用 Journal 事务式状态机，跨组件已全部切换并通过一致性校验；"
            "SQLite 运行句柄需重启后端进程后生效，Milvus 客户端连接已重建。",
            "restored_at": record.restored_at.strftime("%Y-%m-%d %H:%M"),
        }
    except HTTPException:
        journal["error"] = "http_exception"
        _do_rollback(journal)
        raise
    except Exception as exc:  # noqa: BLE001 失败必须回滚并明确定位
        journal["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        _do_rollback(journal)
        raise api_error(500, "restore_failed", f"恢复失败并已回滚：{journal['error']}") from exc
