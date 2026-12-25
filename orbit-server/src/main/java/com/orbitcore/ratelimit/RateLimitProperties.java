package com.orbitcore.ratelimit;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * 任务提交入口限流配置（对应 application.yml 中的 orbit.rate-limit）。
 */
@Component
@ConfigurationProperties(prefix = "orbit.rate-limit")
public class RateLimitProperties {

    /** 是否开启限流 */
    private boolean enabled = true;

    /** Redis Key 前缀，最终 Key 为 {keyPrefix}{appId} */
    private String keyPrefix = "orbit:rl:submit:";

    /** 令牌桶容量（单 appId 允许的瞬时突发量） */
    private int capacity = 10;

    /** 每秒稳定补充的令牌数（支持小数） */
    private double refillTokensPerSecond = 2.0;

    /** Redis 故障或超时时是否降级放行（true=Fail-Open，false=Fail-Closed） */
    private boolean failOpen = true;

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public String getKeyPrefix() {
        return keyPrefix;
    }

    public void setKeyPrefix(String keyPrefix) {
        this.keyPrefix = keyPrefix;
    }

    public int getCapacity() {
        return capacity;
    }

    public void setCapacity(int capacity) {
        this.capacity = capacity;
    }

    public double getRefillTokensPerSecond() {
        return refillTokensPerSecond;
    }

    public void setRefillTokensPerSecond(double refillTokensPerSecond) {
        this.refillTokensPerSecond = refillTokensPerSecond;
    }

    public boolean isFailOpen() {
        return failOpen;
    }

    public void setFailOpen(boolean failOpen) {
        this.failOpen = failOpen;
    }
}
