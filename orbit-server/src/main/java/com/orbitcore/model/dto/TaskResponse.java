package com.orbitcore.model.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.orbitcore.common.HashUtils;
import com.orbitcore.model.entity.AgentTask;

import java.time.LocalDateTime;

public class TaskResponse {
    private String taskId;
    private String appId;
    private String taskType;
    private String status;
    private JsonNode inputPayload;
    private JsonNode resultPayload;
    private Integer maxSteps;
    private Integer maxTokens;
    private Integer usedSteps;
    private Integer usedTokens;
    private Integer timeoutSeconds;
    private LocalDateTime taskDeadlineAt;
    private Long totalLatencyMs;
    private String workerId;
    private Integer attemptNo;
    private LocalDateTime leaseExpireAt;
    private Integer retryCount;
    private Integer maxRetries;
    private String errorCode;
    private String errorMessage;
    private Integer version;
    private LocalDateTime startedAt;
    private LocalDateTime finishedAt;
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
    private Boolean idempotentReplay;

    public static TaskResponse fromEntity(AgentTask task, boolean idempotentReplay) {
        TaskResponse r = new TaskResponse();
        r.setTaskId(task.getTaskId());
        r.setAppId(task.getAppId());
        r.setTaskType(task.getTaskType());
        r.setStatus(task.getStatus());
        r.setInputPayload(HashUtils.parseJson(task.getInputPayload()));
        r.setResultPayload(HashUtils.parseJson(task.getResultPayload()));
        r.setMaxSteps(task.getMaxSteps());
        r.setMaxTokens(task.getMaxTokens());
        r.setUsedSteps(task.getUsedSteps());
        r.setUsedTokens(task.getUsedTokens());
        r.setTimeoutSeconds(task.getTimeoutSeconds());
        r.setTaskDeadlineAt(task.getTaskDeadlineAt());
        r.setTotalLatencyMs(task.getTotalLatencyMs());
        r.setWorkerId(task.getWorkerId());
        r.setAttemptNo(task.getAttemptNo());
        r.setLeaseExpireAt(task.getLeaseExpireAt());
        r.setRetryCount(task.getRetryCount());
        r.setMaxRetries(task.getMaxRetries());
        r.setErrorCode(task.getErrorCode());
        r.setErrorMessage(task.getErrorMessage());
        r.setVersion(task.getVersion());
        r.setStartedAt(task.getStartedAt());
        r.setFinishedAt(task.getFinishedAt());
        r.setCreatedAt(task.getCreatedAt());
        r.setUpdatedAt(task.getUpdatedAt());
        r.setIdempotentReplay(idempotentReplay);
        return r;
    }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public String getAppId() { return appId; }
    public void setAppId(String appId) { this.appId = appId; }

    public String getTaskType() { return taskType; }
    public void setTaskType(String taskType) { this.taskType = taskType; }

    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }

    public JsonNode getInputPayload() { return inputPayload; }
    public void setInputPayload(JsonNode inputPayload) { this.inputPayload = inputPayload; }

    public JsonNode getResultPayload() { return resultPayload; }
    public void setResultPayload(JsonNode resultPayload) { this.resultPayload = resultPayload; }

    public Integer getMaxSteps() { return maxSteps; }
    public void setMaxSteps(Integer maxSteps) { this.maxSteps = maxSteps; }

    public Integer getMaxTokens() { return maxTokens; }
    public void setMaxTokens(Integer maxTokens) { this.maxTokens = maxTokens; }

    public Integer getUsedSteps() { return usedSteps; }
    public void setUsedSteps(Integer usedSteps) { this.usedSteps = usedSteps; }

    public Integer getUsedTokens() { return usedTokens; }
    public void setUsedTokens(Integer usedTokens) { this.usedTokens = usedTokens; }

    public Integer getTimeoutSeconds() { return timeoutSeconds; }
    public void setTimeoutSeconds(Integer timeoutSeconds) { this.timeoutSeconds = timeoutSeconds; }

    public LocalDateTime getTaskDeadlineAt() { return taskDeadlineAt; }
    public void setTaskDeadlineAt(LocalDateTime taskDeadlineAt) { this.taskDeadlineAt = taskDeadlineAt; }

    public Long getTotalLatencyMs() { return totalLatencyMs; }
    public void setTotalLatencyMs(Long totalLatencyMs) { this.totalLatencyMs = totalLatencyMs; }

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public LocalDateTime getLeaseExpireAt() { return leaseExpireAt; }
    public void setLeaseExpireAt(LocalDateTime leaseExpireAt) { this.leaseExpireAt = leaseExpireAt; }

    public Integer getRetryCount() { return retryCount; }
    public void setRetryCount(Integer retryCount) { this.retryCount = retryCount; }

    public Integer getMaxRetries() { return maxRetries; }
    public void setMaxRetries(Integer maxRetries) { this.maxRetries = maxRetries; }

    public String getErrorCode() { return errorCode; }
    public void setErrorCode(String errorCode) { this.errorCode = errorCode; }

    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) { this.errorMessage = errorMessage; }

    public Integer getVersion() { return version; }
    public void setVersion(Integer version) { this.version = version; }

    public LocalDateTime getStartedAt() { return startedAt; }
    public void setStartedAt(LocalDateTime startedAt) { this.startedAt = startedAt; }

    public LocalDateTime getFinishedAt() { return finishedAt; }
    public void setFinishedAt(LocalDateTime finishedAt) { this.finishedAt = finishedAt; }

    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }

    public LocalDateTime getUpdatedAt() { return updatedAt; }
    public void setUpdatedAt(LocalDateTime updatedAt) { this.updatedAt = updatedAt; }

    public Boolean getIdempotentReplay() { return idempotentReplay; }
    public void setIdempotentReplay(Boolean idempotentReplay) { this.idempotentReplay = idempotentReplay; }
}
