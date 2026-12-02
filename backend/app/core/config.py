"""全局配置：从 backend/.env 读取，集中管理外部依赖与运行参数。"""
from __future__ import annotations

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 向量维度：Milvus 建索引与 embedding 请求共用，保持单一来源，避免两处不一致
EMBED_DIM = 1024
INSECURE_ADMIN_PASSWORDS = {"123456", "password", "admin", "changeme", "change-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 应用
    app_name: str = "RAG Studio"
    app_version: str = "2.0.0"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    # 生产默认关闭 OpenAPI/Docs，避免暴露完整接口与数据结构。
    openapi_enabled: bool = False
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 安全
    jwt_secret: str = ""
    jwt_expire_minutes: int = 12 * 60
    admin_username: str = "admin"
    admin_initial_password: str = ""
    auto_bootstrap_admin: bool = True
    bootstrap_admin_file: str = "./data/bootstrap_admin.txt"
    # 单租户默认知识库：注册后是否自动授予默认 KB 读权限。
    # 多租户部署应设为 false，并通过显式成员授权控制访问。
    auto_grant_default_kb: bool = True

    # 阿里云百炼
    dashscope_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = "qwen-plus"
    embedding_model: str = "text-embedding-v4"
    dashscope_base_url: str = ""
    # DashScope OpenAI 兼容端点（供 Embedding/OCR/Judge 使用，独立于 LLM_PROVIDER）
    dashscope_llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    rerank_model: str = "gte-rerank-v2"
    # OCR：复用 DashScope 多模态模型做真实图片文字识别
    ocr_model: str = "qwen-vl-plus"
    ocr_timeout_seconds: float = 120.0
    # Judge：独立使用 DashScope qwen 模型，避免切换 LLM Provider 影响评估
    judge_model: str = "qwen-plus"

    # DeepSeek（OpenAI 兼容）。与 DashScope 凭据/端点严格隔离。
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # 存储
    milvus_db_path: str = "./data/milvus.db"
    sqlite_path: str = "./data/app.db"
    upload_dir: str = "./data/uploads"
    backup_dir: str = "./data/backups"

    # Provider 选择。dashscope 为真实外部调用；local_* 为明确标注的本地算法/模拟能力。
    embedding_provider: str = "dashscope"
    rerank_provider: str = "dashscope"
    llm_provider: str = "dashscope"
    embedding_dimension: int = EMBED_DIM
    embedding_batch_size: int = 16
    embedding_timeout_seconds: float = 120.0
    llm_timeout_seconds: float = 120.0
    rerank_timeout_seconds: float = 60.0
    # Rerank 熔断：已知不可用时跳过外部请求，直接 lexical 降级
    rerank_circuit_cooldown_seconds: float = 60.0
    rerank_circuit_failure_threshold: int = 3
    # LLM 瞬时故障（超时/网络/限流/5xx）重试次数与退避基数（秒）。
    llm_max_attempts: int = 2
    llm_retry_backoff_seconds: float = 0.5
    # 成本估算单价（每 1K token）。留空表示价格未知，界面显示 UNKNOWN，不做虚构估算。
    llm_price_input_per_1k: str = ""
    llm_price_output_per_1k: str = ""
    # 价格来源与生效时间仅用于展示审计口径，不影响实际计费。
    llm_price_source: str = ""
    llm_price_effective_at: str = ""

    # Provider Probe 记录超过该时长后标记为历史状态，需要重新检查。
    provider_probe_stale_seconds: int = 900

    # 文档与知识加工
    max_upload_bytes: int = 20 * 1024 * 1024
    allowed_extensions: str = "txt,md,pdf,docx,html,htm,png,jpg,jpeg,bmp,webp"
    chunk_size: int = 500
    chunk_overlap: int = 50
    min_chunk_chars: int = 20
    index_collection: str = "rag_chunks_v2"

    # 检索
    retrieve_top_k: int = 12
    rerank_top_n: int = 6
    dense_weight: float = 1.0
    sparse_weight: float = 1.0
    rrf_k: int = 60
    max_context_chars: int = 8000
    cache_ttl_seconds: int = 86400
    cache_threshold: float = 0.92

    # Agent
    agent_enabled: bool = True
    agent_planner: str = "heuristic"
    agent_answer_provider: str = "auto"
    agent_max_steps: int = 4
    agent_max_tool_calls: int = 8
    agent_max_refinements: int = 1
    agent_min_evidence: int = 1
    agent_min_coverage: float = 0.5
    agent_min_overlap: float = 0.15
    agent_timeout_seconds: float = 90.0

    # Graph RAG（可选）
    graph_enabled: bool = True
    graph_max_hops: int = 2
    graph_max_candidates: int = 20

    # 评估：默认关闭 LLM Judge（N 样本 x 6 指标会放大成 6N 次真实调用），
    # 需要回答质量指标时由管理员显式开启。
    evaluation_judge_enabled: bool = False

    # 观测
    trace_sample_rate: float = 1.0
    trace_retention_days: int = 7
    trace_store_size: int = 500
    log_json: bool = True
    # 指标持久化：序列状态每 15s 落盘，历史采样默认 5 分钟一次，保留 7 天。
    metrics_persist_enabled: bool = True
    metrics_persist_interval_seconds: int = 15
    metrics_history_interval_seconds: int = 300
    metrics_retention_days: int = 7

    @property
    def milvus_db_abs(self) -> str:
        return self._resolve(self.milvus_db_path)

    @property
    def sqlite_abs(self) -> str:
        return self._resolve(self.sqlite_path)

    @property
    def upload_abs(self) -> str:
        return self._resolve(self.upload_dir)

    @property
    def backup_abs(self) -> str:
        return self._resolve(self.backup_dir)

    @property
    def bootstrap_admin_abs(self) -> str:
        return self._resolve(self.bootstrap_admin_file)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_extension_set(self) -> set[str]:
        return {item.strip().lower().lstrip(".") for item in self.allowed_extensions.split(",") if item.strip()}

    def _resolve(self, value: str) -> str:
        path = Path(value)
        return str(path if path.is_absolute() else (BASE_DIR / path).resolve())

    @model_validator(mode="after")
    def _check_jwt_secret(self) -> Settings:
        if self.app_env.lower() == "test":
            return self
        # 安全红线：禁止用占位/过短密钥启动，防止 token 被轻易伪造。
        if not self.jwt_secret or self.jwt_secret in {"change-me", "changeme"} or len(self.jwt_secret) < 32:
            raise ValueError(
                "JWT_SECRET 不满足安全要求：请在 backend/.env 中配置至少 32 位的随机密钥"
            )
        return self


settings = Settings()
