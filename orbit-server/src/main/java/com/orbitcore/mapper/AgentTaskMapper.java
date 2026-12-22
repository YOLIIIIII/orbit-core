package com.orbitcore.mapper;

import com.orbitcore.model.entity.AgentTask;
import org.apache.ibatis.annotations.Param;

import java.util.List;

public interface AgentTaskMapper {

    int insertTask(AgentTask task);

    AgentTask selectByTaskId(@Param("taskId") String taskId);

    AgentTask selectByTaskIdForUpdate(@Param("taskId") String taskId);

    AgentTask selectByAppAndIdempotencyKey(@Param("appId") String appId,
                                           @Param("idempotencyKey") String idempotencyKey);

    List<AgentTask> listTasks(@Param("appId") String appId,
                              @Param("status") String status,
                              @Param("offset") int offset,
                              @Param("limit") int limit);

    AgentTask selectNextPendingForUpdate(@Param("taskTypes") List<String> taskTypes);

    int markClaimed(@Param("id") Long id,
                    @Param("expectedVersion") Integer expectedVersion,
                    @Param("workerId") String workerId,
                    @Param("leaseSeconds") Integer leaseSeconds);

    int renewLease(@Param("taskId") String taskId,
                   @Param("workerId") String workerId,
                   @Param("attemptNo") Integer attemptNo,
                   @Param("leaseSeconds") Integer leaseSeconds);

    int countActiveOwnedLease(@Param("taskId") String taskId,
                              @Param("workerId") String workerId,
                              @Param("attemptNo") Integer attemptNo);

    int accumulateStepAndRenewLease(@Param("taskId") String taskId,
                                    @Param("workerId") String workerId,
                                    @Param("attemptNo") Integer attemptNo,
                                    @Param("stepTokens") Integer stepTokens,
                                    @Param("leaseSeconds") Integer leaseSeconds);

    int cancelTask(@Param("taskId") String taskId);

    int finishTaskSucceeded(@Param("taskId") String taskId,
                            @Param("workerId") String workerId,
                            @Param("attemptNo") Integer attemptNo,
                            @Param("resultPayload") String resultPayload);

    int finishTaskFailed(@Param("taskId") String taskId,
                         @Param("workerId") String workerId,
                         @Param("attemptNo") Integer attemptNo,
                         @Param("errorCode") String errorCode,
                         @Param("errorMessage") String errorMessage);

    int requeueRetryableFailed(@Param("taskId") String taskId,
                               @Param("workerId") String workerId,
                               @Param("attemptNo") Integer attemptNo,
                               @Param("errorCode") String errorCode,
                               @Param("errorMessage") String errorMessage);

    List<AgentTask> selectDeadlineExceededCandidates(@Param("limit") int limit);

    List<AgentTask> selectLeaseExpiredCandidates(@Param("limit") int limit);

    int failDeadlineExceededBySweep(@Param("id") Long id,
                                    @Param("expectedStatus") String expectedStatus,
                                    @Param("expectedVersion") Integer expectedVersion);

    int requeueLeaseExpiredBySweep(@Param("id") Long id,
                                   @Param("expectedVersion") Integer expectedVersion);

    int failLeaseExpiredExhaustedBySweep(@Param("id") Long id,
                                         @Param("expectedVersion") Integer expectedVersion);
}
