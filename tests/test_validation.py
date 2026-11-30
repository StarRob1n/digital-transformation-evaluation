"""数据逻辑校验（C1–C9）测试。"""

from __future__ import annotations

import pytest

from dte import (
    CASE_ENTERPRISES,
    INDICATORS,
    VIOLATION,
    WARNING,
    EvaluationData,
    check_enterprise,
    check_entries,
    check_values,
    summarize,
)

BASE = {
    "设备联网率(%)": 80,
    "数据自动采集覆盖率(%)": 75,
    "ERP系统覆盖率(%)": 90,
    "MES系统部署率(%)": 70,
    "数据分析应用率(%)": 60,
    "自动化设备占比(%)": 55,
    "智能检测与质控覆盖率(%)": 40,
    "库存管理数字化率(%)": 85,
    "物流可视化追踪率(%)": 70,
    "CRM系统应用率(%)": 80,
    "数字化营销收入占比(%)": 60,
    "生产效率提升率(%)": 30,
    "订单按时交付率(%)": 95,
}


def findings_of(**overrides):
    raw = {**BASE, **overrides}
    return {item.code: item for item in check_values(raw)}


def test_builtin_data_passes_all_rules():
    """论文里的 9 家企业不应触发任何违规或提示。"""
    data = EvaluationData()
    entries = [
        (
            enterprise.code,
            dict(zip((item.name for item in data.indicators), enterprise.values)),
        )
        for enterprise in data.matrix
    ]
    assert check_entries(entries) == []


def test_clean_data_has_no_findings():
    assert check_values(BASE) == []
    assert summarize([]) == "全部逻辑约束通过"


def test_c1_connectivity_below_collection():
    result = findings_of(**{"设备联网率(%)": 10})
    assert result["C1"].severity == VIOLATION
    assert "10%" in result["C1"].message


def test_c2_mes_higher_than_erp():
    assert "C2" in findings_of(**{"MES系统部署率(%)": 95})


def test_c3_analytics_above_collection():
    assert "C3" in findings_of(**{"数据分析应用率(%)": 99})


def test_c4_automation_below_inspection():
    assert "C4" in findings_of(**{"自动化设备占比(%)": 10})


def test_c5_inventory_lags_logistics_is_warning():
    finding = findings_of(**{"库存管理数字化率(%)": 10})["C5"]
    assert finding.severity == WARNING
    assert not finding.is_violation


def test_c7_efficiency_outruns_automation():
    assert "C7" in findings_of(**{"生产效率提升率(%)": 90})


def test_c8_digital_revenue_outruns_crm_is_warning():
    finding = findings_of(**{"数字化营销收入占比(%)": 95, "CRM系统应用率(%)": 40})["C8"]
    assert finding.severity == WARNING


@pytest.mark.parametrize("value", [69.9, 100.1])
def test_c9_delivery_rate_range(value):
    assert "C9" in findings_of(**{"订单按时交付率(%)": value})


def test_boundary_values_do_not_trigger():
    """等号不算违规：C1 允许恰好七折，C9 允许 70 与 100。"""
    assert check_values({**BASE, "设备联网率(%)": 52.5}) == []
    assert check_values({**BASE, "订单按时交付率(%)": 70}) == []
    assert check_values({**BASE, "订单按时交付率(%)": 100}) == []


def test_missing_indicator_raises():
    from dte.errors import DataError

    raw = dict(BASE)
    del raw["设备联网率(%)"]
    with pytest.raises(DataError):
        check_values(raw)


def test_check_enterprise_labels_findings():
    enterprise = CASE_ENTERPRISES[0]
    findings = check_enterprise(enterprise)
    assert all(item.enterprise.startswith(enterprise.code) for item in findings)


def test_summarize_counts_by_severity():
    findings = check_values({**BASE, "设备联网率(%)": 1, "库存管理数字化率(%)": 1})
    text = summarize(findings)
    assert "违规" in text and "提示" in text


def test_rule_codes_are_consistent():
    expected = {"C1", "C2", "C3", "C4", "C5", "C7", "C8", "C9"}
    raw = {
        **BASE,
        "设备联网率(%)": 1,
        "MES系统部署率(%)": 99,
        "数据分析应用率(%)": 99,
        "自动化设备占比(%)": 1,
        "库存管理数字化率(%)": 1,
        "生产效率提升率(%)": 99,
        "数字化营销收入占比(%)": 99,
        "CRM系统应用率(%)": 30,
        "订单按时交付率(%)": 1,
    }
    assert {item.code for item in check_values(raw)} == expected
    assert len(INDICATORS) == 36
