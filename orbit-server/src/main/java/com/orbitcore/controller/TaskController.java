package com.orbitcore.controller;

import com.orbitcore.common.ApiResponse;
import com.orbitcore.model.dto.AttemptResponse;
import com.orbitcore.model.dto.StepResponse;
import com.orbitcore.model.dto.SubmitTaskRequest;
import com.orbitcore.model.dto.TaskResponse;
import com.orbitcore.ratelimit.RateLimitDecision;
import com.orbitcore.ratelimit.RateLimitExceededException;
import com.orbitcore.ratelimit.RedisTokenBucketRateLimiter;
import com.orbitcore.service.TaskService;
import jakarta.validation.Valid;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * 前厅接口（面向业务方与可视化控制台前端）。
 * 负责：提交任务（含按 appId 令牌桶限流）、查询任务列表/详情、查询执行轮次与步骤流水、取消任务。
 */
@RestController
@RequestMapping("/api/tasks")
public class TaskController {

    private final TaskService taskService;
    private final RedisTokenBucketRateLimiter rateLimiter;

    public TaskController(TaskService taskService, RedisTokenBucketRateLimiter rateLimiter) {
        this.taskService = taskService;
        this.rateLimiter = rateLimiter;
    }

    /** 提交新任务（先经过按 appId 维度的 Redis + Lua 令牌桶限流，再携带 Idempotency-Key 做幂等入库） */
    @PostMapping
    public ResponseEntity<ApiResponse<TaskResponse>> submitTask(
            @RequestHeader("Idempotency-Key") String idempotencyKey,
            @Valid @RequestBody SubmitTaskRequest request) {
        RateLimitDecision decision = rateLimiter.tryAcquire(request.getAppId());
        if (!decision.allowed()) {
            throw new RateLimitExceededException(request.getAppId(), decision);
        }

        TaskResponse task = taskService.submitTask(idempotencyKey, request);

        HttpHeaders headers = new HttpHeaders();
        headers.set("X-RateLimit-Limit", String.valueOf(decision.limit()));
        if (decision.remaining() >= 0) {
            headers.set("X-RateLimit-Remaining", String.valueOf(decision.remaining()));
        }
        if (decision.degraded()) {
            headers.set("X-RateLimit-Degraded", "true");
        }
        return ResponseEntity.ok().headers(headers).body(ApiResponse.ok(task));
    }

    /** 查询单个任务的最新状态、消耗统计和最终结果 */
    @GetMapping("/{taskId}")
    public ApiResponse<TaskResponse> getTask(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.getTask(taskId));
    }

    /** 按业务方和状态分页查询任务列表 */
    @GetMapping
    public ApiResponse<List<TaskResponse>> listTasks(
            @RequestParam(required = false) String appId,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(taskService.listTasks(appId, status, page, size));
    }

    /** 查询该任务历史所有执行轮次（每次被 Worker 领取都会留一条 Attempt 记录） */
    @GetMapping("/{taskId}/attempts")
    public ApiResponse<List<AttemptResponse>> listTaskAttempts(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.listTaskAttempts(taskId));
    }

    /** 查询任务的步骤级执行轨迹（可按 attemptNo 过滤某一轮） */
    @GetMapping("/{taskId}/steps")
    public ApiResponse<List<StepResponse>> listTaskSteps(
            @PathVariable String taskId,
            @RequestParam(required = false) Integer attemptNo) {
        return ApiResponse.ok(taskService.listTaskSteps(taskId, attemptNo));
    }

    /** 协作式取消任务（仅 PENDING/RUNNING 可取消，终态不可逆） */
    @PostMapping("/{taskId}/cancel")
    public ApiResponse<TaskResponse> cancelTask(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.cancelTask(taskId));
    }
}
