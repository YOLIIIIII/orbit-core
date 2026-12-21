package com.orbitcore.model.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.List;

public class ClaimTaskRequest {

    @NotBlank(message = "workerId must not be blank")
    @Size(max = 64, message = "workerId length must be <= 64")
    private String workerId;

    private List<String> supportedTaskTypes;

    @Min(value = 5, message = "leaseSeconds must be >= 5")
    @Max(value = 300, message = "leaseSeconds must be <= 300")
    private Integer leaseSeconds = 30;

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public List<String> getSupportedTaskTypes() { return supportedTaskTypes; }
    public void setSupportedTaskTypes(List<String> supportedTaskTypes) { this.supportedTaskTypes = supportedTaskTypes; }

    public Integer getLeaseSeconds() { return leaseSeconds; }
    public void setLeaseSeconds(Integer leaseSeconds) { this.leaseSeconds = leaseSeconds; }
}
