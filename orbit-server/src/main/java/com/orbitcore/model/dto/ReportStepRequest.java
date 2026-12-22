package com.orbitcore.model.dto;

import com.orbitcore.model.enums.StepStatus;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public class ReportStepRequest {

    @NotBlank(message = "workerId must not be blank")
    @Size(max = 64, message = "workerId length must be <= 64")
    private String workerId;

    @NotNull(message = "attemptNo must not be null")
    @Min(value = 1, message = "attemptNo must be >= 1")
    private Integer attemptNo;

    @NotNull(message = "stepIndex must not be null")
    @Min(value = 1, message = "stepIndex must be >= 1")
    private Integer stepIndex;

    @NotBlank(message = "stepType must not be blank")
    @Size(max = 32, message = "stepType length must be <= 32")
    private String stepType;

    @Size(max = 64, message = "toolName length must be <= 64")
    private String toolName;

    @Pattern(regexp = "READ_ONLY|WRITE", message = "sideEffectType must be READ_ONLY or WRITE")
    private String sideEffectType = "READ_ONLY";

    private String inputSummary;

    private String outputSummary;

    @NotNull(message = "status must not be null")
    private StepStatus status;

    @Min(value = 0, message = "latencyMs must be >= 0")
    private Integer latencyMs = 0;

    @Min(value = 0, message = "promptTokens must be >= 0")
    private Integer promptTokens = 0;

    @Min(value = 0, message = "completionTokens must be >= 0")
    private Integer completionTokens = 0;

    @Size(max = 64, message = "errorCode length must be <= 64")
    private String errorCode;

    @Size(max = 512, message = "errorMessage length must be <= 512")
    private String errorMessage;

    @Min(value = 5, message = "leaseSeconds must be >= 5")
    @Max(value = 300, message = "leaseSeconds must be <= 300")
    private Integer leaseSeconds = 30;

    public String getWorkerId() { return workerId; }
    public void setWorkerId(String workerId) { this.workerId = workerId; }

    public Integer getAttemptNo() { return attemptNo; }
    public void setAttemptNo(Integer attemptNo) { this.attemptNo = attemptNo; }

    public Integer getStepIndex() { return stepIndex; }
    public void setStepIndex(Integer stepIndex) { this.stepIndex = stepIndex; }

    public String getStepType() { return stepType; }
    public void setStepType(String stepType) { this.stepType = stepType; }

    public String getToolName() { return toolName; }
    public void setToolName(String toolName) { this.toolName = toolName; }

    public String getSideEffectType() { return sideEffectType; }
    public void setSideEffectType(String sideEffectType) { this.sideEffectType = sideEffectType; }

    public String getInputSummary() { return inputSummary; }
    public void setInputSummary(String inputSummary) { this.inputSummary = inputSummary; }

    public String getOutputSummary() { return outputSummary; }
    public void setOutputSummary(String outputSummary) { this.outputSummary = outputSummary; }

    public StepStatus getStatus() { return status; }
    public void setStatus(StepStatus status) { this.status = status; }

    public Integer getLatencyMs() { return latencyMs; }
    public void setLatencyMs(Integer latencyMs) { this.latencyMs = latencyMs; }

    public Integer getPromptTokens() { return promptTokens; }
    public void setPromptTokens(Integer promptTokens) { this.promptTokens = promptTokens; }

    public Integer getCompletionTokens() { return completionTokens; }
    public void setCompletionTokens(Integer completionTokens) { this.completionTokens = completionTokens; }

    public String getErrorCode() { return errorCode; }
    public void setErrorCode(String errorCode) { this.errorCode = errorCode; }

    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) { this.errorMessage = errorMessage; }

    public Integer getLeaseSeconds() { return leaseSeconds; }
    public void setLeaseSeconds(Integer leaseSeconds) { this.leaseSeconds = leaseSeconds; }
}
