# -*- coding: utf-8 -*-
"""P10 压测脚本：针对检索端点（不依赖真实 LLM 凭据）。

背景：/api/chat 问答链路依赖真实 LLM（当前无凭据为 BLOCKED），无法产出有效
吞吐数据。/api/retrieval/search 使用 local_hash Embedding，无需模型凭据即可
真实运行，用于验证当前部署的检索链路吞吐与延迟。

运行（headless）：
  locust -f locustfile_retrieval.py --headless -u 10 -r 5 -t 2m --csv result_retrieval_10
"""
import json
import subprocess
from pathlib import Path

from locust import HttpUser, between, task

HERE = Path(__file__).parent
QUESTIONS = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))

LOADTEST_PASSWORD = "LoadTest#2026"
_user_counter = 0


def _next_username() -> str:
    global _user_counter
    _user_counter += 1
    return f"loadtest_p10_{_user_counter:02d}"


class RetrievalUser(HttpUser):
    """模拟单个真实用户：登录一次，然后循环发起检索。"""

    wait_time = between(0.5, 1.5)
    host = "http://127.0.0.1:8000"

    def on_start(self) -> None:
        self.username = _next_username()
        # 每个虚拟用户独立账号，避免共用限流桶，才能测出真实多用户吞吐。
        reg = self.client.post(
            "/api/auth/register",
            json={"username": self.username, "password": LOADTEST_PASSWORD},
            name="/api/auth/register [注册]",
        )
        login = self.client.post(
            "/api/auth/login",
            json={"username": self.username, "password": LOADTEST_PASSWORD},
            name="/api/auth/login [登录]",
        )
        login.raise_for_status()
        self.token = login.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    @task
    def search(self) -> None:
        q = QUESTIONS[id(self) % len(QUESTIONS)]
        self.client.post(
            "/api/retrieval/search",
            json={"query": q, "top_k": 6},
            headers=self.headers,
            name="/api/retrieval/search [混合检索]",
        )
