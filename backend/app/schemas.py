"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None
    # 回收动作的归属凭证：当次回收凭据与阻塞位置快照（其余动作不返回）。
    credential: dict[str, Any] | None = None
    blockers: list[dict[str, Any]] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None
    # 交接续办时可携带处置待办/回收凭据归属，路由仍按原动作分派。
    todo_id: int | None = None
    credential_id: int | None = None


class HandoffPayload(BaseModel):
    location_id: int
