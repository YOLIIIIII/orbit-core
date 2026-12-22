# 星枢 · OrbitCore V0.1 故障实验与索引/JVM 实测指南

本文件用于记录你在本地真实运行后的故障复现结果、MySQL `EXPLAIN` 索引执行计划对比以及 JVM 启动参数观察结果，可直接作为简历与面试的技术证据。

## 一、自动化故障实验（`scripts/verify_stage3_faults.py`）

启动 `orbit-server` 后执行：

```powershell
python scripts/verify_stage3_faults.py
```

覆盖 3 个核心故障场景：
1. **强杀/失联恢复 + 防脑裂**：Worker A 领单并上报第 1 步后失联 → 5 秒租约过期 → Sweeper 自动回收退回 `PENDING`（`retry_count = 1`）→ Worker B 接管第 2 轮（验证步数与 Token 跨轮次累计不重置）并成功完成 → 旧 Worker A 迟到的心跳与完成回调被拒绝（`ABORT` / `409`）。
2. **重试上限耗尽**：`maxRetries = 0` 的任务失联过期后，直接终结为 `FAILED(MAX_RETRIES_EXCEEDED)`。
3. **任务总超时兜底（假活场景）**：任务总超时设为 10 秒、Worker 租约设为 30 秒，超过 10 秒后即便租约未到期，心跳也会收到 `ABORT`，Sweeper 直接将任务标为 `FAILED(TASK_TIMEOUT)` 且不再重试。

## 二、MySQL `EXPLAIN` 索引实测（单值 `=` vs 多值 `IN (...)`）

在 PowerShell 中运行以下命令，亲眼观察 `idx_claim (status, task_type, id)` 在单任务类型与多任务类型下的真实执行计划（重点看 `key` 和 `Extra` 列是否出现 `Using filesort`）：

```powershell
mysql -u root -p -e "USE orbit_core; EXPLAIN SELECT * FROM agent_task WHERE status = 'PENDING' AND task_type = 'mock_demo' ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED;"
mysql -u root -p -e "USE orbit_core; EXPLAIN SELECT * FROM agent_task WHERE status = 'PENDING' AND task_type IN ('mock_demo', 'interest_explore') ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED;"
```

## 三、JVM 启动参数实测（补齐二面实操经验）

在 `orbit-server` 目录下带显式 JVM 参数启动服务，观察启动耗时和内存上限配置：

```powershell
mvn spring-boot:run "-Dspring-boot.run.jvmArguments=-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"
```

启动后可在另一个 PowerShell 窗口用 `jps -lvm` 看到实际生效的 JVM 参数：

```powershell
jps -lvm
```
