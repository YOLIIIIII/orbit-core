package com.orbitcore.mapper;

import com.orbitcore.model.entity.AgentTaskAttempt;
import org.apache.ibatis.annotations.Param;

public interface AgentTaskAttemptMapper {

    int insertAttempt(@Param("taskId") String taskId,
                      @Param("attemptNo") Integer attemptNo,
                      @Param("workerId") String workerId,
                      @Param("leaseSeconds") Integer leaseSeconds);

    AgentTaskAttempt selectByTaskIdAndAttemptNo(@Param("taskId") String taskId,
                                                @Param("attemptNo") Integer attemptNo);

    int renewAttemptLease(@Param("taskId") String taskId,
                          @Param("attemptNo") Integer attemptNo,
                          @Param("workerId") String workerId,
                          @Param("leaseSeconds") Integer leaseSeconds);

    int cancelRunningAttempt(@Param("taskId") String taskId,
                             @Param("attemptNo") Integer attemptNo);

    int finishAttempt(@Param("taskId") String taskId,
                      @Param("attemptNo") Integer attemptNo,
                      @Param("workerId") String workerId,
                      @Param("status") String status,
                      @Param("endReason") String endReason,
                      @Param("finishOutcome") String finishOutcome,
                      @Param("finishPayloadHash") String finishPayloadHash,
                      @Param("errorCode") String errorCode,
                      @Param("errorMessage") String errorMessage);
}
