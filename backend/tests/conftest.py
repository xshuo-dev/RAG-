"""pytest 全局配置：隔离测试密钥与模块导入路径。"""
import os
import sys
from pathlib import Path

# backend 目录加入 sys.path，使 `from app.core.xxx import ...` 可用
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 测试只使用固定测试密钥；绝不读取或写入真实供应商凭据。
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET", "test-only-secret-0123456789abcdef0123456789abcdef")

# 测试隔离：即使本地 backend/.env 配了真实 Provider，测试也必须使用
# 无凭据的确定性配置，避免意外发起真实付费调用或依赖外部账户状态。
os.environ["LLM_PROVIDER"] = "dashscope"
os.environ["EMBEDDING_PROVIDER"] = "local_hash"
os.environ["DASHSCOPE_API_KEY"] = ""
os.environ["DEEPSEEK_API_KEY"] = ""
# 测试不启动后台指标持久化线程；持久化用例显式调用 flush/restore。
os.environ["METRICS_PERSIST_ENABLED"] = "false"
