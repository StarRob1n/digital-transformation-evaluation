"""敏感性分析：单指标 ±10% 扰动 + 蒙特卡洛组合扰动。

论文用「区间宽度 < 1 分」来论证排序对权重不敏感。旧脚本每次都要重新打印一堆
终端表格，这里只返回结构化结果，打印交给 :mod:`dte.report`，随机源显式传入，
所以结果可复现、可单测。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .indicators import Indicator
from .model import EvaluationResult, dimension_indices, topsis

#: 蒙特卡洛默认次数与随机种子，与论文一致
DEFAULT_SAMPLES = 500
DEFAULT_SEED = 42
#: 单指标扰动幅度
DEFAULT_PERTURBATION = 0.1


@dataclass(frozen=True, slots=True)
class PerturbationRow:
    """单个指标的一次扰动结果。"""

    indicator: str
    """被扰动指标名"""
    label: str
    """`+10%` / `-10%`"""
    score: float
    """扰动后的综合得分"""
    delta: float
    """相对基准得分的变化"""


@dataclass(frozen=True, slots=True)
class SensitivityReport:
    """一家企业的敏感性分析结果。"""

    company: str
    weight_label: str
    """基准权重类型（动态权重 / 基础权重）"""
    baseline: float
    """基准得分（百分制，两位小数）"""
    perturbations: tuple[PerturbationRow, ...]
    """Top5 指标各 ±10% 的八个结果"""
    mean: float
    std: float
    ci_low: float
    ci_high: float
    width: float
    """95% 置信区间宽度，用于稳健性判断"""
    samples: int
    seed: int

    @property
    def conclusion(self) -> str:
        """按论文口径给出稳健性结论。"""
        if self.width < 1:
            return "结果稳健（区间宽度 < 1 分）"
        if self.width < 10:
            return "结果基本稳健（区间宽度 < 10 分）"
        return "结果受权重影响较大"

    def as_row(self) -> dict[str, object]:
        """导出为「敏感性分析」工作表的一行。"""
        return {
            "企业": self.company,
            "基准权重类型": self.weight_label,
            "基准得分": self.baseline,
            "均值": self.mean,
            "标准差": self.std,
            "95%置信区间": f"[{self.ci_low:.2f}, {self.ci_high:.2f}]",
            "区间宽度": self.width,
        }


def _final_weights(result: EvaluationResult, index: int) -> np.ndarray:
    """按某案例企业的阶段重新算一遍指标级动态权重。"""
    from .model import adjust_dimension_weights, scale_to_indicators

    indices = dimension_indices(result.data.indicators)
    stage, _ = _stage_of(result, index)
    adjusted = adjust_dimension_weights(
        result.base_dimension_weights, stage, result.data.adjustments
    )
    entropy = np.array(
        [result.entropy_weights[item.name] for item in result.data.indicators]
    )
    return scale_to_indicators(entropy, result.base_dimension_weights, adjusted, indices)


def _stage_of(result: EvaluationResult, index: int) -> tuple[int, str]:
    from .model import determine_stage

    enterprise = result.data.cases[index]
    raw = {
        item.name: value
        for item, value in zip(result.data.indicators, enterprise.values)
    }
    return determine_stage(raw, result.data.thresholds)


def top_indicators(
    weights: np.ndarray, indicators: tuple[Indicator, ...] | list[Indicator], limit: int = 5
) -> list[tuple[str, int]]:
    """按权重从大到小取前 ``limit`` 个指标，返回 ``(名称, 下标)``。

    用稳定排序，权重相同时保持指标体系原有顺序，避免结果随 numpy 版本抖动。
    """
    order = np.argsort(-np.asarray(weights, dtype=float), kind="stable")
    return [(indicators[int(idx)].name, int(idx)) for idx in order[:limit]]


def analyze(
    result: EvaluationResult,
    index: int = 0,
    *,
    perturbation: float = DEFAULT_PERTURBATION,
    samples: int = DEFAULT_SAMPLES,
    seed: int = DEFAULT_SEED,
) -> SensitivityReport:
    """对第 ``index`` 家案例企业做敏感性分析。"""
    if not 0 <= index < len(result.data.cases):
        from .errors import DataError

        raise DataError(f"案例企业下标 {index} 越界（共 {len(result.data.cases)} 家）")

    weights = _final_weights(result, index)
    indicators = result.data.indicators
    n_ref = result.reference_count
    row = n_ref + index

    baseline = float(topsis(result.normalized, weights).closeness[row]) * 100.0

    perturbations: list[PerturbationRow] = []
    for name, idx in top_indicators(weights, indicators):
        for factor, label in ((1 + perturbation, f"+{int(perturbation * 100)}%"),
                              (1 - perturbation, f"-{int(perturbation * 100)}%")):
            perturbed = weights.copy()
            perturbed[idx] *= factor
            perturbed /= perturbed.sum()
            score = float(topsis(result.normalized, perturbed).closeness[row]) * 100.0
            perturbations.append(
                PerturbationRow(
                    indicator=name,
                    label=label,
                    score=round(score, 2),
                    delta=round(score - baseline, 2),
                )
            )

    rng = np.random.default_rng(seed)
    scores = np.empty(samples)
    for i in range(samples):
        noise = 1.0 + rng.uniform(-perturbation, perturbation, size=len(weights))
        perturbed = weights * noise
        perturbed /= perturbed.sum()
        scores[i] = float(topsis(result.normalized, perturbed).closeness[row]) * 100.0

    low, high = np.percentile(scores, [2.5, 97.5])
    return SensitivityReport(
        company=result.data.cases[index].name,
        weight_label="动态权重",
        baseline=round(baseline, 2),
        perturbations=tuple(perturbations),
        mean=round(float(scores.mean()), 2),
        std=round(float(scores.std()), 2),
        ci_low=round(float(low), 2),
        ci_high=round(float(high), 2),
        width=round(float(high - low), 2),
        samples=samples,
        seed=seed,
    )


def analyze_all(
    result: EvaluationResult,
    *,
    perturbation: float = DEFAULT_PERTURBATION,
    samples: int = DEFAULT_SAMPLES,
    seed: int = DEFAULT_SEED,
) -> tuple[SensitivityReport, ...]:
    """对全部案例企业各做一次，随机源逐家重置以保持与论文一致。"""
    return tuple(
        analyze(
            result,
            index,
            perturbation=perturbation,
            samples=samples,
            seed=seed,
        )
        for index in range(len(result.data.cases))
    )
