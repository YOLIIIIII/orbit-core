#!/usr/bin/env python3
"""Minimal Mock Worker for OrbitCore Stage 1."""

import argparse
import time
import requests


def claim_task(server_url: str, worker_id: str, task_types: list[str], lease_seconds: int):
    payload = {
        "workerId": worker_id,
        "leaseSeconds": lease_seconds,
    }
    if task_types:
        payload["supportedTaskTypes"] = task_types
    resp = requests.post(f"{server_url}/api/internal/workers/claim", json=payload, timeout=10)
    resp.raise_for_status()
    return resp.json().get("data")


def finish_task(server_url: str, task_id: str, worker_id: str, attempt_no: int, outcome: str, input_payload):
    body = {
        "workerId": worker_id,
        "attemptNo": attempt_no,
        "outcome": outcome,
    }
    if outcome == "SUCCEEDED":
        body["resultPayload"] = {
            "handledBy": worker_id,
            "attemptNo": attempt_no,
            "echo": input_payload,
            "summary": "Mock worker finished task successfully",
        }
    else:
        body["errorCode"] = "MOCK_ERROR"
        body["errorMessage"] = f"Simulated {outcome} by {worker_id}"

    resp = requests.post(f"{server_url}/api/internal/tasks/{task_id}/finish", json=body, timeout=10)
    resp.raise_for_status()
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="OrbitCore Stage 1 Mock Worker")
    parser.add_argument("--server-url", default="http://localhost:8080")
    parser.add_argument("--worker-id", default="mock-worker-1")
    parser.add_argument("--task-types", default="", help="Comma-separated task types, empty for all")
    parser.add_argument("--lease-seconds", type=int, default=30)
    parser.add_argument("--work-ms", type=int, default=500, help="Simulated execution duration in ms")
    parser.add_argument("--poll-ms", type=int, default=1000, help="Polling interval when idle in ms")
    parser.add_argument("--outcome", choices=["SUCCEEDED", "FAILED", "RETRYABLE_FAILED"], default="SUCCEEDED")
    parser.add_argument("--once", action="store_true", help="Exit after processing one task or one empty poll")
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

            task_id = task["taskId"]
            attempt_no = task["attemptNo"]
            print(f"[{args.worker_id}] claimed task={task_id} attempt={attempt_no} type={task['taskType']}")
            time.sleep(args.work_ms / 1000.0)

            res = finish_task(
                args.server_url,
                task_id,
                args.worker_id,
                attempt_no,
                args.outcome,
                task.get("inputPayload"),
            )
            print(f"[{args.worker_id}] finished task={task_id} -> {res.get('data')}")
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
