package com.orbitcore.model.dto;

import java.time.LocalDateTime;

public class HeartbeatResponse {
    private String taskId;
    private Integer attemptNo;
    private String action;
    private String taskStatus;
    private LocalDateTime leaseExpireAt;
    private Integer version;
    private String reason;

    public HeartbeatResponse() {
    }

    public HeartbeatResponse(String taskId, Integer attemptNo, String action, String taskStatus,
                             LocalDateTime leaseExpireAt, Integer version, String reason) {
        this.taskId = taskId;
        this.attemptNo = attemptNo;
        this.action = action;
        this.taskStatus = taskStatus;
        this.leaseExpireAt = leaseExpireAt;
        this.version = version;
        this.reason = reason;
    }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public String getAction() { return action; }
    public void setAction(String action) { this.action = action; }

    public String getTaskStatus() { return taskStatus; }
    public void setTaskStatus(String taskStatus) { this.taskStatus = taskStatus; }

    public LocalDateTime getLeaseExpireAt() { return leaseExpireAt; }
    public void setLeaseExpireAt(LocalDateTime leaseExpireAt) { this.leaseExpireAt = leaseExpireAt; }

    public Integer getVersion() { return version; }
    public void setVersion(Integer version) { this.version = version; }

    public String getReason() { return reason; }
    public void setReason(String reason) { this.reason = reason; }
}
