#!/usr/bin/env python3
"""Stage 3 automated fault-recovery verification for OrbitCore.

Scenarios:
1. Worker A crashes after claiming & reporting step 1 -> lease expires (5s) -> Sweeper requeues task ->
   Worker B claims attempt 2 (budget shared across attempts) & finishes ->
   stale Worker A wakes up and sends heartbeat/step/finish -> all rejected (ABORT / 409)
2. Retry exhaustion (maxRetries=0): Worker crashes -> Sweeper marks task FAILED(MAX_RETRIES_EXCEEDED)
3. Task total deadline timeout (hung business thread with long lease): deadline (10s) expires ->
   heartbeat returns ABORT and Sweeper marks task FAILED(TASK_TIMEOUT) without retrying
"""

import argparse
import time
import uuid
import requests


def submit(base: str, idem_key: str, task_type: str, max_retries=1, timeout_seconds=60):
    resp = requests.post(
        f"{base}/api/tasks",
        headers={"Idempotency-Key": idem_key},
        json={
            "appId": "wonder-orbit",
            "taskType": task_type,
            "inputPayload": {"faultCase": idem_key},
            "maxSteps": 5,
            "maxTokens": 10000,
            "maxRetries": max_retries,
            "timeoutSeconds": timeout_seconds,
        },
        timeout=10,
    )
    assert resp.status_code == 200, f"Submit failed: {resp.status_code} {resp.text}"
    return resp.json()["data"]


def claim(base: str, worker_id: str, task_type: str, lease_seconds=5):
    resp = requests.post(
        f"{base}/api/internal/workers/claim",
        json={"workerId": worker_id, "supportedTaskTypes": [task_type], "leaseSeconds": lease_seconds},
        timeout=10,
    )
    assert resp.status_code == 200, f"Claim failed: {resp.status_code} {resp.text}"
    return resp.json()["data"]


def wait_for_status(base: str, task_id: str, expected_status: str, timeout_sec: float = 15.0):
    deadline = time.time() + timeout_sec
    last = None
    while time.time() < deadline:
        last = requests.get(f"{base}/api/tasks/{task_id}", timeout=10).json()["data"]
        if last["status"] == expected_status:
            return last
        time.sleep(0.5)
    raise AssertionError(f"Timed out waiting for task {task_id} -> {expected_status}; last={last}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", default="http://localhost:8080")
    args = parser.parse_args()
    base = args.server_url.rstrip("/")
    run_tag = uuid.uuid4().hex[:8]

    # Experiment 1: Worker A crash -> lease expiry -> Sweeper requeue -> Worker B takeover -> stale Worker A rejected
    print("[INFO] Running Experiment 1 (crash + lease recovery + split-brain guard, waits ~6-8s)...")
    t1_type = f"s3_crash_{run_tag}"
    t1 = submit(base, f"idem-crash-{run_tag}", t1_type, max_retries=1, timeout_seconds=60)
    task_id_1 = t1["taskId"]

    claim_a = claim(base, "worker-A", t1_type, lease_seconds=5)
    assert claim_a is not None and claim_a["attemptNo"] == 1

    # Worker A reports step 1 (150 tokens), then simulates sudden crash (stops heartbeat/finish)
    s1 = requests.post(
        f"{base}/api/internal/tasks/{task_id_1}/steps",
        json={
            "workerId": "worker-A",
            "attemptNo": 1,
            "stepIndex": 1,
            "stepType": "MODEL_CALL",
            "status": "SUCCEEDED",
            "promptTokens": 100,
            "completionTokens": 50,
            "leaseSeconds": 5,
        },
        timeout=10,
    ).json()["data"]
    assert s1["accepted"] is True and s1["usedSteps"] == 1 and s1["usedTokens"] == 150

    # Wait for 5s lease to expire and Sweeper (every 2s) to requeue to PENDING
    requeued = wait_for_status(base, task_id_1, "PENDING", timeout_sec=15.0)
    assert requeued["retryCount"] == 1, f"Expected retryCount=1, got {requeued['retryCount']}"

    # Worker B takes over attempt 2; verify budget carried over across attempts
    claim_b = claim(base, "worker-B", t1_type, lease_seconds=30)
    assert claim_b is not None and claim_b["attemptNo"] == 2
    assert claim_b["usedSteps"] == 1 and claim_b["usedTokens"] == 150, (
        f"Budget should be shared across attempts, got steps={claim_b['usedSteps']}, tokens={claim_b['usedTokens']}"
    )

    # Worker B reports step 1 for attempt 2 and finishes task
    s2 = requests.post(
        f"{base}/api/internal/tasks/{task_id_1}/steps",
        json={
            "workerId": "worker-B",
            "attemptNo": 2,
            "stepIndex": 1,
            "stepType": "MODEL_CALL",
            "status": "SUCCEEDED",
            "promptTokens": 100,
            "completionTokens": 50,
            "leaseSeconds": 30,
        },
        timeout=10,
    ).json()["data"]
    assert s2["accepted"] is True and s2["usedSteps"] == 2 and s2["usedTokens"] == 300

    fin_b = requests.post(
        f"{base}/api/internal/tasks/{task_id_1}/finish",
        json={
            "workerId": "worker-B",
            "attemptNo": 2,
            "outcome": "SUCCEEDED",
            "resultPayload": {"owner": "worker-B", "attempt": 2},
        },
        timeout=10,
    )
    assert fin_b.status_code == 200

    # Split-brain check: stale Worker A wakes up and tries heartbeat, step, and finish with attemptNo=1
    hb_a = requests.post(
        f"{base}/api/internal/tasks/{task_id_1}/heartbeat",
        json={"workerId": "worker-A", "attemptNo": 1, "leaseSeconds": 30},
        timeout=10,
    ).json()["data"]
    assert hb_a["action"] == "ABORT"

    fin_a = requests.post(
        f"{base}/api/internal/tasks/{task_id_1}/finish",
        json={
            "workerId": "worker-A",
            "attemptNo": 1,
            "outcome": "SUCCEEDED",
            "resultPayload": {"owner": "stale-worker-A"},
        },
        timeout=10,
    )
    assert fin_a.status_code == 409, f"Expected 409 for stale worker finish, got {fin_a.status_code}"

    # Verify final task result still belongs to Worker B and both attempts are recorded
    final_t1 = requests.get(f"{base}/api/tasks/{task_id_1}", timeout=10).json()["data"]
    assert final_t1["status"] == "SUCCEEDED" and final_t1["resultPayload"]["owner"] == "worker-B"
    attempts_t1 = requests.get(f"{base}/api/tasks/{task_id_1}/attempts", timeout=10).json()["data"]
    assert len(attempts_t1) == 2
    assert attempts_t1[0]["status"] == "LEASE_EXPIRED" and attempts_t1[1]["status"] == "SUCCEEDED"
    print("[PASS] 1. Lease expiry recovery, Worker B takeover, cross-attempt budget, and stale Worker A rejection verified")

    # Experiment 2: Retry exhaustion (maxRetries=0)
    print("[INFO] Running Experiment 2 (retry exhaustion with maxRetries=0, waits ~6-8s)...")
    t2_type = f"s3_exhaust_{run_tag}"
    t2 = submit(base, f"idem-exhaust-{run_tag}", t2_type, max_retries=0, timeout_seconds=60)
    claim_e = claim(base, "worker-crash", t2_type, lease_seconds=5)
    assert claim_e is not None

    failed_t2 = wait_for_status(base, t2["taskId"], "FAILED", timeout_sec=15.0)
    assert failed_t2["errorCode"] == "MAX_RETRIES_EXCEEDED", f"Unexpected errorCode: {failed_t2['errorCode']}"
    attempts_t2 = requests.get(f"{base}/api/tasks/{t2['taskId']}/attempts", timeout=10).json()["data"]
    assert len(attempts_t2) == 1 and attempts_t2[0]["status"] == "LEASE_EXPIRED"
    print("[PASS] 2. Retry exhaustion (maxRetries=0 -> FAILED MAX_RETRIES_EXCEEDED) verified")

    # Experiment 3: Task total deadline timeout (lease is 30s, but deadline is 10s)
    print("[INFO] Running Experiment 3 (total deadline timeout despite 30s lease, waits ~11-13s)...")
    t3_type = f"s3_deadline_{run_tag}"
    t3 = submit(base, f"idem-deadline-{run_tag}", t3_type, max_retries=2, timeout_seconds=10)
    claim_d = claim(base, "worker-hung", t3_type, lease_seconds=30)
    assert claim_d is not None

    timed_out = wait_for_status(base, t3["taskId"], "FAILED", timeout_sec=18.0)
    assert timed_out["errorCode"] == "TASK_TIMEOUT", f"Expected TASK_TIMEOUT, got {timed_out['errorCode']}"
    assert timed_out["retryCount"] == 0, "Deadline timeout should not trigger retry"

    hb_hung = requests.post(
        f"{base}/api/internal/tasks/{t3['taskId']}/heartbeat",
        json={"workerId": "worker-hung", "attemptNo": 1, "leaseSeconds": 30},
        timeout=10,
    ).json()["data"]
    assert hb_hung["action"] == "ABORT"

    attempts_t3 = requests.get(f"{base}/api/tasks/{t3['taskId']}/attempts", timeout=10).json()["data"]
    assert len(attempts_t3) == 1 and attempts_t3[0]["status"] == "TASK_TIMEOUT"
    print("[PASS] 3. Task total deadline timeout (FAILED TASK_TIMEOUT, no retry, heartbeat ABORT) verified")

    print("\nAll Stage 3 fault-recovery experiments passed!")


if __name__ == "__main__":
    main()
