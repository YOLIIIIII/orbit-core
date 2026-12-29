#!/usr/bin/env python3
"""星枢 OrbitCore 实验 1：5 万行数据下领单索引退化（IN + filesort vs 单类型 = 命中 idx_claim）对照压测。

前置条件：
1. 已执行 scripts/seed_50k_bench.sql 写入 50,000 行测试数据（含 20,000 条 PENDING）；
2. 本地 orbit-server 已启动在 http://127.0.0.1:8080。

对比指标：
- Baseline（优化前）：Worker 传多类型 ["bench_multi_a", "bench_multi_b"]，触发 IN 退化与 Using filesort；
- Optimized（优化后）：Worker 传单类型 ["bench_multi_a"]，精准命中联合索引 idx_claim (status, task_type, id) 零排序；
- 输出：吞吐量 (claims/s)、P50 / P95 / P99 延迟 (ms)、提升百分比，以及 0 重复领单校验。
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import statistics
import time
import uuid
import requests


def percentile(sorted_vals, pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(len(sorted_vals) * pct) - 1))
    return sorted_vals[idx]


def run_claim_round(base_url: str, label: str, task_types: list[str], workers: int, ops: int):
    run_id = uuid.uuid4().hex[:6]

    def worker_claim(seq: int):
        worker_id = f"bench-ab-{run_id}-w{seq % workers}"
        t0 = time.perf_counter()
        resp = requests.post(
            f"{base_url}/api/internal/workers/claim",
            json={
                "workerId": worker_id,
                "supportedTaskTypes": task_types,
                "leaseSeconds": 300,
            },
            timeout=15,
        )
        ms = (time.perf_counter() - t0) * 1000.0
        resp.raise_for_status()
        data = resp.json().get("data")
        task_id = data["taskId"] if data else None
        return task_id, ms

    # 预热 5 次，消除首次连接池/JIT 冷启动抖动
    for i in range(5):
        worker_claim(i)

    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker_claim, i) for i in range(ops)]
        results = [f.result() for f in futures]
    total_sec = time.perf_counter() - t_start

    task_ids = [tid for tid, _ in results if tid]
    latencies = sorted(ms for _, ms in results)
    dup_count = len(task_ids) - len(set(task_ids))
    qps = len(task_ids) / total_sec if total_sec > 0 else 0.0

    stats = {
        "label": label,
        "claimed": len(task_ids),
        "duplicates": dup_count,
        "total_sec": total_sec,
        "qps": qps,
        "p50": statistics.median(latencies) if latencies else 0.0,
        "p95": percentile(latencies, 0.95),
        "p99": percentile(latencies, 0.99),
    }
    print(
        f"[{label}]\n"
        f"  领取成功={stats['claimed']}/{ops}, 重复数={stats['duplicates']}, 总耗时={stats['total_sec']:.2f}s\n"
        f"  吞吐量={stats['qps']:.1f} claims/s | P50={stats['p50']:.1f}ms | P95={stats['p95']:.1f}ms | P99={stats['p99']:.1f}ms"
    )
    assert dup_count == 0, f"{label} 发现重复领单: {dup_count}"
    assert len(task_ids) == ops, f"{label} 待领任务不足（请先执行 seed_50k_bench.sql）"
    return stats


def main():
    parser = argparse.ArgumentParser(description="OrbitCore 50k-row IN vs = index degradation A/B benchmark")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--workers", type=int, default=20, help="Concurrent worker threads")
    parser.add_argument("--ops", type=int, default=400, help="Claim operations per round")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    health = requests.get(f"{base_url}/api/health", timeout=5).json()["data"]
    print(f"[Health] {health}\n")

    print(f"=== 50k 历史数据领单索引对照压测 (workers={args.workers}, ops={args.ops}/轮) ===\n")
    baseline = run_claim_round(
        base_url,
        "Baseline: 多类型 IN (退化 filesort)",
        ["bench_multi_a", "bench_multi_b"],
        args.workers,
        args.ops,
    )
    print()
    optimized = run_claim_round(
        base_url,
        "Optimized: 单类型 = (命中 idx_claim 零排序)",
        ["bench_multi_a"],
        args.workers,
        args.ops,
    )

    qps_gain = ((optimized["qps"] - baseline["qps"]) / baseline["qps"] * 100.0) if baseline["qps"] > 0 else 0.0
    p95_drop = ((baseline["p95"] - optimized["p95"]) / baseline["p95"] * 100.0) if baseline["p95"] > 0 else 0.0
    p99_drop = ((baseline["p99"] - optimized["p99"]) / baseline["p99"] * 100.0) if baseline["p99"] > 0 else 0.0

    print("\n=== 对照结论（可直接用于简历与面试） ===")
    print(f"吞吐量变化: {baseline['qps']:.1f} -> {optimized['qps']:.1f} claims/s ({qps_gain:+.1f}%)")
    print(f"P95 延迟变化: {baseline['p95']:.1f}ms -> {optimized['p95']:.1f}ms (下降 {p95_drop:.1f}%)")
    print(f"P99 延迟变化: {baseline['p99']:.1f}ms -> {optimized['p99']:.1f}ms (下降 {p99_drop:.1f}%)")


if __name__ == "__main__":
    main()
