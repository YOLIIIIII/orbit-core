package com.orbitcore.ratelimit;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

import java.util.Collections;
import java.util.List;

/**
 * 基于 Redis + Lua 脚本的分布式令牌桶限流器（按 appId 隔离）。
 *
 * <p>关键设计：
 * <ul>
 *   <li>启动时加载 classpath:lua/token_bucket.lua，Spring Data Redis 会缓存脚本 SHA1 并优先使用 EVALSHA 执行；</li>
 *   <li>单次 Lua 执行内原子完成“读取 -> 按 Redis 服务端时钟补充 -> 扣减 -> 刷新动态 TTL”，消除并发超发；</li>
 *   <li>支持 Fail-Open / Fail-Closed 降级策略：Redis 故障或超时时默认放行，避免限流组件拖垮控制面。</li>
 * </ul>
 */
@Component
public class RedisTokenBucketRateLimiter {

    private static final Logger log = LoggerFactory.getLogger(RedisTokenBucketRateLimiter.class);

    private final StringRedisTemplate stringRedisTemplate;
    private final RateLimitProperties properties;

    @SuppressWarnings("rawtypes")
    private final DefaultRedisScript<List> tokenBucketScript;

    public RedisTokenBucketRateLimiter(StringRedisTemplate stringRedisTemplate,
                                       RateLimitProperties properties) {
        this.stringRedisTemplate = stringRedisTemplate;
        this.properties = properties;
        this.tokenBucketScript = new DefaultRedisScript<>();
        this.tokenBucketScript.setLocation(new ClassPathResource("lua/token_bucket.lua"));
        this.tokenBucketScript.setResultType(List.class);
    }

    /**
     * 尝试为指定 appId 扣减 1 枚提交令牌。
     *
     * @param appId 业务方标识
     * @return 限流判定结果（含是否放行、剩余配额、建议重试等待时间与降级标记）
     */
    public RateLimitDecision tryAcquire(String appId) {
        long capacity = Math.max(1, properties.getCapacity());
        if (!properties.isEnabled()) {
            return new RateLimitDecision(true, capacity, capacity, 0L, false);
        }

        String normalizedAppId = (appId == null || appId.isBlank()) ? "default" : appId.trim();
        String key = properties.getKeyPrefix() + normalizedAppId;
        double refillRate = Math.max(0.0, properties.getRefillTokensPerSecond());

        try {
            List<?> result = stringRedisTemplate.execute(
                    tokenBucketScript,
                    Collections.singletonList(key),
                    String.valueOf(capacity),
                    String.valueOf(refillRate),
                    "1"
            );

            if (result == null || result.size() < 3) {
                log.warn("RateLimit Lua script returned unexpected result for appId={}: {}", normalizedAppId, result);
                return fallbackDecision(capacity);
            }

            boolean allowed = toLong(result.get(0)) == 1L;
            long remaining = Math.max(0L, toLong(result.get(1)));
            long retryAfterMs = Math.max(0L, toLong(result.get(2)));
            return new RateLimitDecision(allowed, capacity, remaining, retryAfterMs, false);
        } catch (Exception ex) {
            // Redis 断连、认证失败或执行超时时，按 fail-open 配置决定降级放行或拒绝
            log.warn("Redis rate limit failed for appId={}, failOpen={}, reason={}",
                    normalizedAppId, properties.isFailOpen(), ex.getMessage());
            return fallbackDecision(capacity);
        }
    }

    private RateLimitDecision fallbackDecision(long capacity) {
        if (properties.isFailOpen()) {
            return new RateLimitDecision(true, capacity, -1L, 0L, true);
        }
        return new RateLimitDecision(false, capacity, 0L, 1000L, true);
    }

    private long toLong(Object val) {
        if (val instanceof Number number) {
            return number.longValue();
        }
        if (val != null) {
            return Long.parseLong(val.toString());
        }
        return 0L;
    }
}
