-- 星枢 OrbitCore 对照压测造数脚本（50,000 行）
-- 组成：30,000 条历史终态(SUCCEEDED) + 10,000 条 bench_multi_a(PENDING) + 10,000 条 bench_multi_b(PENDING)
-- 全部标记 app_id = 'bench-50k'，压测完成后可通过 cleanup_50k_bench.sql 一键清理，不污染真实业务数据。

USE orbit_core;

-- 清理上次残留（如有）
DELETE FROM agent_task WHERE app_id = 'bench-50k';

SET SESSION cte_max_recursion_depth = 60000;

-- 1. 写入 30,000 条历史已完成任务（模拟生产库历史沉淀数据）
INSERT INTO agent_task (
    task_id, app_id, idempotency_key, request_hash, task_type,
    input_payload, status, max_steps, max_tokens, timeout_seconds,
    task_deadline_at, max_retries, version
)
WITH RECURSIVE seq(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM seq WHERE n < 30000
)
SELECT
    CONCAT('tsk_b50k_h_', LPAD(n, 6, '0')),
    'bench-50k',
    CONCAT('idem_h_', LPAD(n, 6, '0')),
    SHA2(CONCAT('h_', n), 256),
    'bench_hist',
    JSON_OBJECT('prompt', CONCAT('historical task ', n)),
    'SUCCEEDED',
    5, 10000, 3600,
    TIMESTAMPADD(HOUR, 1, CURRENT_TIMESTAMP(3)),
    0, 1
FROM seq;

-- 2. 写入 10,000 条 PENDING 任务（类型 bench_multi_a）
INSERT INTO agent_task (
    task_id, app_id, idempotency_key, request_hash, task_type,
    input_payload, status, max_steps, max_tokens, timeout_seconds,
    task_deadline_at, max_retries, version
)
WITH RECURSIVE seq(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM seq WHERE n < 10000
)
SELECT
    CONCAT('tsk_b50k_a_', LPAD(n, 6, '0')),
    'bench-50k',
    CONCAT('idem_a_', LPAD(n, 6, '0')),
    SHA2(CONCAT('a_', n), 256),
    'bench_multi_a',
    JSON_OBJECT('prompt', CONCAT('pending type A ', n)),
    'PENDING',
    5, 10000, 3600,
    TIMESTAMPADD(HOUR, 2, CURRENT_TIMESTAMP(3)),
    0, 0
FROM seq;

-- 3. 写入 10,000 条 PENDING 任务（类型 bench_multi_b）
INSERT INTO agent_task (
    task_id, app_id, idempotency_key, request_hash, task_type,
    input_payload, status, max_steps, max_tokens, timeout_seconds,
    task_deadline_at, max_retries, version
)
WITH RECURSIVE seq(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM seq WHERE n < 10000
)
SELECT
    CONCAT('tsk_b50k_b_', LPAD(n, 6, '0')),
    'bench-50k',
    CONCAT('idem_b_', LPAD(n, 6, '0')),
    SHA2(CONCAT('b_', n), 256),
    'bench_multi_b',
    JSON_OBJECT('prompt', CONCAT('pending type B ', n)),
    'PENDING',
    5, 10000, 3600,
    TIMESTAMPADD(HOUR, 2, CURRENT_TIMESTAMP(3)),
    0, 0
FROM seq;

-- 刷新 InnoDB 索引统计信息，确保优化器立即感知 5 万行数据分布
ANALYZE TABLE agent_task;

SELECT status, task_type, COUNT(*) AS cnt
FROM agent_task
WHERE app_id = 'bench-50k'
GROUP BY status, task_type;
