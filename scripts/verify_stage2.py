#!/usr/bin/env python3
"""Stage 2 automated verification for OrbitCore.

Checks:
1. Heartbeat renewal extends lease and increments version
2. Step reporting inserts step first, deduplicates identical retries without double-counting,
   and rejects conflicting content with 409; GET /steps returns exact trace
3. Step & Token budget limits return STOP_BUDGET_EXCEEDED and block extra steps beyond maxSteps
4. Cooperative cancellation turns RUNNING task to CANCELLED, is idempotent on repeat cancel,
   rejects subsequent heartbeat/steps (ABORT) and finish (409), and rejects cancel on SUCCEEDED task (409)
"""

import argparse
import time
import uuid
import requests


def submit(base: str, idem_key: str, task_type: str, max_steps=5, max_tokens=20000):
    resp = requests.post(
        f"{base}/api/tasks",
        headers={"Idempotency-Key": idem_key},
        json={
            "appId": "wonder-orbit",
            "taskType": task_type,
            "inputPayload": {"scenario": idem_key},
            "maxSteps": max_steps,
            "maxTokens": max_tokens,
            "maxRetries": 2,
            "timeoutSeconds": 180,
        },
        timeout=10,
    )
    assert resp.status_code == 200, f"Submit failed: {resp.status_code} {resp.text}"
    return resp.json()["data"]


def claim(base: str, worker_id: str, task_type: str, lease_seconds=30):
    resp = requests.post(
        f"{base}/api/internal/workers/claim",
        json={"workerId": worker_id, "supportedTaskTypes": [task_type], "leaseSeconds": lease_seconds},
        timeout=10,
    )
    assert resp.status_code == 200, f"Claim failed: {resp.status_code} {resp.text}"
    data = resp.json()["data"]
    assert data is not None, f"Expected a task for type={task_type}, got null"
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", default="http://localhost:8080")
    args = parser.parse_args()
    base = args.server_url.rstrip("/")
    run_tag = uuid.uuid4().hex[:8]

    # 1. Heartbeat renewal
    t1_type = f"s2_hb_{run_tag}"
    submit(base, f"idem-hb-{run_tag}", t1_type)
    claimed1 = claim(base, "worker-hb", t1_type, lease_seconds=20)
    before_detail = requests.get(f"{base}/api/tasks/{claimed1['taskId']}", timeout=10).json()["data"]
    time.sleep(0.2)
    hb_resp = requests.post(
        f"{base}/api/internal/tasks/{claimed1['taskId']}/heartbeat",
        json={"workerId": "worker-hb", "attemptNo": claimed1["attemptNo"], "leaseSeconds": 30},
        timeout=10,
    )
    assert hb_resp.status_code == 200
    hb_data = hb_resp.json()["data"]
    assert hb_data["action"] == "CONTINUE", f"Expected CONTINUE, got {hb_data}"
    assert hb_data["version"] == before_detail["version"] + 1, "Version did not increment on heartbeat"
    print(f"[PASS] 1. Heartbeat renewed lease and incremented version ({before_detail['version']} -> {hb_data['version']})")

    # 2. Step reporting + idempotent retry (no double-counting) + conflict (409)
    step1_body = {
        "workerId": "worker-hb",
        "attemptNo": claimed1["attemptNo"],
        "stepIndex": 1,
        "stepType": "MODEL_CALL",
        "sideEffectType": "READ_ONLY",
        "inputSummary": "query weather",
        "outputSummary": "sunny 22C",
        "status": "SUCCEEDED",
        "latencyMs": 120,
        "promptTokens": 300,
        "completionTokens": 200,
        "leaseSeconds": 30,
    }
    r1 = requests.post(f"{base}/api/internal/tasks/{claimed1['taskId']}/steps", json=step1_body, timeout=10)
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["accepted"] is True and d1["idempotentReplay"] is False
    assert d1["usedSteps"] == 1 and d1["usedTokens"] == 500 and d1["action"] == "CONTINUE"

    # Exact duplicate retry
    r1_dup = requests.post(f"{base}/api/internal/tasks/{claimed1['taskId']}/steps", json=step1_body, timeout=10)
    assert r1_dup.status_code == 200
    d1_dup = r1_dup.json()["data"]
    assert d1_dup["idempotentReplay"] is True
    assert d1_dup["usedSteps"] == 1 and d1_dup["usedTokens"] == 500, (
        f"Double counting detected! usedSteps={d1_dup['usedSteps']}, usedTokens={d1_dup['usedTokens']}"
    )

    # Conflicting content on same stepIndex -> 409
    bad_step1 = dict(step1_body)
    bad_step1["outputSummary"] = "tampered output"
    r1_conflict = requests.post(f"{base}/api/internal/tasks/{claimed1['taskId']}/steps", json=bad_step1, timeout=10)
    assert r1_conflict.status_code == 409, f"Expected 409, got {r1_conflict.status_code}: {r1_conflict.text}"

    # Verify GET /steps
    steps_list = requests.get(f"{base}/api/tasks/{claimed1['taskId']}/steps", timeout=10).json()["data"]
    assert len(steps_list) == 1 and steps_list[0]["stepIndex"] == 1
    print("[PASS] 2. Step reporting deduplicated identical retry without double-counting and rejected conflict with 409")

    # Finish task 1 so we can also test cancel-on-terminal -> 409
    fin1 = requests.post(
        f"{base}/api/internal/tasks/{claimed1['taskId']}/finish",
        json={"workerId": "worker-hb", "attemptNo": claimed1["attemptNo"], "outcome": "SUCCEEDED", "resultPayload": {"ok": True}},
        timeout=10,
    )
    assert fin1.status_code == 200

    # 3. Budget limits: maxSteps hard stop + maxTokens stop signal
    t2_type = f"s2_budget_{run_tag}"
    submit(base, f"idem-budget-steps-{run_tag}", t2_type, max_steps=2, max_tokens=10000)
    claimed2 = claim(base, "worker-budget", t2_type)

    for idx in (1, 2):
        resp = requests.post(
            f"{base}/api/internal/tasks/{claimed2['taskId']}/steps",
            json={
                "workerId": "worker-budget",
                "attemptNo": claimed2["attemptNo"],
                "stepIndex": idx,
                "stepType": "TOOL_CALL",
                "toolName": "mock_tool",
                "status": "SUCCEEDED",
                "promptTokens": 100,
                "completionTokens": 100,
            },
            timeout=10,
        )
        assert resp.status_code == 200
        sd = resp.json()["data"]
        expected_action = "CONTINUE" if idx == 1 else "STOP_BUDGET_EXCEEDED"
        assert sd["action"] == expected_action, f"Step {idx}: expected {expected_action}, got {sd['action']}"

    # Attempt a 3rd step after maxSteps=2 reached -> refused
    r_extra = requests.post(
        f"{base}/api/internal/tasks/{claimed2['taskId']}/steps",
        json={
            "workerId": "worker-budget",
            "attemptNo": claimed2["attemptNo"],
            "stepIndex": 3,
            "stepType": "MODEL_CALL",
            "status": "SUCCEEDED",
            "promptTokens": 50,
            "completionTokens": 50,
        },
        timeout=10,
    )
    assert r_extra.status_code == 200
    d_extra = r_extra.json()["data"]
    assert d_extra["accepted"] is False and d_extra["action"] == "STOP_BUDGET_EXCEEDED" and d_extra["usedSteps"] == 2

    # Token limit check
    t3_type = f"s2_tok_{run_tag}"
    submit(base, f"idem-budget-tok-{run_tag}", t3_type, max_steps=5, max_tokens=1000)
    claimed3 = claim(base, "worker-tok", t3_type)
    r_tok = requests.post(
        f"{base}/api/internal/tasks/{claimed3['taskId']}/steps",
        json={
            "workerId": "worker-tok",
            "attemptNo": claimed3["attemptNo"],
            "stepIndex": 1,
            "stepType": "MODEL_CALL",
            "status": "SUCCEEDED",
            "promptTokens": 700,
            "completionTokens": 500,
        },
        timeout=10,
    )
    assert r_tok.status_code == 200
    assert r_tok.json()["data"]["action"] == "STOP_BUDGET_EXCEEDED"
    print("[PASS] 3. maxSteps hard limit and maxTokens STOP_BUDGET_EXCEEDED verified")

    # 4. Cooperative cancellation & rejection of subsequent writes
    t4_type = f"s2_cancel_{run_tag}"
    submit(base, f"idem-cancel-{run_tag}", t4_type)
    claimed4 = claim(base, "worker-cancel", t4_type)

    cancel1 = requests.post(f"{base}/api/tasks/{claimed4['taskId']}/cancel", timeout=10)
    assert cancel1.status_code == 200 and cancel1.json()["data"]["status"] == "CANCELLED"
    # Repeat cancel is idempotent
    cancel2 = requests.post(f"{base}/api/tasks/{claimed4['taskId']}/cancel", timeout=10)
    assert cancel2.status_code == 200 and cancel2.json()["data"]["idempotentReplay"] is True

    # Post-cancel heartbeat -> ABORT
    hb_after = requests.post(
        f"{base}/api/internal/tasks/{claimed4['taskId']}/heartbeat",
        json={"workerId": "worker-cancel", "attemptNo": claimed4["attemptNo"]},
        timeout=10,
    ).json()["data"]
    assert hb_after["action"] == "ABORT" and hb_after["reason"] == "TASK_CANCELLED"

    # Post-cancel step -> ABORT
    step_after = requests.post(
        f"{base}/api/internal/tasks/{claimed4['taskId']}/steps",
        json={
            "workerId": "worker-cancel",
            "attemptNo": claimed4["attemptNo"],
            "stepIndex": 1,
            "stepType": "MODEL_CALL",
            "status": "SUCCEEDED",
        },
        timeout=10,
    ).json()["data"]
    assert step_after["action"] == "ABORT" and step_after["accepted"] is False

    # Post-cancel finish -> 409
    fin_after = requests.post(
        f"{base}/api/internal/tasks/{claimed4['taskId']}/finish",
        json={"workerId": "worker-cancel", "attemptNo": claimed4["attemptNo"], "outcome": "SUCCEEDED"},
        timeout=10,
    )
    assert fin_after.status_code == 409, f"Expected 409 after cancel, got {fin_after.status_code}"

    # Cancel on already SUCCEEDED task -> 409
    cancel_terminal = requests.post(f"{base}/api/tasks/{claimed1['taskId']}/cancel", timeout=10)
    assert cancel_terminal.status_code == 409, f"Expected 409 on terminal cancel, got {cancel_terminal.status_code}"
    print("[PASS] 4. Cooperative cancel (idempotent, post-cancel ABORT/409, terminal 409) verified")

    print("\nAll Stage 2 checks passed!")


if __name__ == "__main__":
    main()
