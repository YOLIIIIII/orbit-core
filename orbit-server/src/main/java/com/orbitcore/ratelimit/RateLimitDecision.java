package com.orbitcore.ratelimit;

/**
 * 单次限流判定结果。
 *
 * @param allowed      是否放行
 * @param limit        桶容量上限（写入 X-RateLimit-Limit）
 * @param remaining    本次扣减后剩余令牌数（降级放行时为 -1）
 * @param retryAfterMs 被限流时建议等待的毫秒数（放行时为 0）
 * @param degraded     是否因 Redis 不可用触发了降级策略
 */
public record RateLimitDecision(
        boolean allowed,
        long limit,
        long remaining,
        long retryAfterMs,
        boolean degraded
) {
}
