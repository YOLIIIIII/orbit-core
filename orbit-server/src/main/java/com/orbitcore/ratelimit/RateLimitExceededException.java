package com.orbitcore.ratelimit;

/**
 * 任务提交触发 appId 级限流时抛出的异常，由 GlobalExceptionHandler 统一转换为 HTTP 429 响应。
 */
public class RateLimitExceededException extends RuntimeException {

    private final String appId;
    private final RateLimitDecision decision;

    public RateLimitExceededException(String appId, RateLimitDecision decision) {
        super(String.format(
                "Rate limit exceeded for appId '%s' (limit=%d). Retry after %d ms.",
                appId, decision.limit(), decision.retryAfterMs()));
        this.appId = appId;
        this.decision = decision;
    }

    public String getAppId() {
        return appId;
    }

    public RateLimitDecision getDecision() {
        return decision;
    }
}
