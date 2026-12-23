"""Calendar dialog used by the statistics date-range filter."""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import date
import tkinter as tk
from tkinter import ttk


class DatePickerDialog:
    def __init__(
        self,
        parent,
        target: tk.StringVar,
        selected: date,
        on_change: Callable[[], None],
    ):
        self.parent = parent
        self.target = target
        self.on_change = on_change
        self.today_value = date.today()
        self.current = [selected.year, selected.month]
        self.year_value = tk.StringVar(value=str(selected.year))
        self.month_value = tk.StringVar(value=str(selected.month))

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("选择日期")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())

        self._build_header()
        self.calendar_frame = ttk.Frame(self.dialog, padding=(10, 4, 10, 10))
        self.calendar_frame.pack()
        self._build_footer()
        self._render()
        parent.center_child_window(self.dialog)

    def _build_header(self) -> None:
        header = ttk.Frame(self.dialog, padding=(10, 10, 10, 4))
        header.pack(fill="x")
        ttk.Button(header, text="‹", width=3, command=lambda: self._change_month(-1)).pack(side="left")
        year_combo = ttk.Combobox(
            header, textvariable=self.year_value, values=tuple(range(2000, 2101)), state="readonly", width=6
        )
        year_combo.pack(side="left", padx=(8, 4))
        ttk.Label(header, text="年").pack(side="left")
        month_combo = ttk.Combobox(
            header, textvariable=self.month_value, values=tuple(range(1, 13)), state="readonly", width=4
        )
        month_combo.pack(side="left", padx=(8, 4))
        ttk.Label(header, text="月").pack(side="left", padx=(0, 8))
        ttk.Button(header, text="›", width=3, command=lambda: self._change_month(1)).pack(side="right")
        year_combo.bind("<<ComboboxSelected>>", self._select_year_month)
        month_combo.bind("<<ComboboxSelected>>", self._select_year_month)

    def _build_footer(self) -> None:
        footer = ttk.Frame(self.dialog, padding=(10, 0, 10, 10))
        footer.pack(fill="x")
        ttk.Label(footer, text=f"今天：{self.today_value.isoformat()}", style="Hint.TLabel").pack(side="left")
        ttk.Button(footer, text="选择今天", command=self._select_today).pack(side="right")

    def _choose(self, day: int) -> None:
        self.target.set(date(self.current[0], self.current[1], day).isoformat())
        self.dialog.destroy()
        self.on_change()

    def _select_today(self) -> None:
        self.target.set(self.today_value.isoformat())
        self.dialog.destroy()
        self.on_change()

    def _change_month(self, offset: int) -> None:
        month = self.current[1] + offset
        self.current[0] += (month - 1) // 12
        self.current[1] = (month - 1) % 12 + 1
        self._render()

    def _select_year_month(self, _event=None) -> None:
        self.current[0] = int(self.year_value.get())
        self.current[1] = int(self.month_value.get())
        self._render()

    def _render(self) -> None:
        for widget in self.calendar_frame.winfo_children():
            widget.destroy()
        self.year_value.set(str(self.current[0]))
        self.month_value.set(str(self.current[1]))
        for column, title in enumerate(("一", "二", "三", "四", "五", "六", "日")):
            ttk.Label(self.calendar_frame, text=title, width=4, anchor="center").grid(
                row=0, column=column, pady=(0, 4)
            )
        for row, week in enumerate(calendar.monthcalendar(self.current[0], self.current[1]), 1):
            for column, day in enumerate(week):
                if not day:
                    continue
                is_today = (
                    self.current[0] == self.today_value.year
                    and self.current[1] == self.today_value.month
                    and day == self.today_value.day
                )
                button_text = f"[{day}]" if is_today else str(day)
                ttk.Button(
                    self.calendar_frame,
                    text=button_text,
                    width=3,
                    command=lambda value=day: self._choose(value),
                ).grid(row=row, column=column, padx=1, pady=1)
