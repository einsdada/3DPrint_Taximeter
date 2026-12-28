"""填充率与打印质量的取值规则、默认值和显示标签。"""

from math import isfinite

INFILL_MIN_PERCENT = 0
INFILL_MAX_PERCENT = 100
DEFAULT_INFILL_PERCENT = 15

# 参考 Bambu Studio 新款机型 0.4mm 喷嘴的打印质量预设：层高 + 质量名称。
PRINT_QUALITY_OPTIONS: tuple[tuple[str, float, str], ...] = (
    ("high_008", 0.08, "0.08mm 高质量"),
    ("high_012", 0.12, "0.12mm 高质量"),
    ("high_016", 0.16, "0.16mm 高质量"),
    ("standard_016", 0.16, "0.16mm 标准"),
    ("high_020", 0.20, "0.20mm 高质量"),
    ("standard_020", 0.20, "0.20mm 标准"),
    ("standard_024", 0.24, "0.24mm 标准"),
)
DEFAULT_PRINT_QUALITY = "high_020"

PRINT_QUALITY_LABELS = {code: label for code, _layer, label in PRINT_QUALITY_OPTIONS}
PRINT_QUALITY_LAYER_HEIGHTS = {code: layer for code, layer, _label in PRINT_QUALITY_OPTIONS}
PRINT_QUALITY_BY_LABEL = {label: code for code, _layer, label in PRINT_QUALITY_OPTIONS}
PRINT_QUALITY_RANKS = {
    code: rank for rank, (code, _layer, _label) in enumerate(PRINT_QUALITY_OPTIONS)
}
# 兼容此前版本记录的质量代码，编辑时映射到最接近的新选项。
PRINT_QUALITY_ALIASES = {
    "ultra": "high_008",
    "extra_fine": "high_008",
    "fine": "high_012",
    "optimal": "high_016",
    "standard": "standard_020",
    "draft": "standard_024",
    "extra_draft": "standard_024",
}


def parse_infill_percent(text: str) -> int:
    text = text.strip()
    if not text:
        raise ValueError("请填写填充率。")
    try:
        number = float(text)
    except ValueError as error:
        raise ValueError("填充率必须是 0 到 100 之间的整数。") from error
    if (
        not isfinite(number)
        or not number.is_integer()
        or not INFILL_MIN_PERCENT <= number <= INFILL_MAX_PERCENT
    ):
        raise ValueError("填充率必须是 0 到 100 之间的整数。")
    return int(number)


def infill_input_value(value: object) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
        if float(value).is_integer():
            return str(int(value))
        return str(value)
    return str(DEFAULT_INFILL_PERCENT)


def normalize_print_quality(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    code = PRINT_QUALITY_ALIASES.get(value, value)
    return code if code in PRINT_QUALITY_LABELS else None


def format_infill(value: object) -> str:
    if value is None or value == "":
        return "未记录"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value}%"


def format_print_quality(value: object) -> str:
    if value is None or value == "":
        return "未记录"
    code = normalize_print_quality(value)
    if code is not None:
        return PRINT_QUALITY_LABELS[code]
    return str(value)


def infill_sort_value(value: object) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return -1.0


def print_quality_sort_value(value: object) -> int:
    code = normalize_print_quality(value)
    if code is None:
        return -1
    return PRINT_QUALITY_RANKS[code]
