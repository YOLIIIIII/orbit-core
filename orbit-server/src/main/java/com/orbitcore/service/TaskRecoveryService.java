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
 * 单条任务故障回收服务（独立 Spring Bean）。
 * 每一条过期任务的回收都在自己的独立 @Transactional 短事务里执行：
 * 1. 更新主表时必须同时带 version 乐观锁和数据库时间二次校验，防止误杀刚续租或刚完成的任务。
 * 2. 只有主表更新影响行数为 1 时，才同步把对应的 Attempt 记录收口。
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

    /** 终结超过任务总截止时间的任务（不重试，直接标为 FAILED / TASK_TIMEOUT） */
    @Transactional
    public boolean recoverDeadlineExceeded(AgentTask candidate) {
        int updated = taskMapper.failDeadlineExceededBySweep(
                candidate.getId(),
                candidate.getStatus(),
                candidate.getVersion()
        );
        // 影响行数为 0 说明在扫描到更新之间，任务已被 Worker 完成、取消或修改过，直接放弃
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

    /** 回收租约已过期的 RUNNING 任务：还有重试次数则退回 PENDING，耗尽则标为 FAILED */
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

        // 若 Worker 在毫秒级窗口内刚刚续租成功（version 已递增），此处影响行数为 0，安全退出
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
