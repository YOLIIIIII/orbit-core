package com.orbitcore.service;

import com.orbitcore.common.BizException;
import com.orbitcore.common.HashUtils;
import com.orbitcore.mapper.AgentTaskAttemptMapper;
import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.model.dto.ClaimTaskRequest;
import com.orbitcore.model.dto.ClaimTaskResponse;
import com.orbitcore.model.dto.FinishTaskRequest;
import com.orbitcore.model.dto.FinishTaskResponse;
import com.orbitcore.model.entity.AgentTask;
import com.orbitcore.model.entity.AgentTaskAttempt;
import com.orbitcore.model.enums.AttemptStatus;
import com.orbitcore.model.enums.FinishOutcome;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.LinkedHashMap;
import java.util.Map;

@Service
public class WorkerRuntimeService {

    private final AgentTaskMapper taskMapper;
    private final AgentTaskAttemptMapper attemptMapper;

    public WorkerRuntimeService(AgentTaskMapper taskMapper, AgentTaskAttemptMapper attemptMapper) {
        this.taskMapper = taskMapper;
        this.attemptMapper = attemptMapper;
    }

    @Transactional
    public ClaimTaskResponse claimTask(ClaimTaskRequest request) {
        AgentTask candidate = taskMapper.selectNextPendingForUpdate(request.getSupportedTaskTypes());
        if (candidate == null) {
            return null;
        }

        int updated = taskMapper.markClaimed(
                candidate.getId(),
                candidate.getVersion(),
                request.getWorkerId().trim(),
                request.getLeaseSeconds()
        );
        if (updated != 1) {
            return null;
        }

        int newAttemptNo = candidate.getAttemptNo() + 1;
        attemptMapper.insertAttempt(
                candidate.getTaskId(),
                newAttemptNo,
                request.getWorkerId().trim(),
                request.getLeaseSeconds()
        );

        AgentTask claimed = taskMapper.selectByTaskId(candidate.getTaskId());
        return ClaimTaskResponse.fromEntity(claimed);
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
            // RETRYABLE_FAILED: requeue if retry_count < max_retries, otherwise fail terminally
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

        // Strict lease / state check failed: inspect attempt to distinguish idempotent replay vs conflict vs stale worker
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

    private String computeFinishPayloadHash(FinishTaskRequest req) {
        Map<String, Object> canonical = new LinkedHashMap<>();
        canonical.put("outcome", req.getOutcome().name());
        canonical.put("resultPayload", req.getResultPayload());
        canonical.put("errorCode", req.getErrorCode());
        canonical.put("errorMessage", req.getErrorMessage());
        return HashUtils.sha256Canonical(canonical);
    }
}
