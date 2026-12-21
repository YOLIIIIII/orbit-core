# 星枢 · OrbitCore

面向 AI Agent 的轻量级异步任务运行与调度底座（Spring Boot 3 + MyBatis + MySQL 8 + Flyway + Python Mock Worker）。

它是个人作品系列（星屿 WonderOrbit / 星轨 Starry List / 星枢 OrbitCore）的后端基础设施层，目标是把长耗时 Agent 任务所需的幂等提交、并发领单、租约心跳、有限重试、步骤轨迹与故障恢复从具体业务中抽离出来。

## 当前进度：Stage 1（最小可运行闭环）

已完成代码范围：
- 三表数据库迁移脚本（`agent_task`、`agent_task_attempt`、`agent_task_step`）
- `POST /api/tasks`：基于 `(app_id, idempotency_key)` 区分大小写唯一索引与规范化 `request_hash` 的幂等提交
- `GET /api/tasks` 与 `GET /api/tasks/{taskId}`：任务列表与详情查询
- `POST /api/internal/workers/claim`：基于 MySQL `FOR UPDATE SKIP LOCKED` 的并发领单与 Attempt 落库
- `POST /api/internal/tasks/{taskId}/finish`：基于数据库时间严格租约校验、乐观锁 `version` 递增与完成回调幂等/冲突处理
- `orbit-worker-mock/worker.py`：可配置参数与多实例启动的 Python Mock Worker
- `scripts/verify_stage1.py`：Stage 1 自动化验收脚本

后续阶段计划：
- Stage 2：心跳续期（`/heartbeat`）、步骤上报（`/steps`，先插后加防重记账）、取消接口（`/cancel`）
- Stage 3：Sweeper 租约过期与任务总超时回收、故障破坏实验与 `EXPLAIN` 索引实测
- Stage 4：星枢控制台前端与接入星屿 Python/LangGraph 真实 Worker

## 快速启动（本地）

### 1. 准备 MySQL 8.0

如果本地装了 Docker，可以直接在仓库根目录启动：

```bash
docker compose up -d
```

如果使用本地已安装的 MySQL 8.0，请先创建数据库：

```sql
CREATE DATABASE IF NOT EXISTS orbit_core DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
```

数据库连接默认配置见 `orbit-server/src/main/resources/application.yml`（支持环境变量 `ORBIT_DB_URL`、`ORBIT_DB_USERNAME`、`ORBIT_DB_PASSWORD` 覆盖）。

### 2. 启动星枢后端（Java 17 + Maven）

```bash
cd orbit-server
mvn spring-boot:run
```

启动后 Flyway 会自动执行 `V1__init_tables.sql`。访问 `http://localhost:8080/api/health` 返回 `OK` 即就绪。

### 3. 运行 Stage 1 自动化验收脚本

```bash
pip install -r orbit-worker-mock/requirements.txt
python3 scripts/verify_stage1.py
```

也可以手动启动 Mock Worker 观察实时领单与完成：

```bash
python3 orbit-worker-mock/worker.py --worker-id worker-1 --work-ms 800
```
