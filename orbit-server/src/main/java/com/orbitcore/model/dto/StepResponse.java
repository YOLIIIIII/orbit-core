package com.orbitcore.model.dto;

import com.orbitcore.model.entity.AgentTaskStep;

import java.time.LocalDateTime;

public class StepResponse {
    private String stepId;
    private String taskId;
    private Integer attemptNo;
    private Integer stepIndex;
    private String stepType;
    private String toolName;
    private String sideEffectType;
    private String inputSummary;
    private String outputSummary;
    private String status;
    private Integer latencyMs;
    private Integer promptTokens;
    private Integer completionTokens;
    private String errorCode;
    private String errorMessage;
    private LocalDateTime createdAt;

    public static StepResponse fromEntity(AgentTaskStep s) {
        StepResponse r = new StepResponse();
        r.setStepId(s.getStepId());
        r.setTaskId(s.getTaskId());
        r.setAttemptNo(s.getAttemptNo());
        r.setStepIndex(s.getStepIndex());
        r.setStepType(s.getStepType());
        r.setToolName(s.getToolName());
        r.setSideEffectType(s.getSideEffectType());
        r.setInputSummary(s.getInputSummary());
        r.setOutputSummary(s.getOutputSummary());
        r.setStatus(s.getStatus());
        r.setLatencyMs(s.getLatencyMs());
        r.setPromptTokens(s.getPromptTokens());
        r.setCompletionTokens(s.getCompletionTokens());
        r.setErrorCode(s.getErrorCode());
        r.setErrorMessage(s.getErrorMessage());
        r.setCreatedAt(s.getCreatedAt());
        return r;
    }

    public String getStepId() { return stepId; }
    public void setStepId(String stepId) { this.stepId = stepId; }

    public String getTaskId() { return taskId; }
    public void setTaskId(String taskId) { this.taskId = taskId; }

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

    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }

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

    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
