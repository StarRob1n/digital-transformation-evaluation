"""控制台报告：把结构化结果渲染成人能读的表格。

旧脚本一边算一边 print，导致算法和展示纠缠、想加个 JSON 输出就得改模型。
现在展示集中在这里，命令行用 ``--quiet`` 只留结论，写文档时可以直接复制。
"""

from __future__ import annotations

import sys
import unicodedata
from collections.abc import Iterable, Sequence
from typing import TextIO

from . import comparison
from .indicators import DIMENSIONS
from .model import EvaluationResult, topsis
from .sensitivity import SensitivityReport
from .validation import Finding, summarize

RULE = "=" * 78
THIN = "─" * 74

#: 短板维度对应的改进建议（沿用论文附录 C 的措辞）
SUGGESTIONS: dict[str, tuple[str, ...]] = {
    "技术基础": (
        "优先推进关键工序设备数字化改造，将设备联网率提升至行业平均（60% 以上）",
        "加快 MES 选型与部署，打通生产过程数据采集与实时监控",
        "统一数据采集标准，建立企业级数据治理平台，夯实数字化底座",
    ),
    "业务应用": (
        "推进现有信息系统集成，打破 ERP / MES / SCM 之间的数据孤岛",
        "深化供应链数字化协同，提升供应商数据互通率与库存可视化能力",
        "部署 CRM 系统，建立客户全生命周期数字化管理能力",
    ),
    "组织管理": (
        "制定中长期数字化人才培养计划，加大技术人才引进与内部培训投入",
        "完善数字化转型战略规划，设置 CIO / CDO 等专职数字化领导岗位",
        "健全数字化 KPI 考核体系，将转型目标纳入高管绩效考核",
    ),
    "转型成效": (
        "建立数字化投资回报（ROI）量化跟踪机制，识别高价值应用场景",
        "以生产效率和产品质量提升为突破口，形成可复制的赋能模板",
        "推动数字化与新产品 / 服务创新结合，把技术投入转化为业务增长",
    ),
}


def _bar(score: float, width: int = 20) -> str:
    filled = max(0, min(width, int(score / 5)))
    return "█" * filled + "░" * (width - filled)


def _display_width(text: str) -> int:
    """按终端显示宽度计数：全角字符占两格。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def _clip(text: str, width: int) -> str:
    """按显示宽度截断，避免把全角字切成半个。"""
    out: list[str] = []
    used = 0
    for ch in str(text):
        step = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + step > width:
            break
        out.append(ch)
        used += step
    return "".join(out)


def _pad(text: str, width: int, *, right: bool = False) -> str:
    """按显示宽度补齐空格。"""
    gap = max(0, width - _display_width(text))
    return (" " * gap + text) if right else (text + " " * gap)


def _emit(stream: TextIO | None, *lines: str) -> None:
    target = stream or sys.stdout
    for line in lines:
        print(line, file=target)


def render(
    result: EvaluationResult,
    reports: Sequence[SensitivityReport] = (),
    findings: Iterable[Finding] = (),
    *,
    title: str = "制造业企业数字化转型动态评价模型",
    stream: TextIO | None = None,
    verbose: bool = True,
) -> None:
    """打印完整评价报告。"""
    data = result.data
    _emit(stream, RULE, f"  {title} · 改进熵权—TOPSIS", RULE, "")

    _emit(
        stream,
        "【评价矩阵规模】",
        f"  行业参考企业：{len(data.reference)} 家（覆盖 L1–L5 典型水平）",
        f"  待评案例企业：{len(data.cases)} 家",
        f"  评价指标数量：{len(data.indicators)} 项（4 维度 × 3 二级 × 3 三级）",
        f"  打分样本总数：{len(data.matrix)} 家 → 熵权法基准",
        "",
    )

    _emit(stream, "【熵权法基础维度权重】")
    for dimension in DIMENSIONS:
        weight = result.base_dimension_weights[dimension]
        _emit(stream, f"  {dimension:<6}: {weight:.4f}  ({weight * 100:.1f}%)")

    if verbose:
        ranked = sorted(
            result.entropy_weights.items(), key=lambda pair: pair[1], reverse=True
        )[:10]
        _emit(stream, "", "【指标权重 Top10】")
        for position, (name, weight) in enumerate(ranked, start=1):
            _emit(
                stream,
                f"  {position:2d}. {_pad(_clip(name, 30), 32)}"
                f"{weight:.4f}  ({weight * 100:.2f}%)",
            )

    _emit(stream, "", RULE, "  待评企业评价结果", RULE)

    for company in result.companies:
        enterprise = next(item for item in data.cases if item.code == company.code)
        raw = dict(zip((item.name for item in data.indicators), enterprise.values))

        _emit(stream, "", THIN, f"  ◆ {company.name}", THIN)
        _emit(stream, f"\n  ▶ 转型阶段判定（关键门槛指标法）：{company.stage_name}")
        for item in data.indicators:
            if not item.is_threshold:
                continue
            threshold = data.thresholds.get(company.stage + 1, {}).get(item.name)
            suffix = f"下级阈值 {threshold:g}" if threshold is not None else "已是最高级"
            _emit(stream, f"     {item.name.split('(')[0]:<18} = {raw[item.name]:6.1f}   ({suffix})")

        base = result.base_dimension_weights
        _emit(stream, f"\n  ▶ 动态权重调整（{company.stage_name} 阶段建设重心）")
        for dimension in DIMENSIONS:
            before = base[dimension]
            after = company.dimension_weights[dimension]
            delta = after - before
            if abs(delta) < 5e-5:
                arrow, shown = "─", "±0.0000"
            else:
                arrow = "↑" if delta > 0 else "↓"
                shown = f"{delta:+.4f}"
            _emit(
                stream,
                f"     {_pad(dimension, 6)}: {before:.4f} → {after:.4f}  {arrow}  ({shown})",
            )

        _emit(stream, f"\n  ▶ TOPSIS 综合得分：{company.score:.2f} 分")
        _emit(stream, "\n  ▶ 各维度得分")
        for dimension, score in sorted(
            company.dimension_scores.items(), key=lambda pair: pair[1], reverse=True
        ):
            _emit(stream, f"     {dimension:<6}: {score:5.1f}  [{_bar(score)}]")
        _emit(
            stream,
            f"\n  ▶ 优势维度：{company.strong_dimension}"
            f"（{company.dimension_scores[company.strong_dimension]:.1f} 分）",
            f"  ▶ 短板维度：{company.weak_dimension}"
            f"（{company.dimension_scores[company.weak_dimension]:.1f} 分）",
        )

        if verbose:
            benchmarks = _benchmark(result)
            # 只展示分数最接近的三家参考企业，避免每次刷六行噪声
            nearest = sorted(
                benchmarks.items(), key=lambda item: abs(item[1] - company.score)
            )[:3]
            _emit(stream, "\n  ▶ 行业参考对标（最近三家）")
            for name, score in sorted(nearest, key=lambda item: item[1]):
                mark = "  ◀ 相近水平" if abs(score - company.score) < 8 else ""
                _emit(stream, f"     {_pad(name, 34)} {score:6.1f} 分{mark}")

        if verbose:
            _emit(stream, "\n  ▶ 改进建议（针对短板维度）")
            for advice in SUGGESTIONS.get(company.weak_dimension, ()):
                _emit(stream, f"      · {advice}")

    _emit(stream, "", RULE, "  多企业横向对比", RULE, "")
    header = (
        f"  {_pad('企业', 34)}{_pad('阶段', 12)}{_pad('综合', 6, right=True)}  "
        + "  ".join(_pad(dimension[:4], 6, right=True) for dimension in DIMENSIONS)
    )
    _emit(stream, header, "  " + "─" * (_display_width(header) - 2))
    for company in result.companies:
        cells = "  ".join(
            _pad(f"{company.dimension_scores.get(dimension, 0):.1f}", 6, right=True)
            for dimension in DIMENSIONS
        )
        _emit(
            stream,
            f"  {_pad(_clip(company.name, 32), 34)}"
            f"{_pad(company.stage_name, 12)}"
            f"{_pad(f'{company.score:.1f}', 6, right=True)}  {cells}",
        )

    _emit(stream, "", RULE, "  三方案对比（动态权重 / 传统熵权 / 等权重）", RULE)
    groups = comparison.compare(result)
    labels = ("方案A 动态权重", "方案B 传统熵权", "方案C 等权重")
    for label, group in zip(labels, groups):
        _emit(stream, "")
        for row in group:
            cells = "  ".join(
                _pad(f"{row.dimension_scores.get(dimension, 0):.1f}", 6, right=True)
                for dimension in DIMENSIONS
            )
            _emit(
                stream,
                f"  [{label}] {_pad(_clip(row.company, 32), 34)}"
                f"{_pad(f'{row.score:.2f}', 6, right=True)}  {cells}"
                f"  短板={row.weak_dimension}",
            )

    if reports:
        _emit(stream, "", RULE, "  敏感性分析（单指标 ±10% + 蒙特卡洛 500 次）", RULE, "")
        for report in reports:
            _emit(
                stream,
                f"  ◆ {report.company}",
                f"     基准得分 {report.baseline:.2f} · 均值 {report.mean:.2f} · "
                f"标准差 {report.std:.2f}",
                f"     95% 置信区间 [{report.ci_low:.2f}, {report.ci_high:.2f}]"
                f"（宽度 {report.width:.2f}）→ {report.conclusion}",
            )
            if verbose:
                worst = max(report.perturbations, key=lambda row: abs(row.delta))
                _emit(
                    stream,
                    f"     扰动最敏感：{worst.indicator}{worst.label} → {worst.score:.2f}"
                    f"（{worst.delta:+.2f}）",
                )

    items = list(findings)
    if items:
        _emit(stream, "", RULE, "  数据逻辑校验", RULE, "")
        for finding in items:
            icon = "⚠" if finding.is_violation else "·"
            _emit(stream, f"  {icon} [{finding.code}] {finding.enterprise}：{finding.message}")
        _emit(stream, "", f"  结论：{summarize(items)}")

    _emit(stream, "")


def _benchmark(result: EvaluationResult) -> dict[str, float]:
    """用每家企业自己的动态权重给参考企业打分，便于对标。"""
    from .sensitivity import _final_weights  # 复用同一套权重推导

    scores: dict[str, float] = {}
    # 以第一家案例企业的权重口径做对标，避免逐家重复推导
    weights = _final_weights(result, 0)
    closeness = topsis(result.normalized, weights).closeness
    for index, enterprise in enumerate(result.data.reference):
        scores[f"{enterprise.code}_{enterprise.name}"] = round(float(closeness[index]) * 100, 1)
    return scores


def render_findings(findings: Sequence[Finding], stream: TextIO | None = None) -> None:
    """只打印校验结论。"""
    if not findings:
        _emit(stream, "数据逻辑校验：全部通过")
        return
    for finding in findings:
        icon = "⚠ 违规" if finding.is_violation else "· 提示"
        _emit(stream, f"{icon} [{finding.code}] {finding.enterprise}：{finding.message}")
        _emit(stream, f"    → {finding.advice}")
    _emit(stream, f"合计：{summarize(findings)}")
