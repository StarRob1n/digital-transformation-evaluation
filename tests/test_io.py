"""Excel 读写测试：模板往返、结果工作簿结构、企业填报数据解析。"""

from __future__ import annotations

from pathlib import Path

import pytest

from dte import (
    CASE_ENTERPRISES,
    DIMENSIONS,
    REFERENCE_ENTERPRISES,
    DataError,
    EvaluationData,
    TemplateError,
    evaluate,
    load_paper_template,
    read_enterprise_values,
    read_enterprises,
    read_indicators,
    write_results,
    write_workbook,
)
from dte.excel import read_adjustments, read_thresholds, to_frame
from dte.sensitivity import analyze_all
from dte.tables import (
    SHEET_ADJUSTMENTS,
    SHEET_CASES,
    SHEET_COMPARISON,
    SHEET_FORM,
    SHEET_FORM_ADJUSTMENTS,
    SHEET_FORM_THRESHOLDS,
    SHEET_INDICATORS,
    SHEET_INSTRUCTIONS,
    SHEET_REF_DATA,
    SHEET_REFERENCE,
    SHEET_SENSITIVITY,
    SHEET_SUMMARY,
    SHEET_THRESHOLDS,
    SHEET_TRACKING,
    SHEET_WEIGHTS,
    adjustment_table,
    form_rows,
    indicator_rows,
    instruction_rows,
    matrix_rows,
    threshold_table,
    tracking_rows,
)


@pytest.fixture()
def paper_template(tmp_path: Path) -> Path:
    path = tmp_path / "评价数据模板.xlsx"
    write_workbook(
        path,
        {
            SHEET_INDICATORS: indicator_rows(EvaluationData().indicators),
            SHEET_REFERENCE: matrix_rows(REFERENCE_ENTERPRISES),
            SHEET_CASES: matrix_rows(CASE_ENTERPRISES, include_weak=True),
            SHEET_THRESHOLDS: threshold_table(),
            SHEET_ADJUSTMENTS: adjustment_table(),
            SHEET_TRACKING: tracking_rows(),
        },
    )
    return path


@pytest.fixture()
def enterprise_form(tmp_path: Path) -> Path:
    path = tmp_path / "企业验证数据模板.xlsx"
    values = list(CASE_ENTERPRISES[0].values)
    write_workbook(
        path,
        {
            SHEET_FORM: form_rows(values=values),
            SHEET_INSTRUCTIONS: instruction_rows(),
            SHEET_REF_DATA: matrix_rows(REFERENCE_ENTERPRISES),
            SHEET_FORM_THRESHOLDS: threshold_table(),
            SHEET_FORM_ADJUSTMENTS: adjustment_table(),
        },
    )
    return path


def test_paper_template_roundtrip(paper_template: Path):
    data = load_paper_template(paper_template)
    baseline = EvaluationData()
    assert len(data.indicators) == 36
    assert [item.name for item in data.indicators] == [item.name for item in baseline.indicators]
    assert [item.lower for item in data.indicators] == [item.lower for item in baseline.indicators]
    assert [item.upper for item in data.indicators] == [item.upper for item in baseline.indicators]
    assert [item.is_threshold for item in data.indicators] == [
        item.is_threshold for item in baseline.indicators
    ]
    assert [item.values for item in data.reference] == [
        pytest.approx(item.values) for item in baseline.reference
    ]
    assert [item.values for item in data.cases] == [
        pytest.approx(item.values) for item in baseline.cases
    ]
    assert data.thresholds == baseline.thresholds
    assert data.adjustments == baseline.adjustments


def test_read_pieces(paper_template: Path):
    indicators = read_indicators(paper_template)
    assert len(indicators) == 36
    reference = read_enterprises(paper_template, SHEET_REFERENCE)
    assert [item.code for item in reference] == [item.code for item in REFERENCE_ENTERPRISES]
    cases = read_enterprises(paper_template, SHEET_CASES, include_weak=True)
    assert cases[0].weak_dimension == CASE_ENTERPRISES[0].weak_dimension
    assert read_thresholds(paper_template)[2] == EvaluationData().thresholds[2]
    assert read_adjustments(paper_template)[5] == EvaluationData().adjustments[5]


def test_enterprise_form_values(enterprise_form: Path):
    values, _ = read_enterprise_values(enterprise_form)
    assert values == pytest.approx(list(CASE_ENTERPRISES[0].values))


def test_enterprise_form_rejects_blank(tmp_path: Path):
    path = tmp_path / "blank.xlsx"
    write_workbook(path, {SHEET_FORM: form_rows()})
    with pytest.raises(DataError):
        read_enterprise_values(path)


def test_missing_sheet_raises_template_error(tmp_path: Path):
    path = tmp_path / "broken.xlsx"
    write_workbook(path, {SHEET_INDICATORS: indicator_rows(EvaluationData().indicators)})
    with pytest.raises(TemplateError):
        load_paper_template(path)


def test_missing_file_raises(tmp_path: Path):
    with pytest.raises(TemplateError):
        load_paper_template(tmp_path / "缺少.xlsx")


def test_write_results_sheets_and_order(tmp_path: Path):
    result = evaluate(EvaluationData())
    reports = analyze_all(result)
    path = write_results(tmp_path / "模型结果.xlsx", result, reports)
    assert path.exists()

    import pandas as pd

    book = pd.ExcelFile(path)
    assert book.sheet_names == [
        SHEET_SUMMARY,
        SHEET_WEIGHTS,
        SHEET_COMPARISON,
        SHEET_SENSITIVITY,
    ]
    summary = book.parse(SHEET_SUMMARY)
    assert list(summary.columns) == [
        "企业",
        "转型阶段",
        "综合得分",
        *DIMENSIONS,
        "优势维度",
        "短板维度",
    ]
    assert len(summary) == 3
    weights = book.parse(SHEET_WEIGHTS)
    assert list(weights.columns) == ["企业", "维度", "动态权重"]
    assert len(weights) == 12
    comparison = book.parse(SHEET_COMPARISON)
    assert list(comparison.columns) == ["企业", "方案", "综合得分", *DIMENSIONS, "短板"]
    assert len(comparison) == 9
    sensitivity = book.parse(SHEET_SENSITIVITY)
    assert list(sensitivity.columns) == [
        "企业",
        "基准权重类型",
        "基准得分",
        "均值",
        "标准差",
        "95%置信区间",
        "区间宽度",
    ]
    assert len(sensitivity) == 3


def test_to_frame_keeps_column_order():
    frame = to_frame([{"b": 1, "a": 2}, {"c": 3}])
    assert list(frame.columns) == ["b", "a", "c"]
