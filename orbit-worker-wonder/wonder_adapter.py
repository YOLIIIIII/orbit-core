"""
星屿 (WonderOrbit) 零侵入 LangGraph 适配器。

设计目标：
1. 不修改 WonderOrbit 仓库中的任何源码、前端或个人数据库。
2. 在导入 WonderOrbit 模块前，先注入隔离的 SQLite 环境变量（位于
   <wonder_root>/.cache/live-demo/ 下），确保与个人库完全隔离且满足
   WonderOrbit live_demo.validate_live_config() 的路径安全校验。
3. 通过继承 AutonomousExplorer 并覆写 node() 包装器，在每个 LangGraph
   节点执行前检查 OrbitCore 控制信号（ABORT / STOP_BUDGET_EXCEEDED），
   并在节点执行后立刻把真实步骤轨迹与增量 Token 上报给 OrbitCore。
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable


class OrbitControlAbort(Exception):
    """收到 OrbitCore 服务端控制指令（取消、租约丢失或预算超限）时主动中断图执行。"""

    def __init__(self, action: str, reason: str = "") -> None:
        self.action = action
        self.reason = reason or action
        super().__init__(f"OrbitCore control abort: action={action}, reason={self.reason}")


class WonderRuntimeBootstrap:
    """
    负责初始化 WonderOrbit 运行环境与隔离 SQLite 数据库。
    由于 WonderOrbit 的 app/db.py 在 import 阶段就会读取 settings().database_url
    并创建 SQLAlchemy Engine，因此必须在首次 import app.* 之前完成环境变量配置。
    """

    _initialized: bool = False
    _mode: str | None = None
    _wonder_root: Path | None = None
    _db_path: Path | None = None

    @classmethod
    def setup(cls, wonder_root: str | Path, mode: str = "mock") -> Path:
        root = Path(wonder_root).resolve()
        if not (root / "backend" / "app" / "autonomous.py").exists():
            raise FileNotFoundError(
                f"未在 {root} 找到 WonderOrbit 后端代码 (backend/app/autonomous.py)，"
                "请检查 --wonder-root 路径是否正确。"
            )

        if mode not in {"mock", "live"}:
            raise ValueError(f"不支持的运行模式: {mode}，仅支持 mock 或 live")

        if cls._initialized:
            if cls._mode != mode or cls._wonder_root != root:
                raise RuntimeError(
                    f"WonderRuntimeBootstrap 已按 mode={cls._mode}, root={cls._wonder_root} 初始化，"
                    "同一进程内不支持切换模式或根目录。"
                )
            return cls._db_path  # type: ignore[return-value]

        # 切换到 WonderOrbit 根目录，确保 .env 与相对路径解析一致
        os.chdir(root)
        cache_dir = root / ".cache" / "live-demo"
        cache_dir.mkdir(parents=True, exist_ok=True)

        # 必须使用 .cache/live-demo/session-*.db 命名，才能通过 live_demo.validate_live_config 校验
        db_filename = "session-orbit-live.db" if mode == "live" else "session-orbit-mock.db"
        db_path = cache_dir / db_filename
        db_url = f"sqlite:///./.cache/live-demo/{db_filename}"

        is_live = mode == "live"
        os.environ.update(
            {
                "PYTHONPATH": str(root / "backend"),
                "DATABASE_URL": db_url,
                "PERSONAL_MODE": "false",
                "MOCK_MODE": "false" if is_live else "true",
                "LIVE_MODE": "true" if is_live else "false",
                "AUTONOMOUS_LIVE": "true" if is_live else "false",
                "LIVE_DEVELOPMENT_BATCH": "false",
                "LIVE_PRODUCT_LEDGER": "false",
                "WEB_SEARCH_ENABLED": "false",
                "AGENT_MAX_REQUESTS": "3",
                "MODEL_MAX_RETRIES": "0",
                "LANGSMITH_TRACING": "false",
                "LANGCHAIN_TRACING_V2": "false",
            }
        )

        backend_str = str(root / "backend")
        if backend_str not in sys.path:
            sys.path.insert(0, backend_str)

        # 延迟导入 WonderOrbit 模块，确保上述隔离环境变量先于 Engine 创建生效
        from app.config import settings
        from app.db import SessionLocal, engine
        from app.live_demo import validate_live_config
        from app.models import Base, Star, UserPreference

        # Live 模式下强制复用 WonderOrbit 自身的安全校验（绝不静默降级为 Mock）
        if is_live:
            validate_live_config(settings())

        # 在隔离库中建表并按需写入 3 条合成兴趣档案（不触碰任何个人真实数据）
        Base.metadata.create_all(bind=engine)
        cls._seed_synthetic_data(SessionLocal, Star, UserPreference)

        cls._initialized = True
        cls._mode = mode
        cls._wonder_root = root
        cls._db_path = db_path
        return db_path

    @staticmethod
    def _seed_synthetic_data(session_factory: Any, star_cls: Any, pref_cls: Any) -> None:
        """若隔离 SQLite 库为空，则写入 3 条公开合成兴趣档案与默认偏好。"""
        with session_factory() as session:
            existing_star = session.query(star_cls).first()
            if existing_star is None:
                sample_stars = [
                    star_cls(
                        id="star-orbit-001",
                        title="用胶片拍阴天街角的光影层次",
                        original_text="阴天的时候路灯刚亮起，想试着用低感光度拍出街道安静的蓝调氛围。",
                        description="城市阴天蓝调时刻的胶片街拍练习。",
                        category="photography",
                        tags=["摄影", "胶片", "街拍", "光影"],
                        interest_reason="想捕捉日常通勤路线上容易被忽略的安静瞬间。",
                        source_type="manual",
                        source_reference="orbit-synthetic-seed",
                        estimated_minutes=40,
                        estimated_budget=30.0,
                        energy_level="low",
                        status="collected",
                    ),
                    star_cls(
                        id="star-orbit-002",
                        title="手冲浅烘埃塞俄比亚花香豆的风味对比",
                        original_text="同样是水洗耶加雪菲，水温 90 度和 93 度冲出来的酸甜感差别有多大？",
                        description="记录不同水温与研磨度对浅烘手冲咖啡风味的影响。",
                        category="coffee",
                        tags=["咖啡", "手冲", "风味实验"],
                        interest_reason="喜欢通过小变量实验观察感官细节变化。",
                        source_type="manual",
                        source_reference="orbit-synthetic-seed",
                        estimated_minutes=25,
                        estimated_budget=20.0,
                        energy_level="low",
                        status="collected",
                    ),
                    star_cls(
                        id="star-orbit-003",
                        title="收集南京老城南梧桐树影下的独立书店地图",
                        original_text="周末下午想挑两家安静的小书店，记录它们的选书主题和窗边光线。",
                        description="城市慢走与独立书店观察笔记。",
                        category="citywalk",
                        tags=["书店", "城市漫步", "观察记录"],
                        interest_reason="适合低体力消耗的周末灵感散步。",
                        source_type="manual",
                        source_reference="orbit-synthetic-seed",
                        estimated_minutes=60,
                        estimated_budget=40.0,
                        energy_level="medium",
                        status="collected",
                    ),
                ]
                session.add_all(sample_stars)

            existing_pref = session.get(pref_cls, 1)
            if existing_pref is None:
                session.add(
                    pref_cls(
                        id=1,
                        explicit={
                            "categories": ["photography", "coffee", "citywalk"],
                            "min_minutes": 15,
                            "max_minutes": 90,
                            "max_budget": 100.0,
                            "energy_level": "medium",
                            "constraints": [],
                        },
                        candidates=[],
                    )
                )
            session.commit()


def _truncate(text: str, limit: int = 400) -> str:
    """截断摘要文本，避免单步汇报负载过大。"""
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _map_node_to_step_type(node_name: str) -> str:
    """将 WonderOrbit LangGraph 节点名映射为 OrbitCore 标准 stepType。"""
    mapping = {
        "prepare_inspiration": "PREPARE",
        "decide": "MODEL_CALL",
        "execute_tool": "TOOL_CALL",
        "finalize": "FINALIZE",
        "clarify": "CLARIFY",
        "stop": "STOP",
    }
    return mapping.get(node_name, node_name.upper()[:32])


def run_wonder_exploration(
    *,
    wonder_root: str | Path,
    mode: str,
    input_payload: dict[str, Any],
    on_step: Callable[[dict[str, Any]], dict[str, Any]],
    abort_event: threading.Event,
    abort_reason_getter: Callable[[], tuple[str, str]],
    default_step_delay_ms: int = 0,
) -> dict[str, Any]:
    """
    在隔离环境下执行一次完整的 WonderOrbit LangGraph 探索，并将每个真实节点
    实时桥接到 OrbitCore 的步骤上报与预算/取消控制面。

    参数：
    - wonder_root: WonderOrbit 仓库本地路径
    - mode: "mock"（零费用，真实跑完 6 步 LangGraph）或 "live"（真实 Qwen 调用）
    - input_payload: OrbitCore 任务入参（支持 goal/text, available_minutes, budget,
      exploration_mode, exploration_direction, energy_level, stepDelayMs）
    - on_step: 回调函数，接收构造好的步骤字典并返回 OrbitCore /steps 响应 data
    - abort_event: 后台心跳线程触发的中断信号
    - abort_reason_getter: 读取中断原因 (action, reason)
    - default_step_delay_ms: 默认每步前延迟（毫秒），用于可复现的取消/故障实验
    """
    WonderRuntimeBootstrap.setup(wonder_root=wonder_root, mode=mode)

    from app.autonomous import AutonomousExplorer, ExploreGoal, decision_client
    from app.config import settings
    from app.db import SessionLocal

    # 解析任务入参，构造 WonderOrbit 强校验的 ExploreGoal
    goal_text = (
        input_payload.get("goal")
        or input_payload.get("text")
        or "最近想在有限时间里找一个安静又有新鲜感的兴趣切入点"
    )
    goal_kwargs: dict[str, Any] = {"text": str(goal_text)}
    for field in (
        "available_minutes",
        "budget",
        "selected_star_id",
        "exploration_mode",
        "exploration_direction",
        "energy_level",
    ):
        if input_payload.get(field) is not None:
            goal_kwargs[field] = input_payload[field]

    goal = ExploreGoal(**goal_kwargs)
    step_delay_ms = int(input_payload.get("stepDelayMs", default_step_delay_ms) or 0)
    max_requests = int(input_payload.get("maxRequests", 3) or 3)

    # 使用内存 SimpleNamespace 承载 run.events，避免重复试跑时写库主键冲突
    mem_run = SimpleNamespace(events=[], state={}, status="running", error_type=None, summary="")

    class OrbitAutonomousExplorer(AutonomousExplorer):
        """
        继承 WonderOrbit 真实 AutonomousExplorer，仅覆写 node() 包装器：
        - 节点执行前：检查心跳线程的中断信号，并支持可控延时（用于取消实验）
        - 节点执行后：提取真实节点/工具摘要与增量 Token，立刻上报 OrbitCore /steps
        - 若 OrbitCore 返回 STOP_BUDGET_EXCEEDED 或 ABORT，立刻抛出 OrbitControlAbort
          中断后续节点，确保不再发起下一轮 LLM 调用。
        """

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.step_index = 0
            self.reported_steps: list[dict[str, Any]] = []
            self._prev_input_tokens = 0
            self._prev_output_tokens = 0
            super().__init__(*args, **kwargs)

        def _check_abort(self) -> None:
            if abort_event.is_set():
                action, reason = abort_reason_getter()
                raise OrbitControlAbort(action=action, reason=reason)

        def _sleep_interruptible(self, delay_ms: int) -> None:
            """可中断延时：每 50ms 检查一次 abort_event，保证收到取消指令后立刻退出。"""
            if delay_ms <= 0:
                return
            deadline = time.monotonic() + (delay_ms / 1000.0)
            while time.monotonic() < deadline:
                self._check_abort()
                remaining = deadline - time.monotonic()
                time.sleep(min(0.05, max(0.0, remaining)))
            self._check_abort()

        def node(self, name: str, handler: Callable[[dict[str, Any]], dict[str, Any]]):
            base_wrapped = super().node(name, handler)

            def orbit_wrapped(state: dict[str, Any]) -> dict[str, Any]:
                # 1. 进入任何图节点前先检查是否已收到取消/租约丢失信号
                self._check_abort()
                # 仅在进入非第一跳或模型/工具节点前施加可控延时，方便实验在步骤间隙触发取消
                if self.step_index > 0 and step_delay_ms > 0:
                    self._sleep_interruptible(step_delay_ms)

                events_before = len(self.run.events)
                start_ts = time.perf_counter()
                update = base_wrapped(state)
                elapsed_ms = max(1, round((time.perf_counter() - start_ts) * 1000))

                # prepare_inspiration 在非 inspiration 模式下是空直通节点，跳过无意义上报
                if name == "prepare_inspiration" and not update:
                    return update

                new_events = self.run.events[events_before:]
                step_payload = self._build_step_payload(
                    node_name=name,
                    state=state,
                    update=update,
                    new_events=new_events,
                    elapsed_ms=elapsed_ms,
                )

                # 2. 立刻向 OrbitCore 上报本步真实轨迹与消耗
                resp_data = on_step(step_payload)
                self.reported_steps.append(
                    {
                        "stepIndex": step_payload["stepIndex"],
                        "stepType": step_payload["stepType"],
                        "toolName": step_payload.get("toolName"),
                        "action": resp_data.get("action"),
                        "usedSteps": resp_data.get("usedSteps"),
                        "usedTokens": resp_data.get("usedTokens"),
                    }
                )

                # 3. 严格服从服务端控制面决策（预算硬熔断 / 协作式取消）
                action = resp_data.get("action", "CONTINUE")
                if action != "CONTINUE":
                    raise OrbitControlAbort(
                        action=action,
                        reason=resp_data.get("reason") or f"STEP_{step_payload['stepIndex']}_{action}",
                    )
                return update

            return orbit_wrapped

        def _build_step_payload(
            self,
            *,
            node_name: str,
            state: dict[str, Any],
            update: dict[str, Any],
            new_events: list[dict[str, Any]],
            elapsed_ms: int,
        ) -> dict[str, Any]:
            self.step_index += 1
            step_type = _map_node_to_step_type(node_name)
            tool_name: str | None = None
            prompt_tokens = 0
            completion_tokens = 0
            input_summary = f"node={node_name}"
            output_summary = ""
            error_code: str | None = None
            error_message: str | None = None

            if node_name == "decide":
                # 从最新 decision 事件或累计 usage 中提取本步增量 Token 与决策动作
                decision_ev = next(
                    (ev for ev in reversed(new_events) if ev.get("kind") == "decision"),
                    None,
                )
                chosen_action = (
                    (decision_ev.get("name") if decision_ev else None)
                    or update.get("next_action")
                    or "unknown"
                )
                usage = update.get("usage")
                if isinstance(usage, dict):
                    cur_in = int(usage.get("input_tokens") or 0)
                    cur_out = int(usage.get("output_tokens") or 0)
                    prompt_tokens = max(0, cur_in - self._prev_input_tokens)
                    completion_tokens = max(0, cur_out - self._prev_output_tokens)
                    self._prev_input_tokens = cur_in
                    self._prev_output_tokens = cur_out
                elif decision_ev and isinstance(decision_ev.get("usage"), dict):
                    ev_usage = decision_ev["usage"]
                    prompt_tokens = int(ev_usage.get("input_tokens") or 0)
                    completion_tokens = int(ev_usage.get("output_tokens") or 0)

                req_no = update.get("model_requests", state.get("model_requests", 0))
                input_summary = _truncate(
                    f"decide round={req_no}, evidence={len(state.get('evidence', []))}, mode={self.mode}"
                )
                output_summary = _truncate(
                    f"chosen={chosen_action}, next={update.get('next_action')}, "
                    f"tokens=({prompt_tokens}+{completion_tokens})"
                )

            elif node_name == "execute_tool":
                tool_ev = next(
                    (ev for ev in reversed(new_events) if ev.get("kind") == "tool"),
                    None,
                )
                tool_name = (tool_ev.get("name") if tool_ev else None) or "unknown_tool"
                tool_args = tool_ev.get("arguments") if tool_ev else {}
                evidence_cnt = len(update.get("evidence", state.get("evidence", [])))
                input_summary = _truncate(
                    f"tool={tool_name}, args={json.dumps(tool_args, ensure_ascii=False)}"
                )
                output_summary = _truncate(
                    f"status={tool_ev.get('status') if tool_ev else 'succeeded'}, "
                    f"evidence_count={evidence_cnt}"
                )

            elif node_name == "finalize":
                final_obj = update.get("final") or {}
                star_ids = final_obj.get("star_ids") or []
                direction = final_obj.get("direction") or ""
                input_summary = _truncate(f"finalize evidence={len(state.get('evidence', []))}")
                output_summary = _truncate(
                    f"star_ids={star_ids}, direction={direction}"
                )

            elif node_name == "clarify":
                question = update.get("question") or ""
                input_summary = "clarify requested"
                output_summary = _truncate(f"question={question}")

            else:
                input_summary = f"node={node_name}"
                output_summary = _truncate(
                    f"stop_reason={update.get('stop_reason')}, safe_error={update.get('safe_error')}"
                )

            safe_error = update.get("safe_error")
            status = "FAILED" if safe_error else "SUCCEEDED"
            if safe_error:
                error_code = str(safe_error)[:64]
                error_message = _truncate(f"WonderOrbit node {node_name} stopped with {safe_error}", 512)

            payload: dict[str, Any] = {
                "stepIndex": self.step_index,
                "stepType": step_type,
                "sideEffectType": "READ_ONLY",
                "inputSummary": input_summary,
                "outputSummary": output_summary,
                "status": status,
                "latencyMs": elapsed_ms,
                "promptTokens": prompt_tokens,
                "completionTokens": completion_tokens,
            }
            if tool_name:
                payload["toolName"] = tool_name[:64]
            if error_code:
                payload["errorCode"] = error_code
            if error_message:
                payload["errorMessage"] = error_message
            return payload

    config = settings()
    client = decision_client(config)

    with SessionLocal() as session:
        explorer = OrbitAutonomousExplorer(
            session=session,
            run=mem_run,
            client=client,
            mode=mode,
            max_requests=max_requests,
            product=(mode == "live"),
        )
        result = explorer.execute(goal)

    return {
        "mode": mode,
        "stop_reason": result.get("stop_reason"),
        "safe_error": result.get("safe_error"),
        "final": result.get("final"),
        "question": result.get("question"),
        "usage": result.get("usage"),
        "model_requests": result.get("model_requests", 0),
        "tool_executions": result.get("tool_executions", 0),
        "steps_reported": len(explorer.reported_steps),
        "trace": explorer.reported_steps,
    }
