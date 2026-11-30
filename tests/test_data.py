"""数据模型与工作簿表结构测试（对应论文附录 A / 附录 C 的表头契约）。"""

from __future__ import annotations

import pytest

from dte import (
    CASE_ENTERPRISES,
    DIMENSIONS,
    INDICATORS,
    PROVENANCE,
    PROVENANCE_OVERRIDES,
    REFERENCE_ENTERPRISES,
    SAMPLE_FORM_NAME,
    SAMPLE_FORM_VALUES,
    all_enterprises,
    provenance_of,
)
from dte.tables import (
    adjustment_table,
    columns_of,
    form_rows,
    indicator_rows,
    instruction_rows,
    matrix_rows,
    threshold_table,
    tracking_rows,
)


def test_indicators_match_paper_appendix():
    assert len(INDICATORS) == 36
    rows = indicator_rows(INDICATORS)
    assert columns_of(rows) == [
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
    assert [row["序号"] for row in rows] == list(range(1, 37))
    assert {row["一级维度"] for row in rows} == set(DIMENSIONS)
    assert all(row["方向"] == "正向" for row in rows)
    assert sum(1 for row in rows if row["是否门槛指标"] == "是") == 5


def test_reference_and_case_counts():
    assert len(REFERENCE_ENTERPRISES) == 6
    assert [item.code for item in REFERENCE_ENTERPRISES] == [
        "R1",
        "R2",
        "R3",
        "R4",
        "R5",
        "R6",
    ]
    assert len(CASE_ENTERPRISES) == 3
    assert all(len(item.values) == 36 for item in all_enterprises())
    assert all(item.weak_dimension for item in CASE_ENTERPRISES)


def test_reference_matrix_columns():
    rows = matrix_rows(REFERENCE_ENTERPRISES)
    assert columns_of(rows) == [
        "企业编号",
        "企业名称",
        "对应阶段",
        "对应行业",
        *[str(index) for index in range(1, 37)],
    ]
    case_rows = matrix_rows(CASE_ENTERPRISES, include_weak=True)
    assert columns_of(case_rows)[:5] == ["企业编号", "企业名称", "对应阶段", "对应行业", "短板维度"]


def test_tracking_rows_have_no_embedded_value():
    """修复后的追踪表：依据文本不再拼「；取值 X」，也不再把短板维度塞进指标值。"""
    rows = tracking_rows()
    assert len(rows) == 9 * 36
    assert columns_of(rows) == [
        "企业编号",
        "企业名称",
        "指标序号",
        "指标名称",
        "指标值",
        "推算依据",
        "参考文献",
    ]
    for row in rows:
        assert "取值" not in str(row["推算依据"])
        assert isinstance(row["指标值"], (int, float))


@pytest.mark.parametrize("enterprise", CASE_ENTERPRISES, ids=[item.code for item in CASE_ENTERPRISES])
def test_tracking_rows_align_with_case_values(enterprise):
    """编号 1 的指标值就是该企业第 1 个指标值，不再整体错位一格。"""
    rows = [row for row in tracking_rows() if row["企业编号"] == enterprise.code]
    assert [row["指标序号"] for row in rows] == list(range(1, 37))
    assert [row["指标值"] for row in rows] == [
        pytest.approx(value) for value in enterprise.values
    ]


def test_provenance_covers_every_company_indicator():
    for enterprise in all_enterprises():
        for index in range(36):
            basis, reference = provenance_of(enterprise.code, index)
            assert basis.strip() and reference.strip()


def test_provenance_majority_defaults_and_overrides():
    assert set(PROVENANCE) == {
        "R1", "R2", "R3", "R4", "R5", "R6", "A", "B", "C",
    }
    assert all(len(table) == 4 for table in PROVENANCE.values())
    assert PROVENANCE_OVERRIDES  # 指标级例外仍然保留


def test_threshold_and_adjustment_tables():
    thresholds = threshold_table()
    assert len(thresholds) == 4
    assert columns_of(thresholds)[:2] == ["阶段", "阶段名称"]
    assert len(columns_of(thresholds)) == 7

    adjustments = adjustment_table()
    assert len(adjustments) == 5
    assert columns_of(adjustments) == ["阶段", "阶段名称", *DIMENSIONS, "系数之和"]
    assert all(row["系数之和"] == pytest.approx(0.0, abs=1e-9) for row in adjustments)


def test_form_rows_blank_values_and_legacy_columns():
    rows = form_rows()
    assert len(rows) == 36
    assert columns_of(rows) == [
        "序号",
        "一级维度",
        "二级维度",
        "指标名称",
        "量纲",
        "方向",
        "下界",
        "上界",
        "指标含义",
        "门槛指标",
        "填写值",
        "建议数据来源",
    ]
    assert all(row["填写值"] == "" for row in rows)
    filled = form_rows(values=[1.0] * 36)
    assert all(row["填写值"] == 1.0 for row in filled)


def test_instruction_rows_fix_two_known_typos():
    rows = instruction_rows()
    assert len(rows) == 9
    text = "\n".join(f"{row['说明条目']} {row['详细说明']}" for row in rows)
    assert "见G/H列" in text
    assert "见F/G列" not in text
    assert "--enterprise 企业验证数据模板.xlsx" in text
    assert "模拟验证.py" not in text


def test_sample_form_values_cover_all_indicators():
    """--sample 用的示例填报值必须覆盖全部指标，且落在各自的上下界内。"""
    assert SAMPLE_FORM_NAME
    assert len(SAMPLE_FORM_VALUES) == len(INDICATORS)
    for item, value in zip(INDICATORS, SAMPLE_FORM_VALUES):
        assert item.lower <= value <= item.upper, item.name
