package com.orbitcore.service;

import com.orbitcore.mapper.AgentTaskMapper;
import com.orbitcore.model.entity.AgentTask;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.List;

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

    @Scheduled(fixedDelayString = "${orbit.sweeper.fixed-delay-ms:2000}")
    public void sweep() {
        if (!enabled) {
            return;
        }

        // 1. Terminate tasks that exceeded total deadline (even if heartbeat is still alive)
        List<AgentTask> deadlineCandidates = taskMapper.selectDeadlineExceededCandidates(batchSize);
        for (AgentTask candidate : deadlineCandidates) {
            try {
                recoveryService.recoverDeadlineExceeded(candidate);
            } catch (Exception ex) {
                log.warn("Failed to recover deadline-exceeded task={}", candidate.getTaskId(), ex);
            }
        }

        // 2. Requeue or fail RUNNING tasks whose worker lease has expired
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
