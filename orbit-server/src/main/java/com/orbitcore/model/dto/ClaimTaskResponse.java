package com.orbitcore.model.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.orbitcore.common.HashUtils;
import com.orbitcore.model.entity.AgentTask;

import java.time.LocalDateTime;

public class ClaimTaskResponse {
    private String taskId;
    private String appId;
    private String taskType;
    private JsonNode inputPayload;
    private Integer attemptNo;
    private String workerId;
    private LocalDateTime leaseExpireAt;
    private LocalDateTime taskDeadlineAt;
    private Integer maxSteps;
    private Integer maxTokens;
    private Integer usedSteps;
    private Integer usedTokens;

    public static ClaimTaskResponse fromEntity(AgentTask task) {
        ClaimTaskResponse r = new ClaimTaskResponse();
        r.setTaskId(task.getTaskId());
        r.setAppId(task.getAppId());
        r.setTaskType(task.getTaskType());
        r.setInputPayload(HashUtils.parseJson(task.getInputPayload()));
        r.setAttemptNo(task.getAttemptNo());
        r.setWorkerId(task.getWorkerId());
        r.setLeaseExpireAt(task.getLeaseExpireAt());
        r.setTaskDeadlineAt(task.getTaskDeadlineAt());
        r.setMaxSteps(task.getMaxSteps());
        r.setMaxTokens(task.getMaxTokens());
        r.setUsedSteps(task.getUsedSteps());
        r.setUsedTokens(task.getUsedTokens());
        return r;
    }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public String getAppId() { return appId; }
    public void setAppId(String appId) { this.appId = appId; }

    public String getTaskType() { return taskType; }
    public void setTaskType(String taskType) { this.taskType = taskType; }

    public JsonNode getInputPayload() { return inputPayload; }
    public void setInputPayload(JsonNode inputPayload) { this.inputPayload = inputPayload; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public LocalDateTime getLeaseExpireAt() { return leaseExpireAt; }
    public void setLeaseExpireAt(LocalDateTime leaseExpireAt) { this.leaseExpireAt = leaseExpireAt; }

    public LocalDateTime getTaskDeadlineAt() { return taskDeadlineAt; }
    public void setTaskDeadlineAt(LocalDateTime taskDeadlineAt) { this.taskDeadlineAt = taskDeadlineAt; }

    public Integer getMaxSteps() { return maxSteps; }
    public void setMaxSteps(Integer maxSteps) { this.maxSteps = maxSteps; }

    public Integer getMaxTokens() { return maxTokens; }
    public void setMaxTokens(Integer maxTokens) { this.maxTokens = maxTokens; }

    public Integer getUsedSteps() { return usedSteps; }
    public void setUsedSteps(Integer usedSteps) { this.usedSteps = usedSteps; }

    public Integer getUsedTokens() { return usedTokens; }
    public void setUsedTokens(Integer usedTokens) { this.usedTokens = usedTokens; }
}
