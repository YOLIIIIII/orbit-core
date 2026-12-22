package com.orbitcore.mapper;

import com.orbitcore.model.entity.AgentTaskStep;
import org.apache.ibatis.annotations.Param;

import java.util.List;

public interface AgentTaskStepMapper {

    int insertStep(AgentTaskStep step);

    AgentTaskStep selectByTaskAttemptStep(@Param("taskId") String taskId,
                                          @Param("attemptNo") Integer attemptNo,
                                          @Param("stepIndex") Integer stepIndex);

    List<AgentTaskStep> listSteps(@Param("taskId") String taskId,
                                  @Param("attemptNo") Integer attemptNo);
}
