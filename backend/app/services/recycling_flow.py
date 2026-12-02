"""回收凭据与位置异常交接。

每次「回收设备」提交都会在这里固化一笔回收凭据（recycling_attempt）：
- 原样保留服务端当次回执（ok/message），不随后续数据变化而改写；
- 被阻塞时，按当次回收快照记录究竟是哪一条位置异常（位置记录 id/编号），
  并连同原拒绝说明一起返回，重开凭据时不需要、也不允许靠“现在是否还有异常”推测。

凭据指向的阻塞位置被打开并「接手」时，按 (凭据, 位置) 幂等生成唯一一笔
可提交的处置待办（disposition_todo）；两个页面同时确认交接也只会得到同一笔。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

ATTEMPTS_DOC = "recycling_attempts"
TODOS_DOC = "disposition_todos"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def location_label(location: dict[str, Any]) -> str:
    return f"位置记录#{int(location['id'])}"


def location_code(location: dict[str, Any]) -> str:
    return f"LOC-{int(location['id']):04d}"


def build_blocker(location: dict[str, Any], rejection_message: str) -> dict[str, Any]:
    """把当次阻塞回收的那条位置异常做成不可变快照。"""
    return {
        "location_id": int(location["id"]),
        "location_code": location_code(location),
        "label": location_label(location),
        "device_code": str(location.get("设备编号", "")),
        "status": str(location.get("status", "")),
        # 原拒绝说明：与回收动作当次返回的 message 完全一致。
        "reason": rejection_message,
        "note": str(location.get("备注说明", "")),
        "longitude_latitude": str(location.get("经纬度", "")),
        "altitude": str(location.get("海拔高度", "")),
        "movement_speed": str(location.get("移动速度", "")),
        "recorded_at": str(location.get("记录时间", "")),
        "data_source": str(location.get("数据来源", "")),
    }


class RecyclingFlow:
    # ── 回收凭据 ──────────────────────────────────────────────
    def record_attempt(
        self,
        *,
        device: dict[str, Any],
        ok: bool,
        message: str,
        blockers: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """登记一次回收提交。在外层模块写事务内调用时与设备状态同提交。"""
        attempts = store.workflow_read(ATTEMPTS_DOC)
        attempt_id = next_id(attempts)
        device_id = int(device["id"])
        sequence = sum(
            1 for item in attempts if int(item.get("device_id", -1)) == device_id
        ) + 1
        attempt: dict[str, Any] = {
            "id": attempt_id,
            "code": f"RC-{attempt_id:04d}",
            "kind": "recycling_attempt",
            "module": "tracking_device",
            "action": "回收设备",
            "device_id": device_id,
            "device_code": str(device.get("设备编号", "")),
            "device_type": str(device.get("设备类型", "")),
            "sequence": sequence,
            "ok": bool(ok),
            "message": message,
            "device_status": str(device.get("status", "")),
            "blockers": blockers,
            "created_at": now_text(),
        }
        attempts.append(attempt)
        store.workflow_write(ATTEMPTS_DOC, attempts)
        return dict(attempt)

    def list_attempts(
        self,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = store.workflow_read(ATTEMPTS_DOC)
        if device_id is not None:
            rows = [row for row in rows if int(row.get("device_id", -1)) == int(device_id)]
        if device_code:
            rows = [row for row in rows if str(row.get("device_code", "")) == device_code]
        return [dict(row) for row in reversed(rows)]

    def get_attempt(self, attempt_id: int) -> dict[str, Any] | None:
        return next(
            (
                dict(row)
                for row in store.workflow_read(ATTEMPTS_DOC)
                if int(row.get("id", -1)) == int(attempt_id)
            ),
            None,
        )

    # ── 交接与处置待办 ───────────────────────────────────────
    def create_handoff(
        self, attempt_id: int, location_id: int
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None, bool]:
        """把凭据中的阻塞位置交接给位置详情。

        返回 (todo, message, credential, created)。重复/并发交接返回同一笔待办，
        created=False；凭据或位置不存在、位置不属于该凭据阻塞清单时返回 None。
        """
        attempt = self.get_attempt(attempt_id)
        if attempt is None:
            return None, f"回收凭据 {attempt_id} 不存在", None, False
        location = store.find("location_record", int(location_id))
        if location is None:
            return None, f"位置数据 {location_id} 不存在", attempt, False

        blocker_ids = [int(item["location_id"]) for item in attempt.get("blockers", [])]
        if blocker_ids and int(location_id) not in blocker_ids:
            return None, "该位置不在本次回收凭据记录的阻塞位置清单中", attempt, False

        with store.edit_workflow(TODOS_DOC) as todos:
            existing = next(
                (
                    todo
                    for todo in todos
                    if int(todo.get("credential_id", -1)) == int(attempt_id)
                    and int(todo.get("location_id", -1)) == int(location_id)
                ),
                None,
            )
            if existing is not None:
                return (
                    dict(existing),
                    "该回收凭据与位置已完成交接，沿用同一笔处置待办",
                    attempt,
                    False,
                )

            todo_id = next_id(todos)
            todo: dict[str, Any] = {
                "id": todo_id,
                "code": f"TODO-{todo_id:04d}",
                "kind": "disposition_todo",
                "credential_id": int(attempt["id"]),
                "credential_code": attempt["code"],
                "device_id": int(attempt["device_id"]),
                "device_code": attempt["device_code"],
                "location_id": int(location["id"]),
                "location_code": location_code(location),
                "location_label": location_label(location),
                "status": "open",  # open = 可提交处置
                "created_at": now_text(),
                "disposition": None,
            }
            todos.append(todo)
            return (
                dict(todo),
                "已接手该回收凭据的阻塞位置，生成一笔可提交的处置待办",
                attempt,
                True,
            )

    def list_todos(
        self,
        *,
        credential_id: int | None = None,
        location_id: int | None = None,
        device_code: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = store.workflow_read(TODOS_DOC)
        if credential_id is not None:
            rows = [row for row in rows if int(row.get("credential_id", -1)) == int(credential_id)]
        if location_id is not None:
            rows = [row for row in rows if int(row.get("location_id", -1)) == int(location_id)]
        if device_code:
            rows = [row for row in rows if str(row.get("device_code", "")) == device_code]
        if status:
            rows = [row for row in rows if str(row.get("status", "")) == status]
        return [dict(row) for row in reversed(rows)]

    def get_todo(self, todo_id: int) -> dict[str, Any] | None:
        return next(
            (
                dict(row)
                for row in store.workflow_read(TODOS_DOC)
                if int(row.get("id", -1)) == int(todo_id)
            ),
            None,
        )

    def complete_for_location(
        self, location_id: int, action: str, message: str
    ) -> list[dict[str, Any]]:
        """位置异常的原动作成功后，把该位置上仍可提交的待办标记为已处置（幂等）。"""
        completed: list[dict[str, Any]] = []
        with store.edit_workflow(TODOS_DOC) as todos:
            for todo in todos:
                if (
                    int(todo.get("location_id", -1)) == int(location_id)
                    and todo.get("status") == "open"
                ):
                    todo["status"] = "disposed"
                    todo["disposition"] = {
                        "action": action,
                        "message": message,
                        "at": now_text(),
                    }
                    completed.append(dict(todo))
        return completed


recycling_flow = RecyclingFlow()
