package com.orbitcore.controller;

import com.orbitcore.common.ApiResponse;
import com.orbitcore.model.dto.AttemptResponse;
import com.orbitcore.model.dto.StepResponse;
import com.orbitcore.model.dto.SubmitTaskRequest;
import com.orbitcore.model.dto.TaskResponse;
import com.orbitcore.service.TaskService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/tasks")
public class TaskController {

    private final TaskService taskService;

    public TaskController(TaskService taskService) {
        this.taskService = taskService;
    }

    @PostMapping
    public ApiResponse<TaskResponse> submitTask(
            @RequestHeader("Idempotency-Key") String idempotencyKey,
            @Valid @RequestBody SubmitTaskRequest request) {
        return ApiResponse.ok(taskService.submitTask(idempotencyKey, request));
    }

    @GetMapping("/{taskId}")
    public ApiResponse<TaskResponse> getTask(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.getTask(taskId));
    }

    @GetMapping
    public ApiResponse<List<TaskResponse>> listTasks(
            @RequestParam(required = false) String appId,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(taskService.listTasks(appId, status, page, size));
    }

    @GetMapping("/{taskId}/attempts")
    public ApiResponse<List<AttemptResponse>> listTaskAttempts(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.listTaskAttempts(taskId));
    }

    @GetMapping("/{taskId}/steps")
    public ApiResponse<List<StepResponse>> listTaskSteps(
            @PathVariable String taskId,
            @RequestParam(required = false) Integer attemptNo) {
        return ApiResponse.ok(taskService.listTaskSteps(taskId, attemptNo));
    }

    @PostMapping("/{taskId}/cancel")
    public ApiResponse<TaskResponse> cancelTask(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.cancelTask(taskId));
    }
}
