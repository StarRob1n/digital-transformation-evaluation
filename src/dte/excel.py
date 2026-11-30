"""Excel 读写：模板生成、模板解析、结果写出。

旧脚本把「读 Excel → 算 → 写 Excel → 弹窗」全塞在一个文件里，路径又是相对
``__file__`` 的两级目录，换台机器就断。这里把 IO 单独隔离：

* 读：容错地解析模板（列名允许 int / str 两种写法），缺列直接抛
  :class:`~dte.errors.TemplateError` 并说明缺哪张表、哪一列；
* 写：统一表头样式、冻结首行、按内容自适应列宽，长文本自动换行。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .dataset import Enterprise
from .errors import DataError, TemplateError
from .indicators import INDICATORS, Indicator
from .model import EvaluationData

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
_THIN = Side(style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

#: 列名 -> Excel 数字格式
_NUMBER_FORMATS: dict[str, str] = {
    "综合得分": "0.00",
    "技术基础": "0.00",
    "业务应用": "0.00",
    "组织管理": "0.00",
    "转型成效": "0.00",
    "短板得分": "0.00",
    "动态权重": "0.0000",
    "基准得分": "0.00",
    "均值": "0.00",
    "标准差": "0.00",
    "区间宽度": "0.00",
    "系数之和": "0.00",
    "下界": "0",
    "上界": "0",
}

#: 需要换行的长文本列
_WRAP_COLUMNS = {
    "指标含义",
    "推算依据",
    "详细说明",
    "建议数据来源",
    "下界来源",
    "上界来源",
}

_CJK_WIDTH = 2


def _display_width(text: object) -> int:
    """按中文字符占两格估算显示宽度。"""
    return sum(_CJK_WIDTH if ord(char) > 127 else 1 for char in str(text))


def _autosize(worksheet, frame: pd.DataFrame) -> None:
    for position, column in enumerate(frame.columns, start=1):
        width = _display_width(column) + 2
        for value in frame[column].head(400):
            if value is None:
                continue
            width = max(width, _display_width(value) + 2)
        letter = get_column_letter(position)
        worksheet.column_dimensions[letter].width = min(max(width, 9), 52)


def _style(worksheet, frame: pd.DataFrame) -> None:
    for position, column in enumerate(frame.columns, start=1):
        cell = worksheet.cell(row=1, column=position)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER

        number_format = _NUMBER_FORMATS.get(str(column))
        wrap = str(column) in _WRAP_COLUMNS
        for row in range(2, worksheet.max_row + 1):
            body = worksheet.cell(row=row, column=position)
            if number_format and isinstance(body.value, (int, float)):
                body.number_format = number_format
            body.alignment = Alignment(
                horizontal="left" if wrap else "center",
                vertical="top" if wrap else "center",
                wrap_text=wrap,
            )
    worksheet.freeze_panes = "B2" if len(frame.columns) > 6 else "A2"
    worksheet.row_dimensions[1].height = 28
    _autosize(worksheet, frame)


def write_workbook(
    path: str | Path,
    sheets: Mapping[str, Sequence[Mapping[str, object]] | pd.DataFrame],
    *,
    columns: Mapping[str, Sequence[str]] | None = None,
) -> Path:
    """把若干张表写进一个 xlsx，返回实际写入路径。"""
    target = Path(path)
    if target.suffix.lower() != ".xlsx":
        raise DataError(f"输出文件必须是 .xlsx：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)

    frames: dict[str, pd.DataFrame] = {}
    for sheet_name, payload in sheets.items():
        if isinstance(payload, pd.DataFrame):
            frame = payload.copy()
        else:
            rows = list(payload)
            names = list(columns.get(sheet_name, [])) if columns else []
            if not names:
                names = _union_columns(rows)
            frame = pd.DataFrame(rows, columns=names)
        frames[sheet_name] = frame

    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for sheet_name, frame in frames.items():
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
            _style(writer.sheets[sheet_name], frame)
    return target


def _union_columns(rows: Iterable[Mapping[str, object]]) -> list[str]:
    names: list[str] = []
    for row in rows:
        for key in row:
            if key not in names:
                names.append(key)
    return names


# --------------------------------------------------------------------------
# 读取
# --------------------------------------------------------------------------


def _sheet(path: Path, name: str) -> pd.DataFrame:
    try:
        return pd.read_excel(path, sheet_name=name)
    except ValueError as exc:  # 表不存在
        raise TemplateError(f"{path.name} 缺少工作表「{name}」") from exc


def _require(frame: pd.DataFrame, columns: Sequence[str], sheet: str) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise TemplateError(f"工作表「{sheet}」缺少列：{'、'.join(missing)}")


def _pick(frame: pd.DataFrame, name: str) -> pd.Series:
    """取列：兼容表头被 Excel 存成数字的情况。"""
    if name in frame.columns:
        return frame[name]
    try:
        numeric = int(name)
    except (TypeError, ValueError):
        raise TemplateError(f"缺少列「{name}」") from None
    if numeric in frame.columns:
        return frame[numeric]
    raise TemplateError(f"缺少列「{name}」")


def read_indicators(path: str | Path) -> tuple[Indicator, ...]:
    """读「指标体系」并重建 :class:`~dte.indicators.Indicator` 元组。"""
    path = Path(path)
    frame = _sheet(path, "指标体系")
    required = [
        "序号",
        "指标名称",
        "一级维度",
        "二级维度",
        "方向",
        "量纲",
        "下界",
        "下界来源",
        "上界",
        "上界来源",
        "是否门槛指标",
    ]
    _require(frame, required, "指标体系")

    known = {item.name: item for item in INDICATORS}
    indicators: list[Indicator] = []
    for _, row in frame.iterrows():
        name = str(row["指标名称"]).strip()
        base = known.get(name)
        indicators.append(
            Indicator(
                no=int(row["序号"]),
                name=name,
                dimension=str(row["一级维度"]).strip(),
                sub_dimension=str(row["二级维度"]).strip(),
                form_sub_dimension=base.form_sub_dimension if base else str(row["二级维度"]),
                direction=str(row["方向"]).strip() or "正向",
                unit=str(row["量纲"]).strip(),
                lower=float(row["下界"]),
                lower_source=str(row["下界来源"] or ""),
                upper=float(row["上界"]),
                upper_source=str(row["上界来源"] or ""),
                is_threshold=str(row["是否门槛指标"]).strip() == "是",
                meaning=base.meaning if base else "",
                suggested_source=base.suggested_source if base else "",
            )
        )
    indicators.sort(key=lambda item: item.no)
    return tuple(indicators)


def _stage_number(value: object) -> int:
    text = str(value).strip().upper()
    if text.startswith("L"):
        text = text[1:]
    try:
        return int(float(text))
    except (TypeError, ValueError):
        raise DataError(f"无法识别的阶段写法：{value!r}") from None


def read_enterprises(
    path: str | Path, sheet: str, *, include_weak: bool = False
) -> tuple[Enterprise, ...]:
    """读参考企业 / 案例企业矩阵。"""
    path = Path(path)
    frame = _sheet(path, sheet)
    required = ["企业编号", "企业名称", "对应阶段", "对应行业"]
    _require(frame, required, sheet)

    count = len(INDICATORS)
    enterprises: list[Enterprise] = []
    for row_index, row in frame.iterrows():
        values = [float(_pick(frame, str(i)).loc[row_index]) for i in range(1, count + 1)]
        weak = None
        if include_weak and "短板维度" in frame.columns:
            raw = row["短板维度"]
            weak = None if pd.isna(raw) or str(raw).strip() == "" else str(raw).strip()
        enterprises.append(
            Enterprise(
                code=str(row["企业编号"]).strip(),
                name=str(row["企业名称"]).strip(),
                stage=_stage_number(row["对应阶段"]),
                industry=str(row["对应行业"]).strip(),
                weak_dimension=weak,
                values=tuple(values),
            )
        )
    return tuple(enterprises)


def read_thresholds(path: str | Path) -> dict[int, dict[str, float]]:
    """读「阶段判定阈值」。"""
    path = Path(path)
    frame = _sheet(path, "阶段判定阈值")
    _require(frame, ["阶段", "阶段名称"], "阶段判定阈值")

    thresholds: dict[int, dict[str, float]] = {}
    for _, row in frame.iterrows():
        stage = _stage_number(row["阶段"])
        thresholds[stage] = {
            name: float(row[name]) for name in frame.columns if name in INDICATORS_BY_NAME
        }
    return thresholds


#: 指标名集合，供阈值表按列名过滤
INDICATORS_BY_NAME = {item.name for item in INDICATORS}


def read_adjustments(path: str | Path) -> dict[int, dict[str, float]]:
    """读「权重调节系数」。"""
    path = Path(path)
    frame = _sheet(path, "权重调节系数")
    _require(frame, ["阶段", "阶段名称"], "权重调节系数")

    from .indicators import DIMENSIONS

    adjustments: dict[int, dict[str, float]] = {}
    for _, row in frame.iterrows():
        stage = _stage_number(row["阶段"])
        adjustments[stage] = {
            dimension: float(row[dimension]) for dimension in DIMENSIONS if dimension in frame.columns
        }
    return adjustments


def load_paper_template(path: str | Path) -> EvaluationData:
    """把论文侧模板解析成 :class:`~dte.model.EvaluationData`。"""
    path = Path(path)
    if not path.exists():
        raise TemplateError(f"找不到数据文件：{path}")
    return EvaluationData(
        indicators=read_indicators(path),
        reference=read_enterprises(path, "参考企业数据"),
        cases=read_enterprises(path, "案例企业数据", include_weak=True),
        thresholds=read_thresholds(path),
        adjustments=read_adjustments(path),
    )


def read_enterprise_values(path: str | Path) -> tuple[list[float], list[str]]:
    """读企业侧「指标填写表」的 K 列，返回 ``(数值, 企业名称占位)``。"""
    path = Path(path)
    frame = _sheet(path, "指标填写表")
    _require(frame, ["指标名称", "填写值"], "指标填写表")

    values: list[float] = []
    blanks: list[str] = []
    for _, row in frame.iterrows():
        name = str(row["指标名称"]).strip()
        raw = row["填写值"]
        if pd.isna(raw) or str(raw).strip() == "":
            blanks.append(name)
            values.append(float("nan"))
            continue
        try:
            values.append(float(raw))
        except (TypeError, ValueError):
            raise DataError(f"指标「{name}」的填写值不是数字：{raw!r}") from None

    if blanks:
        raise DataError(
            f"还有 {len(blanks)} 项指标没填（如「{blanks[0]}」），请填满 36 项后再运行"
        )
    return values, []


def to_frame(rows: Sequence[Mapping[str, object]]) -> pd.DataFrame:
    """小工具：行字典列表转 DataFrame（测试与报告复用）。"""
    return pd.DataFrame(list(rows))


def write_results(
    path: str | Path,
    result,
    reports,
    *,
    tables: Callable[[object, Sequence[object]], dict[str, list[dict[str, object]]]] | None = None,
    include_sensitivity: bool = True,
) -> Path:
    """写结果工作簿（模型结果 / 验证结果共用四张表）。

    ``include_sensitivity=False`` 时不写「敏感性分析」表，用于快速出分或
    CI 里的轻量回归。
    """
    from .tables import SHEET_SENSITIVITY, result_tables

    builder = tables or result_tables
    sheets = builder(result, reports)
    if not include_sensitivity:
        sheets.pop(SHEET_SENSITIVITY, None)
    return write_workbook(path, sheets)
