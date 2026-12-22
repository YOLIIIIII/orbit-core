package com.orbitcore.service;

import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.model.entity.AgentTask;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 定时巡检器（Sweeper）：相当于后厨的自动巡逻队。
 * 每隔固定时间扫描两类异常任务：
 * 1. 超过任务总截止时间（task_deadline_at）的任务（兜底“心跳活着但业务卡死”）。
 * 2. 租约已过期（lease_expire_at）的 RUNNING 任务（兜底 Worker 崩溃或断网失联）。
 *
 * 注意：这里刻意把单条任务的回收逻辑拆到独立 Bean TaskRecoveryService 里，
 * 避免同类自调用导致 Spring @Transactional 动态代理失效，同时保证单条失败不影响整批巡检。
 */
@Component
public class LeaseSweeper {

    private static final Logger log = LoggerFactory.getLogger(LeaseSweeper.class);

    private final AgentTaskMapper taskMapper;
    private final TaskRecoveryService recoveryService;

    @Value("${orbit.sweeper.enabled:true}")
    private boolean enabled;

    @Value("${orbit.sweeper.batch-size:50}")
    private int batchSize;

    public LeaseSweeper(AgentTaskMapper taskMapper, TaskRecoveryService recoveryService) {
        this.taskMapper = taskMapper;
        this.recoveryService = recoveryService;
    }

    /** 每次上一轮巡检结束后延迟固定毫秒数再执行下一轮（默认 2000ms） */
    @Scheduled(fixedDelayString = "${orbit.sweeper.fixed-delay-ms:2000}")
    public void sweep() {
        if (!enabled) {
            return;
        }

        // 1. 优先处理超过任务总截止时间的任务（直接终结为 TASK_TIMEOUT，不再重试）
        List<AgentTask> deadlineCandidates = taskMapper.selectDeadlineExceededCandidates(batchSize);
        for (AgentTask candidate : deadlineCandidates) {
            try {
                recoveryService.recoverDeadlineExceeded(candidate);
            } catch (Exception ex) {
                log.warn("Failed to recover deadline-exceeded task={}", candidate.getTaskId(), ex);
            }
        }

        // 2. 处理租约已过期的 RUNNING 任务（未超重试上限退回 PENDING，超限则终结为 FAILED）
        List<AgentTask> leaseCandidates = taskMapper.selectLeaseExpiredCandidates(batchSize);
        for (AgentTask candidate : leaseCandidates) {
            try {
                recoveryService.recoverLeaseExpired(candidate);
            } catch (Exception ex) {
                log.warn("Failed to recover lease-expired task={}", candidate.getTaskId(), ex);
            }
        }
    }
}
