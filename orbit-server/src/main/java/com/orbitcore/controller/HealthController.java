package com.orbitcore.controller;

import com.orbitcore.common.ApiResponse;
import com.orbitcore.ratelimit.RateLimitProperties;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class HealthController {

    private final RateLimitProperties rateLimitProperties;

    public HealthController(RateLimitProperties rateLimitProperties) {
        this.rateLimitProperties = rateLimitProperties;
    }

    @GetMapping("/health")
    public ApiResponse<Map<String, Object>> health() {
        Map<String, Object> info = new LinkedHashMap<>();
        info.put("service", "orbit-server");
        info.put("status", "UP");
        info.put("rateLimitEnabled", rateLimitProperties.isEnabled());
        info.put("rateLimitCapacity", rateLimitProperties.getCapacity());
        info.put("rateLimitRefillPerSec", rateLimitProperties.getRefillTokensPerSecond());
        return ApiResponse.ok(info);
    }
}
