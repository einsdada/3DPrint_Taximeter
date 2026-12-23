import tkinter as tk
from tkinter import ttk
import json
import re
from pathlib import Path
from ...domain.pricing import CONFIG_PATH, CONFIG_TEMPLATE_PATH, PROFILE_DEFAULTS


class ProfileDialogsMixin:
    def _save_profile(self, *_: object) -> None:
        if not self._loading_profile:
            self.profiles[self.edit_material.get()] = {key: variable.get() for key, variable in self.profile_vars.items()}
            self._persist_profiles()

    def _load_profile(self, *_: object) -> None:
        self._loading_profile = True
        for key, variable in self.profile_vars.items():
            variable.set(self.profiles[self.edit_material.get()][key])
        self._loading_profile = False

    @staticmethod
    def _normalize_profile(profile: dict[str, object]) -> dict[str, str]:
        template = next(iter(PROFILE_DEFAULTS.values()))
        return {key: str(profile.get(key, default)) for key, default in template.items()}

    def _load_profiles(self) -> dict[str, dict[str, str]]:
        # 优先读取用户本机配置；首次运行时再从带中文注释的模板读取默认值。
        for path, is_template in ((CONFIG_PATH, False), (CONFIG_TEMPLATE_PATH, True)):
            if not path.exists():
                continue
            try:
                with path.open("r", encoding="utf-8") as file:
                    content = file.read()
                if is_template:
                    # 模板使用 JSONC；当前模板的注释均为独立的 // 行。
                    content = re.sub(r"(?m)^\s*//.*$", "", content)
                stored_profiles = json.loads(content)
                if not isinstance(stored_profiles, dict) or not stored_profiles:
                    raise ValueError("配置内容为空或格式不正确")
                profiles = {
                    str(name): self._normalize_profile(values)
                    for name, values in stored_profiles.items()
                    if isinstance(name, str) and name.strip() and isinstance(values, dict)
                }
                if profiles:
                    return profiles
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        return {name: values.copy() for name, values in PROFILE_DEFAULTS.items()}

    def _persist_profiles(self) -> None:
        try:
            temporary_path = CONFIG_PATH.with_suffix(".tmp")
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump(self.profiles, file, ensure_ascii=False, indent=2)
            temporary_path.replace(CONFIG_PATH)
        except OSError:
            # 保存失败时保留内存中的数据，避免输入过程被中断。
            pass

    def _refresh_material_options(self) -> None:
        materials = tuple(self.profiles)
        self.order_material_combo.configure(values=materials)
        self.edit_material_combo.configure(values=materials)

    def _new_material_name(self, title: str) -> str | None:
        name = self.ask_centered_text(title, "耗材名称：")
        if name is None:
            return None
        name = name.strip()
        if not name:
            self.show_centered_alert("名称无效", "耗材名称不能为空。")
            return None
        if name in self.profiles:
            self.show_centered_alert("名称重复", f"“{name}”已经存在。")
            return None
        return name

    def _add_material(self) -> None:
        name = self._new_material_name("新增耗材")
        if not name:
            return
        self.profiles[name] = self._normalize_profile(PROFILE_DEFAULTS["PLA"])
        self._refresh_material_options()
        self.edit_material.set(name)
        self.order_material.set(name)
        self._persist_profiles()

    def _copy_material(self) -> None:
        name = self._new_material_name("复制当前耗材配置")
        if not name:
            return
        self.profiles[name] = self.profiles[self.edit_material.get()].copy()
        self._refresh_material_options()
        self.edit_material.set(name)
        self.order_material.set(name)
        self._persist_profiles()

    def _delete_material(self) -> None:
        if len(self.profiles) == 1:
            self.show_centered_alert("无法删除", "至少需要保留一种耗材配置。")
            return
        name = self.edit_material.get()
        if not self.ask_centered_confirm("删除耗材", f"确定删除“{name}”及其全部参数吗？"):
            return
        del self.profiles[name]
        replacement = next(iter(self.profiles))
        self._refresh_material_options()
        self.edit_material.set(replacement)
        if self.order_material.get() == name:
            self.order_material.set(replacement)
        self._persist_profiles()
