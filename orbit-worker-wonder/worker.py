"""
星枢 · OrbitCore × 星屿 · WonderOrbit 真实 LangGraph Worker 进程。

职责：
1. 轮询 OrbitCore /api/internal/workers/claim，认领 taskType="interest_explore" 的任务。
2. 后台启动独立心跳线程，定期调用 /api/internal/tasks/{taskId}/heartbeat 续租；
   一旦服务端返回 ABORT（如用户取消或租约丢失），立即置位 abort_event 中断 LangGraph。
3. 调用 wonder_adapter.run_wonder_exploration() 运行真实的 WonderOrbit 状态图，
   并在每个节点完成后即时上报 /steps，严格服从 STOP_BUDGET_EXCEEDED / ABORT。
4. 任务正常结束或预算熔断时调用 /finish；收到 ABORT 时静默退出不再覆盖终态。

默认以 --mode mock 运行（零 LLM 费用）；仅当显式传入 --mode live 时才调用真实 Qwen。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# 确保同目录的 wonder_adapter 可直接导入
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from wonder_adapter import OrbitControlAbort, run_wonder_exploration


class OrbitHttpClient:
    """仅依赖 Python 标准库的轻量 OrbitCore HTTP 客户端，避免额外依赖。"""

    def __init__(self, base_url: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        url = f"{self.base_url}{path}"
        req_headers = {"Accept": "application/json"}
        data_bytes: bytes | None = None
        if payload is not None:
            data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req_headers["Content-Type"] = "application/json; charset=utf-8"
        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url=url, data=data_bytes, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {"raw": raw}
            return exc.code, parsed

    def claim(self, worker_id: str, task_type: str, lease_seconds: int) -> dict[str, Any] | None:
        status, body = self.request_json(
            "POST",
            "/api/internal/workers/claim",
            {
                "workerId": worker_id,
                "supportedTaskTypes": [task_type],
                "leaseSeconds": lease_seconds,
            },
        )
        if status != 200:
            raise RuntimeError(f"claim failed: http={status}, body={body}")
        return body.get("data")

    def heartbeat(self, task_id: str, worker_id: str, attempt_no: int, lease_seconds: int) -> dict[str, Any]:
        status, body = self.request_json(
            "POST",
            f"/api/internal/tasks/{task_id}/heartbeat",
            {
                "workerId": worker_id,
                "attemptNo": attempt_no,
                "leaseSeconds": lease_seconds,
            },
        )
        if status != 200:
            return {"action": "ABORT", "reason": f"HTTP_{status}"}
        return body.get("data") or {}

    def report_step(
        self,
        task_id: str,
        worker_id: str,
        attempt_no: int,
        lease_seconds: int,
        step_payload: dict[str, Any],
    ) -> dict[str, Any]:
        full_payload = {
            **step_payload,
            "workerId": worker_id,
            "attemptNo": attempt_no,
            "leaseSeconds": lease_seconds,
        }
        status, body = self.request_json(
            "POST",
            f"/api/internal/tasks/{task_id}/steps",
            full_payload,
        )
        if status != 200:
            return {
                "accepted": False,
                "action": "ABORT",
                "reason": body.get("code") or f"HTTP_{status}",
            }
        return body.get("data") or {}

    def finish(
        self,
        task_id: str,
        worker_id: str,
        attempt_no: int,
        outcome: str,
        result_payload: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        payload: dict[str, Any] = {
            "workerId": worker_id,
            "attemptNo": attempt_no,
            "outcome": outcome,
        }
        if result_payload is not None:
            payload["resultPayload"] = result_payload
        if error_code:
            payload["errorCode"] = error_code[:64]
        if error_message:
            payload["errorMessage"] = error_message[:512]
        return self.request_json("POST", f"/api/internal/tasks/{task_id}/finish", payload)


def execute_claimed_task(
    *,
    client: OrbitHttpClient,
    task: dict[str, Any],
    worker_id: str,
    wonder_root: str,
    mode: str,
    lease_seconds: int,
    heartbeat_interval: float,
    default_step_delay_ms: int,
) -> None:
    """执行单次认领到的 interest_explore 任务，完整管理心跳、步骤汇报与终态提交。"""
    task_id = task["taskId"]
    attempt_no = int(task["attemptNo"])
    input_payload = task.get("inputPayload") or {}

    print(
        f"[WORKER {worker_id}] Claimed task={task_id} attempt={attempt_no} "
        f"mode={mode} maxSteps={task.get('maxSteps')} maxTokens={task.get('maxTokens')}",
        flush=True,
    )

    stop_hb = threading.Event()
    abort_event = threading.Event()
    abort_lock = threading.Lock()
    abort_state = {"action": "ABORT", "reason": "UNKNOWN"}

    def set_abort(action: str, reason: str) -> None:
        with abort_lock:
            if not abort_event.is_set():
                abort_state["action"] = action
                abort_state["reason"] = reason
                abort_event.set()

    def get_abort() -> tuple[str, str]:
        with abort_lock:
            return abort_state["action"], abort_state["reason"]

    def heartbeat_loop() -> None:
        while not stop_hb.wait(timeout=heartbeat_interval):
            try:
                hb = client.heartbeat(task_id, worker_id, attempt_no, lease_seconds)
                action = hb.get("action", "CONTINUE")
                if action != "CONTINUE":
                    reason = hb.get("reason") or f"HEARTBEAT_{action}"
                    print(
                        f"[WORKER {worker_id}] Heartbeat signal task={task_id} "
                        f"action={action} reason={reason}",
                        flush=True,
                    )
                    set_abort(action, reason)
                    return
            except Exception as exc:  # noqa: BLE001
                print(f"[WORKER {worker_id}] Heartbeat error (will retry): {exc}", flush=True)

    hb_thread = threading.Thread(target=heartbeat_loop, daemon=True)
    hb_thread.start()

    def on_step(step_payload: dict[str, Any]) -> dict[str, Any]:
        resp = client.report_step(
            task_id=task_id,
            worker_id=worker_id,
            attempt_no=attempt_no,
            lease_seconds=lease_seconds,
            step_payload=step_payload,
        )
        print(
            f"[WORKER {worker_id}] Step #{step_payload['stepIndex']} "
            f"type={step_payload['stepType']} tool={step_payload.get('toolName') or '-'} "
            f"tokens={step_payload['promptTokens']}+{step_payload['completionTokens']} "
            f"-> action={resp.get('action')} usedSteps={resp.get('usedSteps')}",
            flush=True,
        )
        return resp

    try:
        summary = run_wonder_exploration(
            wonder_root=wonder_root,
            mode=mode,
            input_payload=input_payload,
            on_step=on_step,
            abort_event=abort_event,
            abort_reason_getter=get_abort,
            default_step_delay_ms=default_step_delay_ms,
        )
        stop_hb.set()
        hb_thread.join(timeout=1.0)

        stop_reason = summary.get("stop_reason")
        if stop_reason in {"completed", "clarification_required"}:
            status_code, finish_resp = client.finish(
                task_id=task_id,
                worker_id=worker_id,
                attempt_no=attempt_no,
                outcome="SUCCEEDED",
                result_payload=summary,
            )
            print(
                f"[WORKER {worker_id}] Finished task={task_id} outcome=SUCCEEDED "
                f"http={status_code} steps={summary.get('steps_reported')}",
                flush=True,
            )
            if status_code != 200:
                print(f"[WORKER {worker_id}] Finish warning: {finish_resp}", flush=True)
        else:
            err_code = str(summary.get("safe_error") or "EXPLORE_STOPPED")
            status_code, _ = client.finish(
                task_id=task_id,
                worker_id=worker_id,
                attempt_no=attempt_no,
                outcome="FAILED",
                error_code=err_code,
                error_message=f"WonderOrbit stopped with reason={stop_reason}, error={err_code}",
            )
            print(
                f"[WORKER {worker_id}] Finished task={task_id} outcome=FAILED "
                f"code={err_code} http={status_code}",
                flush=True,
            )

    except OrbitControlAbort as abort_exc:
        stop_hb.set()
        hb_thread.join(timeout=1.0)
        if abort_exc.action == "STOP_BUDGET_EXCEEDED":
            # 预算硬熔断：主动提交终态 FAILED (BUDGET_EXCEEDED)，不再发起下一轮 LLM 调用
            status_code, _ = client.finish(
                task_id=task_id,
                worker_id=worker_id,
                attempt_no=attempt_no,
                outcome="FAILED",
                error_code="BUDGET_EXCEEDED",
                error_message=f"Halted mid-graph by OrbitCore budget control: {abort_exc.reason}",
            )
            print(
                f"[WORKER {worker_id}] Halted task={task_id} due to STOP_BUDGET_EXCEEDED "
                f"(finish http={status_code})",
                flush=True,
            )
        else:
            # 收到 ABORT（任务已取消或租约已失效）：立即退出，不再覆写服务端状态
            print(
                f"[WORKER {worker_id}] Aborted task={task_id} cleanly "
                f"(action={abort_exc.action}, reason={abort_exc.reason})",
                flush=True,
            )

    except Exception as exc:  # noqa: BLE001
        stop_hb.set()
        hb_thread.join(timeout=1.0)
        print(f"[WORKER {worker_id}] Unexpected error on task={task_id}: {exc}", flush=True)
        client.finish(
            task_id=task_id,
            worker_id=worker_id,
            attempt_no=attempt_no,
            outcome="FAILED",
            error_code="WORKER_EXCEPTION",
            error_message=str(exc),
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OrbitCore × WonderOrbit LangGraph Worker")
    parser.add_argument("--server-url", default="http://127.0.0.1:8080", help="OrbitCore 服务端地址")
    parser.add_argument(
        "--wonder-root",
        default=os.environ.get("WONDER_ORBIT_ROOT", r"D:\Projects\wonder-orbit"),
        help="WonderOrbit 仓库本地根目录",
    )
    parser.add_argument(
        "--mode",
        choices=["mock", "live"],
        default="mock",
        help="执行模式：默认 mock（零费用）；显式指定 live 才调用真实 Qwen",
    )
    parser.add_argument("--worker-id", default=f"wonder-worker-{os.getpid()}", help="Worker 唯一标识")
    parser.add_argument("--task-type", default="interest_explore", help="认领的任务类型")
    parser.add_argument("--lease-seconds", type=int, default=30, help="单次租约时长（秒）")
    parser.add_argument("--heartbeat-interval", type=float, default=1.0, help="心跳间隔（秒）")
    parser.add_argument("--poll-interval", type=float, default=0.5, help="空轮询退避间隔（秒）")
    parser.add_argument("--step-delay-ms", type=int, default=0, help="默认步骤间延时（毫秒）")
    parser.add_argument("--once", action="store_true", help="认领并执行完 1 个任务后自动退出")
    parser.add_argument("--max-idle-seconds", type=float, default=15.0, help="--once 模式下的最大等待时间")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = OrbitHttpClient(args.server_url)

    print(
        f"[WORKER {args.worker_id}] Starting | server={args.server_url} | "
        f"wonder_root={args.wonder_root} | mode={args.mode} | task_type={args.task_type}",
        flush=True,
    )

    idle_start = time.monotonic()
    while True:
        try:
            task = client.claim(args.worker_id, args.task_type, args.lease_seconds)
        except Exception as exc:  # noqa: BLE001
            print(f"[WORKER {args.worker_id}] Claim error: {exc}", flush=True)
            time.sleep(args.poll_interval)
            continue

        if not task:
            if args.once and (time.monotonic() - idle_start) >= args.max_idle_seconds:
                print(f"[WORKER {args.worker_id}] No task claimed within {args.max_idle_seconds}s, exiting.", flush=True)
                return
            time.sleep(args.poll_interval)
            continue

        execute_claimed_task(
            client=client,
            task=task,
            worker_id=args.worker_id,
            wonder_root=args.wonder_root,
            mode=args.mode,
            lease_seconds=args.lease_seconds,
            heartbeat_interval=args.heartbeat_interval,
            default_step_delay_ms=args.step_delay_ms,
        )
        if args.once:
            return
        idle_start = time.monotonic()


if __name__ == "__main__":
    main()
