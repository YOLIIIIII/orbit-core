package com.orbitcore.controller;

import com.orbitcore.common.ApiResponse;
import com.orbitcore.model.dto.ClaimTaskRequest;
import com.orbitcore.model.dto.ClaimTaskResponse;
import com.orbitcore.model.dto.FinishTaskRequest;
import com.orbitcore.model.dto.FinishTaskResponse;
import com.orbitcore.model.dto.HeartbeatRequest;
import com.orbitcore.model.dto.HeartbeatResponse;
import com.orbitcore.model.dto.ReportStepRequest;
import com.orbitcore.model.dto.ReportStepResponse;
import com.orbitcore.service.WorkerRuntimeService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 后厨内部接口（面向执行节点 Worker，包括 Mock Worker 和未来的星屿 Python Worker）。
 * 因为这 4 个接口都会修改数据库状态（领单、续租、记账、完结），按 HTTP 语义统一使用 POST。
 */
@RestController
@RequestMapping("/api/internal")
public class WorkerInternalController {

    private final WorkerRuntimeService runtimeService;

    public WorkerInternalController(WorkerRuntimeService runtimeService) {
        this.runtimeService = runtimeService;
    }

    /** 并发领单：抢占一条 PENDING 任务并签发租约 */
    @PostMapping("/workers/claim")
    public ApiResponse<ClaimTaskResponse> claimTask(@Valid @RequestBody ClaimTaskRequest request) {
        return ApiResponse.ok(runtimeService.claimTask(request));
    }

    /** 心跳续租：延长当前租约；若任务被取消或已失权则返回 ABORT */
    @PostMapping("/tasks/{taskId}/heartbeat")
    public ApiResponse<HeartbeatResponse> heartbeat(
            @PathVariable String taskId,
            @Valid @RequestBody HeartbeatRequest request) {
        return ApiResponse.ok(runtimeService.heartbeat(taskId, request));
    }

    /** 上报单步执行流水：去重防重复记账、累加步数与 Token、检查预算上限 */
    @PostMapping("/tasks/{taskId}/steps")
    public ApiResponse<ReportStepResponse> reportStep(
            @PathVariable String taskId,
            @Valid @RequestBody ReportStepRequest request) {
        return ApiResponse.ok(runtimeService.reportStep(taskId, request));
    }

    /** 上报终态（成功 / 失败 / 可重试失败）：严格校验租约并支持重复回调幂等 */
    @PostMapping("/tasks/{taskId}/finish")
    public ApiResponse<FinishTaskResponse> finishTask(
            @PathVariable String taskId,
            @Valid @RequestBody FinishTaskRequest request) {
        return ApiResponse.ok(runtimeService.finishTask(taskId, request));
    }
}
