#!/usr/bin/env python3
"""Stage 2 Mock Worker for OrbitCore with multi-step reporting, heartbeat thread, and ABORT/budget handling."""

import argparse
import threading
import time
import requests


def claim_task(server_url: str, worker_id: str, task_types: list[str], lease_seconds: int):
    payload = {"workerId": worker_id, "leaseSeconds": lease_seconds}
    if task_types:
        payload["supportedTaskTypes"] = task_types
    resp = requests.post(f"{server_url}/api/internal/workers/claim", json=payload, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def send_heartbeat(server_url: str, task_id: str, worker_id: str, attempt_no: int, lease_seconds: int):
    resp = requests.post(
        f"{server_url}/api/internal/tasks/{task_id}/heartbeat",
        json={"workerId": worker_id, "attemptNo": attempt_no, "leaseSeconds": lease_seconds},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("data")


def report_step(server_url: str, task_id: str, body: dict):
    resp = requests.post(f"{server_url}/api/internal/tasks/{task_id}/steps", json=body, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def finish_task(server_url: str, task_id: str, worker_id: str, attempt_no: int,
                outcome: str, result_payload=None, error_code=None, error_message=None):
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
    task_id = task["taskId"]
    attempt_no = task["attemptNo"]
    stop_event = threading.Event()
    abort_event = threading.Event()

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
            if abort_event.is_set():
                print(f"[{args.worker_id}] aborting task={task_id} before step {step_idx}")
                return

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
        stop_event.set()
        hb_thread.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description="OrbitCore Stage 2 Mock Worker")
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
