"""改进熵权—TOPSIS 动态评价模型的核心算法。

与论文《制造业企业数字化转型评价方法研究》附录 B 的数值结果逐位对齐
（回归由 ``tests/test_parity.py`` 保证）：

1. 极差标准化：``x' = clip((x - lo) / (hi - lo), 0, 1)``
2. 熵权法：``p_ij = x'_ij / Σ_i x'_ij``，``e_j = -k Σ p ln p``，``k = 1/ln(n)``
3. 阶段判定：L2–L5 的门槛指标**全部**达标时的最高级，否则 L1
4. 动态权重：维度权重 + 阶段调节系数 → 下限 0.05 → 归一化 → 按比例放大到指标
5. TOPSIS：加权矩阵到正 / 负理想解的相对贴近度 × 100

模块只依赖 numpy，不读写 Excel，也不打印任何东西——IO 在 :mod:`dte.workbooks`，
展示在 :mod:`dte.report`，命令行在 :mod:`dte.cli`。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from .dataset import Enterprise, all_enterprises
from .errors import DataError
from .indicators import (
    DIMENSIONS,
    INDICATORS,
    STAGE_NAMES,
    STAGE_THRESHOLDS,
    THRESHOLD_INDICATORS,
    WEIGHT_ADJUSTMENTS,
    Indicator,
)

#: 熵权法里把 0 替换成的极小值（与论文一致）
ENTROPY_EPS = 1e-10
#: TOPSIS 分母的极小值，避免除零
TOPSIS_EPS = 1e-12
#: 动态调整后单维度权重的下限
MIN_DIMENSION_WEIGHT = 0.05


# --------------------------------------------------------------------------
# 基础结构
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EvaluationData:
    """一次评价所需的全部输入。

    默认值即论文内置数据，因此 ``EvaluationData()`` 可直接复现论文结果。
    """

    indicators: tuple[Indicator, ...] = INDICATORS
    reference: tuple[Enterprise, ...] = ()
    cases: tuple[Enterprise, ...] = ()
    thresholds: Mapping[int, Mapping[str, float]] = field(
        default_factory=lambda: STAGE_THRESHOLDS
    )
    adjustments: Mapping[int, Mapping[str, float]] = field(
        default_factory=lambda: WEIGHT_ADJUSTMENTS
    )

    def __post_init__(self) -> None:
        if not self.reference and not self.cases:
            refs, cases = all_enterprises()[:6], all_enterprises()[6:]
            object.__setattr__(self, "reference", refs)
            object.__setattr__(self, "cases", cases)
        self.validate()

    # -- 校验 -------------------------------------------------------------

    @property
    def matrix(self) -> tuple[Enterprise, ...]:
        """打分矩阵的行顺序：参考企业在先，案例企业在后。"""
        return self.reference + self.cases

    def validate(self) -> None:
        """检查维度、指标数、数据长度与调节系数一致性。

        旧版用裸 ``assert``，``python -O`` 下会失效；这里一律抛 :class:`DataError`。
        """
        expected = len(self.indicators)
        if expected != 36:
            raise DataError(f"指标数量应为 36，当前为 {expected}")

        indicator_names = [item.name for item in self.indicators]
        missing = [name for name in THRESHOLD_INDICATORS if name not in indicator_names]
        if missing:
            raise DataError(f"指标体系缺少门槛指标：{'、'.join(missing)}")
        if len(set(indicator_names)) != expected:
            raise DataError("指标名称存在重复，无法建立唯一列索引")

        unknown_dimensions = {item.dimension for item in self.indicators} - set(DIMENSIONS)
        if unknown_dimensions:
            raise DataError(
                f"指标含未知一级维度：{'、'.join(sorted(unknown_dimensions))}"
            )

        for enterprise in self.matrix:
            if len(enterprise.values) != expected:
                raise DataError(
                    f"{enterprise.code} 的数据长度为 {len(enterprise.values)}，应为 {expected}"
                )
            values = np.asarray(enterprise.values, dtype=float)
            if not np.all(np.isfinite(values)):
                raise DataError(f"{enterprise.code} 存在非有限数值（NaN / inf）")

        for stage, weights in self.adjustments.items():
            total = sum(weights.get(dim, 0.0) for dim in DIMENSIONS)
            if abs(total) > 1e-6:
                raise DataError(f"L{stage} 的维度调节系数之和为 {total:.6f}，应恒为 0")
            unknown = set(weights) - set(DIMENSIONS)
            if unknown:
                raise DataError(f"L{stage} 的调节系数含未知维度：{'、'.join(sorted(unknown))}")

        for stage in (2, 3, 4, 5):
            if stage not in self.thresholds:
                raise DataError(f"缺少 L{stage} 的战略阶段阈值")


@dataclass(frozen=True, slots=True)
class CompanyResult:
    """一家案例企业的评价结果。"""

    code: str
    """企业编号，如 ``A``"""
    name: str
    """论文口径的企业名，与结果 Excel 的「企业」列一致"""
    stage: int
    """阶段编号 1–5"""
    stage_name: str
    """阶段名称，如 ``L4 优化级``"""
    score: float
    """综合得分（0–100，保留两位）"""
    dimension_scores: Mapping[str, float]
    """四个维度得分（0–100，保留两位）"""
    dimension_weights: Mapping[str, float]
    """该企业经阶段调节后的维度权重（保留四位）"""
    strong_dimension: str
    """得分最高的维度"""
    weak_dimension: str
    """得分最低的维度"""


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    """一次完整评价的全部产物。"""

    data: EvaluationData
    companies: tuple[CompanyResult, ...]
    entropy_weights: Mapping[str, float]
    """指标级基础熵权（36 项，和为 1）"""
    base_dimension_weights: Mapping[str, float]
    """四维基础权重（由熵权按维度求和）"""
    normalized: np.ndarray
    """标准化后的打分矩阵，形状 (n, 36)"""
    reference_count: int
    """矩阵中参考企业的行数，用于定位案例企业所在行"""

    def case_scores(self) -> dict[str, float]:
        """企业名 -> 综合得分。"""
        return {item.name: item.score for item in self.companies}


# --------------------------------------------------------------------------
# 标准化与熵权
# --------------------------------------------------------------------------


def value_matrix(enterprises: Sequence[Enterprise]) -> np.ndarray:
    """把企业列表转成 ``(n, 36)`` 的浮点矩阵。"""
    if not enterprises:
        raise DataError("评价矩阵为空")
    matrix = np.array([item.values for item in enterprises], dtype=float)
    if matrix.ndim != 2:
        raise DataError("企业数据应为一维定长序列")
    return matrix


def normalize(matrix: np.ndarray, indicators: Sequence[Indicator] = INDICATORS) -> np.ndarray:
    """按指标上下界做极差标准化，结果落在 ``[0, 1]``。

    上下界来自指标定义（而非样本极值），这样同一指标在不同样本集合下可比；
    区间退化（``hi - lo < 1e-10``）时整列取 0.5。
    """
    matrix = np.asarray(matrix, dtype=float)
    if matrix.shape[1] != len(indicators):
        raise DataError(
            f"矩阵列数 {matrix.shape[1]} 与指标数 {len(indicators)} 不一致"
        )

    lower = np.array([item.lower for item in indicators], dtype=float)
    upper = np.array([item.upper for item in indicators], dtype=float)
    span = upper - lower

    normalized = np.clip((matrix - lower) / np.where(span != 0, span, 1.0), 0.0, 1.0)
    degenerate = np.abs(span) < 1e-10
    if np.any(degenerate):
        normalized[:, degenerate] = 0.5
    return normalized


def entropy_weights(normalized: np.ndarray) -> np.ndarray:
    """熵权法：信息熵越小（离散度越大）的指标权重越高。"""
    normalized = np.asarray(normalized, dtype=float)
    n, m = normalized.shape
    if n < 2:
        raise DataError("熵权法至少需要 2 个样本")

    positive = np.where(normalized < ENTROPY_EPS, ENTROPY_EPS, normalized)
    proportions = positive / positive.sum(axis=0)

    k = 1.0 / np.log(n)
    entropy = -k * np.sum(proportions * np.log(proportions), axis=0)
    entropy = np.clip(entropy, 0.0, 1.0)

    redundancy = 1.0 - entropy
    total = redundancy.sum()
    if total < ENTROPY_EPS:
        return np.full(m, 1.0 / m)
    return redundancy / total


def dimension_indices(indicators: Sequence[Indicator] = INDICATORS) -> dict[str, list[int]]:
    """维度 -> 该维度下指标的下标列表（顺序同 :data:`dte.indicators.INDICATORS`）。"""
    return {
        dimension: [idx for idx, item in enumerate(indicators) if item.dimension == dimension]
        for dimension in DIMENSIONS
    }


def base_dimension_weights(
    weights: np.ndarray, indices: Mapping[str, Sequence[int]] | None = None
) -> dict[str, float]:
    """把 36 项指标权重按维度求和，得到四维基础权重。"""
    indices = indices or dimension_indices()
    return {dimension: float(np.sum(weights[list(idx)])) for dimension, idx in indices.items()}


# --------------------------------------------------------------------------
# 阶段判定与动态权重
# --------------------------------------------------------------------------


def determine_stage(
    raw: Mapping[str, float],
    thresholds: Mapping[int, Mapping[str, float]] = STAGE_THRESHOLDS,
) -> tuple[int, str]:
    """门槛指标法：从 L5 往下逐级要求 5 项关键指标全部达标，否则落到 L1。"""
    for stage in (5, 4, 3, 2):
        rule = thresholds[stage]
        if all(raw.get(name, 0.0) >= value for name, value in rule.items()):
            return stage, STAGE_NAMES[stage]
    return 1, STAGE_NAMES[1]


def adjust_dimension_weights(
    base: Mapping[str, float],
    stage: int,
    adjustments: Mapping[int, Mapping[str, float]] | None = None,
) -> dict[str, float]:
    """按转型阶段给四维权重加调节系数，压到下限后重新归一化。"""
    adjustments = adjustments or WEIGHT_ADJUSTMENTS
    delta = adjustments.get(stage, {})
    adjusted = {
        dimension: max(float(weight) + float(delta.get(dimension, 0.0)), MIN_DIMENSION_WEIGHT)
        for dimension, weight in base.items()
    }
    total = sum(adjusted.values())
    if total <= 0:
        raise DataError(f"L{stage} 调整后的维度权重之和为 {total}，无法归一化")
    return {dimension: weight / total for dimension, weight in adjusted.items()}


def scale_to_indicators(
    entropy: np.ndarray,
    base_dim: Mapping[str, float],
    adjusted_dim: Mapping[str, float],
    indices: Mapping[str, Sequence[int]] | None = None,
) -> np.ndarray:
    """把维度调整比例放大到指标级，并整体归一化。

    ``w_final[j] = w_entropy[j] * adjusted[k] / base[k]``（k 为 j 所属维度），
    最后除以总和，使 36 项权重仍为 1。
    """
    indices = indices or dimension_indices()
    final = np.zeros_like(entropy)
    for dimension, idx in indices.items():
        base = base_dim[dimension]
        ratio = adjusted_dim[dimension] / base if abs(base) > 1e-10 else 0.0
        final[list(idx)] = entropy[list(idx)] * ratio
    total = final.sum()
    if total <= 0:
        raise DataError("指标级最终权重之和为 0，请检查熵权与维度权重")
    return final / total


# --------------------------------------------------------------------------
# TOPSIS
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TopsisResult:
    """TOPSIS 三件套：贴近度、到正理想解距离、到负理想解距离。"""

    closeness: np.ndarray
    distance_positive: np.ndarray
    distance_negative: np.ndarray

    def scores(self) -> np.ndarray:
        """把贴近度换算成百分制得分。"""
        return self.closeness * 100.0


def topsis(normalized: np.ndarray, weights: np.ndarray) -> TopsisResult:
    """对整张标准化矩阵做加权 TOPSIS。"""
    weighted = np.asarray(normalized, dtype=float) * np.asarray(weights, dtype=float)
    ideal_best = weighted.max(axis=0)
    ideal_worst = weighted.min(axis=0)

    distance_positive = np.sqrt(((weighted - ideal_best) ** 2).sum(axis=1))
    distance_negative = np.sqrt(((weighted - ideal_worst) ** 2).sum(axis=1))
    closeness = distance_negative / (distance_positive + distance_negative + TOPSIS_EPS)
    return TopsisResult(closeness, distance_positive, distance_negative)


def dimension_closeness(
    row: np.ndarray,
    weights: np.ndarray,
    normalized: np.ndarray,
    indices: Mapping[str, Sequence[int]] | None = None,
) -> dict[str, float]:
    """在单维度子矩阵内重算正 / 负理想解，得到分维度得分（保留两位）。"""
    indices = indices or dimension_indices()
    scores: dict[str, float] = {}
    for dimension, idx in indices.items():
        idx_list = list(idx)
        dim_weights = np.asarray(weights, dtype=float)[idx_list]
        dim_matrix = np.asarray(normalized, dtype=float)[:, idx_list] * dim_weights

        ideal_best = dim_matrix.max(axis=0)
        ideal_worst = dim_matrix.min(axis=0)

        row_weighted = np.asarray(row, dtype=float)[idx_list] * dim_weights
        d_pos = float(np.sqrt(((row_weighted - ideal_best) ** 2).sum()))
        d_neg = float(np.sqrt(((row_weighted - ideal_worst) ** 2).sum()))
        closeness = d_neg / (d_pos + d_neg + TOPSIS_EPS)
        scores[dimension] = round(closeness * 100.0, 2)
    return scores


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------


def evaluate(data: EvaluationData | None = None) -> EvaluationResult:
    """跑完整评价流程并返回结构化结果（不含任何 IO）。"""
    data = data or EvaluationData()
    indicators = data.indicators
    indices = dimension_indices(indicators)

    # Step 1–2：打分矩阵 + 极差标准化
    matrix = value_matrix(data.matrix)
    normalized = normalize(matrix, indicators)
    n_ref = len(data.reference)

    # Step 3：熵权 → 维度基础权重
    weights = entropy_weights(normalized)
    base_dim = base_dimension_weights(weights, indices)
    weight_by_name = {item.name: float(weight) for item, weight in zip(indicators, weights)}

    companies: list[CompanyResult] = []
    for offset, enterprise in enumerate(data.cases, start=n_ref):
        raw = dict(zip((item.name for item in indicators), enterprise.values))

        stage, stage_name = determine_stage(raw, data.thresholds)
        adjusted_dim = adjust_dimension_weights(base_dim, stage, data.adjustments)
        final_weights = scale_to_indicators(weights, base_dim, adjusted_dim, indices)

        closeness = topsis(normalized, final_weights)
        score = round(float(closeness.closeness[offset]) * 100.0, 2)
        dim_scores = dimension_closeness(normalized[offset], final_weights, normalized, indices)

        ranked = sorted(dim_scores.items(), key=lambda pair: pair[1], reverse=True)
        companies.append(
            CompanyResult(
                code=enterprise.code,
                name=enterprise.name,
                stage=stage,
                stage_name=stage_name,
                score=score,
                dimension_scores=dim_scores,
                dimension_weights={dim: round(w, 4) for dim, w in adjusted_dim.items()},
                strong_dimension=ranked[0][0],
                weak_dimension=ranked[-1][0],
            )
        )

    return EvaluationResult(
        data=data,
        companies=tuple(companies),
        entropy_weights=weight_by_name,
        base_dimension_weights=base_dim,
        normalized=normalized,
        reference_count=n_ref,
    )


def stage_threshold_rows(
    data: EvaluationData | None = None,
) -> list[dict[str, object]]:
    """把阶段阈值整理成「每阶段一行」的表格数据，供模板和报告复用。"""
    data = data or EvaluationData()
    rows: list[dict[str, object]] = []
    for stage in sorted(data.thresholds):
        rule = data.thresholds[stage]
        row: dict[str, object] = {"阶段": stage, "阶段名称": STAGE_NAMES[stage]}
        for name in THRESHOLD_INDICATORS:
            row[name] = rule.get(name, "")
        rows.append(row)
    return rows


def adjustment_rows(data: EvaluationData | None = None) -> list[dict[str, object]]:
    """把维度调节系数整理成「每阶段一行」的表格数据。"""
    data = data or EvaluationData()
    rows: list[dict[str, object]] = []
    for stage in sorted(data.adjustments):
        weights = data.adjustments[stage]
        row: dict[str, object] = {"阶段": stage, "阶段名称": STAGE_NAMES[stage]}
        for dimension in DIMENSIONS:
            row[dimension] = float(weights.get(dimension, 0.0))
        row["系数之和"] = round(sum(float(weights.get(dim, 0.0)) for dim in DIMENSIONS), 6)
        rows.append(row)
    return rows
