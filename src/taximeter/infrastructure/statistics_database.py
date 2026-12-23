"""SQLite persistence for quoted orders."""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from ..domain.pricing import QuoteResult


class StatisticsDatabase:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS orders (
                order_no TEXT PRIMARY KEY,
                payload TEXT NOT NULL
            )""")

    def _connect(self):
        return sqlite3.connect(self.path)

    def load(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT payload FROM orders ORDER BY order_no").fetchall()
        items = []
        for (payload,) in rows:
            item = json.loads(payload)
            item["result"] = QuoteResult(**item["result"])
            item.setdefault("color", "")
            item.setdefault("note", "")
            item.setdefault("created_at", "")
            item.setdefault("updated_at", item["created_at"])
            items.append(item)
        return items

    def save(self, item: dict) -> None:
        with self._connect() as db:
            stored = dict(item)
            stored["result"] = asdict(item["result"])
            db.execute("INSERT OR REPLACE INTO orders(order_no, payload) VALUES (?, ?)",
                       (item["order_no"], json.dumps(stored, ensure_ascii=False)))

    def delete(self, order_no: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM orders WHERE order_no = ?", (order_no,))

    def clear(self) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM orders")
