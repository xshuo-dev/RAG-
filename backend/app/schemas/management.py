"""R5 管理接口 Pydantic 模型：Provider、配置、备份。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


def _fmt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


# ---------- Models / Providers ----------


class ProviderOut(BaseModel):
    provider_type: str
    provider: str
    configured: bool
    state: str
    model: str
    capabilities: list[str]
    dimension: int | None = None
    detail: str
    latency_ms: float | None = None
    error_code: str = ""
    error_category: str = ""
    degraded: bool = False
    degradation_note: str = ""
    last_verified: str = ""


class ProviderListResponse(BaseModel):
    total: int
    items: list[ProviderOut]


class ProbeRequest(BaseModel):
    provider_type: str = Field(min_length=1, max_length=16)


class ProviderProbeOut(BaseModel):
    id: int
    provider_type: str
    provider: str
    model: str
    endpoint: str
    state: str
    configured: bool
    degraded: bool
    error_code: str
    error_category: str
    latency_ms: float | None = None
    response_status: int | None = None
    safe_message: str
    request_id: str
    checked_at: str
    stale: bool


class ProviderProbeListResponse(BaseModel):
    total: int
    items: list[ProviderProbeOut]


class ProbeResponse(BaseModel):
    status: str
    provider_type: str
    state: str
    configured: bool
    detail: str
    latency_ms: float | None = None
    error_code: str = ""
    error_category: str = ""
    degraded: bool = False
    degradation_note: str = ""
    last_verified: str = ""
    probe: ProviderProbeOut | None = None


class ModelOut(BaseModel):
    name: str
    provider_type: str
    model: str
    provider: str
    current: bool
    configured: bool
    credential_provider: str
    credential_configured: bool
    capabilities: list[str]
    dimension: int | None = None
    status: str
    degraded: bool = False
    needs_probe: bool = True
    last_probe_state: str = ""
    last_probe_at: str = ""
    last_probe_latency_ms: float | None = None
    last_probe_error_code: str = ""
    last_probe_response_status: int | None = None
    last_probe_stale: bool = False


class ModelListResponse(BaseModel):
    total: int
    items: list[ModelOut]


class ProviderSwitchIn(BaseModel):
    provider_type: str = Field(min_length=1, max_length=16)
    provider: str = Field(min_length=1, max_length=64)
    model: str = ""


class MigrationRunIn(BaseModel):
    target_provider: str = Field(min_length=1, max_length=64)
    target_model: str = Field(min_length=1, max_length=64)
    backup_name: str = ""


class MigrationStepOut(BaseModel):
    source_profile: str
    target_profile: str
    source_collection: str
    target_collection: str
    source_version_ids: list[int]
    source_chunk_count: int
    target_chunk_count: int
    backup_id: int | None = None
    backup_name: str
    status: str
    steps: list[str]
    error: str


# ---------- Settings ----------


class SettingItem(BaseModel):
    key: str
    type: str
    value: object
    default: object
    description: str
    minimum: float | None = None
    maximum: float | None = None
    restart_required: bool = False
    group: str = ""
    source: str = ""
    apply_live: bool = False


class SettingsResponse(BaseModel):
    groups: dict


class SettingUpdateIn(BaseModel):
    changes: dict


class UserSettingsResponse(BaseModel):
    items: list[SettingItem]


class UserSettingsUpdateIn(BaseModel):
    changes: dict


class ResetConfirmIn(BaseModel):
    confirm: bool = False


class ServerInfoOut(BaseModel):
    app_name: str
    app_version: str
    app_env: str
    app_host: str
    app_port: int
    log_level: str
    index_collection: str
    milvus_db_path: str
    sqlite_path: str
    upload_dir: str
    backup_dir: str
    max_upload_bytes: int
    allowed_extensions: list[str]


class SecurityInfoOut(BaseModel):
    jwt_secret_configured: bool
    jwt_secret_length_ok: bool
    jwt_expire_minutes: int
    admin_username: str
    auto_bootstrap_admin: bool
    cors_origin_count: int
    dashscope_api_key_configured: bool
    sensitive_env_writable: bool
    note: str


# ---------- Backup ----------


class BackupOut(BaseModel):
    id: int
    name: str
    status: str
    directory: str
    present: bool
    size_bytes: int
    checksum_sha256: str
    verified: bool
    verified_at: str
    error: str
    created_at: str
    restored_at: str
    components: dict
    excluded: list[str]


class BackupListResponse(BaseModel):
    total: int
    items: list[BackupOut]


class BackupCreateIn(BaseModel):
    name: str = ""


class BackupVerifyOut(BaseModel):
    status: str
    backup_id: int
    name: str
    verified_at: str
    files_checked: int
    components: list[str]


class RestorePrecheckOut(BaseModel):
    status: str
    checks: list[dict]
    restore_blocked: bool
    warning: str


class RestoreIn(BaseModel):
    confirm: bool = False


class RestoreOut(BaseModel):
    status: str
    backup_id: int
    backup_name: str
    replaced: list[str]
    rollback_backup_id: int
    rollback_backup_name: str
    note: str
    restored_at: str


class MessageOut(BaseModel):
    message: str
