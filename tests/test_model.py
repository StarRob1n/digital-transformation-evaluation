"""算法单元测试：标准化、熵权、阶段判定、权重调整、TOPSIS。"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from dte import (
    DIMENSIONS,
    INDICATORS,
    STAGE_THRESHOLDS,
    WEIGHT_ADJUSTMENTS,
    DataError,
    EvaluationData,
    adjust_dimension_weights,
    base_dimension_weights,
    determine_stage,
    dimension_closeness,
    dimension_indices,
    entropy_weights,
    evaluate,
    normalize,
    topsis,
)


def bounds_indicators(lower: float = 0.0, upper: float = 100.0):
    return tuple(replace(item, lower=lower, upper=upper) for item in INDICATORS)


def test_normalize_clips_and_scales():
    indicators = bounds_indicators()
    matrix = np.array([[0.0] * 36, [50.0] * 36, [120.0] * 36])
    normalized = normalize(matrix, indicators)
    assert normalized[0] == pytest.approx(0.0)
    assert normalized[1] == pytest.approx(0.5)
    assert normalized[2] == pytest.approx(1.0)  # 超出上界被截断


def test_normalize_degenerate_bounds():
    """上下界相等时无法标准化，退化为 0.5 而不是除零。"""
    normalized = normalize(np.array([[10.0] * 36]), bounds_indicators(10.0, 10.0))
    assert np.allclose(normalized, 0.5)


def test_normalize_rejects_wrong_width():
    with pytest.raises(DataError):
        normalize(np.zeros((2, 35)))


def test_entropy_weights_sum_to_one():
    rng = np.random.default_rng(7)
    normalized = rng.random((9, 36))
    weights = entropy_weights(normalized)
    assert weights.shape == (36,)
    assert weights.sum() == pytest.approx(1.0)
    assert (weights >= 0).all()


def test_entropy_weights_prefers_dispersed_indicator():
    """同一列差异越大，熵权越大。"""
    normalized = np.full((6, 36), 0.5)
    normalized[:, 0] = np.linspace(0.0, 1.0, 6)
    weights = entropy_weights(normalized)
    assert weights[0] == max(weights)


def test_entropy_weights_zero_matrix_falls_back_to_equal():
    weights = entropy_weights(np.zeros((6, 36)))
    assert np.allclose(weights, 1 / 36)


def test_entropy_weights_needs_two_samples():
    with pytest.raises(DataError):
        entropy_weights(np.zeros((1, 36)))


def test_dimension_indices_cover_all_indicators():
    indices = dimension_indices(INDICATORS)
    assert set(indices) == set(DIMENSIONS)
    assert sum(len(value) for value in indices.values()) == 36
    assert all(len(value) == 9 for value in indices.values())


def test_base_dimension_weights_aggregate_indices():
    weights = np.arange(1, 37, dtype=float)
    weights /= weights.sum()
    indices = dimension_indices(INDICATORS)
    aggregated = base_dimension_weights(weights, indices)
    assert sum(aggregated.values()) == pytest.approx(1.0)
    for dimension, members in indices.items():
        assert aggregated[dimension] == pytest.approx(weights[members].sum())


@pytest.mark.parametrize(
    ("stage", "values"),
    [
        (1, {}),
        (
            2,
            {
                "设备联网率(%)": 40,
                "ERP系统覆盖率(%)": 40,
                "MES系统部署率(%)": 20,
                "数据分析应用率(%)": 30,
                "数字化专业人才占比(%)": 5,
            },
        ),
        (
            3,
            {
                "设备联网率(%)": 55,
                "ERP系统覆盖率(%)": 55,
                "MES系统部署率(%)": 40,
                "数据分析应用率(%)": 45,
                "数字化专业人才占比(%)": 8,
            },
        ),
        (
            4,
            {
                "设备联网率(%)": 70,
                "ERP系统覆盖率(%)": 70,
                "MES系统部署率(%)": 60,
                "数据分析应用率(%)": 60,
                "数字化专业人才占比(%)": 12,
            },
        ),
        (
            5,
            {
                "设备联网率(%)": 85,
                "ERP系统覆盖率(%)": 85,
                "MES系统部署率(%)": 80,
                "数据分析应用率(%)": 80,
                "数字化专业人才占比(%)": 20,
            },
        ),
    ],
)
def test_determine_stage_thresholds(stage, values):
    """恰好等于阈值也算达标，缺项按 0 处理。"""
    assert determine_stage(values)[0] == stage


def test_determine_stage_reports_stage_name():
    values = {
        "设备联网率(%)": 55,
        "ERP系统覆盖率(%)": 55,
        "MES系统部署率(%)": 40,
        "数据分析应用率(%)": 45,
        "数字化专业人才占比(%)": 8,
    }
    assert determine_stage(values) == (3, "L3 整合级")


def test_determine_stage_requires_all_thresholds():
    """只满足其中一项门槛不算达标：L2 五项须同时达线。"""
    assert determine_stage({"设备联网率(%)": 85})[0] == 1


def test_short_of_threshold_drops_one_level():
    values = {
        "设备联网率(%)": 84.999,
        "ERP系统覆盖率(%)": 85,
        "MES系统部署率(%)": 80,
        "数据分析应用率(%)": 80,
        "数字化专业人才占比(%)": 20,
    }
    assert determine_stage(values)[0] == 4


def test_adjust_dimension_weights_sums_to_one_and_keeps_floor():
    base = {"技术基础": 0.25, "业务应用": 0.25, "组织管理": 0.25, "转型成效": 0.25}
    for stage in WEIGHT_ADJUSTMENTS:
        adjusted = adjust_dimension_weights(base, stage)
        assert sum(adjusted.values()) == pytest.approx(1.0)
        assert all(value >= 0.05 - 1e-12 for value in adjusted.values())


def test_adjust_dimension_weights_floor_precedes_normalization():
    """下限 0.05 在归一化之前生效，因此归一化后可能略低于 0.05（与论文代码一致）。"""
    base = {"技术基础": 0.05, "业务应用": 0.45, "组织管理": 0.25, "转型成效": 0.25}
    adjustments = {1: {"技术基础": -0.05, "业务应用": 0.0, "组织管理": 0.025, "转型成效": 0.025}}
    adjusted = adjust_dimension_weights(base, 1, adjustments)
    assert adjusted["技术基础"] == pytest.approx(0.05 / 1.05)
    assert sum(adjusted.values()) == pytest.approx(1.0)


def test_topsis_bounds():
    normalized = np.array([[0.0] * 36, [0.5] * 36, [1.0] * 36])
    weights = np.full(36, 1 / 36)
    closeness = topsis(normalized, weights).closeness
    assert closeness[0] == pytest.approx(0.0)
    assert closeness[-1] == pytest.approx(1.0)
    assert 0.0 < closeness[1] < 1.0


def test_topsis_identical_rows_tie():
    normalized = np.full((4, 36), 0.6)
    closeness = topsis(normalized, np.full(36, 1 / 36)).closeness
    assert np.allclose(closeness, closeness[0])


def test_dimension_closeness_stays_in_range():
    result = evaluate(EvaluationData())
    weights = np.full(36, 1 / 36)
    scores = dimension_closeness(
        result.normalized[6], weights, result.normalized, dimension_indices()
    )
    assert set(scores) == set(DIMENSIONS)
    assert all(0.0 <= value <= 100.0 for value in scores.values())


def test_data_validation_rejects_bad_length():
    data = EvaluationData()
    broken = replace(data.cases[0], values=(1.0, 2.0))
    with pytest.raises(DataError):
        EvaluationData(
            indicators=data.indicators,
            reference=data.reference,
            cases=(broken,),
            thresholds=data.thresholds,
            adjustments=data.adjustments,
        )


def test_data_validation_rejects_nan():
    data = EvaluationData()
    broken = replace(data.cases[0], values=(float("nan"),) * 36)
    with pytest.raises(DataError):
        EvaluationData(
            indicators=data.indicators,
            reference=data.reference,
            cases=(broken,),
            thresholds=data.thresholds,
            adjustments=data.adjustments,
        )


def test_data_validation_rejects_bad_adjustment_sum():
    data = EvaluationData()
    bad = {1: {**WEIGHT_ADJUSTMENTS[1], "技术基础": 0.5}}
    with pytest.raises(DataError):
        EvaluationData(
            indicators=data.indicators,
            reference=data.reference,
            cases=data.cases,
            thresholds=data.thresholds,
            adjustments=bad,
        )


def test_stage_thresholds_cover_l2_to_l5():
    assert set(STAGE_THRESHOLDS) == {2, 3, 4, 5}
    assert all(len(rule) == 5 for rule in STAGE_THRESHOLDS.values())
