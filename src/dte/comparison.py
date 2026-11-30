"""三方案对比：动态权重（本文方案）、传统熵权 TOPSIS、等权重 TOPSIS。

论文第五章用这三条线说明「阶段前置判定 + 动态权重」确实改变了排序与短板识别，
把对比逻辑从脚本里抽出来，方便单测与结果页复用。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from .model import (
    EvaluationResult,
    dimension_closeness,
    dimension_indices,
    topsis,
)

#: 三种方案在结果表「方案」列里的固定写法
METHOD_DYNAMIC = "方案A_动态权重"
METHOD_ENTROPY = "方案B_传统熵权TOPSIS"
METHOD_EQUAL = "方案C_等权重TOPSIS"


@dataclass(frozen=True, slots=True)
class MethodRow:
    """某一企业在某一方案下的一行结果。"""

    company: str
    """企业名，与评价结果汇总表一致"""
    method: str
    """方案名"""
    score: float
    """综合得分（保留两位）"""
    dimension_scores: Mapping[str, float]
    """四维得分"""
    weak_dimension: str
    """该方案下的短板维度"""


def _rows(
    result: EvaluationResult, method: str, closeness: np.ndarray, weights: np.ndarray
) -> tuple[MethodRow, ...]:
    indices = dimension_indices(result.data.indicators)
    n_ref = result.reference_count
    rows: list[MethodRow] = []
    for offset, enterprise in enumerate(result.data.cases):
        scores = dimension_closeness(
            result.normalized[n_ref + offset], weights, result.normalized, indices
        )
        rows.append(
            MethodRow(
                company=enterprise.name,
                method=method,
                score=round(float(closeness[n_ref + offset]) * 100.0, 2),
                dimension_scores=scores,
                weak_dimension=min(scores, key=lambda key: scores[key]),
            )
        )
    return tuple(rows)


def dynamic_rows(result: EvaluationResult) -> tuple[MethodRow, ...]:
    """方案 A：直接取主流程的结果，保证与汇总表逐行一致。"""
    return tuple(
        MethodRow(
            company=item.name,
            method=METHOD_DYNAMIC,
            score=item.score,
            dimension_scores=dict(item.dimension_scores),
            weak_dimension=item.weak_dimension,
        )
        for item in result.companies
    )


def entropy_rows(result: EvaluationResult) -> tuple[MethodRow, ...]:
    """方案 B：只用基础熵权，不做阶段调整。"""
    weights = np.array(
        [result.entropy_weights[item.name] for item in result.data.indicators]
    )
    closeness = topsis(result.normalized, weights).closeness
    return _rows(result, METHOD_ENTROPY, closeness, weights)


def equal_rows(result: EvaluationResult) -> tuple[MethodRow, ...]:
    """方案 C：36 项指标等权，完全忽略指标差异。"""
    count = len(result.data.indicators)
    weights = np.full(count, 1.0 / count)
    closeness = topsis(result.normalized, weights).closeness
    return _rows(result, METHOD_EQUAL, closeness, weights)


def compare(result: EvaluationResult) -> tuple[tuple[MethodRow, ...], ...]:
    """返回 ``(方案A, 方案B, 方案C)`` 三组结果，顺序即论文表格顺序。"""
    return dynamic_rows(result), entropy_rows(result), equal_rows(result)


def flat_rows(result: EvaluationResult) -> list[dict[str, object]]:
    """拍平成「三方案对比」工作表的行字典（列顺序由写表模块决定）。"""
    rows: list[dict[str, object]] = []
    for group in compare(result):
        for row in group:
            rows.append(
                {
                    "企业": row.company,
                    "方案": row.method,
                    "综合得分": row.score,
                    "技术基础": row.dimension_scores.get("技术基础", ""),
                    "业务应用": row.dimension_scores.get("业务应用", ""),
                    "组织管理": row.dimension_scores.get("组织管理", ""),
                    "转型成效": row.dimension_scores.get("转型成效", ""),
                    "短板": row.weak_dimension,
                }
            )
    return rows
