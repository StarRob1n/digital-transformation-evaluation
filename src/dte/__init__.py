"""制造业企业数字化转型动态评价模型（改进熵权—TOPSIS）。

本包是本科毕业论文配套代码的工程化重写版：把原来六个彼此独立、依赖
tkinter 弹窗、算法重复实现的脚本，收敛成一个可导入、可测试、可复现的库。

典型用法::

    from dte import EvaluationData, evaluate

    result = evaluate(EvaluationData())
    for company in result.companies:
        print(company.name, company.stage_name, company.score)

命令行用法见 ``python -m dte --help``。
"""

from __future__ import annotations

from .comparison import (
    METHOD_DYNAMIC,
    METHOD_ENTROPY,
    METHOD_EQUAL,
    MethodRow,
    compare,
    dynamic_rows,
    entropy_rows,
    equal_rows,
    flat_rows,
)
from .dataset import (
    CASE_ENTERPRISES,
    PROVENANCE,
    PROVENANCE_OVERRIDES,
    REFERENCE_ENTERPRISES,
    SAMPLE_FORM_NAME,
    SAMPLE_FORM_VALUES,
    Enterprise,
    all_enterprises,
    provenance_of,
)
from .errors import DataError, DteError, TemplateError, UsageError
from .excel import (
    load_paper_template,
    read_enterprise_values,
    read_enterprises,
    read_indicators,
    write_results,
    write_workbook,
)
from .indicators import (
    DIMENSIONS,
    INDICATORS,
    STAGE_NAMES,
    STAGE_THRESHOLDS,
    THRESHOLD_INDICATORS,
    WEIGHT_ADJUSTMENTS,
    Indicator,
)
from .model import (
    CompanyResult,
    EvaluationData,
    EvaluationResult,
    TopsisResult,
    adjust_dimension_weights,
    adjustment_rows,
    base_dimension_weights,
    determine_stage,
    dimension_closeness,
    dimension_indices,
    entropy_weights,
    evaluate,
    normalize,
    scale_to_indicators,
    stage_threshold_rows,
    topsis,
    value_matrix,
)
from .sensitivity import (
    DEFAULT_SAMPLES,
    DEFAULT_SEED,
    PerturbationRow,
    SensitivityReport,
    analyze,
    analyze_all,
)
from .validation import (
    VIOLATION,
    WARNING,
    Finding,
    check_enterprise,
    check_entries,
    check_values,
    summarize,
)

__version__ = "1.0.1"

__all__ = [
    "CASE_ENTERPRISES",
    # 敏感性分析
    "DEFAULT_SAMPLES",
    "DEFAULT_SEED",
    # 指标体系与企业数据
    "DIMENSIONS",
    "INDICATORS",
    # 三方案对比
    "METHOD_DYNAMIC",
    "METHOD_ENTROPY",
    "METHOD_EQUAL",
    "PROVENANCE",
    "PROVENANCE_OVERRIDES",
    "REFERENCE_ENTERPRISES",
    "SAMPLE_FORM_NAME",
    "SAMPLE_FORM_VALUES",
    "STAGE_NAMES",
    "STAGE_THRESHOLDS",
    "THRESHOLD_INDICATORS",
    # 逻辑校验
    "VIOLATION",
    "WARNING",
    "WEIGHT_ADJUSTMENTS",
    "CompanyResult",
    "DataError",
    # 异常
    "DteError",
    "Enterprise",
    # 模型
    "EvaluationData",
    "EvaluationResult",
    "Finding",
    "Indicator",
    "MethodRow",
    "PerturbationRow",
    "SensitivityReport",
    "TemplateError",
    "TopsisResult",
    "UsageError",
    "__version__",
    "adjust_dimension_weights",
    "adjustment_rows",
    "all_enterprises",
    "analyze",
    "analyze_all",
    "base_dimension_weights",
    "check_enterprise",
    "check_entries",
    "check_values",
    "compare",
    "determine_stage",
    "dimension_closeness",
    "dimension_indices",
    "dynamic_rows",
    "entropy_rows",
    "entropy_weights",
    "equal_rows",
    "evaluate",
    "flat_rows",
    # 读写
    "load_paper_template",
    "normalize",
    "provenance_of",
    "read_enterprise_values",
    "read_enterprises",
    "read_indicators",
    "scale_to_indicators",
    "stage_threshold_rows",
    "summarize",
    "topsis",
    "value_matrix",
    "write_results",
    "write_workbook",
]
