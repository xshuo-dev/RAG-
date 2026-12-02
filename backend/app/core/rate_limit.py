"""内存滑动窗口限流（无需外部依赖，替代 Redis 限流）。"""
import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    """进程内的滑动窗口限流器，适合单机部署。"""

    _PRUNE_EVERY = 1000  # 每处理 1000 次请求做一次内存清理，避免 key 无界累积

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._ops = 0
        # FastAPI 的同步端点在线程池里并发执行，缺少锁会让 _prune 与写入竞态，
        # 触发 "dictionary changed size during iteration" 并让计数失真。
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """判断某 key 在当前窗口内是否还能放行；能则记一次并通过。"""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)

            self._ops += 1
            if self._ops >= self._PRUNE_EVERY:
                self._ops = 0
                self._prune(now)
            return True

    def _prune(self, now: float) -> None:
        """清理已过期/为空的 key，防止长时间运行后内存持续增长。调用方需持锁。"""
        stale = [k for k, q in list(self._hits.items()) if not q or now - q[-1] > self.window]
        for k in stale:
            del self._hits[k]


# 问答接口：每位用户每分钟最多 20 次
question_limiter = SlidingWindowLimiter(limit=20, window=60)

# 高成本端点：检索/Agent 含向量检索与（可选）外部模型调用，上传含解析与向量化
retrieval_limiter = SlidingWindowLimiter(limit=60, window=60)
agent_limiter = SlidingWindowLimiter(limit=30, window=60)
upload_limiter = SlidingWindowLimiter(limit=20, window=60)

# 认证入口：按“IP + 用户名”与“IP”双重限制，降低暴力破解与批量注册风险
login_limiter = SlidingWindowLimiter(limit=10, window=60)
login_ip_limiter = SlidingWindowLimiter(limit=30, window=60)
register_limiter = SlidingWindowLimiter(limit=5, window=300)
username_check_limiter = SlidingWindowLimiter(limit=20, window=60)

# 评估：导入样本与启动任务都属于高成本操作
evaluation_import_limiter = SlidingWindowLimiter(limit=10, window=300)
evaluation_task_limiter = SlidingWindowLimiter(limit=10, window=300)
