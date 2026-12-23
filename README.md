# 星枢 · OrbitCore

面向 AI Agent 的轻量级异步任务运行与调度底座（Java 17 + Spring Boot 3.3.5 + MyBatis + MySQL 8.0 + Flyway + Python Worker）。

它是个人作品系列（**星屿 WonderOrbit** / **星轨 Starry List** / **星枢 OrbitCore**）的后端基础设施层，目标是把长耗时 Agent 任务所需的**幂等提交、并发防重领单、租约心跳、步骤防重记账、预算熔断、协作式取消与故障自愈**从具体业务中抽离出来。

## 架构与核心执行链路（V0.1）

```mermaid
flowchart TD
    Client["调用方 / 上层应用"] -->|"POST /api/tasks (Idempotency-Key)"| Submit["幂等提交与请求指纹校验"]
    Submit -->|"唯一索引 + request_hash"| DB[("MySQL 8.0 三表模型\nagent_task / agent_task_attempt / agent_task_step")]

    Worker["Worker 节点 (轮询领单)"] -->|"POST /internal/workers/claim"| Claim["并发领单\nFOR UPDATE SKIP LOCKED\n签发 Attempt + 租约"]
    Claim --> DB

    Worker -->|"POST /heartbeat"| HB["心跳续租\n校验 lease_owner & DB 时间\nversion 乐观锁 +1"]
    Worker -->|"POST /steps"| Step["步骤上报\n(attempt_id, step_no) 防重\n跨轮次步数/Token 记账与预算拦截"]
    Worker -->|"POST /finish"| Finish["终态回调\n严格租约校验 + 回调幂等"]
    Client -->|"POST /cancel"| Cancel["协作式取消\n标记 CANCEL_REQUESTED"]

    HB --> DB
    Step --> DB
    Finish --> DB
    Cancel --> DB

    Sweeper["LeaseSweeper (@Scheduled 每 2s)"] -->|"扫描租约过期 / 总超时任务"| Recovery["TaskRecoveryService\n(独立 Bean 逐条 @Transactional + version 乐观锁)"]
    Recovery -->|"租约过期且未超重试上限"| Requeue["退回 PENDING (retry_count + 1)\n等待新 Worker 接管"]
    Recovery -->|"重试耗尽或超过 task_deadline_at"| Fail["终结为 FAILED\n(MAX_RETRIES_EXCEEDED / TASK_TIMEOUT)"]
    Requeue --> DB
    Fail --> DB
```

## 核心可靠性机制一览

| 模块 | 解决的工程问题 | V0.1 落地机制 |
| :--- | :--- | :--- |
| **幂等提交** | 客户端超时重试导致重复创建任务 | `Idempotency-Key`（`utf8mb4_bin` 区分大小写）唯一索引 + `request_hash` 比对；同 Key 同载荷返回原任务，同 Key 异载荷返回 `409 Conflict` |
| **并发领单** | 多 Worker 并发拉取任务导致重复执行或行锁阻塞 | MySQL 8 `FOR UPDATE SKIP LOCKED` 无阻塞跳过已锁行，配合联合索引 `idx_claim (status, task_type, id)`，同时写入 `agent_task_attempt` 轮次表并递增 `version` |
| **运行期控制面** | 长时间运行失联、步骤重复上报、Token/步数失控 | 以数据库时间为准续租并递增 `version`；步骤上报先插 `(attempt_id, step_no)` 唯一键防重再对主表记账；达到 `maxSteps` 硬拦截，超过 `maxTokens` 下发 `STOP_BUDGET_EXCEEDED` |
| **协作式取消** | 运行中任务无法安全中止 | `POST /cancel` 幂等置位取消标记，Worker 在下一次心跳或步骤上报时收到 `ABORT`，旧完成回调返回 `409` |
| **故障自愈与防脑裂** | Worker 强杀/失联、假活（心跳正常但业务卡死）、旧节点复活乱写 | `LeaseSweeper` 定时巡检 + 独立 Bean `TaskRecoveryService` 逐条 `@Transactional` 回收（避免同类自调用代理失效）；`task_deadline_at` 总超时兜底假活；新 Worker 接管后 `lease_owner` 与 `version` 变更，旧 Worker 迟到请求一律 `ABORT` / `409` |

## MySQL 8.0 `EXPLAIN` 索引实测对比

在本地 MySQL 8.0.32（`orbit_core.agent_task`）上，对领单查询的联合索引 `idx_claim (status, task_type, id)` 做了单任务类型（`=`）与多任务类型（`IN`）的执行计划对比：

| 查询条件 | 实际命中索引 (`key`) | `key_len` | `ref` | `filtered` | `Extra` | 结论 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `status = 'PENDING' AND task_type = 'mock_demo' ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED` | `idx_claim` | `356` | `const,const` | `100.00` | `NULL` | 完整命中前两列并利用第 3 列 `id` 有序性，**零 filesort** |
| `status = 'PENDING' AND task_type IN ('mock_demo', 'interest_explore') ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED` | `idx_lease_sweep` | `98` | `const` | `20.00` | `Using where; Using filesort` | `IN` 破坏了联合索引后续列 `id` 的全局有序性，优化器改走 `status` 前缀并触发 `filesort` |

工程取舍：高频轮询场景下，推荐每个 Worker 聚焦单一 `task_type`（或按类型拆分拉取），以稳定命中 `idx_claim` 避免额外排序开销。完整 `EXPLAIN` 原始命令与输出见 `docs/FAULT_EXPERIMENTS.md`。

## V0.1 实验验证与可复现证据

所有核心可靠性机制均已编写自动化验证脚本，并在本地环境（Windows 11 + JDK 17.0.6 + Maven 3.9.3 + MySQL 8.0.32 + Python 3.10.10）完成全量实测通过。

| 阶段 | 验证脚本 | 覆盖的核心场景 | 本地实测结果 |
| :--- | :--- | :--- | :--- |
| **Stage 1** | `scripts/verify_stage1.py` | 并发幂等提交、同 Key 异载荷 `409`、6 并发 Worker 零重复领单、完成回调幂等与冲突校验 | **6/6 PASS** |
| **Stage 2** | `scripts/verify_stage2.py` | 心跳续租与 `version` 递增（`1 -> 2`）、步骤重复上报不重复记账与冲突 `409`、`maxSteps` 硬上限与 `maxTokens` 预算熔断、协作式取消 | **4/4 PASS** |
| **Stage 3** | `scripts/verify_stage3_faults.py` | 实验 1：Worker A 强杀/失联 -> 5s 租约过期自动回收 -> Worker B 接管且跨轮次共享预算 -> 旧 Worker A 迟到请求 `ABORT`/`409`<br>实验 2：`maxRetries=0` 耗尽终结 `FAILED(MAX_RETRIES_EXCEEDED)`<br>实验 3：30s 租约 + 10s 总超时假活兜底 `FAILED(TASK_TIMEOUT)` 且不重试 | **3/3 PASS** |

&lt;details&gt;
&lt;summary&gt;展开查看本地控制台实测原始输出（Stage 1 / Stage 2 / Stage 3）&lt;/summary&gt;

```text
> python scripts\verify_stage1.py
[PASS] 0. Server health check OK
[PASS] 1. Concurrent idempotent submit returned single taskId=tsk_3e7a64b93a03418aa7a4b47bc91cf91e
[PASS] 2. Same Idempotency-Key with different payload returned 409 Conflict
[PASS] 3. 6 concurrent workers claimed 3 tasks with zero duplication: ['tsk_5b4f5ad87673432cbbf8c660ea152df5', 'tsk_ef450a5536b6434b99227d9bcb034675', 'tsk_3e7a64b93a03418aa7a4b47bc91cf91e']
[PASS] 4. All claimed tasks completed and verified via GET /api/tasks/{taskId}
[PASS] 5. Finish retry idempotency (200) and payload conflict (409) verified
All Stage 1 checks passed!

> python scripts\verify_stage2.py
[PASS] 1. Heartbeat renewed lease and incremented version (1 -> 2)
[PASS] 2. Step reporting deduplicated identical retry without double-counting and rejected conflict with 409
[PASS] 3. maxSteps hard limit and maxTokens STOP_BUDGET_EXCEEDED verified
[PASS] 4. Cooperative cancel (idempotent, post-cancel ABORT/409, terminal 409) verified
All Stage 2 checks passed!

> python scripts\verify_stage3_faults.py
[INFO] Running Experiment 1 (crash + lease recovery + split-brain guard, waits ~6-8s)...
[PASS] 1. Lease expiry recovery, Worker B takeover, cross-attempt budget, and stale Worker A rejection verified
[INFO] Running Experiment 2 (retry exhaustion with maxRetries=0, waits ~6-8s)...
[PASS] 2. Retry exhaustion (maxRetries=0 -> FAILED MAX_RETRIES_EXCEEDED) verified
[INFO] Running Experiment 3 (total deadline timeout despite 30s lease, waits ~11-13s)...
[PASS] 3. Task total deadline timeout (FAILED TASK_TIMEOUT, no retry, heartbeat ABORT) verified
All Stage 3 fault-recovery experiments passed!
```

&lt;/details&gt;

更完整的实验步骤、`EXPLAIN` 原文与 JVM 运行参数核验记录请查看 `docs/FAULT_EXPERIMENTS.md`。

## 本地快速启动与复现（Windows 11 / MySQL 8）

1. 启动 `orbit-server`（在 `orbit-server` 目录下，推荐显式附带 G1GC 与堆上限参数）：
   ```powershell
   mvn spring-boot:run "-Dspring-boot.run.jvmArguments=-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"
   ```
   可通过 PowerShell 核验实际生效的 JVM 参数：
   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='java.exe'" | Select-Object ProcessId, CommandLine | Format-List
   ```
2. 在仓库根目录依次运行三阶段自动化验证脚本：
   ```powershell
   python scripts/verify_stage1.py
   python scripts/verify_stage2.py
   python scripts/verify_stage3_faults.py
   ```

## 当前边界与后续演进（V0.2 规划）

- **V0.1 明确边界**：当前采用事后步骤记账与 `STOP_BUDGET_EXCEEDED` 预算拦截（暂未引入事前 Token 预留接口）；故障重试为任务级重入并跨轮次共享步数/Token 预算（暂未实现单个 Step 内部的 Checkpoint 断点续跑）。
- **下一步（V0.2）**：将 **星屿（WonderOrbit）** 的 Python / LangGraph 真实耗时工作流接入星枢作为生产级 Worker，上报真实大模型 Step 与 Token 消耗，并补充轻量可视化控制台 `orbit-console`。
