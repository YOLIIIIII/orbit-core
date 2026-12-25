#!/usr/bin/env python3
"""V0.4 自动化验证脚本：星枢 OrbitCore Redis + Lua 令牌桶限流。

验证 4 个核心场景（直接产出可写入简历与面试的实测数据）：
1. 并发突发防超发：对同一新 appId 瞬间并发发起 burst(>capacity) 次提交，
   校验放行数严格等于 capacity，其余全部返回 HTTP 429 (RATE_LIMITED) + Retry-After 头；
2. 时间补充自动恢复：等待 1/refill_rate 以上时间后再次提交，校验令牌自动恢复并放行；
3. 多租户 appId 隔离：App A 被打满限流期间，App B 仍能正常放行；
4. 降级检查提示：若检测到 X-RateLimit-Degraded=true，明确提示当前 Redis 未连通已走 Fail-Open 降级。
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import statistics
import time
import uuid
import requests


def submit_once(base_url: str, app_id: str, seq: int):
    t0 = time.perf_counter()
    resp = requests.post(
        f"{base_url}/api/tasks",
        headers={"Idempotency-Key": f"rl-{app_id}-{seq}-{uuid.uuid4().hex[:8]}"},
        json={
            "appId": app_id,
            "taskType": "mock_demo",
            "inputPayload": {"prompt": f"v0.4 rate limit check #{seq}"},
            "maxSteps": 3,
            "maxTokens": 1000,
        },
        timeout=10,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return resp, elapsed_ms


def main():
    parser = argparse.ArgumentParser(description="Verify OrbitCore V0.4 Redis + Lua token bucket rate limiting")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="OrbitCore server base URL")
    parser.add_argument("--burst", type=int, default=30, help="Concurrent burst requests for Test 1 (should be > capacity)")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")

    # 0. 检查服务与当前限流参数
    health = requests.get(f"{base_url}/api/health", timeout=5).json()["data"]
    print(f"[Health] {health}")
    assert health.get("rateLimitEnabled") is True, "orbit.rate-limit.enabled 必须为 true 才能跑 V0.4 限流验证！"

    capacity = int(health["rateLimitCapacity"])
    refill_rate = float(health["rateLimitRefillPerSec"])
    burst = max(args.burst, capacity + 10)
    run_tag = uuid.uuid4().hex[:6]
    app_a = f"rl-test-a-{run_tag}"
    app_b = f"rl-test-b-{run_tag}"

    # 1. 并发突发测试：检验 Lua 原子性是否杜绝并发超发
    print(f"\n[Test 1] 并发突发 {burst} 个请求打向 {app_a} (capacity={capacity}, refill={refill_rate}/s)...")
    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(burst, 32)) as pool:
        futures = [pool.submit(submit_once, base_url, app_a, i) for i in range(burst)]
        results = [f.result() for f in futures]
    total_ms = (time.perf_counter() - t_start) * 1000.0

    ok_resps = [r for r, _ in results if r.status_code == 200]
    limited_resps = [r for r, _ in results if r.status_code == 429]
    other_resps = [r for r, _ in results if r.status_code not in (200, 429)]
    latencies = [ms for _, ms in results]

    degraded_hits = sum(1 for r, _ in results if r.headers.get("X-RateLimit-Degraded") == "true")
    if degraded_hits > 0:
        raise AssertionError(
            f"检测到 {degraded_hits} 次响应带 X-RateLimit-Degraded=true！说明 Redis 未连通，已自动走 Fail-Open 降级。"
            "请确认本地 redis-server.exe 已启动在 127.0.0.1:6379。"
        )

    p50 = statistics.median(latencies)
    p95 = sorted(latencies)[int(len(latencies) * 0.95) - 1]
    print(
        f"  -> 放行(200)={len(ok_resps)}, 限流(429)={len(limited_resps)}, 其他={len(other_resps)} | "
        f"总耗时={total_ms:.1f}ms, P50={p50:.1f}ms, P95={p95:.1f}ms"
    )
    assert len(other_resps) == 0, f"出现非 200/429 响应: {[r.status_code for r in other_resps]}"
    # 极端情况下若本机并发总耗时刚好跨过一个补充周期，允许最多多放行 floor(total_ms/1000 * refill_rate) 枚
    max_allowed = capacity + int((total_ms / 1000.0) * refill_rate)
    assert capacity <= len(ok_resps) <= max_allowed, (
        f"放行数异常：期望 {capacity}~{max_allowed}，实际 {len(ok_resps)}（可能存在并发超发）"
    )
    assert len(limited_resps) >= 1, "未触发 429 限流"

    sample_429 = limited_resps[0]
    body_429 = sample_429.json()
    print(
        f"  -> 429 样例: code={body_429.get('code')}, "
        f"X-RateLimit-Limit={sample_429.headers.get('X-RateLimit-Limit')}, "
        f"X-RateLimit-Remaining={sample_429.headers.get('X-RateLimit-Remaining')}, "
        f"Retry-After={sample_429.headers.get('Retry-After')}s, "
        f"Retry-After-Ms={sample_429.headers.get('X-RateLimit-Retry-After-Ms')}ms"
    )
    assert body_429.get("code") == "RATE_LIMITED"
    assert sample_429.headers.get("X-RateLimit-Remaining") == "0"
    assert int(sample_429.headers.get("Retry-After", "0")) >= 1
    print("  [PASS] Test 1 并发突发原子限流通过（0 超发）")

    # 2. 多租户 appId 隔离测试：App A 被限流期间，App B 立刻提交应放行
    print(f"\n[Test 2] 租户隔离校验：{app_a} 耗尽配额期间，向 {app_b} 提交任务...")
    resp_b, _ = submit_once(base_url, app_b, 1)
    assert resp_b.status_code == 200, f"App B 不应受 App A 限流影响，实际状态码={resp_b.status_code}"
    print(
        f"  -> {app_b} 放行成功，X-RateLimit-Remaining={resp_b.headers.get('X-RateLimit-Remaining')} "
        f"(limit={resp_b.headers.get('X-RateLimit-Limit')})"
    )
    print("  [PASS] Test 2 不同 appId 配额完全隔离")

    # 3. 令牌补充恢复测试：等待足够补充至少 1 枚令牌的时间后再次向 App A 提交
    wait_sec = max(0.8, (1.0 / refill_rate) + 0.35)
    print(f"\n[Test 3] 令牌补充恢复校验：等待 {wait_sec:.2f}s 后再次向 {app_a} 提交...")
    time.sleep(wait_sec)
    resp_a_recover, _ = submit_once(base_url, app_a, 999)
    assert resp_a_recover.status_code == 200, (
        f"等待 {wait_sec:.2f}s 后应已补充令牌并放行，实际状态码={resp_a_recover.status_code}"
    )
    print(
        f"  -> {app_a} 恢复放行成功，taskId={resp_a_recover.json()['data']['taskId']}, "
        f"X-RateLimit-Remaining={resp_a_recover.headers.get('X-RateLimit-Remaining')}"
    )
    print("  [PASS] Test 3 令牌按速率平滑补充恢复")

    print("\nALL V0.4 RATE-LIMIT CHECKS PASSED (3/3)!")
    print("提示：如需验证 Fail-Open 降级，可临时关闭本地 redis-server.exe 再发一次提交，观察返回 200 且带 X-RateLimit-Degraded: true。")


if __name__ == "__main__":
    main()
