# 星枢 · OrbitCore V0.1 故障实验与索引 / JVM 实测档案

本档案记录星枢（OrbitCore）V0.1 的可复现实验命令与本地实测原始输出，覆盖三阶段核心可靠性验证、MySQL `EXPLAIN` 索引执行计划对比以及 JVM 启动参数核验。

## 测试环境

| 项目 | 本地实测环境 |
| :--- | :--- |
| 操作系统 | Windows 11 |
| JDK / 构建工具 | JDK 17.0.6 (`D:\Soft\JDK\bin\java.exe`) / Maven 3.9.3 |
| 数据库 | MySQL 8.0.32（`orbit_core`） |
| 校验脚本运行时 | Python 3.10.10（`requests`） |

## 一、三阶段自动化验证与故障实验

启动 `orbit-server` 后，在仓库根目录依次执行三条脚本即可完整复现。

### 1. Stage 1：幂等提交、并发防重领单与完成回调幂等

复现命令：

```powershell
python scripts/verify_stage1.py
```

本地实测输出：

```text
[PASS] 0. Server health check OK
[PASS] 1. Concurrent idempotent submit returned single taskId=tsk_3e7a64b93a03418aa7a4b47bc91cf91e
[PASS] 2. Same Idempotency-Key with different payload returned 409 Conflict
[PASS] 3. 6 concurrent workers claimed 3 tasks with zero duplication: ['tsk_5b4f5ad87673432cbbf8c660ea152df5', 'tsk_ef450a5536b6434b99227d9bcb034675', 'tsk_3e7a64b93a03418aa7a4b47bc91cf91e']
[PASS] 4. All claimed tasks completed and verified via GET /api/tasks/{taskId}
[PASS] 5. Finish retry idempotency (200) and payload conflict (409) verified

All Stage 1 checks passed!
```

### 2. Stage 2：心跳续租、步骤防重记账、预算熔断与协作式取消

复现命令：

```powershell
python scripts/verify_stage2.py
```

本地实测输出：

```text
[PASS] 1. Heartbeat renewed lease and incremented version (1 -> 2)
[PASS] 2. Step reporting deduplicated identical retry without double-counting and rejected conflict with 409
[PASS] 3. maxSteps hard limit and maxTokens STOP_BUDGET_EXCEEDED verified
[PASS] 4. Cooperative cancel (idempotent, post-cancel ABORT/409, terminal 409) verified

All Stage 2 checks passed!
```

### 3. Stage 3：租约过期回收、防脑裂、重试耗尽与总超时兜底

复现命令：

```powershell
python scripts/verify_stage3_faults.py
```

覆盖的 3 个故障场景：
1. **强杀/失联恢复 + 防脑裂**：Worker A 领单并上报第 1 步后失联，5 秒租约过期后由 `LeaseSweeper` 自动退回 `PENDING`（`retry_count = 1`）；Worker B 接管第 2 轮（验证步数与 Token 跨轮次累计不重置）并成功完成；旧 Worker A 迟到的心跳与完成回调被拒绝（`ABORT` / `409`）。
2. **重试上限耗尽**：`maxRetries = 0` 的任务失联过期后，直接终结为 `FAILED(MAX_RETRIES_EXCEEDED)`。
3. **任务总超时兜底（假活场景）**：任务总超时设为 10 秒、Worker 租约设为 30 秒，超过 10 秒后即便租约尚未到期，心跳也会收到 `ABORT`，Sweeper 直接将任务终结为 `FAILED(TASK_TIMEOUT)` 且不再重试。

本地实测输出：

```text
[INFO] Running Experiment 1 (crash + lease recovery + split-brain guard, waits ~6-8s)...
[PASS] 1. Lease expiry recovery, Worker B takeover, cross-attempt budget, and stale Worker A rejection verified
[INFO] Running Experiment 2 (retry exhaustion with maxRetries=0, waits ~6-8s)...
[PASS] 2. Retry exhaustion (maxRetries=0 -> FAILED MAX_RETRIES_EXCEEDED) verified
[INFO] Running Experiment 3 (total deadline timeout despite 30s lease, waits ~11-13s)...
[PASS] 3. Task total deadline timeout (FAILED TASK_TIMEOUT, no retry, heartbeat ABORT) verified

All Stage 3 fault-recovery experiments passed!
```

## 二、MySQL 8.0 `EXPLAIN` 索引实测（单值 `=` vs 多值 `IN (...)`）

复现命令：

```powershell
mysql -u root -p -e "USE orbit_core; EXPLAIN SELECT * FROM agent_task WHERE status = 'PENDING' AND task_type = 'mock_demo' ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED;"
mysql -u root -p -e "USE orbit_core; EXPLAIN SELECT * FROM agent_task WHERE status = 'PENDING' AND task_type IN ('mock_demo', 'interest_explore') ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED;"
```

本地 MySQL 8.0.32 实测结果对比：

| 对比项 | 单任务类型 (`task_type = 'mock_demo'`) | 多任务类型 (`task_type IN ('mock_demo', 'interest_explore')`) |
| :--- | :--- | :--- |
| `type` | `ref` | `ref` |
| `possible_keys` | `idx_claim,idx_lease_sweep,idx_deadline_sweep` | `idx_claim,idx_lease_sweep,idx_deadline_sweep` |
| `key`（实际命中） | `idx_claim` | `idx_lease_sweep` |
| `key_len` | `356` | `98` |
| `ref` | `const,const` | `const` |
| `rows` / `filtered` | `1` / `100.00` | `1` / `20.00` |
| `Extra` | `NULL` | `Using where; Using filesort` |

结论：联合索引 `idx_claim (status, task_type, id)` 在等值查询 `task_type = ?` 下可直接利用第 3 列 `id` 的索引顺序完成 `ORDER BY id ASC LIMIT 1`，零排序开销；改为多值 `IN (...)` 后，跨多个 `task_type` 分组的 `id` 不再全局有序，MySQL 优化器退而使用 `idx_lease_sweep` 的 `status` 前缀并触发 `Using filesort`。

## 三、JVM 启动参数实测（Win11）

在 `orbit-server` 目录下带显式堆大小、G1 垃圾收集器与 OOM 堆转储参数启动服务：

```powershell
mvn spring-boot:run "-Dspring-boot.run.jvmArguments=-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"
```

在 Windows 11 下如果 `jps` 未加入全局 `Path`，可使用 PowerShell 查询实际运行的 Java 进程命令行：

```powershell
Get-CimInstance Win32_Process -Filter "Name='java.exe'" | Select-Object ProcessId, CommandLine | Format-List
```

本地实测生效进程（子进程 `OrbitCoreApplication`，`ProcessId: 10208`）：

```text
D:\Soft\JDK\bin\java.exe -XX:TieredStopAtLevel=1 -Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError -cp @C:\Users\YOLI\AppData\Local\Temp\spring-boot-15971913412592331710.argfile com.orbitcore.OrbitCoreApplication
```

关键参数核验：
- `-Xms256m -Xmx256m`：固定堆初始与最大容量为 256MB，避免开发/容器环境下堆动态扩缩抖动。
- `-XX:+UseG1GC`：显式启用 JDK 17 默认的 G1 收集器。
- `-XX:+HeapDumpOnOutOfMemoryError`：发生 OOM 时自动导出 `.hprof` 堆快照用于事后排查。
- `-XX:TieredStopAtLevel=1`：`spring-boot:run` 开发模式自动附加的优化参数，关闭 C2 深度编译以加快本地启动速度（生产环境打成 Jar 运行时不会附加）。
