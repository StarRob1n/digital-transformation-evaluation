"""数据逻辑校验：把旧脚本里散落的 if 判断收成一张规则表。

论文的仿真数据不是随便编的，指标之间存在业务上的从属关系（例如没有联网就
谈不上自动采集，MES 不会比 ERP 铺得更开）。这些关系一旦被破坏，评价结果的
可解释性就没了，所以单独成模块，既能校验内置数据，也能校验企业填报数据。

严重程度分两级：

* ``violation``：几乎可以断定数据有误，必须复核；
* ``warning``：业务上不常见，提示核对，不阻塞流程。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .dataset import Enterprise
from .errors import DataError
from .indicators import INDICATORS

VIOLATION = "violation"
WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Finding:
    """一条校验结论。"""

    code: str
    """规则编号，如 ``C1``"""
    severity: str
    """``violation`` 或 ``warning``"""
    enterprise: str
    """企业编号或名称"""
    message: str
    """人话描述，含实际数值"""
    advice: str
    """复核建议"""

    @property
    def is_violation(self) -> bool:
        return self.severity == VIOLATION


def _get(raw: Mapping[str, float], name: str) -> float:
    value = raw.get(name)
    if value is None:
        raise DataError(f"缺少指标「{name}」，无法执行逻辑校验")
    return float(value)


def check_values(raw: Mapping[str, float], name: str = "企业") -> list[Finding]:
    """对一家企业的 36 项指标做完整校验。"""
    findings: list[Finding] = []

    def add(code: str, severity: str, message: str, advice: str) -> None:
        findings.append(Finding(code, severity, name, message, advice))

    connectivity = _get(raw, "设备联网率(%)")
    collection = _get(raw, "数据自动采集覆盖率(%)")
    erp = _get(raw, "ERP系统覆盖率(%)")
    mes = _get(raw, "MES系统部署率(%)")
    analytics = _get(raw, "数据分析应用率(%)")
    automation = _get(raw, "自动化设备占比(%)")
    inspection = _get(raw, "智能检测与质控覆盖率(%)")
    inventory = _get(raw, "库存管理数字化率(%)")
    logistics = _get(raw, "物流可视化追踪率(%)")
    crm = _get(raw, "CRM系统应用率(%)")
    digital_revenue = _get(raw, "数字化营销收入占比(%)")
    efficiency = _get(raw, "生产效率提升率(%)")
    on_time = _get(raw, "订单按时交付率(%)")

    # C1 联网率不应低于采集率的七成：没有联网就没有自动采集
    if connectivity < collection * 0.7:
        add(
            "C1",
            VIOLATION,
            f"设备联网率 {connectivity:g}% < 数据自动采集率 {collection:g}% × 0.7 "
            f"= {collection * 0.7:.1f}%",
            "联网是自动采集的前提，核实是否低估了设备联网情况",
        )

    # C2 MES 部署范围不会超过 ERP
    if erp < mes:
        add(
            "C2",
            VIOLATION,
            f"ERP 覆盖率 {erp:g}% < MES 部署率 {mes:g}%",
            "MES 一般建立在 ERP 主数据之上，核实两套系统的实际部署范围",
        )

    # C3 分析覆盖面跑不到采集前头
    if analytics > collection:
        add(
            "C3",
            VIOLATION,
            f"数据分析应用率 {analytics:g}% > 数据自动采集覆盖率 {collection:g}%",
            "分析的数据来源就是采集，检查统计口径",
        )

    # C4 智能检测通常部署在自动化设备上
    if automation < inspection:
        add(
            "C4",
            VIOLATION,
            f"自动化设备占比 {automation:g}% < 智能检测与质控覆盖率 {inspection:g}%",
            "智能检测覆盖率不应高于自动化设备占比",
        )

    # C5 库存数字化一般走在物流可视化前头（提示级）
    if inventory < logistics * 0.8:
        add(
            "C5",
            WARNING,
            f"库存管理数字化率 {inventory:g}% < 物流可视化追踪率 {logistics:g}% × 0.8",
            "库存数字化通常领先于物流可视化，数值可能不对",
        )

    # C7 效率提升幅度不太可能远超自动化水平
    if efficiency > automation * 1.2:
        add(
            "C7",
            VIOLATION,
            f"生产效率提升率 {efficiency:g}% > 自动化设备占比 {automation:g}% × 1.2",
            "效率提升不太应该大幅超过自动化水平，检查统计口径",
        )

    # C8 数字化营销收入与 CRM 成熟度应大致匹配（提示级）
    if digital_revenue > crm * 1.5:
        add(
            "C8",
            WARNING,
            f"数字化营销收入占比 {digital_revenue:g}% > CRM 应用率 {crm:g}% × 1.5",
            "数字化营销收入与 CRM 成熟度大致应对得上",
        )

    # C9 交付率落在 [70, 100]
    if not 70 <= on_time <= 100:
        add(
            "C9",
            VIOLATION,
            f"订单按时交付率 {on_time:g}% 不在 [70, 100] 区间",
            "超出区间的取值会被标准化截断，确认是否填错单位",
        )

    return findings


def check_enterprise(enterprise: Enterprise) -> list[Finding]:
    """按 :class:`dte.dataset.Enterprise` 校验，缺项时立刻抛出。"""
    raw = {item.name: value for item, value in zip(INDICATORS, enterprise.values)}
    return check_values(raw, name=f"{enterprise.code}_{enterprise.name}")


def check_entries(
    entries: Iterable[tuple[str, Mapping[str, float]]],
) -> list[Finding]:
    """批量校验 ``(企业名, 指标字典)`` 序列。"""
    findings: list[Finding] = []
    for name, raw in entries:
        findings.extend(check_values(raw, name=name))
    return findings


def summarize(findings: Iterable[Finding]) -> str:
    """一行式摘要，供命令行收尾打印。"""
    items = list(findings)
    violations = sum(1 for item in items if item.is_violation)
    warnings = len(items) - violations
    if not items:
        return "全部逻辑约束通过"
    parts = []
    if violations:
        parts.append(f"{violations} 处违规")
    if warnings:
        parts.append(f"{warnings} 条提示")
    return "、".join(parts)
