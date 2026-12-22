package com.orbitcore.service;

import com.orbitcore.common.BizException;
import com.orbitcore.common.HashUtils;
import com.orbitcore.mapper.AgentTaskAttemptMapper;
import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.mapper.AgentTaskStepMapper;
import com.orbitcore.model.dto.AttemptResponse;
import com.orbitcore.model.dto.StepResponse;
import com.orbitcore.model.dto.SubmitTaskRequest;
import com.orbitcore.model.dto.TaskResponse;
import com.orbitcore.model.entity.AgentTask;
import com.orbitcore.model.enums.TaskStatus;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;

@Service
public class TaskService {

    private static final Pattern IDEMPOTENCY_KEY_PATTERN = Pattern.compile("^[!-~]{1,128}$");

    private final AgentTaskMapper taskMapper;
    private final AgentTaskAttemptMapper attemptMapper;
    private final AgentTaskStepMapper stepMapper;

    public TaskService(AgentTaskMapper taskMapper,
                       AgentTaskAttemptMapper attemptMapper,
                       AgentTaskStepMapper stepMapper) {
        this.taskMapper = taskMapper;
        this.attemptMapper = attemptMapper;
        this.stepMapper = stepMapper;
    }

    public TaskResponse submitTask(String rawIdempotencyKey, SubmitTaskRequest request) {
        String idempotencyKey = validateIdempotencyKey(rawIdempotencyKey);
        String requestHash = computeRequestHash(request);

        AgentTask task = new AgentTask();
        task.setTaskId("tsk_" + UUID.randomUUID().toString().replace("-", ""));
        task.setAppId(request.getAppId().trim());
        task.setIdempotencyKey(idempotencyKey);
        task.setRequestHash(requestHash);
        task.setTaskType(request.getTaskType().trim());
        task.setInputPayload(HashUtils.toJsonString(request.getInputPayload()));
        task.setMaxSteps(request.getMaxSteps());
        task.setMaxTokens(request.getMaxTokens());
        task.setMaxRetries(request.getMaxRetries());
        task.setTimeoutSeconds(request.getTimeoutSeconds());

        try {
            taskMapper.insertTask(task);
            AgentTask created = taskMapper.selectByTaskId(task.getTaskId());
            return TaskResponse.fromEntity(created, false);
        } catch (DuplicateKeyException ex) {
            AgentTask existing = taskMapper.selectByAppAndIdempotencyKey(task.getAppId(), idempotencyKey);
            if (existing == null) {
                throw new BizException(HttpStatus.INTERNAL_SERVER_ERROR, "IDEMPOTENCY_LOOKUP_FAILED",
                        "Duplicate key encountered but existing task was not found");
            }
            if (!requestHash.equals(existing.getRequestHash())) {
                throw new BizException(HttpStatus.CONFLICT, "IDEMPOTENCY_CONFLICT",
                        "Idempotency-Key already used with different request payload");
            }
            return TaskResponse.fromEntity(existing, true);
        }
    }

    public TaskResponse getTask(String taskId) {
        AgentTask task = taskMapper.selectByTaskId(taskId);
        if (task == null) {
            throw new BizException(HttpStatus.NOT_FOUND, "TASK_NOT_FOUND", "Task not found: " + taskId);
        }
        return TaskResponse.fromEntity(task, false);
    }

    public List<TaskResponse> listTasks(String appId, String status, int page, int size) {
        int safePage = Math.max(page, 1);
        int safeSize = Math.min(Math.max(size, 1), 100);
        int offset = (safePage - 1) * safeSize;
        return taskMapper.listTasks(appId, status, offset, safeSize)
                .stream()
                .map(t -> TaskResponse.fromEntity(t, false))
                .toList();
    }

    public List<AttemptResponse> listTaskAttempts(String taskId) {
        AgentTask task = taskMapper.selectByTaskId(taskId);
        if (task == null) {
            throw new BizException(HttpStatus.NOT_FOUND, "TASK_NOT_FOUND", "Task not found: " + taskId);
        }
        return attemptMapper.listAttemptsByTaskId(taskId)
                .stream()
                .map(AttemptResponse::fromEntity)
                .toList();
    }

    public List<StepResponse> listTaskSteps(String taskId, Integer attemptNo) {
        AgentTask task = taskMapper.selectByTaskId(taskId);
        if (task == null) {
            throw new BizException(HttpStatus.NOT_FOUND, "TASK_NOT_FOUND", "Task not found: " + taskId);
        }
        return stepMapper.listSteps(taskId, attemptNo)
                .stream()
                .map(StepResponse::fromEntity)
                .toList();
    }

    @Transactional
    public TaskResponse cancelTask(String taskId) {
        AgentTask task = taskMapper.selectByTaskIdForUpdate(taskId);
        if (task == null) {
            throw new BizException(HttpStatus.NOT_FOUND, "TASK_NOT_FOUND", "Task not found: " + taskId);
        }
        if (TaskStatus.CANCELLED.name().equals(task.getStatus())) {
            return TaskResponse.fromEntity(task, true);
        }
        if (TaskStatus.SUCCEEDED.name().equals(task.getStatus())
                || TaskStatus.FAILED.name().equals(task.getStatus())) {
            throw new BizException(HttpStatus.CONFLICT, "TASK_ALREADY_TERMINAL",
                    "Cannot cancel task in terminal status: " + task.getStatus());
        }

        int updated = taskMapper.cancelTask(taskId);
        if (updated != 1) {
            AgentTask latest = taskMapper.selectByTaskId(taskId);
            if (latest != null && TaskStatus.CANCELLED.name().equals(latest.getStatus())) {
                return TaskResponse.fromEntity(latest, true);
            }
            throw new BizException(HttpStatus.CONFLICT, "CANCEL_CONFLICT",
                    "Task status changed concurrently and could not be cancelled");
        }

        if (task.getAttemptNo() != null && task.getAttemptNo() > 0) {
            attemptMapper.cancelRunningAttempt(taskId, task.getAttemptNo());
        }
        AgentTask cancelled = taskMapper.selectByTaskId(taskId);
        return TaskResponse.fromEntity(cancelled, false);
    }

    private String validateIdempotencyKey(String rawKey) {
        if (rawKey == null || rawKey.isBlank()) {
            throw new BizException(HttpStatus.BAD_REQUEST, "INVALID_IDEMPOTENCY_KEY",
                    "Idempotency-Key header must not be blank");
        }
        String trimmed = rawKey.trim();
        if (!IDEMPOTENCY_KEY_PATTERN.matcher(trimmed).matches()) {
            throw new BizException(HttpStatus.BAD_REQUEST, "INVALID_IDEMPOTENCY_KEY",
                    "Idempotency-Key must be 1..128 visible ASCII characters");
        }
        return trimmed;
    }

    private String computeRequestHash(SubmitTaskRequest req) {
        Map<String, Object> canonical = new LinkedHashMap<>();
        canonical.put("appId", req.getAppId().trim());
        canonical.put("taskType", req.getTaskType().trim());
        canonical.put("inputPayload", req.getInputPayload());
        canonical.put("maxSteps", req.getMaxSteps());
        canonical.put("maxTokens", req.getMaxTokens());
        canonical.put("maxRetries", req.getMaxRetries());
        canonical.put("timeoutSeconds", req.getTimeoutSeconds());
        return HashUtils.sha256Canonical(canonical);
    }
}
