from ...domain.pricing import validate_profile


class ProfileDialogsMixin:
    def _save_profile(self, *_: object) -> None:
        if self._loading_profile:
            return
        candidate = {key: variable.get() for key, variable in self.profile_vars.items()}
        try:
            validate_profile(self._numbers(candidate, "请填写完整的耗材参数。"))
        except ValueError as error:
            self._set_profile_validation_error(str(error))
            return
        self._set_profile_validation_error(None)
        self.profiles[self.edit_material.get()] = candidate
        self._schedule_profile_save()
        self._invalidate_quote()

    def _set_profile_validation_error(self, message: str | None) -> None:
        self._profile_input_error = message
        notice = getattr(self, "profile_validation_notice", None)
        if notice is not None:
            notice.set(f"参数无效：{message}" if message else "")

    def _load_profile(self, *_: object) -> None:
        self._loading_profile = True
        try:
            for key, variable in self.profile_vars.items():
                variable.set(self.profiles[self.edit_material.get()][key])
        finally:
            self._loading_profile = False
        self._set_profile_validation_error(None)

    def _load_profiles(self) -> dict[str, dict[str, str]]:
        profiles, error, needs_initialization = self.profile_repository.load()
        self._profile_load_error = error
        self._profiles_need_initialization = needs_initialization
        return profiles

    def _persist_profiles(self) -> bool:
        try:
            self.profile_repository.save(self.profiles)
        except OSError as error:
            self._profile_save_error = str(error)
            return False
        self._profile_save_error = None
        self._profiles_need_initialization = False
        return True

    def _save_profiles(self) -> bool:
        if self._persist_profiles():
            self._profile_save_error_shown = False
            return True
        if not getattr(self, "_profile_save_error_shown", False):
            self._profile_save_error_shown = True
            self.show_centered_alert(
                "保存失败",
                f"耗材参数未能写入 {self.profile_repository.config_path}：{self._profile_save_error}\n"
                "本次修改只在当前运行中生效。",
            )
        return False

    def _schedule_profile_save(self) -> None:
        pending = getattr(self, "_profile_save_job", None)
        if pending is not None:
            self.after_cancel(pending)
        self._profile_save_job = self.after(300, self._flush_profile_save)

    def _flush_profile_save(self) -> None:
        self._profile_save_job = None
        self._save_profiles()

    def _flush_pending_profile_save(self) -> None:
        pending = getattr(self, "_profile_save_job", None)
        if pending is not None:
            self.after_cancel(pending)
            self._profile_save_job = None
            self._save_profiles()

    def _cancel_pending_profile_save(self) -> None:
        pending = getattr(self, "_profile_save_job", None)
        if pending is not None:
            self.after_cancel(pending)
            self._profile_save_job = None

    def _save_profiles_now(self) -> None:
        self._cancel_pending_profile_save()
        self._save_profiles()

    def _refresh_material_options(self) -> None:
        materials = tuple(self.profiles)
        self.order_material_combo.configure(values=materials)
        self.edit_material_combo.configure(values=materials)
        statistics_combo = getattr(self, "statistics_material_combo", None)
        if statistics_combo is not None:
            values = ("全部耗材", *materials)
            statistics_combo.configure(values=values)
            if self.statistics_material_filter.get() not in values:
                self.statistics_material_filter.set("全部耗材")
            self._refresh_statistics()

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
        self.profiles[name] = self.profile_repository.default_profiles["PLA"].copy()
        self._refresh_material_options()
        self.edit_material.set(name)
        self.order_material.set(name)
        self._save_profiles_now()

    def _copy_material(self) -> None:
        name = self._new_material_name("复制当前耗材配置")
        if not name:
            return
        self.profiles[name] = self.profiles[self.edit_material.get()].copy()
        self._refresh_material_options()
        self.edit_material.set(name)
        self.order_material.set(name)
        self._save_profiles_now()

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
        self._save_profiles_now()
