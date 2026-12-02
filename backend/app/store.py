"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        # 回收凭据、处置待办等跨页交接状态与模块记录同库，重启后仍可追溯。
        self.workflow_active = ContextVar("workbench_workflow_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS workflow_docs "
                "(name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO workflow_docs VALUES (?,?)",
                [("recycling_attempts", "[]"), ("disposition_todos", "[]")],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _read_doc(db, name):
        row = db.execute(
            "SELECT records FROM workflow_docs WHERE name=?", (name,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    @staticmethod
    def _upsert_doc_sql():
        return (
            "INSERT INTO workflow_docs(name, records) VALUES (?,?) "
            "ON CONFLICT(name) DO UPDATE SET records=excluded.records"
        )

    def _active_connection(self):
        """返回当前写事务使用的连接：模块事务或工作流事务优先。"""
        workflow = self.workflow_active.get()
        if workflow is not None:
            return workflow[0]
        module = self.active.get()
        if module is not None:
            return module[0]
        return None

    def workflow_read(self, name):
        """读取工作流文档；若外层已有写事务，复用同一连接以保证原子提交。"""
        db = self._active_connection()
        if db is not None:
            return self._read_doc(db, name)
        with closing(self.connect()) as connection:
            return self._read_doc(connection, name)

    def workflow_write(self, name, rows):
        payload = json.dumps(rows, ensure_ascii=False)
        db = self._active_connection()
        if db is not None:
            db.execute(self._upsert_doc_sql(), (name, payload))
            return
        with closing(self.connect()) as connection, connection:
            connection.execute(self._upsert_doc_sql(), (name, payload))

    @contextmanager
    def edit_workflow(self, name):
        """工作流文档的串行写事务（BEGIN IMMEDIATE 保证并发交接只产生一笔待办）。"""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            doc = self._read_doc(db, name)
            token = self.workflow_active.set((db, name, doc))
            try:
                yield doc
                db.execute(
                    self._upsert_doc_sql(),
                    (name, json.dumps(doc, ensure_ascii=False)),
                )
            finally:
                self.workflow_active.reset(token)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
