# 星枢 · OrbitCore

面向 AI Agent 的轻量级异步任务运行与调度底座（Java 17 + Spring Boot 3.3.5 + MyBatis + MySQL 8.0 + Flyway + Python / LangGraph Worker）。

它是个人作品系列（**星屿 WonderOrbit** / **星轨 Starry List** / **星枢 OrbitCore**）的后端基础设施层，目标是把长耗时 Agent 任务所需的**幂等提交、并发防重领单、租约心跳、步骤防重记账、预算熔断、协作式取消与故障自愈**从具体业务中抽离出来。

## 架构与核心执行链路（V0.1 → V0.2）

```
flowchart TD
    Client["调用方 / 上层应用"] -->|"POST /api/tasks (Idempotency-Key)"| Submit["幂等提交与请求指纹校验"]
    Submit -->|"唯一索引 + request_hash"| DB[("MySQL 8.0 三表模型\nagent_task / agent_task_attempt / agent_task_step")]

    Worker["Python Worker\n(orbit-worker-wonder\n零侵入封装 WonderOrbit LangGraph)"] -->|"POST /internal/workers/claim"| Claim["并发领单\nFOR UPDATE SKIP LOCKED\n签发 Attempt + 租约"]
    Claim --> DB

    Worker -->|"后台线程 POST /heartbeat"| HB["心跳续租\n校验 lease_owner & DB 时间\nversion 乐观锁 +1"]
    Worker -->|"逐节点 POST /steps"| Step["步骤上报\n(attempt_id, step_no) 防重\n实时步数/Token 记账与预算拦截"]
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

            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
            
                
            
            运行
        
```

## 核心可靠性机制一览

| 模块 | 解决的工程问题 | 落地机制 | 
| ----- | ----- | ----- | 
| **幂等提交** | 客户端超时重试导致重复创建任务 | `Idempotency-Key`（`utf8mb4_bin` 区分大小写）唯一索引 + `request_hash` 比对；同 Key 同载荷返回原任务，同 Key 异载荷返回 `409 Conflict` | 
| **并发领单** | 多 Worker 并发拉取任务导致重复执行或行锁阻塞 | MySQL 8 `FOR UPDATE SKIP LOCKED` 无阻塞跳过已锁行，配合联合索引 `idx_claim (status, task_type, id)`，同时写入 `agent_task_attempt` 轮次表并递增 `version` | 
| **运行期控制面** | 长时间运行失联、步骤重复上报、Token/步数失控 | 以数据库时间为准续租并递增 `version`；步骤上报先插 `(attempt_id, step_no)` 唯一键防重再对主表记账；达到 `maxSteps` 硬拦截，超过 `maxTokens` 下发 `STOP_BUDGET_EXCEEDED` | 
| **协作式取消** | 运行中任务无法安全中止 | `POST /cancel` 幂等置位取消标记，Worker 后台心跳线程或节点前置检查收到 `ABORT` 后立即中断图执行，旧完成回调返回 `409` | 
| **故障自愈与防脑裂** | Worker 强杀/失联、假活（心跳正常但业务卡死）、旧节点复活乱写 | `LeaseSweeper` 定时巡检 + 独立 Bean `TaskRecoveryService` 逐条 `@Transactional` 回收（避免同类自调用代理失效）；`task_deadline_at` 总超时兜底假活；新 Worker 接管后 `lease_owner` 与 `version` 变更，旧 Worker 迟到请求一律 `ABORT` / `409` | 
| **真实 Agent 零侵入接入（V0.2）** | 不改动业务 Agent 仓库即可接入外部运行底座 | `orbit-worker-wonder/` 继承星屿 `AutonomousExplorer` 并覆写 `node()` 包装器，在隔离 SQLite 库上只读执行，逐节点上报真实模型/工具轨迹与增量 Token，并实时响应 `STOP_BUDGET_EXCEEDED` / `ABORT` | 

## MySQL 8.0 `EXPLAIN` 索引实测对比

在本地 MySQL 8.0.32（`orbit_core.agent_task`）上，对领单 SQL 的联合索引 `idx_claim (status, task_type, id)` 做了单任务类型（`=`）与多任务类型（`IN`）的执行计划对比：

| 执行计划指标 | 单任务类型 (`task_type = 'mock_demo'`) | 多任务类型 (`task_type IN ('mock_demo', 'interest_explore')`) | 
| ----- | ----- | ----- | 
| **命中索引 (`key`)** | `idx_claim` | `idx_lease_sweep` | 
| **索引长度 (`key_len`)** | `356` | `98` | 
| **匹配方式 (`ref`)** | `const,const` | `const` | 
| **过滤比例 (`filtered`)** | `100.00` | `20.00` | 
| **额外操作 (`Extra`)** | `NULL`（零排序） | `Using where; Using filesort` | 
| **结论** | 完整命中前两列并利用第 3 列 `id` 有序性，无额外排序 | `IN` 破坏 `id` 全局有序性，退化到 `status` 前缀并触发 `filesort` | 

工程取舍：高频轮询场景下，推荐每个 Worker 聚焦单一 `task_type`（或按类型拆分拉取），稳定命中 `idx_claim` 避免排序开销。完整 `EXPLAIN` 命令见 `docs/FAULT_EXPERIMENTS.md`。

## V0.1 & V0.2 实验验证与可复现证据

所有核心机制均已编写自动化验证脚本，并在本地环境（Windows 11 + JDK 17.0.6 + Maven 3.9.3 + MySQL 8.0.32 + Python 3.12 / LangGraph）完成实测通过。

| 版本与阶段 | 验证脚本 | 覆盖的核心场景与关键实测数据 | 本地实测 | 
| ----- | ----- | ----- | ----- | 
| **V0.1 Stage 1** | `scripts/verify_stage1.py` | 并发幂等提交、同 Key 异载荷 `409`、6 并发 Worker 零重复领单、完成回调幂等与冲突校验 | **6/6 PASS** | 
| **V0.1 Stage 2** | `scripts/verify_stage2.py` | 心跳续租与 `version` 递增（`1 -> 2`）、步骤防重与冲突 `409`、`maxSteps`/`maxTokens` 预算拦截、协作式取消 | **4/4 PASS** | 
| **V0.1 Stage 3** | `scripts/verify_stage3_faults.py` | 强杀失联租约回收与脑裂拦截、`maxRetries=0` 重试耗尽、`task_deadline_at` 总超时假活兜底 | **3/3 PASS** | 
| **V0.1 并发压测与 GC** | `scripts/bench_concurrent_claim.py` | 50 并发抢 500 单：`412.6 tasks/s`（约 `825.2 req/s`），`0` 重复/`0` 遗漏；256MB G1GC 仅 3 次 Young GC、0 次 Full GC、最大停顿 `7.908ms` | **PASS** | 
| **V0.2 Mock 联调** | `scripts/verify_v02_wonder.py` | 零侵入接入星屿真实 LangGraph：6 步完整闭环、`maxSteps=3` 图中途硬熔断、Step 1 后 `/cancel` 协作式打断 | **3/3 PASS** | 
| **V0.2 Live 联调** | `orbit-worker-wonder/worker.py --mode live` | 真实 Qwen 4 步探索（`MODEL_CALL` → `search_stars` → `MODEL_CALL` → `FINALIZE`），总耗时 `9.25s`，真实增量 Token `2392 + 3380 = 5772` 与 `usage_metadata` 精确一致；并实测验证了 30s LLM 超时阻塞期间后台心跳持续续租（`version=36`）不误回收 | **PASS** | 

### V0.2 真实 Qwen Live 联调步骤轨迹（`tsk_0865ff3bad9e4d69ae94c3d4c8b58ef3`）

```
#1 MODEL_CALL tool=-            SUCCEEDED  1073ms tokens=2349+43  | chosen=search_stars, next=execute_tool
#2 TOOL_CALL  tool=search_stars SUCCEEDED  2306ms tokens=0+0      | status=succeeded, evidence_count=3
#3 MODEL_CALL tool=-            SUCCEEDED  2997ms tokens=3227+153 | chosen=finish_exploration, next=finalize
#4 FINALIZE   tool=-            SUCCEEDED     1ms tokens=0+0      | star_ids=['star-orbit-001']

```

完整控制台原始日志、`EXPLAIN` 命令、G1GC 日志与 V0.2 排障记录请查看 `docs/FAULT_EXPERIMENTS.md`。

## 本地快速启动与复现（Windows 11 / MySQL 8）

1. 启动 `orbit-server`（在 `orbit-server` 目录下，推荐显式附带 G1GC 与堆上限参数）：

   ```
   mvn spring-boot:run "-Dspring-boot.run.jvmArguments=-Xms256m -Xmx256m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError -Xlog:gc*:file=gc.log:time,uptime,level,tags"
   
   ```

2. 运行 V0.1 自动化验收与高并发压测：

   ```
   python scripts/verify_stage1.py
   python scripts/verify_stage2.py
   python scripts/verify_stage3_faults.py
   python scripts/bench_concurrent_claim.py --tasks 500 --workers 50
   
   ```

3. 运行 V0.2 星屿（WonderOrbit）零侵入 LangGraph 联调（复用星屿 `.venv`，默认 Mock 零费用）：

   ```
   D:\Projects\wonder-orbit\.venv\Scripts\python.exe scripts\verify_v02_wonder.py --wonder-root D:\Projects\wonder-orbit
   
   ```

   如需单次真实 Qwen Live 联调（需本地关闭拦截国内百炼域名的代理并已配置星屿 `.env`）：

   ```
   D:\Projects\wonder-orbit\.venv\Scripts\python.exe orbit-worker-wonder\worker.py --wonder-root D:\Projects\wonder-orbit --mode live --once
   
   ```

## 当前边界与后续演进（V0.3 规划）

* **当前明确边界**：采用事后步骤记账与 `STOP_BUDGET_EXCEEDED` 预算拦截（暂未引入事前 Token 预留接口）；故障重试为任务级重入并跨轮次共享步数/Token 预算（暂未实现 LangGraph Checkpointer 单个 Step 内部的断点续跑）；V0.2 适配层坚持只读隔离库策略，不向星屿个人数据库执行正式写入。

* **下一步（V0.3）**：补充轻量可视化控制台 `orbit-console`（任务列表、步骤时间线、Token 账本、一键取消与重试观测），并探索按 `stepIndex` 幂等恢复的断点续跑能力。