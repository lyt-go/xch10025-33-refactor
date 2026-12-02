"""回收凭据与位置异常交接接口。

这些接口是对既有 /api/{module} 资源路由的增量补充：
- 回收动作仍走 POST /api/tracking_device/{id}/actions，响应里带当次凭据；
- 本路由负责凭据回看、从凭据发起位置交接、查询唯一处置待办。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import HandoffPayload
from app.services.recycling_flow import recycling_flow

router = APIRouter(prefix="/api/workflow", tags=["回收交接"])


@router.get("/credentials")
def list_credentials(
    device_id: int | None = Query(default=None),
    device_code: str | None = Query(default=None),
) -> dict:
    items = recycling_flow.list_attempts(
        device_id=device_id, device_code=device_code
    )
    return {"items": items, "total": len(items)}


@router.get("/credentials/{attempt_id}")
def get_credential(attempt_id: int) -> dict:
    attempt = recycling_flow.get_attempt(attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail=f"回收凭据 {attempt_id} 不存在")
    return attempt


@router.post("/credentials/{attempt_id}/handoff")
def create_handoff(attempt_id: int, payload: HandoffPayload) -> dict:
    todo, message, credential, created = recycling_flow.create_handoff(
        attempt_id, payload.location_id
    )
    if todo is None:
        status_code = 404 if "不存在" in message else 400
        raise HTTPException(status_code=status_code, detail=message)
    return {
        "ok": True,
        "message": message,
        "created": created,
        "todo": todo,
        "credential": credential,
    }


@router.get("/todos")
def list_todos(
    credential_id: int | None = Query(default=None),
    location_id: int | None = Query(default=None),
    device_code: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    items = recycling_flow.list_todos(
        credential_id=credential_id,
        location_id=location_id,
        device_code=device_code,
        status=status,
    )
    return {"items": items, "total": len(items)}


@router.get("/todos/{todo_id}")
def get_todo(todo_id: int) -> dict:
    todo = recycling_flow.get_todo(todo_id)
    if todo is None:
        raise HTTPException(status_code=404, detail=f"处置待办 {todo_id} 不存在")
    return todo
