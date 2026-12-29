-- 一键清理 5 万行对照压测及双实例验证产生的临时数据（不影响真实星屿业务数据）

USE orbit_core;

DELETE FROM agent_task_attempt WHERE worker_id LIKE 'bench-ab-%' OR worker_id LIKE 'dual-inst-%';
DELETE FROM agent_task WHERE app_id = 'bench-50k' OR app_id LIKE 'dual-inst-%';

ANALYZE TABLE agent_task;

SELECT COUNT(*) AS remaining_tasks FROM agent_task;
