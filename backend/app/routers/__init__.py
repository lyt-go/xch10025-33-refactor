"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from app.routers import resource, workflow, cross_module

# workflow 的 /api/workflow/... 是固定前缀，必须排在 /api/{module} 动态路由之前，
# 否则 credentials/todos 会被当成模块 key 与 entry_id 拦截。
ROUTERS = [workflow, resource, cross_module]
