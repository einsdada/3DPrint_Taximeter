"""Load and persist material profiles from the data directory."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..domain.pricing import PROFILE_FIELD_LABELS
from .config import load_json, save_json


def load_template_defaults(template_path: Path) -> dict[str, dict[str, str]]:
    """Load the JSONC template, which is the single source of default profiles."""
    path = Path(template_path)
    try:
        content = path.read_text(encoding="utf-8")
        content = re.sub(r"(?m)^\s*//.*$", "", content)
        stored = json.loads(content)
        if not isinstance(stored, dict) or not stored:
            raise ValueError("模板内容为空或格式不正确")
        profiles = {
            str(name): {key: str(value) for key, value in values.items()}
            for name, values in stored.items()
            if isinstance(name, str) and name.strip() and isinstance(values, dict)
        }
        if not profiles:
            raise ValueError("模板内容为空或格式不正确")
        for name, profile in profiles.items():
            missing = set(PROFILE_FIELD_LABELS) - set(profile)
            if missing:
                raise ValueError(f"{name} 缺少字段：{', '.join(sorted(missing))}")
    except (OSError, ValueError) as error:
        raise RuntimeError(f"无法加载默认耗材参数模板：{path}（{error}）") from error
    return profiles


class ProfileRepository:
    """Own material-profile defaults and local JSON persistence."""

    def __init__(self, config_path: Path, template_path: Path):
        self.config_path = Path(config_path)
        self.template_path = Path(template_path)
        self.default_profiles = load_template_defaults(self.template_path)
        self.load_error: str | None = None

    def normalize_profile(self, profile: dict[str, object]) -> dict[str, str]:
        template = next(iter(self.default_profiles.values()))
        return {key: str(profile.get(key, default)) for key, default in template.items()}

    def _read_local(self, path: Path) -> dict[str, dict[str, str]]:
        stored = load_json(path)
        if not isinstance(stored, dict) or not stored:
            raise ValueError("配置内容为空或格式不正确")
        profiles = {
            str(name): self.normalize_profile(values)
            for name, values in stored.items()
            if isinstance(name, str) and name.strip() and isinstance(values, dict)
        }
        if not profiles:
            raise ValueError("配置内容为空或格式不正确")
        return profiles

    def load(self) -> tuple[dict[str, dict[str, str]], str | None, bool]:
        """Return ``(profiles, load_error, needs_initialization)``."""
        self.load_error = None
        local_exists = self.config_path.exists()
        if local_exists:
            try:
                return self._read_local(self.config_path), None, False
            except (OSError, ValueError) as error:
                # Do not overwrite a damaged local file at startup.
                self.load_error = str(error)
        profiles = {name: values.copy() for name, values in self.default_profiles.items()}
        return profiles, self.load_error, not local_exists

    def save(self, profiles: dict[str, dict[str, str]]) -> None:
        save_json(self.config_path, profiles)
