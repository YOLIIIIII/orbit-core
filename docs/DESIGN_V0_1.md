# 星枢 · OrbitCore V0.1 设计基线（修订版）

> **定位**：面向 AI Agent 的通用异步任务执行与可靠性平台（Agent Runtime + 轻量级 Harness + 步骤级 Trace 底座）
> **状态**：V0.1 修订基线（已合入三表模型、严格租约、先插后加、完成回调幂等与任务总超时语义）

## 1. V0.1 范围与明确不做

- **纳入**：Spring Boot 3 + MyBatis + MySQL 8.0 + Flyway + Python Mock Worker；幂等提交、并发领单、严格租约心跳、有限重试、Task/Attempt/Step 三层轨迹、步骤去重记账、任务总超时与协作式取消、并发与故障复现脚本。
- **暂不纳入**：MQ、Redis、多租户鉴权、真实模型预算两阶段预占、中间步骤 Checkpoint 恢复、复杂人工审批与前端控制台（控制台留到后续阶段）。

## 2. 核心设计决策

1. **三表模型（Task → Attempt → Step）**
   - `agent_task`：任务主表，记录输入、最终结果、状态、预算上限与跨轮次累计消耗、当前归属与租约、`task_deadline_at`、`version`。
   - `agent_task_attempt`：每次被 Worker 领取时插入一条记录，保留 `worker_id`、起止时间、结束原因与 `finish_payload_hash`，防止 Worker 未报步骤即崩溃导致执行痕迹丢失。
   - `agent_task_step`：每步完成时上报一次（仅 `SUCCEEDED` / `FAILED`），通过 `uk_task_attempt_step` + `step_payload_hash` 保证重复上报不重复记账、异内容上报返回 `409`。
2. **严格租约与统一 `version` 递增**
   - 所有 Worker 写接口（`heartbeat`、`steps`、`finish`）均校验 `status = 'RUNNING' AND worker_id = ? AND attempt_no = ? AND lease_expire_at > CURRENT_TIMESTAMP(3)`，全部以数据库时间为准。
   - 主表任何状态流转、续租、记账、取消或 Sweeper 回收一律执行 `version = version + 1`。
   - Sweeper 逐条开独立小事务回收，并在 `UPDATE` 中二次校验 `version` 与 `lease_expire_at <= CURRENT_TIMESTAMP(3)`（或 `task_deadline_at <= CURRENT_TIMESTAMP(3)`）。
3. **重试、预算与超时口径（已确认）**
   - `max_retries` 表示**首次执行之外**允许的重试次数；V0.1 故障恢复为整次任务重跑。
   - `task_deadline_at` 从**任务提交时（`created_at + timeout_seconds`）**起算，超时直接终态 `FAILED(TASK_TIMEOUT)` 不再重试。
   - `used_steps` / `used_tokens` 跨 Attempt 持续累计不重置；V0.1 每次通过 `/steps` 上报的步骤均计 1 步，不新增独立 precheck 接口；Token 预算用于模拟记账与阻止后续步骤，不宣称硬拦截已发生的模型费用。
4. **幂等键与完成回调重试**
   - `(app_id, idempotency_key)` 复合唯一；`idempotency_key` 使用 `COLLATE utf8mb4_bin` 区分大小写，长度 `1..128` 可见 ASCII。
   - `request_hash` 对规范化 JSON 后的 `appId`、`taskType`、`inputPayload`、`maxSteps`、`maxTokens`、`maxRetries`、`timeoutSeconds` 计算 SHA-256。
   - `finish` 重复回调时，按 `(task_id, attempt_no)` 反查 `agent_task_attempt`：同 `worker_id` 且 `finish_payload_hash` 一致返回幂等成功，不一致返回 `409 Conflict`。
5. **索引与实测原则**
   - 不预先假设 `task_type IN (...)` 多值查询一定能利用 `(status, task_type, id)` 消除 `ORDER BY id` 排序；在 MySQL 建表后使用实际 `EXPLAIN` 验证 `(status, task_type, id)` 与 `(status, id, task_type)` 的执行计划。

## 3. 分阶段交付计划

- **Stage 1（当前）**：三表迁移 + 幂等提交 + 查询 + 并发领单 + 完成任务（含回调幂等）+ Mock Worker + Stage 1 验收脚本。
- **Stage 2**：`/heartbeat` + `/steps`（先插后加 + 预算拦截）+ `/cancel`（协作式停止）。
- **Stage 3**：Sweeper 租约过期回收与总超时终结 + 并发/故障复现实验 + `EXPLAIN` 索引验证。
