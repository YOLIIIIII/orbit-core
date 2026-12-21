#!/usr/bin/env python3
"""Stage 1 automated verification for OrbitCore.

Checks:
1. Same Idempotency-Key + same payload (concurrent) -> single task returned
2. Same Idempotency-Key + different payload -> 409 Conflict
3. Multiple concurrent workers claiming pending tasks -> each task claimed once
4. End-to-end submit -> claim -> mock work -> finish -> query result
5. Finish idempotent replay (same payload -> 200) & conflict (different payload -> 409)
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
import requests


def submit(base_url: str, idem_key: str, payload: dict):
    return requests.post(
        f"{base_url}/api/tasks",
        headers={"Idempotency-Key": idem_key},
        json=payload,
        timeout=10,
    )


def claim(base_url: str, worker_id: str, task_type: str):
    resp = requests.post(
        f"{base_url}/api/internal/workers/claim",
        json={"workerId": worker_id, "supportedTaskTypes": [task_type], "leaseSeconds": 30},
        timeout=10,
    )
    resp.raise_for_status()
    return worker_id, resp.json().get("data")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", default="http://localhost:8080")
    args = parser.parse_args()
    base = args.server_url.rstrip("/")
    run_tag = uuid.uuid4().hex[:8]
    task_type = f"stage1_test_{run_tag}"

    # 0. Health check
    health = requests.get(f"{base}/api/health", timeout=5)
    assert health.status_code == 200, f"Health check failed: {health.text}"
    print("[PASS] 0. Server health check OK")

    # 1. Concurrent idempotent submit (same key, same payload)
    idem_key = f"idem-{run_tag}-same"
    base_payload = {
        "appId": "wonder-orbit",
        "taskType": task_type,
        "inputPayload": {"topic": "orbit-core", "depth": 1},
        "maxSteps": 5,
        "maxTokens": 10000,
        "maxRetries": 2,
        "timeoutSeconds": 120,
    }
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(submit, base, idem_key, base_payload) for _ in range(8)]
        responses = [f.result() for f in futures]

    task_ids = set()
    for r in responses:
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
        task_ids.add(r.json()["data"]["taskId"])
    assert len(task_ids) == 1, f"Expected 1 unique taskId, got {task_ids}"
    first_task_id = next(iter(task_ids))
    print(f"[PASS] 1. Concurrent idempotent submit returned single taskId={first_task_id}")

    # 2. Same key, different payload -> 409 Conflict
    diff_payload = dict(base_payload)
    diff_payload["inputPayload"] = {"topic": "different-topic", "depth": 2}
    conflict_resp = submit(base, idem_key, diff_payload)
    assert conflict_resp.status_code == 409, f"Expected 409, got {conflict_resp.status_code}: {conflict_resp.text}"
    print("[PASS] 2. Same Idempotency-Key with different payload returned 409 Conflict")

    # 3. Concurrent claim across multiple workers
    created_ids = {first_task_id}
    for i in range(2):
        p = dict(base_payload)
        p["inputPayload"] = {"topic": f"batch-{i}", "index": i}
        r = submit(base, f"idem-{run_tag}-batch-{i}", p)
        assert r.status_code == 200
        created_ids.add(r.json()["data"]["taskId"])

    with ThreadPoolExecutor(max_workers=6) as pool:
        claim_futures = [pool.submit(claim, base, f"worker-{i}", task_type) for i in range(6)]
        claim_results = [f.result() for f in claim_futures]

    claimed_pairs = [(wid, data) for wid, data in claim_results if data is not None]
    claimed_ids = [data["taskId"] for _, data in claimed_pairs]
    assert len(claimed_ids) == 3, f"Expected 3 claimed tasks, got {len(claimed_ids)}: {claimed_ids}"
    assert set(claimed_ids) == created_ids, f"Claimed set mismatch: {claimed_ids} vs {created_ids}"
    print(f"[PASS] 3. 6 concurrent workers claimed 3 tasks with zero duplication: {claimed_ids}")

    # 4. Complete claimed tasks and query results
    sample_wid, sample_task = claimed_pairs[0]
    for wid, data in claimed_pairs:
        time.sleep(0.05)
        finish_body = {
            "workerId": wid,
            "attemptNo": data["attemptNo"],
            "outcome": "SUCCEEDED",
            "resultPayload": {"handledBy": wid, "taskId": data["taskId"]},
        }
        fin = requests.post(f"{base}/api/internal/tasks/{data['taskId']}/finish", json=finish_body, timeout=10)
        assert fin.status_code == 200, f"Finish failed: {fin.status_code} {fin.text}"

        detail = requests.get(f"{base}/api/tasks/{data['taskId']}", timeout=10)
        assert detail.status_code == 200
        d = detail.json()["data"]
        assert d["status"] == "SUCCEEDED", f"Expected SUCCEEDED, got {d['status']}"
        assert d["resultPayload"]["handledBy"] == wid
    print("[PASS] 4. All claimed tasks completed and verified via GET /api/tasks/{taskId}")

    # 5. Finish retry idempotency & conflict check
    same_finish = {
        "workerId": sample_wid,
        "attemptNo": sample_task["attemptNo"],
        "outcome": "SUCCEEDED",
        "resultPayload": {"handledBy": sample_wid, "taskId": sample_task["taskId"]},
    }
    replay_resp = requests.post(
        f"{base}/api/internal/tasks/{sample_task['taskId']}/finish", json=same_finish, timeout=10
    )
    assert replay_resp.status_code == 200 and replay_resp.json()["data"]["idempotentReplay"] is True, (
        f"Expected idempotent replay 200, got {replay_resp.status_code}: {replay_resp.text}"
    )

    diff_finish = {
        "workerId": sample_wid,
        "attemptNo": sample_task["attemptNo"],
        "outcome": "SUCCEEDED",
        "resultPayload": {"handledBy": sample_wid, "tampered": True},
    }
    diff_resp = requests.post(
        f"{base}/api/internal/tasks/{sample_task['taskId']}/finish", json=diff_finish, timeout=10
    )
    assert diff_resp.status_code == 409, f"Expected 409 on different finish payload, got {diff_resp.status_code}"
    print("[PASS] 5. Finish retry idempotency (200) and payload conflict (409) verified")

    print("\nAll Stage 1 checks passed!")


if __name__ == "__main__":
    main()
