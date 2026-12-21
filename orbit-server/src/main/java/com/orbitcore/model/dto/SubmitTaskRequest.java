package com.orbitcore.model.dto;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public class SubmitTaskRequest {

    @NotBlank(message = "appId must not be blank")
    @Size(max = 64, message = "appId length must be <= 64")
    private String appId;

    @NotBlank(message = "taskType must not be blank")
    @Size(max = 64, message = "taskType length must be <= 64")
    private String taskType;

    @NotNull(message = "inputPayload must not be null")
    private JsonNode inputPayload;

    @Min(value = 1, message = "maxSteps must be >= 1")
    @Max(value = 100, message = "maxSteps must be <= 100")
    private Integer maxSteps = 5;

    @Min(value = 100, message = "maxTokens must be >= 100")
    @Max(value = 1000000, message = "maxTokens must be <= 1000000")
    private Integer maxTokens = 20000;

    @Min(value = 0, message = "maxRetries must be >= 0")
    @Max(value = 10, message = "maxRetries must be <= 10")
    private Integer maxRetries = 3;

    @Min(value = 10, message = "timeoutSeconds must be >= 10")
    @Max(value = 86400, message = "timeoutSeconds must be <= 86400")
    private Integer timeoutSeconds = 300;

    public String getAppId() { return appId; }
    public void setAppId(String appId) { this.appId = appId; }

    public String getTaskType() { return taskType; }
    public void setTaskType(String taskType) { this.taskType = taskType; }

    public JsonNode getInputPayload() { return inputPayload; }
    public void setInputPayload(JsonNode inputPayload) { this.inputPayload = inputPayload; }

    public Integer getMaxSteps() { return maxSteps; }
    public void setMaxSteps(Integer maxSteps) { this.maxSteps = maxSteps; }

    public Integer getMaxTokens() { return maxTokens; }
    public void setMaxTokens(Integer maxTokens) { this.maxTokens = maxTokens; }

    public Integer getMaxRetries() { return maxRetries; }
    public void setMaxRetries(Integer maxRetries) { this.maxRetries = maxRetries; }

    public Integer getTimeoutSeconds() { return timeoutSeconds; }
    public void setTimeoutSeconds(Integer timeoutSeconds) { this.timeoutSeconds = timeoutSeconds; }
}
