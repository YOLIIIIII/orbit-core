#!/usr/bin/env python3
"""星枢 OrbitCore 实验 2：双实例（8080 + 8081）并发抢占、双 Sweeper 回收与跨实例分布式限流验证。

前置条件：
1. 本地 MySQL 8 与 Redis 8 已启动；
2. 同时启动两个 orbit-server 实例（8080 与 8081），共用同一 MySQL 和 Redis。

验证 3 个多实例核心场景：
1. 双实例并发领单：20 个任务由打向 8080 和 8081 的 Worker 并发抢占，验证 0 重复、0 遗漏；
2. 双实例 LeaseSweeper 并发回收与防脑裂：6 个短租约(5s)任务模拟 Worker 宕机失联，
   两个实例的 LeaseSweeper 同时巡检回收，验证 version 乐观锁保证每个任务严格只回收 1 次(retryCount=1)，
   随后由另一实例的新 Worker 接管完成，旧 Worker 迟到回调被拦截返回 409；
3. 跨实例共享 Redis 分布式限流：对同一新 appId 交替打向 8080 与 8081 并发突发 30 次提交，
   验证两实例合计精准只放行 capacity(10) 条、限流 20 条（证明分布式全局一致性）。
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
import requests


def check_health(url: str):
    resp = requests.get(f"{url}/api/health", timeout=5)
    resp.raise_for_status()
    return resp.json()["data"]


def submit_task(url: str, app_id: str, task_type: str, idem_key: str, max_retries: int = 1):
    return requests.post(
        f"{url}/api/tasks",
        headers={"Idempotency-Key": idem_key},
        json={
            "appId": app_id,
            "taskType": task_type,
            "inputPayload": {"prompt": f"dual instance test {idem_key}"},
            "maxSteps": 3,
            "maxTokens": 1000,
            "maxRetries": max_retries,
            "timeoutSeconds": 120,
        },
        timeout=10,
    )


def claim_task(url: str, worker_id: str, task_type: str, lease_seconds: int = 30):
    resp = requests.post(
        f"{url}/api/internal/workers/claim",
        json={
            "workerId": worker_id,
            "supportedTaskTypes": [task_type],
            "leaseSeconds": lease_seconds,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("data")


def finish_task(url: str, task_id: str, worker_id: str, attempt_no: int):
    return requests.post(
        f"{url}/api/internal/tasks/{task_id}/finish",
        json={
            "workerId": worker_id,
            "attemptNo": attempt_no,
            "outcome": "SUCCEEDED",
            "resultPayload": {"answer": f"done by {worker_id}"},
        },
        timeout=10,
    )


def get_task(url: str, task_id: str):
    resp = requests.get(f"{url}/api/tasks/{task_id}", timeout=10)
    resp.raise_for_status()
    return resp.json()["data"]


def main():
    parser = argparse.ArgumentParser(description="Verify OrbitCore dual-instance (8080 + 8081) reliability")
    parser.add_argument("--url-a", default="http://127.0.0.1:8080")
    parser.add_argument("--url-b", default="http://127.0.0.1:8081")
    args = parser.parse_args()

    url_a = args.url_a.rstrip("/")
    url_b = args.url_b.rstrip("/")

    ha = check_health(url_a)
    hb = check_health(url_b)
    print(f"[Instance A {url_a}] {ha}")
    print(f"[Instance B {url_b}] {hb}")

    run_tag = uuid.uuid4().hex[:6]

    # ---------- Test 1: 双实例并发领单 ----------
    print("\n[Test 1] 双实例并发领单校验（20 任务分散提交，Worker 并发打向 8080 & 8081）...")
    t1_type = f"dual_claim_{run_tag}"
    created_ids = []
    for i in range(20):
        # 用不同 appId 避免触发默认 10 次突发限流
        target = url_a if i % 2 == 0 else url_b
        r = submit_task(target, f"dual-inst-t1-{run_tag}-{i // 5}", t1_type, f"t1-{run_tag}-{i}")
        assert r.status_code == 200, f"提交失败: {r.status_code} {r.text}"
        created_ids.append(r.json()["data"]["taskId"])

    def grab(idx: int):
        target = url_a if idx % 2 == 0 else url_b
        return claim_task(target, f"dual-inst-w{idx}-{run_tag}", t1_type, lease_seconds=60)

    with ThreadPoolExecutor(max_workers=20) as pool:
        claimed = [f.result() for f in [pool.submit(grab, i) for i in range(24)]]

    claimed_ids = [c["taskId"] for c in claimed if c]
    assert len(claimed_ids) == 20, f"期望领走 20 条，实际 {len(claimed_ids)}"
    assert set(claimed_ids) == set(created_ids), "双实例并发领单存在重复或遗漏！"
    print("  [PASS] 20/20 任务跨双实例精准无重复领单（0 重复 / 0 遗漏）")

    # ---------- Test 2: 双实例 LeaseSweeper 并发回收与防脑裂 ----------
    print("\n[Test 2] 双实例 LeaseSweeper 并发回收校验（6 个 5s 短租约失联任务）...")
    t2_type = f"dual_sweep_{run_tag}"
    t2_app = f"dual-inst-t2-{run_tag}"
    stale_leases = []
    for i in range(6):
        r = submit_task(url_a if i % 2 == 0 else url_b, t2_app, t2_type, f"t2-{run_tag}-{i}", max_retries=1)
        assert r.status_code == 200, f"提交失败: {r.status_code} {r.text}"
        # 由实例 A 领走 5s 短租约（满足 @Min(5) 校验）后模拟 Worker 宕机失联
        c = claim_task(url_a, f"dual-inst-dead-{run_tag}-{i}", t2_type, lease_seconds=5)
        assert c is not None
        stale_leases.append(c)

    print("  -> 6 个任务已以 5s 短租约领出并模拟失联，等待 8.5s 让 8080/8081 双 Sweeper 并发巡检...")
    time.sleep(8.5)

    for c in stale_leases:
        t = get_task(url_b, c["taskId"])
        assert t["status"] == "PENDING", f"任务 {c['taskId']} 期望回收为 PENDING，实际 {t['status']}"
        assert t["retryCount"] == 1, f"双 Sweeper 竞争导致 retryCount 异常: {t['retryCount']}（期望严格为 1）"

    # 由实例 B 接管并完成，同时验证旧 Worker 迟到 finish 被拦截 409
    for i, c in enumerate(stale_leases):
        reclaimed = claim_task(url_b, f"dual-inst-rescue-{run_tag}-{i}", t2_type, lease_seconds=30)
        assert reclaimed is not None and reclaimed["attemptNo"] == 2
        stale_resp = finish_task(url_a, c["taskId"], c["workerId"], c["attemptNo"])
        assert stale_resp.status_code == 409, f"旧 Worker 迟到回调应返回 409，实际 {stale_resp.status_code}"
        ok_resp = finish_task(url_b, reclaimed["taskId"], reclaimed["workerId"], reclaimed["attemptNo"])
        assert ok_resp.status_code == 200, f"新 Worker 完成回调失败: {ok_resp.status_code}"

    print("  [PASS] 双实例并发巡检 6/6 严格单次回收（retryCount=1），实例 B 接管成功且旧 Worker 回调全部 409 拦截")

    # ---------- Test 3: 跨实例共享 Redis 分布式限流 ----------
    print("\n[Test 3] 跨实例共享 Redis 分布式限流校验（30 并发交替打向 8080 & 8081）...")
    assert ha.get("rateLimitEnabled") is True and hb.get("rateLimitEnabled") is True, "两实例均需开启 rateLimitEnabled"
    capacity = int(ha["rateLimitCapacity"])
    t3_app = f"dual-inst-rl-{run_tag}"

    def submit_alternating(idx: int):
        target = url_a if idx % 2 == 0 else url_b
        return submit_task(target, t3_app, "mock_demo", f"t3-{run_tag}-{idx}")

    with ThreadPoolExecutor(max_workers=30) as pool:
        resps = [f.result() for f in [pool.submit(submit_alternating, i) for i in range(30)]]

    ok_cnt = sum(1 for r in resps if r.status_code == 200)
    rl_cnt = sum(1 for r in resps if r.status_code == 429)
    print(f"  -> 跨 8080/8081 合计放行(200)={ok_cnt}, 限流(429)={rl_cnt} (单桶上限 capacity={capacity})")
    assert ok_cnt == capacity and rl_cnt == 30 - capacity, (
        f"跨实例限流数异常：期望 {capacity} 放行 / {30 - capacity} 限流，实际 {ok_cnt} / {rl_cnt}"
    )
    print("  [PASS] 跨两个 JVM 实例共享 Redis 令牌桶全局精准限流（0 超发）")

    print("\nALL DUAL-INSTANCE CHECKS PASSED (3/3)!")


if __name__ == "__main__":
    main()