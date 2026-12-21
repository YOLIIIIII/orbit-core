package com.orbitcore.model.dto;

public class FinishTaskResponse {
    private String taskId;
    private Integer attemptNo;
    private String taskStatus;
    private String attemptStatus;
    private boolean idempotentReplay;

    public FinishTaskResponse() {
    }

    public FinishTaskResponse(String taskId, Integer attemptNo, String taskStatus,
                              String attemptStatus, boolean idempotentReplay) {
        this.taskId = taskId;
        this.attemptNo = attemptNo;
        this.taskStatus = taskStatus;
        this.attemptStatus = attemptStatus;
        this.idempotentReplay = idempotentReplay;
    }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public String getTaskStatus() { return taskStatus; }
    public void setTaskStatus(String taskStatus) { this.taskStatus = taskStatus; }

    public String getAttemptStatus() { return attemptStatus; }
    public void setAttemptStatus(String attemptStatus) { this.attemptStatus = attemptStatus; }

    public boolean isIdempotentReplay() { return idempotentReplay; }
    public void setIdempotentReplay(boolean idempotentReplay) { this.idempotentReplay = idempotentReplay; }
}
