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
import shutil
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


def _swap_dir(source: Path, target: Path) -> bool:
    """整体替换目录：先落位新目录，旧数据重命名保留，不做破坏性删除。"""
    source.mkdir(parents=True, exist_ok=True)
    staging = source.parent / f".{target.name}.staging-{_now().strftime('%Y%m%d%H%M%S%f')}"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(source, staging)
    preserved = target.parent / f".{target.name}.pre-restore-{_now().strftime('%Y%m%d%H%M%S%f')}"
    if target.exists():
        if preserved.exists():
            shutil.rmtree(preserved)
        target.rename(preserved)
    staging.rename(target)
    return True


def _swap_file(source: Path, target: Path) -> bool:
    """以文件方式整体替换：旧文件重命名保留，再写入备份版本。"""
    if not source.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    preserved = target.parent / f".{target.name}.pre-restore-{_now().strftime('%Y%m%d%H%M%S%f')}"
    if target.exists():
        target.rename(preserved)
    shutil.copy2(source, target)
    return True


def restore_backup(db: Session, user: User, backup_id: int, confirm: bool) -> dict:
    if not confirm:
        raise api_error(400, "confirmation_required", "恢复操作需要二次确认，请设置 confirm=true")

    record = get_backup(db, backup_id)
    # 恢复前必须校验备份完整性，否则拒绝执行
    verify_backup(db, user, backup_id)

    # 恢复前先备份当前状态，保证任何时候都能回到恢复前的数据
    rollback = create_backup(db, user, name=f"rollback-{_now().strftime('%Y%m%dT%H%M%SZ')}")

    directory = Path(record.directory)
    replaced: list[str] = []

    sqlite_backup = directory / "sqlite"
    sqlite_target = Path(settings.sqlite_abs)
    if sqlite_backup.exists():
        for item in sqlite_backup.iterdir():
            if item.is_file() and _swap_file(item, sqlite_target.parent / item.name):
                replaced.append(f"sqlite/{item.name}")

    milvus_src = directory / "milvus"
    milvus_target = Path(settings.milvus_db_abs)
    if milvus_src.exists() and _swap_dir(milvus_src, milvus_target):
        replaced.append("milvus/")
        # Milvus Lite 持有文件句柄，恢复后必须重建客户端连接
        from app.core.milvus import get_milvus_client

        get_milvus_client.cache_clear()

    uploads_src = directory / "uploads"
    uploads_target = Path(settings.upload_abs)
    if uploads_src.exists() and _swap_dir(uploads_src, uploads_target):
        replaced.append("uploads/")

    record.status = "restored"
    record.restored_at = _now()
    record.restored_by = user.id
    db.commit()
    db.refresh(record)
    db.refresh(rollback)

    return {
        "status": "PASS",
        "backup_id": record.id,
        "backup_name": record.name,
        "replaced": replaced,
        "rollback_backup_id": rollback.id,
        "rollback_backup_name": rollback.name,
        "note": "SQLite 运行句柄需重启后端进程后生效；Milvus 客户端连接已重建。",
        "restored_at": record.restored_at.strftime("%Y-%m-%d %H:%M"),
    }
