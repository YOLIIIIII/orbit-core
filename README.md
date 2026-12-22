# 星枢 · OrbitCore

面向 AI Agent 的轻量级异步任务运行与调度底座（Spring Boot 3 + MyBatis + MySQL 8 + Flyway + Python Mock Worker）。

它是个人作品系列（星屿 WonderOrbit / 星轨 Starry List / 星枢 OrbitCore）的后端基础设施层，目标是把长耗时 Agent 任务所需的幂等提交、并发领单、租约心跳、有限重试、步骤轨迹与故障恢复从具体业务中抽离出来。

## 当前进度：V0.1 后端核心闭环完成（Stage 1 + Stage 2 + Stage 3）

- **Stage 1（最小闭环）**：三表 Flyway 迁移、幂等提交（`POST /api/tasks`）、查询、并发领单（`FOR UPDATE SKIP LOCKED`）、严格租约完成与回调幂等
- **Stage 2（运行期控制面）**：心跳续租（`/heartbeat`）、步骤上报防重记账与预算拦截（`/steps`）、轨迹查询（`GET /steps`）、协作式取消（`/cancel`）
- **Stage 3（自动巡检与故障自愈）**：
  - `LeaseSweeper`（`@Scheduled` 定时扫描）+ 独立 Bean `TaskRecoveryService`（逐条独立 `@Transactional` + `version` 乐观锁回收，规避同类自调用代理失效）
  - 租约过期自动退回 `PENDING`（有限重试）或超限终结为 `FAILED`
  - 任务总超时（`task_deadline_at`）兜底“心跳活着但业务卡死”并终结为 `FAILED(TASK_TIMEOUT)`
  - 新增 `GET /api/tasks/{taskId}/attempts` 查看完整轮次审计轨迹
  - 新增 `scripts/verify_stage3_faults.py` 与 `docs/FAULT_EXPERIMENTS.md`（含 MySQL `EXPLAIN` 索引实测与 JVM 启动参数实测指南）

## 快速启动与全量验收（Win11 / 本地 MySQL 8）

1. 启动后端（在 `orbit-server` 目录）：
   ```powershell
   mvn spring-boot:run
   ```
   也可以顺带练习带 JVM 启动参数运行：
   ```powershell
   mvn spring-boot:run "-Dspring-boot.run.jvmArguments=-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"
   ```
2. 运行三阶段全量验收（在仓库根目录）：
   ```powershell
   python scripts/verify_stage1.py
   python scripts/verify_stage2.py
   python scripts/verify_stage3_faults.py
   ```
