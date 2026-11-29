"""pytest 全局配置：隔离测试密钥与模块导入路径。"""
import os
import sys
from pathlib import Path

# backend 目录加入 sys.path，使 `from app.core.xxx import ...` 可用
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 测试只使用固定测试密钥；绝不读取或写入真实供应商凭据。
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET", "test-only-secret-0123456789abcdef0123456789abcdef")
