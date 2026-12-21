package com.orbitcore.model.enums;

public enum AttemptStatus {
    RUNNING,
    SUCCEEDED,
    FAILED,
    RETRYABLE_FAILED,
    LEASE_EXPIRED,
    TASK_TIMEOUT,
    CANCELLED
}
