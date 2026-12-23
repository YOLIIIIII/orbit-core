"""
OrbitCore V0.2 Stage 1 自动化端到端验证脚本（默认 Mock 模式，零 LLM 费用）。

验证三项核心联动能力：
1. 实验一（端到端正常闭环）：提交 interest_explore 任务 -> WonderOrbit 真实 LangGraph
   完成 6 步探索 -> OrbitCore 记录真实节点/工具轨迹并进入 SUCCEEDED，resultPayload
   包含真实推荐 direction 与 star_ids。
2. 实验二（图执行中途预算硬熔断）：提交 maxSteps=3 的 interest_explore 任务 -> 第 3 步
   上报后 OrbitCore 返回 STOP_BUDGET_EXCEEDED -> Worker 立刻中断后续节点，任务最终
   为 FAILED (BUDGET_EXCEEDED) 且 usedSteps == 3。
3. 实验三（协作式取消中途打断）：提交带 stepDelayMs=600 的任务 -> 监测到 Step 1
   上报后立即调用 /cancel -> Worker 在心跳或下一节点前收到 ABORT 并提前退出，
   任务最终为 CANCELLED 且未跑完 6 步。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
WORKER_SCRIPT = ROOT / "orbit-worker-wonder" / "worker.py"


def http_json(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    url = f"{base_url.rstrip('/')}{path}"
    req_headers = {"Accept": "application/json"}
    body_bytes: bytes | None = None
    if payload is not None:
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json; charset=utf-8"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url=url, data=body_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, json.loads(raw) if raw else {}


def submit_task(
    base_url: str,
    *,
    task_type: str,
    input_payload: dict[str, Any],
    max_steps: int = 10,
    max_tokens: int = 20000,
) -> str:
    idem_key = f"v02-{uuid.uuid4().hex[:12]}"
    status, body = http_json(
        base_url,
        "POST",
        "/api/tasks",
        payload={
            "appId": "wonder-orbit-v02",
            "taskType": task_type,
            "inputPayload": input_payload,
            "maxSteps": max_steps,
            "maxTokens": max_tokens,
            "maxRetries": 0,
            "timeoutSeconds": 120,
        },
        headers={"Idempotency-Key": idem_key},
    )
    assert status in (200, 201), f"submit_task failed: http={status}, body={body}"
    return body["data"]["taskId"]


def get_task(base_url: str, task_id: str) -> dict[str, Any]:
    status, body = http_json(base_url, "GET", f"/api/tasks/{task_id}")
    assert status == 200, f"get_task failed: http={status}, body={body}"
    return body["data"]


def get_steps(base_url: str, task_id: str) -> list[dict[str, Any]]:
    status, body = http_json(base_url, "GET", f"/api/tasks/{task_id}/steps")
    assert status == 200, f"get_steps failed: http={status}, body={body}"
    return body["data"]


def launch_worker(
    *,
    base_url: str,
    wonder_root: str,
    task_type: str,
    worker_id: str,
    mode: str = "mock",
    heartbeat_interval: float = 0.4,
) -> subprocess.Popen[str]:
    cmd = [
        sys.executable,
        str(WORKER_SCRIPT),
        "--server-url",
        base_url,
        "--wonder-root",
        wonder_root,
        "--mode",
        mode,
        "--worker-id",
        worker_id,
        "--task-type",
        task_type,
        "--heartbeat-interval",
        str(heartbeat_interval),
        "--poll-interval",
        "0.2",
        "--once",
        "--max-idle-seconds",
        "15",
    ]
    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def wait_worker(proc: subprocess.Popen[str], timeout: float = 30.0) -> str:
    out, _ = proc.communicate(timeout=timeout)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="OrbitCore V0.2 Stage 1 自动化验收脚本")
    parser.add_argument("--server-url", default="http://127.0.0.1:8080")
    parser.add_argument("--wonder-root", default=r"D:\Projects\wonder-orbit")
    args = parser.parse_args()

    # 0. 健康检查
    status, _ = http_json(args.server_url, "GET", "/api/health")
    assert status == 200, f"OrbitCore 服务端未就绪: http={status}"
    run_tag = uuid.uuid4().hex[:6]
    # 使用带隔离标签的 taskType，避免误认领历史残留任务
    task_type = f"interest_explore_{run_tag}"
    print(f"[INFO] OrbitCore OK | run_tag={run_tag} | task_type={task_type} | mode=mock")

    # =========================================================================
    # 实验一：正常 6 步 LangGraph 闭环
    # =========================================================================
    print("\n=== 实验一：WonderOrbit 真实 LangGraph 端到端闭环 (Mock, 0 费用) ===")
    t1 = submit_task(
        args.server_url,
        task_type=task_type,
        input_payload={"goal": "周末下午有 40 分钟，想找一个低消耗的兴趣切入点"},
        max_steps=10,
    )
    p1 = launch_worker(
        base_url=args.server_url,
        wonder_root=args.wonder_root,
        task_type=task_type,
        worker_id=f"w-v02-ok-{run_tag}",
    )
    out1 = wait_worker(p1)
    print(out1.strip())

    task1 = get_task(args.server_url, t1)
    steps1 = get_steps(args.server_url, t1)
    print(
        f"[CHECK 1] status={task1['status']} | usedSteps={task1['usedSteps']} | "
        f"steps_recorded={len(steps1)}"
    )
    for s in steps1:
        print(
            f"  step #{s['stepIndex']}: type={s['stepType']:<10} "
            f"tool={str(s.get('toolName') or '-'):<18} status={s['status']} "
            f"latency={s['latencyMs']}ms | {s.get('outputSummary', '')}"
        )
    assert task1["status"] == "SUCCEEDED", f"期望 SUCCEEDED，实际 {task1['status']}"
    assert len(steps1) == 6, f"期望 6 步 LangGraph 轨迹，实际 {len(steps1)}"
    result1 = task1.get("resultPayload") or {}
    assert result1.get("final", {}).get("star_ids"), "resultPayload 缺少真实 star_ids"
    print("[PASS 1] 6 步真实 LangGraph 轨迹与结果闭环验收通过！")

    # =========================================================================
    # 实验二：maxSteps=3 预算硬熔断
    # =========================================================================
    print("\n=== 实验二：maxSteps=3 图执行中途预算硬熔断 ===")
    t2 = submit_task(
        args.server_url,
        task_type=task_type,
        input_payload={"goal": "帮我探索一个新方向（测试预算上限 3 步）"},
        max_steps=3,
    )
    p2 = launch_worker(
        base_url=args.server_url,
        wonder_root=args.wonder_root,
        task_type=task_type,
        worker_id=f"w-v02-budget-{run_tag}",
    )
    out2 = wait_worker(p2)
    print(out2.strip())

    task2 = get_task(args.server_url, t2)
    steps2 = get_steps(args.server_url, t2)
    print(
        f"[CHECK 2] status={task2['status']} | errorCode={task2.get('errorCode')} | "
        f"usedSteps={task2['usedSteps']} | steps_recorded={len(steps2)}"
    )
    assert task2["status"] == "FAILED", f"期望 FAILED，实际 {task2['status']}"
    assert task2.get("errorCode") == "BUDGET_EXCEEDED", f"期望 BUDGET_EXCEEDED，实际 {task2.get('errorCode')}"
    assert task2["usedSteps"] == 3 and len(steps2) == 3, "期望精确停在第 3 步"
    print("[PASS 2] maxSteps=3 图执行中途熔断验收通过！")

    # =========================================================================
    # 实验三：协作式取消中途打断 LangGraph
    # =========================================================================
    print("\n=== 实验三：协作式 /cancel 中途打断 LangGraph ===")
    t3 = submit_task(
        args.server_url,
        task_type=task_type,
        input_payload={"goal": "测试取消打断", "stepDelayMs": 600},
        max_steps=10,
    )
    p3 = launch_worker(
        base_url=args.server_url,
        wonder_root=args.wonder_root,
        task_type=task_type,
        worker_id=f"w-v02-cancel-{run_tag}",
        heartbeat_interval=0.25,
    )

    # 等待至少 1 步上报后立即发起取消
    cancelled = False
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        cur_steps = get_steps(args.server_url, t3)
        if len(cur_steps) >= 1:
            c_status, c_body = http_json(args.server_url, "POST", f"/api/tasks/{t3}/cancel")
            assert c_status == 200, f"cancel failed: http={c_status}, body={c_body}"
            print(f"[INFO] 已在 Step #{len(cur_steps)} 上报后触发 /cancel")
            cancelled = True
            break
        time.sleep(0.1)

    assert cancelled, "等待 Step 1 上报超时，未能触发取消"
    out3 = wait_worker(p3)
    print(out3.strip())

    task3 = get_task(args.server_url, t3)
    steps3 = get_steps(args.server_url, t3)
    print(
        f"[CHECK 3] status={task3['status']} | usedSteps={task3['usedSteps']} | "
        f"steps_recorded={len(steps3)}"
    )
    assert task3["status"] == "CANCELLED", f"期望 CANCELLED，实际 {task3['status']}"
    assert 1 <= len(steps3) < 6, f"期望中途停止 (1 <= steps < 6)，实际 {len(steps3)}"
    print("[PASS 3] 协作式取消中途打断 LangGraph 验收通过！")

    print("\n================ V0.2 Stage 1 全部 3 项验收通过 ================")


if __name__ == "__main__":
    main()
