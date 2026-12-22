package com.orbitcore.model.dto;

import java.time.LocalDateTime;

public class ReportStepResponse {
    private String taskId;
    private String stepId;
    private Integer attemptNo;
    private Integer stepIndex;
    private boolean accepted;
    private boolean idempotentReplay;
    private String action;
    private Integer usedSteps;
    private Integer maxSteps;
    private Integer usedTokens;
    private Integer maxTokens;
    private LocalDateTime leaseExpireAt;
    private String reason;

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public String getStepId() { return stepId; }
    public void setStepId(String stepId) { this.stepId = stepId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public Integer getStepIndex() { return stepIndex; }
    public void setStepIndex(Integer stepIndex) { this.stepIndex = stepIndex; }

    public boolean isAccepted() { return accepted; }
    public void setAccepted(boolean accepted) { this.accepted = accepted; }

    public boolean isIdempotentReplay() { return idempotentReplay; }
    public void setIdempotentReplay(boolean idempotentReplay) { this.idempotentReplay = idempotentReplay; }

    public String getAction() { return action; }
    public void setAction(String action) { this.action = action; }

    public Integer getUsedSteps() { return usedSteps; }
    public void setUsedSteps(Integer usedSteps) { this.usedSteps = usedSteps; }

    public Integer getMaxSteps() { return maxSteps; }
    public void setMaxSteps(Integer maxSteps) { this.maxSteps = maxSteps; }

    public Integer getUsedTokens() { return usedTokens; }
    public void setUsedTokens(Integer usedTokens) { this.usedTokens = usedTokens; }

    public Integer getMaxTokens() { return maxTokens; }
    public void setMaxTokens(Integer maxTokens) { this.maxTokens = maxTokens; }

    public LocalDateTime getLeaseExpireAt() { return leaseExpireAt; }
    public void setLeaseExpireAt(LocalDateTime leaseExpireAt) { this.leaseExpireAt = leaseExpireAt; }

    public String getReason() { return reason; }
    public void setReason(String reason) { this.reason = reason; }
}
