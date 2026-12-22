package com.orbitcore.model.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public class HeartbeatRequest {

    @NotBlank(message = "workerId must not be blank")
    @Size(max = 64, message = "workerId length must be <= 64")
    private String workerId;

    @NotNull(message = "attemptNo must not be null")
    @Min(value = 1, message = "attemptNo must be >= 1")
    private Integer attemptNo;

    @Min(value = 5, message = "leaseSeconds must be >= 5")
    @Max(value = 300, message = "leaseSeconds must be <= 300")
    private Integer leaseSeconds = 30;

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public Integer getLeaseSeconds() { return leaseSeconds; }
    public void setLeaseSeconds(Integer leaseSeconds) { this.leaseSeconds = leaseSeconds; }
}
