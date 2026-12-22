#!/usr/bin/env python3
"""星枢 V0.1 模拟 Worker（Mock Worker）。
用于模拟真实 Agent 执行节点的完整生命周期：
轮询领单 -> 后台线程定时发心跳 -> 分步执行并上报步骤/Token -> 响应 ABORT 或超预算指令 -> 上报终态。
"""

import argparse
import threading
import time
import requests


def claim_task(server_url: str, worker_id: str, task_types: list[str], lease_seconds: int):
    """向服务端抢占一条待执行任务；若当前无任务则返回 None。"""
    payload = {"workerId": worker_id, "leaseSeconds": lease_seconds}
    if task_types:
        payload["supportedTaskTypes"] = task_types
    resp = requests.post(f"{server_url}/api/internal/workers/claim", json=payload, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def send_heartbeat(server_url: str, task_id: str, worker_id: str, attempt_no: int, lease_seconds: int):
    """发送心跳延长租约；若服务端返回 ABORT 表示已失权或被取消。"""
    resp = requests.post(
        f"{server_url}/api/internal/tasks/{task_id}/heartbeat",
        json={"workerId": worker_id, "attemptNo": attempt_no, "leaseSeconds": lease_seconds},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("data")


def report_step(server_url: str, task_id: str, body: dict):
    """上报单步执行完成记录，获取服务端下一步指令（CONTINUE / STOP_BUDGET_EXCEEDED / ABORT）。"""
    resp = requests.post(f"{server_url}/api/internal/tasks/{task_id}/steps", json=body, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def finish_task(server_url: str, task_id: str, worker_id: str, attempt_no: int,
                outcome: str, result_payload=None, error_code=None, error_message=None):
    """上报任务最终结果（SUCCEEDED / FAILED / RETRYABLE_FAILED）。"""
    body = {
        "workerId": worker_id,
        "attemptNo": attempt_no,
        "outcome": outcome,
    }
    if result_payload is not None:
        body["resultPayload"] = result_payload
    if error_code is not None:
        body["errorCode"] = error_code
    if error_message is not None:
        body["errorMessage"] = error_message

    resp = requests.post(f"{server_url}/api/internal/tasks/{task_id}/finish", json=body, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def execute_task(args, task: dict):
    """执行单条任务：开启后台心跳线程，同时主线程按步模拟执行与上报。"""
    task_id = task["taskId"]
    attempt_no = task["attemptNo"]
    stop_event = threading.Event()   # 任务结束时通知心跳线程退出
    abort_event = threading.Event()  # 收到服务端 ABORT 时通知主线程协作停止

    def heartbeat_loop():
        while not stop_event.wait(args.heartbeat_interval_sec):
            try:
                hb = send_heartbeat(args.server_url, task_id, args.worker_id, attempt_no, args.lease_seconds)
                print(f"[{args.worker_id}] heartbeat task={task_id} -> action={hb['action']}")
                if hb.get("action") == "ABORT":
                    abort_event.set()
                    return
            except Exception as exc:
                print(f"[{args.worker_id}] heartbeat error: {exc}")

    hb_thread = threading.Thread(target=heartbeat_loop, daemon=True)
    hb_thread.start()

    try:
        completed_steps = 0
        budget_stopped = False

        for step_idx in range(1, args.steps + 1):
            # 每步开始前检查是否已收到中止信号（协作式停止）
            if abort_event.is_set():
                print(f"[{args.worker_id}] aborting task={task_id} before step {step_idx}")
                return

            # 模拟调用大模型或工具的耗时
            time.sleep(args.step_delay_ms / 1000.0)

            step_type = "MODEL_CALL" if step_idx % 2 == 1 else "TOOL_CALL"
            prompt_tokens = args.tokens_per_step // 2
            completion_tokens = args.tokens_per_step - prompt_tokens
            step_res = report_step(args.server_url, task_id, {
                "workerId": args.worker_id,
                "attemptNo": attempt_no,
                "stepIndex": step_idx,
                "stepType": step_type,
                "toolName": "mock_search" if step_type == "TOOL_CALL" else None,
                "sideEffectType": "READ_ONLY",
                "inputSummary": f"Mock input for step {step_idx}",
                "outputSummary": f"Mock output for step {step_idx}",
                "status": "SUCCEEDED",
                "latencyMs": args.step_delay_ms,
                "promptTokens": prompt_tokens,
                "completionTokens": completion_tokens,
                "leaseSeconds": args.lease_seconds,
            })
            action = step_res.get("action")
            print(
                f"[{args.worker_id}] step {step_idx}/{args.steps} task={task_id} "
                f"used={step_res.get('usedSteps')}/{step_res.get('maxSteps')} steps, "
                f"{step_res.get('usedTokens')}/{step_res.get('maxTokens')} tokens -> {action}"
            )
            if action == "ABORT":
                abort_event.set()
                print(f"[{args.worker_id}] received ABORT on task={task_id}, stopping.")
                return
            if step_res.get("accepted"):
                completed_steps += 1
            # 触达预算红线且还有后续步骤未跑时，主动停止并报超预算失败
            if action == "STOP_BUDGET_EXCEEDED" and step_idx < args.steps:
                budget_stopped = True
                break

        if abort_event.is_set():
            return

        if budget_stopped:
            res = finish_task(
                args.server_url,
                task_id,
                args.worker_id,
                attempt_no,
                "FAILED",
                error_code="BUDGET_EXCEEDED",
                error_message=f"Stopped early after {completed_steps} steps due to budget limit",
            )
            print(f"[{args.worker_id}] finished task={task_id} (budget stopped) -> {res}")
        elif args.outcome == "SUCCEEDED":
            res = finish_task(
                args.server_url,
                task_id,
                args.worker_id,
                attempt_no,
                "SUCCEEDED",
                result_payload={
                    "handledBy": args.worker_id,
                    "attemptNo": attempt_no,
                    "completedSteps": completed_steps,
                    "echo": task.get("inputPayload"),
                },
            )
            print(f"[{args.worker_id}] finished task={task_id} -> {res}")
        else:
            res = finish_task(
                args.server_url,
                task_id,
                args.worker_id,
                attempt_no,
                args.outcome,
                error_code="MOCK_ERROR",
                error_message=f"Simulated {args.outcome} by {args.worker_id}",
            )
            print(f"[{args.worker_id}] finished task={task_id} -> {res}")
    finally:
        # 无论正常结束还是异常中止，都必须关闭心跳线程
        stop_event.set()
        hb_thread.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description="OrbitCore V0.1 Mock Worker")
    parser.add_argument("--server-url", default="http://localhost:8080")
    parser.add_argument("--worker-id", default="mock-worker-1")
    parser.add_argument("--task-types", default="", help="Comma-separated task types, empty for all")
    parser.add_argument("--lease-seconds", type=int, default=30)
    parser.add_argument("--heartbeat-interval-sec", type=float, default=5.0)
    parser.add_argument("--steps", type=int, default=3, help="Number of steps to simulate per task")
    parser.add_argument("--step-delay-ms", type=int, default=300)
    parser.add_argument("--tokens-per-step", type=int, default=500)
    parser.add_argument("--poll-ms", type=int, default=1000)
    parser.add_argument("--outcome", choices=["SUCCEEDED", "FAILED", "RETRYABLE_FAILED"], default="SUCCEEDED")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    task_types = [t.strip() for t in args.task_types.split(",") if t.strip()]
    print(f"[{args.worker_id}] started, polling {args.server_url} ...")

    while True:
        try:
            task = claim_task(args.server_url, args.worker_id, task_types, args.lease_seconds)
            if not task:
                if args.once:
                    print(f"[{args.worker_id}] no pending task, exiting (--once).")
                    break
                time.sleep(args.poll_ms / 1000.0)
                continue

            print(f"[{args.worker_id}] claimed task={task['taskId']} attempt={task['attemptNo']}")
            execute_task(args, task)
            if args.once:
                break
        except KeyboardInterrupt:
            print(f"\n[{args.worker_id}] stopped by user.")
            break
        except Exception as exc:
            print(f"[{args.worker_id}] error: {exc}")
            if args.once:
                raise
            time.sleep(args.poll_ms / 1000.0)


if __name__ == "__main__":
    main()
