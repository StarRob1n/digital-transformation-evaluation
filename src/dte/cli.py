"""命令行入口：``python -m dte <子命令>``。

设计目标是让六个旧脚本各退化为一行命令，同时把结果落成可在 CI 里断言的文件：

============== ================================================ =========================
子命令          作用                                              典型输出
============== ================================================ =========================
``template``    生成论文侧 / 企业侧数据模板                        评价数据模板.xlsx
``validate``    校验指标之间的业务约束（C1–C9）                    终端报告 + 退出码
``evaluate``    用内置数据或指定模板跑评价                          模型结果.xlsx + results.json
``verify``      企业填报数据注入后重跑全流程                        验证结果.xlsx
``reproduce``   一键复现论文全部产物                                目录 + Markdown 结果页
============== ================================================ =========================
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from . import __version__, comparison
from .dataset import SAMPLE_FORM_VALUES, Enterprise
from .errors import DteError
from .excel import (
    load_paper_template,
    read_enterprise_values,
    write_results,
    write_workbook,
)
from .model import EvaluationData, EvaluationResult, determine_stage, evaluate
from .report import render, render_findings
from .sensitivity import analyze_all
from .tables import (
    SHEET_ADJUSTMENTS,
    SHEET_CASES,
    SHEET_FORM,
    SHEET_FORM_ADJUSTMENTS,
    SHEET_FORM_THRESHOLDS,
    SHEET_INDICATORS,
    SHEET_INSTRUCTIONS,
    SHEET_REF_DATA,
    SHEET_REFERENCE,
    SHEET_THRESHOLDS,
    SHEET_TRACKING,
    adjustment_table,
    form_rows,
    indicator_rows,
    instruction_rows,
    matrix_rows,
    threshold_table,
    tracking_rows,
)
from .validation import check_entries, summarize

PROGRAM = "dte"


# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------


def _configure_stdio() -> None:
    """统一输出为 UTF-8，避免旧版在 GBK 控制台因 ▶ / ◀ 崩溃。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):  # 某些被包装的流不允许改
            continue


def _log(message: str) -> None:
    print(message, file=sys.stderr)


def _paper_templates() -> dict[str, list[dict[str, object]]]:
    """论文侧六张表的完整定义。"""
    data = EvaluationData()
    return {
        SHEET_INDICATORS: indicator_rows(data.indicators),
        SHEET_REFERENCE: matrix_rows(data.reference),
        SHEET_CASES: matrix_rows(data.cases, include_weak=True),
        SHEET_THRESHOLDS: threshold_table(data),
        SHEET_ADJUSTMENTS: adjustment_table(data),
        SHEET_TRACKING: tracking_rows(data),
    }


def _enterprise_templates(
    values: Sequence[float] | None = None,
) -> dict[str, list[dict[str, object]]]:
    """企业侧五张表的完整定义；values 非空时预填「填写值」列。"""
    data = EvaluationData()
    return {
        SHEET_FORM: form_rows(data.indicators, values),
        SHEET_INSTRUCTIONS: instruction_rows(),
        SHEET_REF_DATA: matrix_rows(data.reference),
        SHEET_FORM_THRESHOLDS: threshold_table(data),
        SHEET_FORM_ADJUSTMENTS: [
            {key: value for key, value in row.items() if key != "系数之和"}
            for row in adjustment_table(data)
        ],
    }


def _result_json(
    result: EvaluationResult, reports: Sequence[object]
) -> dict[str, object]:
    """结构化结果，供网页与自动化消费。"""
    return {
        "model": "改进熵权—TOPSIS 动态评价模型",
        "version": __version__,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "matrix": {
            "reference": len(result.data.reference),
            "cases": len(result.data.cases),
            "indicators": len(result.data.indicators),
        },
        "base_dimension_weights": {
            key: round(value, 6) for key, value in result.base_dimension_weights.items()
        },
        "companies": [
            {
                "code": item.code,
                "name": item.name,
                "stage": item.stage,
                "stage_name": item.stage_name,
                "score": item.score,
                "dimensions": dict(item.dimension_scores),
                "weights": dict(item.dimension_weights),
                "strong_dimension": item.strong_dimension,
                "weak_dimension": item.weak_dimension,
            }
            for item in result.companies
        ],
        "comparison": {
            row.method: {
                "company": row.company,
                "score": row.score,
                "weak_dimension": row.weak_dimension,
            }
            for group in comparison.compare(result)
            for row in group
        },
        "sensitivity": [report.as_row() for report in reports],
    }


# --------------------------------------------------------------------------
# 子命令
# --------------------------------------------------------------------------


def cmd_template(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if args.kind == "paper":
        sheets = _paper_templates()
        target = write_workbook(out, sheets)
    else:
        sample = SAMPLE_FORM_VALUES if getattr(args, "sample", False) else None
        sheets = _enterprise_templates(sample)
        target = write_workbook(out, sheets)
    if not getattr(args, "quiet", False):
        print(f"已生成模板：{target}（{len(sheets)} 张工作表）")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    if args.enterprise:
        values, _ = read_enterprise_values(args.enterprise)
        data = EvaluationData()
        raw = {item.name: value for item, value in zip(data.indicators, values)}
        findings = check_entries([(Path(args.enterprise).stem, raw)])
    else:
        data = load_paper_template(args.data) if args.data else EvaluationData()
        reference_names = {enterprise.code for enterprise in data.reference}
        entries = []
        for enterprise in data.matrix:
            # 与结果工作簿口径一致：参考企业用「编号_名称」，案例企业用名称
            label = (
                f"{enterprise.code}_{enterprise.name}"
                if enterprise.code in reference_names
                else enterprise.name
            )
            entries.append(
                (
                    label,
                    dict(zip((item.name for item in data.indicators), enterprise.values)),
                )
            )
        findings = check_entries(entries)

    if not getattr(args, "quiet", False):
        render_findings(findings, sys.stdout)
        print(f"\n{summarize(findings)}")
    violations = [item for item in findings if item.is_violation]
    return 1 if violations and args.strict else 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    data = load_paper_template(args.data) if args.data else EvaluationData()
    result = evaluate(data)
    reports = () if args.no_sensitivity else analyze_all(
        result, samples=args.samples, seed=args.seed
    )

    findings = check_entries(
        [
            (
                enterprise.name,
                dict(zip((item.name for item in data.indicators), enterprise.values)),
            )
            for enterprise in data.cases
        ]
    )

    if not getattr(args, "quiet", False):
        render(result, reports, findings, stream=sys.stdout, verbose=True)

    out = Path(args.out or "模型结果.xlsx")
    write_results(out, result, reports, include_sensitivity=not args.no_sensitivity)
    if not getattr(args, "quiet", False):
        print(f"\n结果已保存：{out.resolve()}")

    if args.json:
        payload = _result_json(result, reports)
        target = Path(args.json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if not getattr(args, "quiet", False):
            print(f"结构化结果：{target.resolve()}")
    return 0


def _enterprise_from_form(path: Path, name: str, industry: str) -> Enterprise:
    values, _ = read_enterprise_values(path)
    data = EvaluationData()
    raw = dict(zip((item.name for item in data.indicators), values))
    stage, _ = determine_stage(raw, data.thresholds)
    return Enterprise(
        code="D",
        name=name,
        stage=stage,
        industry=industry,
        weak_dimension=None,
        values=tuple(values),
    )


def cmd_verify(args: argparse.Namespace) -> int:
    base = load_paper_template(args.data) if args.data else EvaluationData()
    enterprise = _enterprise_from_form(
        Path(args.enterprise), args.name or "外部验证企业", args.industry or "制造业"
    )
    data = EvaluationData(
        indicators=base.indicators,
        reference=base.reference,
        cases=(*base.cases, enterprise),
        thresholds=base.thresholds,
        adjustments=base.adjustments,
    )
    result = evaluate(data)
    reports = analyze_all(result, samples=args.samples, seed=args.seed)
    if not getattr(args, "quiet", False):
        render(result, reports, (), stream=sys.stdout, verbose=False)

    out = Path(args.out or "验证结果.xlsx")
    write_results(out, result, reports)
    if not getattr(args, "quiet", False):
        print(f"\n验证结果已保存：{out.resolve()}")
    return 0


def cmd_reproduce(args: argparse.Namespace) -> int:
    """一键复现论文的全部数据产物与结果页。"""
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    paper = outdir / "评价数据模板.xlsx"
    form = outdir / "企业验证数据模板.xlsx"
    write_workbook(paper, _paper_templates())
    write_workbook(form, _enterprise_templates())

    data = EvaluationData()
    result = evaluate(data)
    reports = (
        () if args.no_sensitivity else analyze_all(result, samples=args.samples, seed=args.seed)
    )
    findings = check_entries(
        [
            (
                enterprise.name,
                dict(zip((item.name for item in data.indicators), enterprise.values)),
            )
            for enterprise in data.matrix
        ]
    )

    results_book = outdir / "模型结果.xlsx"
    write_results(
        results_book, result, reports, include_sensitivity=not args.no_sensitivity
    )

    payload = _result_json(result, reports)
    (outdir / "results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (outdir / "results.md").write_text(
        _results_markdown(result, reports, findings), encoding="utf-8"
    )

    if not getattr(args, "quiet", False):
        render(result, reports, findings, stream=sys.stdout, verbose=False)
        print("\n已生成：")
        for path in sorted(outdir.iterdir()):
            print(f"  · {path.name}")
    return 0


def _results_markdown(
    result: EvaluationResult, reports: Sequence[object], findings: Sequence[object]
) -> str:
    """生成 GitHub Pages 用的结果页（Markdown）。"""
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# 制造业企业数字化转型评价结果",
        "",
        f"> 自动生成于 {stamp} · 改进熵权—TOPSIS 动态评价模型 v{__version__}",
        "",
        "## 一、评价结果汇总",
        "",
        "| 企业 | 转型阶段 | 综合得分 | 技术基础 | 业务应用 | 组织管理 | 转型成效 | 短板维度 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in result.companies:
        dims = item.dimension_scores
        lines.append(
            f"| {item.name} | {item.stage_name} | {item.score:.2f} | "
            f"{dims.get('技术基础', 0):.2f} | {dims.get('业务应用', 0):.2f} | "
            f"{dims.get('组织管理', 0):.2f} | {dims.get('转型成效', 0):.2f} | "
            f"{item.weak_dimension} |"
        )

    lines += [
        "",
        "## 二、三方案对比",
        "",
        "| 企业 | 方案 | 综合得分 | 短板维度 |",
        "| --- | --- | ---: | --- |",
    ]
    for group in comparison.compare(result):
        for row in group:
            lines.append(f"| {row.company} | {row.method} | {row.score:.2f} | {row.weak_dimension} |")

    lines += [
        "",
        "## 三、敏感性分析",
        "",
        "| 企业 | 基准得分 | 均值 | 标准差 | 95% 置信区间 | 区间宽度 |",
        "| --- | ---: | ---: | ---: | --- | ---: |",
    ]
    for report in reports:
        lines.append(
            f"| {report.company} | {report.baseline:.2f} | {report.mean:.2f} | "
            f"{report.std:.2f} | [{report.ci_low:.2f}, {report.ci_high:.2f}] | {report.width:.2f} |"
        )

    lines += ["", "## 四、数据逻辑校验", ""]
    if findings:
        for finding in findings:
            icon = "⚠" if finding.is_violation else "·"
            lines.append(f"- {icon} **{finding.code}** {finding.enterprise}：{finding.message}")
    else:
        lines.append("- 全部约束通过")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 参数
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="制造业企业数字化转型动态评价模型（改进熵权—TOPSIS）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python -m dte evaluate --out 模型结果.xlsx",
    )
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {__version__}")
    parser.add_argument("-q", "--quiet", action="store_true", default=argparse.SUPPRESS,
                        help="只输出必要信息")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-q", "--quiet", action="store_true", default=argparse.SUPPRESS,
                        help="只输出必要信息")
    sub = parser.add_subparsers(dest="command", required=True)

    template = sub.add_parser("template", help="生成数据模板", parents=[common])
    template.add_argument("--kind", choices=("paper", "enterprise"), default="paper")
    template.add_argument(
        "--sample",
        action="store_true",
        help="企业侧模板预填一份示例数据（36 项），便于演示与自测",
    )
    template.add_argument("-o", "--out", default="")
    template.set_defaults(func=cmd_template)

    validate = sub.add_parser(
        "validate", help="校验指标之间的业务约束", parents=[common]
    )
    validate.add_argument("--data", help="论文侧模板路径；省略则用内置数据")
    validate.add_argument("--enterprise", help="企业侧模板路径")
    validate.add_argument("--strict", action="store_true", help="存在违规时返回退出码 1")
    validate.set_defaults(func=cmd_validate)

    evaluate_parser = sub.add_parser(
        "evaluate", help="跑评价并输出结果工作簿", parents=[common]
    )
    evaluate_parser.add_argument("--data", help="论文侧模板路径；省略则用内置数据")
    evaluate_parser.add_argument("-o", "--out", default="模型结果.xlsx")
    evaluate_parser.add_argument("--json", help="额外输出结构化 JSON 的路径")
    evaluate_parser.add_argument("--samples", type=int, default=500, help="蒙特卡洛次数")
    evaluate_parser.add_argument("--seed", type=int, default=42, help="随机种子")
    evaluate_parser.add_argument("--no-sensitivity", action="store_true", help="跳过敏感性分析")
    evaluate_parser.set_defaults(func=cmd_evaluate)

    verify = sub.add_parser("verify", help="把企业填报数据注入模型并重跑", parents=[common])
    verify.add_argument("--enterprise", required=True, help="企业侧模板路径")
    verify.add_argument("--data", help="论文侧模板路径；省略则用内置数据")
    verify.add_argument("--name", default="外部验证企业")
    verify.add_argument("--industry", default="制造业")
    verify.add_argument("-o", "--out", default="验证结果.xlsx")
    verify.add_argument("--samples", type=int, default=500)
    verify.add_argument("--seed", type=int, default=42)
    verify.set_defaults(func=cmd_verify)

    reproduce = sub.add_parser("reproduce", help="一键复现全部产物", parents=[common])
    reproduce.add_argument("--outdir", default="结果")
    reproduce.add_argument("--samples", type=int, default=500)
    reproduce.add_argument("--seed", type=int, default=42)
    reproduce.add_argument("--no-sensitivity", action="store_true", help="跳过敏感性分析")
    reproduce.set_defaults(func=cmd_reproduce)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "command", None) == "template" and not args.out:
        args.out = "评价数据模板.xlsx" if args.kind == "paper" else "企业验证数据模板.xlsx"

    try:
        return int(args.func(args))
    except DteError as exc:
        _log(f"错误：{exc}")
        return 2
    except FileNotFoundError as exc:
        _log(f"错误：找不到文件 {exc.filename}")
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
