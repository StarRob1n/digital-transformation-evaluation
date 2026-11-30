"""把模型对象翻译成「工作表」级的数据结构。

这一层只产出 ``list[dict]``，不碰 openpyxl：既方便单测，也让同一个表格定义
可以同时喂给 Excel、Markdown 和 GitHub Pages。列顺序由 :func:`columns_of` 统一
决定，写表时按它排，避免 pandas 因字典键顺序变化而抖动。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from .comparison import flat_rows
from .dataset import Enterprise, provenance_of
from .indicators import DIMENSIONS, Indicator
from .model import (
    EvaluationData,
    EvaluationResult,
    adjustment_rows,
    stage_threshold_rows,
)
from .sensitivity import SensitivityReport

#: 六张模板工作表的名字（论文侧）
SHEET_INDICATORS = "指标体系"
SHEET_REFERENCE = "参考企业数据"
SHEET_CASES = "案例企业数据"
SHEET_THRESHOLDS = "阶段判定阈值"
SHEET_ADJUSTMENTS = "权重调节系数"
SHEET_TRACKING = "数据来源追踪"

#: 五张模板工作表的名字（企业侧）
SHEET_FORM = "指标填写表"
SHEET_INSTRUCTIONS = "填写说明"
SHEET_REF_DATA = "参考数据"
SHEET_FORM_THRESHOLDS = "权重参数_阈值"
SHEET_FORM_ADJUSTMENTS = "权重参数_调节"

#: 结果工作簿的四张表
SHEET_SUMMARY = "评价结果汇总"
SHEET_WEIGHTS = "维度权重"
SHEET_COMPARISON = "三方案对比"
SHEET_SENSITIVITY = "敏感性分析"


def columns_of(rows: Sequence[Mapping[str, object]]) -> list[str]:
    """按首次出现顺序收集列名，保持稳定。"""
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return columns


# --------------------------------------------------------------------------
# 论文侧模板
# --------------------------------------------------------------------------


def indicator_rows(indicators: Sequence[Indicator]) -> list[dict[str, object]]:
    """「指标体系」：36 行，含上下界与依据。"""
    return [
        {
            "序号": item.no,
            "指标名称": item.name,
            "一级维度": item.dimension,
            "二级维度": item.sub_dimension,
            "方向": item.direction,
            "量纲": item.unit,
            "下界": item.lower,
            "下界来源": item.lower_source,
            "上界": item.upper,
            "上界来源": item.upper_source,
            "是否门槛指标": "是" if item.is_threshold else "否",
        }
        for item in indicators
    ]


def matrix_rows(
    enterprises: Iterable[Enterprise], *, include_weak: bool = False
) -> list[dict[str, object]]:
    """「参考企业数据」/「案例企业数据」：一行一家，列名 1–36。"""
    rows: list[dict[str, object]] = []
    for enterprise in enterprises:
        row: dict[str, object] = {
            "企业编号": enterprise.code,
            "企业名称": enterprise.name,
            "对应阶段": f"L{enterprise.stage}",
            "对应行业": enterprise.industry,
        }
        if include_weak:
            row["短板维度"] = enterprise.weak_dimension or ""
        for index, value in enumerate(enterprise.values, start=1):
            row[str(index)] = value
        rows.append(row)
    return rows


def tracking_rows(data: EvaluationData | None = None) -> list[dict[str, object]]:
    """「数据来源追踪」：324 行，指标值直接取数，依据不再内嵌数值。

    旧版的依据文本里拼了「；取值82」，并在案例企业首行塞短板维度，导致 A/B/C
    三家的指标值整体错位一格。这里把「值」与「依据」彻底分开：值来自数据，
    依据来自来源表，改数据不会让文字失真。
    """
    data = data or EvaluationData()
    rows: list[dict[str, object]] = []
    for enterprise in data.matrix:
        for item, value in zip(data.indicators, enterprise.values):
            basis, reference = provenance_of(enterprise.code, item.index)
            rows.append(
                {
                    "企业编号": enterprise.code,
                    "企业名称": enterprise.name,
                    "指标序号": item.no,
                    "指标名称": item.name,
                    "指标值": _as_number(value),
                    "推算依据": basis,
                    "参考文献": reference,
                }
            )
    return rows


def _as_number(value: float) -> float | int:
    """整数就写成整数，避免 Excel 里出现 95.0 这种观感。"""
    number = float(value)
    return int(number) if number.is_integer() else number


def threshold_table(data: EvaluationData | None = None) -> list[dict[str, object]]:
    """「阶段判定阈值」：L2–L5 共 4 行。"""
    return stage_threshold_rows(data)


def adjustment_table(data: EvaluationData | None = None) -> list[dict[str, object]]:
    """「权重调节系数」：L1–L5 共 5 行，末列为和值校验。"""
    return adjustment_rows(data)


# --------------------------------------------------------------------------
# 企业侧模板
# --------------------------------------------------------------------------


def form_rows(
    indicators: Sequence[Indicator] | None = None,
    values: Sequence[float] | None = None,
) -> list[dict[str, object]]:
    """「指标填写表」：企业只填「填写值」一列。"""
    from .indicators import INDICATORS

    indicators = indicators or INDICATORS
    rows: list[dict[str, object]] = []
    for index, item in enumerate(indicators):
        filled = ""
        if values is not None and index < len(values):
            filled = values[index]
        rows.append(
            {
                "序号": item.no,
                "一级维度": item.dimension,
                "二级维度": item.form_sub_dimension,
                "指标名称": item.name,
                "量纲": item.unit,
                "方向": item.direction,
                "下界": item.lower,
                "上界": item.upper,
                "指标含义": item.meaning,
                "门槛指标": "是" if item.is_threshold else "否",
                "填写值": filled,
                "建议数据来源": item.suggested_source,
            }
        )
    return rows


#: 「填写说明」九条正文；第 5 条列号与第 8 条命令名相对旧版已修正
_INSTRUCTION_BODY: tuple[tuple[str, str], ...] = (
    (
        "1. 模板用途",
        "本模板用于将贵企业的数字化转型数据导入论文《制造业企业数字化转型评价方法研究》"
        "的评价模型，自动输出转型阶段判定、综合得分和优化建议。",
    ),
    (
        "2. 填写位置",
        "仅需填写【指标填写表】工作表中的【填写值】一列（K列）。其余列请勿修改。",
    ),
    (
        "3. 数据格式",
        "百分比类指标：填入纯数字，不含百分号。例如设备联网率为65%，则填 65。\n"
        "1-5分制指标：自评打分，保留一位小数，如 3.5。",
    ),
    (
        "4. 门槛指标提醒",
        "标有「是」的5项为关键门槛指标，直接决定贵企业的转型阶段判定。"
        "请在填写时特别注意数据准确性。\n"
        "⭐ 设备联网率(%) [指标1]、ERP系统覆盖率(%) [指标4]、MES系统部署率(%) [指标5]、"
        "数据分析应用率(%) [指标8]、数字化专业人才占比(%) [指标19]",
    ),
    (
        "5. 上下界校验",
        # 旧版写作「见F/G列」有误：下界在 G 列、上界在 H 列
        "每项指标设有上下界（见G/H列），超出范围的值将被截断。"
        "模型基于该上下界进行极差标准化。\n"
        "请确保数据在有效范围内，以保证评价准确性。",
    ),
    (
        "6. 1-5分制指标说明",
        "以下指标采用1-5分制自评（1=极弱/5=卓越）：指标9、21、22、23、25、26。\n"
        "建议参考：1分=几乎无、2分=初步有、3分=基本具备、4分=较完善、5分=行业领先。",
    ),
    (
        "7. 数据真实性",
        "模型输出结果的质量取决于数据质量。请尽量使用来自系统报表、财务数据、"
        "HR记录等客观来源的数据。",
    ),
    (
        "8. 填写完成后",
        # 旧版写的「模拟验证.py」早已不存在，改为当前真实命令
        "保存此Excel文件后，在项目根目录运行：\n"
        "    python -m dte verify --enterprise 企业验证数据模板.xlsx\n"
        "即可获得评价结果。",
    ),
    (
        "9. 遇到问题",
        "联系方式见论文封面。",
    ),
)


def instruction_rows() -> list[dict[str, object]]:
    """「填写说明」：9 行两列。"""
    return [{"说明条目": title, "详细说明": body} for title, body in _INSTRUCTION_BODY]


# --------------------------------------------------------------------------
# 结果工作簿
# --------------------------------------------------------------------------


def summary_rows(result: EvaluationResult) -> list[dict[str, object]]:
    """「评价结果汇总」：一家企业一行。"""
    rows: list[dict[str, object]] = []
    for item in result.companies:
        rows.append(
            {
                "企业": item.name,
                "转型阶段": item.stage_name,
                "综合得分": item.score,
                "技术基础": item.dimension_scores.get("技术基础", ""),
                "业务应用": item.dimension_scores.get("业务应用", ""),
                "组织管理": item.dimension_scores.get("组织管理", ""),
                "转型成效": item.dimension_scores.get("转型成效", ""),
                "优势维度": item.strong_dimension,
                "短板维度": item.weak_dimension,
            }
        )
    return rows


def weight_rows(result: EvaluationResult) -> list[dict[str, object]]:
    """「维度权重」：企业 × 维度 的 3×4 长表。"""
    rows: list[dict[str, object]] = []
    for item in result.companies:
        for dimension in DIMENSIONS:
            rows.append(
                {
                    "企业": item.name,
                    "维度": dimension,
                    "动态权重": item.dimension_weights.get(dimension, ""),
                }
            )
    return rows


def result_tables(
    result: EvaluationResult, reports: Sequence[SensitivityReport]
) -> dict[str, list[dict[str, object]]]:
    """结果工作簿四张表，按写入顺序返回。"""
    return {
        SHEET_SUMMARY: summary_rows(result),
        SHEET_WEIGHTS: weight_rows(result),
        SHEET_COMPARISON: flat_rows(result),
        SHEET_SENSITIVITY: [report.as_row() for report in reports],
    }


def threshold_summary_rows(result: EvaluationResult) -> list[dict[str, object]]:
    """报告用：每家企业命中的门槛指标与刚够级的阈值，便于解释阶段判定。"""
    rows: list[dict[str, object]] = []
    for item in result.companies:
        rows.append(
            {
                "企业": item.name,
                "阶段": item.stage_name,
                "综合得分": item.score,
                "短板维度": item.weak_dimension,
                "短板得分": item.dimension_scores.get(item.weak_dimension, ""),
            }
        )
    return rows


__all__ = [
    "SHEET_ADJUSTMENTS",
    "SHEET_CASES",
    "SHEET_COMPARISON",
    "SHEET_FORM",
    "SHEET_FORM_ADJUSTMENTS",
    "SHEET_FORM_THRESHOLDS",
    "SHEET_INDICATORS",
    "SHEET_INSTRUCTIONS",
    "SHEET_REFERENCE",
    "SHEET_REF_DATA",
    "SHEET_SENSITIVITY",
    "SHEET_SUMMARY",
    "SHEET_THRESHOLDS",
    "SHEET_TRACKING",
    "SHEET_WEIGHTS",
    "adjustment_table",
    "columns_of",
    "form_rows",
    "indicator_rows",
    "instruction_rows",
    "matrix_rows",
    "result_tables",
    "stage_threshold_rows",
    "summary_rows",
    "threshold_summary_rows",
    "threshold_table",
    "tracking_rows",
    "weight_rows",
]
