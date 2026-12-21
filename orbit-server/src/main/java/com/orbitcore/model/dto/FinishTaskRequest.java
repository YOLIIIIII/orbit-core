package com.orbitcore.model.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.orbitcore.model.enums.FinishOutcome;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public class FinishTaskRequest {

    @NotBlank(message = "workerId must not be blank")
    @Size(max = 64, message = "workerId length must be <= 64")
    private String workerId;

    @NotNull(message = "attemptNo must not be null")
    @Min(value = 1, message = "attemptNo must be >= 1")
    private Integer attemptNo;

    @NotNull(message = "outcome must not be null")
    private FinishOutcome outcome;

    private JsonNode resultPayload;

    @Size(max = 64, message = "errorCode length must be <= 64")
    private String errorCode;

    @Size(max = 512, message = "errorMessage length must be <= 512")
    private String errorMessage;

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public FinishOutcome getOutcome() { return outcome; }
    public void setOutcome(FinishOutcome outcome) { this.outcome = outcome; }

    public JsonNode getResultPayload() { return resultPayload; }
    public void setResultPayload(JsonNode resultPayload) { this.resultPayload = resultPayload; }

    public String getErrorCode() { return errorCode; }
    public void setErrorCode(String errorCode) { this.errorCode = errorCode; }

    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) { this.errorMessage = errorMessage; }
}
