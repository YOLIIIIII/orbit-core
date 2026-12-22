package com.orbitcore.service;

import com.orbitcore.common.BizException;
import com.orbitcore.common.HashUtils;
import com.orbitcore.mapper.AgentTaskAttemptMapper;
import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.mapper.AgentTaskStepMapper;
import com.orbitcore.model.dto.ClaimTaskRequest;
import com.orbitcore.model.dto.ClaimTaskResponse;
import com.orbitcore.model.dto.FinishTaskRequest;
import com.orbitcore.model.dto.FinishTaskResponse;
import com.orbitcore.model.dto.HeartbeatRequest;
import com.orbitcore.model.dto.HeartbeatResponse;
import com.orbitcore.model.dto.ReportStepRequest;
import com.orbitcore.model.dto.ReportStepResponse;
import com.orbitcore.model.entity.AgentTask;
import com.orbitcore.model.entity.AgentTaskAttempt;
import com.orbitcore.model.entity.AgentTaskStep;
import com.orbitcore.model.enums.AttemptStatus;
import com.orbitcore.model.enums.FinishOutcome;
import com.orbitcore.model.enums.TaskStatus;
import com.orbitcore.model.enums.WorkerAction;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

@Service
public class WorkerRuntimeService {

    private final AgentTaskMapper taskMapper;
    private final AgentTaskAttemptMapper attemptMapper;
    private final AgentTaskStepMapper stepMapper;

    public WorkerRuntimeService(AgentTaskMapper taskMapper,
                                AgentTaskAttemptMapper attemptMapper,
                                AgentTaskStepMapper stepMapper) {
        this.taskMapper = taskMapper;
        this.attemptMapper = attemptMapper;
        this.stepMapper = stepMapper;
    }

    @Transactional
    public ClaimTaskResponse claimTask(ClaimTaskRequest request) {
        AgentTask candidate = taskMapper.selectNextPendingForUpdate(request.getSupportedTaskTypes());
        if (candidate == null) {
            return null;
        }

        String workerId = request.getWorkerId().trim();
        int updated = taskMapper.markClaimed(
                candidate.getId(),
                candidate.getVersion(),
                workerId,
                request.getLeaseSeconds()
        );
        if (updated != 1) {
            return null;
        }

        int newAttemptNo = candidate.getAttemptNo() + 1;
        attemptMapper.insertAttempt(
                candidate.getTaskId(),
                newAttemptNo,
                workerId,
                request.getLeaseSeconds()
        );

        AgentTask claimed = taskMapper.selectByTaskId(candidate.getTaskId());
        return ClaimTaskResponse.fromEntity(claimed);
    }

    @Transactional
    public HeartbeatResponse heartbeat(String taskId, HeartbeatRequest request) {
        String workerId = request.getWorkerId().trim();
        Integer attemptNo = request.getAttemptNo();

        int updated = taskMapper.renewLease(taskId, workerId, attemptNo, request.getLeaseSeconds());
        if (updated == 1) {
            attemptMapper.renewAttemptLease(taskId, attemptNo, workerId, request.getLeaseSeconds());
            AgentTask latest = taskMapper.selectByTaskId(taskId);
            return new HeartbeatResponse(
                    taskId,
                    attemptNo,
                    WorkerAction.CONTINUE.name(),
                    latest.getStatus(),
                    latest.getLeaseExpireAt(),
                    latest.getVersion(),
                    null
            );
        }

        AgentTask current = taskMapper.selectByTaskId(taskId);
        if (current == null) {
            return new HeartbeatResponse(taskId, attemptNo, WorkerAction.ABORT.name(), null, null, null, "TASK_NOT_FOUND");
        }
        String reason = diagnoseAbortReason(current, workerId, attemptNo);
        return new HeartbeatResponse(
                taskId,
                attemptNo,
                WorkerAction.ABORT.name(),
                current.getStatus(),
                current.getLeaseExpireAt(),
                current.getVersion(),
                reason
        );
    }

    @Transactional
    public ReportStepResponse reportStep(String taskId, ReportStepRequest request) {
        String workerId = request.getWorkerId().trim();
        Integer attemptNo = request.getAttemptNo();
        Integer stepIndex = request.getStepIndex();
        String stepPayloadHash = computeStepPayloadHash(request);

        // Lock parent task row so duplicate step retries, cancel, and finish serialize cleanly per task
        AgentTask task = taskMapper.selectByTaskIdForUpdate(taskId);
        if (task == null) {
            return buildStepAbort(taskId, attemptNo, stepIndex, "TASK_NOT_FOUND");
        }

        int leaseValid = taskMapper.countActiveOwnedLease(taskId, workerId, attemptNo);
        if (leaseValid != 1) {
            return buildStepAbort(taskId, attemptNo, stepIndex, diagnoseAbortReason(task, workerId, attemptNo));
        }

        // 1. Check duplicate step BEFORE incrementing any counter
        AgentTaskStep existing = stepMapper.selectByTaskAttemptStep(taskId, attemptNo, stepIndex);
        if (existing != null) {
            if (!stepPayloadHash.equals(existing.getStepPayloadHash())) {
                throw new BizException(HttpStatus.CONFLICT, "STEP_PAYLOAD_CONFLICT",
                        "Step already reported with different content for (taskId, attemptNo, stepIndex)");
            }
            String action = isBudgetReached(task.getUsedSteps(), task.getMaxSteps(),
                    task.getUsedTokens(), task.getMaxTokens())
                    ? WorkerAction.STOP_BUDGET_EXCEEDED.name()
                    : WorkerAction.CONTINUE.name();
            ReportStepResponse replay = new ReportStepResponse();
            replay.setTaskId(taskId);
            replay.setStepId(existing.getStepId());
            replay.setAttemptNo(attemptNo);
            replay.setStepIndex(stepIndex);
            replay.setAccepted(true);
            replay.setIdempotentReplay(true);
            replay.setAction(action);
            replay.setUsedSteps(task.getUsedSteps());
            replay.setMaxSteps(task.getMaxSteps());
            replay.setUsedTokens(task.getUsedTokens());
            replay.setMaxTokens(task.getMaxTokens());
            replay.setLeaseExpireAt(task.getLeaseExpireAt());
            return replay;
        }

        // 2. Hard step limit guard before inserting a brand-new step
        if (task.getUsedSteps() >= task.getMaxSteps()) {
            ReportStepResponse blocked = new ReportStepResponse();
            blocked.setTaskId(taskId);
            blocked.setAttemptNo(attemptNo);
            blocked.setStepIndex(stepIndex);
            blocked.setAccepted(false);
            blocked.setIdempotentReplay(false);
            blocked.setAction(WorkerAction.STOP_BUDGET_EXCEEDED.name());
            blocked.setUsedSteps(task.getUsedSteps());
            blocked.setMaxSteps(task.getMaxSteps());
            blocked.setUsedTokens(task.getUsedTokens());
            blocked.setMaxTokens(task.getMaxTokens());
            blocked.setLeaseExpireAt(task.getLeaseExpireAt());
            blocked.setReason("MAX_STEPS_EXCEEDED");
            return blocked;
        }

        // 3. Insert step FIRST, then accumulate task counters and renew lease in the same transaction
        AgentTaskStep step = new AgentTaskStep();
        step.setStepId("stp_" + UUID.randomUUID().toString().replace("-", ""));
        step.setTaskId(taskId);
        step.setAttemptNo(attemptNo);
        step.setStepIndex(stepIndex);
        step.setStepType(request.getStepType().trim());
        step.setToolName(request.getToolName());
        step.setSideEffectType(request.getSideEffectType());
        step.setInputSummary(request.getInputSummary());
        step.setOutputSummary(request.getOutputSummary());
        step.setStatus(request.getStatus().name());
        step.setLatencyMs(request.getLatencyMs());
        step.setPromptTokens(request.getPromptTokens());
        step.setCompletionTokens(request.getCompletionTokens());
        step.setErrorCode(request.getErrorCode());
        step.setErrorMessage(request.getErrorMessage());
        step.setStepPayloadHash(stepPayloadHash);
        stepMapper.insertStep(step);

        int stepTokens = request.getPromptTokens() + request.getCompletionTokens();
        int updated = taskMapper.accumulateStepAndRenewLease(
                taskId, workerId, attemptNo, stepTokens, request.getLeaseSeconds()
        );
        if (updated != 1) {
            throw new BizException(HttpStatus.CONFLICT, "STEP_ACCOUNTING_FAILED",
                    "Failed to update task counters within valid lease; transaction rolled back");
        }
        attemptMapper.renewAttemptLease(taskId, attemptNo, workerId, request.getLeaseSeconds());

        AgentTask latest = taskMapper.selectByTaskId(taskId);
        boolean budgetReached = isBudgetReached(
                latest.getUsedSteps(), latest.getMaxSteps(),
                latest.getUsedTokens(), latest.getMaxTokens()
        );
        ReportStepResponse resp = new ReportStepResponse();
        resp.setTaskId(taskId);
        resp.setStepId(step.getStepId());
        resp.setAttemptNo(attemptNo);
        resp.setStepIndex(stepIndex);
        resp.setAccepted(true);
        resp.setIdempotentReplay(false);
        resp.setAction(budgetReached ? WorkerAction.STOP_BUDGET_EXCEEDED.name() : WorkerAction.CONTINUE.name());
        resp.setUsedSteps(latest.getUsedSteps());
        resp.setMaxSteps(latest.getMaxSteps());
        resp.setUsedTokens(latest.getUsedTokens());
        resp.setMaxTokens(latest.getMaxTokens());
        resp.setLeaseExpireAt(latest.getLeaseExpireAt());
        if (budgetReached) {
            resp.setReason(latest.getUsedSteps() >= latest.getMaxSteps()
                    ? "MAX_STEPS_REACHED"
                    : "MAX_TOKENS_REACHED");
        }
        return resp;
    }

    @Transactional
    public FinishTaskResponse finishTask(String taskId, FinishTaskRequest request) {
        String workerId = request.getWorkerId().trim();
        Integer attemptNo = request.getAttemptNo();
        String finishPayloadHash = computeFinishPayloadHash(request);

        int updated;
        String attemptStatus;
        String endReason;

        if (request.getOutcome() == FinishOutcome.SUCCEEDED) {
            updated = taskMapper.finishTaskSucceeded(
                    taskId,
                    workerId,
                    attemptNo,
                    HashUtils.toJsonString(request.getResultPayload())
            );
            attemptStatus = AttemptStatus.SUCCEEDED.name();
            endReason = "WORKER_SUCCEEDED";
        } else if (request.getOutcome() == FinishOutcome.FAILED) {
            updated = taskMapper.finishTaskFailed(
                    taskId,
                    workerId,
                    attemptNo,
                    request.getErrorCode(),
                    request.getErrorMessage()
            );
            attemptStatus = AttemptStatus.FAILED.name();
            endReason = "WORKER_FAILED";
        } else {
            updated = taskMapper.requeueRetryableFailed(
                    taskId,
                    workerId,
                    attemptNo,
                    request.getErrorCode(),
                    request.getErrorMessage()
            );
            if (updated == 1) {
                attemptStatus = AttemptStatus.RETRYABLE_FAILED.name();
                endReason = "WORKER_RETRYABLE_FAILED";
            } else {
                updated = taskMapper.finishTaskFailed(
                        taskId,
                        workerId,
                        attemptNo,
                        request.getErrorCode() != null ? request.getErrorCode() : "MAX_RETRIES_EXCEEDED",
                        request.getErrorMessage()
                );
                attemptStatus = AttemptStatus.FAILED.name();
                endReason = "RETRY_EXHAUSTED";
            }
        }

        if (updated == 1) {
            attemptMapper.finishAttempt(
                    taskId,
                    attemptNo,
                    workerId,
                    attemptStatus,
                    endReason,
                    request.getOutcome().name(),
                    finishPayloadHash,
                    request.getErrorCode(),
                    request.getErrorMessage()
            );
            AgentTask latest = taskMapper.selectByTaskId(taskId);
            return new FinishTaskResponse(taskId, attemptNo, latest.getStatus(), attemptStatus, false);
        }

        AgentTaskAttempt existingAttempt = attemptMapper.selectByTaskIdAndAttemptNo(taskId, attemptNo);
        if (existingAttempt != null
                && workerId.equals(existingAttempt.getWorkerId())
                && existingAttempt.getFinishPayloadHash() != null) {
            if (finishPayloadHash.equals(existingAttempt.getFinishPayloadHash())) {
                AgentTask latest = taskMapper.selectByTaskId(taskId);
                return new FinishTaskResponse(
                        taskId,
                        attemptNo,
                        latest != null ? latest.getStatus() : null,
                        existingAttempt.getStatus(),
                        true
                );
            }
            throw new BizException(HttpStatus.CONFLICT, "FINISH_PAYLOAD_CONFLICT",
                    "Attempt already finished with different payload");
        }

        throw new BizException(HttpStatus.CONFLICT, "LEASE_OR_STATE_INVALID",
                "Task is not owned by this worker/attempt or lease has expired");
    }

    private boolean isBudgetReached(int usedSteps, int maxSteps, int usedTokens, int maxTokens) {
        return usedSteps >= maxSteps || usedTokens >= maxTokens;
    }

    private String diagnoseAbortReason(AgentTask task, String workerId, Integer attemptNo) {
        if (TaskStatus.CANCELLED.name().equals(task.getStatus())) {
            return "TASK_CANCELLED";
        }
        if (!TaskStatus.RUNNING.name().equals(task.getStatus())) {
            return "TASK_NOT_RUNNING_" + task.getStatus();
        }
        if (!workerId.equals(task.getWorkerId()) || !attemptNo.equals(task.getAttemptNo())) {
            return "STALE_WORKER_OR_ATTEMPT";
        }
        return "LEASE_OR_DEADLINE_EXPIRED";
    }

    private ReportStepResponse buildStepAbort(String taskId, Integer attemptNo, Integer stepIndex, String reason) {
        ReportStepResponse resp = new ReportStepResponse();
        resp.setTaskId(taskId);
        resp.setAttemptNo(attemptNo);
        resp.setStepIndex(stepIndex);
        resp.setAccepted(false);
        resp.setIdempotentReplay(false);
        resp.setAction(WorkerAction.ABORT.name());
        resp.setReason(reason);
        return resp;
    }

    private String computeStepPayloadHash(ReportStepRequest req) {
        Map<String, Object> canonical = new LinkedHashMap<>();
        canonical.put("stepType", req.getStepType().trim());
        canonical.put("toolName", req.getToolName());
        canonical.put("sideEffectType", req.getSideEffectType());
        canonical.put("inputSummary", req.getInputSummary());
        canonical.put("outputSummary", req.getOutputSummary());
        canonical.put("status", req.getStatus().name());
        canonical.put("latencyMs", req.getLatencyMs());
        canonical.put("promptTokens", req.getPromptTokens());
        canonical.put("completionTokens", req.getCompletionTokens());
        canonical.put("errorCode", req.getErrorCode());
        canonical.put("errorMessage", req.getErrorMessage());
        return HashUtils.sha256Canonical(canonical);
    }

    private String computeFinishPayloadHash(FinishTaskRequest req) {
        Map<String, Object> canonical = new LinkedHashMap<>();
        canonical.put("outcome", req.getOutcome().name());
        canonical.put("resultPayload", req.getResultPayload());
        canonical.put("errorCode", req.getErrorCode());
        canonical.put("errorMessage", req.getErrorMessage());
        return HashUtils.sha256Canonical(canonical);
    }
}
