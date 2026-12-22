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

@RestController
@RequestMapping("/api/internal")
public class WorkerInternalController {

    private final WorkerRuntimeService runtimeService;

    public WorkerInternalController(WorkerRuntimeService runtimeService) {
        this.runtimeService = runtimeService;
    }

    @PostMapping("/workers/claim")
    public ApiResponse<ClaimTaskResponse> claimTask(@Valid @RequestBody ClaimTaskRequest request) {
        return ApiResponse.ok(runtimeService.claimTask(request));
    }

    @PostMapping("/tasks/{taskId}/heartbeat")
    public ApiResponse<HeartbeatResponse> heartbeat(
            @PathVariable String taskId,
            @Valid @RequestBody HeartbeatRequest request) {
        return ApiResponse.ok(runtimeService.heartbeat(taskId, request));
    }

    @PostMapping("/tasks/{taskId}/steps")
    public ApiResponse<ReportStepResponse> reportStep(
            @PathVariable String taskId,
            @Valid @RequestBody ReportStepRequest request) {
        return ApiResponse.ok(runtimeService.reportStep(taskId, request));
    }

    @PostMapping("/tasks/{taskId}/finish")
    public ApiResponse<FinishTaskResponse> finishTask(
            @PathVariable String taskId,
            @Valid @RequestBody FinishTaskRequest request) {
        return ApiResponse.ok(runtimeService.finishTask(taskId, request));
    }
}
