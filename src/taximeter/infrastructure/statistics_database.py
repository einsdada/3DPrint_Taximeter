"""SQLite persistence for quoted orders."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from ..domain.pricing import QuoteResult


ORDER_SCHEMA_VERSION = 1


class StatisticsDatabase:
    def __init__(self, path: Path):
        self.path = path
        self.load_errors: list[str] = []
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS orders (
                order_no TEXT PRIMARY KEY,
                payload TEXT NOT NULL
            )""")

    def _connect(self):
        return sqlite3.connect(self.path)

    @contextmanager
    def _transaction(self):
        with closing(self._connect()) as db:
            with db:
                yield db

    def load(self) -> list[dict]:
        with self._transaction() as db:
            rows = db.execute("SELECT order_no, payload FROM orders ORDER BY order_no").fetchall()
        items = []
        self.load_errors = []
        for stored_order_no, payload in rows:
            try:
                item = json.loads(payload)
                if not isinstance(item, dict):
                    raise ValueError("记录不是 JSON 对象")
                version = item.get("schema_version", 0)
                if not isinstance(version, int) or isinstance(version, bool) or version < 0:
                    raise ValueError("记录版本号无效")
                if version > ORDER_SCHEMA_VERSION:
                    raise ValueError(f"记录版本 {version} 高于当前支持的版本 {ORDER_SCHEMA_VERSION}")
                result_data = item.get("result")
                if not isinstance(result_data, dict):
                    raise ValueError("缺少核算结果")
                missing = [key for key in ("order_no", "order", "material") if key not in item]
                if missing:
                    raise ValueError(f"缺少字段：{', '.join(missing)}")
                item["result"] = QuoteResult(**result_data)
                item.setdefault("is_expedited", item["result"].order_type.startswith("加急"))
                item.setdefault("color", "")
                item.setdefault("note", "")
                item.setdefault("created_at", "")
                item.setdefault("updated_at", item["created_at"])
                item["schema_version"] = ORDER_SCHEMA_VERSION
                items.append(item)
            except (KeyError, TypeError, ValueError) as error:
                # 保留原始记录，只跳过这一条，避免单条坏数据阻止整个程序启动。
                self.load_errors.append(f"{stored_order_no}: {error}")
        return items

    def save(self, item: dict, previous_order_no: str | None = None) -> None:
        with self._transaction() as db:
            stored = dict(item)
            stored["result"] = asdict(item["result"])
            stored["schema_version"] = ORDER_SCHEMA_VERSION
            if previous_order_no is not None and previous_order_no != item["order_no"]:
                db.execute("DELETE FROM orders WHERE order_no = ?", (previous_order_no,))
            db.execute("INSERT OR REPLACE INTO orders(order_no, payload) VALUES (?, ?)",
                       (item["order_no"], json.dumps(stored, ensure_ascii=False)))

    def delete(self, order_no: str) -> None:
        with self._transaction() as db:
            db.execute("DELETE FROM orders WHERE order_no = ?", (order_no,))

    def clear(self) -> None:
        with self._transaction() as db:
            db.execute("DELETE FROM orders")
