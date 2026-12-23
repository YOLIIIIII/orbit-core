#!/usr/bin/env python3
"""星枢 OrbitCore V0.1 并发领单压测脚本（配合 JDK 17 G1GC 日志使用）。

压测目标：
1. 验证高并发抢单场景下 FOR UPDATE SKIP LOCKED 的零重复领单、零遗漏正确性。
2. 采集 claim（领单）与 finish（完成）接口的真实吞吐量（TPS）与 P50/P95/P99 延迟分布。
3. 在 -Xms256m -Xmx256m -XX:+UseG1GC -Xlog:gc* 配置下制造持续对象分配，便于观察真实 GC 日志。

运行示例（在仓库根目录）：
    python scripts/bench_concurrent_claim.py --tasks 300 --workers 30
    python scripts/bench_concurrent_claim.py --tasks 600 --workers 50
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import math
import threading
import time
import uuid
import requests


def percentile(sorted_values: list[float], p: float) -> float:
    """计算百分位延迟（输入必须已按升序排列）。"""
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_values[int(k)]
    return sorted_values[f] * (c - k) + sorted_values[c] * (k - f)


def format_latency_stats(name: str, latencies_ms: list[float]) -> str:
    """格式化打印接口的均值、P50/P95/P99 与最大延迟。"""
    if not latencies_ms:
        return f"{name}: 无样本"
    s = sorted(latencies_ms)
    avg = sum(s) / len(s)
    return (
        f"{name:<8} | count={len(s):<4} | "
        f"avg={avg:6.2f}ms | P50={percentile(s, 50):6.2f}ms | "
        f"P95={percentile(s, 95):6.2f}ms | P99={percentile(s, 99):6.2f}ms | "
        f"max={s[-1]:6.2f}ms"
    )


def submit_batch(base_url: str, task_type: str, total_tasks: int, run_tag: str) -> tuple[set[str], float]:
    """并发预置一批 PENDING 任务，使用独立 task_type 以避免干扰历史数据并命中 idx_claim。"""
    created_ids: set[str] = set()
    lock = threading.Lock()
    local_tls = threading.local()

    def get_session() -> requests.Session:
        # 每个线程复用自己的 Keep-Alive 连接，避免 Windows 本地压测耗尽临时端口
        if not hasattr(local_tls, "session"):
            local_tls.session = requests.Session()
        return local_tls.session

    def submit_one(idx: int) -> None:
        session = get_session()
        payload = {
            "appId": "orbit-bench",
            "taskType": task_type,
            "inputPayload": {"benchTag": run_tag, "index": idx},
            "maxSteps": 5,
            "maxTokens": 10000,
            "maxRetries": 1,
            "timeoutSeconds": 180,
        }
        resp = session.post(
            f"{base_url}/api/tasks",
            headers={"Idempotency-Key": f"bench-{run_tag}-{idx}"},
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        task_id = resp.json()["data"]["taskId"]
        with lock:
            created_ids.add(task_id)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(16, max(4, total_tasks))) as pool:
        list(pool.map(submit_one, range(total_tasks)))
    elapsed = time.perf_counter() - t0
    return created_ids, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description="OrbitCore 并发领单压测工具")
    parser.add_argument("--server-url", default="http://localhost:8080", help="orbit-server 地址")
    parser.add_argument("--tasks", type=int, default=300, help="预置任务总数（默认 300）")
    parser.add_argument("--workers", type=int, default=30, help="并发 Worker 线程数（默认 30）")
    args = parser.parse_args()

    base = args.server_url.rstrip("/")
    run_tag = uuid.uuid4().hex[:8]
    task_type = f"bench_claim_{run_tag}"

    # 0. 健康检查
    health = requests.get(f"{base}/api/health", timeout=5)
    assert health.status_code == 200, f"服务健康检查失败: {health.status_code} {health.text}"
    print(f"[INFO] Server OK | run_tag={run_tag} | tasks={args.tasks} | workers={args.workers}")

    # 1. 预置 PENDING 任务
    print(f"[STEP 1] 正在预置 {args.tasks} 条 PENDING 任务 (task_type={task_type})...")
    created_ids, submit_elapsed = submit_batch(base, task_type, args.tasks, run_tag)
    assert len(created_ids) == args.tasks, f"预置任务数不符: {len(created_ids)} vs {args.tasks}"
    print(
        f"[DONE 1] 预置完成: {len(created_ids)} 条, 耗时 {submit_elapsed:.2f}s "
        f"(Submit TPS={len(created_ids) / submit_elapsed:.1f})"
    )

    # 2. 并发领单 + 完成压测（使用 Barrier 让所有 Worker 同时起跑，制造最大锁竞争）
    barrier = threading.Barrier(args.workers)
    stats_lock = threading.Lock()
    claimed_records: list[tuple[str, str]] = []  # (task_id, worker_id)
    claim_latencies_ms: list[float] = []
    finish_latencies_ms: list[float] = []
    empty_claims = 0
    errors: list[str] = []

    def worker_loop(worker_idx: int) -> None:
        nonlocal empty_claims
        worker_id = f"bench-worker-{run_tag}-{worker_idx:02d}"
        session = requests.Session()
        local_claim_ms: list[float] = []
        local_finish_ms: list[float] = []
        local_records: list[tuple[str, str]] = []
        local_empty = 0
        local_errors: list[str] = []

        # 等待所有 Worker 线程就绪后同时发起首轮抢单
        barrier.wait()

        consecutive_empty = 0
        while consecutive_empty < 2:
            t_claim = time.perf_counter()
            try:
                resp = session.post(
                    f"{base}/api/internal/workers/claim",
                    json={
                        "workerId": worker_id,
                        "supportedTaskTypes": [task_type],
                        "leaseSeconds": 30,
                    },
                    timeout=15,
                )
                claim_ms = (time.perf_counter() - t_claim) * 1000.0
                if resp.status_code != 200:
                    local_errors.append(f"claim HTTP {resp.status_code}: {resp.text[:120]}")
                    break
                data = resp.json().get("data")
            except Exception as exc:
                local_errors.append(f"claim 异常: {exc}")
                break

            if data is None:
                local_empty += 1
                consecutive_empty += 1
                continue

            consecutive_empty = 0
            local_claim_ms.append(claim_ms)
            task_id = data["taskId"]
            attempt_no = data["attemptNo"]
            local_records.append((task_id, worker_id))

            # 立刻完成任务，模拟真实完整短周期，压测写入与状态更新链路
            t_fin = time.perf_counter()
            try:
                fin_resp = session.post(
                    f"{base}/api/internal/tasks/{task_id}/finish",
                    json={
                        "workerId": worker_id,
                        "attemptNo": attempt_no,
                        "outcome": "SUCCEEDED",
                        "resultPayload": {"handledBy": worker_id},
                    },
                    timeout=15,
                )
                fin_ms = (time.perf_counter() - t_fin) * 1000.0
                if fin_resp.status_code != 200:
                    local_errors.append(f"finish HTTP {fin_resp.status_code}: {fin_resp.text[:120]}")
                    break
                local_finish_ms.append(fin_ms)
            except Exception as exc:
                local_errors.append(f"finish 异常: {exc}")
                break

        session.close()
        with stats_lock:
            claimed_records.extend(local_records)
            claim_latencies_ms.extend(local_claim_ms)
            finish_latencies_ms.extend(local_finish_ms)
            empty_claims += local_empty
            errors.extend(local_errors)

    print(f"[STEP 2] 启动 {args.workers} 个并发 Worker 同时抢单 + 完成...")
    bench_t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(worker_loop, i) for i in range(args.workers)]
        for f in futures:
            f.result()
    bench_elapsed = time.perf_counter() - bench_t0

    # 3. 正确性核验与性能报告
    claimed_task_ids = [tid for tid, _ in claimed_records]
    unique_claimed = set(claimed_task_ids)
    duplicate_count = len(claimed_task_ids) - len(unique_claimed)
    missing_count = len(created_ids - unique_claimed)
    per_worker_counts = Counter(wid for _, wid in claimed_records)
    worker_loads = list(per_worker_counts.values())

    print("\n================ 并发领单压测报告 ================")
    print(f"配置规模      : tasks={args.tasks}, workers={args.workers}")
    print(f"总耗时        : {bench_elapsed:.2f}s")
    print(f"成功领单/完成 : {len(claimed_task_ids)} / {len(finish_latencies_ms)} (空轮询 {empty_claims} 次, 异常 {len(errors)} 次)")
    print(f"防重核验      : 重复领单={duplicate_count}, 遗漏任务={missing_count}")
    print(f"端到端吞吐    : {len(finish_latencies_ms) / bench_elapsed:.1f} tasks/s (约 {(len(claim_latencies_ms) + len(finish_latencies_ms)) / bench_elapsed:.1f} req/s)")
    print(format_latency_stats("Claim", claim_latencies_ms))
    print(format_latency_stats("Finish", finish_latencies_ms))
    if worker_loads:
        print(
            f"Worker 均衡度 : 参与={len(worker_loads)}/{args.workers} | "
            f"min={min(worker_loads)} | avg={sum(worker_loads)/len(worker_loads):.1f} | max={max(worker_loads)}"
        )
    if errors:
        print(f"前 5 条异常   : {errors[:5]}")
    print("==================================================")

    assert not errors, f"压测期间出现 {len(errors)} 个错误"
    assert duplicate_count == 0, f"发现重复领单: {duplicate_count}"
    assert missing_count == 0, f"发现遗漏任务: {missing_count}"
    print("[PASS] 高并发领单零重复、零遗漏核验通过！")


if __name__ == "__main__":
    main()