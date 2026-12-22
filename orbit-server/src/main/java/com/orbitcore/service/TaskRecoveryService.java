package com.orbitcore.service;

import com.orbitcore.mapper.AgentTaskAttemptMapper;
import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.model.entity.AgentTask;
import com.orbitcore.model.enums.AttemptStatus;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Separate Spring Bean so every single-task recovery runs in its own independent @Transactional proxy,
 * avoiding self-invocation proxy bypass from LeaseSweeper.
 */
@Service
public class TaskRecoveryService {

    private static final Logger log = LoggerFactory.getLogger(TaskRecoveryService.class);

    private final AgentTaskMapper taskMapper;
    private final AgentTaskAttemptMapper attemptMapper;

    public TaskRecoveryService(AgentTaskMapper taskMapper, AgentTaskAttemptMapper attemptMapper) {
        this.taskMapper = taskMapper;
        this.attemptMapper = attemptMapper;
    }

    @Transactional
    public boolean recoverDeadlineExceeded(AgentTask candidate) {
        int updated = taskMapper.failDeadlineExceededBySweep(
                candidate.getId(),
                candidate.getStatus(),
                candidate.getVersion()
        );
        if (updated != 1) {
            return false;
        }
        if (candidate.getAttemptNo() != null && candidate.getAttemptNo() > 0) {
            attemptMapper.closeRunningAttemptBySweep(
                    candidate.getTaskId(),
                    candidate.getAttemptNo(),
                    AttemptStatus.TASK_TIMEOUT.name(),
                    "TASK_DEADLINE_EXCEEDED",
                    "TASK_TIMEOUT",
                    "Task exceeded total deadline"
            );
        }
        log.info("Sweeper terminated deadline-exceeded task={} prevStatus={} attempt={}",
                candidate.getTaskId(), candidate.getStatus(), candidate.getAttemptNo());
        return true;
    }

    @Transactional
    public boolean recoverLeaseExpired(AgentTask candidate) {
        boolean canRetry = candidate.getRetryCount() < candidate.getMaxRetries();
        int updated;
        String endReason;
        String errCode;
        String errMsg;

        if (canRetry) {
            updated = taskMapper.requeueLeaseExpiredBySweep(candidate.getId(), candidate.getVersion());
            endReason = "LEASE_EXPIRED_REQUEUED";
            errCode = "LEASE_EXPIRED";
            errMsg = "Worker lease expired; requeued for retry";
        } else {
            updated = taskMapper.failLeaseExpiredExhaustedBySweep(candidate.getId(), candidate.getVersion());
            endReason = "LEASE_EXPIRED_MAX_RETRIES";
            errCode = "MAX_RETRIES_EXCEEDED";
            errMsg = "Worker lease expired and max retries exhausted";
        }

        if (updated != 1) {
            return false;
        }
        if (candidate.getAttemptNo() != null && candidate.getAttemptNo() > 0) {
            attemptMapper.closeRunningAttemptBySweep(
                    candidate.getTaskId(),
                    candidate.getAttemptNo(),
                    AttemptStatus.LEASE_EXPIRED.name(),
                    endReason,
                    errCode,
                    errMsg
            );
        }
        log.info("Sweeper recovered lease-expired task={} attempt={} action={}",
                candidate.getTaskId(), candidate.getAttemptNo(), canRetry ? "REQUEUED" : "FAILED_EXHAUSTED");
        return true;
    }
}
