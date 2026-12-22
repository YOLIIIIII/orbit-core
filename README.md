# 星枢 · OrbitCore

面向 AI Agent 的轻量级异步任务运行与调度底座（Spring Boot 3 + MyBatis + MySQL 8 + Flyway + Python Mock Worker）。

它是个人作品系列（星屿 WonderOrbit / 星轨 Starry List / 星枢 OrbitCore）的后端基础设施层，目标是把长耗时 Agent 任务所需的幂等提交、并发领单、租约心跳、有限重试、步骤轨迹与故障恢复从具体业务中抽离出来。

## 当前进度：Stage 2（运行期控制面与步骤轨迹）

已完成代码范围：
- **Stage 1**：三表 Flyway 迁移、幂等提交（`POST /api/tasks`）、任务查询（`GET /api/tasks`、`GET /api/tasks/{taskId}`）、并发领单（`FOR UPDATE SKIP LOCKED`）、严格租约完成与回调幂等（`POST /api/internal/tasks/{taskId}/finish`）
- **Stage 2**：
  - `POST /api/internal/tasks/{taskId}/heartbeat`：基于数据库时间严格租约续期、乐观锁 `version + 1`，失权或取消返回 `ABORT`
  - `POST /api/internal/tasks/{taskId}/steps`：同一事务内先插 `agent_task_step` 防重记账（`step_payload_hash` 判同内容幂等 / 异内容 `409`）、首次插入才累加主表步数与 Token 并续租、触发 `maxSteps`/`maxTokens` 返回 `STOP_BUDGET_EXCEEDED`
  - `GET /api/tasks/{taskId}/steps`：按 `(attempt_no, step_index)` 查询步骤轨迹（支持按 `attemptNo` 过滤）
  - `POST /api/tasks/{taskId}/cancel`：协作式取消任务，取消后拒绝后续心跳、步骤与完成写入
  - 升级版 `orbit-worker-mock/worker.py`：支持分步执行、后台心跳线程、响应 `ABORT` 与 `STOP_BUDGET_EXCEEDED`
  - `scripts/verify_stage2.py`：Stage 2 自动化验收脚本

后续阶段计划：
- Stage 3：Sweeper 租约过期回收与任务总超时终结、并发/强杀/脑裂故障实验与 `EXPLAIN` 索引实测
- Stage 4：星枢控制台前端与接入星屿 Python/LangGraph 真实 Worker

## 快速启动与验收（Win11 / 本地 MySQL 8）

1. 启动后端（在 `orbit-server` 目录）：
   ```powershell
   mvn spring-boot:run
   ```
2. 回归 Stage 1 验收 + 运行 Stage 2 验收（在仓库根目录）：
   ```powershell
   python scripts/verify_stage1.py
   python scripts/verify_stage2.py
   ```
3. 手动启动升级版 Mock Worker（模拟 3 步执行 + 后台心跳）：
   ```powershell
   python orbit-worker-mock/worker.py --worker-id worker-1 --steps 3 --step-delay-ms 400 --tokens-per-step 500
   ```
