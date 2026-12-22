package com.orbitcore.model.dto;

import com.orbitcore.model.entity.AgentTaskAttempt;

import java.time.LocalDateTime;

public class AttemptResponse {
    private String taskId;
    private Integer attemptNo;
    private String workerId;
    private String status;
    private LocalDateTime leaseExpireAt;
    private LocalDateTime startedAt;
    private LocalDateTime finishedAt;
    private String endReason;
    private String finishOutcome;
    private String errorCode;
    private String errorMessage;

    public static AttemptResponse fromEntity(AgentTaskAttempt a) {
        AttemptResponse r = new AttemptResponse();
        r.setTaskId(a.getTaskId());
        r.setAttemptNo(a.getAttemptNo());
        r.setWorkerId(a.getWorkerId());
        r.setStatus(a.getStatus());
        r.setLeaseExpireAt(a.getLeaseExpireAt());
        r.setStartedAt(a.getStartedAt());
        r.setFinishedAt(a.getFinishedAt());
        r.setEndReason(a.getEndReason());
        r.setFinishOutcome(a.getFinishOutcome());
        r.setErrorCode(a.getErrorCode());
        r.setErrorMessage(a.getErrorMessage());
        return r;
    }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }

    public LocalDateTime getLeaseExpireAt() { return leaseExpireAt; }
    public void setLeaseExpireAt(LocalDateTime leaseExpireAt) { this.leaseExpireAt = leaseExpireAt; }

    public LocalDateTime getStartedAt() { return startedAt; }
    public void setStartedAt(LocalDateTime startedAt) { this.startedAt = startedAt; }

    public LocalDateTime getFinishedAt() { return finishedAt; }
    public void setFinishedAt(LocalDateTime finishedAt) { this.finishedAt = finishedAt; }

    public String getEndReason() { return endReason; }
    public void setEndReason(String endReason) { this.endReason = endReason; }

    public String getFinishOutcome() { return finishOutcome; }
    public void setFinishOutcome(String finishOutcome) { this.finishOutcome = finishOutcome; }

    public String getErrorCode() { return errorCode; }
    public void setErrorCode(String errorCode) { this.errorCode = errorCode; }

    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) { this.errorMessage = errorMessage; }
}
