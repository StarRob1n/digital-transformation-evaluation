"""回归基线：新实现必须逐位复现论文附录里的模型结果。

期望值直接抄自论文交付的 模型结果.xlsx（旧脚本产出），因此任何算法改动只要
动了数值，这里就会立刻红掉 —— 这是本次重写最重要的安全网。
"""

from __future__ import annotations

import pytest

from dte import EvaluationData, analyze_all, compare, evaluate

GOLDEN = {
    "企业A（汽车零部件·高阶转型）": {
        "stage": "L4 优化级",
        "score": 58.13,
        "dims": {"技术基础": 73.06, "业务应用": 68.41, "组织管理": 41.19, "转型成效": 54.93},
        "strong": "技术基础",
        "weak": "组织管理",
        "weights": {"技术基础": 0.1968, "业务应用": 0.2649, "组织管理": 0.2146, "转型成效": 0.3237},
    },
    "企业B（汽车零部件·中等水平）": {
        "stage": "L3 整合级",
        "score": 32.97,
        "dims": {"技术基础": 44.89, "业务应用": 22.0, "组织管理": 41.21, "转型成效": 29.6},
        "strong": "技术基础",
        "weak": "业务应用",
        "weights": {"技术基础": 0.2268, "业务应用": 0.3149, "组织管理": 0.2246, "转型成效": 0.2337},
    },
    "企业C（纺织·转型初期）": {
        "stage": "L1 规划级",
        "score": 9.78,
        "dims": {"技术基础": 6.61, "业务应用": 12.94, "组织管理": 11.44, "转型成效": 8.53},
        "strong": "业务应用",
        "weak": "技术基础",
        "weights": {"技术基础": 0.2868, "业务应用": 0.2749, "组织管理": 0.2046, "转型成效": 0.2337},
    },
}

TRADITIONAL = {"企业A": 59.35, "企业B": 32.87, "企业C": 9.76}
EQUAL = {"企业A": 59.49, "企业B": 37.44, "企业C": 12.64}

SENSITIVITY = {
    "企业A": (58.13, 58.12, 0.25, "[57.62, 58.61]", 0.99),
    "企业B": (32.97, 32.97, 0.24, "[32.51, 33.44]", 0.93),
    "企业C": (9.78, 9.79, 0.11, "[9.56, 10.01]", 0.45),
}


@pytest.fixture(scope="module")
def result():
    return evaluate(EvaluationData())


def test_scores_match_paper(result):
    for company in result.companies:
        expected = GOLDEN[company.name]
        assert company.score == pytest.approx(expected["score"], abs=1e-9)
        assert company.stage_name == expected["stage"]


def test_dimension_scores_match_paper(result):
    for company in result.companies:
        for dimension, expected in GOLDEN[company.name]["dims"].items():
            assert company.dimension_scores[dimension] == pytest.approx(expected, abs=1e-9)


def test_dimension_weights_match_paper(result):
    for company in result.companies:
        for dimension, expected in GOLDEN[company.name]["weights"].items():
            assert company.dimension_weights[dimension] == pytest.approx(expected, abs=1e-9)


def test_strong_and_weak_match_paper(result):
    for company in result.companies:
        expected = GOLDEN[company.name]
        assert company.strong_dimension == expected["strong"]
        assert company.weak_dimension == expected["weak"]


def test_base_dimension_weights(result):
    expected = {"技术基础": 0.2268, "业务应用": 0.2649, "组织管理": 0.1946, "转型成效": 0.3137}
    for dimension, value in expected.items():
        assert result.base_dimension_weights[dimension] == pytest.approx(value, abs=1e-4)


def test_three_schemes_match_paper(result):
    groups = compare(result)
    dynamic, traditional, equal = groups
    for row in dynamic:
        assert row.score == pytest.approx(GOLDEN[row.company]["score"], abs=1e-9)
    for row in traditional:
        assert row.score == pytest.approx(TRADITIONAL[row.company[:3]], abs=1e-9)
    for row in equal:
        assert row.score == pytest.approx(EQUAL[row.company[:3]], abs=1e-9)


def test_sensitivity_matches_paper(result):
    reports = analyze_all(result, samples=500, seed=42)
    for report in reports:
        baseline, mean, std, interval, width = SENSITIVITY[report.company[:3]]
        assert report.baseline == pytest.approx(baseline, abs=1e-9)
        assert report.mean == pytest.approx(mean, abs=1e-2)
        assert report.std == pytest.approx(std, abs=1e-2)
        assert f"[{report.ci_low:.2f}, {report.ci_high:.2f}]" == interval
        assert report.width == pytest.approx(width, abs=1e-2)


def test_evaluation_is_deterministic():
    first = evaluate(EvaluationData())
    second = evaluate(EvaluationData())
    assert [item.score for item in first.companies] == [item.score for item in second.companies]
