"""SQLite persistence for quoted orders."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from ..domain.pricing import QuoteResult


ORDER_SCHEMA_VERSION = 1
# 自动生成的订单号格式为 YYYYMMDD-NNN；只有这种格式会进入序号计数器。
ORDER_NO_PATTERN = re.compile(r"([0-9]{8})-([0-9]{3,})")


def split_order_no(order_no: str) -> tuple[str, int] | None:
    match = ORDER_NO_PATTERN.fullmatch(order_no)
    if match is None:
        return None
    return match.group(1), int(match.group(2))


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
            db.execute("""CREATE TABLE IF NOT EXISTS order_no_counters (
                date_prefix TEXT PRIMARY KEY,
                last_serial INTEGER NOT NULL
            )""")
            # 旧数据库没有计数器表：用仍存在的订单号补种，之后删除订单也不会回退。
            for (order_no,) in db.execute("SELECT order_no FROM orders").fetchall():
                self._record_order_no(db, order_no)

    def _connect(self):
        return sqlite3.connect(self.path)

    @contextmanager
    def _transaction(self):
        with closing(self._connect()) as db:
            with db:
                yield db

    @staticmethod
    def _record_order_no(db: sqlite3.Connection, order_no: str) -> None:
        parsed = split_order_no(order_no)
        if parsed is None:
            return
        date_prefix, serial = parsed
        row = db.execute(
            "SELECT last_serial FROM order_no_counters WHERE date_prefix = ?", (date_prefix,)
        ).fetchone()
        if row is None:
            db.execute(
                "INSERT INTO order_no_counters(date_prefix, last_serial) VALUES (?, ?)",
                (date_prefix, serial),
            )
        elif serial > row[0]:
            db.execute(
                "UPDATE order_no_counters SET last_serial = ? WHERE date_prefix = ?",
                (serial, date_prefix),
            )

    def next_order_no(self, date_prefix: str) -> str:
        """Return the next order number for the day, never reusing a deleted one."""
        with self._transaction() as db:
            row = db.execute(
                "SELECT last_serial FROM order_no_counters WHERE date_prefix = ?", (date_prefix,)
            ).fetchone()
            serial = row[0] if row is not None else 0
            rows = db.execute(
                "SELECT order_no FROM orders WHERE order_no LIKE ?", (f"{date_prefix}-%",)
            ).fetchall()
        for (order_no,) in rows:
            parsed = split_order_no(order_no)
            if parsed is not None and parsed[0] == date_prefix:
                serial = max(serial, parsed[1])
        return f"{date_prefix}-{serial + 1:03d}"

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
                item.setdefault("infill_percent", None)
                item.setdefault("print_quality", None)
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
            self._record_order_no(db, item["order_no"])

    def delete(self, order_no: str) -> None:
        with self._transaction() as db:
            db.execute("DELETE FROM orders WHERE order_no = ?", (order_no,))

    def clear(self) -> None:
        # 序号计数器不清空：删除订单或清空统计后，新订单号继续递增。
        with self._transaction() as db:
            db.execute("DELETE FROM orders")
