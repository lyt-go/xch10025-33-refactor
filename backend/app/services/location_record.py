"""位置记录领域服务：设备→位置数据，是L1链中间节点，清洗后供迁徙路线绘制和数据分析使用。
跨模块约束：设备编号→tracking_device(设备编号，已部署/信号正常)。
"""
from __future__ import annotations

from typing import Any

from app.services.base import ActionOutcome, BaseModuleService
from app.services.recycling_flow import recycling_flow
from app.store import store


class LocationRecordService(BaseModuleService):
    MODULE = "location_record"
    ENTITY = "位置数据"
    LIST_FIELDS = ["设备编号", "经纬度", "海拔高度", "移动速度", "温度读数", "记录时间", "数据来源", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "经纬度", "海拔高度"]
    STATUS_ORDER = ["已接收", "已清洗", "已标注", "异常数据"]
    ACTION_RULES = {"清洗数据": "已清洗", "标注异常": "已标注", "重采样数据": "异常数据"}
    NEGATIVE_ACTIONS = ["重采样数据"]

    CROSS_VALIDATE = {
        "设备编号": ("tracking_device", "设备编号", ["已部署", "信号正常"]),
    }

    def run_action(
        self,
        entry_id: int,
        action: str,
        remark: str | None = None,
    ) -> ActionOutcome:
        """位置动作仍走原接口与原回执；成功后把该位置关联的交接待办办结。"""
        with store.edit(self.MODULE):
            entry, message = self._run_action(entry_id, action, remark)
        if entry is not None:
            recycling_flow.complete_for_location(entry_id, action, message)
        return ActionOutcome(entry, message)

    def _run_action(self, entry_id: int, action: str, remark: str | None = None):
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        # 位置详情续办时提交的异常说明写入原「备注说明」字段，
        # 「标注异常」的既有校验与回执文案保持不变。
        if remark is not None and str(remark).strip():
            entry["备注说明"] = str(remark).strip()

        dev_code = str(entry.get("设备编号", ""))
        speed_raw = str(entry.get("移动速度", "0")).replace("km/h", "").strip()

        if action == "清洗数据":
            # 速度合理性检查
            try:
                speed_val = float(speed_raw)
            except ValueError:
                entry["status"] = "异常数据"
                entry["pending"] = False
                entry["abnormal"] = True
                return entry, "移动速度格式异常，已自动标记为异常数据"
            if speed_val > 80:
                return None, f"移动速度{speed_val}km/h异常（超过80km/h），请标注异常或人工核验后重新清洗"
            if speed_val < 0:
                return None, f"移动速度{speed_val}km/h为负值异常，请检查数据源"

        if action == "标注异常":
            if not str(entry.get("备注说明", "")).strip():
                return None, "标注异常时必须填写异常说明到备注字段"

        if action == "重采样数据":
            # 重采样归为异常数据
            entry["pending"] = False

        entry["status"] = target
        # 异常标记跟随当前状态：清洗/标注把异常办结后清除，重采样置为异常。
        entry["abnormal"] = target == "异常数据"
        entry["pending"] = target not in ("已标注", "异常数据")
        return entry, f"{self.ENTITY}已{action}"

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f, "")).strip()]
        if missing:
            return None, missing
        validation_errors = self._run_cross_validation(values)
        if validation_errors:
            return None, validation_errors
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []